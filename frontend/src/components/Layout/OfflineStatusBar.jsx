/**
 * AegisAI Offline Status Bar Component
 * Displays live connectivity status, pending offline mutation queue count,
 * and a manual 'Sync Now' action trigger.
 */

import React, { useEffect, useState } from "react";
import offlineQueue from "../../services/offlineQueue";

export function OfflineStatusBar() {
    const [isOnline, setIsOnline] = useState(
        typeof navigator !== "undefined" ? navigator.onLine : true
    );
    const [queueCount, setQueueCount] = useState(0);
    const [isSyncing, setIsSyncing] = useState(false);

    useEffect(() => {
        // Initial queue count
        offlineQueue.getQueueCount().then(setQueueCount);

        const handleStatusChange = (e) => {
            setIsOnline(e.detail?.online ?? (typeof navigator !== "undefined" ? navigator.onLine : true));
        };

        const handleQueueChange = (e) => {
            if (typeof e.detail?.count === "number") {
                setQueueCount(e.detail.count);
            } else {
                offlineQueue.getQueueCount().then(setQueueCount);
            }
        };

        const handleSyncComplete = (e) => {
            setIsSyncing(false);
            if (typeof e.detail?.remaining === "number") {
                setQueueCount(e.detail.remaining);
            }
        };

        window.addEventListener("offline-status-changed", handleStatusChange);
        window.addEventListener("offline-queue-changed", handleQueueChange);
        window.addEventListener("offline-sync-complete", handleSyncComplete);

        const onlineListener = () => setIsOnline(true);
        const offlineListener = () => setIsOnline(false);
        window.addEventListener("online", onlineListener);
        window.addEventListener("offline", offlineListener);

        return () => {
            window.removeEventListener("offline-status-changed", handleStatusChange);
            window.removeEventListener("offline-queue-changed", handleQueueChange);
            window.removeEventListener("offline-sync-complete", handleSyncComplete);
            window.removeEventListener("online", onlineListener);
            window.removeEventListener("offline", offlineListener);
        };
    }, []);

    const handleSyncNow = async () => {
        setIsSyncing(true);
        try {
            await offlineQueue.replayQueue();
        } catch (err) {
            console.error("[OfflineStatusBar] Sync error:", err);
            setIsSyncing(false);
        }
    };

    // If completely online and no pending queue items, show subtle operational indicator
    if (isOnline && queueCount === 0) {
        return (
            <div
                data-testid="offline-status-bar"
                style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 6,
                    padding: "3px 8px",
                    borderRadius: 4,
                    fontSize: "0.75rem",
                    background: "rgba(16, 185, 129, 0.12)",
                    color: "#34d399",
                    border: "1px solid rgba(16, 185, 129, 0.3)",
                }}
            >
                <span style={{ fontSize: "0.65rem" }}>🟢</span>
                <span>Online</span>
            </div>
        );
    }

    // Offline mode or pending queue sync required
    return (
        <div
            data-testid="offline-status-bar"
            style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                padding: "4px 10px",
                borderRadius: 6,
                fontSize: "0.78rem",
                fontWeight: 600,
                background: !isOnline ? "rgba(239, 68, 68, 0.18)" : "rgba(245, 158, 11, 0.18)",
                color: !isOnline ? "#f87171" : "#fbbf24",
                border: `1px solid ${!isOnline ? "rgba(239, 68, 68, 0.4)" : "rgba(245, 158, 11, 0.4)"}`,
            }}
        >
            <span>{!isOnline ? "📡" : "⚠️"}</span>
            <span>
                {!isOnline
                    ? "Offline Mode — Changes Queued Locally"
                    : `Sync Pending — ${queueCount} changes waiting`}
            </span>
            {queueCount > 0 && (
                <span
                    style={{
                        padding: "1px 6px",
                        borderRadius: 10,
                        background: "rgba(0, 0, 0, 0.4)",
                        fontSize: "0.7rem",
                        color: "white",
                    }}
                >
                    {queueCount}
                </span>
            )}
            <button
                type="button"
                data-testid="sync-now-btn"
                onClick={handleSyncNow}
                disabled={isSyncing}
                style={{
                    padding: "2px 8px",
                    background: "#3b82f6",
                    color: "white",
                    border: "none",
                    borderRadius: 4,
                    fontSize: "0.72rem",
                    fontWeight: 700,
                    cursor: isSyncing ? "not-allowed" : "pointer",
                    opacity: isSyncing ? 0.6 : 1,
                }}
            >
                {isSyncing ? "Syncing..." : "Sync Now"}
            </button>
        </div>
    );
}

export default OfflineStatusBar;
