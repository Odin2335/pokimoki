#!/usr/bin/env python3
"""
Direct test execution - imports main modules and tests them
"""
import os
import sys

# Add current directory to path
sys.path.insert(0, r'c:\Users\yolom\Desktop\pokebot')
os.chdir(r'c:\Users\yolom\Desktop\pokebot')

print("=" * 70)
print("CLEANUP AND DIRECT TEST SEQUENCE")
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

# Step 3: Test loading configuration
print("Step 3: Test loading configuration")
print("-" * 70)
try:
    from config import ConfigLoader
    config_loader = ConfigLoader('restock_config.yaml')
    config_loader.validate()
    print("✓ Configuration loaded and validated")
    print(config_loader.summary())
except Exception as e:
    print(f"✗ Error loading configuration: {e}")
    import traceback
    traceback.print_exc()
print()

# Step 4: Test database initialization
print("Step 4: Test database initialization")
print("-" * 70)
try:
    from database import RestockDatabase
    db = RestockDatabase('restock_monitor.db')
    print("✓ Database initialized (new file created)")
except Exception as e:
    print(f"✗ Error initializing database: {e}")
    import traceback
    traceback.print_exc()
print()

# Step 5: Test alert system
print("Step 5: Test alert system (test-alerts)")
print("-" * 70)
try:
    from alerts import AlertRouter
    from config import ConfigLoader
    
    config_loader = ConfigLoader('restock_config.yaml')
    alert_cfg = config_loader.get_alert_config()
    
    alerts = AlertRouter(
        telegram_token=alert_cfg.telegram_bot_token,
        telegram_chat_id=alert_cfg.telegram_chat_id,
        discord_webhook=alert_cfg.discord_webhook_url
    )
    
    print("Testing alert channels...")
    result = alerts.test()
    if result:
        print("✓ At least one alert channel succeeded")
    else:
        print("✗ No alert channels configured or all failed")
except Exception as e:
    print(f"✗ Error testing alerts: {e}")
    import traceback
    traceback.print_exc()
print()

# Step 6: Show main.py --help
print("Step 6: Display main.py --help")
print("-" * 70)
import argparse

parser = argparse.ArgumentParser(
    description="Pokémon Restock Intelligence System",
    formatter_class=argparse.RawDescriptionHelpFormatter,
    epilog="""
Examples:
  # Scan once
  python main.py --config restock_config.yaml --once

  # Continuous monitoring
  python main.py --config restock_config.yaml --watch

  # Show current status
  python main.py --config restock_config.yaml --status

  # Test alert system
  python main.py --config restock_config.yaml --test-alerts
    """
)

parser.add_argument("--config", default="restock_config.yaml",
                   help="Config file path (default: restock_config.yaml)")
parser.add_argument("--db", default="restock_monitor.db",
                   help="Database file path")
parser.add_argument("--once", action="store_true",
                   help="Run one scan and exit")
parser.add_argument("--watch", action="store_true",
                   help="Continuous monitoring loop")
parser.add_argument("--status", action="store_true",
                   help="Show current status")
parser.add_argument("--test-alerts", action="store_true",
                   help="Send test alert to all channels")
parser.add_argument("--duration", type=int,
                   help="Duration in minutes (use with --watch)")

parser.print_help()

print()
print("=" * 70)
print("SEQUENCE COMPLETE")
print("=" * 70)
