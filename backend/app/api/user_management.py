"""User Management Routes (UC-018)

This module implements user management functionality for administrators:
- List all users with filtering and pagination
- Get user details
- Update user roles (developer, admin)
- Update user status (active, inactive, suspended)
- Bulk update user roles
- Create new users with assigned roles
- Delete users
"""

from fastapi import APIRouter, HTTPException, Depends, Query, status
from typing import Optional, List
from datetime import datetime, timezone
from bson import ObjectId
import logging

from app.core.security import security_manager
from app.utils.query_validation import validate_search_query, QueryValidationError

logger = logging.getLogger(__name__)
from app.database.repositories import user_repository
from app.schemas.user_management import (
    UserRoleUpdate,
    UserPermissionsUpdate,
    UserStatusUpdate,
    BulkRoleUpdate,
    UserResponse,
    UserListResponse,
    CreateUserRequest,
    UserManagementMessageResponse
)

router = APIRouter()

# Valid roles and statuses
VALID_ROLES = ["developer", "admin"]
VALID_STATUSES = ["active", "inactive", "suspended"]


def require_admin(current_user: dict = Depends(security_manager.get_current_user)) -> dict:
    """Dependency to require admin role"""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied. Admin privileges required."
        )
    return current_user


@router.get("/users", response_model=UserListResponse)
async def get_all_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    search: Optional[str] = Query(default=None, description="Search by name or email"),
    role: Optional[str] = Query(default=None, description="Filter by role"),
    status_filter: Optional[str] = Query(default=None, alias="status", description="Filter by status"),
    current_user: dict = Depends(require_admin)
):
    """
    Get all users with pagination and filtering.
    Only accessible by admins.
    """
    try:
        # Build filter query
        filter_query = {"status": {"$ne": "deleted"}}
        
        if search:
            try:
                search = validate_search_query(search)
            except QueryValidationError as e:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid search query")
            filter_query["$or"] = [
                {"name": {"$regex": search, "$options": "i"}},
                {"email": {"$regex": search, "$options": "i"}}
            ]
        
        if role and role in VALID_ROLES:
            filter_query["role"] = role
        
        if status_filter and status_filter in VALID_STATUSES:
            filter_query["status"] = status_filter
        
        # Get users from repository with filter
        collection = user_repository.collection
        
        # Get total count
        total = collection.count_documents(filter_query)
        
        # Get paginated results
        cursor = collection.find(
            filter_query,
            {"password_hash": 0}  # Exclude password hash
        ).sort("created_at", -1).skip(offset).limit(limit)
        
        users = []
        for user in cursor:
            user["_id"] = str(user["_id"])
            users.append(user)
        
        return UserListResponse(
            users=users,
            total=total,
            limit=limit,
            offset=offset
        )
    except Exception as e:
        logger.error(f"Failed to fetch users: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch users."
        )


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user_by_id(
    user_id: str,
    current_user: dict = Depends(require_admin)
):
    """
    Get a specific user by ID.
    Only accessible by admins.
    """
    try:
        user = user_repository.get_user_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User does not exist."
            )
        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to fetch user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch user."
        )


@router.put("/users/{user_id}/role", response_model=UserManagementMessageResponse)
async def update_user_role(
    user_id: str,
    role_update: UserRoleUpdate,
    current_user: dict = Depends(require_admin)
):
    """
    Update a user's role.
    Only accessible by admins.
    
    Roles:
    - developer: Standard user, can evaluate pipelines and view reports
    - admin: Full access including user management and system logs
    """
    # Validate role
    if role_update.role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Please choose a valid option: {', '.join(VALID_ROLES)}"
        )
    
    # Prevent admin from demoting themselves
    if user_id == current_user.get("user_id") and role_update.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot demote your own admin role. Another admin must do this."
        )
    
    try:
        # Check if user exists
        user = user_repository.get_user_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User does not exist."
            )
        
        # Update role
        success = user_repository.update_user(user_id, {"role": role_update.role})
        
        if success:
            return UserManagementMessageResponse(
                message=f"User role updated successfully to '{role_update.role}'.",
                success=True,
                user_id=user_id
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to update role. Please try again later."
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update role for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update role. Please try again later."
        )


