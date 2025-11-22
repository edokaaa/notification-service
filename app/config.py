"""Configuration management using pydantic-settings."""

from typing import Literal, Optional
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    # Application
    app_env: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Application environment"
    )
    app_name: str = Field(
        default="notification-service",
        description="Application name"
    )
    
    # Database
    database_url: str = Field(
        ...,
        description="PostgreSQL connection URL (e.g., postgresql+asyncpg://user:pass@host/db)"
    )
    
    # Redis
    redis_url: str = Field(
        ...,
        description="Redis connection URL (e.g., redis://host:6379/0)"
    )
    redis_tls: bool = Field(
        default=False,
        description="Enable TLS for Redis connection"
    )
    
    # Celery
    celery_broker_url: str = Field(
        ...,
        description="Celery broker URL (e.g., redis://host:6379/1)"
    )
    celery_result_backend: str = Field(
        default="redis://localhost:6379/2",
        description="Celery result backend URL"
    )
    
    # External Providers
    mailjet_api_key: str = Field(
        ...,
        description="Mailjet API key"
    )
    mailjet_secret_key: str = Field(
        ...,
        description="Mailjet secret key"
    )
    onesignal_api_key: str = Field(
        ...,
        description="OneSignal API key"
    )
    onesignal_app_id: str = Field(
        ...,
        description="OneSignal app ID"
    )
    
    # Authentication
    jwt_secret: str = Field(
        ...,
        description="JWT secret key for token validation"
    )
    jwt_algorithm: str = Field(
        default="HS256",
        description="JWT signing algorithm"
    )
    
    # User Management Service
    user_service_url: str = Field(
        default="http://localhost:8001",
        description="User Management Service base URL"
    )
    
    # Database Connection Pool
    db_pool_size: int = Field(
        default=20,
        description="Database connection pool size"
    )
    db_max_overflow: int = Field(
        default=10,
        description="Maximum overflow connections"
    )
    db_pool_timeout: int = Field(
        default=30,
        description="Connection pool timeout in seconds"
    )
    db_pool_recycle: int = Field(
        default=3600,
        description="Connection recycle time in seconds"
    )
    
    # Rate Limiting
    otp_rate_limit_10min: int = Field(
        default=3,
        description="OTP rate limit per 10 minutes"
    )
    otp_rate_limit_1hour: int = Field(
        default=10,
        description="OTP rate limit per hour"
    )
    notification_rate_limit_hourly: int = Field(
        default=100,
        description="General notification rate limit per hour"
    )
    notification_rate_limit_daily: int = Field(
        default=500,
        description="General notification rate limit per day"
    )
    
    # Feature Flags
    enable_push_notifications: bool = Field(
        default=True,
        description="Enable push notification delivery"
    )
    enable_email_notifications: bool = Field(
        default=True,
        description="Enable email notification delivery"
    )
    enable_retry_logic: bool = Field(
        default=True,
        description="Enable retry logic for failed notifications"
    )
    enable_circuit_breaker: bool = Field(
        default=True,
        description="Enable circuit breaker for provider failures"
    )
    
    # Circuit Breaker
    circuit_breaker_threshold: int = Field(
        default=5,
        description="Number of consecutive failures before opening circuit"
    )
    circuit_breaker_timeout: int = Field(
        default=30,
        description="Circuit breaker timeout in seconds"
    )
    
    # Retry Configuration
    email_retry_backoff_minutes: list[int] = Field(
        default=[2, 10],
        description="Email retry backoff intervals in minutes"
    )
    push_retry_backoff_minutes: list[int] = Field(
        default=[1, 5],
        description="Push retry backoff intervals in minutes"
    )
    max_retry_attempts: int = Field(
        default=3,
        description="Maximum retry attempts for failed notifications"
    )
    
    # Template Cache
    template_cache_ttl: int = Field(
        default=300,
        description="Template cache TTL in seconds (5 minutes)"
    )
    
    # DLQ
    dlq_stream_name: str = Field(
        default="notifications.dlq",
        description="Dead Letter Queue Redis Stream name"
    )
    dlq_ttl_days: int = Field(
        default=7,
        description="DLQ message TTL in days"
    )
    dlq_alert_threshold: int = Field(
        default=1000,
        description="DLQ size threshold for critical alerts"
    )
    
    # Redis Streams
    redis_stream_name: str = Field(
        default="platform.events",
        description="Redis Stream name for platform events"
    )
    redis_consumer_group: str = Field(
        default="notifications-service",
        description="Redis Stream consumer group name"
    )
    
    # Logging
    log_level: str = Field(
        default="INFO",
        description="Logging level"
    )
    log_format: Literal["json", "console"] = Field(
        default="json",
        description="Log output format"
    )
    
    # Tracing
    enable_tracing: bool = Field(
        default=False,
        description="Enable distributed tracing"
    )
    trace_sample_rate: float = Field(
        default=0.1,
        description="Trace sampling rate (0.0 to 1.0)"
    )
    jaeger_endpoint: Optional[str] = Field(
        default=None,
        description="Jaeger collector endpoint"
    )
    
    # Delivery Log Retention
    delivery_log_retention_days: int = Field(
        default=90,
        description="Delivery log retention period in days"
    )
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        """Validate database URL format."""
        if not v.startswith(("postgresql://", "postgresql+asyncpg://", "postgresql+psycopg://")):
            raise ValueError(
                "database_url must start with 'postgresql://', 'postgresql+asyncpg://', or 'postgresql+psycopg://'"
            )
        return v
    
    @field_validator("redis_url", "celery_broker_url")
    @classmethod
    def validate_redis_url(cls, v: str) -> str:
        """Validate Redis URL format."""
        if not v.startswith(("redis://", "rediss://")):
            raise ValueError("Redis URL must start with 'redis://' or 'rediss://'")
        return v
    
    @field_validator("trace_sample_rate")
    @classmethod
    def validate_sample_rate(cls, v: float) -> float:
        """Validate trace sample rate is between 0 and 1."""
        if not 0.0 <= v <= 1.0:
            raise ValueError("trace_sample_rate must be between 0.0 and 1.0")
        return v
    
    def log_startup_config(self) -> None:
        """Log configuration at startup (excluding sensitive values)."""
        import structlog
        
        logger = structlog.get_logger()
        logger.info(
            "application_configuration",
            app_env=self.app_env,
            app_name=self.app_name,
            enable_push_notifications=self.enable_push_notifications,
            enable_email_notifications=self.enable_email_notifications,
            enable_retry_logic=self.enable_retry_logic,
            enable_circuit_breaker=self.enable_circuit_breaker,
            enable_tracing=self.enable_tracing,
            log_level=self.log_level,
            db_pool_size=self.db_pool_size,
            template_cache_ttl=self.template_cache_ttl,
        )


# Global settings instance
settings = Settings()
