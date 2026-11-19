from fastapi import APIRouter, HTTPException, status, Depends
from fastapi.responses import StreamingResponse
from typing import List, Optional
from app.schemas.evaluation_reports import (
    SaveReportRequest, SaveReportResponse, ReportSummary,
    ReportDetailResponse, UpdateReportRequest, BookmarkReportRequest,
    SaveComparisonReportRequest,
)
from app.utils.query_validation import validate_search_query, QueryValidationError
from app.database.evaluation_report_repository import evaluation_report_repository
from app.services.export_service import export_service
from app.core.security import get_current_user
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)

# Error messages
REPORT_NOT_FOUND_MSG = "Report not found"
router = APIRouter()


def _parse_date_filter(date_str: Optional[str], is_end_date: bool = False) -> Optional[datetime]:
    """Parse date string and return datetime object"""
    if not date_str:
        return None
    
    try:
        parsed_date = datetime.fromisoformat(date_str)
        if is_end_date:
            parsed_date = parsed_date.replace(hour=23, minute=59, second=59)
        return parsed_date
    except ValueError:
        date_type = "end_date" if is_end_date else "start_date"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {date_type} format. Use YYYY-MM-DD"
        )


def _validate_metric_filter(value: Optional[float], param_name: str) -> None:
    """Validate metric filter is within valid range"""
    if value is not None and (value < 0 or value > 1):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{param_name} must be between 0 and 1"
        )


def _convert_to_report_summaries(reports: List[dict]) -> List[ReportSummary]:
    """Convert report dictionaries to ReportSummary objects"""
    summaries = []
    for report in reports:
        metrics = report.get("aggregate_metrics", {})
        summaries.append(ReportSummary(
            report_id=report["_id"],
            report_name=report["report_name"],
            faithfulness_rate=metrics.get("faithfulness_rate", 0),
            hallucination_rate=metrics.get("hallucination_rate", 0),
            total_sentences=metrics.get("total_sentences", 0),
            created_at=report["created_at"],
            tags=report.get("tags", []),
            is_bookmarked=report.get("is_bookmarked", False),
            report_type=report.get("report_type", "single"),
        ))
    return summaries


@router.post("/save", response_model=SaveReportResponse, status_code=status.HTTP_201_CREATED)
async def save_evaluation_report(
    request: SaveReportRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Save an evaluation report for later viewing
    
    Requires authentication. Saves the complete evaluation including:
    - Original inputs (query, context, answer)
    - Evaluation results (metrics and sentence classifications)
    - User metadata (name, tags, notes)
    """
    try:
        logger.info(f"Saving report for user {current_user['user_id']}")
        
        # Prepare report data
        report_data = {
            "user_id": current_user["user_id"],
            "report_name": request.report_name,
            "query": request.query,
            "context": request.context,
            "llm_output": request.llm_output,
            "aggregate_metrics": request.aggregate_metrics,
            "sentence_evaluations": request.sentence_evaluations,
            "tags": request.tags or [],
            "notes": request.notes or "",
            "created_at": datetime.now(timezone.utc)
        }
        
        # Save to database
        report_id = evaluation_report_repository.save_report(report_data)
        
        logger.info("Report saved successfully.")
        
        return SaveReportResponse(
            report_id=report_id,
            message="Report saved successfully",
            created_at=report_data["created_at"]
        )
        
    except RuntimeError as e:
        logger.error(f"Database error saving report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to save report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save report."
        )


@router.post("/save-comparison", response_model=SaveReportResponse, status_code=status.HTTP_201_CREATED)
async def save_comparison_report(
    request: SaveComparisonReportRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Save an A/B comparison report.

    Stores both config results, delta summary, and cost estimate
    under report_type='comparison'.
    """
    try:
        logger.info(f"Saving comparison report for user {current_user['user_id']}")

        # Build aggregate_metrics from config A for summary display
        config_a_metrics = request.config_a_result.get("retrieval_metrics") or request.config_a_result.get("generation_metrics") or {}

        report_data = {
            "user_id": current_user["user_id"],
            "report_name": request.report_name,
            "report_type": "comparison",
            "query": request.query,
            "context": "",
            "llm_output": "",
            "aggregate_metrics": {
                "faithfulness_rate": config_a_metrics.get("faithfulness_rate", 0),
                "hallucination_rate": config_a_metrics.get("hallucination_rate", 0),
                "total_sentences": config_a_metrics.get("total_sentences", 0),
            },
            "sentence_evaluations": [],
            "comparison_data": {
                "config_a_result": request.config_a_result,
                "config_b_result": request.config_b_result,
                "delta_summary": request.delta_summary,
                "total_cost_estimate": request.total_cost_estimate,
            },
            "tags": request.tags or [],
            "notes": request.notes or "",
            "created_at": datetime.now(timezone.utc),
        }

        report_id = evaluation_report_repository.save_report(report_data)
        logger.info("Comparison report saved successfully.")

        return SaveReportResponse(
            report_id=report_id,
            message="Comparison report saved successfully",
            created_at=report_data["created_at"],
        )
    except RuntimeError as e:
        logger.error(f"Database error saving comparison report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to save comparison report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save comparison report."
        )


@router.get("/my-reports", response_model=List[ReportSummary])
async def get_my_reports(
    limit: int = 50,
    skip: int = 0,
    tags: Optional[str] = None,
    search: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    min_faithfulness: Optional[float] = None,
    max_hallucination: Optional[float] = None,
    current_user: dict = Depends(get_current_user)
):
    """
    Get all saved reports for the current user with optional search and filtering
    
    Query Parameters:
    - search: Keyword to search in report name, query, notes
    - tags: Comma-separated tags to filter by
    - start_date: Filter reports created after this date (ISO format: YYYY-MM-DD)
    - end_date: Filter reports created before this date (ISO format: YYYY-MM-DD)
    - min_faithfulness: Minimum faithfulness rate (0-1)
    - max_hallucination: Maximum hallucination rate (0-1)
    - limit: Maximum number of results (default: 50)
    - skip: Number of results to skip for pagination (default: 0)
    """
    try:
        logger.info(f"Fetching reports for user {current_user['user_id']} with filters")

        # Validate search query
        if search:
            try:
                search = validate_search_query(search)
            except QueryValidationError as e:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid search query: {str(e)}"
                )

        # Parse filters
        tag_list = tags.split(",") if tags else None
        start_datetime = _parse_date_filter(start_date, is_end_date=False)
        end_datetime = _parse_date_filter(end_date, is_end_date=True)
        
        # Validate metric filters
        _validate_metric_filter(min_faithfulness, "min_faithfulness")
        _validate_metric_filter(max_hallucination, "max_hallucination")
        
        # Get reports with search and filters
        reports = evaluation_report_repository.search_and_filter_reports(
            user_id=current_user["user_id"],
            search_query=search,
            tags=tag_list,
            start_date=start_datetime,
            end_date=end_datetime,
            min_faithfulness=min_faithfulness,
            max_hallucination=max_hallucination,
            limit=limit,
            skip=skip
        )
        
        # Convert to summary format
        summaries = _convert_to_report_summaries(reports)
        
        logger.info(f"Retrieved {len(summaries)} reports")
        return summaries
        
    except HTTPException:
        raise
    except RuntimeError as e:
        logger.error(f"Database error fetching reports: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to fetch reports: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch reports."
        )


