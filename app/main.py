"""FastAPI application entry point."""

import uuid
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.config import settings
from app.database import engine
from app.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ChannelDisabledError,
    RateLimitExceededError,
    TemplateNotFoundError,
    NotificationServiceError,
)
from app.logging_config import configure_logging, get_logger
from app.middleware.auth_middleware import JWTAuthMiddleware
from app.routers import notifications, health, delivery_logs
from app.schemas import ErrorDetail, ErrorResponse
from app.tracing import (
    configure_tracing,
    instrument_fastapi,
    instrument_sqlalchemy,
    instrument_redis,
)

# Import Prometheus metrics
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response


# Configure structured logging
configure_logging(log_level=settings.log_level)
logger = get_logger()

# Configure distributed tracing
tracer_provider = configure_tracing()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown events."""
    # Startup
    logger.info("application_starting", app_env=settings.app_env)
    settings.log_startup_config()
    
    # Instrument components for tracing
    if settings.enable_tracing:
        instrument_fastapi(app)
        instrument_sqlalchemy(engine)
        instrument_redis()
        logger.info("tracing_instrumentation_complete")
    
    yield
    # Shutdown
    logger.info("application_shutting_down")
    await engine.dispose()
    
    # Shutdown tracer provider
    if tracer_provider:
        tracer_provider.shutdown()
        logger.info("tracer_provider_shutdown_complete")
    
    logger.info("application_shutdown_complete")


# Create FastAPI app
app = FastAPI(
    title="Notification Microservice",
    description="Centralized notification delivery system for ride-hailing platform",
    version="0.1.0",
    lifespan=lifespan,
)


# Add JWT authentication middleware
app.add_middleware(JWTAuthMiddleware)


# Exception handlers
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Handle Pydantic validation errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    logger.warning(
        "validation_error",
        request_id=str(request_id),
        path=request.url.path,
        method=request.method,
        errors=exc.errors()
    )
    
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "INVALID_REQUEST",
                "message": "Request validation failed",
                "details": {"errors": exc.errors()},
                "request_id": str(request_id)
            }
        }
    )


@app.exception_handler(RateLimitExceededError)
async def rate_limit_exception_handler(request: Request, exc: RateLimitExceededError):
    """Handle rate limit exceeded errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    return JSONResponse(
        status_code=429,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": {"retry_after": exc.retry_after},
                "request_id": str(request_id)
            }
        },
        headers={"Retry-After": str(exc.retry_after)}
    )


@app.exception_handler(AuthenticationError)
async def authentication_exception_handler(request: Request, exc: AuthenticationError):
    """Handle authentication errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    return JSONResponse(
        status_code=401,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": None,
                "request_id": str(request_id)
            }
        }
    )


@app.exception_handler(AuthorizationError)
async def authorization_exception_handler(request: Request, exc: AuthorizationError):
    """Handle authorization errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    return JSONResponse(
        status_code=403,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": None,
                "request_id": str(request_id)
            }
        }
    )


@app.exception_handler(ChannelDisabledError)
async def channel_disabled_exception_handler(request: Request, exc: ChannelDisabledError):
    """Handle channel disabled errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": None,
                "request_id": str(request_id)
            }
        }
    )


@app.exception_handler(TemplateNotFoundError)
async def template_not_found_exception_handler(request: Request, exc: TemplateNotFoundError):
    """Handle template not found errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": None,
                "request_id": str(request_id)
            }
        }
    )


@app.exception_handler(NotificationServiceError)
async def notification_service_exception_handler(request: Request, exc: NotificationServiceError):
    """Handle generic notification service errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": None,
                "request_id": str(request_id)
            }
        }
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """Handle unexpected errors."""
    request_id = getattr(request.state, "request_id", uuid.uuid4())
    
    logger.error(
        "unhandled_exception",
        request_id=str(request_id),
        path=request.url.path,
        method=request.method,
        error_type=type(exc).__name__,
        error_message=str(exc),
        exc_info=True
    )
    
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred",
                "details": {"error": str(exc)},
                "request_id": str(request_id)
            }
        }
    )


# Include routers
app.include_router(notifications.router, tags=["notifications"])
app.include_router(health.router, tags=["health"])
app.include_router(delivery_logs.router, tags=["delivery-logs"])


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "service": "Notification Microservice",
        "version": "0.1.0",
        "status": "running",
        "timestamp": datetime.utcnow().isoformat()
    }


@app.get("/metrics")
async def metrics(request: Request):
    """
    Prometheus metrics endpoint.
    
    Exposes metrics in Prometheus format for scraping.
    Access should be restricted to internal network only via Nginx configuration.
    
    Returns:
        Response: Prometheus metrics in text format
        
    Requirements: 22.1
    """
    logger.debug(
        "metrics_endpoint_accessed",
        client_ip=request.client.host if request.client else "unknown"
    )
    
    # Generate Prometheus metrics
    metrics_data = generate_latest()
    
    return Response(
        content=metrics_data,
        media_type=CONTENT_TYPE_LATEST
    )
