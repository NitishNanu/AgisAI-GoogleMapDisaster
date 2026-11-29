/**
 * AegisAI Service Worker — Offline Field Mode (PWA)
 * Features:
 * 1. App Shell caching with index.html Network-First strategy and static assets Cache-First.
 * 2. Mapbox/OSM tile caching (Stale-While-Revalidate) with size cap (max 200 tiles).
 * 3. Complete bypass for Vite development server (port 5173, HMR, @vite, node_modules).
 */

const CACHE_VERSION = "aegis-shell-v1";
const TILE_CACHE_VERSION = "aegis-tiles-v1";
const MAX_TILE_ENTRIES = 200;

const PRECACHE_ASSETS = [
    "/",
    "/index.html",
    "/favicon.svg",
    "/icons.svg",
];

// Install Event — precache core app shell
self.addEventListener("install", (event) => {
    event.waitUntil(
        caches.open(CACHE_VERSION).then((cache) => {
            return cache.addAll(PRECACHE_ASSETS).catch((err) => {
                console.warn("[SW] Precache asset fetch non-blocking warning:", err);
            });
        }).then(() => self.skipWaiting())
    );
});

// Activate Event — cleanup deprecated cache stores
self.addEventListener("activate", (event) => {
    event.waitUntil(
        caches.keys().then((keys) => {
            return Promise.all(
                keys
                    .filter((k) => k !== CACHE_VERSION && k !== TILE_CACHE_VERSION)
                    .map((k) => caches.delete(k))
            );
        }).then(() => self.clients.claim())
    );
});

// Trim tile cache to bounded capacity (FIFO)
async function trimTileCache(cache) {
    try {
        const keys = await cache.keys();
        if (keys.length > MAX_TILE_ENTRIES) {
            const deleteCount = keys.length - MAX_TILE_ENTRIES;
            for (let i = 0; i < deleteCount; i++) {
                await cache.delete(keys[i]);
            }
        }
    } catch (err) {
        console.warn("[SW] Tile cache eviction error:", err);
    }
}

// Fetch Event — handle app shell & tile requests
self.addEventListener("fetch", (event) => {
    const request = event.request;
    const url = new URL(request.url);

    // Bypass non-GET requests and WebSocket upgrades
    if (request.method !== "GET" || url.protocol === "ws:" || url.protocol === "wss:") {
        return;
    }

    // Bypass Vite development server traffic, HMR, and pre-bundled dev modules
    if (
        url.port === "5173" ||
        url.pathname.includes("@vite") ||
        url.pathname.includes("@fs") ||
        url.pathname.includes("node_modules") ||
        url.pathname.startsWith("/src/") ||
        url.search.includes("?v=")
    ) {
        return;
    }

    // Bypass API requests (API mutations handled by IndexedDB offline write queue)
    if (url.pathname.startsWith("/api/")) {
        return;
    }

    // 1. Map Tiles (OSM, CartoDB, Mapbox, or path matching /tile/ or /{z}/{x}/{y})
    const isTileRequest =
        url.hostname.includes("tile.openstreetmap.org") ||
        url.hostname.includes("cartocdn.com") ||
        url.hostname.includes("mapbox.com") ||
        /\/\d+\/\d+\/\d+\.(png|jpg|webp)/.test(url.pathname);

    if (isTileRequest) {
        event.respondWith(
            caches.open(TILE_CACHE_VERSION).then(async (cache) => {
                const cachedTile = await cache.match(request);
                const networkPromise = fetch(request)
                    .then(async (response) => {
                        if (response && response.status === 200) {
                            await cache.put(request, response.clone());
                            trimTileCache(cache);
                        }
                        return response;
                    })
                    .catch(() => cachedTile);

                return cachedTile || networkPromise;
            })
        );
        return;
    }

    // 2. Navigation / index.html — Network-First with Offline Cache Fallback
    const isHtmlNavigation = request.mode === "navigate" || url.pathname === "/" || url.pathname === "/index.html";
    if (isHtmlNavigation) {
        event.respondWith(
            fetch(request)
                .then(async (networkResponse) => {
                    if (networkResponse && networkResponse.status === 200) {
                        const cacheCopy = networkResponse.clone();
                        caches.open(CACHE_VERSION).then((cache) => cache.put(request, cacheCopy));
                    }
                    return networkResponse;
                })
                .catch(async () => {
                    const fallbackHtml = (await caches.match("/index.html")) || (await caches.match("/"));
                    if (fallbackHtml) return fallbackHtml;
                    throw new Error("Offline and no cached index.html available.");
                })
        );
        return;
    }

    // 3. Static Assets (JS, CSS, Fonts, Icons) — Cache-First with Network Fallback
    event.respondWith(
        caches.match(request).then(async (cachedResponse) => {
            if (cachedResponse) {
                return cachedResponse;
            }
            const networkResponse = await fetch(request);
            if (networkResponse && networkResponse.status === 200) {
                const cacheCopy = networkResponse.clone();
                caches.open(CACHE_VERSION).then((cache) => cache.put(request, cacheCopy));
            }
            return networkResponse;
        })
    );
});