@router.get("/report/{report_id}", response_model=ReportDetailResponse)
async def get_report_details(
    report_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get full details of a specific report
    
    Returns complete evaluation data including all inputs and results.
    Only the report owner can access it.
    """
    try:
        logger.info(f"Fetching report for user {current_user['user_id']}")
        
        # Get report from database
        report = evaluation_report_repository.get_report_by_id(report_id)
        
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=REPORT_NOT_FOUND_MSG
            )
        
        # Verify ownership
        if report["user_id"] != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to access this report"
            )
        
        # Return full details
        return ReportDetailResponse(
            report_id=report["_id"],
            report_name=report["report_name"],
            query=report["query"],
            context=report["context"],
            llm_output=report["llm_output"],
            aggregate_metrics=report["aggregate_metrics"],
            sentence_evaluations=report["sentence_evaluations"],
            created_at=report["created_at"],
            tags=report.get("tags", []),
            notes=report.get("notes", ""),
            is_bookmarked=report.get("is_bookmarked", False)
        )
        
    except HTTPException:
        raise
    except RuntimeError as e:
        logger.error(f"Database error fetching report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to fetch report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch report."
        )


@router.patch("/report/{report_id}", response_model=dict)
async def update_report(
    report_id: str,
    update_data: UpdateReportRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Update report metadata (name, tags, notes)
    
    Only the report owner can update it.
    """
    try:
        logger.info(f"Updating report for user {current_user['user_id']}")
        
        # First verify the report exists and user owns it
        report = evaluation_report_repository.get_report_by_id(report_id)
        
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=REPORT_NOT_FOUND_MSG
            )
        
        if report["user_id"] != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to update this report"
            )
        
        # Update the report
        update_dict = update_data.model_dump(exclude_none=True)
        success = evaluation_report_repository.update_report(report_id, update_dict)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update report"
            )
        
        return {"message": "Report updated successfully"}
        
    except HTTPException:
        raise
    except RuntimeError as e:
        logger.error(f"Database error updating report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to update report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update report."
        )


