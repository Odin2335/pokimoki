#!/usr/bin/env python3
"""
Cleanup and test script - performs file deletion and runs the test commands
"""
import os
import sys
import subprocess

# Set working directory
os.chdir(r'c:\Users\yolom\Desktop\pokebot')

print("=" * 70)
print("STEP 1: DELETING OLD FILES")
print("=" * 70)

# Files to delete
files_to_delete = [
    'restock_monitor.db',
    'restock_watcher.py',
    'lowrisk.py',
    'python monitor_v3.py'
]

for file_to_del in files_to_delete:
    try:
        if os.path.exists(file_to_del):
            os.remove(file_to_del)
            print(f"✓ Deleted: {file_to_del}")
        else:
            print(f"- {file_to_del}: File not found (OK)")
    except Exception as e:
        print(f"✗ Error deleting {file_to_del}: {e}")

print("\n" + "=" * 70)
print("STEP 2: RUNNING TEST ALERTS")
print("Command: python main.py --config restock_config.yaml --test-alerts")
print("=" * 70)
print()

# Run test alerts
try:
    result = subprocess.run(
        [sys.executable, 'main.py', '--config', 'restock_config.yaml', '--test-alerts'],
        capture_output=True,
        text=True,
        timeout=30
    )
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    print(f"Return code: {result.returncode}")
except subprocess.TimeoutExpired:
    print("Command timed out after 30 seconds")
except Exception as e:
    print(f"Error running test-alerts: {e}")

print("\n" + "=" * 70)
print("STEP 3: RUNNING HELP")
print("Command: python main.py --help")
print("=" * 70)
print()

# Run help
try:
    result = subprocess.run(
        [sys.executable, 'main.py', '--help'],
        capture_output=True,
        text=True,
        timeout=30
    )
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    print(f"Return code: {result.returncode}")
except subprocess.TimeoutExpired:
    print("Command timed out after 30 seconds")
except Exception as e:
    print(f"Error running help: {e}")

print("\n" + "=" * 70)
print("CLEANUP AND TEST COMPLETE")
print("=" * 70)
