import sys
import os
import time

from typing import Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Prevent regular tests from inheriting operational Redis settings.
if os.getenv("LITSEARCH_LIVE_TESTS") != "1":
    os.environ["REDIS_URL"] = "redis://127.0.0.1:1/0"
    os.environ["ARQ_REDIS_URL"] = "redis://127.0.0.1:1/0"

import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def ss_pagination_redis(client, monkeypatch):
    class FakeRedis:
        def __init__(self) -> None:
            self.data: dict[str, str] = {}

        async def get(self, key: str):
            return self.data.get(key)

        async def set(
            self,
            key: str,
            value: str,
            ex: int | None = None,
            xx: bool = False,
            nx: bool = False,
        ):
            if xx and key not in self.data:
                return None

            if nx and key in self.data:
                return None

            self.data[key] = value
            return True

    redis = FakeRedis()

    monkeypatch.setattr(
        client.app.state,
        "redis",
        redis,
        raising=False,
    )

    return redis


def _safe_year(v: Any) -> int | None:
    try:
        if v is None or str(v).strip() == "":
            return None
        return int(v)
    except Exception:
        return None


def _nonempty(s: Any) -> bool:
    return bool(str(s or "").strip())


def _wait_brief() -> None:
    # Kleine pauze om rate limits iets te ontzien tijdens test runs
    time.sleep(float(os.getenv("TEST_SLEEP_SECONDS", "0.15")))