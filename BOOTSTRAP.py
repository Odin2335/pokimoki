#!/usr/bin/env python3
"""
Clean Bootstrap Script - Removes old system, tests new system
"""

import os
import shutil
import sys

print("=" * 70)
print("POKÉMON RESTOCK SYSTEM - CLEAN BOOTSTRAP")
print("=" * 70)

# Files to delete (old system)
old_files = [
    "restock_monitor.db",
    "restock_watcher.py",
    "lowrisk.py",
    "python monitor_v3.py",
    "cleanup_and_test.py",
    "direct_test.py",
    "execute_test.py",
    "run_test.py",
]

print("\n🧹 Deleting old files...")
for f in old_files:
    try:
        if os.path.exists(f):
            os.remove(f)
            print(f"  ✓ Deleted: {f}")
        else:
            print(f"  - Not found: {f}")
    except Exception as e:
        print(f"  ✗ Error deleting {f}: {e}")

# Clean pycache
print("\n🧹 Cleaning Python cache...")
if os.path.exists("__pycache__"):
    try:
        shutil.rmtree("__pycache__")
        print("  ✓ Deleted: __pycache__")
    except Exception as e:
        print(f"  ✗ Error: {e}")

print("\n" + "=" * 70)
print("✅ CLEANUP COMPLETE")
print("=" * 70)

print("\n📋 NEW SYSTEM FILES (Ready to use):")
new_files = [
    "main.py",
    "config.py",
    "database.py",
    "scanner.py",
    "detector.py",
    "alerts.py",
    "routes.py",
    "verify_setup.py",
    "restock_config.yaml",
    "requirements.txt",
    "README.md",
    "QUICKSTART.md",
    "START_HERE.md",
]

for f in new_files:
    if os.path.exists(f):
        print(f"  ✓ {f}")
    else:
        print(f"  ✗ {f} (MISSING!)")

print("\n" + "=" * 70)
print("🚀 NEXT STEPS:")
print("=" * 70)
print("\n1. Install dependencies:")
print("   pip install -r requirements.txt")
print("\n2. Test the system:")
print("   python main.py --config restock_config.yaml --test-alerts")
print("\n3. Run one scan:")
print("   python main.py --config restock_config.yaml --once")
print("\n4. Start monitoring:")
print("   python main.py --watch")
print("\n" + "=" * 70)
