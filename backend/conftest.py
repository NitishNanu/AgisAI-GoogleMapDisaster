"""
Root conftest for AegisAI backend.
Ensures test environment variables (SECRET_KEY, ENVIRONMENT, DATABASE_URL)
are initialized before any module-level settings or fixtures are imported.
"""

import os
import sys

# Ensure backend root is on sys.path
backend_dir = os.path.dirname(os.path.abspath(__file__))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

os.environ.setdefault("ENVIRONMENT", "testing")
os.environ.setdefault("SECRET_KEY", "test_secret_key_32_characters_minimum_len")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

# Re-export fixtures from tests/conftest.py
try:
    from tests.conftest import *  # noqa: F401, F403
except ImportError:
    pass

from unittest.mock import MagicMock, patch
import pytest

@pytest.fixture
def mocker():
    class SimpleMocker:
        MagicMock = MagicMock

        def __init__(self):
            self._patches = []

        def patch(self, *args, **kwargs):
            p = patch(*args, **kwargs)
            m = p.start()
            self._patches.append(p)
            return m

        def stopall(self):
            for p in reversed(self._patches):
                try:
                    p.stop()
                except Exception:
                    pass

    m = SimpleMocker()
    yield m
    m.stopall()