@router.put("/users/{user_id}/status", response_model=UserManagementMessageResponse)
async def update_user_status(
    user_id: str,
    status_update: UserStatusUpdate,
    current_user: dict = Depends(require_admin)
):
    """
    Update a user's status.
    Only accessible by admins.
    
    Statuses:
    - active: User can log in and use the system
    - inactive: User account is disabled
    - suspended: User account is temporarily suspended
    """
    # Validate status
    if status_update.status not in VALID_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid status. Please choose a valid option: {', '.join(VALID_STATUSES)}"
        )
    
    # Prevent admin from deactivating themselves
    if user_id == current_user.get("user_id") and status_update.status != "active":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate your own account."
        )
    
    try:
        # Check if user exists
        user = user_repository.get_user_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User does not exist."
            )
        
        # Update status
        success = user_repository.update_user(user_id, {"status": status_update.status})
        
        if success:
            return UserManagementMessageResponse(
                message=f"User status updated successfully to '{status_update.status}'.",
                success=True,
                user_id=user_id
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to update status. Please try again later."
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update status for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update status. Please try again later."
        )


@router.post("/users/bulk-role-update", response_model=UserManagementMessageResponse)
async def bulk_update_roles(
    bulk_update: BulkRoleUpdate,
    current_user: dict = Depends(require_admin)
):
    """
    Bulk update roles for multiple users.
    Only accessible by admins.
    """
    # Validate role
    if bulk_update.role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Please choose a valid option: {', '.join(VALID_ROLES)}"
        )
    
    # Prevent admin from including themselves in a demotion
    if current_user.get("user_id") in bulk_update.user_ids and bulk_update.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot include your own account in a role demotion."
        )
    
    try:
        collection = user_repository.collection
        
        # Convert string IDs to ObjectId
        object_ids = [ObjectId(uid) for uid in bulk_update.user_ids]
        
        # Update all users
        result = collection.update_many(
            {"_id": {"$in": object_ids}},
            {"$set": {"role": bulk_update.role, "updated_at": datetime.now(timezone.utc)}}
        )
        
        return UserManagementMessageResponse(
            message=f"Successfully updated {result.modified_count} user(s) to role '{bulk_update.role}'.",
            success=True
        )
    except Exception as e:
        logger.error(f"Failed bulk role update: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update roles. Please try again later."
        )


@router.post("/users", response_model=UserManagementMessageResponse)
async def create_user_with_role(
    user_data: CreateUserRequest,
    current_user: dict = Depends(require_admin)
):
    """
    Create a new user with an assigned role.
    Only accessible by admins.
    This bypasses email verification.
    """
    # Validate role
    if user_data.role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Please choose a valid option: {', '.join(VALID_ROLES)}"
        )
    
    try:
        # Check if user already exists
        existing_user = user_repository.get_user_by_email(user_data.email)
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A user with this email already exists."
            )
        
        # Create user
        from app.core.security import hash_password
        
        new_user = {
            "name": user_data.name,
            "email": user_data.email,
            "password_hash": hash_password(user_data.password),
            "role": user_data.role,
            "status": "active",
            "is_email_verified": True,  # Admin-created users are pre-verified
            "created_at": datetime.now(timezone.utc)
        }
        
        user_id = user_repository.create_user(new_user)
        
        return UserManagementMessageResponse(
            message=f"User '{user_data.name}' created successfully with role '{user_data.role}'.",
            success=True,
            user_id=user_id
        )
    except HTTPException:
        raise
    except ValueError as e:
        logger.warning(f"User creation validation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user data provided",
        )
    except Exception as e:
        logger.error(f"Failed to create user: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create user. Please try again later."
        )


@router.delete("/users/{user_id}", response_model=UserManagementMessageResponse)
async def delete_user(
    user_id: str,
    current_user: dict = Depends(require_admin)
):
    """
    Delete a user (soft delete - sets status to 'deleted').
    Only accessible by admins.
    """
    # Prevent admin from deleting themselves
    if user_id == current_user.get("user_id"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account through user management."
        )
    
    try:
        # Check if user exists
        user = user_repository.get_user_by_id(user_id)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User does not exist."
            )
        
        # Soft delete
        success = user_repository.delete_user(user_id)
        
        if success:
            return UserManagementMessageResponse(
                message="User deleted successfully.",
                success=True,
                user_id=user_id
            )
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unable to delete user. Please try again later."
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to delete user. Please try again later."
        )


@router.get("/roles", response_model=List[str])
async def get_available_roles(
    current_user: dict = Depends(require_admin)
):
    """
    Get list of available roles.
    Only accessible by admins.
    """
    return VALID_ROLES


@router.get("/statuses", response_model=List[str])
async def get_available_statuses(
    current_user: dict = Depends(require_admin)
):
    """
    Get list of available statuses.
    Only accessible by admins.
    """
    return VALID_STATUSES
