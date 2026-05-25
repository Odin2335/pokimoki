#!/usr/bin/env python3
"""
Execute the cleanup and test commands as specified
"""
import os
import sys
import subprocess

def main():
    # Change to the working directory
    os.chdir(r'c:\Users\yolom\Desktop\pokebot')
    
    # Print header
    print("=" * 70)
    print("CLEANUP AND TEST SEQUENCE")
    print("=" * 70)
    print()
    
    # Step 1: Delete old database file
    print("Step 1: Delete restock_monitor.db")
    print("-" * 70)
    try:
        if os.path.exists('restock_monitor.db'):
            os.remove('restock_monitor.db')
            print("✓ Deleted: restock_monitor.db")
        else:
            print("- restock_monitor.db not found (already deleted or not created)")
    except Exception as e:
        print(f"✗ Error deleting restock_monitor.db: {e}")
    print()
    
    # Step 2: Delete old monitor files
    print("Step 2: Delete old monitor files")
    print("-" * 70)
    files_to_delete = [
        'restock_watcher.py',
        'lowrisk.py',
        'python monitor_v3.py'
    ]
    
    for file_name in files_to_delete:
        try:
            if os.path.exists(file_name):
                os.remove(file_name)
                print(f"✓ Deleted: {file_name}")
            else:
                print(f"- {file_name} not found")
        except Exception as e:
            print(f"✗ Error deleting {file_name}: {e}")
    print()
    
    # Step 3: Run the test
    print("Step 3: Run python main.py --config restock_config.yaml --test-alerts")
    print("-" * 70)
    try:
        result = subprocess.run(
            [sys.executable, 'main.py', '--config', 'restock_config.yaml', '--test-alerts'],
            timeout=60
        )
        print(f"\n[Exit code: {result.returncode}]")
    except subprocess.TimeoutExpired:
        print("ERROR: Command timed out after 60 seconds")
    except Exception as e:
        print(f"ERROR: {e}")
    print()
    
    # Step 4: Run help
    print("Step 4: Run python main.py --help")
    print("-" * 70)
    try:
        result = subprocess.run(
            [sys.executable, 'main.py', '--help'],
            timeout=30
        )
        print(f"\n[Exit code: {result.returncode}]")
    except subprocess.TimeoutExpired:
        print("ERROR: Command timed out after 30 seconds")
    except Exception as e:
        print(f"ERROR: {e}")
    print()
    
    print("=" * 70)
    print("SEQUENCE COMPLETE")
    print("=" * 70)

if __name__ == '__main__':
    main()
