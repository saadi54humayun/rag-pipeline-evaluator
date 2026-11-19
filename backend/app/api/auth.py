from fastapi import APIRouter, HTTPException, status, Body, Request, Depends
from app.schemas.auth import (
    UserSignupRequest, UserLoginRequest, UserLoginResponse,
    PasswordResetRequest, PasswordResetWithOTPRequest, OTPRequest, OTPResendRequest,
    MessageResponse, DeleteAccountRequest, ChangePasswordRequest
)
from app.services.auth_service import auth_service
from app.middleware.rate_limiter import limiter
from app.database.repositories import user_repository
from app.core.security import verify_password, hash_password, get_current_user

router = APIRouter()

@router.post("/register", response_model=MessageResponse)
@limiter.limit("30/minute")  # Rate limit: 30 registrations per minute per IP
def register(request: Request, user_data: UserSignupRequest):
    """Register a new user (sends OTP for verification)"""
    try:
        result = auth_service.register_user(user_data)
        return MessageResponse(message=result["message"])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Registration failed. Please try again."
        )

@router.post("/verify-otp", response_model=UserLoginResponse)
@limiter.limit("50/minute")  # Rate limit: 50 OTP verifications per minute per IP
def verify_otp(request: Request, otp_data: OTPRequest):
    """Verify OTP and complete registration"""
    try:
        return auth_service.verify_otp_and_complete_registration(
            otp_data.email, otp_data.otp
        )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="OTP verification failed. Please try again."
        )

@router.post("/resend-otp", response_model=MessageResponse)
@limiter.limit("20/minute")  # Rate limit: 20 OTP resends per minute per IP
def resend_otp(request: Request, resend_data: OTPResendRequest):
    """Resend OTP for email verification"""
    try:
        result = auth_service.resend_otp(resend_data.email)
        return MessageResponse(message=result["message"])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to resend OTP. Please try again."
        )

@router.post("/login", response_model=UserLoginResponse)
@limiter.limit("60/minute")  # Rate limit: 60 login attempts per minute per IP
def login(request: Request, login_data: UserLoginRequest):
    """Authenticate user and return access token"""
    try:
        return auth_service.login_user(login_data)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Login failed. Please try again."
        )

@router.post("/forgot-password", response_model=MessageResponse)
@limiter.limit("30/minute")  # Rate limit: 30 password reset requests per minute per IP
def forgot_password(request: Request, reset_data: PasswordResetRequest):
    """Request password reset (sends OTP)"""
    try:
        result = auth_service.request_password_reset(reset_data)
        return MessageResponse(message=result["message"])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset request failed. Please try again."
        )

@router.post("/reset-password", response_model=MessageResponse)
@limiter.limit("30/minute")  # Rate limit: 30 password resets per minute per IP
def reset_password(
    request: Request,
    reset_data: PasswordResetWithOTPRequest,
):
    """Reset password using OTP"""
    try:
        result = auth_service.reset_password_with_otp(
            reset_data.email,
            reset_data.otp,
            reset_data.new_password,
        )
        return MessageResponse(message=result["message"])
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Password reset failed. Please try again."
        )


@router.post("/change-password", response_model=MessageResponse)
@limiter.limit("30/minute")  # Rate limit: 30 password changes per minute per IP
def change_password(
    request: Request,
    change_request: ChangePasswordRequest,
    current_user: dict = Depends(get_current_user)
):
    """Change password while logged in"""
    try:
        # Resolve user from JWT identity — never from the request body
        user = user_repository.get_user_by_id(current_user["user_id"])
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )

        # Verify current password
        if not verify_password(change_request.current_password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid current password"
            )

        # Hash new password
        new_password_hash = hash_password(change_request.new_password)

        # Update password in database
        success = user_repository.update_user_password(user["_id"], new_password_hash)

        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update password. Please try again."
            )

        return MessageResponse(
            message="Password changed successfully",
            success=True
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred. Please try again."
        )

@router.post("/delete-account", response_model=MessageResponse)
@limiter.limit("10/minute")  # Rate limit: 10 account deletions per minute per IP
def delete_account(
    request: Request,
    delete_request: DeleteAccountRequest,
    current_user: dict = Depends(get_current_user)
):
    """Delete user account"""
    try:
        # Validate confirmation text
        if delete_request.confirmation.lower() != "delete my account":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please type exactly 'delete my account' to confirm deletion"
            )

        # Resolve user from JWT identity — never from the request body
        user = user_repository.get_user_by_id(current_user["user_id"])
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found"
            )

        # Verify password as a second factor before destructive action
        if not verify_password(delete_request.password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid password"
            )

        # Soft delete the user
        success = user_repository.delete_user(user["_id"])

        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to delete account. Please try again."
            )

        return MessageResponse(
            message="Account deleted successfully. We're sorry to see you go!",
            success=True
        )

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An error occurred. Please try again."
        )