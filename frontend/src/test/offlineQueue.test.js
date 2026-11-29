import { describe, it, expect, vi, beforeEach } from 'vitest';
import offlineQueue, {
    calculateBackoffDelay,
    isTileRequest,
    shouldBypassCache,
    isAppShellAsset,
} from '../services/offlineQueue';

describe('OfflineQueue Service & Offline Field Mode', () => {
    beforeEach(async () => {
        await offlineQueue.clearQueue();
    });

    describe('Queue Mutation & Idempotency', () => {
        it('enqueues a mutation action with generated Idempotency-Key and pending status', async () => {
            const action = await offlineQueue.enqueueAction({
                endpoint: '/incidents',
                method: 'POST',
                payload: { title: 'Local Outage', severity: 'HIGH' },
            });

            expect(action.id).toBeDefined();
            expect(action.idempotencyKey).toBeDefined();
            expect(action.endpoint).toBe('/incidents');
            expect(action.method).toBe('POST');
            expect(action.status).toBe('PENDING');

            const pending = await offlineQueue.getPendingActions();
            expect(pending.length).toBe(1);
            expect(pending[0].id).toBe(action.id);
            expect(pending[0].idempotencyKey).toBe(action.idempotencyKey);
        });

        it('supports queueing PUT /assignments/{id}/status for offline mission transitions', async () => {
            const action = await offlineQueue.queueAssignmentStatusUpdate(42, 'EN_ROUTE', 'jwt-token-alpha');
            expect(action.endpoint).toBe('/assignments/42/status');
            expect(action.method).toBe('PUT');
            expect(action.payload).toEqual({ status: 'EN_ROUTE' });
            expect(action.headers.Authorization).toBe('Bearer jwt-token-alpha');

            const pending = await offlineQueue.getPendingActions();
            expect(pending.length).toBe(1);
            expect(pending[0].endpoint).toBe('/assignments/42/status');
        });

        it('replays queue with Idempotency-Key and X-Idempotency-Key headers', async () => {
            const action = await offlineQueue.enqueueAction({
                endpoint: '/assignments',
                method: 'POST',
                payload: { incident_id: 1, team_id: 2 },
            });

            const mockClient = vi.fn().mockResolvedValue({
                status: 201,
                data: { success: true },
            });

            const syncResult = await offlineQueue.replayQueue(mockClient);

            expect(syncResult.total).toBe(1);
            expect(syncResult.synced).toBe(1);
            expect(syncResult.remaining).toBe(0);

            expect(mockClient).toHaveBeenCalledWith(
                expect.objectContaining({
                    url: '/assignments',
                    method: 'POST',
                    data: { incident_id: 1, team_id: 2 },
                    headers: expect.objectContaining({
                        'Idempotency-Key': action.idempotencyKey,
                        'X-Idempotency-Key': action.idempotencyKey,
                    }),
                })
            );

            const countAfter = await offlineQueue.getQueueCount();
            expect(countAfter).toBe(0);
        });
    });

    describe('Poison Pill Discard vs Transient Error Retry', () => {
        it('discards 4xx client errors to prevent poison queue loops', async () => {
            await offlineQueue.enqueueAction({
                endpoint: '/assignments/bad-id/status',
                method: 'PUT',
                payload: { status: 'INVALID' },
            });

            const mockClient = vi.fn().mockResolvedValue({
                status: 400,
                data: { detail: 'Invalid status' },
            });

            const syncResult = await offlineQueue.replayQueue(mockClient);
            expect(syncResult.total).toBe(1);
            expect(syncResult.synced).toBe(0);
            expect(syncResult.remaining).toBe(0); // Discarded from queue
            expect(syncResult.errors.length).toBe(1);

            const countAfter = await offlineQueue.getQueueCount();
            expect(countAfter).toBe(0);
        });

        it('preserves items in queue on 5xx or network failure and increments retryCount', async () => {
            await offlineQueue.enqueueAction({
                endpoint: '/assignments/10/status',
                method: 'PUT',
                payload: { status: 'ON_SCENE' },
            });

            const mockClient = vi.fn().mockRejectedValue(new Error('Network Error (Gateway Offline)'));

            const syncResult = await offlineQueue.replayQueue(mockClient);
            expect(syncResult.total).toBe(1);
            expect(syncResult.synced).toBe(0);
            expect(syncResult.remaining).toBe(1); // Preserved in queue for retry
            expect(syncResult.errors.length).toBe(1);

            const pending = await offlineQueue.getPendingActions();
            expect(pending.length).toBe(1);
            expect(pending[0].retryCount).toBe(1);
        });
    });

    describe('Token Refresh Queue Preservation', () => {
        it('updates pending actions with refreshed Authorization token without dropping items', async () => {
            await offlineQueue.enqueueAction({
                endpoint: '/incidents',
                method: 'POST',
                payload: { title: 'Spill' },
                headers: { Authorization: 'Bearer expired-old-token' },
            });

            await offlineQueue.updateQueueAuthToken('refreshed-new-token-xyz');

            const pending = await offlineQueue.getPendingActions();
            expect(pending.length).toBe(1);
            expect(pending[0].headers.Authorization).toBe('Bearer refreshed-new-token-xyz');
        });
    });

    describe('Backoff & SW Pure Functions', () => {
        it('calculateBackoffDelay computes exponential delays capped at maxDelay', () => {
            expect(calculateBackoffDelay(0)).toBe(1000);
            expect(calculateBackoffDelay(1)).toBe(2000);
            expect(calculateBackoffDelay(2)).toBe(4000);
            expect(calculateBackoffDelay(3)).toBe(8000);
            expect(calculateBackoffDelay(4)).toBe(16000);
            expect(calculateBackoffDelay(5)).toBe(30000); // Capped at 30s
            expect(calculateBackoffDelay(10)).toBe(30000);
        });

        it('isTileRequest accurately recognizes map tiles', () => {
            expect(isTileRequest('https://tile.openstreetmap.org/12/234/567.png')).toBe(true);
            expect(isTileRequest('https://cartocdn.com/raster/10/12/34.webp')).toBe(true);
            expect(isTileRequest('/tiles/14/123/456.jpg')).toBe(true);
            expect(isTileRequest('http://localhost:8000/api/v1/incidents')).toBe(false);
            expect(isTileRequest('/index.html')).toBe(false);
        });

        it('shouldBypassCache identifies mutations and API calls that bypass SW', () => {
            expect(shouldBypassCache('http://localhost:8000/api/v1/disasters', 'GET')).toBe(true);
            expect(shouldBypassCache('http://localhost:8000/assets/main.js', 'POST')).toBe(true);
            expect(shouldBypassCache('ws://localhost:8000/ws/telemetry', 'GET')).toBe(true);
            expect(shouldBypassCache('/index.html', 'GET')).toBe(false);
            expect(shouldBypassCache('/favicon.svg', 'GET')).toBe(false);
        });

        it('isAppShellAsset recognizes precached assets', () => {
            expect(isAppShellAsset('/')).toBe(true);
            expect(isAppShellAsset('/index.html')).toBe(true);
            expect(isAppShellAsset('/favicon.svg')).toBe(true);
            expect(isAppShellAsset('/icons.svg')).toBe(true);
            expect(isAppShellAsset('/assets/index-abc.js')).toBe(true);
            expect(isAppShellAsset('/api/v1/incidents')).toBe(false);
        });
    });

    describe('Queue Cleanup', () => {
        it('clears queue when clearQueue is invoked', async () => {
            await offlineQueue.enqueueAction({ endpoint: '/test1' });
            await offlineQueue.enqueueAction({ endpoint: '/test2' });

            expect(await offlineQueue.getQueueCount()).toBe(2);
            await offlineQueue.clearQueue();
            expect(await offlineQueue.getQueueCount()).toBe(0);
        });
    });
});
