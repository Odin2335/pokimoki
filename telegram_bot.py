#!/usr/bin/env python3
"""
Telegram Bot command handler for Pokémon Restock Monitor.
Allows controlling the monitor directly from Telegram via commands:
  /status  - Show current monitoring status
  /scan    - Trigger a single scan
  /pause   - Pause monitoring
  /resume  - Resume monitoring
  /products - List all monitored products
  /help    - Show available commands
"""

import logging
import time
import threading
import requests
from typing import Optional, Dict, Callable
from datetime import datetime

logger = logging.getLogger("telegram_bot")


class TelegramBotHandler:
    """
    Polls Telegram for incoming commands and executes them.
    Runs in a separate thread alongside the monitor.
    """

    COMMANDS = {
        "/start": "Willkommen! Nutze /help für alle Befehle.",
        "/help": (
            "📋 <b>PokéBot Befehle</b>\n\n"
            "/status — Aktueller Monitor-Status\n"
            "/scan — Alle Shops scannen\n"
            "/pscan — Nur Pokémon Center scannen\n"
            "/pause — Monitoring pausieren\n"
            "/resume — Monitoring fortsetzen\n"
            "/products — Alle Produkte anzeigen\n"
            "/stats — Scan-Statistiken\n"
            "/help — Diese Hilfe"
        ),
    }

    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = str(chat_id)
        self.api_base = f"https://api.telegram.org/bot{bot_token}"
        self._last_update_id = 0
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._callbacks: Dict[str, Callable] = {}
        self._monitor = None

    def set_monitor(self, monitor):
        """Link the monitor instance for command callbacks."""
        self._monitor = monitor

    def _send(self, text: str, parse_mode: str = "HTML"):
        """Send a message to the configured chat."""
        try:
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": parse_mode,
            }
            requests.post(f"{self.api_base}/sendMessage", json=payload, timeout=10)
        except Exception as e:
            logger.error(f"Bot send failed: {e}")

    def _get_updates(self) -> list:
        """Poll for new messages."""
        try:
            params = {"offset": self._last_update_id + 1, "timeout": 10}
            r = requests.get(f"{self.api_base}/getUpdates", params=params, timeout=15)
            data = r.json()
            if data.get("ok"):
                return data.get("result", [])
        except Exception as e:
            logger.debug(f"Bot poll error: {e}")
        return []

    def _handle_update(self, update: dict):
        """Process a single Telegram update."""
        msg = update.get("message", {})
        text = msg.get("text", "").strip()
        chat_id = str(msg.get("chat", {}).get("id", ""))

        # Only respond to the configured chat
        if chat_id != self.chat_id:
            return

        if not text.startswith("/"):
            return

        command = text.split()[0].lower()
        # Strip @botname suffix if present
        if "@" in command:
            command = command.split("@")[0]

        logger.info(f"Bot command received: {command}")

        # Static commands
        if command in self.COMMANDS:
            self._send(self.COMMANDS[command])
            return

        # Dynamic commands that need the monitor
        if command == "/status":
            self._cmd_status()
        elif command == "/scan":
            self._cmd_scan()
        elif command == "/pscan":
            self._cmd_pscan()
        elif command == "/pause":
            self._cmd_pause()
        elif command == "/resume":
            self._cmd_resume()
        elif command == "/products":
            self._cmd_products()
        elif command == "/stats":
            self._cmd_stats()
        else:
            self._send(f"❓ Unbekannter Befehl: {command}\nNutze /help für alle Befehle.")

    def _cmd_status(self):
        """Handle /status command."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return

        m = self._monitor
        products = m.config_loader.get_products()
        now = datetime.now().strftime("%H:%M:%S")

        # Determine schedule mode
        schedule = m.scan_config.schedule
        if schedule.enabled:
            hour = datetime.now().hour
            if schedule.fast_start_hour <= hour < schedule.fast_end_hour:
                mode = "⚡ FAST"
            elif hour >= schedule.night_start_hour or hour < schedule.night_end_hour:
                mode = "🌙 NIGHT"
            else:
                mode = "☀️ NORMAL"
        else:
            mode = "Standard"

        paused = "⏸ PAUSIERT" if m._stop_requested else "▶️ AKTIV"

        lines = [
            f"📊 <b>Monitor Status</b> ({now})",
            "",
            f"Status: <b>{paused}</b>",
            f"Modus: {mode}",
            f"Scans: <b>{m.scan_count}</b>",
            f"Produkte: <b>{len(products)}</b>",
            f"Fehler: {m._error_count} | Blocks: {m._block_count}",
        ]

        if m.proxy_rotator.enabled:
            lines.append(f"Proxies: {m.proxy_rotator.summary()}")

        blocked_shops = []
        now_ts = time.time()
        for shop, until in m.blocked_shops.items():
            if now_ts < until:
                remaining = int(until - now_ts)
                blocked_shops.append(f"  ⏸ {shop} ({remaining}s)")
        if blocked_shops:
            lines.append("\n🚫 <b>Geblockte Shops:</b>")
            lines.extend(blocked_shops)

        self._send("\n".join(lines))

    def _cmd_scan(self):
        """Handle /scan command — queues a scan in the main thread."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return

        self._send("🔍 Scan wird eingereiht... Ergebnisse kommen in Kürze.")
        self._monitor._manual_scan_requested = ""

    def _cmd_pscan(self):
        """Handle /pscan command — scan only Pokémon Center."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return

        self._send("🔍 Pokémon Center Scan wird eingereiht...")
        self._monitor._manual_scan_requested = "Pokemon Center"

    def _cmd_pause(self):
        """Handle /pause command."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return
        self._monitor._stop_requested = True
        self._send("⏸ Monitoring pausiert. /resume zum Fortsetzen.")

    def _cmd_resume(self):
        """Handle /resume command."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return
        self._monitor._stop_requested = False
        self._send("▶️ Monitoring fortgesetzt!")

    def _cmd_products(self):
        """Handle /products command."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return

        products = self._monitor.config_loader.get_products()
        lines = [f"📦 <b>Produkte ({len(products)})</b>", ""]

        for i, p in enumerate(products, 1):
            # Get last known status
            db_product = self._monitor.db.get_product_by_name(p.name)
            status_emoji = "⚪"
            if db_product:
                last_scan = self._monitor.db.get_last_scan(db_product["id"])
                if last_scan:
                    s = last_scan.get("status", "")
                    if s == "available":
                        status_emoji = "🟢"
                    elif s in ("out_of_stock", "unavailable"):
                        status_emoji = "🔴"
                    else:
                        status_emoji = "🟡"

            price_str = ""
            if p.max_price:
                price_str = f" (max {p.max_price:.0f}€)"

            lines.append(f"{status_emoji} <b>{i}.</b> {p.shop} — {p.name}{price_str}")

        self._send("\n".join(lines))

    def _cmd_stats(self):
        """Handle /stats command."""
        if not self._monitor:
            self._send("⚠️ Monitor nicht verbunden.")
            return

        stats = self._monitor.db.get_scan_stats()
        lines = [
            "📈 <b>Scan-Statistiken</b>",
            "",
            f"📡 Total Scans: <b>{stats.get('total_scans', 0)}</b>",
            f"📦 Produkte gescannt: <b>{stats.get('products_scanned', 0)}</b>",
            f"✅ Verfügbar erkannt: <b>{stats.get('available_count', 0)}</b>",
            f"⚠️ Fehler: <b>{stats.get('error_count', 0)}</b>",
        ]
        if stats.get("first_scan"):
            lines.append(f"📅 Erster Scan: {stats['first_scan']}")
        if stats.get("last_scan"):
            lines.append(f"📅 Letzter Scan: {stats['last_scan']}")

        self._send("\n".join(lines))

    def start(self):
        """Start polling in a background thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()
        logger.info("✓ Telegram bot command handler started")

    def stop(self):
        """Stop polling."""
        self._running = False

    def _poll_loop(self):
        """Main polling loop."""
        while self._running:
            try:
                updates = self._get_updates()
                for update in updates:
                    update_id = update.get("update_id", 0)
                    if update_id > self._last_update_id:
                        self._last_update_id = update_id
                        self._handle_update(update)
            except Exception as e:
                logger.error(f"Bot poll error: {e}")
                time.sleep(5)
