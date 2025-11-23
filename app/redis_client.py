"""Redis client configuration and connection management."""

from typing import AsyncGenerator, Optional
import redis.asyncio as redis
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.config import settings


class RedisClient:
    """Redis client wrapper with connection management."""
    
    def __init__(self):
        """Initialize Redis client (connection created lazily)."""
        self._client: Optional[Redis] = None
    
    async def get_client(self) -> Redis:
        """
        Get or create Redis client.
        
        Returns:
            Redis: Async Redis client instance
        """
        if self._client is None:
            # Build connection parameters based on TLS setting
            connection_params = {
                "encoding": "utf-8",
                "decode_responses": True,
                "socket_connect_timeout": 5,
                "socket_keepalive": True,
                "health_check_interval": 30,
            }
            
            # Only add SSL parameters if TLS is enabled
            if settings.redis_tls:
                connection_params["ssl"] = True
                connection_params["ssl_cert_reqs"] = "required"
            
            self._client = await redis.from_url(
                settings.redis_url,
                **connection_params
            )
        return self._client
    
    async def close(self) -> None:
        """Close Redis connection gracefully."""
        if self._client:
            await self._client.close()
            self._client = None
    
    async def check_health(self) -> bool:
        """
        Check Redis connectivity for health checks.
        
        Returns:
            bool: True if Redis is accessible, False otherwise
        """
        try:
            client = await self.get_client()
            await client.ping()
            return True
        except RedisError:
            return False


# Global Redis client instance
redis_client = RedisClient()


async def get_redis() -> AsyncGenerator[Redis, None]:
    """
    FastAPI dependency for Redis client.
    
    Yields:
        Redis: Async Redis client
        
    Example:
        @app.get("/cache")
        async def get_cache(redis: Redis = Depends(get_redis)):
            value = await redis.get("key")
            return {"value": value}
    """
    client = await redis_client.get_client()
    try:
        yield client
    finally:
        # Connection is reused, no need to close here
        pass


async def close_redis() -> None:
    """Close Redis connection gracefully."""
    await redis_client.close()


async def get_redis_client() -> Redis:
    """
    Get Redis client for use outside of FastAPI dependency injection.
    
    Returns:
        Redis: Async Redis client
        
    Example:
        redis = await get_redis_client()
        await redis.set("key", "value")
    """
    return await redis_client.get_client()


# Rate limiting helper functions
async def check_rate_limit(
    redis: Redis,
    key: str,
    limit: int,
    window_seconds: int
) -> tuple[bool, int]:
    """
    Check if rate limit is exceeded using Redis INCR.
    
    Args:
        redis: Redis client
        key: Rate limit key
        limit: Maximum allowed count
        window_seconds: Time window in seconds
        
    Returns:
        tuple: (is_allowed, current_count)
    """
    try:
        # Use pipeline for atomic operations
        pipe = redis.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds)
        results = await pipe.execute()
        
        count = results[0]
        is_allowed = count <= limit
        
        return is_allowed, count
    except RedisError as e:
        # Log error and allow request (fail open)
        import structlog
        logger = structlog.get_logger()
        logger.error("rate_limit_check_failed", error=str(e), key=key)
        return True, 0


async def get_cached_value(
    redis: Redis,
    key: str
) -> Optional[str]:
    """
    Get cached value from Redis.
    
    Args:
        redis: Redis client
        key: Cache key
        
    Returns:
        Optional[str]: Cached value or None if not found
    """
    try:
        return await redis.get(key)
    except RedisError:
        return None


async def set_cached_value(
    redis: Redis,
    key: str,
    value: str,
    ttl_seconds: int
) -> bool:
    """
    Set cached value in Redis with TTL.
    
    Args:
        redis: Redis client
        key: Cache key
        value: Value to cache
        ttl_seconds: Time to live in seconds
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        await redis.setex(key, ttl_seconds, value)
        return True
    except RedisError:
        return False


async def invalidate_cache(
    redis: Redis,
    key: str
) -> bool:
    """
    Invalidate cached value.
    
    Args:
        redis: Redis client
        key: Cache key to invalidate
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        await redis.delete(key)
        return True
    except RedisError:
        return False


# Redis Streams helper functions
async def publish_event(
    redis: Redis,
    stream_name: str,
    event_data: dict
) -> Optional[str]:
    """
    Publish event to Redis Stream.
    
    Args:
        redis: Redis client
        stream_name: Stream name
        event_data: Event data dictionary
        
    Returns:
        Optional[str]: Event ID if successful, None otherwise
    """
    try:
        event_id = await redis.xadd(stream_name, event_data)
        return event_id
    except RedisError as e:
        import structlog
        logger = structlog.get_logger()
        logger.error(
            "event_publish_failed",
            error=str(e),
            stream=stream_name,
            event_type=event_data.get("type")
        )
        return None


async def consume_events(
    redis: Redis,
    stream_name: str,
    consumer_group: str,
    consumer_name: str,
    count: int = 10,
    block_ms: int = 5000
) -> list:
    """
    Consume events from Redis Stream.
    
    Args:
        redis: Redis client
        stream_name: Stream name
        consumer_group: Consumer group name
        consumer_name: Consumer name
        count: Number of events to read
        block_ms: Block timeout in milliseconds
        
    Returns:
        list: List of events
    """
    try:
        events = await redis.xreadgroup(
            groupname=consumer_group,
            consumername=consumer_name,
            streams={stream_name: '>'},
            count=count,
            block=block_ms
        )
        return events
    except RedisError as e:
        import structlog
        logger = structlog.get_logger()
        logger.error(
            "event_consume_failed",
            error=str(e),
            stream=stream_name,
            consumer_group=consumer_group
        )
        return []


async def acknowledge_event(
    redis: Redis,
    stream_name: str,
    consumer_group: str,
    event_id: str
) -> bool:
    """
    Acknowledge processed event.
    
    Args:
        redis: Redis client
        stream_name: Stream name
        consumer_group: Consumer group name
        event_id: Event ID to acknowledge
        
    Returns:
        bool: True if successful, False otherwise
    """
    try:
        await redis.xack(stream_name, consumer_group, event_id)
        return True
    except RedisError:
        return False
