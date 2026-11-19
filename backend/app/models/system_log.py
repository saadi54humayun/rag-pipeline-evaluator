from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from bson import ObjectId


class PyObjectId(str):
    """Custom type for MongoDB ObjectId"""
    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v):
        if not ObjectId.is_valid(v):
            raise ValueError("Invalid ObjectId")
        return str(v)


class SystemLog(BaseModel):
    """Model for system activity logs"""
    id: Optional[PyObjectId] = Field(default=None, alias="_id")
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    user_id: Optional[str] = Field(default=None, description="User ID who performed the action")
    username: Optional[str] = Field(default=None, description="Username for display")
    action: str = Field(..., description="Action performed (e.g., 'LOGIN', 'EVALUATE', 'EXPORT')")
    resource: Optional[str] = Field(default=None, description="Resource affected (e.g., report_id)")
    status: str = Field(..., description="Status of action (SUCCESS, FAILURE, WARNING)")
    method: Optional[str] = Field(default=None, description="HTTP method (GET, POST, etc.)")
    endpoint: Optional[str] = Field(default=None, description="API endpoint called")
    ip_address: Optional[str] = Field(default=None, description="Client IP address")
    user_agent: Optional[str] = Field(default=None, description="Client user agent")
    error_code: Optional[str] = Field(default=None, description="Error code if action failed")
    error_message: Optional[str] = Field(default=None, description="Error message details")
    duration_ms: Optional[int] = Field(default=None, description="Request duration in milliseconds")
    
    class Config:
        populate_by_name = True
        json_encoders = {ObjectId: str}
        arbitrary_types_allowed = True
