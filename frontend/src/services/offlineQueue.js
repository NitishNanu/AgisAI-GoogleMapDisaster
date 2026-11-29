/**
 * AegisAI Offline Write Queue (IndexedDB + In-Memory Fallback)
 *
 * Implements offline-first field synchronization:
 * - Intercepts offline mutation actions (incident reports, status updates, mission checkpoints).
 * - Generates client-side unique UUIDv4 Idempotency-Key.
 * - Automatically replays queued mutations with exponential backoff upon network reconnection.
 * - Supports manual sync trigger and live queue count telemetry.
 */

const DB_NAME = "aegis_offline_db";
const DB_VERSION = 1;
const STORE_NAME = "mutation_queue";

/**
 * Pure helper: calculate exponential backoff delay in milliseconds.
 */
export function calculateBackoffDelay(retryCount, baseDelay = 1000, maxDelay = 30000) {
    if (retryCount <= 0) return baseDelay;
    const exp = Math.min(baseDelay * Math.pow(2, retryCount), maxDelay);
    return exp;
}

/**
 * Pure helper: determine if a request URL matches map tile patterns.
 */
export function isTileRequest(urlString) {
    if (!urlString) return false;
    try {
        const url = new URL(urlString, "http://localhost");
        return (
            url.hostname.includes("tile.openstreetmap.org") ||
            url.hostname.includes("cartocdn.com") ||
            url.hostname.includes("mapbox.com") ||
            /\/\d+\/\d+\/\d+\.(png|jpg|webp)/.test(url.pathname)
        );
    } catch {
        return /\/\d+\/\d+\/\d+\.(png|jpg|webp)/.test(urlString);
    }
}

/**
 * Pure helper: determine if a request should bypass the service worker cache.
 */
export function shouldBypassCache(urlString, method = "GET") {
    if (method.toUpperCase() !== "GET") return true;
    if (!urlString) return false;
    try {
        const url = new URL(urlString, "http://localhost");
        return (
            url.port === "5173" ||
            url.protocol === "ws:" ||
            url.protocol === "wss:" ||
            url.pathname.startsWith("/api/") ||
            url.pathname.includes("@vite") ||
            url.pathname.includes("@fs") ||
            url.pathname.includes("node_modules") ||
            url.pathname.startsWith("/src/") ||
            url.search.includes("?v=")
        );
    } catch {
        return urlString.startsWith("/api/") || urlString.startsWith("ws:") || urlString.startsWith("wss:");
    }
}

/**
 * Pure helper: determine if an asset is part of the precached core app shell.
 */
export function isAppShellAsset(urlString) {
    if (!urlString) return false;
    try {
        const url = new URL(urlString, "http://localhost");
        const path = url.pathname;
        return (
            path === "/" ||
            path === "/index.html" ||
            path === "/favicon.svg" ||
            path === "/icons.svg" ||
            path.startsWith("/assets/")
        );
    } catch {
        return urlString === "/" || urlString === "/index.html";
    }
}

class OfflineQueueManager {
    constructor() {
        this._inMemoryQueue = [];
        this._isSyncing = false;
        this._dbPromise = null;

        if (typeof window !== "undefined") {
            window.addEventListener("online", () => {
                window.dispatchEvent(new CustomEvent("offline-status-changed", { detail: { online: true } }));
                this.replayQueue();
            });
            window.addEventListener("offline", () => {
                window.dispatchEvent(new CustomEvent("offline-status-changed", { detail: { online: false } }));
            });
        }
    }

