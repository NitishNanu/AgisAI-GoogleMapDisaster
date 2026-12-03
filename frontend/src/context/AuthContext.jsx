/**
 * AegisAI Authentication Context & Provider
 * Manages user session state, JWT lifecycle, RBAC roles, and login/logout workflows.
 */

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import authService from "../services/authService";
import wsManager from "../services/websocketManager";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
    const [user, setUser] = useState(authService.getCachedUser());
    const [token, setToken] = useState(authService.getAccessToken());
    const [isLoading, setIsLoading] = useState(true);

    // Hydrate user session on mount: exchange stored refresh token for in-memory access token (F-25)
    const hydrateUser = useCallback(async (isCancelled = () => false) => {
        const storedRefreshToken = localStorage.getItem("aegis_refresh_token") || localStorage.getItem("refresh_token");
        if (storedRefreshToken) {
            try {
                const tokenData = await authService.refreshToken(storedRefreshToken);
                if (isCancelled()) return;
                const accessToken = tokenData?.access_token;
                if (accessToken) {
                    authService.setAccessToken(accessToken);
                    setToken(accessToken);
                    const profile = await authService.getMe();
                    if (isCancelled()) return;
                    setUser(profile);
                    wsManager.connect(accessToken);
                } else {
                    throw new Error("No access token returned from refresh");
                }
            } catch (err) {
                if (isCancelled()) return;
                // Only clear session if no newer valid access token was set concurrently
                if (!authService.hasAccessToken()) {
                    console.warn("[AuthContext] Session refresh failed, clearing session:", err);
                    authService.logout();
                    setUser(null);
                    setToken(null);
                    wsManager.disconnect();
                }
            }
        } else {
            if (!isCancelled() && !authService.hasAccessToken()) {
                authService.logout();
                setUser(null);
                setToken(null);
            }
        }
        if (!isCancelled()) {
            setIsLoading(false);
        }
    }, []);

    useEffect(() => {
        let cancelled = false;
        hydrateUser(() => cancelled);

        // Listen for session expiry from API interceptor
        const handleAuthExpired = () => {
            authService.logout();
            setUser(null);
            setToken(null);
            wsManager.disconnect();
        };

        window.addEventListener("aegis:auth_expired", handleAuthExpired);
        return () => {
            cancelled = true;
            window.removeEventListener("aegis:auth_expired", handleAuthExpired);
        };
    }, [hydrateUser]);

    /**
     * User Login
     */
    const login = async (email, password) => {
        setIsLoading(true);
        try {
            const tokenData = await authService.login(email, password);
            setToken(tokenData.access_token);

            // Fetch and set full user profile
            const profile = await authService.getMe();
            setUser(profile);

            // Connect or reconnect WebSocket with token
            wsManager.connect(tokenData.access_token);

            return { success: true, user: profile };
        } catch (error) {
            console.error("[AuthContext] Login failed:", error);
            let message = "Invalid email or password.";
            const detail = error?.response?.data?.detail;
            if (Array.isArray(detail)) {
                message = detail.map((d) => d.msg || d.message).join(" • ");
            } else if (typeof detail === "string") {
                message = detail;
            } else if (error?.response?.data?.message) {
                message = error.response.data.message;
            } else if (error?.message) {
                message = error.message;
            }
            return { success: false, error: message };
        } finally {
            setIsLoading(false);
        }
    };

    /**
     * User Registration
     */
    const register = async (name, email, password, role = "CITIZEN") => {
        setIsLoading(true);
        try {
            await authService.register(name, email, password, role);
            // Auto login after registration
            return await login(email, password);
        } catch (error) {
            console.error("[AuthContext] Registration failed:", error);
            let message = "Registration failed.";
            if (error?.response?.status === 409) {
                message = `An account with email '${email}' already exists. Please switch to Sign In or use another email.`;
            } else {
                const detail = error?.response?.data?.detail;
                if (Array.isArray(detail)) {
                    message = detail.map((d) => d.msg || d.message).join(" • ");
                } else if (typeof detail === "string") {
                    message = detail;
                } else if (error?.response?.data?.message) {
                    message = error.response.data.message;
                } else if (error?.message) {
                    message = error.message;
                }
            }
            return { success: false, error: message };
        } finally {
            setIsLoading(false);
        }
    };

    /**
     * User Logout
     */
    const logout = () => {
        authService.logout();
        setUser(null);
        setToken(null);
        wsManager.disconnect();
    };

    /**
     * Role-Based Access Control Helper
     * @param {string | string[]} allowedRoles e.g. "ADMIN" or ["ADMIN", "COMMANDER", "DISPATCHER"]
     */
    const hasRole = (allowedRoles) => {
        if (!user || !user.role) return false;
        if (Array.isArray(allowedRoles)) {
            return allowedRoles.includes(user.role);
        }
        return user.role === allowedRoles;
    };

    const value = {
        user,
        token,
        isAuthenticated: Boolean(user && token),
        isLoading,
        login,
        register,
        logout,
        hasRole,
        role: user?.role || "GUEST"
    };

    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error("useAuth must be used within an AuthProvider");
    }
    return context;
}

export default AuthContext;
