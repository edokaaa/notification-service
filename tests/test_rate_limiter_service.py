"""
Unit tests for Rate Limiter Service

Tests OTP and general notification rate limiting logic.
"""

import pytest
from uuid import uuid4

from app.services.rate_limiter_service import RateLimiterService, RateLimitResult


@pytest.fixture
async def redis_client(redis_test_client):
    """Provide a Redis client for testing."""
    # Clear any existing test keys
    await redis_test_client.flushdb()
    yield redis_test_client
    # Cleanup after tests
    await redis_test_client.flushdb()


@pytest.fixture
def rate_limiter(redis_client):
    """Provide a RateLimiterService instance."""
    return RateLimiterService(redis_client)


class TestOTPRateLimiting:
    """Test OTP rate limit enforcement."""
    
    @pytest.mark.asyncio
    async def test_otp_rate_limit_10_minutes_allows_up_to_3(self, rate_limiter):
        """Test that 3 OTPs are allowed within 10 minutes."""
        user_id = uuid4()
        
        # First 3 OTPs should be allowed
        for i in range(3):
            result = await rate_limiter.check_otp_rate_limit(user_id)
            assert result.allowed is True, f"OTP {i+1} should be allowed"
            assert result.retry_after is None
    
    @pytest.mark.asyncio
    async def test_otp_rate_limit_10_minutes_blocks_4th(self, rate_limiter):
        """Test that 4th OTP is blocked within 10 minutes."""
        user_id = uuid4()
        
        # Send 3 OTPs
        for _ in range(3):
            await rate_limiter.check_otp_rate_limit(user_id)
        
        # 4th OTP should be blocked
        result = await rate_limiter.check_otp_rate_limit(user_id)
        assert result.allowed is False
        assert result.retry_after is not None
        assert result.retry_after > 0
        assert result.current_count == 3
        assert result.limit == 3
    
    @pytest.mark.asyncio
    async def test_otp_rate_limit_1_hour_allows_up_to_10(self, rate_limiter, redis_client):
        """Test that 10 OTPs are allowed within 1 hour."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Manually set 10-minute counter to 0 to bypass that limit
        # This simulates the 10-minute window expiring between requests
        for i in range(10):
            # Reset 10-minute counter before each check
            key_10min = f"ratelimit:otp:{user_id_str}:10min"
            await redis_client.delete(key_10min)
            
            result = await rate_limiter.check_otp_rate_limit(user_id)
            assert result.allowed is True, f"OTP {i+1} should be allowed"
    
    @pytest.mark.asyncio
    async def test_otp_rate_limit_1_hour_blocks_11th(self, rate_limiter, redis_client):
        """Test that 11th OTP is blocked within 1 hour."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send 10 OTPs (bypassing 10-minute limit)
        for _ in range(10):
            key_10min = f"ratelimit:otp:{user_id_str}:10min"
            await redis_client.delete(key_10min)
            await rate_limiter.check_otp_rate_limit(user_id)
        
        # 11th OTP should be blocked by 1-hour limit
        key_10min = f"ratelimit:otp:{user_id_str}:10min"
        await redis_client.delete(key_10min)
        
        result = await rate_limiter.check_otp_rate_limit(user_id)
        assert result.allowed is False
        assert result.retry_after is not None
        assert result.retry_after > 0
        assert result.current_count == 10
        assert result.limit == 10
    
    @pytest.mark.asyncio
    async def test_otp_rate_limit_different_users_independent(self, rate_limiter):
        """Test that rate limits are independent per user."""
        user1_id = uuid4()
        user2_id = uuid4()
        
        # User 1 sends 3 OTPs
        for _ in range(3):
            result = await rate_limiter.check_otp_rate_limit(user1_id)
            assert result.allowed is True
        
        # User 1's 4th OTP should be blocked
        result = await rate_limiter.check_otp_rate_limit(user1_id)
        assert result.allowed is False
        
        # User 2 should still be able to send OTPs
        result = await rate_limiter.check_otp_rate_limit(user2_id)
        assert result.allowed is True


