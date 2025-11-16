"""Delivery logs API endpoints."""

from datetime import datetime
from typing import Optional
from uuid import UUID
import structlog

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.exceptions import AuthorizationError
from app.models import DeliveryLog as DeliveryLogModel
from app.schemas import DeliveryLog, DeliveryLogsResponse
from app.services.auth_service import auth_service


logger = structlog.get_logger(__name__)
router = APIRouter()


@router.get("/delivery-logs/{user_id}", response_model=DeliveryLogsResponse)
async def get_delivery_logs(
    request: Request,
    user_id: UUID,
    channel: Optional[str] = Query(None, description="Filter by channel (email, push)"),
    status: Optional[str] = Query(None, description="Filter by status (sent, failed, pending)"),
    from_date: Optional[datetime] = Query(None, description="Filter logs from this date"),
    to_date: Optional[datetime] = Query(None, description="Filter logs until this date"),
    limit: int = Query(50, ge=1, le=200, description="Number of logs per page"),
    offset: int = Query(0, ge=0, description="Offset for pagination"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get delivery logs for a specific user.
    
    - Validates JWT and extracts user context
    - Checks authorization (user can only query own logs unless admin)
    - Applies query filters (channel, status, from_date, to_date)
    - Implements pagination with limit and offset
    - Returns logs ordered by created_at descending with total count
    """
    # Extract user context from request state (set by auth middleware)
    user_context = request.state.user_context
    
    # Check authorization
    try:
        auth_service.check_authorization(user_context, user_id)
    except AuthorizationError as e:
        raise AuthorizationError(str(e))
    
    # Build query with filters
    query = select(DeliveryLogModel).where(DeliveryLogModel.user_id == user_id)
    
    # Apply channel filter
    if channel:
        query = query.where(DeliveryLogModel.channel == channel)
    
    # Apply status filter
    if status:
        query = query.where(DeliveryLogModel.status == status)
    
    # Apply date range filters
    if from_date:
        query = query.where(DeliveryLogModel.created_at >= from_date)
    
    if to_date:
        query = query.where(DeliveryLogModel.created_at <= to_date)
    
    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()
    
    # Apply ordering and pagination
    query = query.order_by(DeliveryLogModel.created_at.desc())
    query = query.limit(limit).offset(offset)
    
    # Execute query
    result = await db.execute(query)
    logs = result.scalars().all()
    
    # Convert to response schema
    log_responses = [
        DeliveryLog(
            id=log.id,
            template_id=log.template_id,
            channel=log.channel,
            status=log.status,
            sent_at=log.sent_at,
            provider=log.provider,
            provider_message_id=log.provider_message_id,
            created_at=log.created_at
        )
        for log in logs
    ]
    
    logger.info(
        "delivery_logs_retrieved",
        user_id=str(user_id),
        requesting_user_id=str(user_context.user_id),
        total=total,
        returned=len(log_responses),
        filters={
            "channel": channel,
            "status": status,
            "from_date": from_date.isoformat() if from_date else None,
            "to_date": to_date.isoformat() if to_date else None
        },
        pagination={"limit": limit, "offset": offset}
    )
    
    return DeliveryLogsResponse(
        user_id=user_id,
        total=total,
        logs=log_responses
    )
