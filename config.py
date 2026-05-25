#!/usr/bin/env python3
"""
Configuration loader for Pokémon restock monitoring system.
Loads and validates restock_config.yaml with all monitoring targets and alert settings.
Credentials are loaded from .env (priority) or YAML (fallback).
"""

import yaml
import os
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field

# Load .env if python-dotenv is available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


@dataclass
class ProxyConfig:
    """Proxy rotation settings."""
    enabled: bool = False
    # List of proxy URLs, e.g. ["http://user:pass@host:port", "socks5://host:port"]
    proxies: List[str] = field(default_factory=list)
    # Rotate strategy: "round_robin" or "random"
    rotate_strategy: str = "round_robin"
    # Test proxies on startup
    health_check: bool = True


@dataclass
class ScheduleConfig:
    """Smart time-window scheduling."""
    enabled: bool = False
    # Fast-scan window (e.g. restock hours)
    fast_start_hour: int = 6   # 06:00
    fast_end_hour: int = 10    # 10:00
    fast_interval_seconds: int = 30
    # Normal hours
    normal_interval_seconds: int = 90
    # Night mode (reduced scanning)
    night_start_hour: int = 23  # 23:00
    night_end_hour: int = 5     # 05:00
    night_interval_seconds: int = 300


@dataclass
class LocationConfig:
    """User home location for distance filtering and route planning."""
    home_address: str = ""  # Human-readable address
    home_lat: Optional[float] = None  # Latitude
    home_lng: Optional[float] = None  # Longitude
    radius_km: float = 50.0  # Max distance in km
    enabled: bool = False  # Whether distance filtering is active


@dataclass
class AlertConfig:
    """Alert settings."""
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    discord_webhook_url: Optional[str] = None


@dataclass
class ProductTarget:
    """Single product/URL to monitor."""
    name: str
    url: str
    shop: str
    priority: int = 3
    address: Optional[str] = None
    in_stock_terms: List[str] = None
    out_of_stock_terms: List[str] = None
    kind: str = "product"
    render_mode: str = "auto"  # "html", "js", or "auto"
    scan_interval_override: Optional[int] = None  # per-product interval override
    max_price: Optional[float] = None  # only alert if price <= this (None = no limit)
    
    def __post_init__(self):
        if self.in_stock_terms is None:
            self.in_stock_terms = []
        if self.out_of_stock_terms is None:
            self.out_of_stock_terms = []


@dataclass
class ScanConfig:
    """Scanning behavior settings."""
    scan_interval_seconds: int = 300
    high_priority_interval_seconds: int = 45
    delay_between_requests_seconds: int = 7
    min_delay_seconds: int = 3
    max_delay_seconds: int = 12
    timeout_seconds: int = 20
    block_pause_seconds: int = 21600
    alert_on_unknown_change: bool = False
    max_retries: int = 3
    retry_base_delay: int = 5
    # Per-shop interval overrides: {"MediaMarkt": 180, "Saturn": 180}
    shop_intervals: Dict[str, int] = field(default_factory=dict)
    # Proxy rotation
    proxy: ProxyConfig = field(default_factory=ProxyConfig)
    # Smart time-window scheduling
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    # Double-confirm: require N consecutive "in stock" before alerting
    confirm_scans: int = 1
    # DB cleanup: auto-delete scans older than N days (0 = disabled)
    db_cleanup_days: int = 30