class TestNotificationRateLimiting:
    """Test general notification rate limit enforcement."""
    
    @pytest.mark.asyncio
    async def test_notification_rate_limit_hourly_allows_up_to_100(self, rate_limiter):
        """Test that 100 notifications are allowed per hour."""
        user_id = uuid4()
        
        # First 100 notifications should be allowed
        for i in range(100):
            result = await rate_limiter.check_notification_rate_limit(user_id)
            assert result.allowed is True, f"Notification {i+1} should be allowed"
            assert result.retry_after is None
    
    @pytest.mark.asyncio
    async def test_notification_rate_limit_hourly_blocks_101st(self, rate_limiter):
        """Test that 101st notification is blocked within 1 hour."""
        user_id = uuid4()
        
        # Send 100 notifications
        for _ in range(100):
            await rate_limiter.check_notification_rate_limit(user_id)
        
        # 101st notification should be blocked
        result = await rate_limiter.check_notification_rate_limit(user_id)
        assert result.allowed is False
        assert result.retry_after is not None
        assert result.retry_after > 0
        assert result.current_count == 100
        assert result.limit == 100
    
    @pytest.mark.asyncio
    async def test_notification_rate_limit_daily_allows_up_to_500(self, rate_limiter, redis_client):
        """Test that 500 notifications are allowed per day."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send 500 notifications (bypassing hourly limit)
        for i in range(500):
            # Reset hourly counter before each check
            key_hourly = f"ratelimit:notify:{user_id_str}:1hour"
            await redis_client.delete(key_hourly)
            
            result = await rate_limiter.check_notification_rate_limit(user_id)
            assert result.allowed is True, f"Notification {i+1} should be allowed"
    
    @pytest.mark.asyncio
    async def test_notification_rate_limit_daily_blocks_501st(self, rate_limiter, redis_client):
        """Test that 501st notification is blocked within 24 hours."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send 500 notifications (bypassing hourly limit)
        for _ in range(500):
            key_hourly = f"ratelimit:notify:{user_id_str}:1hour"
            await redis_client.delete(key_hourly)
            await rate_limiter.check_notification_rate_limit(user_id)
        
        # 501st notification should be blocked by daily limit
        key_hourly = f"ratelimit:notify:{user_id_str}:1hour"
        await redis_client.delete(key_hourly)
        
        result = await rate_limiter.check_notification_rate_limit(user_id)
        assert result.allowed is False
        assert result.retry_after is not None
        assert result.retry_after > 0
        assert result.current_count == 500
        assert result.limit == 500
    
    @pytest.mark.asyncio
    async def test_notification_rate_limit_different_users_independent(self, rate_limiter):
        """Test that rate limits are independent per user."""
        user1_id = uuid4()
        user2_id = uuid4()
        
        # User 1 sends 100 notifications
        for _ in range(100):
            result = await rate_limiter.check_notification_rate_limit(user1_id)
            assert result.allowed is True
        
        # User 1's 101st notification should be blocked
        result = await rate_limiter.check_notification_rate_limit(user1_id)
        assert result.allowed is False
        
        # User 2 should still be able to send notifications
        result = await rate_limiter.check_notification_rate_limit(user2_id)
        assert result.allowed is True


class TestCounterExpiration:
    """Test that rate limit counters expire with TTL."""
    
    @pytest.mark.asyncio
    async def test_otp_10min_counter_has_ttl(self, rate_limiter, redis_client):
        """Test that 10-minute OTP counter has correct TTL."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send an OTP
        await rate_limiter.check_otp_rate_limit(user_id)
        
        # Check TTL on 10-minute key
        key_10min = f"ratelimit:otp:{user_id_str}:10min"
        ttl = await redis_client.ttl(key_10min)
        
        # TTL should be set and close to 600 seconds (10 minutes)
        assert ttl > 0
        assert ttl <= 600
    
    @pytest.mark.asyncio
    async def test_otp_1hour_counter_has_ttl(self, rate_limiter, redis_client):
        """Test that 1-hour OTP counter has correct TTL."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send an OTP
        await rate_limiter.check_otp_rate_limit(user_id)
        
        # Check TTL on 1-hour key
        key_1hour = f"ratelimit:otp:{user_id_str}:1hour"
        ttl = await redis_client.ttl(key_1hour)
        
        # TTL should be set and close to 3600 seconds (1 hour)
        assert ttl > 0
        assert ttl <= 3600
    
    @pytest.mark.asyncio
    async def test_notification_hourly_counter_has_ttl(self, rate_limiter, redis_client):
        """Test that hourly notification counter has correct TTL."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send a notification
        await rate_limiter.check_notification_rate_limit(user_id)
        
        # Check TTL on hourly key
        key_hourly = f"ratelimit:notify:{user_id_str}:1hour"
        ttl = await redis_client.ttl(key_hourly)
        
        # TTL should be set and close to 3600 seconds (1 hour)
        assert ttl > 0
        assert ttl <= 3600
    
    @pytest.mark.asyncio
    async def test_notification_daily_counter_has_ttl(self, rate_limiter, redis_client):
        """Test that daily notification counter has correct TTL."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send a notification
        await rate_limiter.check_notification_rate_limit(user_id)
        
        # Check TTL on daily key
        key_daily = f"ratelimit:notify:{user_id_str}:1day"
        ttl = await redis_client.ttl(key_daily)
        
        # TTL should be set and close to 86400 seconds (24 hours)
        assert ttl > 0
        assert ttl <= 86400
    
    @pytest.mark.asyncio
    async def test_counter_resets_after_expiration(self, rate_limiter, redis_client):
        """Test that counters reset after TTL expires."""
        user_id = uuid4()
        user_id_str = str(user_id)
        
        # Send 3 OTPs to hit the 10-minute limit
        for _ in range(3):
            await rate_limiter.check_otp_rate_limit(user_id)
        
        # 4th should be blocked
        result = await rate_limiter.check_otp_rate_limit(user_id)
        assert result.allowed is False
        
        # Manually expire the 10-minute key to simulate time passing
        key_10min = f"ratelimit:otp:{user_id_str}:10min"
        await redis_client.delete(key_10min)
        
        # Now should be allowed again
        result = await rate_limiter.check_otp_rate_limit(user_id)
        assert result.allowed is True
