"""
Layer 4 – E2E: RAG evaluation against the real Gemini API.

⚠ This calls Gemini – expect ~10 seconds per test and real API quota usage.
The payload is a small, deterministic example so Gemini always has enough
context to make a clear faithful/hallucinated judgement.
"""

import requests
import pytest

from tests.layer4.conftest import API

# Small deterministic payload — easy for the model to evaluate
_PAYLOAD = {
    "query": "What did the fox do?",
    "context": (
        "A quick brown fox named Vixey jumped over a lazy dog named Frodo. "
        "Frodo did not even open his eyes. "
        "After the jump, Vixey ran into the nearby forest."
    ),
    "llm_output": (
        "The quick brown fox, Vixey, jumped over Frodo the lazy dog. "
        "After jumping, the fox ran into the forest."
    ),
}


@pytest.fixture(scope="class")
def rag_response(auth_headers):
    """Call /rag/evaluate once and share the result across the class."""
    resp = requests.post(
        f"{API}/rag/evaluate",
        json=_PAYLOAD,
        headers=auth_headers,
        timeout=60,   # Gemini can be slow
    )
    return resp


class TestE2ERAGEvaluate:
    def test_returns_200(self, rag_response):
        """Valid payload + real Gemini call → 200."""
        assert rag_response.status_code == 200, (
            f"RAG evaluate failed: {rag_response.text}"
        )

    def test_response_has_aggregate_metrics(self, rag_response):
        """Response body contains aggregate_metrics object."""
        body = rag_response.json()
        assert "aggregate_metrics" in body
        assert body["aggregate_metrics"] is not None

    def test_response_has_sentence_evaluations(self, rag_response):
        """Response body contains a non-empty sentence_evaluations list."""
        body = rag_response.json()
        assert "sentence_evaluations" in body
        evals = body["sentence_evaluations"]
        assert isinstance(evals, list)
        assert len(evals) > 0

    def test_faithfulness_rate_is_valid_float(self, rag_response):
        """faithfulness_rate is a float between 0 and 1."""
        rate = rag_response.json()["aggregate_metrics"]["faithfulness_rate"]
        assert isinstance(rate, float)
        assert 0.0 <= rate <= 1.0

    def test_each_sentence_has_classification(self, rag_response):
        """Every sentence evaluation has a valid classification label."""
        valid = {"faithful", "inferred", "extrapolated", "hallucinated"}
        for ev in rag_response.json()["sentence_evaluations"]:
            assert ev.get("classification") in valid, (
                f"Unexpected classification: {ev.get('classification')}"
            )
