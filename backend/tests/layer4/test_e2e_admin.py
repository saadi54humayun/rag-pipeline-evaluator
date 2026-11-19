"""
Layer 4 – E2E: Admin-only endpoints against the real database.

The test account has role=admin in the real DB.
These calls hit the real system-logs collection in MongoDB.
"""

import requests
import pytest

from tests.layer4.conftest import API


class TestE2EAdmin:
    def test_admin_logs_returns_200(self, auth_headers):
        """Admin token → GET /admin/system-logs/logs → 200."""
        resp = requests.get(
            f"{API}/admin/system-logs/logs",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.status_code == 200

    def test_admin_logs_returns_log_entries(self, auth_headers):
        """Response contains a 'logs' array (the endpoint returns a paginated wrapper)."""
        resp = requests.get(
            f"{API}/admin/system-logs/logs",
            headers=auth_headers,
            timeout=10,
        )
        body = resp.json()
        # Endpoint returns either a plain list or a paginated object {"logs": [...], "total": ...}
        if isinstance(body, list):
            pass  # plain list is fine
        else:
            assert "logs" in body
            assert isinstance(body["logs"], list)

    def test_admin_logs_no_token_returns_401(self):
        """No token → 401. Endpoint is locked."""
        resp = requests.get(f"{API}/admin/system-logs/logs", timeout=10)
        assert resp.status_code == 401
