#!/usr/bin/env python3
"""
Pokémon Restock Intelligence System - Main Orchestrator

A legal monitoring system that helps find Pokémon products at retail price
by scanning public store pages, detecting stock changes, and sending alerts.

NO checkout automation, NO CAPTCHA bypass, NO unethical practices.
"""

import sys
import argparse
import logging
import logging.handlers
import time
import os
import random
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional, Dict, List

from config import ConfigLoader
from database import RestockDatabase
from scanner import HTTPScanner, BlockDetected, ProxyRotator
from detector import StatusDetector, ChangeDetector, find_lowest_price, extract_stock_quantity
from alerts import AlertRouter
from routes import StorePrioritizer, GoogleMapsHelper
from telegram_bot import TelegramBotHandler
from quality import HitValidator, ProductTypeDetector, validate_hit
import requests

# Configure logging — console + rotating file
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-8s │ %(levelname)-7s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(
            "pokebot.log", maxBytes=5_000_000, backupCount=3, encoding="utf-8"
        ),
    ]
)

logger = logging.getLogger("main")


class RestockMonitor:
    """Main monitoring orchestrator with smart scanning."""
    
    def __init__(self, config_file: str, db_file: str = "restock_monitor.db"):
        """Initialize monitor with config file."""
        logger.info("=" * 70)
        logger.info("POKÉMON RESTOCK INTELLIGENCE SYSTEM")
        logger.info("=" * 70)
        
        # Store config file path for hot-reload
        self._config_file = config_file
        self._config_mtime = os.path.getmtime(config_file)

        # Load configuration
        self.config_loader = ConfigLoader(config_file)
        self.config_loader.validate()
        
        # Initialize components
        self.db = RestockDatabase(db_file)
        self.scan_config = self.config_loader.get_scan_config()

        # Build proxy rotator
        proxy_cfg = self.scan_config.proxy
        self.proxy_rotator = ProxyRotator(
            proxies=proxy_cfg.proxies,
            strategy=proxy_cfg.rotate_strategy,
        ) if proxy_cfg.enabled else ProxyRotator()

        # Proxy health-check on startup
        if self.proxy_rotator.enabled and proxy_cfg.health_check:
            logger.info("🔍 Running proxy health-check...")
            self.proxy_rotator.health_check()

        if self.proxy_rotator.enabled:
            logger.info(f"🔀 Proxy rotation: {self.proxy_rotator.summary()}")

        # Build HTTP scanner
        self.http_scanner = HTTPScanner(
            timeout=self.scan_config.timeout_seconds,
            min_delay=self.scan_config.min_delay_seconds,
            max_delay=self.scan_config.max_delay_seconds,
            max_retries=self.scan_config.max_retries,
            proxy_rotator=self.proxy_rotator,
        )

        # Build smart scanner (HTTP + optional Playwright)
        self._init_smart_scanner()
        
        alert_cfg = self.config_loader.get_alert_config()
        self.alerts = AlertRouter(
            telegram_token=alert_cfg.telegram_bot_token,
            telegram_chat_id=alert_cfg.telegram_chat_id,
            discord_webhook=alert_cfg.discord_webhook_url
        )

        # Initialize Telegram bot command handler
        self.bot = None
        if alert_cfg.telegram_bot_token and alert_cfg.telegram_chat_id:
            self.bot = TelegramBotHandler(alert_cfg.telegram_bot_token, alert_cfg.telegram_chat_id)
            self.bot.set_monitor(self)
        
        self.blocked_shops: Dict[str, float] = {}  # shop_name -> unblock_timestamp
        self.scan_count = 0
        self._last_shop_scan: Dict[str, float] = {}  # shop_name -> last scan timestamp
        self._last_heartbeat = 0.0
        self._last_daily_digest = time.time()
        self._stop_requested = False
        self._content_hashes: Dict[str, str] = {}  # product_name -> last content hash
        self._pw_scan_count = 0  # track Playwright scans for periodic restart
        self._error_count = 0
        self._block_count = 0
        self._confirm_counts: Dict[str, int] = {}  # product_name -> consecutive "available" count
        self._last_db_cleanup = time.time()
        self._manual_scan_requested: Optional[str] = None  # None=no request, ""=all, "shop"=filter
        self._last_scan_results: List[Dict] = []  # results from last scan_once()
        
        # Print configuration summary
        logger.info(self.config_loader.summary())

    def _init_smart_scanner(self):
        """Initialize SmartScanner with Playwright if available."""
        try:
            from scanner_js import PlaywrightScanner, SmartScanner, is_playwright_available
            if is_playwright_available():
                js_scanner = PlaywrightScanner(
                    headless=True,
                    timeout_ms=self.scan_config.timeout_seconds * 1000,
                    min_delay=self.scan_config.min_delay_seconds,
                    max_delay=self.scan_config.max_delay_seconds,
                    proxy_rotator=self.proxy_rotator,
                )
                self.scanner = SmartScanner(self.http_scanner, js_scanner)
                logger.info("✓ SmartScanner initialized (HTTP + Playwright)")
            else:
                self.scanner = None  # Will use http_scanner directly
                logger.warning("⚠ Playwright not available - JS-heavy shops will return incomplete data")
        except ImportError:
            self.scanner = None
            logger.warning("⚠ scanner_js not found - using HTTP-only scanning")
    
    def _get_scan_interval(self, product) -> int:
        """Get the scan interval for a product based on priority, shop config, and time window."""
        # Per-product override
        if product.scan_interval_override:
            return product.scan_interval_override

        # Per-shop override from config
        shop_intervals = self.scan_config.shop_intervals
        if product.shop in shop_intervals:
            return shop_intervals[product.shop]

        # Smart time-window scheduling
        schedule = self.scan_config.schedule
        if schedule.enabled:
            hour = datetime.now().hour
            # Fast window (e.g. 6-10 = restock hours)
            if schedule.fast_start_hour <= hour < schedule.fast_end_hour:
                return schedule.fast_interval_seconds
            # Night mode
            if hour >= schedule.night_start_hour or hour < schedule.night_end_hour:
                return schedule.night_interval_seconds
            # Normal hours
            return schedule.normal_interval_seconds

        # High-priority products scan faster
        if product.priority <= 2:
            return self.scan_config.high_priority_interval_seconds

        return self.scan_config.scan_interval_seconds

    def _should_scan_now(self, product) -> bool:
        """Check if enough time has passed since last scan of this shop/product."""
        last_scan_time = self._last_shop_scan.get(product.shop, 0)
        interval = self._get_scan_interval(product)
        return (time.time() - last_scan_time) >= interval
    
    def _scan_product(self, product_idx: int, product, force_http: bool = False) -> Dict:
        """Scan a single product and return result."""
        render_mode = "http"
        try:
            logger.info(f"[{product_idx}] Scanning: {product.shop}/{product.name}")
            
            # Decide scanner: smart (with JS fallback) or HTTP-only
            if not force_http and self.scanner:
                status_code, html = self.scanner.fetch(product.url, shop=product.shop)
                # Detect which mode was actually used
                from scanner_js import PlaywrightScanner
                if PlaywrightScanner.needs_js(product.url, product.shop):
                    render_mode = "playwright"
            else:
                status_code, html = self.http_scanner.fetch(product.url)
            
            # Extract content
            text = self.http_scanner.extract_text(html)
            title = self.http_scanner.get_page_title(html)
            content_hash = self.http_scanner.hash_content(text)
            
            # Detect status
            detector = StatusDetector(
                in_stock_keywords=product.in_stock_terms,
                out_of_stock_keywords=product.out_of_stock_terms
            )
            status, detected_text = detector.detect(text, title or "")

            # Extract price
            price = find_lowest_price(text)
            if price:
                logger.info(f"[{product_idx}] Price detected: {price:.2f}€")

            # Extract stock quantity
            quantity = extract_stock_quantity(text)
            if quantity:
                logger.info(f"[{product_idx}] Stock quantity: {quantity}")

            # Add-to-Cart button check (only when status is available, via Playwright)
            cart_status = None
            if status.value == "available" and self.scanner and hasattr(self.scanner, 'js') and self.scanner.js:
                try:
                    cart_status = self.scanner.js.check_add_to_cart(product.url)
                    if cart_status["found"]:
                        logger.info(f"[{product_idx}] 🛒 Cart button: {'✅ ENABLED' if cart_status['enabled'] else '❌ DISABLED'} - '{cart_status['text']}'")
                except Exception as e:
                    logger.debug(f"Cart check skipped: {e}")
            
            self._last_shop_scan[product.shop] = time.time()

            return {
                "idx": product_idx,
                "product": product,
                "status": status.value,
                "detected_text": detected_text,
                "page_title": title,
                "content_hash": content_hash,
                "http_status": status_code,
                "price": price,
                "quantity": quantity,
                "cart_status": cart_status,
                "render_mode": render_mode,
                "error": None,
                "screenshot": None
            }
        
        except BlockDetected as e:
            logger.error(f"[{product_idx}] BLOCKED: {e}")
            self.blocked_shops[product.shop] = time.time() + self.scan_config.block_pause_seconds
            logger.warning(f"⏸️  {product.shop} blocked - pausing for {self.scan_config.block_pause_seconds}s")
            return {
                "idx": product_idx,
                "product": product,
                "status": None,
                "detected_text": None,
                "page_title": None,
                "content_hash": None,
                "http_status": None,
                "price": None,
                "quantity": None,
                "cart_status": None,
                "render_mode": render_mode,
                "error": str(e),
                "screenshot": None
            }
        
        except Exception as e:
            logger.error(f"[{product_idx}] Error: {e}")
            return {
                "idx": product_idx,
                "product": product,
                "status": None,
                "detected_text": None,
                "page_title": None,
                "content_hash": None,
                "http_status": None,
                "price": None,
                "quantity": None,
                "cart_status": None,
                "render_mode": render_mode,
                "error": str(e),
                "screenshot": None
            }
    
    def _process_scan_result(self, result: Dict):
        """Process scan result, detect changes, send alerts."""
        product = result["product"]
        
        # Get or create product in database
        db_product = self.db.get_product_by_name(product.name)
        if not db_product:
            product_id = self.db.add_product(
                name=product.name,
                url=product.url,
                shop=product.shop,
                priority=product.priority,
                in_stock_keywords=product.in_stock_terms,
                out_of_stock_keywords=product.out_of_stock_terms
            )
        else:
            product_id = db_product["id"]

        # Track errors/blocks
        if result["error"]:
            self._error_count += 1
            if "block" in str(result["error"]).lower():
                self._block_count += 1
        
        # ========================================================================
        # CRITICAL: Get previous scan BEFORE recording new scan!
        # This ensures prev_status is the actual previous status, not the new one
        # ========================================================================
        last_scan = self.db.get_last_scan(product_id)
        prev_status = last_scan["status"] if last_scan else None
        curr_status = result["status"]
        
        # ========================================================================
        # QUALITY CONTROL: Validate the hit before recording
        # ========================================================================
        confidence_score = 50
        product_type = "Unbekannt"
        quality_reason = ""
        alert_will_be_sent = False
        
        if curr_status == "available":
            # Run quality validation
            quality_result = validate_hit(
                title=result.get("page_title", ""),
                content=result.get("detected_text", ""),
                price=result.get("price"),
                detected_status=curr_status,
                cart_button=bool(result.get("cart_status", {}).get("enabled")),
                shop=product.shop,
                min_confidence=70  # Minimum for alerts
            )
            
            confidence_score = quality_result["confidence"]
            product_type = quality_result["product_type"]
            quality_reason = "; ".join(quality_result["reasons"]) if quality_result["reasons"] else ""
            
            logger.info(f"🎯 Quality Score: {confidence_score}/100 | Type: {product_type}")
            if quality_result["warnings"]:
                logger.warning(f"⚠️  Warnings: {quality_result['warnings']}")
        
        # Now record the new scan with quality metrics
        self.db.record_scan(
            product_id=product_id,
            status=result["status"],
            detected_text=result["detected_text"],
            page_title=result["page_title"],
            content_hash=result["content_hash"],
            http_status=result["http_status"],
            error=result["error"],
            price=result.get("price"),
            render_mode=result.get("render_mode"),
            confidence_score=confidence_score,
            product_type=product_type,
            quality_reason=quality_reason,
        )
        
        # Content-change detection (hash-based, like lowrisk.py)
        content_changed = False
        if result["content_hash"]:
            old_hash = self._content_hashes.get(product.name)
            if old_hash and old_hash != result["content_hash"]:
                content_changed = True
                logger.info(f"📝 Content changed: {product.shop}/{product.name}")
            self._content_hashes[product.name] = result["content_hash"]
        
        change_detector = ChangeDetector(
            alert_on_unknown=self.scan_config.alert_on_unknown_change
        )
        
        # Basis für Alert-Logik: echte Statusänderung + gute Quality
        should_alert = change_detector.should_alert(prev_status, curr_status)
        
        # Quality-gate: nur wenn Confidence hoch genug
        if should_alert and curr_status == "available" and confidence_score < 70:
            logger.info(f"❌ Confidence {confidence_score}/100 too low (need 70+) → suppressing alert")
            should_alert = False
        
        # Also alert if content changed AND status is available AND good quality
        if content_changed and curr_status == "available" and confidence_score >= 70 and not should_alert:
            logger.info(f"🔄 Content change + available + good quality → alerting: {product.name}")
            should_alert = True

        # Double-confirm: require N consecutive "available" before alerting
        confirm_needed = self.scan_config.confirm_scans
        if should_alert and curr_status == "available" and confidence_score >= 70 and confirm_needed > 1:
            self._confirm_counts[product.name] = self._confirm_counts.get(product.name, 0) + 1
            count = self._confirm_counts[product.name]
            if count < confirm_needed:
                logger.info(f"⏳ Confirm {count}/{confirm_needed}: {product.name} (waiting for confirmation)")
                should_alert = False
            else:
                logger.info(f"✅ Confirmed {count}/{confirm_needed}: {product.name} → sending alert")
                self._confirm_counts[product.name] = 0
        elif curr_status != "available":
            # Reset confirm counter if not available
            self._confirm_counts.pop(product.name, None)

        if should_alert:
            logger.info(f"🚨 ALERT: {product.shop}/{product.name} - {curr_status} (Confidence: {confidence_score})")

            # Price threshold check: suppress alert if price exceeds max_price
            price = result.get("price")
            if curr_status == "available" and product.max_price and price:
                if price > product.max_price:
                    logger.info(f"💰 Price {price:.2f}€ exceeds threshold {product.max_price:.2f}€ → skipping alert")
                    return
            
            # Take screenshot if Playwright is available and product is "available"
            screenshot_path = None
            if curr_status == "available":
                screenshot_path = self._take_screenshot(product)

            maps_url = None
            if product.address:
                maps_url = GoogleMapsHelper.simple_search(product.shop, product.name)

            quantity = result.get("quantity")
            cart = result.get("cart_status")

            # Build detected text with cart info
            alert_text = result["detected_text"] or ""
            if cart and cart.get("found"):
                cart_info = "🛒 Warenkorb: " + ("✅ KAUFBAR" if cart["enabled"] else "❌ Button deaktiviert")
                alert_text = f"{cart_info}\n{alert_text}" if alert_text else cart_info

            self.alerts.send_alert(
                product_name=product.name,
                shop=product.shop,
                status=curr_status or "unknown",
                detected_text=alert_text,
                url=product.url,
                address=product.address,
                maps_url=maps_url,
                price=price,
                quantity=quantity,
                priority=product.priority,
            )

            # Send screenshot as follow-up photo (Telegram + Discord)
            if screenshot_path:
                caption = f"📸 Screenshot: {product.shop} / {product.name}"
                if self.alerts.telegram:
                    self.alerts.telegram.send_photo(screenshot_path, caption)
                if self.alerts.discord:
                    self.alerts.discord.send_photo(screenshot_path, caption)
                try:
                    os.remove(screenshot_path)
                except OSError:
                    pass
    
    def _take_screenshot(self, product) -> Optional[str]:
        """Take a screenshot of a product page using Playwright. Returns file path or None."""
        if not self.scanner or not hasattr(self.scanner, 'js') or not self.scanner.js:
            return None
        try:
            from scanner_js import PlaywrightScanner
            pw = self.scanner.js
            pw._ensure_browser()
            context = pw._browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
                viewport={"width": 1920, "height": 1080},
                locale="de-DE",
            )
            page = context.new_page()
            page.goto(product.url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(3000)
            
            screenshot_path = f"screenshot_{product.shop}_{int(time.time())}.png"
            page.screenshot(path=screenshot_path, full_page=False)
            context.close()
            logger.info(f"📸 Screenshot saved: {screenshot_path}")
            return screenshot_path
        except Exception as e:
            logger.warning(f"Screenshot failed: {e}")
            return None

    def _hot_reload_config(self):
        """Check if config file was modified and reload if needed."""
        try:
            current_mtime = os.path.getmtime(self._config_file)
            if current_mtime > self._config_mtime:
                logger.info("🔄 Config file changed, reloading...")
                self.config_loader = ConfigLoader(self._config_file)
                self.scan_config = self.config_loader.get_scan_config()
                self._config_mtime = current_mtime
                logger.info("✓ Config reloaded successfully")
        except Exception as e:
            logger.warning(f"Config reload failed: {e}")

    def _db_cleanup(self):
        """Auto-delete old scan records (runs once per 24h)."""
        days = self.scan_config.db_cleanup_days
        if days <= 0:
            return
        if time.time() - self._last_db_cleanup < 86400:
            return
        try:
            deleted = self.db.delete_old_scans(days=days)
            if deleted:
                logger.info(f"🗑️ DB cleanup: removed {deleted} scans older than {days} days")
            self._last_db_cleanup = time.time()
        except Exception as e:
            logger.warning(f"DB cleanup failed: {e}")

    def scan_once(self, shop_filter: Optional[str] = None):
        """Perform one complete scan of all products (respecting per-shop intervals).
        shop_filter: if set, only scan products whose shop name contains this string.
        """
        logger.info(f"📡 Starting scan #{self.scan_count + 1}...")
        products = self.config_loader.get_products()

        # Apply shop filter if specified
        if shop_filter:
            products = [p for p in products if shop_filter.lower() in p.shop.lower()]
        
        # Filter out shops that are currently blocked
        now = time.time()
        active_products = []
        for p in products:
            if p.shop in self.blocked_shops:
                if now < self.blocked_shops[p.shop]:
                    remaining = int(self.blocked_shops[p.shop] - now)
                    logger.debug(f"⏸️  Skipping {p.shop} (blocked, {remaining}s remaining)")
                    continue
                else:
                    del self.blocked_shops[p.shop]
                    logger.info(f"✓ {p.shop} block expired, resuming scans")
            
            # Check per-shop interval
            if not self._should_scan_now(p):
                logger.debug(f"⏭  Skipping {p.shop}/{p.name} (interval not reached)")
                continue

            active_products.append(p)
        
        if not active_products:
            logger.warning("All shops are currently blocked. Waiting...")
            return False
        
        # Sort by priority (P1 first) so high-value targets are scanned first
        active_products.sort(key=lambda p: p.priority)
        
        # Split products: HTTP-only can run in parallel, Playwright must be sequential
        http_products = []
        js_products = []
        for idx, p in enumerate(active_products, 1):
            needs_js = False
            if self.scanner and hasattr(self.scanner, 'js') and self.scanner.js:
                from scanner_js import PlaywrightScanner
                if PlaywrightScanner.needs_js(p.url, p.shop) or p.render_mode == "js":
                    needs_js = True
            if needs_js:
                js_products.append((idx, p))
            else:
                http_products.append((idx, p))

        results = []

        # HTTP products: scan in parallel (force_http=True to prevent Playwright fallback in threads)
        if http_products:
            with ThreadPoolExecutor(max_workers=min(6, len(http_products))) as executor:
                futures = {
                    executor.submit(self._scan_product, idx, p, True): idx
                    for idx, p in http_products
                }
                for future in as_completed(futures):
                    result = future.result()
                    results.append(result)
                    self._process_scan_result(result)

        # Playwright products: scan sequentially (greenlet thread-safety)
        if js_products:
            # Ensure Playwright browser is owned by the main thread
            self._restart_playwright()
            for idx, p in js_products:
                result = self._scan_product(idx, p)
                results.append(result)
                self._process_scan_result(result)
        
        self.scan_count += 1
        self._last_scan_results = results
        logger.info(f"✓ Scan #{self.scan_count} completed ({len(results)} products, {len(http_products)} HTTP / {len(js_products)} JS)")
        return True

    def _send_scan_summary(self):
        """Send a summary of the last scan results to all alert channels."""
        results = self._last_scan_results
        if not results:
            return

        lines_tg = ["📋 <b>Scan-Ergebnis</b>\n"]
        lines_dc = []
        for r in results:
            p = r["product"]
            status = r.get("status", "unknown")
            price = r.get("price")
            qty = r.get("quantity")
            error = r.get("error")

            if error:
                emoji = "❌"
                info = str(error)[:60]
            elif status == "available":
                emoji = "✅"
                info = "VERFÜGBAR"
            elif status == "out_of_stock":
                emoji = "🔴"
                info = "Nicht verfügbar"
            else:
                emoji = "⚪"
                info = status or "unbekannt"

            price_str = f" | {price:.2f}€" if price else ""
            qty_str = f" | {qty}x" if qty else ""
            link_tg = f"<a href='{p.url}'>{p.shop}</a>"
            lines_tg.append(f"{emoji} {link_tg}: {info}{price_str}{qty_str}")
            lines_dc.append(f"{emoji} **{p.shop}**: {info}{price_str}{qty_str} — [Link]({p.url})")

        # Send to Telegram
        if self.alerts.telegram:
            msg = "\n".join(lines_tg)
            self.alerts.telegram._send_raw(msg)

        # Send to Discord
        if self.alerts.discord:
            embed = {
                "title": "📋 Scan-Ergebnis",
                "description": "\n".join(lines_dc),
                "color": 3447003,
                "timestamp": datetime.now().isoformat(),
            }
            try:
                requests.post(self.alerts.discord.webhook_url, json={"embeds": [embed]}, timeout=10)
            except Exception as e:
                logger.error(f"Discord scan summary failed: {e}")
    
    def run_loop(self, duration_minutes: Optional[int] = None):
        """Run continuous monitoring loop with health heartbeats."""
        start_time = time.time()
        max_duration = duration_minutes * 60 if duration_minutes else None
        self._stop_requested = False
        
        logger.info(f"🔄 Starting continuous monitoring...")
        if max_duration:
            logger.info(f"   Duration: {duration_minutes} minutes")
        
        # Send startup heartbeat
        self._send_heartbeat("started")

        # Start Telegram bot command listener
        if self.bot:
            self.bot.start()
            logger.info("🤖 Telegram Bot-Steuerung aktiv (/help im Chat)")

        try:
            while not self._stop_requested:
                # Check if exceeded max duration
                if max_duration and (time.time() - start_time) > max_duration:
                    logger.info("⏱️  Duration limit reached")
                    break
                
                # Perform scan
                self.scan_once()

                # Hot-reload config if changed
                self._hot_reload_config()

                # DB auto-cleanup (once per 24h)
                self._db_cleanup()

                # Periodic heartbeat (every 6 hours)
                if time.time() - self._last_heartbeat > 21600:
                    self._send_heartbeat("running")

                # Daily digest (every 24 hours)
                if time.time() - self._last_daily_digest > 86400:
                    products = self.config_loader.get_products()
                    self.alerts.send_daily_digest(
                        scan_count=self.scan_count,
                        products_count=len(products),
                        error_count=self._error_count,
                        block_count=self._block_count,
                    )
                    self._last_daily_digest = time.time()
                    self._error_count = 0
                    self._block_count = 0

                # Restart Playwright browser every 100 scans to prevent memory leaks
                self._pw_scan_count += 1
                if self._pw_scan_count >= 100:
                    self._restart_playwright()
                    self._pw_scan_count = 0
                
                # Wait for next interval (smart scheduling or default)
                schedule = self.scan_config.schedule
                if schedule.enabled:
                    hour = datetime.now().hour
                    if schedule.fast_start_hour <= hour < schedule.fast_end_hour:
                        interval = schedule.fast_interval_seconds
                        mode = "⚡ FAST"
                    elif hour >= schedule.night_start_hour or hour < schedule.night_end_hour:
                        interval = schedule.night_interval_seconds
                        mode = "🌙 NIGHT"
                    else:
                        interval = schedule.normal_interval_seconds
                        mode = "☀️ NORMAL"
                    logger.info(f"⏳ {mode} mode — next scan in {interval}s...")
                else:
                    interval = self.scan_config.scan_interval_seconds
                    # Use high-priority interval if we have high-priority products
                    products = self.config_loader.get_products()
                    has_high_priority = any(p.priority <= 2 for p in products)
                    if has_high_priority:
                        interval = min(interval, self.scan_config.high_priority_interval_seconds)
                    logger.info(f"⏳ Next scan in {interval}s...")
                
                # Sleep in small increments to allow stop signal / manual scan
                sleep_end = time.time() + interval
                while time.time() < sleep_end and not self._stop_requested:
                    if self._manual_scan_requested is not None:
                        shop_filter = self._manual_scan_requested or None
                        self._manual_scan_requested = None
                        label = f" ({shop_filter})" if shop_filter else ""
                        logger.info(f"📡 Manual scan triggered via Telegram{label}...")
                        self.scan_once(shop_filter=shop_filter)
                        self._send_scan_summary()
                        break
                    time.sleep(1)
        
        except KeyboardInterrupt:
            logger.info("\n⛔ Monitoring stopped by user")
        
        except Exception as e:
            logger.error(f"❌ Fatal error: {e}", exc_info=True)
            self._send_heartbeat("crashed", error=str(e))
        
        finally:
            self._cleanup()

    def stop(self):
        """Signal the monitor to stop gracefully."""
        self._stop_requested = True
        logger.info("⏹ Stop signal received")

    def _send_heartbeat(self, state: str, error: str = None):
        """Send a health heartbeat via alerts."""
        self._last_heartbeat = time.time()
        uptime = time.time() - self._last_heartbeat if state != "started" else 0
        
        messages = {
            "started": "✅ Pokémon Restock Monitor gestartet",
            "running": f"💚 Monitor läuft — {self.scan_count} Scans durchgeführt",
            "crashed": f"🔴 Monitor ABGESTÜRZT: {error}",
            "stopped": f"⏹ Monitor gestoppt nach {self.scan_count} Scans",
        }
        
        msg = messages.get(state, f"ℹ️ Monitor Status: {state}")
        
        try:
            if self.alerts.telegram:
                self.alerts.telegram.send(
                    product_name="System",
                    shop="Monitor",
                    status=state,
                    detected_text=msg,
                    url="",
                )
        except Exception as e:
            logger.error(f"Heartbeat failed: {e}")

    def _cleanup(self):
        """Clean up resources on shutdown."""
        if self.bot:
            self.bot.stop()
        if self.scanner and hasattr(self.scanner, 'close'):
            self.scanner.close()
        self._send_heartbeat("stopped")

    def _restart_playwright(self):
        """Restart Playwright browser to prevent memory leaks during long runs."""
        if not self.scanner or not hasattr(self.scanner, 'js'):
            return
        if not self.scanner.js:
            return
        try:
            logger.info("🔄 Restarting Playwright browser (memory leak prevention)...")
            self.scanner.js.close()
            self.scanner.js._browser = None
            self.scanner.js._pw = None
            logger.info("✓ Playwright browser restarted (will re-launch on next JS scan)")
        except Exception as e:
            logger.error(f"Playwright restart failed: {e}")
    
    def show_status(self):
        """Show current monitoring status."""
        products = self.config_loader.get_products()
        scans_total = self.db.count_scans()
        recent = self.db.get_recent_scans(hours=24)
        
        logger.info("=" * 70)
        logger.info("STATUS REPORT")
        logger.info("=" * 70)
        logger.info(f"Products monitored: {len(products)}")
        logger.info(f"Total scans recorded: {scans_total}")
        logger.info(f"Scans in last 24h: {len(recent)}")
        logger.info(f"Scans performed this session: {self.scan_count}")
        
        # Recent changes
        available = sum(1 for r in recent if r["status"] == "available")
        unavailable = sum(1 for r in recent if r["status"] == "out_of_stock")
        logger.info(f"Currently available: {available}")
        logger.info(f"Currently unavailable: {unavailable}")


def main():
    """CLI entry point."""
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
    
    args = parser.parse_args()
    
    try:
        monitor = RestockMonitor(args.config, args.db)
        
        # Execute requested action
        if args.test_alerts:
            logger.info("📤 Testing alert system...")
            monitor.alerts.test()
        
        elif args.status:
            monitor.show_status()
        
        elif args.once:
            monitor.scan_once()
        
        elif args.watch:
            monitor.run_loop(duration_minutes=args.duration)
        
        else:
            # Default: show help
            parser.print_help()
    
    except FileNotFoundError as e:
        logger.error(f"❌ {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"❌ {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
