#!/usr/bin/env python3
"""
Web dashboard for Pokémon Restock Intelligence System.
Provides a clean UI to view status, history, and manage monitoring.
"""

import os
import sys
import threading
import time
import json
import math
from datetime import datetime
from flask import Flask, render_template, jsonify, request, redirect, url_for

from database import RestockDatabase
from config import ConfigLoader

app = Flask(__name__, template_folder="templates", static_folder="static")

# Paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, "restock_config.yaml")
DB_FILE = os.path.join(BASE_DIR, "restock_monitor.db")

db = RestockDatabase(DB_FILE)
config_loader = ConfigLoader(CONFIG_FILE)

# Track monitor state
monitor_thread = None
monitor_running = False
_monitor_instance = None


# ---- Haversine distance calculation ----
def haversine_km(lat1, lng1, lat2, lng2):
    """Calculate distance between two points in km using Haversine formula."""
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


# Known store coordinates (major German cities, approximate)
# Maps "address" field or shop name to (lat, lng)
STORE_COORDS = {
    # München
    "smyths toys, münchen": (48.1549, 11.4599),
    "rossmann, münchen": (48.1371, 11.5754),
    "müller, münchen": (48.1372, 11.5755),
    "galeria, münchen": (48.1394, 11.5650),
    "mediamarkt, münchen": (48.1240, 11.5558),
    "saturn, münchen": (48.1375, 11.5763),
    "thalia, münchen": (48.1395, 11.5668),
    "kaufland, münchen": (48.1080, 11.5030),
    # Berlin
    "smyths toys, berlin": (52.5316, 13.3850),
    "rossmann, berlin": (52.5200, 13.4050),
    "müller, berlin": (52.5100, 13.3900),
    "mediamarkt, berlin": (52.5219, 13.4132),
    "saturn, berlin": (52.5096, 13.3762),
    "thalia, berlin": (52.5170, 13.3888),
    "kaufland, berlin": (52.4750, 13.4294),
    # Hamburg
    "smyths toys, hamburg": (53.5511, 9.9937),
    "rossmann, hamburg": (53.5500, 9.9920),
    "mediamarkt, hamburg": (53.5528, 10.0069),
    "saturn, hamburg": (53.5530, 9.9925),
    "thalia, hamburg": (53.5520, 9.9935),
    # Köln
    "mediamarkt, köln": (50.9375, 6.9603),
    "saturn, köln": (50.9413, 6.9583),
    "smyths toys, köln": (50.9600, 6.9500),
    "müller, köln": (50.9380, 6.9590),
    # Frankfurt
    "mediamarkt, frankfurt": (50.1109, 8.6821),
    "saturn, frankfurt": (50.1067, 8.6630),
    "thalia, frankfurt": (50.1140, 8.6790),
    # Stuttgart
    "mediamarkt, stuttgart": (48.7758, 9.1829),
    "saturn, stuttgart": (48.7784, 9.1770),
    "müller, stuttgart": (48.7775, 9.1785),
    # Nürnberg
    "mediamarkt, nürnberg": (49.4521, 11.0767),
    "saturn, nürnberg": (49.4480, 11.0830),
    "müller, nürnberg": (49.4530, 11.0770),
    # Online-only (no physical location)
    "funtainment.de": None,
    "": None,
}


def get_store_coords(address, shop_name):
    """Look up store coordinates from address field or shop name."""
    if not address:
        return None
    key = address.strip().lower()
    if key in STORE_COORDS:
        return STORE_COORDS[key]
    # Try partial match on shop name
    shop_lower = shop_name.lower() if shop_name else ""
    for k, v in STORE_COORDS.items():
        if shop_lower and shop_lower in k:
            return v
    return None


def build_route_url(home_address, destination_address):
    """Build a Google Maps route URL."""
    import urllib.parse
    origin = urllib.parse.quote_plus(home_address)
    dest = urllib.parse.quote_plus(destination_address)
    return f"https://www.google.com/maps/dir/{origin}/{dest}"


