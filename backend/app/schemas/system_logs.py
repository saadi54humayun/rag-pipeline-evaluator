from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List
from datetime import datetime


class LogEntryResponse(BaseModel):
    """Schema for a single log entry response"""
    model_config = ConfigDict(populate_by_name=True)
    
    id: str = Field(..., alias="_id")
    timestamp: datetime
    user_id: Optional[str] = None
    username: Optional[str] = None
    action: str
    resource: Optional[str] = None
    status: str  # SUCCESS, FAILURE, WARNING
    method: Optional[str] = None
    endpoint: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    error_code: Optional[int] = None
    error_message: Optional[str] = None
    duration_ms: Optional[float] = None


class LogFilterRequest(BaseModel):
    """Schema for filtering log entries"""
    user_id: Optional[str] = None
    action: Optional[str] = None
    status: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    search_query: Optional[str] = None
    limit: int = Field(default=100, ge=1, le=1000)
    skip: int = Field(default=0, ge=0)


class TopAction(BaseModel):
    """Schema for top action statistics"""
    action: str
    count: int


class DailyActivity(BaseModel):
    """Schema for daily activity data"""
    date: str
    count: int


class LogStatisticsResponse(BaseModel):
    """Schema for log statistics"""
    total_logs: int
    success_count: int
    failure_count: int
    warning_count: int
    unique_users: int
    avg_response_time_ms: float
    top_actions: List[TopAction]
    daily_activity: List[DailyActivity]
    date_range: dict


class LogListResponse(BaseModel):
    """Schema for paginated log list response"""
    logs: List[LogEntryResponse]
    total: int
    limit: int
    skip: int
