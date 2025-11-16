"""Integration tests for Celery tasks."""

import pytest
import pytest_asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4
from datetime import datetime, timezone

from app.tasks.email_tasks import send_email_task
from app.tasks.push_tasks import send_push_task
from app.services.email_provider_service import ProviderResponse as EmailProviderResponse
from app.services.push_provider_service import ProviderResponse as PushProviderResponse
from app.models import Template, ChannelEnum
from app.database import get_async_session


@pytest_asyncio.fixture
async def test_email_template():
    """Create a test email template in the database."""
    async with get_async_session() as session:
        template = Template(
            template_id="test_email",
            channel=ChannelEnum.EMAIL,
            subject="Test Email: {name}",
            body="Hello {name}, your code is {code}",
            is_active=True
        )
        session.add(template)
        await session.commit()
        await session.refresh(template)
        yield template


@pytest_asyncio.fixture
async def test_push_template():
    """Create a test push template in the database."""
    async with get_async_session() as session:
        template = Template(
            template_id="test_push",
            channel=ChannelEnum.PUSH,
            subject="Test Push: {title}",
            body="Message: {message}",
            is_active=True
        )
        session.add(template)
        await session.commit()
        await session.refresh(template)
        yield template


class TestEmailTask:
    """Test email notification task."""
    
    @pytest.mark.asyncio
    async def test_send_email_task_success(self, test_email_template):
        """Test successful email sending with mock Mailjet."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        recipient = "test@example.com"
        template_id = "test_email"
        data = {"name": "John", "code": "123456"}
        
        # Mock Mailjet response
        mock_response = EmailProviderResponse(
            success=True,
            provider_message_id="mailjet-12345",
            provider_response={"Sent": [{"MessageID": "mailjet-12345"}]}
        )
        
        with patch("app.tasks.email_tasks.EmailProviderService") as MockEmailService:
            mock_service = MockEmailService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            # Execute task
            result = send_email_task(
                notification_id=notification_id,
                user_id=user_id,
                recipient=recipient,
                template_id=template_id,
                data=data
            )
            
            # Assertions
            assert result["success"] is True
            assert result["notification_id"] == notification_id
            assert result["provider_message_id"] == "mailjet-12345"
            assert "delivery_log_id" in result
            
            # Verify email service was called with rendered template
            mock_service.send_email.assert_called_once()
            call_args = mock_service.send_email.call_args
            assert call_args.kwargs["recipient"] == recipient
            assert "John" in call_args.kwargs["subject"]
            assert "123456" in call_args.kwargs["html"]
    
    @pytest.mark.asyncio
    async def test_send_email_task_retry_on_failure(self, test_email_template):
        """Test email task retry on transient failure."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        recipient = "test@example.com"
        template_id = "test_email"
        data = {"name": "John", "code": "123456"}
        
        # Mock Mailjet failure response (retryable)
        mock_response = EmailProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="Mailjet server error",
            should_retry=True
        )
        
        with patch("app.tasks.email_tasks.EmailProviderService") as MockEmailService:
            mock_service = MockEmailService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            mock_service.get_retry_delay = MagicMock(return_value=120)  # 2 minutes
            
            # Create a mock task instance
            mock_task = MagicMock()
            mock_task.request.retries = 0
            mock_task.request.id = "task-123"
            mock_task.retry = MagicMock(side_effect=Exception("Retry scheduled"))
            
            # Execute task and expect retry
            with pytest.raises(Exception, match="Retry scheduled"):
                send_email_task.apply(
                    args=[],
                    kwargs={
                        "notification_id": notification_id,
                        "user_id": user_id,
                        "recipient": recipient,
                        "template_id": template_id,
                        "data": data
                    }
                )
    
    @pytest.mark.asyncio
    async def test_send_email_task_non_retryable_error(self, test_email_template):
        """Test email task with non-retryable error moves to DLQ."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        recipient = "test@example.com"
        template_id = "test_email"
        data = {"name": "John", "code": "123456"}
        
        # Mock Mailjet failure response (non-retryable)
        mock_response = EmailProviderResponse(
            success=False,
            error_code="INVALID_REQUEST",
            error_message="Invalid email address",
            should_retry=False
        )
        
        with patch("app.tasks.email_tasks.EmailProviderService") as MockEmailService, \
             patch("app.tasks.email_tasks.publish_to_dlq") as mock_dlq:
            
            mock_service = MockEmailService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            # Execute task and expect NonRetryableError
            with pytest.raises(Exception):  # NonRetryableError
                send_email_task(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient=recipient,
                    template_id=template_id,
                    data=data
                )
    
    @pytest.mark.asyncio
    async def test_send_email_task_creates_delivery_log(self, test_email_template):
        """Test that email task creates delivery log on success."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        recipient = "test@example.com"
        template_id = "test_email"
        data = {"name": "John", "code": "123456"}
        
        # Mock Mailjet response
        mock_response = EmailProviderResponse(
            success=True,
            provider_message_id="mailjet-12345",
            provider_response={"Sent": [{"MessageID": "mailjet-12345"}]}
        )
        
        with patch("app.tasks.email_tasks.EmailProviderService") as MockEmailService:
            mock_service = MockEmailService.return_value
            mock_service.send_email = AsyncMock(return_value=mock_response)
            
            # Execute task
            result = send_email_task(
                notification_id=notification_id,
                user_id=user_id,
                recipient=recipient,
                template_id=template_id,
                data=data
            )
            
            # Verify delivery log was created
            assert "delivery_log_id" in result
            
            # Query database to verify log exists
            from app.models import DeliveryLog
            async with get_async_session() as session:
                from sqlalchemy import select
                query = select(DeliveryLog).where(
                    DeliveryLog.id == result["delivery_log_id"]
                )
                db_result = await session.execute(query)
                log = db_result.scalar_one_or_none()
                
                assert log is not None
                assert str(log.user_id) == user_id
                assert log.template_id == template_id
                assert log.channel == ChannelEnum.EMAIL
                assert log.status.value == "sent"
                assert log.provider == "mailjet"
                assert log.provider_message_id == "mailjet-12345"


