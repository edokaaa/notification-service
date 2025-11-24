#!/usr/bin/env python3
"""
Clean up old test files and temporary scripts.
"""

import os
import glob

def cleanup_old_files():
    """Remove old test files and temporary scripts."""
    
    # List of files to potentially remove (if they exist)
    files_to_remove = [
        # Old test files
        "get_pooler_connection.py",
        "fix_order_confirmation.py", 
        "ORDER_CONFIRMATION_FIXED.md",
        "investigate_order_confirmation_failures.py",
        "SUPABASE_POPULATION_COMPLETE.md",
        "test_crud_operations.py",
        "verify_supabase_data.py",
        "TEST_RESULTS_SUMMARY.md",
        "test_basic_functionality.py",
        "find_correct_pooler.py",
        "check_supabase_pooler.py",
        "WINDOWS_SETUP_GUIDE.md",
        "test_api_quick.py",
        "test_api_endpoints.py",
        "full_service_test.py",
        "populate_test_data.py",
        "force_create_tables.py",
        "create_tables_direct.py",
        "check_db_tables.py",
        
        # Our temporary test files
        "check_enum_values.py",
        "test_celery_task.py",
        "test_db_connection.py",
        "test_simple_celery.py",
        "test_worker_connection.py",
    ]
    
    removed_files = []
    kept_files = []
    
    for file_path in files_to_remove:
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
                removed_files.append(file_path)
                print(f"✅ Removed: {file_path}")
            except Exception as e:
                print(f"❌ Failed to remove {file_path}: {e}")
                kept_files.append(file_path)
        else:
            print(f"⚪ Not found: {file_path}")
    
    # Keep the comprehensive test as it's useful
    if "run_comprehensive_test.py" in removed_files:
        print("ℹ️  Keeping run_comprehensive_test.py as it's useful for testing")
    
    print(f"\n📊 Summary:")
    print(f"  - Removed: {len(removed_files)} files")
    print(f"  - Kept: {len(kept_files)} files")
    print(f"  - Not found: {len(files_to_remove) - len(removed_files) - len(kept_files)} files")
    
    if removed_files:
        print(f"\n🧹 Cleaned up old test files successfully!")
    else:
        print(f"\n✨ No cleanup needed - workspace is already clean!")

if __name__ == "__main__":
    cleanup_old_files()