def get_monitor():
    """Lazy import to avoid circular deps."""
    from main import RestockMonitor
    return RestockMonitor(CONFIG_FILE, DB_FILE)


@app.route("/")
def dashboard():
    """Main dashboard page."""
    products = db.get_all_products()
    scan_config = config_loader.get_scan_config()
    alert_config = config_loader.get_alert_config()
    location_config = config_loader.get_location_config()
    targets = config_loader.get_products()

    # Build address lookup from targets
    address_map = {}
    for t in targets:
        address_map[t.name] = t.address or ""

    # Build product status list with latest scan info
    product_statuses = []
    for p in products:
        last_scan = db.get_last_scan(p["id"])
        addr = address_map.get(p["name"], "")
        
        # Calculate distance if location is configured
        distance_km = None
        route_url = None
        if location_config.enabled and location_config.home_lat and location_config.home_lng and addr:
            coords = get_store_coords(addr, p.get("shop", ""))
            if coords:
                distance_km = round(haversine_km(location_config.home_lat, location_config.home_lng, coords[0], coords[1]), 1)
            # Always build route URL if we have an address
            if addr and location_config.home_address:
                route_url = build_route_url(location_config.home_address, addr)

        product_statuses.append({
            "id": p["id"],
            "name": p["name"],
            "shop": p["shop"],
            "url": p["url"],
            "priority": p["priority"],
            "status": last_scan["status"] if last_scan else "never_scanned",
            "last_scanned": last_scan["timestamp"] if last_scan else None,
            "http_status": last_scan["http_status"] if last_scan else None,
            "error": last_scan["error"] if last_scan else None,
            "detected_text": last_scan["detected_text"] if last_scan else None,
            "price": last_scan.get("price") if last_scan else None,
            "address": addr,
            "distance_km": distance_km,
            "route_url": route_url,
        })

    # If no products in DB yet, show config targets
    if not product_statuses:
        for t in targets:
            addr = t.address or ""
            distance_km = None
            route_url = None
            if location_config.enabled and location_config.home_lat and location_config.home_lng and addr:
                coords = get_store_coords(addr, t.shop)
                if coords:
                    distance_km = round(haversine_km(location_config.home_lat, location_config.home_lng, coords[0], coords[1]), 1)
                if addr and location_config.home_address:
                    route_url = build_route_url(location_config.home_address, addr)

            product_statuses.append({
                "id": None,
                "name": t.name,
                "shop": t.shop,
                "url": t.url,
                "priority": t.priority,
                "status": "never_scanned",
                "last_scanned": None,
                "http_status": None,
                "error": None,
                "detected_text": None,
                "address": addr,
                "distance_km": distance_km,
                "route_url": route_url,
            })

    # Stats
    total_scans = db.count_scans()
    recent_scans = db.get_recent_scans(hours=24)
    available_count = sum(1 for s in recent_scans if s.get("status") == "available")
    error_count = sum(1 for s in recent_scans if s.get("error"))

    return render_template("dashboard.html",
        products=product_statuses,
        total_scans=total_scans,
        recent_count=len(recent_scans),
        available_count=available_count,
        error_count=error_count,
        scan_interval=scan_config.scan_interval_seconds,
        telegram_ok=bool(alert_config.telegram_bot_token and alert_config.telegram_chat_id),
        discord_ok=bool(alert_config.discord_webhook_url),
        monitor_running=monitor_running,
        target_count=len(targets),
        location_enabled=location_config.enabled,
        location_address=location_config.home_address,
        radius_km=location_config.radius_km,
    )


@app.route("/history")
def history():
    """Scan history page."""
    hours = request.args.get("hours", 24, type=int)
    scans = db.get_recent_scans(hours=hours)
    return render_template("history.html", scans=scans, hours=hours)


@app.route("/product/<int:product_id>")
def product_detail(product_id):
    """Product detail page with scan history."""
    products = db.get_all_products()
    product = None
    for p in products:
        if p["id"] == product_id:
            product = p
            break
    if not product:
        return redirect(url_for("dashboard"))

    scans = db.get_scan_history(product_id, limit=50)
    changes = db.get_status_changes(product_id, hours=72)
    return render_template("product.html", product=product, scans=scans, changes=changes)


@app.route("/api/status")
def api_status():
    """JSON API: current status of all products with priority for alert sound."""
    products = db.get_all_products()
    targets = config_loader.get_products()
    # Build priority lookup
    priority_map = {t.name: t.priority for t in targets}
    
    result = []
    for p in products:
        last_scan = db.get_last_scan(p["id"])
        result.append({
            "name": p["name"],
            "shop": p["shop"],
            "url": p["url"],
            "priority": priority_map.get(p["name"], p.get("priority", 3)),
            "status": last_scan["status"] if last_scan else "never_scanned",
            "last_scanned": last_scan["timestamp"] if last_scan else None,
            "price": last_scan.get("price") if last_scan else None,
        })
    return jsonify({"products": result, "monitor_running": monitor_running})


@app.route("/api/scan", methods=["POST"])
def api_trigger_scan():
    """Trigger a single scan."""
    global monitor_running
    if monitor_running:
        return jsonify({"error": "Monitor is already running"}), 409

    def run_scan():
        global monitor_running
        monitor_running = True
        try:
            m = get_monitor()
            m.scan_once()
        finally:
            monitor_running = False

    t = threading.Thread(target=run_scan, daemon=True)
    t.start()
    return jsonify({"message": "Scan started"})


@app.route("/api/monitor/start", methods=["POST"])
def api_start_monitor():
    """Start continuous monitoring in background."""
    global monitor_thread, monitor_running, _monitor_instance
    if monitor_running:
        return jsonify({"error": "Already running"}), 409

    def run_monitor():
        global monitor_running, _monitor_instance
        monitor_running = True
        try:
            _monitor_instance = get_monitor()
            _monitor_instance.run_loop()
        finally:
            monitor_running = False
            _monitor_instance = None

    monitor_thread = threading.Thread(target=run_monitor, daemon=True)
    monitor_thread.start()
    return jsonify({"message": "Monitoring started"})


@app.route("/api/monitor/stop", methods=["POST"])
def api_stop_monitor():
    """Stop continuous monitoring gracefully."""
    global monitor_running, _monitor_instance
    if _monitor_instance:
        _monitor_instance.stop()
    monitor_running = False
    return jsonify({"message": "Stop signal sent"})


@app.route("/api/config", methods=["GET"])
def api_get_config():
    """Get current configuration."""
    scan_cfg = config_loader.get_scan_config()
    alert_cfg = config_loader.get_alert_config()
    products = config_loader.get_products()
    return jsonify({
        "scan_config": {
            "scan_interval_seconds": scan_cfg.scan_interval_seconds,
            "high_priority_interval_seconds": scan_cfg.high_priority_interval_seconds,
            "min_delay_seconds": scan_cfg.min_delay_seconds,
            "max_delay_seconds": scan_cfg.max_delay_seconds,
            "timeout_seconds": scan_cfg.timeout_seconds,
            "block_pause_seconds": scan_cfg.block_pause_seconds,
            "max_retries": scan_cfg.max_retries,
            "alert_on_unknown_change": scan_cfg.alert_on_unknown_change,
        },
        "alerts": {
            "telegram_configured": bool(alert_cfg.telegram_bot_token and alert_cfg.telegram_chat_id),
            "discord_configured": bool(alert_cfg.discord_webhook_url),
        },
        "products": [
            {
                "name": p.name, "shop": p.shop, "url": p.url,
                "priority": p.priority, "kind": p.kind,
                "render_mode": p.render_mode,
                "in_stock_terms": p.in_stock_terms,
                "out_of_stock_terms": p.out_of_stock_terms,
                "address": p.address,
            }
            for p in products
        ],
    })


