"""
Layer 4 – E2E: Authentication against the real database.

Uses credentials from tests/.env.test.
bcrypt verification and JWT creation all run for real.
"""

import requests
import pytest

from tests.layer4.conftest import API, TEST_EMAIL, TEST_PASSWORD


class TestE2ELogin:
    def test_valid_login_returns_200(self):
        """Correct credentials → 200."""
        resp = requests.post(
            f"{API}/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
            timeout=10,
        )
        assert resp.status_code == 200

    def test_valid_login_returns_access_token(self, login_response):
        """Response body has a non-empty access_token and token_type: bearer."""
        assert "access_token" in login_response
        assert login_response["access_token"]
        assert login_response.get("token_type", "").lower() == "bearer"

    def test_valid_login_returns_user_info(self, login_response):
        """Response echoes back the email, name, and role from the real DB record."""
        assert login_response.get("email") == TEST_EMAIL
        assert "name" in login_response
        assert "role" in login_response

    def test_user_role_is_admin(self, login_response):
        """The test account has admin role in the real database."""
        assert login_response.get("role") == "admin"

    def test_wrong_password_returns_401(self):
        """Real bcrypt mismatch → 401. No mock involved."""
        resp = requests.post(
            f"{API}/auth/login",
            json={"email": TEST_EMAIL, "password": "definitelywrong999"},
            timeout=10,
        )
        assert resp.status_code == 401

    def test_unknown_email_returns_401(self):
        """Email that doesn't exist in MongoDB → 401."""
        resp = requests.post(
            f"{API}/auth/login",
            json={"email": "nobody_exists_here@nowhere.com", "password": "x"},
            timeout=10,
        )
        assert resp.status_code == 401

    def test_token_works_on_protected_route(self, auth_headers):
        """Token from real login grants access to GET /reports/my-reports."""
        resp = requests.get(
            f"{API}/reports/my-reports",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.status_code == 200
