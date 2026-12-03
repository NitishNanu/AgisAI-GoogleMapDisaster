import React from 'react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, waitFor, screen } from '@testing-library/react';
import axios from 'axios';
import api from '../services/api';
import authService from '../services/authService';
import { AuthProvider, useAuth } from '../context/AuthContext';

vi.mock('axios', async () => {
  const actual = await vi.importActual('axios');
  const requestHandlers = [];
  const responseHandlers = [];

  const mockInstance = vi.fn((config) =>
    Promise.resolve({ data: { success: true, retried: true }, config })
  );

  mockInstance.interceptors = {
    request: {
      use: vi.fn((fulfilled, rejected) => {
        requestHandlers.push({ fulfilled, rejected });
      }),
      handlers: requestHandlers,
    },
    response: {
      use: vi.fn((fulfilled, rejected) => {
        responseHandlers.push({ fulfilled, rejected });
      }),
      handlers: responseHandlers,
    },
  };
  mockInstance.defaults = { headers: { common: {} } };
  mockInstance.post = vi.fn();
  mockInstance.get = vi.fn();

  return {
    default: {
      ...actual.default,
      create: vi.fn(() => mockInstance),
      post: vi.fn(),
    },
  };
});

vi.mock('../services/websocketManager', () => ({
  default: {
    connect: vi.fn(),
    disconnect: vi.fn(),
    subscribe: vi.fn(),
  },
}));

