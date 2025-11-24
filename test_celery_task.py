#!/usr/bin/env python3
"""Test script to send a task to Celery worker."""

from app.celery_app import celery_app
from app.tasks.email_tasks import send_email_task

def test_send_task():
    """Test sending a task to the Celery worker."""
    print("Testing Celery task execution...")
    
    # Create a test email task with correct parameters
    task_data = {
        "notification_id": "test-notification-123",
        "user_id": "550e8400-e29b-41d4-a716-446655440000",  # Valid UUID
        "recipient": "test@example.com",
        "template_id": "welcome_email",
        "data": {"name": "Test User", "company": "Test Company"}
    }
    
    try:
        # Send the task asynchronously
        result = send_email_task.delay(**task_data)
        print(f"✅ Task sent successfully!")
        print(f"Task ID: {result.id}")
        print(f"Task state: {result.state}")
        
        # Wait for result (with timeout)
        try:
            task_result = result.get(timeout=10)
            print(f"✅ Task completed: {task_result}")
        except Exception as e:
            print(f"⚠️  Task execution error (expected for test): {e}")
            
    except Exception as e:
        print(f"❌ Failed to send task: {e}")
        return False
    
    return True

if __name__ == "__main__":
    test_send_task()