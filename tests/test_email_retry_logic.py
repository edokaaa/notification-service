"""Unit tests for email retry logic with exponential backoff."""

import pytest
from unittest.mock import Mock, patch, AsyncMock, MagicMock, PropertyMock
from uuid import uuid4
from celery.exceptions import Retry

from app.tasks.email_tasks import send_email_task, NonRetryableError, publish_to_dlq
from app.services.email_provider_service import ProviderResponse


class TestEmailRetryLogic:
    """Test email retry logic with exponential backoff."""
    
    @pytest.fixture
    def task_kwargs(self):
        """Create task kwargs for testing."""
        return {
            "notification_id": str(uuid4()),
            "user_id": str(uuid4()),
            "recipient": "test@example.com",
            "subject": "Test Subject",
            "html": "<p>Test HTML</p>",
            "text": "Test Text",
            "template_id": "test_template",
            "retry_history": []
        }
    
    def test_successful_email_no_retry(self, task_kwargs):
        """Test successful email delivery without retry."""
        # Mock successful response
        mock_response = ProviderResponse(
            success=True,
            provider_message_id="12345",
            provider_response={"status": "sent"}
        )
        
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            # Mock the task's request property
            with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                mock_prop.return_value = mock_request
                result = send_email_task(**task_kwargs)
        
        assert result["success"] is True
        assert result["provider_message_id"] == "12345"
        assert result["attempt"] == 0
        assert len(result["retry_history"]) == 1
    
    def test_non_retryable_error_400(self, task_kwargs):
        """Test non-retryable 400 error moves to DLQ immediately."""
        # Mock 400 error response (non-retryable)
        mock_response = ProviderResponse(
            success=False,
            error_code="INVALID_REQUEST",
            error_message="Invalid email",
            should_retry=False
        )
        
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            with patch('app.tasks.email_tasks.publish_to_dlq', new_callable=AsyncMock) as mock_dlq:
                with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                    mock_prop.return_value = mock_request
                    with pytest.raises(NonRetryableError) as exc_info:
                        send_email_task(**task_kwargs)
        
        # Verify error message
        assert "Non-retryable error" in str(exc_info.value)
        assert "INVALID_REQUEST" in str(exc_info.value)
        
        # Verify DLQ was called
        assert mock_dlq.called
    
    def test_non_retryable_error_401(self, task_kwargs):
        """Test non-retryable 401 error moves to DLQ immediately."""
        # Mock 401 error response (non-retryable)
        mock_response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Authentication failed",
            should_retry=False
        )
        
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            with patch('app.tasks.email_tasks.publish_to_dlq', new_callable=AsyncMock) as mock_dlq:
                with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                    mock_prop.return_value = mock_request
                    with pytest.raises(NonRetryableError):
                        send_email_task(**task_kwargs)
        
        # Verify DLQ was called
        assert mock_dlq.called
    
    def test_retryable_error_schedules_retry(self, task_kwargs):
        """Test retryable 5xx error schedules retry with backoff."""
        # Mock 500 error response (retryable)
        mock_response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Server error",
            should_retry=True
        )
        
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            mock_service.get_retry_delay.return_value = 120  # 2 minutes
            
            # Mock the retry method
            mock_retry = Mock(side_effect=Retry("Retry scheduled"))
            
            with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                mock_prop.return_value = mock_request
                with patch.object(send_email_task, 'retry', mock_retry):
                    with pytest.raises(Retry):
                        send_email_task(**task_kwargs)
        
        # Verify retry was called with correct countdown
        assert mock_retry.called
        call_kwargs = mock_retry.call_args[1]
        assert call_kwargs["countdown"] == 120  # 2 minutes for first retry
    
    def test_second_retry_uses_longer_backoff(self, task_kwargs):
        """Test second retry uses 10-minute backoff."""
        # Create a mock request object with attempt 1
        mock_request = Mock()
        mock_request.retries = 1
        mock_request.id = "test-task-id"
        
        # Mock 500 error response (retryable)
        mock_response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Server error",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            mock_service.get_retry_delay.return_value = 600  # 10 minutes
            
            # Mock the retry method
            mock_retry = Mock(side_effect=Retry("Retry scheduled"))
            
            with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                mock_prop.return_value = mock_request
                with patch.object(send_email_task, 'retry', mock_retry):
                    with pytest.raises(Retry):
                        send_email_task(**task_kwargs)
        
        # Verify retry was called with 10-minute countdown
        assert mock_retry.called
        call_kwargs = mock_retry.call_args[1]
        assert call_kwargs["countdown"] == 600  # 10 minutes for second retry
    
    def test_max_retries_moves_to_dlq(self, task_kwargs):
        """Test max retries exceeded moves notification to DLQ."""
        # Create a mock request object with attempt 2 (third attempt, max is 3)
        mock_request = Mock()
        mock_request.retries = 2
        mock_request.id = "test-task-id"
        
        # Mock 500 error response (retryable)
        mock_response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Server error",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            with patch('app.tasks.email_tasks.publish_to_dlq', new_callable=AsyncMock) as mock_dlq:
                with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                    mock_prop.return_value = mock_request
                    with pytest.raises(NonRetryableError) as exc_info:
                        send_email_task(**task_kwargs)
        
        # Verify error message
        assert "Max retries exceeded" in str(exc_info.value)
        
        # Verify DLQ was called
        assert mock_dlq.called
        dlq_call_kwargs = mock_dlq.call_args[1]
        assert dlq_call_kwargs["notification_id"] == task_kwargs["notification_id"]
        assert dlq_call_kwargs["user_id"] == task_kwargs["user_id"]
    
    def test_retry_history_tracked(self, task_kwargs):
        """Test retry history is tracked across attempts."""
        # Mock successful response
        mock_response = ProviderResponse(
            success=True,
            provider_message_id="12345"
        )
        
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                mock_prop.return_value = mock_request
                result = send_email_task(**task_kwargs)
        
        # Verify retry history was recorded
        assert len(result["retry_history"]) == 1
        history_entry = result["retry_history"][0]
        assert history_entry["attempt"] == 0
        assert history_entry["success"] is True
        assert "timestamp" in history_entry
    
    def test_network_timeout_retries(self, task_kwargs):
        """Test network timeout triggers retry."""
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        # Mock network timeout (exception)
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(
                side_effect=Exception("Network timeout")
            )
            mock_service.get_retry_delay.return_value = 120
            
            # Mock the retry method
            mock_retry = Mock(side_effect=Retry("Retry scheduled"))
            
            with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                mock_prop.return_value = mock_request
                with patch.object(send_email_task, 'retry', mock_retry):
                    with pytest.raises(Retry):
                        send_email_task(**task_kwargs)
        
        # Verify retry was scheduled
        assert mock_retry.called
    
    def test_retry_disabled_no_retry(self, task_kwargs):
        """Test retry logic disabled via feature flag."""
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        # Mock retryable error
        mock_response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Server error",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.settings') as mock_settings:
            mock_settings.enable_retry_logic = False
            mock_settings.max_retry_attempts = 3
            
            with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
                mock_service = MockService.return_value
                mock_service.send_email = AsyncMock(return_value=mock_response)
                
                with patch('app.tasks.email_tasks.publish_to_dlq', new_callable=AsyncMock) as mock_dlq:
                    with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                        mock_prop.return_value = mock_request
                        with pytest.raises(NonRetryableError):
                            send_email_task(**task_kwargs)
        
        # Should move to DLQ immediately without retry
        assert mock_dlq.called
    
    def test_retry_preserves_task_kwargs(self, task_kwargs):
        """Test retry preserves all task kwargs including retry_history."""
        # Create a mock request object
        mock_request = Mock()
        mock_request.retries = 0
        mock_request.id = "test-task-id"
        
        # Mock retryable error
        mock_response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Server error",
            should_retry=True
        )
        
        with patch('app.tasks.email_tasks.EmailProviderService') as MockService:
            mock_service = MockService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            mock_service.get_retry_delay.return_value = 120
            
            # Mock the retry method
            mock_retry = Mock(side_effect=Retry("Retry scheduled"))
            
            with patch.object(type(send_email_task), 'request', new_callable=PropertyMock) as mock_prop:
                mock_prop.return_value = mock_request
                with patch.object(send_email_task, 'retry', mock_retry):
                    with pytest.raises(Retry):
                        send_email_task(**task_kwargs)
        
        # Verify retry kwargs include all original parameters
        call_kwargs = mock_retry.call_args[1]
        retry_kwargs = call_kwargs["kwargs"]
        assert retry_kwargs["notification_id"] == task_kwargs["notification_id"]
        assert retry_kwargs["user_id"] == task_kwargs["user_id"]
        assert retry_kwargs["recipient"] == task_kwargs["recipient"]
        assert retry_kwargs["subject"] == task_kwargs["subject"]
        assert retry_kwargs["html"] == task_kwargs["html"]
        assert retry_kwargs["text"] == task_kwargs["text"]
        assert retry_kwargs["template_id"] == task_kwargs["template_id"]
        assert "retry_history" in retry_kwargs


