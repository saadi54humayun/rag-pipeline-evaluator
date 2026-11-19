from fastapi import APIRouter, Depends, HTTPException, status, Request
from app.schemas.rag_evaluation import RAGEvaluationRequest, RAGEvaluationResponse, SaveRAGEvaluationRequest, SaveRAGEvaluationResponse
from app.services.generation_evaluation_service import generation_evaluation_service
from app.core.security import get_current_user
from app.middleware.rate_limiter import limiter
from app.database.evaluation_report_repository import evaluation_report_repository
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/evaluate", response_model=RAGEvaluationResponse, status_code=status.HTTP_200_OK)
@limiter.limit("20/minute")  # LLM10:2025 — each call makes 2-3 external LLM API calls
async def evaluate_rag_response(request: Request, request_data: RAGEvaluationRequest, current_user: dict = Depends(get_current_user)):
    """
    Evaluate a RAG (Retrieval-Augmented Generation) response for faithfulness.
    
    This endpoint evaluates how faithful an LLM-generated answer is to the provided context
    by analyzing each sentence and classifying it as faithful, inferred, extrapolated, or hallucinated.
    
    Args:
        request: RAGEvaluationRequest containing query, context, and llm_output
        
    Returns:
        RAGEvaluationResponse with evaluation results and metrics
        
    Raises:
        HTTPException: If evaluation fails due to API or processing errors
    """
    try:
        logger.info("Starting RAG evaluation")
        
        # Call the evaluation service (synchronous function)
        result = generation_evaluation_service.evaluate_faithfulness(
            query=request_data.query,
            context=request_data.context,
            llm_output=request_data.llm_output,
            rubric=request_data.rubric
        )
        
        # Check if evaluation was successful
        if result.get("status") == "error":
            logger.error(f"RAG evaluation failed: {result.get('error')}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Evaluation failed: {result.get('error')}"
            )
        
        logger.info("RAG evaluation completed successfully")
        return RAGEvaluationResponse(**result)
        
    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logger.error(f"Unexpected error in RAG evaluation endpoint: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during evaluation"
        )


@router.post("/save", response_model=SaveRAGEvaluationResponse, status_code=status.HTTP_201_CREATED)
async def save_rag_evaluation_report(
    save_request: SaveRAGEvaluationRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Save a RAG (Generation) evaluation report for later viewing.
    
    Requires authentication. Saves the complete evaluation including:
    - Original inputs (query, context, answer)
    - Evaluation results (metrics and sentence classifications)
    - User metadata (name, tags, notes)
    """
    try:
        logger.info(f"Saving RAG evaluation report for user {current_user['user_id']}")
        
        # Prepare report data
        report_data = {
            "user_id": current_user["user_id"],
            "report_name": save_request.report_name,
            "query": save_request.query,
            "context": save_request.context,
            "llm_output": save_request.llm_output,
            "aggregate_metrics": save_request.aggregate_metrics,
            "sentence_evaluations": save_request.sentence_evaluations,
            "tags": save_request.tags or [],
            "notes": save_request.notes or "",
            "created_at": datetime.now(timezone.utc),
            "report_type": "rag_evaluation"
        }
        
        # Save to database
        report_id = evaluation_report_repository.save_report(report_data)
        
        logger.info("RAG evaluation report saved successfully.")
        
        return SaveRAGEvaluationResponse(
            report_id=report_id,
            message="Report saved successfully",
            created_at=report_data["created_at"]
        )
        
    except RuntimeError as e:
        logger.error(f"Database error saving RAG evaluation report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Error saving RAG evaluation report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save report"
        )


@router.get("/health")
async def rag_evaluation_health():
    """Health check for RAG evaluation service"""
    try:
        # Check if the service can be initialized (basic health check)
        service_status = "healthy" if generation_evaluation_service else "unhealthy"
        
        return {
            "status": service_status,
            "service": "RAG Evaluation",
            "message": "RAG evaluation service is running"
        }
    except Exception as e:
        logger.error(f"RAG evaluation health check failed: {e}")
        return {
            "status": "unhealthy", 
            "service": "RAG Evaluation",
            "error": str(e)
        }