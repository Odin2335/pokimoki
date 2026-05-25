#!/usr/bin/env python3
"""
Setup Verification Script
Checks if Pokémon Restock Intelligence System is ready to run.
"""

import sys
import os
import importlib

print("\n" + "=" * 70)
print("POKÉMON RESTOCK INTELLIGENCE SYSTEM - SETUP VERIFICATION")
print("=" * 70 + "\n")

checks_passed = 0
checks_total = 0

def check(name, condition, hint=""):
    global checks_passed, checks_total
    checks_total += 1
    status = "✓" if condition else "✗"
    print(f"{status} {name}")
    if condition:
        checks_passed += 1
    elif hint:
        print(f"  → {hint}")

# 1. Check Python version
check(
    "Python 3.8+",
    sys.version_info >= (3, 8),
    f"Current: Python {sys.version_info.major}.{sys.version_info.minor}"
)

# 2. Check required files
required_files = [
    "main.py",
    "config.py",
    "database.py",
    "scanner.py",
    "detector.py",
    "alerts.py",
    "routes.py",
    "requirements.txt",
    "restock_config.yaml",
]

for f in required_files:
    check(f"File: {f}", os.path.exists(f), f"Missing {f} in current directory")

# 3. Check dependencies
packages = [
    ("requests", "Needed for HTTP requests"),
    ("bs4", "BeautifulSoup4 - needed for HTML parsing"),
    ("yaml", "PyYAML - needed for config parsing"),
    ("sqlite3", "SQLite3 - for database (builtin)"),
]

print("\nDependencies:")
for pkg, desc in packages:
    try:
        importlib.import_module(pkg)
        check(f"  {pkg}", True)
    except ImportError:
        check(f"  {pkg}", False, f"Run: pip install -r requirements.txt")

# 4. Check imports
print("\nInternal modules:")
modules = ["config", "database", "scanner", "detector", "alerts", "routes"]
for mod in modules:
    try:
        importlib.import_module(mod)
        check(f"  {mod}.py", True)
    except Exception as e:
        check(f"  {mod}.py", False, f"Error: {e}")

# 5. Check config file
print("\nConfiguration:")
try:
    from config import ConfigLoader
    loader = ConfigLoader("restock_config.yaml")
    products = loader.get_products()
    check(f"  Config file loads", len(products) >= 1, 
          f"Found {len(products)} products (need at least 1)")
    
    alerts = loader.get_alert_config()
    has_alerts = alerts.telegram_bot_token or alerts.discord_webhook_url
    if has_alerts:
        check("  Alert channels", True, "Telegram or Discord configured")
    else:
        check("  Alert channels", False, 
              "Add telegram_bot_token or discord_webhook_url to restock_config.yaml")
except Exception as e:
    check("  Config file loads", False, f"Error: {e}")

# 6. Check database
print("\nDatabase:")
try:
    from database import RestockDatabase
    db = RestockDatabase("restock_monitor.db")
    count = db.count_scans()
    check(f"  Database OK", True, f"{count} scans recorded")
except Exception as e:
    check("  Database OK", False, f"Error: {e}")

# 7. Summary
print("\n" + "=" * 70)
print(f"RESULT: {checks_passed}/{checks_total} checks passed")
print("=" * 70)

if checks_passed == checks_total:
    print("\n✓ System is ready to run!")
    print("\nNext steps:")
    print("  1. Configure Telegram alerts (optional but recommended)")
    print("  2. Add product URLs to restock_config.yaml")
    print("  3. Run: python main.py --config restock_config.yaml --once")
    print("  4. Start monitoring: python main.py --watch\n")
    sys.exit(0)
else:
    print(f"\n✗ {checks_total - checks_passed} check(s) failed")
    print("Please fix the issues above before running the system.\n")
    sys.exit(1)
