"""SQLAlchemy database models."""

import enum
from datetime import datetime
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.sql import func, text

from app.database import Base


class ChannelEnum(str, enum.Enum):
    """Notification channel types."""
    email = "email"
    push = "push"


class StatusEnum(str, enum.Enum):
    """Delivery status types."""
    sent = "sent"
    failted = "failed"
    pending = "pending"


class Template(Base):
    """Notification template model."""
    
    __tablename__ = "templates"
    
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()")
    )
    template_id = Column(String(255), nullable=False, index=True)
    channel = Column(
        Enum(
            ChannelEnum,
            name="channelenum",
            create_type=False
        ), nullable=False)
    subject = Column(Text, nullable=False)
    body = Column(Text, nullable=False)
    template_metadata = Column("metadata", JSONB, default={}, server_default=text("'{}'::jsonb"))
    version = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
    
    __table_args__ = (
        UniqueConstraint('template_id', 'version', name='uq_template_version'),
        Index(
            'idx_templates_template_id_active',
            'template_id',
            postgresql_where=(is_active == True),
            unique=True
        ),
    )
    
    def __repr__(self) -> str:
        return f"<Template(id={self.id}, template_id={self.template_id}, channel={self.channel})>"


class DeliveryLog(Base):
    """Notification delivery log model."""
    
    __tablename__ = "delivery_logs"
    
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()")
    )
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    template_id = Column(String(255), nullable=False, index=True)
    channel = Column(
        Enum(
            ChannelEnum,
            name="channelenum",
            create_type=False
        ), nullable=False)
    provider = Column(String(100), nullable=False)
    device_token = Column(String(255), nullable=True)
    status = Column(
        Enum(
            StatusEnum,
            name="statusenum",
            create_type=False
        ), nullable=False, index=True)
    provider_message_id = Column(String(255), nullable=True)
    provider_response = Column(JSONB, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True
    )
    
    __table_args__ = (
        Index('idx_delivery_logs_user_created', 'user_id', 'created_at'),
        Index('idx_delivery_logs_channel_status', 'channel', 'status'),
    )
    
    def __repr__(self) -> str:
        return f"<DeliveryLog(id={self.id}, user_id={self.user_id}, status={self.status})>"


class UserPreference(Base):
    """User notification preference model."""
    
    __tablename__ = "user_preferences"
    
    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid4,
        server_default=text("gen_random_uuid()")
    )
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    channel = Column(
        Enum(
            ChannelEnum,
            name="channelenum",
            create_type=False
        ), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    preference_metadata = Column("metadata", JSONB, default={}, server_default=text("'{}'::jsonb"))
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now()
    )
    
    __table_args__ = (
        UniqueConstraint('user_id', 'channel', name='uq_user_channel'),
    )
    
    def __repr__(self) -> str:
        return f"<UserPreference(id={self.id}, user_id={self.user_id}, channel={self.channel})>"
