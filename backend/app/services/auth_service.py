import secrets
import logging
import smtplib
import ssl
from email.message import EmailMessage
from typing import Dict, Optional
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status
from app.core.security import (
    hash_password, verify_password, create_access_token,
    create_reset_token, verify_reset_token
)
from app.database.repositories import user_repository
from app.database.otp_repository import otp_repository, _as_utc
from app.schemas.auth import (
    UserSignupRequest, UserLoginRequest, UserLoginResponse,
    PasswordResetRequest, PasswordResetConfirm
)
from app.config.settings import settings

logger = logging.getLogger(__name__)

class AuthService:
    """Service class for authentication operations"""

    _MAX_OTP_ATTEMPTS = 5
    _OTP_LOCKOUT_MINUTES = 15
    _OTP_TTL_MINUTES = 10

    def generate_otp(self) -> str:
        """Generate 6-digit OTP"""
        return str(secrets.randbelow(900000) + 100000)

    def _validate_otp(self, stored: Dict, provided_otp: str, email: str) -> None:
        """Validate the provided OTP and enforce per-email brute-force limits.

        Persists attempt increments to MongoDB so they survive worker restarts.
        Must be called after the expiry check.
        Raises HTTPException on any failure.
        """
        locked_until = _as_utc(stored.get("locked_until"))
        if locked_until and datetime.now(timezone.utc) < locked_until:
            retry_after = int((locked_until - datetime.now(timezone.utc)).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed attempts. Try again in {max(1, retry_after // 60)} minute(s).",
                headers={"Retry-After": str(retry_after)},
            )

        stored_otp_val = stored.get("otp")
        if stored_otp_val is None or str(stored_otp_val).strip() != str(provided_otp).strip():
            new_attempts = stored.get("attempts", 0) + 1
            if new_attempts >= self._MAX_OTP_ATTEMPTS:
                lockout_until = datetime.now(timezone.utc) + timedelta(minutes=self._OTP_LOCKOUT_MINUTES)
                otp_repository.update_attempts(
                    email=email,
                    attempts=new_attempts,
                    locked_until=lockout_until,
                    cancel_pending=True,
                )
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Too many failed attempts. Try again in {self._OTP_LOCKOUT_MINUTES} minutes.",
                )
            remaining = self._MAX_OTP_ATTEMPTS - new_attempts
            otp_repository.update_attempts(email=email, attempts=new_attempts)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid OTP. {remaining} attempt(s) remaining.",
            )

    def send_otp_email(self, email: str, otp: str, purpose: str = "verification") -> bool:
        """Deliver an OTP using SMTP-over-SSL without logging sensitive values."""
        if not all((
            settings.smtp_host,
            settings.smtp_user,
            settings.smtp_pass,
            settings.mail_from,
        )):
            logger.error("SMTP email configuration is incomplete")
            return False

        if not settings.smtp_secure or settings.smtp_port != 465:
            logger.error("SMTP must use implicit TLS on port 465")
            return False

        try:
            subject = "Email Verification" if purpose == "verification" else "Password Reset"
            content = f"Your OTP is: {otp}. Valid for 10 minutes."

            message = EmailMessage()
            message["Subject"] = subject
            message["From"] = settings.mail_from
            message["To"] = email
            message.set_content(content)

            tls_context = ssl.create_default_context()
            with smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                context=tls_context,
                timeout=10,
            ) as smtp:
                smtp.login(settings.smtp_user, settings.smtp_pass)
                smtp.send_message(message)
            return True
        except Exception:
            # Exception strings can contain SMTP server responses; do not emit them
            # because they may include sensitive message or authentication details.
            logger.error("SMTP OTP email delivery failed")
            return False
    
    def register_user(self, user_data: UserSignupRequest) -> Dict[str, str]:
        """Register a new user (step 1: send OTP)"""
        existing_user = user_repository.get_user_by_email(user_data.email)
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User with this email already exists",
            )

        otp = self.generate_otp()
        otp_expiry = datetime.now(timezone.utc) + timedelta(minutes=self._OTP_TTL_MINUTES)

        pending_user = {
            "name": user_data.name,
            "email": user_data.email,
            "password_hash": hash_password(user_data.password),
            "role": "developer",
            "status": "active",
            "is_email_verified": True,
            "created_at": datetime.now(timezone.utc),
        }

        otp_repository.upsert(user_data.email, {
            "otp": otp,
            "expires_at": otp_expiry,
            "purpose": "registration",
            "attempts": 0,
            "locked_until": None,
            "pending_user": pending_user,
        })

        email_sent = self.send_otp_email(user_data.email, otp, "verification")

        return {
            "message": "OTP sent to email for verification",
            "email_sent": str(email_sent),
        }
    
    def verify_otp_and_complete_registration(self, email: str, otp: str) -> UserLoginResponse:
        """Verify OTP and complete user registration"""
        stored = otp_repository.get(email)
        if not stored:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No OTP found for this email",
            )

        expires_at = _as_utc(stored.get("expires_at"))
        if expires_at is None or expires_at < datetime.now(timezone.utc):
            otp_repository.delete(email)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP has expired",
            )

        self._validate_otp(stored, otp, email)

        pending_user = stored.get("pending_user")
        if not pending_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No pending registration found",
            )

        user_id = user_repository.create_user(pending_user)
        otp_repository.delete(email)

        access_token = create_access_token(data={
            "sub": user_id,
            "email": email,
            "role": pending_user.get("role", "developer"),
        })

        return UserLoginResponse(
            access_token=access_token,
            token_type="bearer",
            user_id=user_id,
            name=pending_user["name"],
            email=pending_user["email"],
            role="developer",
        )
    
    def login_user(self, login_data: UserLoginRequest) -> UserLoginResponse:
        """Authenticate user and return access token"""
        # Get user from database
        user = user_repository.get_user_by_email(login_data.email)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Verify password
        if not verify_password(login_data.password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Check user status (with default for backward compatibility)
        user_status = user.get("status", "active")  # Default to "active" if not set
        if user_status != "active":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is not active"
            )
        
        # Update last login
        user_repository.update_last_login(user["_id"])
        
        # Create access token with user ID, email, and role
        access_token = create_access_token(data={
            "sub": user["_id"],
            "email": user["email"],
            "role": user.get("role", "developer")
        })
        
        return UserLoginResponse(
            access_token=access_token,
            token_type="bearer",
            user_id=user["_id"],
            name=user["name"],
            email=user["email"],
            role=user.get("role", "developer")  # Default to "developer" if not set
        )
    
    def request_password_reset(self, reset_data: PasswordResetRequest) -> Dict[str, str]:
        """Send password reset OTP"""
        user = user_repository.get_user_by_email(reset_data.email)
        if not user:
            return {"message": "If the email exists, a reset OTP has been sent"}

        otp = self.generate_otp()
        otp_expiry = datetime.now(timezone.utc) + timedelta(minutes=self._OTP_TTL_MINUTES)

        otp_repository.upsert(reset_data.email, {
            "otp": otp,
            "expires_at": otp_expiry,
            "purpose": "password_reset",
            "attempts": 0,
            "locked_until": None,
        })

        self.send_otp_email(reset_data.email, otp, "password_reset")

        return {"message": "If the email exists, a reset OTP has been sent"}
    
    def reset_password_with_otp(self, email: str, otp: str, new_password: str) -> Dict[str, str]:
        """Reset password using OTP"""
        stored = otp_repository.get(email)
        if not stored or stored.get("purpose") != "password_reset":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No password reset OTP found for this email",
            )

        expires_at = _as_utc(stored.get("expires_at"))
        if expires_at is None or expires_at < datetime.now(timezone.utc):
            otp_repository.delete(email)
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OTP has expired",
            )

        self._validate_otp(stored, otp, email)

        if not new_password or len(new_password) < 6:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="New password must be at least 6 characters long",
            )

        new_password_hash = hash_password(new_password)
        success = user_repository.update_password(email, new_password_hash)

        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to update password",
            )

        otp_repository.delete(email)

        return {"message": "Password reset successfully"}
    
    def resend_otp(self, email: str) -> Dict[str, str]:
        """Resend OTP for email verification"""
        existing = otp_repository.get(email)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No pending operation found for this email",
            )

        locked_until = _as_utc(existing.get("locked_until"))
        if locked_until and datetime.now(timezone.utc) < locked_until:
            retry_after = int((locked_until - datetime.now(timezone.utc)).total_seconds())
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed attempts. Try again in {max(1, retry_after // 60)} minute(s).",
                headers={"Retry-After": str(retry_after)},
            )

        otp = self.generate_otp()
        otp_expiry = datetime.now(timezone.utc) + timedelta(minutes=self._OTP_TTL_MINUTES)
        purpose = existing.get("purpose", "verification")

        update_doc = {
            "otp": otp,
            "expires_at": otp_expiry,
            "purpose": purpose,
            "attempts": 0,
            "locked_until": None,
        }
        if existing.get("pending_user"):
            update_doc["pending_user"] = existing["pending_user"]

        otp_repository.upsert(email, update_doc)
        self.send_otp_email(email, otp, purpose)

        return {"message": "New OTP sent to email"}

# Create global service instance
auth_service = AuthService()
