"""Rate limiting middleware for DDoS protection"""
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi import Request
from fastapi.responses import JSONResponse
import logging

logger = logging.getLogger(__name__)

# Global fallback: covers any route without its own @limiter.limit decorator.
# LLM-backed endpoints override this with tighter per-route limits.
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["60/minute"],  # Global fallback (LLM10:2025)
    storage_uri=None,  # Use in-memory storage (suitable for single server)
)


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    """Custom handler for rate limit exceeded errors"""
    logger.warning(f"Rate limit exceeded for IP: {get_remote_address(request)}")
    return JSONResponse(
        status_code=429,
        content={
            "detail": "Rate limit exceeded. Please try again later.",
            "retry_after": exc.detail if hasattr(exc, "detail") else "unknown"
        }
    )
