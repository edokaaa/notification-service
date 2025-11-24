#!/usr/bin/env python3
"""Test Celery worker connection and task routing."""

from app.celery_app import celery_app
import time

def test_worker_connection():
    """Test if we can connect to the Celery worker."""
    print("Testing Celery worker connection...")
    
    try:
        # Test 1: Check if worker is online
        inspect = celery_app.control.inspect()
        stats = inspect.stats()
        
        if stats:
            print("✅ Worker is online and responding")
            for worker_name, worker_stats in stats.items():
                print(f"  Worker: {worker_name}")
                print(f"  Pool: {worker_stats.get('pool', {}).get('implementation', 'unknown')}")
                print(f"  Processes: {worker_stats.get('pool', {}).get('processes', 'unknown')}")
        else:
            print("❌ No workers found")
            return False
        
        # Test 2: Check registered tasks
        registered = inspect.registered()
        if registered:
            print("✅ Tasks are registered:")
            for worker_name, tasks in registered.items():
                print(f"  Worker {worker_name}: {len(tasks)} tasks")
                for task in tasks[:3]:  # Show first 3 tasks
                    print(f"    - {task}")
                if len(tasks) > 3:
                    print(f"    ... and {len(tasks) - 3} more")
        else:
            print("❌ No tasks registered")
            return False
        
        # Test 3: Check active tasks
        active = inspect.active()
        if active is not None:
            total_active = sum(len(tasks) for tasks in active.values())
            print(f"✅ Active tasks: {total_active}")
        
        # Test 4: Test basic connectivity with ping
        try:
            pong = celery_app.control.ping(timeout=5)
            if pong:
                print("✅ Worker ping successful")
                for response in pong:
                    for worker, status in response.items():
                        print(f"  {worker}: {status}")
            else:
                print("❌ Worker ping failed")
                return False
        except Exception as e:
            print(f"❌ Worker ping error: {e}")
            return False
        
        return True
        
    except Exception as e:
        print(f"❌ Connection test failed: {e}")
        return False

if __name__ == "__main__":
    success = test_worker_connection()
    if success:
        print("\n🎉 Celery worker connection is working correctly!")
        print("\nYour Celery setup is ready to process tasks.")
    else:
        print("\n❌ Celery worker connection test failed")