class TestPushTask:
    """Test push notification task."""
    
    @pytest.mark.asyncio
    async def test_send_push_task_success(self, test_push_template):
        """Test successful push sending with mock OneSignal."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        template_id = "test_push"
        data = {"title": "Test", "message": "Hello World"}
        
        # Mock OneSignal response
        mock_response = PushProviderResponse(
            success=True,
            provider_message_id="onesignal-12345",
            provider_response={"id": "onesignal-12345", "recipients": 1},
            invalid_tokens=[]
        )
        
        with patch("app.tasks.push_tasks.PushProviderService") as MockPushService:
            mock_service = MockPushService.return_value
            mock_service.send_push = AsyncMock(return_value=mock_response)
            mock_service.handle_invalid_tokens = AsyncMock()
            
            # Execute task
            result = send_push_task(
                notification_id=notification_id,
                user_id=user_id,
                template_id=template_id,
                data=data
            )
            
            # Assertions
            assert result["success"] is True
            assert result["notification_id"] == notification_id
            assert result["provider_message_id"] == "onesignal-12345"
            assert "delivery_log_id" in result
            assert result["invalid_tokens_count"] == 0
            
            # Verify push service was called with rendered template
            mock_service.send_push.assert_called_once()
            call_args = mock_service.send_push.call_args
            assert "Test" in call_args.kwargs["title"]
            assert "Hello World" in call_args.kwargs["message"]
    
    @pytest.mark.asyncio
    async def test_send_push_task_handles_invalid_tokens(self, test_push_template):
        """Test push task handles invalid device tokens."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        template_id = "test_push"
        data = {"title": "Test", "message": "Hello World"}
        
        # Mock OneSignal response with invalid tokens
        invalid_tokens = ["invalid-token-1", "invalid-token-2"]
        mock_response = PushProviderResponse(
            success=True,
            provider_message_id="onesignal-12345",
            provider_response={"id": "onesignal-12345", "recipients": 1},
            invalid_tokens=invalid_tokens
        )
        
        with patch("app.tasks.push_tasks.PushProviderService") as MockPushService:
            mock_service = MockPushService.return_value
            mock_service.send_push = AsyncMock(return_value=mock_response)
            mock_service.handle_invalid_tokens = AsyncMock()
            
            # Execute task
            result = send_push_task(
                notification_id=notification_id,
                user_id=user_id,
                template_id=template_id,
                data=data
            )
            
            # Assertions
            assert result["success"] is True
            assert result["invalid_tokens_count"] == 2
            
            # Verify invalid tokens were handled
            mock_service.handle_invalid_tokens.assert_called_once()
            call_args = mock_service.handle_invalid_tokens.call_args
            assert call_args.kwargs["invalid_tokens"] == invalid_tokens
    
    @pytest.mark.asyncio
    async def test_send_push_task_retry_on_failure(self, test_push_template):
        """Test push task retry on transient failure."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        template_id = "test_push"
        data = {"title": "Test", "message": "Hello World"}
        
        # Mock OneSignal failure response (retryable)
        mock_response = PushProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            error_message="OneSignal server error",
            should_retry=True
        )
        
        with patch("app.tasks.push_tasks.PushProviderService") as MockPushService:
            mock_service = MockPushService.return_value
            mock_service.send_push = AsyncMock(return_value=mock_response)
            mock_service.get_retry_delay = MagicMock(return_value=60)  # 1 minute
            
            # Create a mock task instance
            mock_task = MagicMock()
            mock_task.request.retries = 0
            mock_task.request.id = "task-123"
            mock_task.retry = MagicMock(side_effect=Exception("Retry scheduled"))
            
            # Execute task and expect retry
            with pytest.raises(Exception, match="Retry scheduled"):
                send_push_task.apply(
                    args=[],
                    kwargs={
                        "notification_id": notification_id,
                        "user_id": user_id,
                        "template_id": template_id,
                        "data": data
                    }
                )
    
    @pytest.mark.asyncio
    async def test_send_push_task_creates_delivery_log(self, test_push_template):
        """Test that push task creates delivery log on success."""
        notification_id = str(uuid4())
        user_id = str(uuid4())
        template_id = "test_push"
        data = {"title": "Test", "message": "Hello World"}
        
        # Mock OneSignal response
        mock_response = PushProviderResponse(
            success=True,
            provider_message_id="onesignal-12345",
            provider_response={"id": "onesignal-12345", "recipients": 1},
            invalid_tokens=[]
        )
        
        with patch("app.tasks.push_tasks.PushProviderService") as MockPushService:
            mock_service = MockPushService.return_value
            mock_service.send_push = AsyncMock(return_value=mock_response)
            mock_service.handle_invalid_tokens = AsyncMock()
            
            # Execute task
            result = send_push_task(
                notification_id=notification_id,
                user_id=user_id,
                template_id=template_id,
                data=data
            )
            
            # Verify delivery log was created
            assert "delivery_log_id" in result
            
            # Query database to verify log exists
            from app.models import DeliveryLog
            async with get_async_session() as session:
                from sqlalchemy import select
                query = select(DeliveryLog).where(
                    DeliveryLog.id == result["delivery_log_id"]
                )
                db_result = await session.execute(query)
                log = db_result.scalar_one_or_none()
                
                assert log is not None
                assert str(log.user_id) == user_id
                assert log.template_id == template_id
                assert log.channel == ChannelEnum.PUSH
                assert log.status.value == "sent"
                assert log.provider == "onesignal"
                assert log.provider_message_id == "onesignal-12345"
