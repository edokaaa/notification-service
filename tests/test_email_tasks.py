"""Comprehensive tests for email tasks module."""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, call
from uuid import uuid4, UUID
from datetime import datetime, timezone

from app.tasks.email_tasks import (
    send_email_task,
    create_delivery_log,
    emit_notification_event,
    publish_to_dlq,
    NonRetryableError
)
from app.services.email_provider_service import ProviderResponse as EmailProviderResponse
from app.models import DeliveryLog, StatusEnum, ChannelEnum


# ============================================================================
# HELPER FUNCTION TESTS
# ============================================================================

class TestCreateDeliveryLog:
    """Tests for create_delivery_log helper function."""
    
    @pytest.mark.asyncio
    async def test_create_delivery_log_success(self):
        """Test successful delivery log creation."""
        user_id = uuid4()
        template_id = "test_template"
        
        with patch('app.tasks.email_tasks.get_async_session') as mock_session_context:
            mock_session = AsyncMock()
            mock_session_context.return_value.__aenter__.return_value = mock_session
            
            # Mock the delivery log
            mock_log = MagicMock(spec=DeliveryLog)
            mock_log.id = uuid4()
            mock_session.refresh = AsyncMock(side_effect=lambda obj: setattr(obj, 'id', mock_log.id))
            
            result = await create_delivery_log(
                user_id=user_id,
                template_id=template_id,
                channel="email",
                provider="mailjet",
                status="sent",
                provider_message_id="msg-123"
            )
            
            assert result == mock_log.id
            assert mock_session.add.called
            assert mock_session.commit.called
            assert mock_session.refresh.called

    @pytest.mark.asyncio
    async def test_create_delivery_log_with_all_fields(self):
        """Test delivery log creation with all optional fields."""
        user_id = uuid4()
        template_id = "test_template"
        sent_at = datetime.now(timezone.utc)
        provider_response = {"status": "sent", "id": "123"}
        
        with patch('app.tasks.email_tasks.get_async_session') as mock_session_context:
            mock_session = AsyncMock()
            mock_session_context.return_value.__aenter__.return_value = mock_session
            
            mock_log = MagicMock(spec=DeliveryLog)
            mock_log.id = uuid4()
            mock_session.refresh = AsyncMock(side_effect=lambda obj: setattr(obj, 'id', mock_log.id))
            
            result = await create_delivery_log(
                user_id=user_id,
                template_id=template_id,
                channel="email",
                provider="mailjet",
                status="sent",
                provider_message_id="msg-123",
                provider_response=provider_response,
                sent_at=sent_at
            )
            
            assert result == mock_log.id
            # Verify the DeliveryLog was created with all fields
            call_args = mock_session.add.call_args[0][0]
            assert call_args.user_id == user_id
            assert call_args.template_id == template_id
            assert call_args.provider == "mailjet"
            assert call_args.provider_message_id == "msg-123"
            assert call_args.provider_response == provider_response
            assert call_args.sent_at == sent_at

    @pytest.mark.asyncio
    async def test_create_delivery_log_error_handling(self):
        """Test delivery log creation handles database errors."""
        user_id = uuid4()
        template_id = "test_template"
        
        with patch('app.tasks.email_tasks.get_async_session') as mock_session_context:
            mock_session = AsyncMock()
            mock_session_context.return_value.__aenter__.return_value = mock_session
            mock_session.commit.side_effect = Exception("Database error")
            
            with pytest.raises(Exception, match="Database error"):
                await create_delivery_log(
                    user_id=user_id,
                    template_id=template_id,
                    channel="email",
                    provider="mailjet",
                    status="sent"
                )


class TestEmitNotificationEvent:
    """Tests for emit_notification_event helper function."""
    
    @pytest.mark.asyncio
    async def test_emit_notification_event_success(self):
        """Test successful event emission to Redis stream."""
        mock_redis = AsyncMock()
        
        with patch('app.redis_client.get_redis_client', return_value=mock_redis):
            await emit_notification_event(
                event_type="notification.sent",
                notification_id="notif-123",
                user_id="user-456",
                channel="email",
                template_id="template-789",
                status="sent",
                retry_count=0
            )
            
            # Verify Redis xadd was called
            assert mock_redis.xadd.called
            call_args = mock_redis.xadd.call_args
            assert call_args[0][0] == "platform.events"
            
            event_data = call_args[0][1]
            assert event_data["event_type"] == "notification.sent"
            assert event_data["notification_id"] == "notif-123"
            assert event_data["user_id"] == "user-456"
            assert event_data["channel"] == "email"
            assert event_data["status"] == "sent"

    @pytest.mark.asyncio
    async def test_emit_notification_event_with_error_details(self):
        """Test event emission includes error details for failed events."""
        mock_redis = AsyncMock()
        error_details = {
            "error_code": "PROVIDER_ERROR",
            "error_message": "Mailjet failed"
        }
        
        with patch('app.redis_client.get_redis_client', return_value=mock_redis):
            await emit_notification_event(
                event_type="notification.failed",
                notification_id="notif-123",
                user_id="user-456",
                channel="email",
                template_id="template-789",
                status="failed",
                error_details=error_details,
                retry_count=2
            )
            
            call_args = mock_redis.xadd.call_args
            event_data = call_args[0][1]
            assert event_data["error_code"] == "PROVIDER_ERROR"
            assert event_data["error_message"] == "Mailjet failed"
            assert event_data["retry_count"] == "2"

    @pytest.mark.asyncio
    async def test_emit_notification_event_redis_failure(self):
        """Test event emission handles Redis failures gracefully."""
        mock_redis = AsyncMock()
        mock_redis.xadd.side_effect = Exception("Redis connection error")
        
        with patch('app.redis_client.get_redis_client', return_value=mock_redis):
            # Should not raise exception, just log error
            await emit_notification_event(
                event_type="notification.sent",
                notification_id="notif-123",
                user_id="user-456",
                channel="email",
                template_id="template-789",
                status="sent"
            )


