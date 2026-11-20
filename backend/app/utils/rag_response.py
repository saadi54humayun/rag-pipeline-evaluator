"""Validation helpers for responses returned by external/local RAG APIs."""

from typing import Any, Mapping, Tuple


_ERROR_ANSWER_PREFIXES = (
    "error generating answer:",
    "failed to generate answer:",
    "generation error:",
)


def extract_generated_answer(payload: Any) -> Tuple[str, str]:
    """Return a usable RAG answer or a diagnostic error message.

    Some RAG APIs report generation failures as HTTP 200 JSON responses whose
    ``answer`` field contains an error string. That is not evaluable output and
    must not be passed to a faithfulness evaluator.
    """
    if not isinstance(payload, Mapping):
        return "", "RAG returned an invalid response to /query."

    for field in ("error", "detail"):
        value = payload.get(field)
        if isinstance(value, str) and value.strip():
            return "", f"RAG answer generation failed: {value.strip()}"

    status = payload.get("status")
    if isinstance(status, str) and status.lower() in {"error", "failed", "failure"}:
        message = payload.get("message")
        detail = message.strip() if isinstance(message, str) and message.strip() else "RAG reported a failed /query request."
        return "", f"RAG answer generation failed: {detail}"

    if payload.get("success") is False:
        message = payload.get("message") or payload.get("reason") or "RAG reported a failed /query request."
        return "", f"RAG answer generation failed: {message}"

    answer = payload.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        return "", "RAG returned an empty answer."

    normalized_answer = answer.strip()
    if normalized_answer.lower().startswith(_ERROR_ANSWER_PREFIXES):
        return "", f"RAG answer generation failed: {normalized_answer}"

    return normalized_answer, ""