@app.route("/api/config/scan", methods=["POST"])
def api_update_scan_config():
    """Update scan configuration."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400
    allowed_keys = {
        "scan_interval_seconds", "high_priority_interval_seconds",
        "min_delay_seconds", "max_delay_seconds", "timeout_seconds",
        "block_pause_seconds", "max_retries", "alert_on_unknown_change",
    }
    updates = {k: v for k, v in data.items() if k in allowed_keys}
    if not updates:
        return jsonify({"error": "No valid fields provided"}), 400
    config_loader.update_scan_config(updates)
    config_loader.save(CONFIG_FILE)
    return jsonify({"message": "Scan config updated", "updated": updates})


@app.route("/api/config/alerts", methods=["POST"])
def api_update_alert_config():
    """Update alert configuration (non-sensitive only, use .env for tokens)."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400
    allowed_keys = {"telegram_bot_token", "telegram_chat_id", "discord_webhook_url"}
    updates = {k: v for k, v in data.items() if k in allowed_keys}
    if not updates:
        return jsonify({"error": "No valid fields provided"}), 400
    config_loader.update_alert_config(updates)
    config_loader.save(CONFIG_FILE)
    return jsonify({"message": "Alert config updated"})


@app.route("/api/config/products", methods=["POST"])
def api_add_product():
    """Add a new product target."""
    data = request.get_json()
    if not data or not data.get("name") or not data.get("url") or not data.get("shop"):
        return jsonify({"error": "name, url, and shop are required"}), 400
    new_target = {
        "name": data["name"], "url": data["url"], "shop": data["shop"],
        "priority": data.get("priority", 3),
        "kind": data.get("kind", "product"),
        "render_mode": data.get("render_mode", "auto"),
        "address": data.get("address", ""),
        "in_stock_terms": data.get("in_stock_terms", ["In den Warenkorb", "Verfügbar"]),
        "out_of_stock_terms": data.get("out_of_stock_terms", ["Nicht verfügbar", "Ausverkauft"]),
    }
    if "targets" not in config_loader.raw_config:
        config_loader.raw_config["targets"] = []
    config_loader.raw_config["targets"].append(new_target)
    config_loader.save(CONFIG_FILE)
    return jsonify({"message": f"Product '{data['name']}' added"})


@app.route("/api/config/products/<int:index>", methods=["DELETE"])
def api_delete_product(index):
    """Delete a product target by index."""
    targets = config_loader.raw_config.get("targets", [])
    if index < 0 or index >= len(targets):
        return jsonify({"error": "Invalid product index"}), 404
    removed = targets.pop(index)
    config_loader.save(CONFIG_FILE)
    return jsonify({"message": f"Product '{removed.get('name', index)}' removed"})


@app.route("/api/stats")
def api_stats():
    """Get scan statistics."""
    stats = db.get_scan_stats()
    return jsonify(stats)


@app.route("/settings")
def settings_page():
    """Settings management page."""
    scan_config = config_loader.get_scan_config()
    alert_config = config_loader.get_alert_config()
    location_config = config_loader.get_location_config()
    targets = config_loader.get_products()
    return render_template("settings.html",
        scan_config=scan_config,
        alert_config=alert_config,
        location_config=location_config,
        targets=targets,
        monitor_running=monitor_running,
    )


@app.route("/logs")
def logs_page():
    """Live log viewer page."""
    log_file = os.path.join(BASE_DIR, "restock_monitor.log")
    lines = []
    if os.path.exists(log_file):
        try:
            with open(log_file, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[-200:]  # last 200 lines
        except Exception:
            pass
    return render_template("logs.html", log_lines=lines, monitor_running=monitor_running)


@app.route("/api/logs")
def api_logs():
    """Get recent log lines as JSON."""
    log_file = os.path.join(BASE_DIR, "restock_monitor.log")
    count = request.args.get("lines", 100, type=int)
    lines = []
    if os.path.exists(log_file):
        try:
            with open(log_file, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[-count:]
        except Exception:
            pass
    return jsonify({"lines": [l.rstrip() for l in lines]})


@app.route("/api/test-alerts", methods=["POST"])
def api_test_alerts():
    """Send a test alert to verify configuration."""
    from alerts import AlertRouter
    alert_cfg = config_loader.get_alert_config()
    router = AlertRouter(
        telegram_token=alert_cfg.telegram_bot_token,
        telegram_chat_id=alert_cfg.telegram_chat_id,
        discord_webhook=alert_cfg.discord_webhook_url,
    )
    success = router.test()
    if success:
        return jsonify({"message": "Test alert sent successfully"})
    return jsonify({"error": "No alert channels configured or all failed"}), 500


@app.route("/api/config/location", methods=["GET"])
def api_get_location():
    """Get current location configuration."""
    loc = config_loader.get_location_config()
    return jsonify({
        "enabled": loc.enabled,
        "home_address": loc.home_address,
        "home_lat": loc.home_lat,
        "home_lng": loc.home_lng,
        "radius_km": loc.radius_km,
    })


@app.route("/api/heatmap")
def api_heatmap():
    """Get restock heatmap data: when do shops typically have 'available' status."""
    hours = request.args.get("hours", 168, type=int)  # Default: last 7 days
    scans = db.get_recent_scans(hours=hours)
    
    # Build heatmap: shop -> hour -> count of "available" detections
    heatmap = {}  # {shop: {hour: count}}
    for s in scans:
        if s.get("status") == "available":
            shop = s.get("shop", "Unknown")
            try:
                ts = datetime.strptime(s["timestamp"], "%Y-%m-%d %H:%M:%S")
                hour = ts.hour
            except (ValueError, TypeError):
                continue
            if shop not in heatmap:
                heatmap[shop] = {h: 0 for h in range(24)}
            heatmap[shop][hour] = heatmap[shop].get(hour, 0) + 1
    
    # Also build day-of-week data
    weekday_data = {}  # {shop: {weekday: count}}
    for s in scans:
        if s.get("status") == "available":
            shop = s.get("shop", "Unknown")
            try:
                ts = datetime.strptime(s["timestamp"], "%Y-%m-%d %H:%M:%S")
                weekday = ts.strftime("%A")
            except (ValueError, TypeError):
                continue
            if shop not in weekday_data:
                weekday_data[shop] = {}
            weekday_data[shop][weekday] = weekday_data[shop].get(weekday, 0) + 1
    
    return jsonify({"heatmap": heatmap, "weekday": weekday_data, "hours_analyzed": hours})


@app.route("/heatmap")
def heatmap_page():
    """Restock heatmap analysis page."""
    return render_template("heatmap.html", monitor_running=monitor_running)


@app.route("/api/config/location", methods=["POST"])
def api_update_location():
    """Update location configuration."""
    data = request.get_json()
    if not data:
        return jsonify({"error": "No data provided"}), 400
    allowed_keys = {"enabled", "home_address", "home_lat", "home_lng", "radius_km"}
    updates = {}
    for k, v in data.items():
        if k in allowed_keys:
            if k in ("home_lat", "home_lng"):
                updates[k] = float(v) if v else None
            elif k == "radius_km":
                updates[k] = float(v)
            elif k == "enabled":
                updates[k] = bool(v)
            else:
                updates[k] = str(v)
    if not updates:
        return jsonify({"error": "No valid fields provided"}), 400
    config_loader.update_location_config(updates)
    config_loader.save(CONFIG_FILE)
    return jsonify({"message": "Standort aktualisiert", "updated": updates})


if __name__ == "__main__":
    print("=" * 50)
    print("  POKÉMON RESTOCK DASHBOARD")
    print("  Open: http://localhost:5000")
    print("=" * 50)
    # Use environment to control debug mode and binding
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    host_addr = os.environ.get('FLASK_HOST', '127.0.0.1')  # Default: localhost only
    port_num = int(os.environ.get('FLASK_PORT', '5000'))
    
    app.run(host=host_addr, port=port_num, debug=debug_mode)
