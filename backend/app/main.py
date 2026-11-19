from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.api import api_router
from app.config.settings import settings
from app.database.connection import db_manager
from app.utils.helpers import setup_logging
from app.middleware.logging_middleware import LoggingMiddleware
from app.middleware.rate_limiter import limiter, rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from app.utils.query_validation import QueryValidationError
import logging

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    logger.info("Starting RAG Evaluator API...")
    
    # Connect to database (optional - some features may work without it)
    try:
        db_manager.connect()
        logger.info("Database connected successfully")
    except Exception as e:
        logger.warning(f"Database connection failed: {e}")
        logger.info("Continuing without database - some features may be limited")
    
    yield
    
    # Shutdown
    logger.info("Shutting down RAG Evaluator API...")
    try:
        db_manager.disconnect()
    except Exception as e:
        logger.warning(f"Database disconnect error (expected if DB wasn't connected): {e}")

# Create FastAPI application
app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="RAG Evaluator API for evaluating Retrieval-Augmented Generation systems",
    lifespan=lifespan,
)

# Add rate limiter
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)


@app.exception_handler(QueryValidationError)
async def query_validation_exception_handler(request, exc):
    """Handler for query validation errors (returns 400 with detail)"""
    logger.info(f"Query validation failed: {exc}")
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc)}
    )


# Add Logging Middleware
app.add_middleware(LoggingMiddleware)

# CORS Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=settings.cors_credentials,
    allow_methods=settings.cors_methods,
    allow_headers=settings.cors_headers,
)

# Include API routes
app.include_router(api_router, prefix="/api/v1")

@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "message": "Welcome to RAG Evaluator API",
        "version": settings.version,
        "status": "healthy"
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat,
        "database": "connected" if db_manager.is_connected() else "disconnected"
    }

@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler"""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )
