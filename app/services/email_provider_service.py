"""Email provider service with Mailjet integration."""

import asyncio
import time
from typing import Optional, Dict, Any, Literal
from uuid import UUID
from datetime import datetime, timedelta, timezone

import httpx
import structlog
from mailjet_rest import Client

from app.config import settings
from app.metrics_registry import get_metrics_registry
from app.tracing import get_tracer


logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)


class ProviderResponse:
    """Standardized provider response."""
    
    def __init__(
        self,
        success: bool,
        provider_message_id: Optional[str] = None,
        provider_response: Optional[Dict[str, Any]] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        should_retry: bool = False
    ):
        self.success = success
        self.provider_message_id = provider_message_id
        self.provider_response = provider_response or {}
        self.error_code = error_code
        self.error_message = error_message
        self.should_retry = should_retry


class CircuitBreakerState:
    """Circuit breaker state management."""
    
    def __init__(self, threshold: int = 5, timeout: int = 30):
        self.threshold = threshold
        self.timeout = timeout
        self.failure_count = 0
        self.last_failure_time: Optional[datetime] = None
        self.state: Literal["closed", "open", "half_open"] = "closed"
    
    def record_success(self) -> None:
        """Record successful request."""
        self.failure_count = 0
        self.state = "closed"
        logger.info("circuit_breaker_closed", provider="mailjet")
    
    def record_failure(self) -> None:
        """Record failed request."""
        self.failure_count += 1
        self.last_failure_time = datetime.now(timezone.utc)
        
        if self.failure_count >= self.threshold:
            self.state = "open"
            logger.warning(
                "circuit_breaker_opened",
                provider="mailjet",
                failure_count=self.failure_count,
                threshold=self.threshold
            )
    
    def can_attempt(self) -> bool:
        """Check if request can be attempted."""
        if self.state == "closed":
            return True
        
        if self.state == "open":
            # Check if timeout has elapsed
            if self.last_failure_time:
                elapsed = (datetime.now(timezone.utc) - self.last_failure_time).total_seconds()
                if elapsed >= self.timeout:
                    self.state = "half_open"
                    logger.info("circuit_breaker_half_open", provider="mailjet")
                    return True
            return False
        
        # half_open state - allow single test request
        return True
    
    def is_open(self) -> bool:
        """Check if circuit is open."""
        return self.state == "open"


