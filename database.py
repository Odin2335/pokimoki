#!/usr/bin/env python3
"""
Database module for Pokémon restock monitoring system.
Handles SQLite operations: schema creation, inserts, queries, history tracking.
"""

import sqlite3
import os
from datetime import datetime
from contextlib import contextmanager
from typing import Optional, Dict, List, Tuple, Any


class RestockDatabase:
    """SQLite database for restock monitoring history and configuration."""
    
    def __init__(self, db_path: str = "restock_monitor.db"):
        self.db_path = db_path
        self.init_schema()
    
    @contextmanager
    def _get_connection(self):
        """Context manager for database connections with proper cleanup."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()
    
    def init_schema(self):
        """Initialize database schema if not exists."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Products table: store monitored products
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
            
            # Store info table: physical store locations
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
            
            # Scan history table: all scan results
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
            
            # Create indexes for fast queries (safely)
            try:
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_scan_product_time ON scan_history(product_id, timestamp DESC)")
            except:
                pass
            try:
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_scan_shop ON scan_history(timestamp DESC)")
            except:
                pass
            try:
                cursor.execute("CREATE INDEX IF NOT EXISTS idx_products_shop ON products(shop)")
            except:
                pass
            
            conn.commit()

        # Run migrations for existing databases
        self._migrate()
    
    def _migrate(self):
        """Add columns to existing databases without losing data."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            # Check existing columns in scan_history
            cursor.execute("PRAGMA table_info(scan_history)")
            columns = {row['name'] for row in cursor.fetchall()}

            # Quality control columns
            if 'price' not in columns:
                cursor.execute("ALTER TABLE scan_history ADD COLUMN price REAL")
            if 'render_mode' not in columns:
                cursor.execute("ALTER TABLE scan_history ADD COLUMN render_mode TEXT")
            if 'confidence_score' not in columns:
                cursor.execute("ALTER TABLE scan_history ADD COLUMN confidence_score INTEGER DEFAULT 50")
            if 'product_type' not in columns:
                cursor.execute("ALTER TABLE scan_history ADD COLUMN product_type TEXT DEFAULT 'Unbekannt'")
            if 'alert_sent' not in columns:
                cursor.execute("ALTER TABLE scan_history ADD COLUMN alert_sent INTEGER DEFAULT 0")
            if 'quality_reason' not in columns:
                cursor.execute("ALTER TABLE scan_history ADD COLUMN quality_reason TEXT")
            
            # URL health check table
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS url_health (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_id INTEGER NOT NULL,
                    shop TEXT NOT NULL,
                    url TEXT NOT NULL,
                    last_check TIMESTAMP,
                    http_status INTEGER,
                    problem_type TEXT,
                    is_working INTEGER DEFAULT 1,
                    consecutive_failures INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (product_id) REFERENCES products(id)
                )
            """)
            
            conn.commit()

    def add_product(self, name: str, url: str, shop: str, priority: int = 3,
                   in_stock_keywords: Optional[List[str]] = None,
                   out_of_stock_keywords: Optional[List[str]] = None) -> int:
        """Add a product to monitor. Returns product_id."""
        in_stock_kw = "|".join(in_stock_keywords) if in_stock_keywords else ""
        out_stock_kw = "|".join(out_of_stock_keywords) if out_of_stock_keywords else ""
        
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO products (name, url, shop, priority, in_stock_keywords, out_of_stock_keywords)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (name, url, shop, priority, in_stock_kw, out_stock_kw))
            return cursor.lastrowid
    
    def add_store(self, shop_name: str, address: Optional[str] = None,
                 priority: int = 3, product_id: Optional[int] = None) -> int:
        """Add a physical store location. Returns store_id."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO stores (shop_name, address, priority, product_id)
                VALUES (?, ?, ?, ?)
            """, (shop_name, address, priority, product_id))
            return cursor.lastrowid
    
    def record_scan(self, product_id: int, status: Optional[str],
                   detected_text: Optional[str] = None,
                   page_title: Optional[str] = None,
                   content_hash: Optional[str] = None,
                   http_status: Optional[int] = None,
                   error: Optional[str] = None,
                   price: Optional[float] = None,
                   render_mode: Optional[str] = None,
                   confidence_score: Optional[int] = None,
                   product_type: Optional[str] = None,
                   alert_sent: int = 0,
                   quality_reason: Optional[str] = None) -> int:
        """Record a scan result with quality metrics. Returns scan_id."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO scan_history 
                (product_id, status, detected_text, page_title, content_hash, http_status, error, price, render_mode, 
                 confidence_score, product_type, alert_sent, quality_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (product_id, status, detected_text, page_title, content_hash, http_status, error, price, render_mode,
                  confidence_score or 50, product_type or "Unbekannt", alert_sent, quality_reason))
            return cursor.lastrowid
    
    def get_last_scan(self, product_id: int) -> Optional[Dict[str, Any]]:
        """Get the most recent scan for a product."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM scan_history
                WHERE product_id = ?
                ORDER BY timestamp DESC
                LIMIT 1
            """, (product_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def get_scan_history(self, product_id: int, limit: int = 100) -> List[Dict[str, Any]]:
        """Get scan history for a product."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM scan_history
                WHERE product_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (product_id, limit))
            return [dict(row) for row in cursor.fetchall()]
    
    def get_all_products(self) -> List[Dict[str, Any]]:
        """Get all monitored products."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM products ORDER BY shop, name")
            return [dict(row) for row in cursor.fetchall()]
    
    def get_product_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Get product by name."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM products WHERE name = ?", (name,))
            row = cursor.fetchone()
            return dict(row) if row else None
    
    def get_all_stores(self) -> List[Dict[str, Any]]:
        """Get all configured stores."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM stores ORDER BY shop_name, priority")
            return [dict(row) for row in cursor.fetchall()]
    
    def get_recent_scans(self, hours: int = 24) -> List[Dict[str, Any]]:
        """Get all scans from the last N hours."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT sh.*, p.name, p.shop FROM scan_history sh
                JOIN products p ON sh.product_id = p.id
                WHERE sh.timestamp > datetime('now', '-' || ? || ' hours')
                ORDER BY sh.timestamp DESC
            """, (hours,))
            return [dict(row) for row in cursor.fetchall()]
    
    def get_status_changes(self, product_id: int, hours: int = 24) -> List[Dict[str, Any]]:
        """Get status changes for a product in the last N hours."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM scan_history
                WHERE product_id = ?
                  AND timestamp > datetime('now', '-' || ? || ' hours')
                ORDER BY timestamp DESC
            """, (product_id, hours))
            return [dict(row) for row in cursor.fetchall()]
    
    def delete_old_scans(self, days: int = 90):
        """Delete scans older than N days (cleanup)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                DELETE FROM scan_history
                WHERE timestamp < datetime('now', '-' || ? || ' days')
            """, (days,))
            deleted = cursor.rowcount
            conn.commit()
            return deleted
    
    def count_scans(self) -> int:
        """Total number of recorded scans."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as count FROM scan_history")
            return cursor.fetchone()["count"]

    def get_price_history(self, product_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        """Get price history for a product (only scans where price was detected)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT timestamp, price, status FROM scan_history
                WHERE product_id = ? AND price IS NOT NULL
                ORDER BY timestamp DESC
                LIMIT ?
            """, (product_id, limit))
            return [dict(row) for row in cursor.fetchall()]

    def get_scan_stats(self) -> Dict[str, Any]:
        """Get overall scan statistics."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    COUNT(*) as total_scans,
                    COUNT(DISTINCT product_id) as products_scanned,
                    SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) as available_count,
                    SUM(CASE WHEN error IS NOT NULL THEN 1 ELSE 0 END) as error_count,
                    MIN(timestamp) as first_scan,
                    MAX(timestamp) as last_scan
                FROM scan_history
            """)
            row = cursor.fetchone()
            return dict(row) if row else {}

    # ========================================================================
    # URL Health Check Methods
    # ========================================================================
    def update_url_health(self, product_id: int, shop: str, url: str,
                          http_status: Optional[int], problem_type: Optional[str],
                          is_working: int = 1) -> int:
        """Update or insert URL health status. Returns health_id."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Check if exists
            cursor.execute("SELECT id FROM url_health WHERE product_id = ? AND url = ?", (product_id, url))
            existing = cursor.fetchone()
            
            if existing:
                # Update
                if problem_type:
                    cursor.execute("""
                        UPDATE url_health 
                        SET last_check = CURRENT_TIMESTAMP,
                            http_status = ?,
                            problem_type = ?,
                            is_working = ?,
                            consecutive_failures = CASE WHEN ? = 0 THEN consecutive_failures + 1 ELSE 0 END
                        WHERE product_id = ? AND url = ?
                    """, (http_status, problem_type, is_working, is_working, product_id, url))
                else:
                    cursor.execute("""
                        UPDATE url_health 
                        SET last_check = CURRENT_TIMESTAMP,
                            http_status = ?,
                            is_working = ?,
                            consecutive_failures = 0
                        WHERE product_id = ? AND url = ?
                    """, (http_status, is_working, product_id, url))
                return existing['id']
            else:
                # Insert
                cursor.execute("""
                    INSERT INTO url_health (product_id, shop, url, last_check, http_status, problem_type, is_working)
                    VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?, ?)
                """, (product_id, shop, url, http_status, problem_type, is_working))
                return cursor.lastrowid

    def get_url_health(self, product_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Get URL health status. If product_id is None, get all."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if product_id:
                cursor.execute("""
                    SELECT * FROM url_health WHERE product_id = ? ORDER BY is_working DESC, last_check DESC
                """, (product_id,))
            else:
                cursor.execute("SELECT * FROM url_health ORDER BY is_working DESC, last_check DESC")
            return [dict(row) for row in cursor.fetchall()]

    def get_problematic_urls(self) -> List[Dict[str, Any]]:
        """Get URLs with problems (not working or repeated failures)."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
                SELECT * FROM url_health 
                WHERE is_working = 0 OR consecutive_failures >= 3
                ORDER BY consecutive_failures DESC, last_check DESC
            """)
            return [dict(row) for row in cursor.fetchall()]
