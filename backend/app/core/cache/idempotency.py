"""
AegisAI Core — Resilient Scoped Idempotency Cache.

Provides idempotency key storage with Redis primary (24-hour / 86400s TTL)
and a bounded in-memory fallback with TTL-based and LRU eviction when Redis is unreachable.

Keys are scoped by (user_id, http_method, path, request_body_hash).
Enforces payload consistency (HTTP 409 on body mismatch) and cross-user isolation.
"""

import collections
import hashlib
import json
import time
from typing import Any

from fastapi import HTTPException, status
import structlog

from app.core.cache.redis_client import get_redis

logger = structlog.get_logger("aegis_ai.core.cache.idempotency")


def compute_body_hash(body: Any) -> str:
    """Compute deterministic SHA-256 hash of a request body."""
    if body is None:
        raw = b""
    elif isinstance(body, bytes):
        raw = body
    elif isinstance(body, str):
        raw = body.encode("utf-8")
    elif isinstance(body, (dict, list)):
        raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    else:
        raw = str(body).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class IdempotencyManager:
    """
    Manages idempotency caching with Redis primary storage (24-hour / 86400s TTL)
    and a resilient bounded in-memory fallback with TTL eviction.
    """

    def __init__(self, default_ttl_seconds: int = 86400, max_in_memory_items: int = 1000) -> None:
        self.default_ttl = default_ttl_seconds
        self.max_items = max_in_memory_items
        # In-memory store: internal_key -> (expiry_timestamp, record_dict)
        self._memory_cache: collections.OrderedDict[str, tuple[float, dict[str, Any]]] = collections.OrderedDict()

    def _evict_expired(self, now: float | None = None) -> None:
        """Evict expired entries from in-memory cache."""
        now = now if now is not None else time.time()
        expired_keys = [
            k for k, (expiry, _) in self._memory_cache.items()
            if now >= expiry
        ]
        for k in expired_keys:
            self._memory_cache.pop(k, None)

    def _scope_key(self, user_id: Any, method: str, path: str, key: str) -> str:
        clean_path = path.strip().rstrip("/")
        clean_method = method.upper().strip()
        return f"{user_id}:{clean_method}:{clean_path}:{key}"

    def _get_raw(self, storage_key: str) -> dict[str, Any] | None:
        redis_client = get_redis()
        if redis_client:
            try:
                cached = redis_client.get(f"aegis:idempotency:{storage_key}")
                if cached:
                    if isinstance(cached, bytes):
                        cached = cached.decode("utf-8")
                    return json.loads(cached)
            except Exception as e:
                logger.warning("idempotency_redis_read_failed", error=str(e))

        self._evict_expired()
        if storage_key in self._memory_cache:
            expiry, data = self._memory_cache[storage_key]
            if time.time() < expiry:
                self._memory_cache.move_to_end(storage_key)
                return data
            else:
                self._memory_cache.pop(storage_key, None)
        return None

    def _set_raw(self, storage_key: str, data: dict[str, Any], ttl_seconds: int | None = None) -> None:
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        redis_client = get_redis()
        stored_in_redis = False

        if redis_client:
            try:
                redis_client.set(f"aegis:idempotency:{storage_key}", json.dumps(data), ex=ttl)
                stored_in_redis = True
            except Exception as e:
                logger.warning("idempotency_redis_write_failed", error=str(e))

        if not stored_in_redis:
            now = time.time()
            self._evict_expired(now)
            while len(self._memory_cache) >= self.max_items:
                self._memory_cache.popitem(last=False)
            self._memory_cache[storage_key] = (now + ttl, data)

    def check_and_get(
        self,
        key: str,
        user_id: Any,
        method: str,
        path: str,
        body: Any = None,
    ) -> dict[str, Any] | None:
        """
        Check for an existing idempotency record scoped by (user_id, method, path, key).
        
        - If key exists with different body_hash -> raises HTTPException(409)
        - If key was registered by a DIFFERENT user -> returns None (isolated; prevents cross-user leaks)
        - If matching record exists -> returns response_data
        - If not found -> returns None
        """
        current_body_hash = compute_body_hash(body)
        scoped_key = self._scope_key(user_id, method, path, key)

        # 1. Check scoped key
        record = self._get_raw(scoped_key)
        if record:
            if record.get("body_hash") != current_body_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key reused with different request payload.",
                )
            return record.get("response_data")

        # 2. Check global/raw key for cross-user collision or payload mismatch
        raw_record = self._get_raw(f"global:{key}")
        if raw_record:
            # If registered under a different user, isolate: do NOT return their response
            if str(raw_record.get("user_id")) != str(user_id):
                return None
            if raw_record.get("body_hash") != current_body_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Idempotency key reused with different request payload.",
                )
            return raw_record.get("response_data")

        return None

    def store_scoped(
        self,
        key: str,
        user_id: Any,
        method: str,
        path: str,
        response_data: dict[str, Any],
        body: Any = None,
        ttl_seconds: int | None = None,
    ) -> None:
        """
        Store an idempotency record with 24-hr (86400s) default TTL.
        """
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        body_hash = compute_body_hash(body)
        scoped_key = self._scope_key(user_id, method, path, key)
        record = {
            "user_id": user_id,
            "method": method.upper(),
            "path": path.strip().rstrip("/"),
            "body_hash": body_hash,
            "response_data": response_data,
        }
        self._set_raw(scoped_key, record, ttl_seconds=ttl)
        self._set_raw(f"global:{key}", record, ttl_seconds=ttl)

    def get(self, key: str) -> dict[str, Any] | None:
        """Backward-compatible raw get."""
        record = self._get_raw(key)
        if record and isinstance(record, dict) and "response_data" in record:
            return record["response_data"]
        return record

    def set(self, key: str, data: dict[str, Any], ttl_seconds: int | None = None) -> None:
        """Backward-compatible raw set with default 24-hr TTL."""
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        self._set_raw(key, data, ttl_seconds=ttl)

    def clear(self) -> None:
        """Clear local in-memory store (used in test fixtures)."""
        self._memory_cache.clear()


# Process-wide singleton (default 24h TTL = 86400s)
idempotency_manager = IdempotencyManager(default_ttl_seconds=86400, max_in_memory_items=1000)
