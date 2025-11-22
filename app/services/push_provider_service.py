"""Push provider service with OneSignal integration."""

import time
from typing import Optional, Dict, Any, List
from uuid import UUID
from datetime import datetime, timezone

import httpx
import structlog

from app.config import settings
from app.services.auth_service import auth_service
from app.redis_client import get_redis_client
from app.metrics_registry import get_metrics_registry
from app.tracing import get_tracer


logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)


class DeviceToken:
    """Device token information."""
    
    def __init__(self, token: str, platform: str, is_active: bool = True):
        self.token = token
        self.platform = platform
        self.is_active = is_active


class ProviderResponse:
    """Standardized provider response."""
    
    def __init__(
        self,
        success: bool,
        provider_message_id: Optional[str] = None,
        provider_response: Optional[Dict[str, Any]] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        should_retry: bool = False,
        invalid_tokens: Optional[List[str]] = None
    ):
        self.success = success
        self.provider_message_id = provider_message_id
        self.provider_response = provider_response or {}
        self.error_code = error_code
        self.error_message = error_message
        self.should_retry = should_retry
        self.invalid_tokens = invalid_tokens or []


class PushProviderService:
    """Push provider service with OneSignal integration, retry logic, and device token management."""
    
    # OneSignal error code mapping
    ONESIGNAL_ERROR_MAP = {
        400: ("INVALID_DEVICE_TOKEN", "Invalid device token or payload", False),
        401: ("PROVIDER_ERROR", "OneSignal authentication failed", False),
        404: ("USER_NOT_FOUND", "User or device not found", False),
        429: ("RATE_LIMIT_EXCEEDED", "OneSignal rate limit exceeded", True),
        500: ("PROVIDER_ERROR", "OneSignal server error", True),
        502: ("PROVIDER_ERROR", "OneSignal bad gateway", True),
        503: ("PROVIDER_ERROR", "OneSignal service unavailable", True),
    }
    
    def __init__(self):
        """Initialize push provider service."""
        self.onesignal_api_key = settings.onesignal_api_key
        self.onesignal_app_id = settings.onesignal_app_id
        self.onesignal_base_url = "https://onesignal.com/api/v1"
        self.user_service_url = settings.user_service_url
        
        # HTTP client for OneSignal API
        self.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0),
            headers={
                "Authorization": f"Basic {self.onesignal_api_key}",
                "Content-Type": "application/json"
            }
        )
    
    async def fetch_device_tokens(
        self,
        user_id: UUID,
        notification_id: Optional[UUID] = None
    ) -> List[DeviceToken]:
        """
        Fetch device tokens from User Management Service.
        
        Args:
            user_id: User ID to fetch tokens for
            notification_id: Optional notification ID for logging
        
        Returns:
            List of active device tokens
            
        Requirements: 23.2
        """
        try:
            # Generate service JWT for authentication
            service_jwt = auth_service.generate_service_jwt()
            
            # Make request to User Management Service
            url = f"{self.user_service_url}/api/users/{user_id}/devices"
            
            logger.info(
                "fetching_device_tokens",
                user_id=str(user_id),
                url=url,
                notification_id=str(notification_id) if notification_id else None
            )
            
            # Prepare headers with trace context propagation
            from opentelemetry.propagate import inject
            headers = {"Authorization": f"Bearer {service_jwt}"}
            inject(headers)  # Inject trace context into headers
            
            async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
                response = await client.get(url, headers=headers)
            
            if response.status_code == 200:
                data = response.json()
                devices = data.get("devices", [])
                
                # Filter for active devices only
                active_tokens = [
                    DeviceToken(
                        token=device["token"],
                        platform=device.get("platform", "unknown"),
                        is_active=device.get("is_active", True)
                    )
                    for device in devices
                    if device.get("is_active", True)
                ]
                
                logger.info(
                    "device_tokens_fetched",
                    user_id=str(user_id),
                    token_count=len(active_tokens),
                    notification_id=str(notification_id) if notification_id else None
                )
                
                return active_tokens
            
            elif response.status_code == 404:
                logger.warning(
                    "user_not_found_in_user_service",
                    user_id=str(user_id),
                    notification_id=str(notification_id) if notification_id else None
                )
                return []
            
            else:
                logger.error(
                    "device_token_fetch_failed",
                    user_id=str(user_id),
                    status_code=response.status_code,
                    response=response.text,
                    notification_id=str(notification_id) if notification_id else None
                )
                return []
        
        except httpx.TimeoutException:
            logger.error(
                "device_token_fetch_timeout",
                user_id=str(user_id),
                notification_id=str(notification_id) if notification_id else None
            )
            return []
        
        except Exception as exc:
            logger.error(
                "device_token_fetch_exception",
                user_id=str(user_id),
                error=str(exc),
                error_type=type(exc).__name__,
                notification_id=str(notification_id) if notification_id else None
            )
            return []
    
    async def send_push(
        self,
        user_id: UUID,
        title: str,
        message: str,
        data: Optional[Dict[str, Any]] = None,
        notification_id: Optional[UUID] = None
    ) -> ProviderResponse:
        """
        Send push notification via OneSignal.
        
        Args:
            user_id: User ID to send notification to
            title: Notification title
            message: Notification message
            data: Optional additional data payload
            notification_id: Optional notification ID for logging
        
        Returns:
            ProviderResponse with delivery status and provider details
            
        Requirements: 23.3
        """
        with tracer.start_as_current_span("provider_api_call.push") as span:
            # Set span attributes
            span.set_attribute("provider.name", "onesignal")
            span.set_attribute("provider.operation", "send_push")
            span.set_attribute("notification.user_id", str(user_id))
            if notification_id:
                span.set_attribute("notification.id", str(notification_id))
            
            # Check if push notifications are enabled
            if not settings.enable_push_notifications:
                logger.warning(
                    "push_notifications_disabled",
                    notification_id=str(notification_id) if notification_id else None
                )
                span.set_attribute("provider.disabled", True)
                return ProviderResponse(
                    success=False,
                    error_code="FEATURE_DISABLED",
                    error_message="Push notifications are disabled",
                    should_retry=False
                )
            
            # Fetch device tokens
            device_tokens = await self.fetch_device_tokens(user_id, notification_id)
        
        if not device_tokens:
            logger.warning(
                "no_device_tokens_found",
                user_id=str(user_id),
                notification_id=str(notification_id) if notification_id else None
            )
            return ProviderResponse(
                success=False,
                error_code="NO_DEVICE_TOKENS",
                error_message="No active device tokens found for user",
                should_retry=False
            )
        
        start_time = time.time()
        
        try:
            # Prepare OneSignal notification payload
            payload = {
                "app_id": self.onesignal_app_id,
                "headings": {"en": title},
                "contents": {"en": message},
                "include_player_ids": [token.token for token in device_tokens],
            }
            
            # Add custom data if provided
            if data:
                payload["data"] = data
            
            logger.info(
                "sending_push_notification",
                user_id=str(user_id),
                title=title,
                device_count=len(device_tokens),
                notification_id=str(notification_id) if notification_id else None
            )
            
            # Send notification to OneSignal
            response = await self.http_client.post(
                f"{self.onesignal_base_url}/notifications",
                json=payload
            )
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            # Check response status
            if response.status_code == 200:
                response_data = response.json()
                notification_id_onesignal = response_data.get("id")
                recipients = response_data.get("recipients", 0)
                
                # Check for invalid tokens in response
                invalid_tokens = []
                errors = response_data.get("errors", {})
                if "invalid_player_ids" in errors:
                    invalid_tokens = errors["invalid_player_ids"]
                
                logger.info(
                    "push_sent_successfully",
                    user_id=str(user_id),
                    provider_notification_id=notification_id_onesignal,
                    recipients=recipients,
                    invalid_tokens_count=len(invalid_tokens),
                    duration_ms=duration_ms,
                    notification_id=str(notification_id) if notification_id else None
                )
                
                # Set span attributes for success
                span.set_attribute("provider.success", True)
                span.set_attribute("provider.message_id", notification_id_onesignal or "")
                span.set_attribute("provider.recipients", recipients)
                span.set_attribute("provider.duration_ms", duration_ms)
                span.set_attribute("provider.invalid_tokens_count", len(invalid_tokens))
                
                # Record metrics
                get_metrics_registry().provider_requests_total.labels(provider="onesignal", status="success").inc()
                
                return ProviderResponse(
                    success=True,
                    provider_message_id=notification_id_onesignal,
                    provider_response=response_data,
                    invalid_tokens=invalid_tokens
                )
            
            else:
                # Map error code
                error_info = self.ONESIGNAL_ERROR_MAP.get(
                    response.status_code,
                    ("PROVIDER_ERROR", f"Unknown error: {response.status_code}", False)
                )
                error_code, error_message, should_retry = error_info
                
                response_data = response.json() if response.text else {}
                
                # Set span attributes for error
                span.set_attribute("provider.success", False)
                span.set_attribute("provider.error_code", error_code)
                span.set_attribute("provider.status_code", response.status_code)
                span.set_attribute("provider.duration_ms", duration_ms)
                
                logger.error(
                    "push_send_failed",
                    user_id=str(user_id),
                    status_code=response.status_code,
                    error_code=error_code,
                    error_message=error_message,
                    provider_response=response_data,
                    duration_ms=duration_ms,
                    notification_id=str(notification_id) if notification_id else None
                )
                
                # Record metrics
                get_metrics_registry().provider_requests_total.labels(provider="onesignal", status="error").inc()
                
                return ProviderResponse(
                    success=False,
                    provider_response=response_data,
                    error_code=error_code,
                    error_message=error_message,
                    should_retry=should_retry
                )
        
        except httpx.TimeoutException:
            duration_ms = int((time.time() - start_time) * 1000)
            
            logger.error(
                "push_send_timeout",
                user_id=str(user_id),
                duration_ms=duration_ms,
                notification_id=str(notification_id) if notification_id else None
            )
            
            # Record metrics
            get_metrics_registry().provider_requests_total.labels(provider="onesignal", status="error").inc()
            
            return ProviderResponse(
                success=False,
                error_code="PROVIDER_ERROR",
                error_message="OneSignal request timeout",
                should_retry=True
            )
        
        except Exception as exc:
            duration_ms = int((time.time() - start_time) * 1000)
            
            logger.error(
                "push_send_exception",
                user_id=str(user_id),
                error=str(exc),
                error_type=type(exc).__name__,
                duration_ms=duration_ms,
                notification_id=str(notification_id) if notification_id else None
            )
            
            # Record metrics
            get_metrics_registry().provider_requests_total.labels(provider="onesignal", status="error").inc()
            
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
        backoff_minutes = settings.push_retry_backoff_minutes
        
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
    
    async def remove_invalid_token(
        self,
        user_id: UUID,
        token: str,
        notification_id: Optional[UUID] = None
    ) -> None:
        """
        Remove invalid device token from user profile.
        
        Args:
            user_id: User ID
            token: Invalid device token to remove
            notification_id: Optional notification ID for logging
        """
        try:
            # Generate service JWT for authentication
            service_jwt = auth_service.generate_service_jwt()
            
            # Make DELETE request to User Management Service
            url = f"{self.user_service_url}/api/users/{user_id}/devices/{token}"
            
            logger.info(
                "removing_invalid_device_token",
                user_id=str(user_id),
                token=token[:10] + "...",  # Log partial token for privacy
                notification_id=str(notification_id) if notification_id else None
            )
            
            async with httpx.AsyncClient(timeout=httpx.Timeout(10.0)) as client:
                response = await client.delete(
                    url,
                    headers={"Authorization": f"Bearer {service_jwt}"}
                )
            
            if response.status_code in [200, 204]:
                logger.info(
                    "invalid_device_token_removed",
                    user_id=str(user_id),
                    token=token[:10] + "...",
                    notification_id=str(notification_id) if notification_id else None
                )
            else:
                logger.warning(
                    "invalid_device_token_removal_failed",
                    user_id=str(user_id),
                    token=token[:10] + "...",
                    status_code=response.status_code,
                    notification_id=str(notification_id) if notification_id else None
                )
        
        except Exception as exc:
            logger.error(
                "invalid_device_token_removal_exception",
                user_id=str(user_id),
                token=token[:10] + "...",
                error=str(exc),
                error_type=type(exc).__name__,
                notification_id=str(notification_id) if notification_id else None
            )
    
    async def emit_device_invalid_event(
        self,
        user_id: UUID,
        token: str,
        notification_id: Optional[UUID] = None
    ) -> None:
        """
        Emit notification.device_invalid event to Redis Stream.
        
        Args:
            user_id: User ID
            token: Invalid device token
            notification_id: Optional notification ID for logging
        """
        try:
            redis_client = await get_redis_client()
            
            event_data = {
                "event_type": "notification.device_invalid",
                "user_id": str(user_id),
                "device_token": token,
                "notification_id": str(notification_id) if notification_id else "",
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
            # Publish to Redis Stream
            stream_name = "platform.events"
            await redis_client.xadd(stream_name, event_data)
            
            logger.info(
                "device_invalid_event_emitted",
                user_id=str(user_id),
                token=token[:10] + "...",
                notification_id=str(notification_id) if notification_id else None
            )
        
        except Exception as exc:
            logger.error(
                "device_invalid_event_emission_failed",
                user_id=str(user_id),
                token=token[:10] + "...",
                error=str(exc),
                error_type=type(exc).__name__,
                notification_id=str(notification_id) if notification_id else None
            )
    
    async def handle_invalid_tokens(
        self,
        user_id: UUID,
        invalid_tokens: List[str],
        notification_id: Optional[UUID] = None
    ) -> None:
        """
        Handle invalid device tokens by removing them and emitting events.
        
        Args:
            user_id: User ID
            invalid_tokens: List of invalid device tokens
            notification_id: Optional notification ID for logging
        """
        if not invalid_tokens:
            return
        
        logger.info(
            "handling_invalid_tokens",
            user_id=str(user_id),
            invalid_token_count=len(invalid_tokens),
            notification_id=str(notification_id) if notification_id else None
        )
        
        for token in invalid_tokens:
            # Remove token from user profile
            await self.remove_invalid_token(user_id, token, notification_id)
            
            # Emit event
            await self.emit_device_invalid_event(user_id, token, notification_id)
    
    async def close(self):
        """Close HTTP client."""
        await self.http_client.aclose()
