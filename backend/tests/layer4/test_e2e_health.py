"""
Layer 4 – E2E: Server health checks.
No auth needed — just confirms the backend is alive.
"""

import requests
import pytest

from tests.layer4.conftest import BASE_URL


class TestE2EHealth:
    def test_root_returns_200(self):
        """GET / → 200. Server is up."""
        resp = requests.get(f"{BASE_URL}/", timeout=5)
        assert resp.status_code == 200

    def test_health_endpoint_returns_healthy(self):
        """GET /health → 200 with a status field."""
        resp = requests.get(f"{BASE_URL}/health", timeout=5)
        assert resp.status_code == 200
        body = resp.json()
        assert "status" in body
        assert body["status"] in ("ok", "healthy")
