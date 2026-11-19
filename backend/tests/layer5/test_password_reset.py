"""
Layer 5 – Password reset via OTP.
Requires ENABLE_TEST_OTP_ENDPOINT=1 (or settings.debug=True) so we can read OTPs from /auth/test/otp.
Uses real HTTP calls against the running backend (no monkeypatching).
"""

import uuid
import pytest
import requests

from tests.layer4.conftest import API


@pytest.fixture(scope="session", autouse=True)
def ensure_debug_endpoint_enabled():
    """Skip the suite if the test OTP endpoint is disabled on the backend."""
    resp = requests.get(
        f"{API}/auth/test/otp",
        params={"email": "probe@example.com"},
        timeout=10,
    )
    detail = None
    try:
        detail = resp.json().get("detail")
    except Exception:
        detail = None

    if resp.status_code == 404 and detail == "Test OTP endpoint disabled":
        pytest.skip(
            "ENABLE_TEST_OTP_ENDPOINT=1 (or settings.debug=True) is required on the backend to fetch OTPs."
        )


def _new_email() -> str:
    return f"pwreset+{uuid.uuid4().hex}@example.com"


def _register(email: str, password: str) -> None:
    resp = requests.post(
        f"{API}/auth/register",
        json={"name": "PW Reset Tester", "email": email, "password": password},
        timeout=10,
    )
    assert resp.status_code == 200, f"Register failed: {resp.status_code} {resp.text}"


def _fetch_otp(email: str) -> str:
    resp = requests.get(
        f"{API}/auth/test/otp",
        params={"email": email},
        timeout=10,
    )
    assert resp.status_code == 200, f"OTP fetch failed: {resp.status_code} {resp.text}"
    body = resp.json()
    assert "otp" in body, f"OTP not present in response: {body}"
    return body["otp"]


def _verify_registration(email: str, otp: str) -> None:
    resp = requests.post(
        f"{API}/auth/verify-otp",
        json={"email": email, "otp": otp},
        timeout=10,
    )
    assert resp.status_code == 200, f"Verify failed: {resp.status_code} {resp.text}"


def _forgot(email: str):
    return requests.post(
        f"{API}/auth/forgot-password",
        json={"email": email},
        timeout=10,
    )


def _reset(email: str, otp: str, new_password: str):
    return requests.post(
        f"{API}/auth/reset-password",
        json={"email": email, "otp": otp, "new_password": new_password},
        timeout=10,
    )


def _login(email: str, password: str):
    return requests.post(
        f"{API}/auth/login",
        json={"email": email, "password": password},
        timeout=10,
    )


def test_request_reset_for_existing_email_returns_200_and_sets_otp():
    email = _new_email()
    password = "Startpass!123"

    _register(email, password)
    reg_otp = _fetch_otp(email)
    _verify_registration(email, reg_otp)

    resp = _forgot(email)
    assert resp.status_code == 200, resp.text

    reset_otp = _fetch_otp(email)
    assert reset_otp


def test_request_reset_for_unknown_email_returns_generic_200():
    email = _new_email()
    resp = _forgot(email)
    assert resp.status_code == 200, resp.text


def test_reset_with_valid_otp_changes_password_and_allows_login():
    email = _new_email()
    old_pw = "Startpass!123"
    new_pw = "Newpass!456"

    _register(email, old_pw)
    reg_otp = _fetch_otp(email)
    _verify_registration(email, reg_otp)

    resp = _forgot(email)
    assert resp.status_code == 200, resp.text
    otp = _fetch_otp(email)

    reset = _reset(email, otp, new_pw)
    assert reset.status_code == 200, reset.text

    login_old = _login(email, old_pw)
    assert login_old.status_code == 401

    login_new = _login(email, new_pw)
    assert login_new.status_code == 200
    assert login_new.json().get("access_token")


def test_reset_with_invalid_otp_returns_400():
    email = _new_email()
    pw = "Startpass!123"

    _register(email, pw)
    reg_otp = _fetch_otp(email)
    _verify_registration(email, reg_otp)

    _forgot(email)
    wrong_otp = "000000"

    resp = _reset(email, wrong_otp, "Newpass!456")
    assert resp.status_code in (400, 401), resp.text


def test_reset_with_empty_password_returns_422():
    email = _new_email()
    pw = "Startpass!123"

    _register(email, pw)
    reg_otp = _fetch_otp(email)
    _verify_registration(email, reg_otp)

    _forgot(email)
    otp = _fetch_otp(email)

    resp = _reset(email, otp, "")
    assert resp.status_code == 422, resp.text
