#!/usr/bin/env python3
"""
ALL-IN-ONE BOOTSTRAP & TEST SCRIPT
Cleans up old system, initializes database, and verifies new system works
"""

import os
import sys
import shutil

def section(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)

section("🚀 POKÉMON RESTOCK SYSTEM - COMPLETE BOOTSTRAP")

# ============================================================================
# PHASE 1: CLEANUP OLD SYSTEM
# ============================================================================

section("PHASE 1: Cleaning old files")

old_files = [
    "restock_watcher.py",
    "lowrisk.py",
    "python monitor_v3.py",
    "cleanup_and_test.py",
    "direct_test.py",
    "execute_test.py",
    "run_test.py",
]

deleted_count = 0
for f in old_files:
    if os.path.exists(f):
        try:
            os.remove(f)
            print(f"✓ Deleted: {f}")
            deleted_count += 1
        except Exception as e:
            print(f"✗ Error deleting {f}: {e}")

# Clean pycache
if os.path.exists("__pycache__"):
    try:
        shutil.rmtree("__pycache__")
        print(f"✓ Deleted: __pycache__")
        deleted_count += 1
    except:
        pass

print(f"\nTotal files deleted: {deleted_count}")

# ============================================================================
# PHASE 2: RESET DATABASE
# ============================================================================

section("PHASE 2: Initializing fresh database")

if os.path.exists("restock_monitor.db"):
    try:
        os.remove("restock_monitor.db")
        print("✓ Deleted old database")
    except Exception as e:
        print(f"✗ Error deleting database: {e}")
        sys.exit(1)

# Create new database
try:
    import sqlite3
    
    conn = sqlite3.connect("restock_monitor.db")
    cursor = conn.cursor()
    
    print("Creating database schema...")
    
    cursor.execute("""
        CREATE TABLE products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            url TEXT NOT NULL,
            shop TEXT NOT NULL,
            priority INTEGER DEFAULT 3,
            in_stock_keywords TEXT,
            out_of_stock_keywords TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    print("  ✓ Created products table")
    
    cursor.execute("""
        CREATE TABLE stores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            shop_name TEXT NOT NULL,
            address TEXT,
            priority INTEGER DEFAULT 3,
            product_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    """)
    print("  ✓ Created stores table")
    
    cursor.execute("""
        CREATE TABLE scan_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT,
            detected_text TEXT,
            page_title TEXT,
            content_hash TEXT,
            http_status INTEGER,
            error TEXT,
            FOREIGN KEY (product_id) REFERENCES products(id)
        )
    """)
    print("  ✓ Created scan_history table")
    
    cursor.execute("CREATE INDEX idx_scan_product_time ON scan_history(product_id, timestamp DESC)")
    cursor.execute("CREATE INDEX idx_products_shop ON products(shop)")
    cursor.execute("CREATE INDEX idx_stores_shop ON stores(shop_name)")
    print("  ✓ Created indexes")
    
    conn.commit()
    conn.close()
    print("✓ Database initialized successfully")
    
except Exception as e:
    print(f"✗ Error creating database: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# ============================================================================
# PHASE 3: VERIFY NEW SYSTEM
# ============================================================================

section("PHASE 3: Verifying new system files")

required_files = [
    "main.py",
    "config.py",
    "database.py",
    "scanner.py",
    "detector.py",
    "alerts.py",
    "routes.py",
    "restock_config.yaml",
    "requirements.txt",
]

missing = []
for f in required_files:
    if os.path.exists(f):
        print(f"✓ {f}")
    else:
        print(f"✗ {f} (MISSING!)")
        missing.append(f)

if missing:
    print(f"\n✗ ERROR: {len(missing)} required file(s) missing!")
    sys.exit(1)

# ============================================================================
# PHASE 4: TEST SYSTEM INITIALIZATION
# ============================================================================

section("PHASE 4: Testing system initialization")

try:
    print("Importing modules...")
    from config import ConfigLoader
    print("  ✓ config.py")
    
    from database import RestockDatabase
    print("  ✓ database.py")
    
    from scanner import HTTPScanner
    print("  ✓ scanner.py")
    
    from detector import StatusDetector, ChangeDetector
    print("  ✓ detector.py")
    
    from alerts import AlertRouter
    print("  ✓ alerts.py")
    
    from routes import StorePrioritizer, GoogleMapsHelper
    print("  ✓ routes.py")
    
    print("\nTesting configuration loading...")
    config = ConfigLoader("restock_config.yaml")
    print("  ✓ Config loaded")
    
    products = config.get_products()
    print(f"  ✓ {len(products)} products configured")
    
    alerts_cfg = config.get_alert_config()
    print(f"  ✓ Alert config loaded")
    
    print("\nTesting database operations...")
    db = RestockDatabase("restock_monitor.db")
    print("  ✓ Database connected")
    
    # Add test product
    test_id = db.add_product(
        name="Bootstrap Test Product",
        url="https://example.com",
        shop="Test Shop",
        priority=3
    )
    print(f"  ✓ Test product added (ID: {test_id})")
    
    # Record test scan
    scan_id = db.record_scan(
        product_id=test_id,
        status="available",
        detected_text="Test"
    )
    print(f"  ✓ Test scan recorded (ID: {scan_id})")
    
    # Retrieve test data
    retrieved = db.get_product_by_name("Bootstrap Test Product")
    if retrieved:
        print(f"  ✓ Retrieved test product from database")
    
    total_scans = db.count_scans()
    print(f"  ✓ Total scans in DB: {total_scans}")
    
except Exception as e:
    print(f"\n✗ ERROR during testing: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# ============================================================================
# SUCCESS
# ============================================================================

section("✅ BOOTSTRAP COMPLETE - SYSTEM READY!")

print("""
Your Pokémon Restock Intelligence System is ready to use!

📋 QUICK START:

1. Install dependencies (one-time):
   pip install -r requirements.txt

2. Configure Telegram alerts (optional):
   Edit restock_config.yaml and add your Telegram bot token

3. Test the system:
   python main.py --config restock_config.yaml --test-alerts

4. Run one scan:
   python main.py --config restock_config.yaml --once

5. Start continuous monitoring:
   python main.py --watch

🎯 Additional commands:
   python main.py --help          - Show all options
   python main.py --status        - Show current status
   python verify_setup.py         - Verify system health

📚 Documentation:
   START_HERE.md     - Project overview
   QUICKSTART.md     - 5-minute setup guide
   README.md         - Full documentation
   
✨ All set! Happy Pokemon hunting! 🎉
""")