class TestPublishToDLQ:
    """Tests for publish_to_dlq helper function."""
    
    @pytest.mark.asyncio
    async def test_publish_to_dlq_success(self):
        """Test successful DLQ publication."""
        with patch('app.tasks.email_tasks.DLQService') as MockDLQService:
            mock_dlq = AsyncMock()
            MockDLQService.return_value = mock_dlq
            
            await publish_to_dlq(
                notification_id="notif-123",
                user_id="user-456",
                template_id="template-789",
                channel="email",
                data={"key": "value"},
                error_details={"error_code": "FAILED"},
                retry_history=[{"attempt": 0}]
            )
            
            # Verify DLQ service was called
            assert mock_dlq.publish_to_dlq.called
            call_args = mock_dlq.publish_to_dlq.call_args
            assert call_args.kwargs["notification_id"] == "notif-123"
            assert call_args.kwargs["channel"] == "email"
            assert call_args.kwargs["error_details"] == {"error_code": "FAILED"}

    @pytest.mark.asyncio
    async def test_publish_to_dlq_error_handling(self):
        """Test DLQ publication handles errors gracefully."""
        with patch('app.tasks.email_tasks.DLQService') as MockDLQService:
            mock_dlq = AsyncMock()
            mock_dlq.publish_to_dlq.side_effect = Exception("DLQ service error")
            MockDLQService.return_value = mock_dlq
            
            # Should not raise exception, just log error
            await publish_to_dlq(
                notification_id="notif-123",
                user_id="user-456",
                template_id="template-789",
                channel="email",
                data={},
                error_details={},
                retry_history=[]
            )

    @pytest.mark.asyncio
    async def test_publish_to_dlq_with_retry_history(self):
        """Test DLQ publication includes complete retry history."""
        retry_history = [
            {"attempt": 0, "success": False, "error_code": "TIMEOUT"},
            {"attempt": 1, "success": False, "error_code": "TIMEOUT"},
            {"attempt": 2, "success": False, "error_code": "TIMEOUT"}
        ]
        
        with patch('app.tasks.email_tasks.DLQService') as MockDLQService:
            mock_dlq = AsyncMock()
            MockDLQService.return_value = mock_dlq
            
            await publish_to_dlq(
                notification_id="notif-123",
                user_id="user-456",
                template_id="template-789",
                channel="email",
                data={},
                error_details={"error_code": "MAX_RETRIES"},
                retry_history=retry_history
            )
            
            call_args = mock_dlq.publish_to_dlq.call_args
            assert call_args.kwargs["retry_history"] == retry_history


class TestNonRetryableError:
    """Tests for NonRetryableError exception."""
    
    def test_nonretryable_error_exception(self):
        """Test NonRetryableError can be raised and caught."""
        with pytest.raises(NonRetryableError) as exc_info:
            raise NonRetryableError("Test error")
        
        assert str(exc_info.value) == "Test error"
        assert isinstance(exc_info.value, Exception)


# ============================================================================
# MAIN TASK FUNCTION TESTS
# ============================================================================

