"""LLM API cost estimator — tracks token usage across calls and computes estimated USD cost."""

from typing import List, Dict, Any, Optional

# Pricing per 1M tokens (USD) — update as provider pricing changes.
# Sources: https://ai.google.dev/pricing, https://groq.com/pricing
MODEL_PRICING: Dict[str, Dict[str, float]] = {
    # Gemini models
    "gemini-2.5-flash": {"input": 0.15, "output": 0.60},
    "gemini-2.0-flash": {"input": 0.10, "output": 0.40},
    "gemini-pro": {"input": 0.50, "output": 1.50},
    "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
    "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
    # Groq models
    "llama-3.3-70b-versatile": {"input": 0.59, "output": 0.79},
    "llama-3.1-70b-versatile": {"input": 0.59, "output": 0.79},
    "llama-3.1-8b-instant": {"input": 0.05, "output": 0.08},
}

# Fallback when model name isn't in the table
DEFAULT_PRICING: Dict[str, float] = {"input": 1.00, "output": 2.00}


class CostTracker:
    """Accumulates token usage across multiple LLM API calls and computes estimated cost."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def add_gemini_usage(
        self, response: Any, model_name: str, purpose: str = ""
    ) -> None:
        """Extract token counts from a Google Gemini response and record the call."""
        usage = getattr(response, "usage_metadata", None)
        if not usage:
            return
        input_tokens = getattr(usage, "prompt_token_count", 0) or 0
        output_tokens = getattr(usage, "candidates_token_count", 0) or 0
        self._record(model_name, "gemini", purpose, input_tokens, output_tokens)

    def add_groq_usage(
        self, response: Any, model_name: str, purpose: str = ""
    ) -> None:
        """Extract token counts from a Groq response and record the call."""
        usage = getattr(response, "usage", None)
        if not usage:
            return
        input_tokens = getattr(usage, "prompt_tokens", 0) or 0
        output_tokens = getattr(usage, "completion_tokens", 0) or 0
        self._record(model_name, "groq", purpose, input_tokens, output_tokens)

    def _record(
        self,
        model: str,
        provider: str,
        purpose: str,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        pricing = MODEL_PRICING.get(model, DEFAULT_PRICING)
        cost = (
            input_tokens * pricing["input"] + output_tokens * pricing["output"]
        ) / 1_000_000
        self.calls.append(
            {
                "model": model,
                "provider": provider,
                "purpose": purpose,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "estimated_cost_usd": round(cost, 6),
            }
        )

    def get_summary(self) -> Dict[str, Any]:
        """Return aggregated cost summary with per-call breakdown."""
        total_input = sum(c["input_tokens"] for c in self.calls)
        total_output = sum(c["output_tokens"] for c in self.calls)
        total_cost = sum(c["estimated_cost_usd"] for c in self.calls)
        return {
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_tokens": total_input + total_output,
            "total_estimated_cost_usd": round(total_cost, 6),
            "llm_calls": list(self.calls),
        }
