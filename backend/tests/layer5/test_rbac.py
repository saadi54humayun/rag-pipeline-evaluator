"""Layer 5 – RBAC coverage for admin-only endpoints (system logs, user management)."""

import requests

from tests.layer4.conftest import API, TEST_EMAIL, TEST_PASSWORD, TEST_EMAIL1, TEST_PASSWORD1


LOGS_URL = f"{API}/admin/system-logs/logs"


def _login(email: str, password: str) -> str:
    resp = requests.post(
        f"{API}/auth/login",
        json={"email": email, "password": password},
        timeout=10,
    )
    assert resp.status_code == 200, f"Login failed for {email}: {resp.status_code} {resp.text}"
    token = resp.json().get("access_token")
    assert token, "No access_token returned"
    return token


def _require_secondary_user():
    if not (TEST_EMAIL1 and TEST_PASSWORD1):
        import pytest
        pytest.skip("TEST_USER_EMAIL1/TEST_USER_PASSWORD1 not set; skipping non-admin RBAC checks")


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_admin_can_access_system_logs():
    admin_token = _login(TEST_EMAIL, TEST_PASSWORD)
    resp = requests.get(
        LOGS_URL,
        params={"limit": 3},
        headers=_auth(admin_token),
        timeout=10,
    )
    assert resp.status_code == 200, f"Admin logs fetch failed: {resp.status_code} {resp.text}"
    body = resp.json()
    for key in ("logs", "total", "limit", "skip"):
        assert key in body, f"Missing '{key}' in response"
    assert isinstance(body["logs"], list)
    assert len(body["logs"]) <= 3


def test_non_admin_cannot_access_system_logs():
    _require_secondary_user()
    user_token = _login(TEST_EMAIL1, TEST_PASSWORD1)
    resp = requests.get(
        LOGS_URL,
        headers=_auth(user_token),
        timeout=10,
    )
    assert resp.status_code == 403, f"Non-admin should be forbidden: {resp.status_code} {resp.text}"


def test_missing_token_gets_401_on_system_logs():
    resp = requests.get(LOGS_URL, timeout=10)
    assert resp.status_code == 401, f"Missing token should be 401: {resp.status_code} {resp.text}"


def test_admin_can_list_users_non_admin_forbidden():
    admin_token = _login(TEST_EMAIL, TEST_PASSWORD)
    resp_admin = requests.get(
        f"{API}/admin/users",
        headers=_auth(admin_token),
        timeout=10,
    )
    assert resp_admin.status_code == 200, f"Admin users list failed: {resp_admin.status_code} {resp_admin.text}"
    body = resp_admin.json()
    for key in ("users", "total", "limit", "offset"):
        assert key in body, f"Missing '{key}' in users list response"

    _require_secondary_user()
    user_token = _login(TEST_EMAIL1, TEST_PASSWORD1)
    resp_user = requests.get(
        f"{API}/admin/users",
        headers=_auth(user_token),
        timeout=10,
    )
    assert resp_user.status_code == 403, f"Non-admin should be forbidden: {resp_user.status_code} {resp_user.text}"


def test_non_admin_cannot_update_role():
    _require_secondary_user()
    user_token = _login(TEST_EMAIL1, TEST_PASSWORD1)
    resp = requests.put(
        f"{API}/admin/users/any-id/role",
        json={"role": "admin"},
        headers=_auth(user_token),
        timeout=10,
    )
    assert resp.status_code == 403, f"Non-admin role update should be forbidden: {resp.status_code} {resp.text}"
