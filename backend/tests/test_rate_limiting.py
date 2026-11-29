"""
AegisAI — Rate Limiting Integration Test Suite (F-10).

Tests:
- Rate limiter storage resolution (memory:// in test/fallback, Redis in prod)
- Strict rate limiting on sensitive routes (20/minute on auth/login)
- Exceeding limit returns HTTP 429 Too Many Requests
- Limiter reset clears rate limit bucket
"""

import pytest
from fastapi.testclient import TestClient

from app.core.config.settings import settings
from app.core.middleware.rate_limiter import limiter, resolve_storage_uri


class TestRateLimiterConfiguration:
    def test_storage_uri_in_test_environment(self):
        """Test environment must use in-memory storage for test isolation."""
        uri = resolve_storage_uri()
        assert uri == "memory://"

    def test_storage_uri_fallback_when_redis_unavailable(self, monkeypatch):
        """Production environment falls back to memory:// if Redis is unreachable."""
        monkeypatch.setattr(settings, "ENVIRONMENT", "production")
        from app.core.cache import redis_client
        monkeypatch.setattr(redis_client, "get_redis", lambda: None)

        uri = resolve_storage_uri()
        assert uri == "memory://"


class TestRateLimitingEnforcement:
    def test_rate_limit_exceeded_returns_429(self, client: TestClient):
        """
        POST /api/v1/auth/login is rate-limited to 20/minute.
        Making 25 rapid requests must trigger HTTP 429 on subsequent attempts.
        """
        # Ensure clean limiter state before test
        try:
            limiter.reset()
        except Exception:
            pass

        responses = []
        for _ in range(25):
            res = client.post(
                "/api/v1/auth/login",
                json={"email": "nonexistent@aegisai.io", "password": "wrongpassword"},
            )
            responses.append(res.status_code)

        # At least one request after 20 must have returned 429
        assert 429 in responses
        assert responses[-1] == 429

        # Clean up limiter state so subsequent test suites aren't throttled
        try:
            limiter.reset()
        except Exception:
            pass
