"""Unit tests for Pydantic schema validation."""

import pytest
from datetime import datetime
from uuid import uuid4
from pydantic import ValidationError

from app.schemas import (
    NotificationRequest,
    NotificationResponse,
    DeliveryLog,
    DeliveryLogsResponse,
    HealthCheck,
    HealthResponse,
    ErrorDetail,
    ErrorResponse,
)


class TestNotificationRequest:
    """Tests for NotificationRequest schema."""
    
    def test_valid_notification_request(self):
        """Test valid notification request with all fields."""
        user_id = uuid4()
        request = NotificationRequest(
            user_id=user_id,
            template_id="welcome_email",
            channel="email",
            data={"name": "John Doe", "code": "123456"},
            priority="high"
        )
        
        assert request.user_id == user_id
        assert request.template_id == "welcome_email"
        assert request.channel == "email"
        assert request.data == {"name": "John Doe", "code": "123456"}
        assert request.priority == "high"
    
    def test_notification_request_default_priority(self):
        """Test notification request uses default priority."""
        user_id = uuid4()
        request = NotificationRequest(
            user_id=user_id,
            template_id="welcome_email",
            channel="email",
            data={}
        )
        
        assert request.priority == "default"
    
    def test_notification_request_default_data(self):
        """Test notification request uses empty dict for data by default."""
        user_id = uuid4()
        request = NotificationRequest(
            user_id=user_id,
            template_id="welcome_email",
            channel="email"
        )
        
        assert request.data == {}
    
    def test_invalid_channel_value(self):
        """Test notification request rejects invalid channel."""
        user_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                user_id=user_id,
                template_id="welcome_email",
                channel="sms",  # Invalid channel
                data={}
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("channel" in str(error) for error in errors)
    
    def test_invalid_priority_value(self):
        """Test notification request rejects invalid priority."""
        user_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                user_id=user_id,
                template_id="welcome_email",
                channel="email",
                priority="urgent"  # Invalid priority
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("priority" in str(error) for error in errors)
    
    def test_missing_required_user_id(self):
        """Test notification request requires user_id."""
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                template_id="welcome_email",
                channel="email"
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("user_id" in str(error) for error in errors)
    
    def test_missing_required_template_id(self):
        """Test notification request requires template_id."""
        user_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                user_id=user_id,
                channel="email"
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("template_id" in str(error) for error in errors)
    
    def test_missing_required_channel(self):
        """Test notification request requires channel."""
        user_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                user_id=user_id,
                template_id="welcome_email"
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("channel" in str(error) for error in errors)
    
    def test_template_id_min_length(self):
        """Test template_id must have minimum length."""
        user_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                user_id=user_id,
                template_id="",  # Empty string
                channel="email"
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("template_id" in str(error) for error in errors)
    
    def test_template_id_max_length(self):
        """Test template_id must not exceed maximum length."""
        user_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationRequest(
                user_id=user_id,
                template_id="a" * 256,  # Exceeds 255 characters
                channel="email"
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("template_id" in str(error) for error in errors)


class TestNotificationResponse:
    """Tests for NotificationResponse schema."""
    
    def test_valid_notification_response(self):
        """Test valid notification response."""
        notification_id = uuid4()
        queued_at = datetime.utcnow()
        
        response = NotificationResponse(
            notification_id=notification_id,
            status="queued",
            channel="email",
            queued_at=queued_at
        )
        
        assert response.notification_id == notification_id
        assert response.status == "queued"
        assert response.channel == "email"
        assert response.queued_at == queued_at
    
    def test_invalid_status_value(self):
        """Test notification response rejects invalid status."""
        notification_id = uuid4()
        
        with pytest.raises(ValidationError) as exc_info:
            NotificationResponse(
                notification_id=notification_id,
                status="pending",  # Invalid status
                channel="email",
                queued_at=datetime.utcnow()
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("status" in str(error) for error in errors)


class TestDeliveryLog:
    """Tests for DeliveryLog schema."""
    
    def test_valid_delivery_log(self):
        """Test valid delivery log."""
        log_id = uuid4()
        sent_at = datetime.utcnow()
        created_at = datetime.utcnow()
        
        log = DeliveryLog(
            id=log_id,
            template_id="welcome_email",
            channel="email",
            status="sent",
            sent_at=sent_at,
            provider="mailjet",
            provider_message_id="msg-12345",
            created_at=created_at
        )
        
        assert log.id == log_id
        assert log.template_id == "welcome_email"
        assert log.channel == "email"
        assert log.status == "sent"
        assert log.sent_at == sent_at
        assert log.provider == "mailjet"
        assert log.provider_message_id == "msg-12345"
        assert log.created_at == created_at
    
    def test_delivery_log_optional_fields(self):
        """Test delivery log with optional fields as None."""
        log_id = uuid4()
        created_at = datetime.utcnow()
        
        log = DeliveryLog(
            id=log_id,
            template_id="welcome_email",
            channel="email",
            status="failed",
            sent_at=None,
            provider="mailjet",
            provider_message_id=None,
            created_at=created_at
        )
        
        assert log.sent_at is None
        assert log.provider_message_id is None


class TestDeliveryLogsResponse:
    """Tests for DeliveryLogsResponse schema."""
    
    def test_valid_delivery_logs_response(self):
        """Test valid delivery logs response."""
        user_id = uuid4()
        log_id = uuid4()
        created_at = datetime.utcnow()
        
        response = DeliveryLogsResponse(
            user_id=user_id,
            total=1,
            logs=[
                DeliveryLog(
                    id=log_id,
                    template_id="welcome_email",
                    channel="email",
                    status="sent",
                    sent_at=created_at,
                    provider="mailjet",
                    provider_message_id="msg-12345",
                    created_at=created_at
                )
            ]
        )
        
        assert response.user_id == user_id
        assert response.total == 1
        assert len(response.logs) == 1
        assert response.logs[0].id == log_id
    
    def test_delivery_logs_response_empty_logs(self):
        """Test delivery logs response with empty logs list."""
        user_id = uuid4()
        
        response = DeliveryLogsResponse(
            user_id=user_id,
            total=0,
            logs=[]
        )
        
        assert response.total == 0
        assert len(response.logs) == 0


class TestHealthCheck:
    """Tests for HealthCheck schema."""
    
    def test_valid_health_check(self):
        """Test valid health check."""
        check = HealthCheck(
            component="database",
            status="ok",
            message="Connected successfully"
        )
        
        assert check.component == "database"
        assert check.status == "ok"
        assert check.message == "Connected successfully"
    
    def test_health_check_optional_message(self):
        """Test health check with optional message as None."""
        check = HealthCheck(
            component="redis",
            status="ok"
        )
        
        assert check.message is None
    
    def test_invalid_health_status(self):
        """Test health check rejects invalid status."""
        with pytest.raises(ValidationError) as exc_info:
            HealthCheck(
                component="database",
                status="unknown"  # Invalid status
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("status" in str(error) for error in errors)


class TestHealthResponse:
    """Tests for HealthResponse schema."""
    
    def test_valid_health_response_healthy(self):
        """Test valid healthy response."""
        timestamp = datetime.utcnow()
        
        response = HealthResponse(
            status="healthy",
            checks={
                "database": "ok",
                "redis": "ok",
                "celery": "ok"
            },
            timestamp=timestamp
        )
        
        assert response.status == "healthy"
        assert response.checks["database"] == "ok"
        assert response.checks["redis"] == "ok"
        assert response.checks["celery"] == "ok"
        assert response.timestamp == timestamp
    
    def test_valid_health_response_unhealthy(self):
        """Test valid unhealthy response."""
        timestamp = datetime.utcnow()
        
        response = HealthResponse(
            status="unhealthy",
            checks={
                "database": "failed",
                "redis": "ok",
                "celery": "ok"
            },
            timestamp=timestamp
        )
        
        assert response.status == "unhealthy"
        assert response.checks["database"] == "failed"
    
    def test_invalid_health_response_status(self):
        """Test health response rejects invalid status."""
        with pytest.raises(ValidationError) as exc_info:
            HealthResponse(
                status="degraded",  # Invalid status
                checks={"database": "ok"},
                timestamp=datetime.utcnow()
            )
        
        errors = exc_info.value.errors()
        assert len(errors) > 0
        assert any("status" in str(error) for error in errors)


class TestErrorDetail:
    """Tests for ErrorDetail schema."""
    
    def test_valid_error_detail(self):
        """Test valid error detail."""
        request_id = uuid4()
        
        error = ErrorDetail(
            code="INVALID_REQUEST",
            message="Request validation failed",
            details={"field": "channel", "error": "Invalid channel value"},
            request_id=request_id
        )
        
        assert error.code == "INVALID_REQUEST"
        assert error.message == "Request validation failed"
        assert error.details == {"field": "channel", "error": "Invalid channel value"}
        assert error.request_id == request_id
    
    def test_error_detail_optional_details(self):
        """Test error detail with optional details as None."""
        request_id = uuid4()
        
        error = ErrorDetail(
            code="INTERNAL_ERROR",
            message="An unexpected error occurred",
            request_id=request_id
        )
        
        assert error.details is None


class TestErrorResponse:
    """Tests for ErrorResponse schema."""
    
    def test_valid_error_response(self):
        """Test valid error response."""
        request_id = uuid4()
        
        response = ErrorResponse(
            error=ErrorDetail(
                code="RATE_LIMIT_EXCEEDED",
                message="Too many requests",
                details={"retry_after": 60},
                request_id=request_id
            )
        )
        
        assert response.error.code == "RATE_LIMIT_EXCEEDED"
        assert response.error.message == "Too many requests"
        assert response.error.details["retry_after"] == 60
        assert response.error.request_id == request_id
