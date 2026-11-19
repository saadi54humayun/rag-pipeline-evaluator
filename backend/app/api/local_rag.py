"""Routes for managing local RAG connections."""

from fastapi import APIRouter, Depends, HTTPException, status, Request
from pydantic import BaseModel
from typing import Optional, List
from app.services.local_rag_service import local_rag_service
from app.core.security import get_current_user
from app.middleware.rate_limiter import limiter
import logging

logger = logging.getLogger(__name__)
router = APIRouter()


# Request/Response Models

class AddLocalRAGRequest(BaseModel):
    name: str
    port: int
    description: Optional[str] = None


class LocalRAGResponse(BaseModel):
    success: bool
    rag_id: str = ""
    message: str = ""
    error: str = ""


class LocalRAGConfig(BaseModel):
    name: str
    port: int
    description: Optional[str] = None
    status: str
    added_at: str
    last_tested: str


class LocalRAGListResponse(BaseModel):
    rags: List[LocalRAGConfig]


class TestLocalRAGRequest(BaseModel):
    rag_id: str
    test_query: Optional[str] = "test"


class HealthCheckResponse(BaseModel):
    status: str
    message: str = ""
    error: str = ""


# Endpoints

@router.post("/add", response_model=LocalRAGResponse)
@limiter.limit("10/minute")
async def add_local_rag(request: Request, payload: AddLocalRAGRequest, current_user: dict = Depends(get_current_user)):
    """Add a new local RAG configuration and verify connectivity.
    
    The RAG API must be running and must have these endpoints:
    - GET  /health          -> {"status": "ok"}
    - POST /retrieve        -> RagQuery endpoint
    - POST /query           -> RagQuery endpoint
    """
    try:
        result = local_rag_service.add_local_rag(
            name=payload.name,
            port=payload.port,
            description=payload.description
        )
        
        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=result["error"]
            )
        
        return LocalRAGResponse(**result)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error adding local RAG: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add local RAG",
        )


@router.get("/list", response_model=LocalRAGListResponse)
@limiter.limit("20/minute")
async def list_local_rags(request: Request, current_user: dict = Depends(get_current_user)):
    """Get list of all registered local RAGs."""
    try:
        rags = local_rag_service.list_local_rags()
        return LocalRAGListResponse(
            rags=[LocalRAGConfig(**rag) for rag in rags]
        )
    except Exception as e:
        logger.error(f"Error listing local RAGs: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list local RAGs",
        )


@router.delete("/{rag_id}", response_model=LocalRAGResponse)
@limiter.limit("10/minute")
async def delete_local_rag(request: Request, rag_id: str, current_user: dict = Depends(get_current_user)):
    """Delete a local RAG configuration."""
    try:
        result = local_rag_service.delete_local_rag(rag_id)
        
        if not result["success"]:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=result["error"]
            )
        
        return LocalRAGResponse(**result)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting local RAG: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete local RAG",
        )


@router.post("/{rag_id}/test", response_model=HealthCheckResponse)
@limiter.limit("20/minute")
async def test_local_rag(request: Request, payload: TestLocalRAGRequest, current_user: dict = Depends(get_current_user)):
    """Test connectivity and basic functionality of a local RAG.
    
    This endpoint verifies that:
    1. The RAG is accessible at the configured port
    2. The /health endpoint returns ok
    3. The /retrieve endpoint responds correctly
    """
    try:
        result = local_rag_service.test_local_rag(
            rag_id=payload.rag_id,
            test_query=payload.test_query
        )
        
        return HealthCheckResponse(**result)
    
    except Exception as e:
        logger.error(f"Error testing local RAG: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to test local RAG",
        )


@router.get("/{rag_id}/config", response_model=LocalRAGConfig)
@limiter.limit("20/minute")
async def get_local_rag_config(request: Request, rag_id: str, current_user: dict = Depends(get_current_user)):
    """Get configuration for a specific local RAG."""
    try:
        rag_config = local_rag_service.get_local_rag(rag_id)
        
        if not rag_config:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Local RAG '{rag_id}' not found"
            )
        
        return LocalRAGConfig(**rag_config)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting local RAG config: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get local RAG config",
        )
