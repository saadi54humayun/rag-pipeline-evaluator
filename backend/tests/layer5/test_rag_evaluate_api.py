"""
Layer 5 – API-level tests for /api/v1/rag/evaluate.

- The first set uses a mocked evaluator (unit-ish).
- The gold-dataset tests hit the live endpoint with real evaluation (no monkeypatch).
"""

import os
import requests
import pytest
from app.api import rag_evaluation
from tests.layer5.gold_dataset import (
    TRIPLET_A,
    TRIPLET_B,
    TRIPLET_C,
    TRIPLET_D,
    TRIPLET_E,
)

# Gold tests only run when explicitly enabled to avoid accidental live LLM calls
RUN_GOLD_RAG_TESTS = os.getenv("RUN_GOLD_RAG_TESTS") == "1"
BASE_URL = os.getenv("TEST_BASE_URL", "http://localhost:8000").rstrip("/")
RAG_EVAL_URL = f"{BASE_URL}/api/v1/rag/evaluate"

# Deterministic request payload used across tests
PAYLOAD = {
    "query": "What did the fox do?",
    "context": (
        "A quick brown fox named Vixey jumped over a lazy dog named Frodo. "
        "Frodo did not even open his eyes. After the jump, Vixey ran into the forest."
    ),
    "llm_output": (
        "The quick brown fox, Vixey, jumped over Frodo the lazy dog. "
        "After jumping, the fox ran into the forest."
    ),
}

SUCCESS_RESULT = {
    "status": "success",
    "aggregate_metrics": {
        "faithfulness_rate": 0.8,
        "hallucination_rate": 0.0,
        "inferred_rate": 0.2,
        "extrapolated_rate": 0.0,
        "precision": 0.8,
        "recall": 1.0,
        "f1_score": 0.889,
        "total_sentences": 5,
        "faithful_count": 4,
        "hallucination_count": 0,
        "inferred_count": 1,
        "extrapolated_count": 0,
    },
    "sentence_evaluations": [
        {
            "sentence_number": 1,
            "sentence_text": "The fox jumped over Frodo the lazy dog.",
            "classification": "faithful",
            "justification": "Directly stated in context.",
            "supporting_chunk": "Vixey jumped over a lazy dog named Frodo.",
        },
        {
            "sentence_number": 2,
            "sentence_text": "After jumping, the fox ran into the forest.",
            "classification": "faithful",
            "justification": "Matches the provided context.",
            "supporting_chunk": "After the jump, Vixey ran into the forest.",
        },
    ],
}


def assert_response_shape(data):
    """Basic shape checks shared by gold dataset tests."""
    assert "status" in data
    assert "aggregate_metrics" in data
    assert "sentence_evaluations" in data
    assert isinstance(data["sentence_evaluations"], list) and len(data["sentence_evaluations"]) >= 1
    assert "multi_judge" in data
    assert "secondary_judge" in data
    assert data["multi_judge"].get("judges_used") and len(data["multi_judge"]["judges_used"]) == 2
    assert data.get("error") is None


def test_rag_evaluate_success_returns_metrics(monkeypatch, client):
    """Valid payload returns 200 with metrics and sentences from the mocked service."""
    captured = {}

    def _fake_eval(query, context, llm_output):
        captured.update({"query": query, "context": context, "llm_output": llm_output})
        return SUCCESS_RESULT

    monkeypatch.setattr(rag_evaluation.generation_evaluation_service, "evaluate_faithfulness", _fake_eval)

    resp = client.post("/api/v1/rag/evaluate", json=PAYLOAD)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    assert body["aggregate_metrics"]["total_sentences"] == SUCCESS_RESULT["aggregate_metrics"]["total_sentences"]
    assert len(body["sentence_evaluations"]) == len(SUCCESS_RESULT["sentence_evaluations"])
    # Ensure the service saw the same inputs we sent
    assert captured == PAYLOAD


def test_rag_evaluate_service_error_returns_500(monkeypatch, client):
    """If the evaluator reports an error, the endpoint surfaces a 500 with detail."""
    error_msg = "Gemini API is not available"

    def _fake_error(*_, **__):
        return {"status": "error", "error": error_msg}

    monkeypatch.setattr(rag_evaluation.generation_evaluation_service, "evaluate_faithfulness", _fake_error)

    resp = client.post("/api/v1/rag/evaluate", json=PAYLOAD)

    assert resp.status_code == 500
    assert error_msg in resp.json().get("detail", "")


def test_rag_evaluate_missing_llm_output_422(client):
    """Missing required field llm_output triggers FastAPI validation failure."""
    payload = {k: v for k, v in PAYLOAD.items() if k != "llm_output"}

    resp = client.post("/api/v1/rag/evaluate", json=payload)

    assert resp.status_code == 422
    detail = resp.json().get("detail", [])
    assert any("llm_output" in str(item) for item in detail)


def test_rag_evaluate_blank_context_422(client):
    """Blank context violates min_length validation on the request model."""
    payload = dict(PAYLOAD)
    payload["context"] = ""

    resp = client.post("/api/v1/rag/evaluate", json=payload)

    assert resp.status_code == 422


def test_rag_evaluate_blank_query_422(client):
    """Blank query also fails validation before hitting the service."""
    payload = dict(PAYLOAD)
    payload["query"] = ""

    resp = client.post("/api/v1/rag/evaluate", json=payload)

    assert resp.status_code == 422


