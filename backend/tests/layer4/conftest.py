"""
Layer 4 – real end-to-end conftest.

Reads tests/.env.test for credentials and base URL.
Logs in once per session and shares the token across all layer4 tests.
NO mocking – real HTTP, real MongoDB, real Gemini.
"""

import os
import pytest
import requests
from pathlib import Path

# ── Load .env.test ──────────────────────────────────────────────────────────
_env_path = Path(__file__).parent.parent / ".env.test"
if _env_path.exists():
    for line in _env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())

BASE_URL = os.environ.get("TEST_BASE_URL", "http://localhost:8000").rstrip("/")
TEST_EMAIL = os.environ["TEST_USER_EMAIL"]
TEST_PASSWORD = os.environ["TEST_USER_PASSWORD"]
TEST_EMAIL1 = os.environ.get("TEST_USER_EMAIL1")
TEST_PASSWORD1 = os.environ.get("TEST_USER_PASSWORD1")

API = f"{BASE_URL}/api/v1"


def _check_server_up():
    try:
        requests.get(f"{BASE_URL}/health", timeout=3)
    except requests.ConnectionError:
        pytest.exit(
            f"\n\n  Backend is NOT running at {BASE_URL}.\n"
            "  Start it first:\n"
            "    cd backend && python3.11 -m uvicorn app.main:app --host 0.0.0.0 --port 8000\n",
            returncode=1,
        )


# ── Session-scoped fixtures ─────────────────────────────────────────────────

@pytest.fixture(scope="session", autouse=True)
def verify_server():
    """Fail fast with a clear message if the backend is not running."""
    _check_server_up()


@pytest.fixture(scope="session")
def login_response():
    """POST /auth/login once and return the full response JSON."""
    resp = requests.post(
        f"{API}/auth/login",
        json={"email": TEST_EMAIL, "password": TEST_PASSWORD},
        timeout=10,
    )
    assert resp.status_code == 200, (
        f"Login failed ({resp.status_code}): {resp.text}\n"
        "Check TEST_USER_EMAIL / TEST_USER_PASSWORD in tests/.env.test"
    )
    return resp.json()


@pytest.fixture(scope="session")
def token(login_response):
    """The JWT access token for the test user."""
    return login_response["access_token"]


@pytest.fixture(scope="session")
def auth_headers(token):
    """Authorization header dict, reused by all tests."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="session")
def http(auth_headers):
    """A requests.Session pre-loaded with auth headers."""
    s = requests.Session()
    s.headers.update(auth_headers)
    return s
