from fastapi import APIRouter, Depends, HTTPException, Query
from typing import Optional, List
from datetime import datetime
import io
import csv
import logging
from app.utils.query_validation import validate_search_query, QueryValidationError

logger = logging.getLogger(__name__)

from app.schemas.system_logs import (
    LogEntryResponse,
    LogFilterRequest,
    LogStatisticsResponse,
    LogListResponse
)
from app.database.system_log_repository import system_log_repository
from app.core.security import get_current_user
from app.models.user import User
from fastapi.responses import StreamingResponse, JSONResponse
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

router = APIRouter(prefix="/system-logs", tags=["System Logs"])


def require_admin(current_user: dict = Depends(get_current_user)) -> dict:
    if current_user.get("role", "developer") != "admin":
        raise HTTPException(
            status_code=403,
            detail="Admin access required."
        )
    return current_user


@router.get("/logs", response_model=LogListResponse)
async def get_logs(
    limit: int = Query(default=100, ge=1, le=1000),
    skip: int = Query(default=0, ge=0),
    user_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    search_query: Optional[str] = Query(default=None),
    current_user: dict = Depends(require_admin)
):
    """
    Get system logs with filtering (Admin only)
    
    Args:
        limit: Maximum number of logs to return
        skip: Number of logs to skip (pagination)
        user_id: Filter by user ID
        action: Filter by action type
        status: Filter by status
        start_date: Filter logs after this date
        end_date: Filter logs before this date
        search_query: Search term
        current_user: Current authenticated admin user
        
    Returns:
        Paginated list of log entries
    """
    try:
        # Validate search query to prevent expensive query attacks
        if search_query:
            try:
                search_query = validate_search_query(search_query)
            except QueryValidationError as e:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid search query: {str(e)}"
                )

        logs = system_log_repository.get_logs(
            limit=limit,
            skip=skip,
            user_id=user_id,
            action=action,
            status=status,
            start_date=start_date,
            end_date=end_date,
            search_query=search_query
        )
        
        total = len(logs)
        log_responses = [LogEntryResponse(**log) for log in logs]
        response = LogListResponse(
            logs=log_responses,
            total=total,
            limit=limit,
            skip=skip
        )
        content = response.model_dump(by_alias=True, mode='json')
        return JSONResponse(content=content, status_code=200)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to retrieve logs: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve logs."
        )


@router.get("/statistics", response_model=LogStatisticsResponse)
async def get_statistics(
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    current_user: dict = Depends(require_admin)
):
    """
    Get system usage statistics (Admin only)
    
    Args:
        start_date: Start of date range
        end_date: End of date range
        current_user: Current authenticated admin user
        
    Returns:
        Aggregated statistics
    """
    try:
        stats = system_log_repository.get_statistics(
            start_date=start_date,
            end_date=end_date
        )
        
        return LogStatisticsResponse(**stats)
        
    except Exception as e:
        logger.error(f"Failed to retrieve statistics: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve statistics."
        )


@router.get("/export/csv")
async def export_logs_csv(
    user_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    search_query: Optional[str] = Query(default=None),
    current_user: dict = Depends(require_admin)
):
    """
    Export logs to CSV (Admin only)
    
    Args:
        user_id: Filter by user ID
        action: Filter by action type
        status: Filter by status
        start_date: Filter logs after this date
        end_date: Filter logs before this date
        search_query: Search term
        current_user: Current authenticated admin user
        
    Returns:
        CSV file download
    """
    try:
        # Get all matching logs (no pagination for export)
        logs = system_log_repository.get_logs(
            limit=10000,  # Large limit for export
            skip=0,
            user_id=user_id,
            action=action,
            status=status,
            start_date=start_date,
            end_date=end_date,
            search_query=search_query
        )
        
        # Create CSV in memory
        output = io.StringIO()
        # Add BOM for Excel compatibility
        output.write('\ufeff')
        
        writer = csv.writer(output)
        
        # Write header
        writer.writerow([
            "Timestamp",
            "User ID",
            "Username",
            "Action",
            "Status",
            "Method",
            "Endpoint",
            "IP Address",
            "Duration (ms)",
            "Error Code",
            "Error Message"
        ])
        
        # Write data rows
        for log in logs:
            timestamp_str = log.get("timestamp", "").strftime("%Y-%m-%d %H:%M:%S") if isinstance(log.get("timestamp"), datetime) else str(log.get("timestamp") or "")
            
            writer.writerow([
                timestamp_str,
                log.get("user_id") or "",
                log.get("username") or "Anonymous",
                log.get("action") or "",
                log.get("status") or "",
                log.get("method") or "",
                log.get("endpoint") or "",
                log.get("ip_address") or "",
                log.get("duration_ms") or "",
                log.get("error_code") or "",
                log.get("error_message") or ""
            ])
        
        # Create response
        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=system_logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            }
        )
        
    except Exception as e:
        logger.error(f"Failed to export logs as CSV: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to export logs."
        )


