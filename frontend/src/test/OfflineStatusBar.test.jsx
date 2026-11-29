import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import OfflineStatusBar from '../components/Layout/OfflineStatusBar';
import offlineQueue from '../services/offlineQueue';

describe('OfflineStatusBar Component', () => {
    beforeEach(async () => {
        vi.clearAllMocks();
        await offlineQueue.clearQueue();
    });

    it('renders Online badge when connected and no actions queued', async () => {
        render(<OfflineStatusBar />);

        await waitFor(() => {
            expect(screen.getByTestId('offline-status-bar')).toBeInTheDocument();
            expect(screen.getByText(/Online/i)).toBeInTheDocument();
        });
    });

    it('renders Offline warning banner with count and Sync Now button when queue has actions', async () => {
        await offlineQueue.enqueueAction({
            endpoint: '/incidents',
            payload: { title: 'Local Incident' },
        });

        render(<OfflineStatusBar />);

        await waitFor(() => {
            expect(screen.getByText(/changes waiting/i)).toBeInTheDocument();
            expect(screen.getByTestId('sync-now-btn')).toBeInTheDocument();
        });

        const syncSpy = vi.spyOn(offlineQueue, 'replayQueue').mockResolvedValueOnce({
            total: 1,
            synced: 1,
            remaining: 0,
            errors: [],
        });

        const syncBtn = screen.getByTestId('sync-now-btn');
        fireEvent.click(syncBtn);

        expect(syncSpy).toHaveBeenCalled();
    });
});
