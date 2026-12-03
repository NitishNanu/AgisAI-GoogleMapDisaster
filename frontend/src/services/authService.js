/**
 * AegisAI Authentication Service
 * Endpoints for user registration, credential login, token refresh, and profile fetching.
 * In-memory access token storage (F-25) with refresh token persistence.
 */

import api from "./api";

let _inMemoryAccessToken = null;
let _refreshInFlight = null;
let _refreshInFlightToken = null;

export const authService = {
    /**
     * Get current in-memory access token
     */
    getAccessToken() {
        return _inMemoryAccessToken;
    },

    /**
     * Set in-memory access token
     */
    setAccessToken(token) {
        _inMemoryAccessToken = token || null;
    },

    /**
     * Clear in-memory access token
     */
    clearAccessToken() {
        _inMemoryAccessToken = null;
    },

    /**
     * Authenticate with email and password
     * POST /api/v1/auth/login
     */
    async login(email, password) {
        const response = await api.post("/auth/login", { email, password });
        const tokenData = response.data?.data;
        if (tokenData?.access_token) {
            _inMemoryAccessToken = tokenData.access_token;
            // Never store access token in localStorage (F-25)
            localStorage.removeItem("aegis_access_token");
            localStorage.removeItem("access_token");
            if (tokenData.refresh_token) {
                localStorage.setItem("aegis_refresh_token", tokenData.refresh_token);
                localStorage.setItem("refresh_token", tokenData.refresh_token);
            }
        }
        return tokenData;
    },

    /**
     * Register a new user account
     * POST /api/v1/auth/register
     */
    async register(name, email, password, role = "CITIZEN") {
        const response = await api.post("/auth/register", {
            name,
            email,
            password,
            role
        });
        return response.data?.data;
    },

    /**
     * Get current authenticated user profile
     * GET /api/v1/auth/me
     */
    async getMe() {
        const response = await api.get("/auth/me");
        const user = response.data?.data;
        if (user) {
            localStorage.setItem("aegis_user", JSON.stringify(user));
        }
        return user;
    },

    /**
     * Exchange refresh token for a new access token (single-flight deduplicated for StrictMode/concurrency)
     * POST /api/v1/auth/refresh
     */
    async refreshToken(refreshToken) {
        const tokenToUse = refreshToken || localStorage.getItem("aegis_refresh_token") || localStorage.getItem("refresh_token");
        if (!tokenToUse) {
            throw new Error("No refresh token available");
        }

        if (_refreshInFlight && _refreshInFlightToken === tokenToUse) {
            return _refreshInFlight;
        }

        _refreshInFlightToken = tokenToUse;
        _refreshInFlight = (async () => {
            try {
                const response = await api.post("/auth/refresh", {
                    refresh_token: tokenToUse
                });
                const tokenData = response.data?.data;
                if (tokenData?.access_token) {
                    _inMemoryAccessToken = tokenData.access_token;
                    localStorage.removeItem("aegis_access_token");
                    localStorage.removeItem("access_token");
                    if (tokenData.refresh_token) {
                        localStorage.setItem("aegis_refresh_token", tokenData.refresh_token);
                        localStorage.setItem("refresh_token", tokenData.refresh_token);
                    }
                }
                return tokenData;
            } finally {
                _refreshInFlight = null;
                _refreshInFlightToken = null;
            }
        })();

        return _refreshInFlight;
    },

    /**
     * Clear all stored tokens and session data
     */
    logout() {
        _inMemoryAccessToken = null;
        _refreshInFlight = null;
        _refreshInFlightToken = null;
        localStorage.removeItem("aegis_access_token");
        localStorage.removeItem("access_token");
        localStorage.removeItem("aegis_refresh_token");
        localStorage.removeItem("refresh_token");
        localStorage.removeItem("aegis_user");
    },

    /**
     * Get currently stored cached user
     */
    getCachedUser() {
        try {
            const raw = localStorage.getItem("aegis_user");
            return raw ? JSON.parse(raw) : null;
        } catch {
            return null;
        }
    },

    /**
     * Check if a session exists (in-memory access token or persisted refresh token)
     */
    hasToken() {
        if (_inMemoryAccessToken) return true;
        const rt = localStorage.getItem("aegis_refresh_token") || localStorage.getItem("refresh_token");
        return Boolean(rt && rt.trim() !== "");
    },

    /**
     * Check if an in-memory access token is currently active
     */
    hasAccessToken() {
        return Boolean(_inMemoryAccessToken && _inMemoryAccessToken.trim() !== "");
    }
};

export default authService;
