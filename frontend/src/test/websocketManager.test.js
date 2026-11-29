import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import wsManager from '../services/websocketManager';
import authService from '../services/authService';

class MockWebSocket {
  static instances = [];
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;

  constructor(url) {
    this.url = url;
    this.readyState = MockWebSocket.CONNECTING;
    MockWebSocket.instances.push(this);
  }

  send = vi.fn();
  close = vi.fn(function () {
    this.readyState = MockWebSocket.CLOSED;
    if (this.onclose) this.onclose({ code: 1000, reason: 'Normal Closure' });
  });
}

describe('WebSocketManager (Telemetry Stream)', () => {
  let originalWebSocket;

  beforeEach(() => {
    originalWebSocket = global.WebSocket;
    global.WebSocket = MockWebSocket;
    MockWebSocket.instances = [];
    vi.useFakeTimers();
    wsManager.disconnect();
    wsManager.listeners.clear();
    wsManager.statusListeners.clear();
    wsManager.retryCount = 0;
  });

  afterEach(() => {
    global.WebSocket = originalWebSocket;
    vi.useRealTimers();
  });

  it('does not initiate connection when no token is provided or stored', () => {
    authService.clearAccessToken();
    wsManager.connect(null);
    expect(MockWebSocket.instances.length).toBe(0);
    expect(wsManager.status).toBe('DISCONNECTED');
  });

  it('connects using the in-memory access token from authService', () => {
    authService.setAccessToken('mem-access-token-123');
    wsManager.connect();

    expect(MockWebSocket.instances.length).toBe(1);
    const ws = MockWebSocket.instances[0];
    expect(ws.url).toContain('token=mem-access-token-123');

    // Simulate open
    ws.readyState = 1;
    ws.onopen();

    expect(wsManager.status).toBe('CONNECTED');
    // Verify core channel subscriptions were sent
    expect(ws.send).toHaveBeenCalledWith(JSON.stringify({ action: 'subscribe', channel: 'all' }));
    expect(ws.send).toHaveBeenCalledWith(JSON.stringify({ action: 'subscribe', channel: 'incidents' }));
    expect(ws.send).toHaveBeenCalledWith(JSON.stringify({ action: 'subscribe', channel: 'predictions' }));
  });

  it('dispatches incoming messages to matching event listeners', () => {
    authService.setAccessToken('valid-token');
    wsManager.connect();
    const ws = MockWebSocket.instances[0];
    ws.readyState = 1;
    ws.onopen();

    const incidentListener = vi.fn();
    const unsub = wsManager.subscribe('INCIDENT_CREATED', incidentListener);

    // Simulate incoming message with data payload
    ws.onmessage({
      data: JSON.stringify({
        event: 'INCIDENT_CREATED',
        data: { id: 42, title: 'Wildfire Alpha' }
      })
    });

    expect(incidentListener).toHaveBeenCalledWith({ id: 42, title: 'Wildfire Alpha' });

    // Unsubscribe and verify no further calls
    unsub();
    ws.onmessage({
      data: JSON.stringify({
        event: 'INCIDENT_CREATED',
        payload: { id: 43, title: 'Wildfire Beta' }
      })
    });
    expect(incidentListener).toHaveBeenCalledTimes(1);
  });

  it('triggers exponential backoff reconnect on unexpected disconnect', () => {
    authService.setAccessToken('valid-token');
    wsManager.connect();
    const ws = MockWebSocket.instances[0];
    ws.readyState = 1;
    ws.onopen();

    // Trigger unexpected close
    ws.onclose({ code: 1006, reason: 'Abnormal Closure' });
    expect(wsManager.status).toBe('RECONNECTING');

    // Advance timer past first backoff delay (1000ms)
    vi.advanceTimersByTime(1100);

    // Should have attempted reconnect with a new WebSocket instance
    expect(MockWebSocket.instances.length).toBe(2);
  });

  it('does not reconnect when intentionally disconnected', () => {
    authService.setAccessToken('valid-token');
    wsManager.connect();
    expect(MockWebSocket.instances.length).toBe(1);

    wsManager.disconnect();
    expect(wsManager.isExplicitlyClosed).toBe(true);

    vi.advanceTimersByTime(5000);
    // Should still only have the first instance
    expect(MockWebSocket.instances.length).toBe(1);
  });
});
