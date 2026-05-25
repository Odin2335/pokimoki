#!/usr/bin/env python3
"""
Quick Database Test - Verifies new database initializes correctly
"""

import os
import sys

# Delete old database if exists
if os.path.exists("restock_monitor.db"):
    print("Deleting old database...")
    os.remove("restock_monitor.db")
    print("✓ Old database deleted")

print("\n" + "=" * 70)
print("DATABASE INITIALIZATION TEST")
print("=" * 70 + "\n")

try:
    from database import RestockDatabase
    print("✓ Database module imported")
    
    # Create new database
    db = RestockDatabase("restock_monitor.db")
    print("✓ Database initialized (new)")
    
    # Add a test product
    product_id = db.add_product(
        name="Test Product",
        url="https://example.com",
        shop="Test Shop",
        priority=3,
        in_stock_keywords=["available"],
        out_of_stock_keywords=["sold out"]
    )
    print(f"✓ Product added (ID: {product_id})")
    
    # Record a scan
    scan_id = db.record_scan(
        product_id=product_id,
        status="available",
        detected_text="Example text",
        page_title="Example Page",
        content_hash="abc123"
    )
    print(f"✓ Scan recorded (ID: {scan_id})")
    
    # Get products
    products = db.get_all_products()
    print(f"✓ Retrieved {len(products)} product(s)")
    
    # Get scans
    scans = db.get_scan_history(product_id)
    print(f"✓ Retrieved {len(scans)} scan(s)")
    
    print("\n" + "=" * 70)
    print("✅ DATABASE TEST PASSED")
    print("=" * 70)
    sys.exit(0)

except Exception as e:
    print(f"\n❌ ERROR: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