@router.delete("/report/{report_id}", response_model=dict)
async def delete_report(
    report_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Delete a saved report
    
    Only the report owner can delete it.
    """
    try:
        logger.info(f"Deleting report for user {current_user['user_id']}")
        
        # Delete the report (repository checks ownership)
        success = evaluation_report_repository.delete_report(
            report_id=report_id,
            user_id=current_user["user_id"]
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Report not found or you don't have permission to delete it"
            )
        
        return {"message": "Report deleted successfully"}
        
    except HTTPException:
        raise
    except RuntimeError as e:
        logger.error(f"Database error deleting report: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to delete report: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete report."
        )


@router.get("/stats", response_model=dict)
async def get_report_stats(current_user: dict = Depends(get_current_user)):
    """
    Get statistics about user's saved reports
    """
    try:
        total_reports = evaluation_report_repository.count_user_reports(
            current_user["user_id"]
        )
        
        return {
            "total_reports": total_reports,
            "user_id": current_user["user_id"]
        }
        
    except RuntimeError as e:
        logger.error(f"Database error fetching stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service temporarily unavailable."
        )
    except Exception as e:
        logger.error(f"Failed to get stats: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to get stats."
        )


@router.post("/report/{report_id}/bookmark", response_model=dict)
async def toggle_bookmark(
    report_id: str,
    request: BookmarkReportRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Toggle bookmark/pin status for a report
    
    Only the report owner can bookmark/unbookmark it.
    """
    try:
        logger.info(f"Toggling bookmark for report for user {current_user['user_id']}")
        
        # First verify the report exists and user owns it
        report = evaluation_report_repository.get_report_by_id(report_id)
        
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=REPORT_NOT_FOUND_MSG
            )
        
        if report["user_id"] != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to bookmark this report"
            )
        
        # Toggle bookmark status
        success = evaluation_report_repository.toggle_bookmark(
            report_id=report_id,
            user_id=current_user["user_id"],
            is_bookmarked=request.is_bookmarked
        )
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update bookmark status"
            )
        
        action = "bookmarked" if request.is_bookmarked else "unbookmarked"
        return {
            "message": f"Report {action} successfully",
            "report_id": report_id,
            "is_bookmarked": request.is_bookmarked
        }
        
    except HTTPException:
        raise
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database not available: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Failed to toggle bookmark for report for user {current_user['user_id']}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to toggle bookmark: {str(e)}"
        )


@router.get("/bookmarked", response_model=List[ReportSummary])
async def get_bookmarked_reports(
    limit: int = 50,
    skip: int = 0,
    current_user: dict = Depends(get_current_user)
):
    """
    Get all bookmarked/pinned reports for the current user
    
    Returns a list of bookmarked report summaries in order of creation.
    These should be displayed at the top of the dashboard.
    """
    try:
        logger.info(f"Fetching bookmarked reports for user {current_user['user_id']}")
        
        # Get bookmarked reports from database
        reports = evaluation_report_repository.get_bookmarked_reports(
            user_id=current_user["user_id"],
            limit=limit,
            skip=skip
        )
        
        # Convert to summary format
        summaries = _convert_to_report_summaries(reports)
        for summary in summaries:
            summary.is_bookmarked = True
        
        logger.info(f"Retrieved {len(summaries)} bookmarked reports")
        return summaries
        
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database not available: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Failed to fetch bookmarked reports: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch bookmarked reports: {str(e)}"
        )


@router.get("/report/{report_id}/export/pdf")
async def export_report_pdf(
    report_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Export a report as PDF
    
    Only the report owner can export it.
    Returns a downloadable PDF file.
    """
    try:
        logger.info(f"Exporting report as PDF for user {current_user['user_id']}")
        
        # Get report from database
        report = evaluation_report_repository.get_report_by_id(report_id)
        
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=REPORT_NOT_FOUND_MSG
            )
        
        # Verify ownership
        if report["user_id"] != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to export this report"
            )
        
        # Generate PDF
        pdf_buffer = export_service.generate_pdf(report)
        
        # Create safe filename
        report_name = report.get('report_name', 'report').replace(' ', '_')
        filename = f"{report_name}_{report_id[:8]}.pdf"
        
        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
        
    except HTTPException:
        raise
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database not available: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Failed to export report as PDF: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate PDF: {str(e)}"
        )


@router.get("/report/{report_id}/export/csv")
async def export_report_csv(
    report_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Export a report as CSV
    
    Only the report owner can export it.
    Returns a downloadable CSV file.
    """
    try:
        logger.info(f"Exporting report as CSV for user {current_user['user_id']}")
        
        # Get report from database
        report = evaluation_report_repository.get_report_by_id(report_id)
        
        if not report:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=REPORT_NOT_FOUND_MSG
            )
        
        # Verify ownership
        if report["user_id"] != current_user["user_id"]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You don't have permission to export this report"
            )
        
        # Generate CSV
        csv_buffer = export_service.generate_csv(report)
        
        # Create safe filename
        report_name = report.get('report_name', 'report').replace(' ', '_')
        filename = f"{report_name}_{report_id[:8]}.csv"
        
        return StreamingResponse(
            csv_buffer,
            media_type="text/csv",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"'
            }
        )
        
    except HTTPException:
        raise
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Database not available: {str(e)}"
        )
    except Exception as e:
        logger.error(f"Failed to export report as CSV: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate CSV: {str(e)}"
        )
