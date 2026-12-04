"""
AegisAI Rate Limiter Middleware — SlowAPI Integration.

Provides per-endpoint rate limiting using SlowAPI (a FastAPI wrapper around
limits). Different limit buckets are configured for different sensitivity zones:
  - Auth endpoints: strict (20/minute) to prevent brute-force
  - AI endpoints: moderate (20/minute) due to compute cost
  - General endpoints: relaxed (100/minute)

The limiter uses the client's IP address as the key by default.
"""

import structlog
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config.settings import settings

logger = structlog.get_logger("aegis_ai.core.middleware.rate_limiter")


def resolve_storage_uri() -> str:
    """
    Resolve rate limiter storage URI.
    Uses Redis URL when reachable, otherwise falls back to memory:// with a warning.
    In testing/test environments, memory:// is used for test isolation.
    """
    if settings.ENVIRONMENT in ("test", "testing"):
        return "memory://"

    try:
        from app.core.cache.redis_client import get_redis

        r = get_redis()
        if r:
            logger.info("rate_limiter_storage_redis", url=settings.REDIS_URL.split("@")[-1])
            return settings.REDIS_URL
    except Exception as e:
        logger.warning("rate_limiter_redis_check_failed", error=str(e))

    logger.warning("rate_limiter_storage_fallback_to_memory")
    return "memory://"


# ---------------------------------------------------------------------------
# Global Limiter — import this instance in router files
# ---------------------------------------------------------------------------
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[settings.RATE_LIMIT_DEFAULT],
    storage_uri=resolve_storage_uri(),
    strategy="fixed-window",
)


def user_incident_rate_key(request) -> str:
    """Rate-limit key scoped per authenticated user + incident_id (with IP fallback)."""
    incident_id = request.path_params.get("incident_id", "global")
    auth_header = request.headers.get("authorization", "")
    user_ident = get_remote_address(request)
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1].strip()
        try:
            from app.core.security.jwt import decode_token

            payload = decode_token(token)
            if payload and payload.get("sub") is not None:
                user_ident = f"user:{payload['sub']}"
        except Exception:
            pass
    return f"{user_ident}:inc:{incident_id}"
