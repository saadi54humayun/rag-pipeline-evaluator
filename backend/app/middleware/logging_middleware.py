from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from typing import Callable, Optional
import time
from datetime import datetime, timezone
import logging

from app.database.system_log_repository import system_log_repository
from app.core.security import decode_access_token

logger = logging.getLogger(__name__)


class LoggingMiddleware(BaseHTTPMiddleware):
    """Middleware to automatically log all API requests"""
    
    async def dispatch(self, request: Request, call_next: Callable):
        """
        Process request and log details
        
        Args:
            request: The incoming request
            call_next: Function to call next middleware/route
            
        Returns:
            Response object
        """
        # Start timer
        start_time = time.time()
        
        # Extract request details
        method = request.method
        endpoint = str(request.url.path)
        ip_address = request.client.host if request.client else None
        user_agent = request.headers.get("user-agent", "")
        
        # Extract user info from JWT token in Authorization header
        user_id = None
        username = None
        try:
            auth_header = request.headers.get("authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header.split(" ")[1]
                payload = decode_access_token(token)
                user_id = payload.get("sub")
                username = payload.get("email", "").split("@")[0]  # Use email prefix as username
        except Exception as e:
            # If token decoding fails, user remains None (anonymous)
            logger.debug(f"Could not decode token: {e}")
        
        # Determine action from endpoint
        action = self._determine_action(method, endpoint)
        
        # Initialize log data
        log_data = {
            "timestamp": datetime.now(timezone.utc),
            "user_id": user_id,
            "username": username,
            "action": action,
            "resource": endpoint,
            "method": method,
            "endpoint": endpoint,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "status": "SUCCESS",
            "error_code": None,
            "error_message": None,
            "duration_ms": None
        }
        
        # Process request
        response = None
        try:
            response = await call_next(request)
            
            # Update status based on response
            if response.status_code >= 500:
                log_data["status"] = "FAILURE"
                log_data["error_code"] = response.status_code
            elif response.status_code >= 400:
                log_data["status"] = "WARNING"
                log_data["error_code"] = response.status_code
            else:
                log_data["status"] = "SUCCESS"
            
            return response
            
        except Exception as e:
            # Log exception
            log_data["status"] = "FAILURE"
            log_data["error_message"] = str(e)
            logger.error(f"Request failed: {e}")
            raise
            
        finally:
            # Calculate duration
            duration_ms = (time.time() - start_time) * 1000
            log_data["duration_ms"] = round(duration_ms, 2)
            
            # Skip logging for health checks and static files
            if not self._should_skip_logging(endpoint):
                # Log to database (async, non-blocking)
                try:
                    system_log_repository.log_action(log_data)
                except Exception as e:
                    logger.error(f"Failed to log action to database: {e}")
    
    def _get_auth_action(self, endpoint: str) -> Optional[str]:
        """Get action for authentication endpoints"""
        if "/auth/login" in endpoint:
            return "LOGIN"
        elif "/auth/register" in endpoint:
            return "REGISTER"
        elif "/auth/logout" in endpoint:
            return "LOGOUT"
        return None
    
    def _get_user_action(self, method: str) -> str:
        """Get action for user endpoints"""
        if method == "POST":
            return "CREATE_USER"
        elif method in ["PUT", "PATCH"]:
            return "UPDATE_USER"
        elif method == "DELETE":
            return "DELETE_USER"
        else:
            return "VIEW_USER"
    
    def _get_report_action(self, method: str, endpoint: str) -> str:
        """Get action for report endpoints"""
        if "/bookmark" in endpoint:
            return "TOGGLE_BOOKMARK"
        elif "/export" in endpoint:
            return "EXPORT_REPORT"
        elif method == "POST":
            return "CREATE_REPORT"
        elif method in ["PUT", "PATCH"]:
            return "UPDATE_REPORT"
        elif method == "DELETE":
            return "DELETE_REPORT"
        else:
            return "VIEW_REPORT"
    
    def _determine_action(self, method: str, endpoint: str) -> str:
        """
        Determine action type from method and endpoint
        
        Args:
            method: HTTP method
            endpoint: Request endpoint
            
        Returns:
            Action string
        """
        # Check auth endpoints
        auth_action = self._get_auth_action(endpoint)
        if auth_action:
            return auth_action
        
        # Check other endpoints
        if "/users" in endpoint:
            return self._get_user_action(method)
        elif "/rag-evaluation" in endpoint:
            return "RUN_EVALUATION"
        elif "/report" in endpoint:
            return self._get_report_action(method, endpoint)
        elif "/logs" in endpoint or "/system-logs" in endpoint:
            return "VIEW_LOGS"
        else:
            return f"{method}_{endpoint.replace('/', '_').upper()}"
    
    def _should_skip_logging(self, endpoint: str) -> bool:
        """
        Check if endpoint should skip logging
        
        Args:
            endpoint: Request endpoint
            
        Returns:
            True if should skip logging
        """
        skip_patterns = [
            "/health",
            "/docs",
            "/openapi.json",
            "/favicon.ico",
            "/static/",
            "/_next/"
        ]
        
        return any(pattern in endpoint for pattern in skip_patterns)
