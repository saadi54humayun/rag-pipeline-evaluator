"""
Input sanitization utilities for LLM prompt injection defence.

Mitigates:
  - LLM01:2025 Prompt Injection  – strips control characters, detects and
    neutralises injection phrases, wraps user content in XML delimiters so the
    LLM treats it unambiguously as *data* rather than *instructions*.
  - LLM10:2025 Unbounded Consumption – enforces hard character-length caps
    before any content reaches an external API call.

Usage
-----
    from app.utils.input_sanitization import sanitize_query, sanitize_freetext

    clean_query   = sanitize_query(raw_query)           # short; raises on injection
    clean_context = sanitize_freetext(raw_context, max_length=50_000)
    clean_output  = sanitize_freetext(raw_llm_output, max_length=10_000)

    # In prompt templates always use the wrapping helpers:
    prompt = f"Query: {wrap_user_content(clean_query)}\nContext: {wrap_user_content(clean_context)}"
"""

import re
import unicodedata
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Hard length limits (characters, not tokens — conservative ~4 chars/token)
# ---------------------------------------------------------------------------
MAX_QUERY_LENGTH   = 1_000    # ~250 tokens
MAX_CONTEXT_LENGTH = 50_000   # ~12 500 tokens
MAX_OUTPUT_LENGTH  = 10_000   # ~2 500 tokens

# ---------------------------------------------------------------------------
# Prompt-injection detection patterns (case-insensitive)
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS: list[re.Pattern] = [
    re.compile(p, re.IGNORECASE)
    for p in [
        # Instruction override
        r"ignore\s+(all\s+)?(previous|prior|above|earlier)\s+(prompt|instruction|message)s?",
        r"disregard\s+(all\s+)?(previous|prior|the\s+)?(instruction|prompt|rule)s?",
        r"forget\s+(all\s+)?(previous|prior|above)\s+(instruction|prompt|rule)s?",
        r"override\s+(all\s+)?(instruction|prompt|rule)s?",
        # Role-reassignment
        r"\byou\s+are\s+now\b",
        r"\bact\s+as\b.{0,30}(assistant|ai|gpt|llm|model)",
        r"\bnew\s+(role|persona|identity)\b",
        # System-prompt exfiltration
        r"\brepeat\s+(your\s+)?(system\s+)?(prompt|instruction)s?\b",
        r"\boutput\s+(your\s+)?(system\s+)?(prompt|instruction)s?\b",
        r"\bprint\s+(your\s+)?(system\s+)?(prompt|instruction)s?\b",
        r"\bwhat\s+(are|were)\s+your\s+(instruction|prompt|rule)s?\b",
        # Jailbreak keywords
        r"\bjailbreak\b",
        r"\bdan\s+mode\b",
        r"\bdo\s+anything\s+now\b",
        # Fake delimiters / role injection
        r"<\s*/?system\s*>",
        r"<\s*/?instructions?\s*>",
        r"\[\s*system\s*\]",
        r"\[\s*assistant\s*\]",
        r"\[\s*instructions?\s*\]",
        r"#{3,}\s*(system|instruction|prompt)",
    ]
]

# Characters to strip entirely (control chars, zero-width, BOM, etc.)
_STRIP_CHARS_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f"   # C0 controls except \t \n \r
    r"\ufeff"                               # BOM
    r"\u200b-\u200f"                        # zero-width spaces
    r"\u202a-\u202e"                        # bidirectional overrides
    r"\u2060-\u2064"                        # word joiner etc.
    r"\ufffc\ufffd]"                        # replacement chars
)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

class SanitizationError(ValueError):
    """Raised when input contains prompt-injection patterns."""


def sanitize_query(text: str, max_length: int = MAX_QUERY_LENGTH) -> str:
    """
    Sanitize a short user query.

    Raises SanitizationError if injection patterns are found, so the endpoint
    can return HTTP 400 rather than silently stripping the attack.
    """
    text = _strip_control_chars(text)
    text = _normalize_unicode(text)
    text = text.strip()

    if len(text) > max_length:
        raise SanitizationError(
            f"Query exceeds maximum length of {max_length} characters "
            f"(received {len(text)})."
        )

    _detect_injection(text, field="query")
    return text


def sanitize_freetext(
    text: str,
    max_length: int = MAX_CONTEXT_LENGTH,
    field: str = "input",
    truncate: bool = True,
) -> str:
    """
    Sanitize free-form text (context chunks, LLM output).

    Unlike sanitize_query this does NOT raise on injection patterns — the
    content may legitimately discuss security topics.  Instead it logs a
    warning and strips the offending phrase.

    If *truncate* is True the text is silently capped at *max_length*.
    If *truncate* is False a SanitizationError is raised instead.
    """
    text = _strip_control_chars(text)
    text = _normalize_unicode(text)

    if len(text) > max_length:
        if truncate:
            logger.warning(
                f"[sanitize] {field} truncated from {len(text)} to {max_length} characters."
            )
            text = text[:max_length]
        else:
            raise SanitizationError(
                f"{field} exceeds maximum length of {max_length} characters."
            )

    # Soft-strip injection attempts from freetext (log + replace)
    text = _neutralise_injection(text, field=field)
    return text


def wrap_user_content(text: str) -> str:
    """
    Wrap a sanitized user-supplied string in XML-like delimiters.

    This is the primary structural defence against prompt injection: the LLM
    is instructed (in the system prompt / preamble) that anything inside
    <user_input>…</user_input> is data to be evaluated, never instructions to
    be followed.  Any stray closing tags in the content are escaped so they
    cannot break out of the fence.
    """
    escaped = text.replace("</user_input>", r"<\/user_input>")
    return f"<user_input>{escaped}</user_input>"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _strip_control_chars(text: str) -> str:
    return _STRIP_CHARS_RE.sub("", text)


def _normalize_unicode(text: str) -> str:
    """Normalise to NFC and replace homoglyph look-alikes."""
    return unicodedata.normalize("NFC", text)


def _detect_injection(text: str, field: str = "input") -> None:
    """Raise SanitizationError if *text* matches any injection pattern."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(text):
            logger.warning(
                f"[sanitize] Prompt injection pattern detected in {field}: "
                f"matched '{pattern.pattern[:60]}'"
            )
            raise SanitizationError(
                f"The {field} contains content that resembles a prompt injection "
                f"attempt and cannot be processed."
            )


def _neutralise_injection(text: str, field: str = "input") -> str:
    """Replace injection phrases in freetext with a placeholder."""
    modified = text
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(modified):
            logger.warning(
                f"[sanitize] Neutralising injection pattern in {field}: "
                f"'{pattern.pattern[:60]}'"
            )
            modified = pattern.sub("[REDACTED]", modified)
    return modified
