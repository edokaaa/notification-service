"""Pydantic schemas for API request/response validation."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# Notification Schemas
class NotificationRequest(BaseModel):
    """Schema for notification request."""
    
    user_id: UUID = Field(..., description="User ID to send notification to")
    template_id: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Template ID to use for notification"
    )
    channel: Literal["email", "push"] = Field(
        ...,
        description="Notification channel"
    )
    data: Dict[str, Any] = Field(
        default_factory=dict,
        description="Template variables for rendering"
    )
    priority: Optional[Literal["high", "default", "low"]] = Field(
        default="default",
        description="Notification priority level"
    )
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "template_id": "welcome_email",
                "channel": "email",
                "data": {
                    "name": "John Doe",
                    "code": "123456"
                },
                "priority": "high"
            }
        }


class NotificationResponse(BaseModel):
    """Schema for notification response."""
    
    notification_id: UUID = Field(..., description="Unique notification ID")
    status: Literal["queued", "sent"] = Field(
        ...,
        description="Current notification status"
    )
    channel: str = Field(..., description="Notification channel used")
    queued_at: datetime = Field(..., description="Timestamp when notification was queued")
    
    class Config:
        json_schema_extra = {
            "example": {
                "notification_id": "550e8400-e29b-41d4-a716-446655440000",
                "status": "queued",
                "channel": "email",
                "queued_at": "2025-11-16T10:30:00.123Z"
            }
        }


# Delivery Log Schemas
class DeliveryLog(BaseModel):
    """Schema for delivery log."""
    
    id: UUID = Field(..., description="Delivery log ID")
    template_id: str = Field(..., description="Template ID used")
    channel: str = Field(..., description="Notification channel")
    status: str = Field(..., description="Delivery status")
    sent_at: Optional[datetime] = Field(None, description="Timestamp when notification was sent")
    provider: str = Field(..., description="Provider used for delivery")
    provider_message_id: Optional[str] = Field(None, description="Provider's message ID")
    created_at: datetime = Field(..., description="Timestamp when log was created")
    
    class Config:
        from_attributes = True
        json_schema_extra = {
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "template_id": "welcome_email",
                "channel": "email",
                "status": "sent",
                "sent_at": "2025-11-16T10:30:05.456Z",
                "provider": "mailjet",
                "provider_message_id": "msg-12345",
                "created_at": "2025-11-16T10:30:00.123Z"
            }
        }


class DeliveryLogsResponse(BaseModel):
    """Schema for delivery logs response."""
    
    user_id: UUID = Field(..., description="User ID")
    total: int = Field(..., description="Total number of logs matching query")
    logs: List[DeliveryLog] = Field(..., description="List of delivery logs")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "total": 42,
                "logs": [
                    {
                        "id": "550e8400-e29b-41d4-a716-446655440000",
                        "template_id": "welcome_email",
                        "channel": "email",
                        "status": "sent",
                        "sent_at": "2025-11-16T10:30:05.456Z",
                        "provider": "mailjet",
                        "provider_message_id": "msg-12345",
                        "created_at": "2025-11-16T10:30:00.123Z"
                    }
                ]
            }
        }


# Health Check Schemas
class HealthCheck(BaseModel):
    """Schema for individual health check."""
    
    component: str = Field(..., description="Component name")
    status: Literal["ok", "failed", "degraded"] = Field(
        ...,
        description="Health status"
    )
    message: Optional[str] = Field(None, description="Additional status message")
    
    class Config:
        json_schema_extra = {
            "example": {
                "component": "database",
                "status": "ok",
                "message": "Connected successfully"
            }
        }


class HealthResponse(BaseModel):
    """Schema for health check response."""
    
    status: Literal["healthy", "unhealthy"] = Field(
        ...,
        description="Overall service health status"
    )
    checks: Dict[str, str] = Field(
        ...,
        description="Individual component health checks"
    )
    timestamp: datetime = Field(..., description="Health check timestamp")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "healthy",
                "checks": {
                    "database": "ok",
                    "redis": "ok",
                    "celery": "ok"
                },
                "timestamp": "2025-11-16T10:30:00.123Z"
            }
        }


# Error Response Schemas
class ErrorDetail(BaseModel):
    """Schema for error details."""
    
    code: str = Field(..., description="Error code")
    message: str = Field(..., description="Error message")
    details: Optional[Dict[str, Any]] = Field(None, description="Additional error details")
    request_id: UUID = Field(..., description="Request ID for tracking")
    
    class Config:
        json_schema_extra = {
            "example": {
                "code": "INVALID_REQUEST",
                "message": "Request validation failed",
                "details": {
                    "field": "channel",
                    "error": "Invalid channel value"
                },
                "request_id": "550e8400-e29b-41d4-a716-446655440000"
            }
        }


class ErrorResponse(BaseModel):
    """Schema for error response."""
    
    error: ErrorDetail = Field(..., description="Error information")
    
    class Config:
        json_schema_extra = {
            "example": {
                "error": {
                    "code": "INVALID_REQUEST",
                    "message": "Request validation failed",
                    "details": {
                        "field": "channel",
                        "error": "Invalid channel value"
                    },
                    "request_id": "550e8400-e29b-41d4-a716-446655440000"
                }
            }
        }
