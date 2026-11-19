"""Layer 5 – Registration + OTP end-to-end tests using the debug OTP endpoint."""

import uuid

import pytest
import requests

from tests.layer4.conftest import API


@pytest.fixture(scope="session", autouse=True)
def ensure_debug_endpoint_enabled():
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
    return f"otp.test+{uuid.uuid4().hex}@example.com"


def _register(email: str, password: str) -> None:
    resp = requests.post(
        f"{API}/auth/register",
        json={"name": "OTP Tester", "email": email, "password": password},
        timeout=10,
    )
    assert resp.status_code == 200, f"Register failed: {resp.status_code} {resp.text}"


def _fetch_otp(email: str) -> str:
    resp = requests.get(
        f"{API}/auth/test/otp",
        params={"email": email},
        timeout=10,
    )
    if resp.status_code == 404 and resp.json().get("detail") == "Test OTP endpoint disabled":
        pytest.skip(
            "ENABLE_TEST_OTP_ENDPOINT=1 (or settings.debug=True) is required on the backend to fetch OTPs."
        )
    assert resp.status_code == 200, f"OTP fetch failed: {resp.status_code} {resp.text}"
    body = resp.json()
    assert "otp" in body, f"OTP not present in response: {body}"
    return body["otp"]


def _verify(email: str, otp: str):
    return requests.post(
        f"{API}/auth/verify-otp",
        json={"email": email, "otp": otp},
        timeout=10,
    )


def test_register_and_verify_with_otp():
    email = _new_email()
    password = "Testpass!123"

    _register(email, password)
    otp = _fetch_otp(email)

    resp = _verify(email, otp)
    assert resp.status_code == 200, f"Verify failed: {resp.status_code} {resp.text}"
    body = resp.json()
    assert body.get("access_token")
    assert body.get("token_type", "").lower() == "bearer"
    assert body.get("email") == email


def test_wrong_otp_is_rejected():
    email = _new_email()
    password = "Testpass!123"

    _register(email, password)
    real_otp = _fetch_otp(email)
    wrong_otp = "000000" if real_otp != "000000" else "111111"

    resp = _verify(email, wrong_otp)
    assert resp.status_code == 400, f"Wrong OTP should be rejected: {resp.status_code} {resp.text}"


def test_duplicate_email_registration_fails():
    email = _new_email()
    password = "Testpass!123"

    _register(email, password)
    otp = _fetch_otp(email)
    first_verify = _verify(email, otp)
    assert first_verify.status_code == 200, f"First verify failed: {first_verify.status_code} {first_verify.text}"

    second_register = requests.post(
        f"{API}/auth/register",
        json={"name": "OTP Tester", "email": email, "password": password},
        timeout=10,
    )
    assert second_register.status_code == 400, (
        f"Duplicate registration should fail: {second_register.status_code} {second_register.text}"
    )


def test_resend_otp_allows_verification():
    email = _new_email()
    password = "Testpass!123"

    _register(email, password)
    _fetch_otp(email)  # initial OTP exists but we will use the resent one

    resend = requests.post(
        f"{API}/auth/resend-otp",
        json={"email": email},
        timeout=10,
    )
    assert resend.status_code == 200, f"Resend failed: {resend.status_code} {resend.text}"

    new_otp = _fetch_otp(email)
    verify = _verify(email, new_otp)
    assert verify.status_code == 200, f"Verify with resent OTP failed: {verify.status_code} {verify.text}"


def test_verify_without_registration_fails():
    email = _new_email()
    resp = _verify(email, "123456")
    assert resp.status_code == 400, f"Verify without registration should fail: {resp.status_code} {resp.text}"
