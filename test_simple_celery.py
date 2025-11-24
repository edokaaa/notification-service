#!/usr/bin/env python3
"""Simple Celery test with a basic task."""

from app.celery_app import celery_app

# Create a simple test task
@celery_app.task
def simple_test_task(message):
    """Simple test task that just returns a message."""
    return f"Hello from Celery: {message}"

def test_simple_task():
    """Test sending a simple task to the Celery worker."""
    print("Testing simple Celery task...")
    
    try:
        # Send the task asynchronously
        result = simple_test_task.delay("Test message")
        print(f"✅ Task sent successfully!")
        print(f"Task ID: {result.id}")
        print(f"Task state: {result.state}")
        
        # Wait for result (with timeout)
        try:
            task_result = result.get(timeout=5)
            print(f"✅ Task completed: {task_result}")
            return True
        except Exception as e:
            print(f"⚠️  Task execution error: {e}")
            return False
            
    except Exception as e:
        print(f"❌ Failed to send task: {e}")
        return False

if __name__ == "__main__":
    success = test_simple_task()
    if success:
        print("🎉 Celery is working correctly!")
    else:
        print("❌ Celery test failed")