"""
Pytest configuration and shared fixtures for tests.
"""

import pytest
import pytest_asyncio
from redis.asyncio import Redis

from app.config import settings


@pytest_asyncio.fixture
async def redis_test_client():
    """
    Provide an async Redis client for testing.
    
    Uses a separate Redis database (default: 15) to avoid conflicts with
    development/production data.
    """
    # Parse Redis URL and use test database
    redis_url = settings.redis_url
    # Replace database number with test database (15)
    if redis_url.endswith('/0'):
        redis_url = redis_url[:-1] + '15'
    elif '/0?' in redis_url:
        redis_url = redis_url.replace('/0?', '/15?')
    else:
        # Append test database if no database specified
        redis_url = f"{redis_url}/15"
    
    client = Redis.from_url(redis_url, decode_responses=True)
    
    try:
        # Verify connection
        await client.ping()
        yield client
    finally:
        # Cleanup and close connection
        await client.flushdb()
        await client.close()
