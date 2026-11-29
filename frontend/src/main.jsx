import React from "react";
import ReactDOM from "react-dom/client";

import App from "./App";

import "leaflet/dist/leaflet.css";
import "./index.css";


ReactDOM.createRoot(
    document.getElementById("root")
).render(
    <React.StrictMode>
        <App />
    </React.StrictMode>
);

// Manage Service Worker: Purge dev service workers & caches in development; register only when enabled
if (typeof window !== "undefined" && "serviceWorker" in navigator) {
    const isDev = import.meta.env.DEV;
    const enableSW = import.meta.env.PROD || import.meta.env.VITE_ENABLE_SW === "true";

    if (isDev && !enableSW) {
        // Automatically unregister stale dev service workers and clear cache storage
        navigator.serviceWorker.getRegistrations().then((registrations) => {
            for (const registration of registrations) {
                registration.unregister().then(() => {
                    console.log("[SW] Development: unregistered service worker:", registration.scope);
                });
            }
        });
        if (typeof caches !== "undefined") {
            caches.keys().then((keys) => {
                for (const key of keys) {
                    caches.delete(key);
                }
            });
        }
    } else if (enableSW) {
        window.addEventListener("load", () => {
            navigator.serviceWorker
                .register("/sw.js")
                .then((reg) => {
                    console.log("[SW] Offline Field Service Worker registered:", reg.scope);
                })
                .catch((err) => {
                    console.debug("[SW] Service Worker registration skipped or failed:", err);
                });
        });
    }
}
