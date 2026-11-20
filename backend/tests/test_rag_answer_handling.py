"""Regression tests ensuring RAG failures are never scored as generated answers."""

from unittest.mock import MagicMock, patch

from app.scripts import hybrid_rag_client
from app.services.local_rag_service import LocalRAGService


def _query_response(payload):
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


def test_successful_hybrid_query_returns_evaluable_answer():
    with patch.object(
        hybrid_rag_client.requests,
        "post",
        return_value=_query_response(
            {
                "answer": "The CS RAG generated a supported answer.",
                "context_chunks": [{"chunk": "Supporting context."}],
            }
        ),
    ):
        result = hybrid_rag_client.get_hybrid_rag_answer("What is retrieval?")

    assert result["error"] == ""
    assert result["answer"] == "The CS RAG generated a supported answer."
    assert result["context"] == "Supporting context."


def test_local_query_error_message_is_not_returned_as_an_answer(monkeypatch):
    service = LocalRAGService()
    monkeypatch.setattr(service, "get_local_rag", lambda _rag_id: {"base_url": "http://rag:8001"})

    with patch(
        "app.services.local_rag_service.requests.post",
        return_value=_query_response(
            {"answer": "Error generating answer: No API_KEY or ADC found"}
        ),
    ):
        result = service.get_local_rag_answer("cs-rag", "What is retrieval?")

    assert result["answer"] == ""
    assert result["error"] == "RAG answer generation failed: Error generating answer: No API_KEY or ADC found"


def test_retrieval_context_remains_available_when_generation_fails():
    with patch.object(
        hybrid_rag_client.requests,
        "post",
        side_effect=[
            _query_response({"chunks": [{"chunk": "Retrieved CS context."}]}),
            _query_response({"answer": "Error generating answer: No API_KEY or ADC found"}),
        ],
    ):
        retrieval_result = hybrid_rag_client.get_hybrid_rag_chunks("What is retrieval?")
        generation_result = hybrid_rag_client.get_hybrid_rag_answer("What is retrieval?")

    assert retrieval_result["error"] == ""
    assert retrieval_result["context"] == "Retrieved CS context."
    assert generation_result["answer"] == ""
    assert "RAG answer generation failed" in generation_result["error"]


def test_failed_hybrid_answer_endpoint_returns_502_before_generation_evaluation(monkeypatch, client, app):
    from app.api import retrieval_evaluation
    from app.core.security import get_current_user

    monkeypatch.setattr(
        retrieval_evaluation,
        "get_hybrid_rag_answer",
        lambda *_args, **_kwargs: {
            "answer": "",
            "context": "",
            "chunks": [],
            "error": "RAG answer generation failed: No API_KEY or ADC found",
        },
    )

    app.dependency_overrides[get_current_user] = lambda: {
        "user_id": "test-user-id",
        "email": "test@example.com",
        "role": "developer",
    }
    try:
        response = client.post(
            "/api/v1/retrieval/get-hybrid-rag-answer",
            json={"query": "What is retrieval?", "top_k": 5, "alpha": 0.6},
        )
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    assert response.status_code == 502
    assert "RAG answer generation failed" in response.json()["detail"]