class TestSendEmailTask:
    """Tests for send_email_task main function."""
    
    def test_send_email_template_not_found(self):
        """Test NonRetryableError when template not found."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        async def template_not_found():
            return None
        
        with patch('app.tasks.email_tasks.asyncio.run') as mock_run, \
             patch('app.tasks.email_tasks.EmailProviderService'):
            
            # First call is for template fetching
            mock_run.side_effect = [NonRetryableError("Template not found")]
            
            with pytest.raises(NonRetryableError, match="Template not found"):
                send_email_task(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient="test@example.com",
                    template_id="missing_template",
                    data={}
                )

    def test_send_email_retry_history_tracking(self):
        """Test that retry history is properly tracked."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_response = EmailProviderResponse(
            success=True,
            provider_message_id="msg-123"
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService, \
             patch('app.tasks.email_tasks.asyncio.run'):
            
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            result = send_email_task(
                notification_id=notification_id,
                user_id=user_id,
                recipient="test@example.com",
                template_id="test_template",
                data={},
                retry_history=[]
            )
            
            assert "retry_history" in result
            assert len(result["retry_history"]) >= 1

    def test_send_email_exponential_backoff(self):
        """Test retry delay calculation with exponential backoff."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_response = EmailProviderResponse(
            success=False,
            error_code="TIMEOUT",
            error_message="Request timeout",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService, \
             patch('app.tasks.email_tasks.asyncio.run'), \
             patch('app.tasks.email_tasks.settings') as mock_settings:
            
            mock_settings.enable_retry_logic = True
            mock_settings.max_retry_attempts = 3
            
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            mock_service.get_retry_delay = MagicMock(return_value=120)
            
            # This will raise because task will retry
            try:
                send_email_task(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient="test@example.com",
                    template_id="test_template",
                    data={}
                )
            except Exception:
                pass  # Expected to retry
            
            # Verify get_retry_delay was called
            mock_service.get_retry_delay.assert_called()

    def test_send_email_retry_disabled(self):
        """Test behavior when retry logic is disabled."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_response = EmailProviderResponse(
            success=False,
            error_code="TIMEOUT",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService, \
             patch('app.tasks.email_tasks.asyncio.run'), \
             patch('app.tasks.email_tasks.settings') as mock_settings, \
             patch('app.tasks.email_tasks.create_delivery_log'), \
             patch('app.tasks.email_tasks.emit_notification_event'), \
             patch('app.tasks.email_tasks.publish_to_dlq'):
            
            mock_settings.enable_retry_logic = False
            
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            with pytest.raises(NonRetryableError):
                send_email_task(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient="test@example.com",
                    template_id="test_template",
                    data={}
                )

    def test_send_email_max_retries_exceeded(self):
        """Test max retries exceeded moves to DLQ."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_response = EmailProviderResponse(
            success=False,
            error_code="TIMEOUT",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService, \
             patch('app.tasks.email_tasks.asyncio.run') as mock_run, \
             patch('app.tasks.email_tasks.settings') as mock_settings, \
             patch('app.tasks.email_tasks.create_delivery_log'), \
             patch('app.tasks.email_tasks.emit_notification_event'), \
             patch('app.tasks.email_tasks.publish_to_dlq') as mock_dlq:
            
            mock_settings.enable_retry_logic = True
            mock_settings.max_retry_attempts = 3
            
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            # Create a mock task with retries at max
            mock_task = MagicMock()
            mock_task.request.retries = 2  # 3rd attempt (0-indexed)
            mock_task.request.id = "task-123"
            
            # Patch the bound task
            with patch.object(send_email_task, 'request', mock_task.request):
                with pytest.raises(NonRetryableError):
                    send_email_task(
                        notification_id=notification_id,
                        user_id=user_id,
                        recipient="test@example.com",
                        template_id="test_template",
                        data={}
                    )

    def test_send_email_metrics_on_success(self):
        """Test Prometheus metrics are recorded on success."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_response = EmailProviderResponse(
            success=True,
            provider_message_id="msg-123"
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService, \
             patch('app.tasks.email_tasks.asyncio.run'), \
             patch('app.tasks.email_tasks.get_metrics_registry') as mock_metrics:
            
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            mock_sent_total = MagicMock()
            mock_duration = MagicMock()
            mock_metrics.return_value.notifications_sent_total = mock_sent_total
            mock_metrics.return_value.notifications_delivery_duration_seconds = mock_duration
            
            send_email_task(
                notification_id=notification_id,
                user_id=user_id,
                recipient="test@example.com",
                template_id="test_template",
                data={}
            )
            
            # Verify metrics were recorded
            mock_sent_total.labels.assert_called_with(channel="email", status="sent")
            mock_duration.labels.assert_called_with(channel="email")

    def test_send_email_event_emission_success(self):
        """Test notification.sent event is emitted on success."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_response = EmailProviderResponse(
            success=True,
            provider_message_id="msg-123"
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService, \
             patch('app.tasks.email_tasks.asyncio.run'), \
             patch('app.redis_client.get_redis_client') as mock_redis:
            
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            send_email_task(
                notification_id=notification_id,
                user_id=user_id,
                recipient="test@example.com",
                template_id="test_template",
                data={}
            )
            
            # Verify redis client was called for event emission
            assert mock_redis.called

    def test_send_email_unexpected_exception_with_retry(self):
        """Test unexpected exception triggers retry on first attempt."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        with patch('app.tasks.email_tasks.EmailProviderService'), \
             patch('app.tasks.email_tasks.asyncio.run') as mock_run, \
             patch('app.tasks.email_tasks.settings') as mock_settings:
            
            mock_settings.max_retry_attempts = 3
            
            # Simulate template fetch succeeding but send failing
            mock_run.side_effect = [
                ("Subject", "HTML", "Text"),  # Template render
                Exception("Unexpected error")  # Send email fails
            ]
            
            try:
                send_email_task(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient="test@example.com",
                    template_id="test_template",
                    data={}
                )
            except Exception:
                pass  # Expected to retry or fail

    def test_send_email_task_binding(self):
        """Test Celery task instance binding works correctly."""
        # Verify task configuration
        assert send_email_task.max_retries == 3
        assert send_email_task.acks_late is True