class ConfigLoader:
    """Load and validate YAML configuration."""
    
    def __init__(self, config_file: str):
        if not os.path.exists(config_file):
            raise FileNotFoundError(f"Config file not found: {config_file}")
        
        with open(config_file, 'r', encoding='utf-8') as f:
            self.raw_config = yaml.safe_load(f) or {}
    
    def get_alert_config(self) -> AlertConfig:
        """Extract alert settings - env vars take priority over YAML."""
        alerts = self.raw_config.get('alerts', {})
        return AlertConfig(
            telegram_bot_token=os.environ.get('TELEGRAM_BOT_TOKEN') or alerts.get('telegram_bot_token'),
            telegram_chat_id=os.environ.get('TELEGRAM_CHAT_ID') or alerts.get('telegram_chat_id'),
            discord_webhook_url=os.environ.get('DISCORD_WEBHOOK_URL') or alerts.get('discord_webhook_url'),
        )
    
    def get_location_config(self) -> LocationConfig:
        """Extract location settings."""
        loc = self.raw_config.get('location', {})
        return LocationConfig(
            home_address=loc.get('home_address', ''),
            home_lat=loc.get('home_lat'),
            home_lng=loc.get('home_lng'),
            radius_km=loc.get('radius_km', 50.0),
            enabled=loc.get('enabled', False),
        )

    def update_location_config(self, updates: Dict[str, Any]):
        """Update location config values."""
        if 'location' not in self.raw_config:
            self.raw_config['location'] = {}
        self.raw_config['location'].update(updates)

    def get_scan_config(self) -> ScanConfig:
        """Extract scan behavior settings from config."""
        scan_cfg = self.raw_config.get('scan_config', {})
        return ScanConfig(
            scan_interval_seconds=scan_cfg.get('scan_interval_seconds', 300),
            high_priority_interval_seconds=scan_cfg.get('high_priority_interval_seconds', 45),
            delay_between_requests_seconds=scan_cfg.get('delay_between_requests_seconds', 7),
            min_delay_seconds=scan_cfg.get('min_delay_seconds', 3),
            max_delay_seconds=scan_cfg.get('max_delay_seconds', 12),
            timeout_seconds=scan_cfg.get('timeout_seconds', 20),
            block_pause_seconds=scan_cfg.get('block_pause_seconds', 21600),
            alert_on_unknown_change=scan_cfg.get('alert_on_unknown_change', False),
            max_retries=scan_cfg.get('max_retries', 3),
            retry_base_delay=scan_cfg.get('retry_base_delay', 5),
            shop_intervals=scan_cfg.get('shop_intervals', {}),
            proxy=self._parse_proxy_config(scan_cfg.get('proxy', {})),
            schedule=self._parse_schedule_config(scan_cfg.get('schedule', {})),
            confirm_scans=scan_cfg.get('confirm_scans', 1),
            db_cleanup_days=scan_cfg.get('db_cleanup_days', 30),
        )

    @staticmethod
    def _parse_schedule_config(schedule_cfg: dict) -> ScheduleConfig:
        """Parse schedule config section."""
        if not schedule_cfg:
            return ScheduleConfig()
        return ScheduleConfig(
            enabled=schedule_cfg.get('enabled', False),
            fast_start_hour=schedule_cfg.get('fast_start_hour', 6),
            fast_end_hour=schedule_cfg.get('fast_end_hour', 10),
            fast_interval_seconds=schedule_cfg.get('fast_interval_seconds', 30),
            normal_interval_seconds=schedule_cfg.get('normal_interval_seconds', 90),
            night_start_hour=schedule_cfg.get('night_start_hour', 23),
            night_end_hour=schedule_cfg.get('night_end_hour', 5),
            night_interval_seconds=schedule_cfg.get('night_interval_seconds', 300),
        )

    @staticmethod
    def _parse_proxy_config(proxy_cfg: dict) -> ProxyConfig:
        """Parse proxy config section."""
        if not proxy_cfg:
            return ProxyConfig()
        return ProxyConfig(
            enabled=proxy_cfg.get('enabled', False),
            proxies=proxy_cfg.get('proxies', []),
            rotate_strategy=proxy_cfg.get('rotate_strategy', 'round_robin'),
            health_check=proxy_cfg.get('health_check', True),
        )
    
    def get_products(self) -> List[ProductTarget]:
        """Extract product targets from config."""
        targets = self.raw_config.get('targets', [])
        products = []
        
        for idx, target in enumerate(targets):
            try:
                product = ProductTarget(
                    name=target.get('name', f'Product_{idx}'),
                    url=target.get('url', ''),
                    shop=target.get('shop', 'Unknown'),
                    priority=target.get('priority', 3),
                    address=target.get('address'),
                    in_stock_terms=target.get('in_stock_terms', []),
                    out_of_stock_terms=target.get('out_of_stock_terms', []),
                    kind=target.get('kind', 'product'),
                    render_mode=target.get('render_mode', 'auto'),
                    scan_interval_override=target.get('scan_interval_seconds'),
                    max_price=target.get('max_price'),
                )
                
                if not product.url:
                    raise ValueError(f"Product '{product.name}' has no URL")
                
                products.append(product)
            except Exception as e:
                print(f"⚠️  Skipping invalid target at index {idx}: {e}")
        
        return products

    def update_scan_config(self, updates: Dict[str, Any]):
        """Update scan config values in memory and on disk."""
        if 'scan_config' not in self.raw_config:
            self.raw_config['scan_config'] = {}
        self.raw_config['scan_config'].update(updates)

    def update_alert_config(self, updates: Dict[str, Any]):
        """Update alert config values in memory and on disk."""
        if 'alerts' not in self.raw_config:
            self.raw_config['alerts'] = {}
        self.raw_config['alerts'].update(updates)

    def save(self, config_file: str):
        """Write current config back to YAML."""
        with open(config_file, 'w', encoding='utf-8') as f:
            yaml.dump(self.raw_config, f, default_flow_style=False, allow_unicode=True, sort_keys=False)
    
    def validate(self) -> bool:
        """Validate critical configuration."""
        alerts = self.get_alert_config()
        products = self.get_products()
        
        if not alerts.telegram_bot_token and not alerts.discord_webhook_url:
            print("⚠️  Warning: No alert channels configured (Telegram or Discord)")
        
        if not products:
            raise ValueError("No valid products configured in targets")
        
        return True
    
    def summary(self) -> str:
        """Print configuration summary."""
        alerts = self.get_alert_config()
        products = self.get_products()
        scan_cfg = self.get_scan_config()
        
        summary = []
        summary.append("=" * 60)
        summary.append("RESTOCK MONITOR CONFIGURATION")
        summary.append("=" * 60)
        
        summary.append(f"\n📡 SCANNING:")
        summary.append(f"   Interval: {scan_cfg.scan_interval_seconds}s")
        summary.append(f"   High-Priority: {scan_cfg.high_priority_interval_seconds}s")
        summary.append(f"   Delay: {scan_cfg.min_delay_seconds}-{scan_cfg.max_delay_seconds}s")
        summary.append(f"   Timeout: {scan_cfg.timeout_seconds}s")
        summary.append(f"   Retries: {scan_cfg.max_retries}")
        
        summary.append(f"\n🔔 ALERTS:")
        summary.append(f"   Telegram: {'✓' if alerts.telegram_bot_token else '✗'}")
        summary.append(f"   Discord: {'✓' if alerts.discord_webhook_url else '✗'}")
        summary.append(f"   (Credentials via: {'ENV' if os.environ.get('TELEGRAM_BOT_TOKEN') else 'YAML'})")
        
        summary.append(f"\n📦 PRODUCTS ({len(products)}):")
        for p in sorted(products, key=lambda x: x.priority):
            mode_tag = f" [{p.render_mode}]" if p.render_mode != "auto" else ""
            summary.append(f"   P{p.priority} [{p.shop}] {p.name}{mode_tag}")
        
        summary.append("\n" + "=" * 60)
        return "\n".join(summary)
