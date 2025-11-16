"""OpenTelemetry distributed tracing configuration."""

from typing import Optional
import socket

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

from app.config import settings
from app.logging_config import get_logger


logger = get_logger()


def configure_tracing() -> Optional[TracerProvider]:
    """
    Configure OpenTelemetry distributed tracing.
    
    Sets up:
    - TracerProvider with service resource information
    - Span exporters (OTLP/Jaeger or Console for development)
    - Automatic instrumentation for FastAPI, SQLAlchemy, and Redis
    
    Returns:
        TracerProvider if tracing is enabled, None otherwise
        
    Requirements: 23.4, 23.5
    """
    if not settings.enable_tracing:
        logger.info("distributed_tracing_disabled")
        return None
    
    logger.info(
        "configuring_distributed_tracing",
        sample_rate=settings.trace_sample_rate,
        jaeger_endpoint=settings.jaeger_endpoint
    )
    
    # Create resource with service information
    resource = Resource.create({
        SERVICE_NAME: settings.app_name,
        SERVICE_VERSION: "0.1.0",
        "deployment.environment": settings.app_env,
        "host.name": socket.gethostname(),
    })
    
    # Create tracer provider
    tracer_provider = TracerProvider(
        resource=resource,
        sampler=trace.sampling.TraceIdRatioBased(settings.trace_sample_rate)
    )
    
    # Configure span exporter
    if settings.jaeger_endpoint:
        # Use OTLP exporter for Jaeger
        logger.info("configuring_otlp_exporter", endpoint=settings.jaeger_endpoint)
        span_exporter = OTLPSpanExporter(
            endpoint=settings.jaeger_endpoint,
            insecure=True  # Use insecure for development, configure TLS for production
        )
    else:
        # Use console exporter for development
        logger.info("configuring_console_exporter")
        span_exporter = ConsoleSpanExporter()
    
    # Add batch span processor
    tracer_provider.add_span_processor(
        BatchSpanProcessor(span_exporter)
    )
    
    # Set global tracer provider
    trace.set_tracer_provider(tracer_provider)
    
    logger.info("distributed_tracing_configured")
    
    return tracer_provider


def instrument_fastapi(app) -> None:
    """
    Instrument FastAPI application with OpenTelemetry.
    
    Automatically creates spans for all HTTP requests with:
    - Request method and path
    - Response status code
    - Request duration
    
    Args:
        app: FastAPI application instance
        
    Requirements: 23.4
    """
    if not settings.enable_tracing:
        return
    
    logger.info("instrumenting_fastapi")
    
    FastAPIInstrumentor.instrument_app(
        app,
        excluded_urls="/health,/metrics"  # Don't trace health checks and metrics
    )


def instrument_sqlalchemy(engine) -> None:
    """
    Instrument SQLAlchemy engine with OpenTelemetry.
    
    Automatically creates spans for all database queries with:
    - SQL statement
    - Database name
    - Query duration
    
    Args:
        engine: SQLAlchemy async engine instance
        
    Requirements: 23.4
    """
    if not settings.enable_tracing:
        return
    
    logger.info("instrumenting_sqlalchemy")
    
    SQLAlchemyInstrumentor().instrument(
        engine=engine.sync_engine,  # Use sync_engine for instrumentation
        enable_commenter=True,  # Add trace context to SQL comments
    )


def instrument_redis() -> None:
    """
    Instrument Redis client with OpenTelemetry.
    
    Automatically creates spans for all Redis operations with:
    - Command name
    - Key(s) accessed
    - Operation duration
    
    Requirements: 23.4
    """
    if not settings.enable_tracing:
        return
    
    logger.info("instrumenting_redis")
    
    RedisInstrumentor().instrument()


def get_tracer(name: str = __name__) -> trace.Tracer:
    """
    Get a tracer instance for manual span creation.
    
    Args:
        name: Name of the tracer (typically __name__ of the module)
        
    Returns:
        Tracer instance for creating manual spans
        
    Requirements: 23.3
    """
    return trace.get_tracer(name)
