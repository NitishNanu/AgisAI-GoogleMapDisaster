/**
 * AegisAI Bounded In-Memory LRU Snapshot Cache
 * 
 * Caches up to maxEntries (default 100) Digital Twin simulation snapshots.
 * Automatically evicts the least recently used entry when capacity is reached.
 */
export class SnapshotLRUCache {
    constructor(maxEntries = 100) {
        this.maxEntries = maxEntries;
        this.cache = new Map();
    }

    get(tick) {
        if (!this.cache.has(tick)) return null;
        const val = this.cache.get(tick);
        // Refresh LRU ordering by deleting and re-inserting
        this.cache.delete(tick);
        this.cache.set(tick, val);
        return val;
    }

    set(tick, snapshot) {
        if (this.cache.has(tick)) {
            this.cache.delete(tick);
        } else if (this.cache.size >= this.maxEntries) {
            // Evict oldest entry (first key in Map insertion order)
            const oldestKey = this.cache.keys().next().value;
            this.cache.delete(oldestKey);
        }
        this.cache.set(tick, snapshot);
    }

    has(tick) {
        return this.cache.has(tick);
    }

    size() {
        return this.cache.size;
    }

    clear() {
        this.cache.clear();
    }
}

export default SnapshotLRUCache;
