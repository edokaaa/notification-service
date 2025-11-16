"""
Rate Limiter Service

Implements rate limiting for OTP and general notifications using Redis.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID
import structlog

from redis.asyncio import Redis


logger = structlog.get_logger(__name__)


@dataclass
class RateLimitResult:
    """Result of a rate limit check."""
    allowed: bool
    retry_after: Optional[int] = None  # Seconds until retry allowed
    current_count: int = 0
    limit: int = 0


class RateLimiterService:
    """Service for checking and enforcing rate limits."""
    
    # OTP rate limits
    OTP_10MIN_LIMIT = 3
    OTP_10MIN_WINDOW = 600  # 10 minutes in seconds
    OTP_1HOUR_LIMIT = 10
    OTP_1HOUR_WINDOW = 3600  # 1 hour in seconds
    
    # General notification rate limits
    NOTIFY_HOURLY_LIMIT = 100
    NOTIFY_HOURLY_WINDOW = 3600  # 1 hour in seconds
    NOTIFY_DAILY_LIMIT = 500
    NOTIFY_DAILY_WINDOW = 86400  # 24 hours in seconds
    
    def __init__(self, redis_client: Redis):
        """
        Initialize the rate limiter service.
        
        Args:
            redis_client: Async Redis client instance
        """
        self.redis = redis_client
    
    async def check_otp_rate_limit(self, user_id: UUID) -> RateLimitResult:
        """
        Check OTP rate limits for a user.
        
        Enforces:
        - 3 OTPs per 10 minutes
        - 10 OTPs per 1 hour
        
        Args:
            user_id: User UUID
            
        Returns:
            RateLimitResult with allowed status and retry_after if blocked
        """
        user_id_str = str(user_id)
        
        # Check 10-minute window first (stricter limit)
        key_10min = f"ratelimit:otp:{user_id_str}:10min"
        count_10min = await self._get_counter(key_10min)
        
        if count_10min >= self.OTP_10MIN_LIMIT:
            ttl = await self.redis.ttl(key_10min)
            logger.warning(
                "otp_rate_limit_exceeded",
                user_id=user_id_str,
                window="10min",
                current_count=count_10min,
                limit=self.OTP_10MIN_LIMIT,
                retry_after=ttl if ttl > 0 else self.OTP_10MIN_WINDOW
            )
            return RateLimitResult(
                allowed=False,
                retry_after=ttl if ttl > 0 else self.OTP_10MIN_WINDOW,
                current_count=count_10min,
                limit=self.OTP_10MIN_LIMIT
            )
        
        # Check 1-hour window
        key_1hour = f"ratelimit:otp:{user_id_str}:1hour"
        count_1hour = await self._get_counter(key_1hour)
        
        if count_1hour >= self.OTP_1HOUR_LIMIT:
            ttl = await self.redis.ttl(key_1hour)
            logger.warning(
                "otp_rate_limit_exceeded",
                user_id=user_id_str,
                window="1hour",
                current_count=count_1hour,
                limit=self.OTP_1HOUR_LIMIT,
                retry_after=ttl if ttl > 0 else self.OTP_1HOUR_WINDOW
            )
            return RateLimitResult(
                allowed=False,
                retry_after=ttl if ttl > 0 else self.OTP_1HOUR_WINDOW,
                current_count=count_1hour,
                limit=self.OTP_1HOUR_LIMIT
            )
        
        # Both limits passed - increment counters
        await self._increment_counter(key_10min, self.OTP_10MIN_WINDOW)
        await self._increment_counter(key_1hour, self.OTP_1HOUR_WINDOW)
        
        return RateLimitResult(
            allowed=True,
            current_count=count_10min + 1,
            limit=self.OTP_10MIN_LIMIT
        )
    
    async def check_notification_rate_limit(self, user_id: UUID) -> RateLimitResult:
        """
        Check general notification rate limits for a user.
        
        Enforces:
        - 100 notifications per hour
        - 500 notifications per day
        
        Args:
            user_id: User UUID
            
        Returns:
            RateLimitResult with allowed status and retry_after if blocked
        """
        user_id_str = str(user_id)
        
        # Check hourly limit first (stricter)
        key_hourly = f"ratelimit:notify:{user_id_str}:1hour"
        count_hourly = await self._get_counter(key_hourly)
        
        if count_hourly >= self.NOTIFY_HOURLY_LIMIT:
            ttl = await self.redis.ttl(key_hourly)
            logger.warning(
                "notification_rate_limit_exceeded",
                user_id=user_id_str,
                window="hourly",
                current_count=count_hourly,
                limit=self.NOTIFY_HOURLY_LIMIT,
                retry_after=ttl if ttl > 0 else self.NOTIFY_HOURLY_WINDOW
            )
            return RateLimitResult(
                allowed=False,
                retry_after=ttl if ttl > 0 else self.NOTIFY_HOURLY_WINDOW,
                current_count=count_hourly,
                limit=self.NOTIFY_HOURLY_LIMIT
            )
        
        # Check daily limit
        key_daily = f"ratelimit:notify:{user_id_str}:1day"
        count_daily = await self._get_counter(key_daily)
        
        if count_daily >= self.NOTIFY_DAILY_LIMIT:
            ttl = await self.redis.ttl(key_daily)
            logger.warning(
                "notification_rate_limit_exceeded",
                user_id=user_id_str,
                window="daily",
                current_count=count_daily,
                limit=self.NOTIFY_DAILY_LIMIT,
                retry_after=ttl if ttl > 0 else self.NOTIFY_DAILY_WINDOW
            )
            return RateLimitResult(
                allowed=False,
                retry_after=ttl if ttl > 0 else self.NOTIFY_DAILY_WINDOW,
                current_count=count_daily,
                limit=self.NOTIFY_DAILY_LIMIT
            )
        
        # Both limits passed - increment counters
        await self._increment_counter(key_hourly, self.NOTIFY_HOURLY_WINDOW)
        await self._increment_counter(key_daily, self.NOTIFY_DAILY_WINDOW)
        
        return RateLimitResult(
            allowed=True,
            current_count=count_hourly + 1,
            limit=self.NOTIFY_HOURLY_LIMIT
        )
    
    async def _get_counter(self, key: str) -> int:
        """
        Get the current counter value for a rate limit key.
        
        Args:
            key: Redis key
            
        Returns:
            Current counter value (0 if key doesn't exist)
        """
        value = await self.redis.get(key)
        return int(value) if value else 0
    
    async def _increment_counter(self, key: str, ttl: int) -> int:
        """
        Atomically increment a counter and set TTL if it's a new key.
        
        Uses Redis pipeline for atomic operations:
        1. INCR to increment counter
        2. EXPIRE to set TTL (only if key is new)
        
        Args:
            key: Redis key
            ttl: Time-to-live in seconds
            
        Returns:
            New counter value after increment
        """
        # Use pipeline for atomic operations
        pipe = self.redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, ttl)
        results = await pipe.execute()
        
        return results[0]  # Return the incremented value
