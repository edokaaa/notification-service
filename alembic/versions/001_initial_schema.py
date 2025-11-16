"""Initial schema with templates, delivery_logs, and user_preferences tables

Revision ID: 001
Revises: 
Create Date: 2025-11-16 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '001'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create initial database schema."""
    
    # Create enum types
    channel_enum = postgresql.ENUM('email', 'push', name='channelenum', create_type=True)
    channel_enum.create(op.get_bind(), checkfirst=True)
    
    status_enum = postgresql.ENUM('sent', 'failed', 'pending', name='statusenum', create_type=True)
    status_enum.create(op.get_bind(), checkfirst=True)
    
    # Create templates table
    op.create_table(
        'templates',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('template_id', sa.String(length=255), nullable=False),
        sa.Column('channel', channel_enum, nullable=False),
        sa.Column('subject', sa.Text(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False, server_default=sa.text('1')),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('template_id', 'version', name='uq_template_version')
    )
    
    # Create indexes for templates
    op.create_index('idx_templates_template_id', 'templates', ['template_id'])
    op.create_index(
        'idx_templates_template_id_active',
        'templates',
        ['template_id'],
        unique=True,
        postgresql_where=sa.text('is_active = true')
    )
    
    # Create delivery_logs table
    op.create_table(
        'delivery_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('template_id', sa.String(length=255), nullable=False),
        sa.Column('channel', channel_enum, nullable=False),
        sa.Column('provider', sa.String(length=100), nullable=False),
        sa.Column('device_token', sa.String(length=255), nullable=True),
        sa.Column('status', status_enum, nullable=False),
        sa.Column('provider_message_id', sa.String(length=255), nullable=True),
        sa.Column('provider_response', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for delivery_logs
    op.create_index('idx_delivery_logs_user_id', 'delivery_logs', ['user_id'])
    op.create_index('idx_delivery_logs_template_id', 'delivery_logs', ['template_id'])
    op.create_index('idx_delivery_logs_status', 'delivery_logs', ['status'])
    op.create_index('idx_delivery_logs_created_at', 'delivery_logs', ['created_at'])
    op.create_index('idx_delivery_logs_user_created', 'delivery_logs', ['user_id', 'created_at'])
    op.create_index('idx_delivery_logs_channel_status', 'delivery_logs', ['channel', 'status'])
    
    # Create user_preferences table
    op.create_table(
        'user_preferences',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('channel', channel_enum, nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False, server_default=sa.text('true')),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'channel', name='uq_user_channel')
    )
    
    # Create indexes for user_preferences
    op.create_index('idx_user_preferences_user_id', 'user_preferences', ['user_id'])


def downgrade() -> None:
    """Drop all tables and enum types."""
    
    # Drop tables
    op.drop_table('user_preferences')
    op.drop_table('delivery_logs')
    op.drop_table('templates')
    
    # Drop enum types
    status_enum = postgresql.ENUM('sent', 'failed', 'pending', name='statusenum')
    status_enum.drop(op.get_bind(), checkfirst=True)
    
    channel_enum = postgresql.ENUM('email', 'push', name='channelenum')
    channel_enum.drop(op.get_bind(), checkfirst=True)
