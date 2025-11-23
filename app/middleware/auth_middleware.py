"""JWT authentication middleware for FastAPI."""

import uuid
from typing import Callable
import structlog

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.services.auth_service import (
    AuthenticationError,
    auth_service,
)


logger = structlog.get_logger(__name__)


class JWTAuthMiddleware(BaseHTTPMiddleware):
    """Middleware to validate JWT tokens and store user context in request state."""
    
    # Paths that don't require authentication
    EXCLUDED_PATHS = {
        "/",
        "/health",
        "/metrics",
        "/docs",
        "/redoc",
        "/openapi.json",
    }
    
    async def dispatch(
        self,
        request: Request,
        call_next: Callable
    ) -> Response:
        """
        Process request and validate JWT if required.
        
        Args:
            request: FastAPI request object
            call_next: Next middleware/handler in chain
            
        Returns:
            Response from next handler or 401 error
        """
        # Generate request ID for tracing
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Skip authentication for excluded paths
        if request.url.path in self.EXCLUDED_PATHS:
            return await call_next(request)
        
        # Extract Authorization header
        auth_header = request.headers.get("Authorization")
        
        if not auth_header:
            logger.warning(
                "authentication_failed_missing_header",
                request_id=request_id,
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=401,
                content={
                    "error": {
                        "code": "INVALID_TOKEN",
                        "message": "Missing Authorization header",
                        "details": None,
                        "request_id": request_id
                    }
                }
            )
        
        # Check Bearer token format
        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return JSONResponse(
                status_code=401,
                content={
                    "error": {
                        "code": "INVALID_TOKEN",
                        "message": "Invalid Authorization header format. Expected 'Bearer <token>'",
                        "details": None,
                        "request_id": request_id
                    }
                }
            )
        
        token = parts[1]
        
        # Validate token and extract user context
        try:
            user_context = auth_service.extract_user_context(token)
            
            # Store user context in request state for use in route handlers
            request.state.user_context = user_context
            request.state.user_id = user_context.user_id
            request.state.user_role = user_context.role
            request.state.is_service = user_context.is_service
            
        except AuthenticationError as e:
            logger.warning(
                "authentication_failed",
                request_id=request_id,
                path=request.url.path,
                method=request.method,
                error=str(e)
            )
            return JSONResponse(
                status_code=401,
                content={
                    "error": {
                        "code": "INVALID_TOKEN",
                        "message": str(e),
                        "details": None,
                        "request_id": request_id
                    }
                }
            )
        except Exception as e:
            # Catch any unexpected errors during authentication
            logger.error(
                "authentication_processing_error",
                request_id=request_id,
                path=request.url.path,
                method=request.method,
                error=str(e),
                error_type=type(e).__name__,
                exc_info=True
            )
            return JSONResponse(
                status_code=500,
                content={
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "Authentication processing failed",
                        "details": {"error": str(e)},
                        "request_id": request_id
                    }
                }
            )
        
        # Continue to next handler
        response = await call_next(request)
        
        # Add request ID to response headers for tracing
        response.headers["X-Request-ID"] = request_id
        
        return response