describe('Auth Interceptor & Token Lifecycle (F-25)', () => {
  let responseInterceptorSuccess;
  let responseInterceptorError;
  let requestInterceptor;

  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    authService.clearAccessToken();

    const responseHandlers = api.interceptors.response.handlers || [];
    if (responseHandlers.length > 0) {
      responseInterceptorSuccess = responseHandlers[0].fulfilled;
      responseInterceptorError = responseHandlers[0].rejected;
    }

    const requestHandlers = api.interceptors.request.handlers || [];
    if (requestHandlers.length > 0) {
      requestInterceptor = requestHandlers[0].fulfilled;
    }
  });

  afterEach(() => {
    localStorage.clear();
  });

  it('refresh success retries the original request once', async () => {
    localStorage.setItem('aegis_refresh_token', 'valid-refresh-token');

    const originalRequest = {
      url: '/incidents',
      method: 'get',
      headers: {},
    };

    const initial401Error = {
      config: originalRequest,
      response: { status: 401 },
    };

    // Mock axios.post for /auth/refresh
    axios.post.mockResolvedValueOnce({
      data: {
        success: true,
        data: {
          access_token: 'new-access-token-999',
          refresh_token: 'new-refresh-token-999',
        },
      },
    });

    const retryResult = await responseInterceptorError(initial401Error);

    expect(axios.post).toHaveBeenCalledTimes(1);
    expect(axios.post).toHaveBeenCalledWith(
      expect.stringContaining('/auth/refresh'),
      { refresh_token: 'valid-refresh-token' },
      expect.any(Object)
    );

    expect(authService.getAccessToken()).toBe('new-access-token-999');
    expect(localStorage.getItem('aegis_refresh_token')).toBe('new-refresh-token-999');
    expect(originalRequest._retry).toBe(true);
    expect(originalRequest.headers.Authorization).toBe('Bearer new-access-token-999');
    expect(retryResult.data.retried).toBe(true);
  });

  it('refresh failure logs out cleanly', async () => {
    localStorage.setItem('aegis_refresh_token', 'expired-refresh-token');
    authService.setAccessToken('expired-access-token');

    const logoutSpy = vi.spyOn(authService, 'logout');
    const authExpiredListener = vi.fn();
    window.addEventListener('aegis:auth_expired', authExpiredListener);

    const originalRequest = {
      url: '/analytics/dashboard',
      method: 'get',
      headers: {},
    };

    const initial401Error = {
      config: originalRequest,
      response: { status: 401 },
    };

    // Mock refresh endpoint returning 401
    axios.post.mockRejectedValueOnce({
      response: { status: 401, data: { detail: 'Refresh token expired' } },
    });

    await expect(responseInterceptorError(initial401Error)).rejects.toBeDefined();

    expect(logoutSpy).toHaveBeenCalled();
    expect(authService.getAccessToken()).toBeNull();
    expect(authExpiredListener).toHaveBeenCalled();

    window.removeEventListener('aegis:auth_expired', authExpiredListener);
    logoutSpy.mockRestore();
  });

  it('a second 401 after refresh does NOT trigger another refresh (no loop)', async () => {
    localStorage.setItem('aegis_refresh_token', 'valid-refresh-token');

    const second401Error = {
      config: {
        url: '/restricted-resource',
        _retry: true, // Already retried once
        headers: { Authorization: 'Bearer token-that-failed-again' },
      },
      response: { status: 401 },
    };

    await expect(responseInterceptorError(second401Error)).rejects.toEqual(second401Error);

    // Crucial check: /auth/refresh was NEVER called
    expect(axios.post).not.toHaveBeenCalled();
  });

  it('concurrent 401s share one refresh call', async () => {
    localStorage.setItem('aegis_refresh_token', 'shared-refresh-token');

    let resolveRefresh;
    const refreshPromise = new Promise((resolve) => {
      resolveRefresh = resolve;
    });

    axios.post.mockReturnValueOnce(refreshPromise);

    const req1 = { url: '/incidents/1', headers: {} };
    const req2 = { url: '/incidents/2', headers: {} };

    const err1 = { config: req1, response: { status: 401 } };
    const err2 = { config: req2, response: { status: 401 } };

    // Fire both 401s concurrently
    const p1 = responseInterceptorError(err1);
    const p2 = responseInterceptorError(err2);

    // Expect exactly ONE call to /auth/refresh while both are in flight
    expect(axios.post).toHaveBeenCalledTimes(1);

    // Resolve the single refresh call
    resolveRefresh({
      data: {
        success: true,
        data: {
          access_token: 'concurrent-new-token',
          refresh_token: 'concurrent-new-refresh',
        },
      },
    });

    const [r1, r2] = await Promise.all([p1, p2]);

    expect(axios.post).toHaveBeenCalledTimes(1);
    expect(req1.headers.Authorization).toBe('Bearer concurrent-new-token');
    expect(req2.headers.Authorization).toBe('Bearer concurrent-new-token');
    expect(r1.data.retried).toBe(true);
    expect(r2.data.retried).toBe(true);
  });

  it('session hydration on mount', async () => {
    localStorage.setItem('aegis_refresh_token', 'persisted-refresh-token');

    const mockProfile = {
      id: 42,
      email: 'commander@aegis.ai',
      role: 'COMMANDER',
      full_name: 'Lead Commander',
    };

    vi.spyOn(authService, 'refreshToken').mockResolvedValueOnce({
      access_token: 'hydrated-access-token',
      refresh_token: 'persisted-refresh-token',
    });

    vi.spyOn(authService, 'getMe').mockResolvedValueOnce(mockProfile);

    function TestConsumer() {
      const { user, token, isAuthenticated, isLoading } = useAuth();
      if (isLoading) return <div>Loading session...</div>;
      return (
        <div>
          <span data-testid="user-email">{user?.email}</span>
          <span data-testid="user-role">{user?.role}</span>
          <span data-testid="is-auth">{isAuthenticated ? 'YES' : 'NO'}</span>
        </div>
      );
    }

    render(
      <AuthProvider>
        <TestConsumer />
      </AuthProvider>
    );

    await waitFor(() => {
      expect(screen.getByTestId('user-email')).toHaveTextContent('commander@aegis.ai');
      expect(screen.getByTestId('user-role')).toHaveTextContent('COMMANDER');
      expect(screen.getByTestId('is-auth')).toHaveTextContent('YES');
    });

    expect(authService.getAccessToken()).toBe('hydrated-access-token');
  });

  it('concurrent authService.refreshToken calls (e.g. React StrictMode) share a single /auth/refresh request', async () => {
    let resolveCall;
    api.post.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveCall = resolve;
        })
    );

    const p1 = authService.refreshToken('strict-mode-token');
    const p2 = authService.refreshToken('strict-mode-token');

    expect(api.post).toHaveBeenCalledTimes(1);

    resolveCall({
      data: {
        data: {
          access_token: 'deduped-access-token',
          refresh_token: 'deduped-refresh-token',
        },
      },
    });

    const [res1, res2] = await Promise.all([p1, p2]);
    expect(res1.access_token).toBe('deduped-access-token');
    expect(res2.access_token).toBe('deduped-access-token');
    expect(api.post).toHaveBeenCalledTimes(1);
  });
});
