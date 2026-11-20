"""
Shared fixtures for all tests.

- Provides a FastAPI TestClient with mocked database and LLM calls.
- Sets dummy environment variables so no real API keys are needed.
"""

import os
import sys
import pytest
from unittest.mock import MagicMock, patch

# Make sure the backend package is importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ── Patch heavy external dependencies BEFORE importing the app ─────────────
# Patch google.generativeai so no real Gemini calls happen at import time
genai_mock = MagicMock()
genai_mock.configure = MagicMock()
genai_mock.GenerativeModel = MagicMock(return_value=MagicMock())
sys.modules.setdefault("google.generativeai", genai_mock)
sys.modules.setdefault("google", MagicMock(generativeai=genai_mock))

# Patch groq
groq_mock = MagicMock()
sys.modules.setdefault("groq", groq_mock)

# Patch selenium and all submodules used by bioragent_answers / bioragent_scrape
_selenium_mock = MagicMock()
sys.modules.setdefault("selenium", _selenium_mock)
sys.modules.setdefault("selenium.webdriver", MagicMock())
sys.modules.setdefault("selenium.webdriver.common", MagicMock())
sys.modules.setdefault("selenium.webdriver.common.by", MagicMock())
sys.modules.setdefault("selenium.webdriver.support", MagicMock())
sys.modules.setdefault("selenium.webdriver.support.ui", MagicMock())
sys.modules.setdefault("selenium.webdriver.support.expected_conditions", MagicMock())
sys.modules.setdefault("selenium.webdriver.chrome", MagicMock())
sys.modules.setdefault("selenium.webdriver.chrome.service", MagicMock())
sys.modules.setdefault("selenium.common", MagicMock())
sys.modules.setdefault("selenium.common.exceptions", MagicMock())


# ── Dummy env vars ──────────────────────────────────────────────────────────
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("GROQ_API_KEY", "test-groq-key")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-for-testing-only")
os.environ.setdefault("MONGO_URI", "mongodb://localhost:27017")
os.environ.setdefault("DATABASE_NAME", "rag_evaluator_test")
# Some developer shells use DEBUG=release; tests require a Pydantic boolean.
os.environ["DEBUG"] = "false"
os.environ.setdefault("SMTP_HOST", "smtp.gmail.com")
os.environ.setdefault("SMTP_PORT", "465")
os.environ.setdefault("SMTP_SECURE", "true")
os.environ.setdefault("SMTP_USER", "test-sender@example.com")
os.environ.setdefault("SMTP_PASS", "test-app-password")
os.environ.setdefault("MAIL_FROM", "RAG Pipeline Evaluator <test-sender@example.com>")


@pytest.fixture(scope="session")
def app():
    """Create the FastAPI app with mocked DB connection."""
    with patch("app.database.connection.db_manager.connect"), \
         patch("app.database.connection.db_manager.disconnect"):
        from app.main import app as fastapi_app
        yield fastapi_app


@pytest.fixture(scope="session")
def client(app):
    """Synchronous TestClient for the app."""
    from fastapi.testclient import TestClient
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest.fixture
def auth_headers(client):
    """
    Returns an Authorization header for a developer-role JWT.
    We sign a token directly so no real DB is needed.
    """
    from app.core.security import create_access_token
    token = create_access_token(
        data={"sub": "test-user-id", "email": "test@example.com", "role": "developer"}
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(client):
    """Admin-role JWT headers."""
    from app.core.security import create_access_token
    token = create_access_token(
        data={"sub": "admin-user-id", "email": "admin@example.com", "role": "admin"}
    )
    return {"Authorization": f"Bearer {token}"}


# ── Section banner hooks ────────────────────────────────────────────────────
# These print a clear header in the terminal each time a new test file or
# test class starts, so you always know what is being tested.

_pytest_config = None  # captured during configure so hooks can reach it

def pytest_configure(config):
    global _pytest_config
    _pytest_config = config


_FILE_LABELS: dict = {
    "test_health.py":             "Server Reachability",
    "test_auth.py":               "Authentication & Validation",
    "test_rbac.py":               "Role-Based Access Control",
    "test_validation.py":         "Input Validation & Injection Protection",
    "test_reports.py":            "Evaluation Reports CRUD (failure cases)",
    "test_register_flow.py":      "User Registration Flow",
    "test_login_flow.py":         "User Login Flow",
    "test_rag_evaluate_happy.py": "RAG Evaluation – Happy Path",
    "test_reports_happy.py":      "Reports CRUD – Happy Path",
}

_section_state: dict = {"last_file": None, "last_class": None}


def pytest_runtest_logstart(nodeid: str, location: tuple) -> None:
    """Print a section banner whenever the test file or class changes."""
    if _pytest_config is None:
        return
    tr = _pytest_config.pluginmanager.get_plugin("terminalreporter")
    if tr is None:
        return

    parts = nodeid.split("::")
    current_file = parts[0]                              # e.g. tests/layer2/test_health.py
    current_class = parts[1] if len(parts) >= 3 else None  # e.g. TestHealth

    file_name = os.path.basename(current_file)
    label = _FILE_LABELS.get(file_name, file_name)

    if "layer2" in current_file:
        layer_tag = "LAYER 2 – Failure / Rejection Tests"
    elif "layer3" in current_file:
        layer_tag = "LAYER 3 – Happy Path Tests"
    else:
        layer_tag = "Tests"

    if current_file != _section_state["last_file"]:
        _section_state["last_file"] = current_file
        _section_state["last_class"] = current_class
        tr.write_line("")
        tr.write_sep("═", f" {layer_tag}  ▶  {label} ", bold=True, cyan=True)
        if current_class:
            tr.write_line(f"  ▶ Testing: {current_class}", bold=True)
    elif current_class != _section_state["last_class"]:
        _section_state["last_class"] = current_class
        if current_class:
            tr.write_line("")
            tr.write_line(f"  ▶ Testing: {current_class}", bold=True)
