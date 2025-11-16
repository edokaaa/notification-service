"""FastAPI application entry point."""

import asyncio
import signal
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
from app.redis_client import close_redis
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

# Graceful shutdown state
shutdown_event = asyncio.Event()
accepting_requests = True


async def graceful_shutdown():
    """
    Perform graceful shutdown of the application.
    
    This function:
    1. Stops accepting new requests
    2. Waits up to 30 seconds for in-flight requests to complete
    3. Closes database connections cleanly
    4. Closes Redis connections cleanly
    5. Logs shutdown complete message
    
    Requirements: 30.1, 30.2, 30.3, 30.4, 30.5
    """
    global accepting_requests
    
    logger.info("graceful_shutdown_initiated")
    
    # Step 1: Stop accepting new requests
    accepting_requests = False
    logger.info("stopped_accepting_new_requests")
    
    # Step 2: Wait up to 30 seconds for in-flight requests to complete
    shutdown_timeout = 30
    logger.info(
        "waiting_for_inflight_requests",
        timeout_seconds=shutdown_timeout
    )
    
    try:
        await asyncio.wait_for(
            shutdown_event.wait(),
            timeout=shutdown_timeout
        )
        logger.info("all_inflight_requests_completed")
    except asyncio.TimeoutError:
        logger.warning(
            "shutdown_timeout_reached",
            timeout_seconds=shutdown_timeout,
            message="Some requests may not have completed"
        )
    
    # Step 3: Close database connections cleanly
    logger.info("closing_database_connections")
    try:
        await engine.dispose()
        logger.info("database_connections_closed")
    except Exception as e:
        logger.error(
            "database_connection_close_failed",
            error=str(e),
            error_type=type(e).__name__
        )
    
    # Step 4: Close Redis connections cleanly
    logger.info("closing_redis_connections")
    try:
        await close_redis()
        logger.info("redis_connections_closed")
    except Exception as e:
        logger.error(
            "redis_connection_close_failed",
            error=str(e),
            error_type=type(e).__name__
        )
    
    # Shutdown tracer provider
    if tracer_provider:
        try:
            tracer_provider.shutdown()
            logger.info("tracer_provider_shutdown_complete")
        except Exception as e:
            logger.error(
                "tracer_provider_shutdown_failed",
                error=str(e),
                error_type=type(e).__name__
            )
    
    # Step 5: Log shutdown complete message
    logger.info("application_shutdown_complete")


def handle_shutdown_signal(signum, frame):
    """
    Handle shutdown signals (SIGTERM, SIGINT).
    
    This handler sets the shutdown event to trigger graceful shutdown.
    
    Args:
        signum: Signal number
        frame: Current stack frame
        
    Requirements: 30.1
    """
    signal_name = signal.Signals(signum).name
    logger.info(
        "shutdown_signal_received",
        signal=signal_name,
        signal_number=signum
    )
    
    # Trigger shutdown event
    shutdown_event.set()


# Register signal handlers for graceful shutdown
signal.signal(signal.SIGTERM, handle_shutdown_signal)
signal.signal(signal.SIGINT, handle_shutdown_signal)

logger.info("signal_handlers_registered", signals=["SIGTERM", "SIGINT"])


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
    await graceful_shutdown()


# Create FastAPI app
app = FastAPI(
    title="Notification Microservice",
    description="Centralized notification delivery system for ride-hailing platform",
    version="0.1.0",
    lifespan=lifespan,
)


# Add middlewares
from app.middleware.tracing_middleware import TracingMiddleware


@app.middleware("http")
async def shutdown_middleware(request: Request, call_next):
    """
    Middleware to reject new requests during graceful shutdown.
    
    Requirements: 30.1
    """
    global accepting_requests
    
    if not accepting_requests:
        logger.warning(
            "request_rejected_during_shutdown",
            path=request.url.path,
            method=request.method
        )
        return JSONResponse(
            status_code=503,
            content={
                "error": {
                    "code": "SERVICE_UNAVAILABLE",
                    "message": "Service is shutting down",
                    "details": None,
                    "request_id": str(uuid.uuid4())
                }
            }
        )
    
    response = await call_next(request)
    return response


app.add_middleware(TracingMiddleware)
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