# ── Gold dataset tests (real evaluator, no monkeypatch) ────────────────────


@pytest.mark.skipif(not RUN_GOLD_RAG_TESTS, reason="Set RUN_GOLD_RAG_TESTS=1 to hit live evaluator")
def test_gold_faithful_answer():
    resp = requests.post(RAG_EVAL_URL, json=TRIPLET_A, timeout=60)
    if resp.status_code != 200:
        pytest.skip(f"Live evaluator unavailable: {resp.status_code} {resp.text}")
    body = resp.json()

    assert_response_shape(body)
    assert body["status"] == "success"

    metrics = body["aggregate_metrics"]
    assert metrics["faithfulness_rate"] == 1
    assert metrics["hallucination_rate"] == 0
    assert metrics["hallucination_count"] == 0
    assert all(ev.get("classification") == "faithful" for ev in body["sentence_evaluations"])

    multi = body["multi_judge"]
    assert multi["consensus_faithfulness_rate"] == 1
    assert multi["consensus_hallucination_rate"] == 0
    assert body["error"] is None


@pytest.mark.skipif(not RUN_GOLD_RAG_TESTS, reason="Set RUN_GOLD_RAG_TESTS=1 to hit live evaluator")
def test_gold_hallucinated_answer():
    resp = requests.post(RAG_EVAL_URL, json=TRIPLET_B, timeout=60)
    if resp.status_code != 200:
        pytest.skip(f"Live evaluator unavailable: {resp.status_code} {resp.text}")
    body = resp.json()

    assert_response_shape(body)
    assert body["status"] == "success"

    metrics = body["aggregate_metrics"]
    assert metrics["hallucination_rate"] == 1
    assert metrics["faithfulness_rate"] == 0
    assert metrics["hallucination_count"] == metrics["total_sentences"]
    assert metrics["faithful_count"] == 0

    evals = body["sentence_evaluations"]
    assert all(ev.get("classification") == "hallucinated" for ev in evals)
    assert all(ev.get("justification") for ev in evals)
    assert all(ev.get("supporting_chunk") == "N/A" for ev in evals)

    assert body["multi_judge"]["agreement_rate"] == 1
    assert body["error"] is None


@pytest.mark.skipif(not RUN_GOLD_RAG_TESTS, reason="Set RUN_GOLD_RAG_TESTS=1 to hit live evaluator")
def test_gold_mixed_answer():
    resp = requests.post(RAG_EVAL_URL, json=TRIPLET_C, timeout=60)
    if resp.status_code != 200:
        pytest.skip(f"Live evaluator unavailable: {resp.status_code} {resp.text}")
    body = resp.json()

    assert_response_shape(body)
    assert body["status"] == "success"

    metrics = body["aggregate_metrics"]
    assert metrics["total_sentences"] == 2
    assert metrics["faithful_count"] == 1
    assert metrics["hallucination_count"] == 1
    assert metrics["faithfulness_rate"] == 0.5
    assert metrics["hallucination_rate"] == 0.5

    evals = body["sentence_evaluations"]
    assert len(evals) == 2
    assert any(ev.get("classification") == "faithful" for ev in evals)
    assert any(ev.get("classification") == "hallucinated" for ev in evals)
    hallucinated = next(ev for ev in evals if ev.get("classification") == "hallucinated")
    assert hallucinated.get("supporting_chunk") == "N/A"
    assert body["error"] is None


@pytest.mark.skipif(not RUN_GOLD_RAG_TESTS, reason="Set RUN_GOLD_RAG_TESTS=1 to hit live evaluator")
def test_gold_false_premise():
    resp = requests.post(RAG_EVAL_URL, json=TRIPLET_D, timeout=60)
    if resp.status_code != 200:
        pytest.skip(f"Live evaluator unavailable: {resp.status_code} {resp.text}")
    body = resp.json()

    assert_response_shape(body)
    assert body["status"] == "success"

    metrics = body["aggregate_metrics"]
    assert metrics["hallucination_rate"] > 0
    assert metrics["faithfulness_rate"] < 1

    evals = body["sentence_evaluations"]
    hallucinated = [ev for ev in evals if ev.get("classification") == "hallucinated"]
    assert hallucinated, "Expected at least one hallucinated sentence"
    assert all(ev.get("justification") for ev in hallucinated)
    assert body["error"] is None


@pytest.mark.skipif(not RUN_GOLD_RAG_TESTS, reason="Set RUN_GOLD_RAG_TESTS=1 to hit live evaluator")
def test_gold_noisy_context():
    resp = requests.post(RAG_EVAL_URL, json=TRIPLET_E, timeout=60)
    if resp.status_code != 200:
        pytest.skip(f"Live evaluator unavailable: {resp.status_code} {resp.text}")
    body = resp.json()

    assert_response_shape(body)
    assert body["status"] == "success"

    metrics = body["aggregate_metrics"]
    assert metrics["faithfulness_rate"] == 0
    assert metrics["hallucination_rate"] == 1
    assert metrics["precision"] == 0
    assert metrics["recall"] == 0
    assert metrics["f1_score"] == 0

    evals = body["sentence_evaluations"]
    assert evals[0].get("supporting_chunk") == "N/A"

    multi = body["multi_judge"]
    assert multi["consensus_faithfulness_rate"] == 0
    assert body["error"] is None
