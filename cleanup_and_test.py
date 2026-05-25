#!/usr/bin/env python3
import os
import subprocess
import sys

# Change to the directory
os.chdir('c:\\Users\\yolom\\Desktop\\pokebot')

# Delete old files
files_to_delete = [
    'restock_monitor.db',
    'restock_watcher.py',
    'lowrisk.py',
    'python monitor_v3.py'
]

print("=" * 60)
print("DELETING OLD FILES")
print("=" * 60)
for file in files_to_delete:
    if os.path.exists(file):
        try:
            os.remove(file)
            print(f"✓ Deleted: {file}")
        except Exception as e:
            print(f"✗ Failed to delete {file}: {e}")
    else:
        print(f"- {file} not found (OK)")

print("\n" + "=" * 60)
print("RUNNING TEST: python main.py --config restock_config.yaml --test-alerts")
print("=" * 60)
result1 = subprocess.run([sys.executable, 'main.py', '--config', 'restock_config.yaml', '--test-alerts'], 
                         capture_output=False, text=True)

print("\n" + "=" * 60)
print("RUNNING: python main.py --help")
print("=" * 60)
result2 = subprocess.run([sys.executable, 'main.py', '--help'], 
                         capture_output=False, text=True)

print("\n" + "=" * 60)
print("COMPLETED")
print("=" * 60)