    _getDB() {
        if (typeof indexedDB === "undefined") {
            return Promise.resolve(null);
        }
        if (this._dbPromise) {
            return this._dbPromise;
        }

        this._dbPromise = new Promise((resolve) => {
            const req = indexedDB.open(DB_NAME, DB_VERSION);
            req.onupgradeneeded = (e) => {
                const db = e.target.result;
                if (!db.objectStoreNames.contains(STORE_NAME)) {
                    db.createObjectStore(STORE_NAME, { keyPath: "id" });
                }
            };
            req.onsuccess = () => resolve(req.result);
            req.onerror = (err) => {
                console.warn("[OfflineQueue] IndexedDB open error, using in-memory fallback:", err);
                resolve(null);
            };
        });

        return this._dbPromise;
    }

    _generateUUID() {
        if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
            return crypto.randomUUID();
        }
        return "offline-" + Date.now() + "-" + Math.random().toString(36).substring(2, 10);
    }

    isOnline() {
        if (typeof navigator !== "undefined" && typeof navigator.onLine === "boolean") {
            return navigator.onLine;
        }
        return true;
    }

    /**
     * Enqueue a mutation action to be executed when online.
     */
    async enqueueAction({ endpoint, method = "POST", payload = {}, headers = {} }) {
        const idempotencyKey = this._generateUUID();
        const actionItem = {
            id: idempotencyKey,
            idempotencyKey,
            endpoint,
            method: method.toUpperCase(),
            payload,
            headers,
            queuedAt: new Date().toISOString(),
            retryCount: 0,
            status: "PENDING",
        };

        const db = await this._getDB();
        if (db) {
            await new Promise((resolve, reject) => {
                const tx = db.transaction(STORE_NAME, "readwrite");
                const store = tx.objectStore(STORE_NAME);
                const req = store.put(actionItem);
                req.onsuccess = () => resolve();
                req.onerror = () => reject(req.error);
            });
        } else {
            this._inMemoryQueue.push(actionItem);
        }

        this._notifyQueueChanged();
        return actionItem;
    }

    /**
     * Helper to queue assignment status update specifically: PUT /assignments/{id}/status
     */
    async queueAssignmentStatusUpdate(assignmentId, newStatus, authToken = null) {
        const headers = {};
        if (authToken) {
            headers["Authorization"] = `Bearer ${authToken}`;
        }
        return this.enqueueAction({
            endpoint: `/assignments/${assignmentId}/status`,
            method: "PUT",
            payload: { status: newStatus },
            headers,
        });
    }

    /**
     * Update Authorization headers of pending items on token refresh.
     */
    async updateQueueAuthToken(newToken) {
        if (!newToken) return;
        const actions = await this.getPendingActions();
        const db = await this._getDB();

        for (const action of actions) {
            action.headers = {
                ...(action.headers || {}),
                Authorization: `Bearer ${newToken}`,
            };
            if (db) {
                await new Promise((resolve) => {
                    const tx = db.transaction(STORE_NAME, "readwrite");
                    const store = tx.objectStore(STORE_NAME);
                    store.put(action);
                    tx.oncomplete = () => resolve();
                });
            }
        }
        this._inMemoryQueue = actions;
    }

    /**
     * Retrieve all pending queued mutation actions.
     */
    async getPendingActions() {
        const db = await this._getDB();
        if (db) {
            return new Promise((resolve) => {
                const tx = db.transaction(STORE_NAME, "readonly");
                const store = tx.objectStore(STORE_NAME);
                const req = store.getAll();
                req.onsuccess = () => {
                    const sorted = (req.result || []).sort(
                        (a, b) => new Date(a.queuedAt).getTime() - new Date(b.queuedAt).getTime()
                    );
                    resolve(sorted);
                };
                req.onerror = () => resolve([...this._inMemoryQueue]);
            });
        }
        return [...this._inMemoryQueue];
    }

    /**
     * Get count of pending actions.
     */
    async getQueueCount() {
        const actions = await this.getPendingActions();
        return actions.length;
    }

    /**
     * Remove an action after successful sync or permanent failure.
     */
    async removeAction(id) {
        const db = await this._getDB();
        if (db) {
            await new Promise((resolve) => {
                const tx = db.transaction(STORE_NAME, "readwrite");
                const store = tx.objectStore(STORE_NAME);
                const req = store.delete(id);
                req.onsuccess = () => resolve();
                req.onerror = () => resolve();
            });
        }
        this._inMemoryQueue = this._inMemoryQueue.filter((item) => item.id !== id);
        this._notifyQueueChanged();
    }

    /**
     * Clear all pending items in the queue.
     */
    async clearQueue() {
        const db = await this._getDB();
        if (db) {
            await new Promise((resolve) => {
                const tx = db.transaction(STORE_NAME, "readwrite");
                const store = tx.objectStore(STORE_NAME);
                const req = store.clear();
                req.onsuccess = () => resolve();
                req.onerror = () => resolve();
            });
        }
        this._inMemoryQueue = [];
        this._notifyQueueChanged();
    }

    _notifyQueueChanged() {
        if (typeof window !== "undefined") {
            this.getQueueCount().then((count) => {
                window.dispatchEvent(new CustomEvent("offline-queue-changed", { detail: { count } }));
            });
        }
    }

    /**
     * Replay queued actions with exponential backoff and Idempotency-Key headers.
     */
    async replayQueue(apiClient) {
        if (this._isSyncing) return { status: "ALREADY_SYNCING" };

        let client = apiClient;
        if (!client) {
            try {
                const apiModule = await import("./api");
                client = apiModule.default;
            } catch (err) {
                console.error("[OfflineQueue] Could not resolve api client:", err);
                return { status: "CLIENT_UNAVAILABLE" };
            }
        }

        const actions = await this.getPendingActions();
        if (actions.length === 0) return { total: 0, synced: 0, remaining: 0, errors: [] };

        this._isSyncing = true;
        let syncedCount = 0;
        const errors = [];

        try {
            for (const action of actions) {
                try {
                    const reqHeaders = {
                        ...(action.headers || {}),
                        "Idempotency-Key": action.idempotencyKey,
                        "X-Idempotency-Key": action.idempotencyKey,
                    };

                    const response = await client({
                        url: action.endpoint,
                        method: action.method,
                        data: action.payload,
                        headers: reqHeaders,
                    });

                    if (response.status >= 200 && response.status < 300) {
                        await this.removeAction(action.id);
                        syncedCount++;
                    } else if (response.status >= 400 && response.status < 500 && response.status !== 429) {
                        // 4xx Client Error (e.g. 400 Bad Request, 422 Unprocessable Entity):
                        // Poison pill: remove from queue to avoid infinite retry loops
                        await this.removeAction(action.id);
                        errors.push({ id: action.id, error: `Client error status ${response.status}` });
                    } else {
                        // 429 Rate Limited or 5xx Server Error: preserve and back off
                        action.retryCount = (action.retryCount || 0) + 1;
                        errors.push({ id: action.id, error: `Server error status ${response.status}` });
                        break;
                    }
                } catch (requestError) {
                    const status = requestError.response?.status;
                    if (status && status >= 400 && status < 500 && status !== 429) {
                        // Client error: remove poison action
                        await this.removeAction(action.id);
                        errors.push({ id: action.id, error: requestError.message });
                    } else {
                        // Network failure or 5xx: halt sequential replay and preserve in queue
                        action.retryCount = (action.retryCount || 0) + 1;
                        errors.push({ id: action.id, error: requestError.message });
                        break;
                    }
                }
            }
        } finally {
            this._isSyncing = false;
            const remaining = await this.getQueueCount();
            if (typeof window !== "undefined") {
                window.dispatchEvent(
                    new CustomEvent("offline-sync-complete", {
                        detail: { total: actions.length, synced: syncedCount, remaining, errors },
                    })
                );
            }
        }

        const remaining = await this.getQueueCount();
        return { total: actions.length, synced: syncedCount, remaining, errors };
    }
}

export const offlineQueue = new OfflineQueueManager();
export default offlineQueue;
