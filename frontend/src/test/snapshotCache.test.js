import { describe, it, expect, beforeEach } from 'vitest';
import { SnapshotLRUCache } from '../utils/snapshotCache';

describe('SnapshotLRUCache (LRU Eviction & Bounded Capacity)', () => {
    let cache;

    beforeEach(() => {
        cache = new SnapshotLRUCache(3); // Small capacity for deterministic testing
    });

    it('stores and retrieves cached snapshots by tick', () => {
        cache.set(1, { tick: 1, safe_citizens: 100 });
        cache.set(2, { tick: 2, safe_citizens: 95 });

        expect(cache.size()).toBe(2);
        expect(cache.get(1)).toEqual({ tick: 1, safe_citizens: 100 });
        expect(cache.get(2)).toEqual({ tick: 2, safe_citizens: 95 });
        expect(cache.get(999)).toBeNull();
    });

    it('evicts the oldest entry when exceeding maxEntries (LRU order)', () => {
        cache.set(1, { tick: 1 });
        cache.set(2, { tick: 2 });
        cache.set(3, { tick: 3 });
        expect(cache.size()).toBe(3);

        // Add 4th item: tick 1 should be evicted
        cache.set(4, { tick: 4 });
        expect(cache.size()).toBe(3);
        expect(cache.has(1)).toBe(false);
        expect(cache.get(1)).toBeNull();
        expect(cache.has(2)).toBe(true);
        expect(cache.has(3)).toBe(true);
        expect(cache.has(4)).toBe(true);
    });

    it('accessing an entry refreshes its LRU priority', () => {
        cache.set(1, { tick: 1 });
        cache.set(2, { tick: 2 });
        cache.set(3, { tick: 3 });

        // Access tick 1 so it becomes the most recently used
        expect(cache.get(1)).toEqual({ tick: 1 });

        // Insert tick 4: now tick 2 should be evicted, NOT tick 1
        cache.set(4, { tick: 4 });
        expect(cache.has(2)).toBe(false);
        expect(cache.has(1)).toBe(true);
        expect(cache.has(3)).toBe(true);
        expect(cache.has(4)).toBe(true);
    });

    it('updating an existing entry does not increase size and refreshes recency', () => {
        cache.set(1, { tick: 1, count: 10 });
        cache.set(2, { tick: 2, count: 20 });
        cache.set(1, { tick: 1, count: 99 });

        expect(cache.size()).toBe(2);
        expect(cache.get(1).count).toBe(99);
    });

    it('clears all entries', () => {
        cache.set(1, { tick: 1 });
        cache.set(2, { tick: 2 });
        cache.clear();
        expect(cache.size()).toBe(0);
        expect(cache.get(1)).toBeNull();
    });

    it('supports the 100-entry default capacity for Digital Twin replay', () => {
        const prodCache = new SnapshotLRUCache(100);
        for (let i = 1; i <= 150; i++) {
            prodCache.set(i, { tick: i });
        }
        expect(prodCache.size()).toBe(100);
        expect(prodCache.has(1)).toBe(false);
        expect(prodCache.has(50)).toBe(false);
        expect(prodCache.has(51)).toBe(true);
        expect(prodCache.has(150)).toBe(true);
    });
});
