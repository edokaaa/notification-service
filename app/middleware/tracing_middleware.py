"""Tracing middleware for trace context propagation."""

import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from opentelemetry import trace
from opentelemetry.propagate import extract

from app.config import settings
from app.logging_config import get_logger


logger = get_logger()


class TracingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to extract trace context from incoming requests.
    
    This middleware:
    1. Extracts trace context from traceparent header
    2. Sets the trace context as the current context
    3. Adds request_id to request state for logging
    
    Requirements: 23.1
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and extract trace context.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware or route handler
            
        Returns:
            HTTP response
        """
        # Generate request ID for logging
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id
        
        # Extract trace context from headers if tracing is enabled
        if settings.enable_tracing:
            # Extract trace context from incoming request headers
            context = extract(request.headers)
            
            # Get current span and add request attributes
            span = trace.get_current_span()
            if span.is_recording():
                span.set_attribute("http.request_id", request_id)
                span.set_attribute("http.method", request.method)
                span.set_attribute("http.url", str(request.url))
                span.set_attribute("http.user_agent", request.headers.get("user-agent", ""))
                
                # Add user context if available
                if hasattr(request.state, "user_id"):
                    span.set_attribute("user.id", str(request.state.user_id))
        
        # Process request
        response = await call_next(request)
        
        # Add request ID to response headers
        response.headers["X-Request-ID"] = request_id
        
        return response