@pytest.mark.asyncio
class TestPublishToDLQ:
    """Test DLQ publishing functionality."""
    
    async def test_publish_to_dlq_success(self):
        """Test successful DLQ publishing."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        
        mock_redis = AsyncMock()
        mock_redis.xadd = AsyncMock(return_value="dlq-message-id")
        
        with patch('app.redis_client.get_redis_client', return_value=mock_redis):
            await publish_to_dlq(
                notification_id=notification_id,
                user_id=user_id,
                recipient="test@example.com",
                subject="Test",
                template_id="test_template",
                error_details={
                    "error_code": "PROVIDER_ERROR",
                    "error_message": "Server error",
                    "failed_at": "2025-11-16T10:00:00Z"
                },
                retry_history=[
                    {"attempt": 0, "success": False},
                    {"attempt": 1, "success": False}
                ]
            )
        
        # Verify xadd was called
        assert mock_redis.xadd.called
        call_args = mock_redis.xadd.call_args
        
        # Verify stream name
        assert "notifications.dlq" in call_args[0]
        
        # Verify message content
        message = call_args[0][1]
        assert message["notification_id"] == notification_id
        assert message["user_id"] == user_id
        assert message["channel"] == "email"
        assert message["error_code"] == "PROVIDER_ERROR"
    
    async def test_publish_to_dlq_handles_exception(self):
        """Test DLQ publishing handles exceptions gracefully."""
        mock_redis = AsyncMock()
        mock_redis.xadd = AsyncMock(side_effect=Exception("Redis error"))
        
        with patch('app.redis_client.get_redis_client', return_value=mock_redis):
            # Should not raise exception
            await publish_to_dlq(
                notification_id=str(uuid4()),
                user_id=str(uuid4()),
                recipient="test@example.com",
                subject="Test",
                template_id="test_template",
                error_details={
                    "error_code": "PROVIDER_ERROR",
                    "error_message": "Server error",
                    "failed_at": "2025-11-16T10:00:00Z"
                },
                retry_history=[]
            )
        
        # Should complete without raising exception
        assert mock_redis.xadd.called
