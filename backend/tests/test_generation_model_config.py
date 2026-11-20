"""Regression tests for the Gemini model used by generation evaluation."""

import json
from unittest.mock import MagicMock, patch

from app.config.settings import settings
from app.services.generation_evaluation_service import RAGEvaluationService


GENERATION_MODEL = "gemini-3.5-flash-lite"


def _response(payload):
    response = MagicMock()
    response.text = json.dumps(payload)
    response.usage_metadata = None
    return response


def _service(monkeypatch):
    monkeypatch.setattr(settings, "generation_gemini_model_name", GENERATION_MODEL)
    service = RAGEvaluationService()
    service.groq_client = None
    return service


def test_atomic_fact_decomposition_uses_configured_generation_model(monkeypatch):
    service = _service(monkeypatch)
    model = MagicMock()
    model.generate_content.return_value = _response({"facts": ["A verifiable fact."]})

    with patch(
        "app.services.generation_evaluation_service.genai.GenerativeModel",
        return_value=model,
    ) as generative_model:
        facts = service._decompose_into_atomic_facts_with_gemini("A verifiable fact.")

    assert facts == ["A verifiable fact."]
    generative_model.assert_called_once_with(
        GENERATION_MODEL,
        generation_config={"response_mime_type": "application/json"},
    )


def test_faithfulness_judge_uses_configured_generation_model(monkeypatch):
    service = _service(monkeypatch)
    monkeypatch.setattr(
        service,
        "_decompose_into_atomic_claims",
        lambda *_args, **_kwargs: ["The answer is supported."],
    )
    model = MagicMock()
    model.generate_content.return_value = _response(
        {
            "evaluations": [
                {
                    "sentence_number": 1,
                    "sentence_text": "The answer is supported.",
                    "classification": "faithful",
                    "justification": "The context directly supports the claim.",
                    "supporting_chunk": "The answer is supported.",
                }
            ]
        }
    )

    with patch(
        "app.services.generation_evaluation_service.genai.GenerativeModel",
        return_value=model,
    ) as generative_model:
        result = service.evaluate_faithfulness(
            query="Is the answer supported?",
            context="The answer is supported.",
            llm_output="The answer is supported.",
        )

    assert result["status"] == "success"
    assert result["aggregate_metrics"]["faithful_count"] == 1
    generative_model.assert_called_once_with(
        GENERATION_MODEL,
        generation_config={"response_mime_type": "application/json"},
    )
