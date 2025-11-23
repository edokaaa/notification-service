#!/usr/bin/env python3
"""Test script to verify Celery setup is working correctly."""

import sys
from app.celery_app import celery_app
from app.config import settings

def test_celery_setup():
    """Test Celery configuration and connectivity."""
    print("Testing Celery setup...")
    
    # Test 1: Check if Celery app is configured
    print(f"✓ Celery app name: {celery_app.main}")
    print(f"✓ Broker URL: {settings.celery_broker_url}")
    print(f"✓ Result backend: {settings.celery_result_backend}")
    
    # Test 2: Check broker connectivity
    try:
        import redis
        r = redis.Redis.from_url(settings.celery_broker_url)
        ping_result = r.ping()
        print(f"✓ Broker connectivity: {ping_result}")
    except Exception as e:
        print(f"✗ Broker connectivity failed: {e}")
        return False
    
    # Test 3: Check result backend connectivity
    try:
        r_backend = redis.Redis.from_url(settings.celery_result_backend)
        ping_result = r_backend.ping()
        print(f"✓ Result backend connectivity: {ping_result}")
    except Exception as e:
        print(f"✗ Result backend connectivity failed: {e}")
        return False
    
    # Test 4: Check task modules
    print("✓ Included task modules:")
    for module in celery_app.conf.include:
        print(f"  - {module}")
    
    # Test 5: Check if we can create a simple task
    try:
        from celery import current_app
        
        @current_app.task
        def test_task():
            return "Hello from Celery!"
        
        print("✓ Test task created successfully")
    except Exception as e:
        print(f"✗ Test task creation failed: {e}")
        return False
    
    print("\n🎉 Celery setup is working correctly!")
    print("\nTo start a worker, run:")
    print("python -m celery -A app.celery_app worker --loglevel=info")
    print("\nTo start Celery Beat (scheduler), run:")
    print("python -m celery -A app.celery_app beat --loglevel=info")
    
    return True

if __name__ == "__main__":
    success = test_celery_setup()
    sys.exit(0 if success else 1)