@router.get("/export/pdf")
async def export_logs_pdf(
    user_id: Optional[str] = Query(default=None),
    action: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    search_query: Optional[str] = Query(default=None),
    current_user: dict = Depends(require_admin)
):
    """
    Export logs to PDF (Admin only)
    
    Args:
        user_id: Filter by user ID
        action: Filter by action type
        status: Filter by status
        start_date: Filter logs after this date
        end_date: Filter logs before this date
        search_query: Search term
        current_user: Current authenticated admin user
        
    Returns:
        PDF file download
    """
    try:
        # Get all matching logs (no pagination for export)
        logs = system_log_repository.get_logs(
            limit=10000,  # Large limit for export
            skip=0,
            user_id=user_id,
            action=action,
            status=status,
            start_date=start_date,
            end_date=end_date,
            search_query=search_query
        )
        
        # Create PDF in memory
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(letter))
        
        # Container for PDF elements
        elements = []
        styles = getSampleStyleSheet()
        
        # Title
        title = Paragraph("<b>System Logs Report</b>", styles['Title'])
        elements.append(title)
        elements.append(Spacer(1, 0.3 * inch))
        
        # Date range info
        date_info = f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        if start_date or end_date:
            date_info += f" | Date Range: {start_date or 'Start'} to {end_date or 'Now'}"
        date_para = Paragraph(date_info, styles['Normal'])
        elements.append(date_para)
        elements.append(Spacer(1, 0.2 * inch))
        
        # Table data
        data = [["Timestamp", "User", "Action", "Status", "Endpoint", "Duration"]]
        
        for log in logs[:100]:  # Limit to 100 for PDF readability
            timestamp_str = log.get("timestamp", "").strftime("%Y-%m-%d %H:%M") if isinstance(log.get("timestamp"), datetime) else str(log.get("timestamp", ""))
            username = (log.get("username") or "Anonymous")[:20]
            action = (log.get("action") or "")[:30]
            status = log.get("status") or ""
            endpoint = (log.get("endpoint") or "")[:40]
            duration = log.get("duration_ms")
            duration_str = f"{duration:.2f} ms" if duration else "-"
            
            data.append([
                Paragraph(timestamp_str, styles['Normal']),
                Paragraph(username, styles['Normal']),
                Paragraph(action, styles['Normal']),
                Paragraph(status, styles['Normal']),
                Paragraph(endpoint, styles['Normal']),
                Paragraph(duration_str, styles['Normal'])
            ])
        
        # Create table
        table = Table(data, colWidths=[1.2*inch, 1*inch, 1.5*inch, 0.8*inch, 2*inch, 0.8*inch])
        
        # Style table
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        
        elements.append(table)
        
        # Build PDF
        doc.build(elements)
        
        # Create response
        buffer.seek(0)
        return StreamingResponse(
            buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename=system_logs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
            }
        )
        
    except Exception as e:
        logger.error(f"Failed to export logs as PDF: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to export logs."
        )


@router.delete("/cleanup")
async def cleanup_old_logs(
    days: int = Query(default=90, ge=1, le=365),
    current_user: dict = Depends(require_admin)
):
    """
    Delete logs older than specified days (Admin only)
    
    Args:
        days: Number of days to keep
        current_user: Current authenticated admin user
        
    Returns:
        Number of logs deleted
    """
    try:
        deleted_count = system_log_repository.delete_old_logs(days=days)
        
        return {
            "message": f"Successfully deleted {deleted_count} old log entries",
            "deleted_count": deleted_count
        }
        
    except Exception as e:
        logger.error(f"Failed to cleanup logs: {e}")
        raise HTTPException(
            status_code=500,
            detail="Failed to cleanup logs."
        )
