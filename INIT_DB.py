#!/usr/bin/env python3
"""
Initialize Fresh Database - Creates clean schema for new system
"""

import sqlite3
import os

DB_FILE = "restock_monitor.db"

# Remove old database
if os.path.exists(DB_FILE):
    print(f"Removing old database: {DB_FILE}")
    os.remove(DB_FILE)

print("Creating fresh database...")

# Create new connection
conn = sqlite3.connect(DB_FILE)
cursor = conn.cursor()

# Products table
print("  Creating products table...")
cursor.execute("""
    CREATE TABLE IF NOT EXISTS products (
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

# Stores table
print("  Creating stores table...")
cursor.execute("""
    CREATE TABLE IF NOT EXISTS stores (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        shop_name TEXT NOT NULL,
        address TEXT,
        priority INTEGER DEFAULT 3,
        product_id INTEGER,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (product_id) REFERENCES products(id)
    )
""")

# Scan history table
print("  Creating scan_history table...")
cursor.execute("""
    CREATE TABLE IF NOT EXISTS scan_history (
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

# Indexes
print("  Creating indexes...")
cursor.execute("CREATE INDEX idx_scan_product_time ON scan_history(product_id, timestamp DESC)")
cursor.execute("CREATE INDEX idx_products_shop ON products(shop)")
cursor.execute("CREATE INDEX idx_stores_shop ON stores(shop_name)")

conn.commit()
conn.close()

print(f"\n✅ Fresh database created: {DB_FILE}")
print("\nDatabase is ready for use!")
