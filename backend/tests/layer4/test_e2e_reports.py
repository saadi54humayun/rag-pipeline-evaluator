"""
Layer 4 – E2E: Full Reports CRUD cycle against real MongoDB.

Flow:
  1. Save a report → get a real report_id from MongoDB
  2. Verify it appears in /my-reports list
  3. Fetch its full detail by ID
  4. Update the report name
  5. Delete it (cleanup — leaves no test data in your DB)

All five steps build on each other using a session-scoped report_id fixture.
"""

import requests
import pytest

from tests.layer4.conftest import API

# Static payload — not from a real RAG call, just valid shape
_REPORT_PAYLOAD = {
    "report_name": "E2E Test Report – Auto Cleanup",
    "query": "What is machine learning?",
    "context": "Machine learning is a subset of artificial intelligence.",
    "llm_output": "Machine learning is a type of AI that learns from data.",
    "aggregate_metrics": {
        "faithfulness_rate": 1.0,
        "hallucination_rate": 0.0,
        "inferred_rate": 0.0,
        "extrapolated_rate": 0.0,
        "precision": 1.0,
        "recall": 1.0,
        "f1_score": 1.0,
        "total_sentences": 1,
        "faithful_count": 1,
        "hallucination_count": 0,
        "inferred_count": 0,
        "extrapolated_count": 0,
    },
    "sentence_evaluations": [
        {
            "sentence_number": 1,
            "sentence_text": "Machine learning is a type of AI that learns from data.",
            "classification": "faithful",
            "justification": "Directly supported by context.",
            "supporting_chunk": "Machine learning is a subset of artificial intelligence.",
        }
    ],
    "tags": ["e2e-test", "auto-cleanup"],
    "notes": "Created by Layer 4 E2E test suite — will be deleted after test run.",
}

_UPDATED_REPORT_NAME = "E2E Test Report – Updated Name"


@pytest.fixture(scope="module")
def saved_report_id(auth_headers):
    """
    Save a report at the start of this module, yield its ID, then delete it.
    This guarantees cleanup even if tests fail mid-way.
    """
    resp = requests.post(
        f"{API}/reports/save",
        json=_REPORT_PAYLOAD,
        headers=auth_headers,
        timeout=10,
    )
    assert resp.status_code == 201, f"Could not save test report: {resp.text}"
    report_id = resp.json()["report_id"]

    yield report_id

    # Cleanup — always runs even if tests fail
    requests.delete(
        f"{API}/reports/report/{report_id}",
        headers=auth_headers,
        timeout=10,
    )


class TestE2ESaveReport:
    def test_save_returns_201(self, auth_headers):
        """POST /reports/save with valid payload → 201."""
        resp = requests.post(
            f"{API}/reports/save",
            json={**_REPORT_PAYLOAD, "report_name": "E2E Save Check (cleanup below)"},
            headers=auth_headers,
            timeout=10,
        )
        assert resp.status_code == 201
        # Clean up this extra report
        rid = resp.json().get("report_id")
        if rid:
            requests.delete(f"{API}/reports/report/{rid}", headers=auth_headers, timeout=10)

    def test_save_returns_report_id(self, saved_report_id):
        """report_id from save is a non-empty string."""
        assert isinstance(saved_report_id, str)
        assert len(saved_report_id) > 0

    def test_save_returns_message(self, auth_headers):
        """Response body includes a 'message' field."""
        resp = requests.post(
            f"{API}/reports/save",
            json={**_REPORT_PAYLOAD, "report_name": "E2E Message Check (cleanup below)"},
            headers=auth_headers,
            timeout=10,
        )
        body = resp.json()
        assert "message" in body
        rid = body.get("report_id")
        if rid:
            requests.delete(f"{API}/reports/report/{rid}", headers=auth_headers, timeout=10)


class TestE2EListReports:
    def test_list_returns_200(self, auth_headers):
        """GET /reports/my-reports → 200."""
        resp = requests.get(f"{API}/reports/my-reports", headers=auth_headers, timeout=10)
        assert resp.status_code == 200

    def test_list_returns_array(self, auth_headers):
        """Response is a JSON array."""
        resp = requests.get(f"{API}/reports/my-reports", headers=auth_headers, timeout=10)
        assert isinstance(resp.json(), list)

    def test_saved_report_appears_in_list(self, auth_headers, saved_report_id):
        """The report we just saved shows up in the listing."""
        resp = requests.get(f"{API}/reports/my-reports", headers=auth_headers, timeout=10)
        ids = [r["report_id"] for r in resp.json()]
        assert saved_report_id in ids, (
            f"Saved report {saved_report_id} not found in list. Got: {ids[:5]}"
        )


class TestE2EGetReportDetail:
    def test_get_detail_returns_200(self, auth_headers, saved_report_id):
        """GET /reports/report/<id> for our own report → 200."""
        resp = requests.get(
            f"{API}/reports/report/{saved_report_id}",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.status_code == 200

    def test_detail_contains_correct_report_name(self, auth_headers, saved_report_id):
        """Fetched detail has the report_name we saved."""
        resp = requests.get(
            f"{API}/reports/report/{saved_report_id}",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.json()["report_name"] == _REPORT_PAYLOAD["report_name"]

    def test_detail_contains_query(self, auth_headers, saved_report_id):
        """Fetched detail contains the original query."""
        resp = requests.get(
            f"{API}/reports/report/{saved_report_id}",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.json()["query"] == _REPORT_PAYLOAD["query"]

    def test_nonexistent_report_returns_404(self, auth_headers):
        """Fetching a made-up ID → 404."""
        resp = requests.get(
            f"{API}/reports/report/000000000000000000000000",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.status_code in (404, 422)  # 422 if ID format is invalid


class TestE2EUpdateReport:
    def test_update_report_name_returns_200(self, auth_headers, saved_report_id):
        """PATCH /reports/report/<id> with a new name → 200."""
        resp = requests.patch(
            f"{API}/reports/report/{saved_report_id}",
            json={"report_name": _UPDATED_REPORT_NAME},
            headers=auth_headers,
            timeout=10,
        )
        assert resp.status_code == 200

    def test_updated_name_is_persisted(self, auth_headers, saved_report_id):
        """After PATCH, fetching the detail returns the updated name."""
        # Update first
        requests.patch(
            f"{API}/reports/report/{saved_report_id}",
            json={"report_name": _UPDATED_REPORT_NAME},
            headers=auth_headers,
            timeout=10,
        )
        # Then verify
        resp = requests.get(
            f"{API}/reports/report/{saved_report_id}",
            headers=auth_headers,
            timeout=10,
        )
        assert resp.json()["report_name"] == _UPDATED_REPORT_NAME
