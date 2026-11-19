"""
Layer 5 – Login test cases (real HTTP, no mocks).
Relies on credentials in tests/.env.test.
"""

import requests
import pytest

from tests.layer4.conftest import API, TEST_EMAIL, TEST_PASSWORD


class TestLogin:
    def test_valid_login_returns_token_and_user(self):
        resp = requests.post(
            f"{API}/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
            timeout=10,
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body.get("access_token")
        assert body.get("token_type", "").lower() == "bearer"
        assert body.get("email") == TEST_EMAIL
        assert body.get("role")

    def test_wrong_password_returns_401(self):
        resp = requests.post(
            f"{API}/auth/login",
            json={"email": TEST_EMAIL, "password": "wrong-password-999"},
            timeout=10,
        )
        assert resp.status_code == 401

    def test_unknown_email_returns_401(self):
        resp = requests.post(
            f"{API}/auth/login",
            json={"email": "no.such.user@example.com", "password": "irrelevant"},
            timeout=10,
        )
        assert resp.status_code == 401

    @pytest.mark.parametrize(
        "payload",
        [
            {"email": TEST_EMAIL},
            {"password": TEST_PASSWORD},
            {},
        ],
    )
    def test_missing_required_field_returns_422(self, payload):
        resp = requests.post(
            f"{API}/auth/login",
            json=payload,
            timeout=10,
        )
        assert resp.status_code == 422

    def test_token_allows_access_to_protected_route(self):
        login = requests.post(
            f"{API}/auth/login",
            json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
            timeout=10,
        )
        assert login.status_code == 200
        token = login.json().get("access_token")
        assert token

        resp = requests.get(
            f"{API}/reports/my-reports",
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        assert resp.status_code == 200
