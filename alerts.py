#!/usr/bin/env python3
"""
Alert system for Pokémon restock monitoring.
Sends alerts via Telegram and Discord with rich formatting.
"""

import requests
import logging
import time
from typing import Optional, List, Dict
from datetime import datetime
from enum import Enum

logger = logging.getLogger("alerts")


class AlertSeverity(Enum):
    """Alert severity levels."""
    INFO = 1
    WARNING = 2
    CRITICAL = 3


class TelegramAlert:
    """Telegram notification sender."""
    
    def __init__(self, bot_token: str, chat_id: str):
        """
        Initialize Telegram alert sender.
        bot_token: Telegram Bot API token
        chat_id: Target chat ID (string to handle large numbers)
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self.photo_url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
    
    def send(self, product_name: str, shop: str, status: str,
            detected_text: Optional[str], url: str,
            address: Optional[str] = None, maps_url: Optional[str] = None,
            price: Optional[float] = None, quantity: Optional[int] = None,
            priority: int = 3) -> bool:
        """
        Send Telegram alert with inline buttons.
        Priority 1-2: loud notification. Priority 3+: silent.
        Returns True if successful, False otherwise.
        """
        try:
            message = self._format_message(
                product_name, shop, status, detected_text, url, address, maps_url, price, quantity, priority
            )
            
            payload = {
                "chat_id": self.chat_id,
                "text": message,
                "parse_mode": "HTML",
                "disable_web_page_preview": False,
                "disable_notification": priority > 2,  # P1/P2 = loud, P3+ = silent
            }

            # Add inline keyboard buttons
            if url:
                buttons = [
                    [{"text": "🛒 Shop öffnen", "url": url}],
                ]
                if maps_url:
                    buttons.append([{"text": "🗺️ Route", "url": maps_url}])
                payload["reply_markup"] = {"inline_keyboard": buttons}
            
            response = requests.post(self.api_url, json=payload, timeout=10)
            response.raise_for_status()
            
            logger.info(f"✓ Telegram alert sent: {shop}/{product_name}")
            return True
        
        except Exception as e:
            logger.error(f"✗ Telegram alert failed: {e}")
            return False
    
    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        """Send a screenshot photo via Telegram."""
        try:
            with open(photo_path, 'rb') as photo:
                data = {"chat_id": self.chat_id, "caption": caption[:1024], "parse_mode": "HTML"}
                files = {"photo": photo}
                response = requests.post(self.photo_url, data=data, files=files, timeout=30)
                response.raise_for_status()
            logger.info(f"✓ Telegram screenshot sent")
            return True
        except Exception as e:
            logger.error(f"✗ Telegram photo failed: {e}")
            return False

    def _send_raw(self, text: str, parse_mode: str = "HTML") -> bool:
        """Send a raw pre-formatted message to the configured chat."""
        try:
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": parse_mode,
                "disable_web_page_preview": True,
            }
            response = requests.post(self.api_url, json=payload, timeout=10)
            response.raise_for_status()
            return True
        except Exception as e:
            logger.error(f"✗ Telegram raw send failed: {e}")
            return False

    @staticmethod
    def _format_message(product_name: str, shop: str, status: str,
                       detected_text: Optional[str], url: str,
                       address: Optional[str], maps_url: Optional[str],
                       price: Optional[float] = None,
                       quantity: Optional[int] = None,
                       priority: int = 3) -> str:
        """Format alert message for Telegram."""
        timestamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        
        # Priority-based header
        if priority <= 1:
            header = "🚨🚨🚨 <b>CRITICAL RESTOCK ALERT</b> 🚨🚨🚨"
        elif priority <= 2:
            header = "🚨🔥 <b>HIGH-PRIORITY Restock Alert</b>"
        else:
            header = "🚨 <b>Pokémon Restock Alert</b>"
        
        lines = [
            header,
            "",
            f"📦 <b>{product_name}</b>",
            f"🏪 {shop}",
            f"📊 Status: <b>{status}</b>",
        ]

        if price is not None:
            lines.append(f"💰 Preis: <b>{price:.2f}€</b>")

        if quantity is not None:
            urgency = "⚠️ " if quantity <= 3 else ""
            lines.append(f"📦 Stückzahl: <b>{urgency}{quantity} verfügbar</b>")

        lines.append("")
        lines.append(f"⏰ {timestamp}")
        
        if detected_text:
            if len(detected_text) > 100:
                detected_text = detected_text[:97] + "..."
            lines.append(f"📝 {detected_text}")
        
        if address:
            lines.append(f"📍 {address}")
        
        lines.append(f"🔗 <a href='{url}'>Product Page</a>")
        
        if maps_url:
            lines.append(f"🗺️ <a href='{maps_url}'>Get Directions</a>")
        
        return "\n".join(lines)


class DiscordAlert:
    """Discord webhook notification sender."""
    
    def __init__(self, webhook_url: str):
        """
        Initialize Discord alert sender.
        webhook_url: Discord webhook URL
        """
        self.webhook_url = webhook_url
    
    def send(self, product_name: str, shop: str, status: str,
            detected_text: Optional[str], url: str,
            address: Optional[str] = None, maps_url: Optional[str] = None,
            price: Optional[float] = None, quantity: Optional[int] = None) -> bool:
        """
        Send Discord alert via webhook.
        Returns True if successful, False otherwise.
        """
        try:
            payload = self._format_embed(
                product_name, shop, status, detected_text, url, address, maps_url, price, quantity
            )
            
            response = requests.post(self.webhook_url, json=payload, timeout=10)
            response.raise_for_status()
            
            logger.info(f"✓ Discord alert sent: {shop}/{product_name}")
            return True
        
        except Exception as e:
            logger.error(f"✗ Discord alert failed: {e}")
            return False
    
    def send_photo(self, photo_path: str, caption: str = "") -> bool:
        """Send a screenshot photo via Discord webhook."""
        try:
            with open(photo_path, 'rb') as photo:
                payload = {"content": caption[:2000]} if caption else {}
                files = {"file": ("screenshot.png", photo, "image/png")}
                response = requests.post(self.webhook_url, data=payload, files=files, timeout=30)
                response.raise_for_status()
            logger.info("✓ Discord screenshot sent")
            return True
        except Exception as e:
            logger.error(f"✗ Discord photo failed: {e}")
            return False

    @staticmethod
    def _format_embed(product_name: str, shop: str, status: str,
                     detected_text: Optional[str], url: str,
                     address: Optional[str], maps_url: Optional[str],
                     price: Optional[float] = None,
                     quantity: Optional[int] = None) -> dict:
        """Format alert message as Discord embed."""
        timestamp = datetime.now().isoformat()
        
        # Color based on status
        if status.lower() == "available":
            color = 3066993  # Green
        elif status.lower() in ["out_of_stock", "unavailable"]:
            color = 15158332  # Red
        else:
            color = 9807270  # Gray
        
        embed = {
            "title": f"🚨 {product_name}",
            "url": url,
            "description": f"**[🛒 Direkt zum Shop →]({url})**",
            "color": color,
            "fields": [
                {"name": "🏪 Shop", "value": shop, "inline": True},
                {"name": "📊 Status", "value": f"**{status}**", "inline": True},
            ],
            "timestamp": timestamp,
        }

        if price is not None:
            embed["fields"].append({
                "name": "💰 Preis",
                "value": f"**{price:.2f}€**",
                "inline": True
            })

        if quantity is not None:
            urgency = "⚠️ " if quantity <= 3 else ""
            embed["fields"].append({
                "name": "📦 Stückzahl",
                "value": f"**{urgency}{quantity} verfügbar**",
                "inline": True
            })
        
        if detected_text:
            if len(detected_text) > 100:
                detected_text = detected_text[:97] + "..."
            embed["fields"].append({
                "name": "📝 Detected",
                "value": detected_text,
                "inline": False
            })
        
        if address:
            embed["fields"].append({
                "name": "📍 Address",
                "value": address,
                "inline": False
            })
        
        # Add links
        embed["fields"].append({
            "name": "🔗 Links",
            "value": f"[Product]({url})" + (f" | [Directions]({maps_url})" if maps_url else ""),
            "inline": False
        })
        
        return {"embeds": [embed]}


class AlertRouter:
    """Route alerts to configured channels with cooldown protection."""
    
    # Default cooldown: don't re-alert same product within 30 minutes
    DEFAULT_COOLDOWN_SECONDS = 1800
    
    def __init__(self, telegram_token: Optional[str] = None,
                 telegram_chat_id: Optional[str] = None,
                 discord_webhook: Optional[str] = None,
                 cooldown_seconds: int = DEFAULT_COOLDOWN_SECONDS):
        """Initialize alert router with configured channels."""
        self.telegram = None
        self.discord = None
        self.cooldown_seconds = cooldown_seconds
        self._last_alert: Dict[str, float] = {}  # "shop/product" -> timestamp
        self._daily_stats = {"alerts_sent": 0, "available": 0, "blocked": 0, "errors": 0}
        self._daily_reset_time = time.time()
        
        if telegram_token and telegram_chat_id:
            self.telegram = TelegramAlert(telegram_token, telegram_chat_id)
            logger.info("✓ Telegram alert channel initialized")
        else:
            logger.warning("⚠ Telegram not configured")
        
        if discord_webhook:
            self.discord = DiscordAlert(discord_webhook)
            logger.info("✓ Discord alert channel initialized")
        else:
            logger.debug("ℹ Discord not configured (optional)")
    
    def send_alert(self, product_name: str, shop: str, status: str,
                  detected_text: Optional[str], url: str,
                  address: Optional[str] = None,
                  maps_url: Optional[str] = None,
                  price: Optional[float] = None,
                  quantity: Optional[int] = None,
                  priority: int = 3,
                  severity: AlertSeverity = AlertSeverity.WARNING) -> bool:
        """
        Send alert to all configured channels with cooldown protection.
        Returns True if at least one channel succeeded.
        """
        # Cooldown check: skip if same product alerted recently
        alert_key = f"{shop}/{product_name}"
        now = time.time()
        last_time = self._last_alert.get(alert_key, 0)
        if now - last_time < self.cooldown_seconds:
            remaining = int(self.cooldown_seconds - (now - last_time))
            logger.debug(f"Alert cooldown: {alert_key} ({remaining}s remaining)")
            return False

        results = []
        
        if self.telegram:
            results.append(self.telegram.send(
                product_name, shop, status, detected_text, url, address, maps_url, price, quantity, priority
            ))
        
        if self.discord:
            results.append(self.discord.send(
                product_name, shop, status, detected_text, url, address, maps_url, price, quantity
            ))
        
        if not results:
            logger.warning("No alert channels configured!")
            return False

        if any(results):
            self._last_alert[alert_key] = now
            self._daily_stats["alerts_sent"] += 1
            if status and status.lower() == "available":
                self._daily_stats["available"] += 1
        
        return any(results)
    
    def test(self) -> bool:
        """Send test alert to all configured channels."""
        logger.info("📤 Sending test alerts...")
        
        return self.send_alert(
            product_name="Test Product",
            shop="Test Shop",
            status="available",
            detected_text="This is a test notification",
            url="https://example.com",
            address="Test Address, City",
            maps_url="https://maps.google.com",
            price=49.99,
            severity=AlertSeverity.INFO
        )

    def send_daily_digest(self, scan_count: int = 0, products_count: int = 0,
                          error_count: int = 0, block_count: int = 0) -> bool:
        """Send a daily summary digest via Telegram."""
        now = datetime.now()
        hours_running = (time.time() - self._daily_reset_time) / 3600

        msg_lines = [
            "📊 <b>Täglicher Restock-Report</b>",
            "",
            f"⏰ {now.strftime('%d.%m.%Y %H:%M')}",
            f"⏱ Laufzeit: {hours_running:.1f}h",
            "",
            f"📡 Scans: <b>{scan_count}</b>",
            f"📦 Produkte: <b>{products_count}</b>",
            f"🚨 Alerts gesendet: <b>{self._daily_stats['alerts_sent']}</b>",
            f"✅ Verfügbar erkannt: <b>{self._daily_stats['available']}</b>",
            f"⚠️ Fehler: <b>{error_count}</b>",
            f"🚫 Blocks: <b>{block_count}</b>",
        ]

        msg = "\n".join(msg_lines)

        success = False
        if self.telegram:
            try:
                payload = {
                    "chat_id": self.telegram.chat_id,
                    "text": msg,
                    "parse_mode": "HTML",
                }
                requests.post(self.telegram.api_url, json=payload, timeout=10)
                success = True
            except Exception as e:
                logger.error(f"Daily digest failed: {e}")

        # Reset daily stats
        self._daily_stats = {"alerts_sent": 0, "available": 0, "blocked": 0, "errors": 0}
        self._daily_reset_time = time.time()

        return success