class EmailProviderService:
    """Email provider service with Mailjet integration, retry logic, and circuit breaker."""
    
    # Mailjet error code mapping
    MAILJET_ERROR_MAP = {
        400: ("INVALID_REQUEST", "Invalid email or parameters", False),
        401: ("PROVIDER_ERROR", "Mailjet authentication failed", False),
        429: ("RATE_LIMIT_EXCEEDED", "Mailjet rate limit exceeded", True),
        500: ("PROVIDER_ERROR", "Mailjet server error", True),
        502: ("PROVIDER_ERROR", "Mailjet bad gateway", True),
        503: ("PROVIDER_ERROR", "Mailjet service unavailable", True),
        504: ("PROVIDER_ERROR", "Mailjet gateway timeout", True),
    }
    
    def __init__(self):
        """Initialize email provider service."""
        self.mailjet_client = Client(
            auth=(settings.mailjet_api_key, settings.mailjet_secret_key),
            version='v3'
        )
        
        # Circuit breaker
        self.circuit_breaker = CircuitBreakerState(
            threshold=settings.circuit_breaker_threshold,
            timeout=settings.circuit_breaker_timeout
        )
        
        # From email configuration (should be from settings in production)
        self.from_email = "notifications@yourdomain.com"
        self.from_name = "Notification Service"
    
    async def send_email(
        self,
        recipient: str,
        subject: str,
        html: str,
        text: str,
        notification_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None
    ) -> ProviderResponse:
        """
        Send email via Mailjet with circuit breaker protection.
        
        Args:
            recipient: Recipient email address
            subject: Email subject
            html: HTML email body
            text: Plain text email body
            notification_id: Optional notification ID for logging
            user_id: Optional user ID for logging
        
        Returns:
            ProviderResponse with delivery status and provider details
            
        Requirements: 23.3
        """
        with tracer.start_as_current_span("provider_api_call.email") as span:
            # Set span attributes
            span.set_attribute("provider.name", "mailjet")
            span.set_attribute("provider.operation", "send_email")
            if notification_id:
                span.set_attribute("notification.id", str(notification_id))
            if user_id:
                span.set_attribute("notification.user_id", str(user_id))
            
            # Check if email notifications are enabled
            if not settings.enable_email_notifications:
                logger.warning(
                    "email_notifications_disabled",
                    notification_id=str(notification_id) if notification_id else None
                )
                span.set_attribute("provider.disabled", True)
                return ProviderResponse(
                    success=False,
                    error_code="FEATURE_DISABLED",
                    error_message="Email notifications are disabled",
                    should_retry=False
                )
            
            # Check circuit breaker
            if settings.enable_circuit_breaker and not self.circuit_breaker.can_attempt():
                logger.warning(
                    "circuit_breaker_open",
                    provider="mailjet",
                    notification_id=str(notification_id) if notification_id else None
                )
                span.set_attribute("circuit_breaker.open", True)
                return ProviderResponse(
                    success=False,
                    error_code="CIRCUIT_BREAKER_OPEN",
                    error_message="Circuit breaker is open for Mailjet",
                    should_retry=True
                )
            
            start_time = time.time()
        
        try:
            # Prepare email data
            data = {
                'FromEmail': self.from_email,
                'FromName': self.from_name,
                'Subject': subject,
                'Text-part': text,
                'Html-part': html,
                'Recipients': [{'Email': recipient}]
            }
            
            logger.info(
                "sending_email",
                recipient=recipient,
                subject=subject,
                notification_id=str(notification_id) if notification_id else None,
                user_id=str(user_id) if user_id else None
            )
            
            # Send email using Mailjet client (synchronous)
            # Run in thread pool to avoid blocking
            result = await asyncio.to_thread(
                self.mailjet_client.send.create,
                data=data
            )
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Check response status
            if result.status_code == 200:
                response_data = result.json()
                message_id = None
                
                # Extract message ID from response
                if 'Sent' in response_data and len(response_data['Sent']) > 0:
                    message_id = str(response_data['Sent'][0].get('MessageID'))
                
                logger.info(
                    "email_sent_successfully",
                    recipient=recipient,
                    provider_message_id=message_id,
                    duration_ms=duration_ms,
                    notification_id=str(notification_id) if notification_id else None,
                    user_id=str(user_id) if user_id else None
                )
                
                # Set span attributes for success
                span.set_attribute("provider.success", True)
                span.set_attribute("provider.message_id", message_id or "")
                span.set_attribute("provider.duration_ms", duration_ms)
                
                # Record success in circuit breaker
                if settings.enable_circuit_breaker:
                    self.circuit_breaker.record_success()
                
                # Record metrics
                get_metrics_registry().provider_requests_total.labels(provider="mailjet", status="success").inc()
                
                return ProviderResponse(
                    success=True,
                    provider_message_id=message_id,
                    provider_response=response_data
                )
            else:
                # Map error code
                error_info = self.MAILJET_ERROR_MAP.get(
                    result.status_code,
                    ("PROVIDER_ERROR", f"Unknown error: {result.status_code}", False)
                )
                error_code, error_message, should_retry = error_info
                
                response_data = result.json() if result.text else {}
                
                logger.error(
                    "email_send_failed",
                    recipient=recipient,
                    status_code=result.status_code,
                    error_code=error_code,
                    error_message=error_message,
                    provider_response=response_data,
                    duration_ms=duration_ms,
                    notification_id=str(notification_id) if notification_id else None,
                    user_id=str(user_id) if user_id else None
                )
                
                # Set span attributes for error
                span.set_attribute("provider.success", False)
                span.set_attribute("provider.error_code", error_code)
                span.set_attribute("provider.status_code", result.status_code)
                span.set_attribute("provider.duration_ms", duration_ms)
                
                # Record failure in circuit breaker for retryable errors
                if settings.enable_circuit_breaker and should_retry:
                    self.circuit_breaker.record_failure()
                
                # Record metrics
                get_metrics_registry().provider_requests_total.labels(provider="mailjet", status="error").inc()
                
                return ProviderResponse(
                    success=False,
                    provider_response=response_data,
                    error_code=error_code,
                    error_message=error_message,
                    should_retry=should_retry
                )
        
        except Exception as exc:
            duration_ms = int((time.time() - start_time) * 1000)
            
            logger.error(
                "email_send_exception",
                recipient=recipient,
                error=str(exc),
                error_type=type(exc).__name__,
                duration_ms=duration_ms,
                notification_id=str(notification_id) if notification_id else None,
                user_id=str(user_id) if user_id else None
            )
            
            # Record failure in circuit breaker
            if settings.enable_circuit_breaker:
                self.circuit_breaker.record_failure()
            
            # Record metrics
            get_metrics_registry().provider_requests_total.labels(provider="mailjet", status="error").inc()
            
            return ProviderResponse(
                success=False,
                error_code="PROVIDER_ERROR",
                error_message=f"Exception: {str(exc)}",
                should_retry=True
            )
    
    def get_retry_delay(self, attempt: int) -> int:
        """
        Get retry delay in seconds for the given attempt.
        
        Args:
            attempt: Retry attempt number (0-indexed)
        
        Returns:
            Delay in seconds
        """
        if not settings.enable_retry_logic:
            return 0
        
        # Get backoff minutes from settings
        backoff_minutes = settings.email_retry_backoff_minutes
        
        if attempt >= len(backoff_minutes):
            # Use last backoff value for any attempts beyond configured
            return backoff_minutes[-1] * 60
        
        return backoff_minutes[attempt] * 60
    
    def should_retry(self, response: ProviderResponse, attempt: int) -> bool:
        """
        Determine if request should be retried.
        
        Args:
            response: Provider response
            attempt: Current attempt number (0-indexed)
        
        Returns:
            True if should retry, False otherwise
        """
        if not settings.enable_retry_logic:
            return False
        
        # Don't retry if max attempts reached
        if attempt >= settings.max_retry_attempts:
            return False
        
        # Only retry if provider indicates it's retryable
        return response.should_retry
    
    def is_circuit_open(self) -> bool:
        """Check if circuit breaker is open."""
        if not settings.enable_circuit_breaker:
            return False
        return self.circuit_breaker.is_open()
    
    def get_circuit_state(self) -> Dict[str, Any]:
        """Get current circuit breaker state."""
        return {
            "state": self.circuit_breaker.state,
            "failure_count": self.circuit_breaker.failure_count,
            "threshold": self.circuit_breaker.threshold,
            "last_failure_time": self.circuit_breaker.last_failure_time.isoformat() 
                if self.circuit_breaker.last_failure_time else None
        }
