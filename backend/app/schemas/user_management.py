"""Schemas for user management operations (UC-018)"""
from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List
from datetime import datetime


class UserRoleUpdate(BaseModel):
    """Schema for updating user role"""
    role: str = Field(..., description="User role: 'developer' or 'admin'")


class UserPermissionsUpdate(BaseModel):
    """Schema for updating user permissions"""
    role: str = Field(..., description="User role: 'developer' or 'admin'")
    permissions: Optional[dict] = Field(
        default=None, 
        description="Specific permissions for the user"
    )


class UserStatusUpdate(BaseModel):
    """Schema for updating user status"""
    status: str = Field(..., description="User status: 'active', 'inactive', or 'suspended'")


class BulkRoleUpdate(BaseModel):
    """Schema for bulk updating user roles"""
    user_ids: List[str] = Field(..., min_length=1, description="List of user IDs to update")
    role: str = Field(..., description="Role to assign to all specified users")


class UserResponse(BaseModel):
    """Schema for user response in management context"""
    id: str = Field(..., alias="_id")
    name: str
    email: str
    role: str
    status: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    last_login: Optional[datetime] = None
    is_email_verified: bool = False

    class Config:
        populate_by_name = True


class UserListResponse(BaseModel):
    """Schema for paginated user list response"""
    users: List[UserResponse]
    total: int
    limit: int
    offset: int


class CreateUserRequest(BaseModel):
    """Schema for admin creating a new user with role"""
    name: str = Field(..., min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=100)
    role: str = Field(default="developer", description="User role: 'developer' or 'admin'")


class UserManagementMessageResponse(BaseModel):
    """Generic message response for user management operations"""
    message: str
    success: bool = True
    user_id: Optional[str] = None
