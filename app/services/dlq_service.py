"""Dead Letter Queue (DLQ) service for managing failed notifications."""

import json
from typing import Dict, Any, Optional
from datetime import datetime, timezone, timedelta
import structlog

from app.redis_client import get_redis_client
from app.config import settings


logger = structlog.get_logger(__name__)


class DLQService:
    """Service for managing Dead Letter Queue operations."""
    
    def __init__(self):
        """Initialize DLQ service."""
        self.stream_name = settings.dlq_stream_name
        self.ttl_days = settings.dlq_ttl_days
        self.alert_threshold = settings.dlq_alert_threshold
    
    async def publish_to_dlq(
        self,
        notification_id: str,
        user_id: str,
        template_id: str,
        channel: str,
        data: Dict[str, Any],
        error_details: Dict[str, Any],
        retry_history: list
    ) -> Optional[str]:
        """
        Publish failed notification to Dead Letter Queue.
        
        This method:
        - Publishes failed notification details to notifications.dlq Redis Stream
        - Includes original request, error details, and retry history
        - Sets TTL of 7 days on DLQ messages
        
        Args:
            notification_id: Notification ID
            user_id: User ID
            template_id: Template ID
            channel: Notification channel (email, push)
            data: Original notification data
            error_details: Error information including error_code, error_message, failed_at
            retry_history: History of retry attempts
        
        Returns:
            Optional[str]: Stream ID if successful, None otherwise
            
        Requirements: 13.1, 13.2, 13.3
        """
        try:
            redis_client = await get_redis_client()
            
            # Prepare DLQ message with all required fields
            dlq_message = {
                "notification_id": notification_id,
                "user_id": user_id,
                "channel": channel,
                "template_id": template_id,
                "data": json.dumps(data),  # Serialize dict to JSON string
                "error_code": error_details.get("error_code", "UNKNOWN_ERROR"),
                "error_message": error_details.get("error_message", "Unknown error"),
                "retry_history": json.dumps(retry_history),  # Serialize list to JSON string
                "failed_at": error_details.get("failed_at", datetime.now(timezone.utc).isoformat()),
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            
            # Add to DLQ stream
            stream_id = await redis_client.xadd(
                self.stream_name,
                dlq_message
            )
            
            # Set TTL on the stream (trim to keep only last N days of messages)
            # Calculate approximate max length based on expected message rate
            # Assuming ~1000 messages/day max, keep 7 days = ~7000 messages
            max_length = self.ttl_days * 1000
            await redis_client.xtrim(
                self.stream_name,
                maxlen=max_length,
                approximate=True
            )
            
            logger.info(
                "notification_moved_to_dlq",
                notification_id=notification_id,
                user_id=user_id,
                channel=channel,
                template_id=template_id,
                error_code=error_details.get("error_code"),
                stream_id=stream_id,
                dlq_stream=self.stream_name
            )
            
            return stream_id
            
        except Exception as exc:
            logger.error(
                "failed_to_publish_to_dlq",
                notification_id=notification_id,
                user_id=user_id,
                channel=channel,
                error=str(exc),
                error_type=type(exc).__name__
            )
            return None
    
    async def get_dlq_size(self) -> int:
        """
        Get the current size of the DLQ.
        
        Returns:
            int: Number of messages in DLQ, 0 if error
        """
        try:
            redis_client = await get_redis_client()
            
            # Get stream length
            stream_info = await redis_client.xinfo_stream(self.stream_name)
            length = stream_info.get("length", 0)
            
            logger.debug(
                "dlq_size_retrieved",
                dlq_stream=self.stream_name,
                size=length
            )
            
            return length
            
        except Exception as exc:
            logger.error(
                "failed_to_get_dlq_size",
                dlq_stream=self.stream_name,
                error=str(exc),
                error_type=type(exc).__name__
            )
            return 0
    
    async def check_dlq_threshold(self) -> tuple[bool, int]:
        """
        Check if DLQ size exceeds the alert threshold.
        
        Returns:
            tuple: (threshold_exceeded, current_size)
            
        Requirements: 13.4
        """
        try:
            current_size = await self.get_dlq_size()
            threshold_exceeded = current_size > self.alert_threshold
            
            if threshold_exceeded:
                logger.warning(
                    "dlq_threshold_exceeded",
                    dlq_stream=self.stream_name,
                    current_size=current_size,
                    threshold=self.alert_threshold
                )
            
            return threshold_exceeded, current_size
            
        except Exception as exc:
            logger.error(
                "failed_to_check_dlq_threshold",
                dlq_stream=self.stream_name,
                error=str(exc)
            )
            return False, 0
    
    async def get_dlq_messages(
        self,
        count: int = 10,
        start_id: str = "-"
    ) -> list:
        """
        Retrieve messages from DLQ for inspection or reprocessing.
        
        Args:
            count: Number of messages to retrieve
            start_id: Starting message ID (use "-" for oldest, "+" for newest)
        
        Returns:
            list: List of DLQ messages
        """
        try:
            redis_client = await get_redis_client()
            
            # Read messages from stream
            messages = await redis_client.xrange(
                self.stream_name,
                min=start_id,
                max="+",
                count=count
            )
            
            logger.info(
                "dlq_messages_retrieved",
                dlq_stream=self.stream_name,
                count=len(messages),
                start_id=start_id
            )
            
            return messages
            
        except Exception as exc:
            logger.error(
                "failed_to_get_dlq_messages",
                dlq_stream=self.stream_name,
                error=str(exc)
            )
            return []
    
    async def delete_dlq_message(self, message_id: str) -> bool:
        """
        Delete a specific message from DLQ.
        
        Args:
            message_id: Message ID to delete
        
        Returns:
            bool: True if successful, False otherwise
        """
        try:
            redis_client = await get_redis_client()
            
            # Delete message from stream
            deleted_count = await redis_client.xdel(self.stream_name, message_id)
            
            if deleted_count > 0:
                logger.info(
                    "dlq_message_deleted",
                    dlq_stream=self.stream_name,
                    message_id=message_id
                )
                return True
            else:
                logger.warning(
                    "dlq_message_not_found",
                    dlq_stream=self.stream_name,
                    message_id=message_id
                )
                return False
                
        except Exception as exc:
            logger.error(
                "failed_to_delete_dlq_message",
                dlq_stream=self.stream_name,
                message_id=message_id,
                error=str(exc)
            )
            return False
    
    async def trigger_critical_alert(self, current_size: int) -> None:
        """
        Trigger critical alert when DLQ threshold is exceeded.
        
        This would integrate with alerting systems like PagerDuty or Slack.
        For now, we log a critical error that monitoring systems can pick up.
        
        Args:
            current_size: Current DLQ size
            
        Requirements: 13.4
        """
        logger.critical(
            "dlq_critical_alert",
            dlq_stream=self.stream_name,
            current_size=current_size,
            threshold=self.alert_threshold,
            message=f"DLQ size ({current_size}) exceeded threshold ({self.alert_threshold})",
            alert_type="DLQ_SIZE_EXCEEDED",
            severity="critical"
        )
        
        # TODO: Integrate with PagerDuty, Slack, or other alerting systems
        # Example:
        # await send_pagerduty_alert(...)
        # await send_slack_alert(...)
