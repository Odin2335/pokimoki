#!/usr/bin/env python3
"""
Pokémon Restock Monitor v3
Fairer 24/7 Monitor mit:
- Playwright Browser Rendering
- Produkt-Erkennung
- SQLite Speicherung
- Telegram Alerts
- Recheck vor Alert
- Healthcheck
- Backoff bei 403/429/Fehlern

Keine Proxies, kein Captcha-Bypass, kein Auto-Checkout.
"""

import asyncio
import random
import sqlite3
import logging
import requests
from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import urljoin

from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError


# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────

CONFIG = {
    "telegram_bot_token": "8670524958:AAHvpHzMqnCEzp2UIG5bzFFuZuDTxiw-4To",
    "telegram_chat_id": "7978174398",

    "sites": [
        {
            "name": "Pokémon Center DE - TCG",
            "url": "https://www.pokemoncenter.com/de-de/category/trading-card-game",

            # Muss ggf. angepasst werden, falls 0 Produkte gefunden werden
            "product_selector": "a[href*='/product/']",

            "keywords": [
                "elite trainer box",
                "etb",
                "pokemon center",
                "booster bundle",
                "premium",
                "collection",
                "kollektion",
            ],
        }
    ],

    "db_file": "restock_monitor.db",

    # Fairer Rhythmus
    "min_interval_seconds": 300,   # 5 Minuten
    "max_interval_seconds": 600,   # 10 Minuten

    # Recheck vor Alert
    "confirm_alert_after_seconds": 75,

    # gleiche Meldung erst nach X Stunden erneut senden
    "alert_cooldown_hours": 12,

    # Healthcheck
    "healthcheck_every_hours": 12,

    # Browser Timeout
    "page_timeout_ms": 30000,

    # Headless = True für Server, False zum Testen sichtbar
    "headless": False,
}


# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger("restock-monitor-v3")


# ─────────────────────────────────────────────
# DB
# ─────────────────────────────────────────────

def db_connect():
    return sqlite3.connect(CONFIG["db_file"])


def db_init():
    with db_connect() as conn:
        cur = conn.cursor()

        cur.execute("""
        CREATE TABLE IF NOT EXISTS products (
            url TEXT PRIMARY KEY,
            site_name TEXT,
            title TEXT,
            status TEXT,
            price TEXT,
            first_seen TEXT,
            last_seen TEXT
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS alerts (
            event_id TEXT PRIMARY KEY,
            last_sent TEXT
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            site_name TEXT,
            checked_at TEXT,
            products_found INTEGER,
            result TEXT
        )
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """)

        conn.commit()


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def get_product(url: str):
    with db_connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT url, title, status, price FROM products WHERE url = ?", (url,))
        row = cur.fetchone()

    if not row:
        return None

    return {
        "url": row[0],
        "title": row[1],
        "status": row[2],
        "price": row[3],
    }


def save_product(site_name: str, product: dict):
    existing = get_product(product["url"])

    with db_connect() as conn:
        cur = conn.cursor()

        if existing:
            cur.execute("""
            UPDATE products
            SET site_name = ?, title = ?, status = ?, price = ?, last_seen = ?
            WHERE url = ?
            """, (
                site_name,
                product["title"],
                product["status"],
                product["price"],
                now_iso(),
                product["url"],
            ))
        else:
            cur.execute("""
            INSERT INTO products
            (url, site_name, title, status, price, first_seen, last_seen)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                product["url"],
                site_name,
                product["title"],
                product["status"],
                product["price"],
                now_iso(),
                now_iso(),
            ))

        conn.commit()


def log_check(site_name: str, products_found: int, result: str):
    with db_connect() as conn:
        cur = conn.cursor()
        cur.execute("""
        INSERT INTO checks (site_name, checked_at, products_found, result)
        VALUES (?, ?, ?, ?)
        """, (site_name, now_iso(), products_found, result))
        conn.commit()


def alert_allowed(event_id: str) -> bool:
    with db_connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT last_sent FROM alerts WHERE event_id = ?", (event_id,))
        row = cur.fetchone()

    if not row:
        return True

    last_sent = datetime.fromisoformat(row[0])
    cooldown = timedelta(hours=CONFIG["alert_cooldown_hours"])

    return datetime.now() - last_sent > cooldown


def mark_alert_sent(event_id: str):
    with db_connect() as conn:
        cur = conn.cursor()
        cur.execute("""
        INSERT OR REPLACE INTO alerts (event_id, last_sent)
        VALUES (?, ?)
        """, (event_id, now_iso()))
        conn.commit()


def get_meta(key: str):
    with db_connect() as conn:
        cur = conn.cursor()
        cur.execute("SELECT value FROM meta WHERE key = ?", (key,))
        row = cur.fetchone()

    return row[0] if row else None


def set_meta(key: str, value: str):
    with db_connect() as conn:
        cur = conn.cursor()
        cur.execute("""
        INSERT OR REPLACE INTO meta (key, value)
        VALUES (?, ?)
        """, (key, value))
        conn.commit()


# ─────────────────────────────────────────────
# TELEGRAM
# ─────────────────────────────────────────────

def send_telegram_message(message: str) -> bool:
    token = CONFIG["telegram_bot_token"]
    chat_id = CONFIG["telegram_chat_id"]

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }

    try:
        response = requests.post(url, json=payload, timeout=15)
        response.raise_for_status()
        logger.info("Telegram Nachricht gesendet.")
        return True
    except requests.RequestException as e:
        logger.error(f"Telegram Fehler: {e}")
        return False


def format_alert(site_name: str, event_type: str, product: dict) -> str:
    headlines = {
        "new_product": "🆕 Neues Produkt erkannt",
        "restock": "🔥 RESTOCK erkannt",
        "price_change": "💸 Preisänderung erkannt",
    }

    status_map = {
        "available": "✅ verfügbar",
        "sold_out": "❌ ausverkauft",
        "unknown": "❓ unbekannt",
    }

    headline = headlines.get(event_type, "🚨 Änderung erkannt")
    status = status_map.get(product["status"], product["status"])
    price = product["price"] or "unbekannt"

    return (
        f"{headline}\n\n"
        f"📦 <b>{site_name}</b>\n"
        f"🎴 <b>{product['title']}</b>\n"
        f"📌 Status: <b>{status}</b>\n"
        f"💰 Preis: <b>{price}</b>\n"
        f"🔗 <a href=\"{product['url']}\">Produkt öffnen</a>\n\n"
        f"⏰ {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}"
    )


# ─────────────────────────────────────────────
# TEXT / ERKENNUNG
# ─────────────────────────────────────────────

def normalize_text(text: str) -> str:
    return " ".join((text or "").lower().split())


def guess_status(text: str) -> str:
    t = normalize_text(text)

    available_words = [
        "in den warenkorb",
        "add to cart",
        "jetzt kaufen",
        "verfügbar",
        "available",
    ]

    sold_out_words = [
        "ausverkauft",
        "sold out",
        "nicht verfügbar",
        "unavailable",
        "out of stock",
    ]

    for word in available_words:
        if word in t:
            return "available"

    for word in sold_out_words:
        if word in t:
            return "sold_out"

    return "unknown"


def guess_price(text: str):
    import re

    text = text or ""

    patterns = [
        r"\d{1,3}[,.]\d{2}\s?€",
        r"€\s?\d{1,3}[,.]\d{2}",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0).replace(" ", "")

    return None


def is_relevant(product: dict, keywords: list[str]) -> bool:
    if not keywords:
        return True

    haystack = normalize_text(product["title"] + " " + product["url"])
    return any(keyword.lower() in haystack for keyword in keywords)


def build_event_id(event_type: str, product: dict) -> str:
    return f"{event_type}:{product['url']}:{product['status']}:{product['price']}"


# ─────────────────────────────────────────────
# PLAYWRIGHT
# ─────────────────────────────────────────────

async def open_page_and_extract(page, site: dict) -> list[dict]:
    url = site["url"]
    selector = site["product_selector"]

    logger.info(f"Öffne Seite: {url}")

    await page.goto(url, wait_until="domcontentloaded", timeout=CONFIG["page_timeout_ms"])

    # Extra warten, falls Produkte per JS nachladen
    await page.wait_for_timeout(5000)

    try:
        await page.wait_for_selector(selector, timeout=10000)
    except PlaywrightTimeoutError:
        logger.warning("Produkt-Selector wurde nicht gefunden.")
        return []

    elements = await page.query_selector_all(selector)

    products = {}

    for element in elements:
        href = await element.get_attribute("href")
        if not href:
            continue

        product_url = urljoin(url, href)

        title = normalize_display(await element.inner_text())

        parent_text = ""
        parent = await element.query_selector("xpath=..")
        if parent:
            try:
                parent_text = normalize_display(await parent.inner_text())
            except Exception:
                parent_text = ""

        combined_text = f"{title} {parent_text}"

        if not title:
            title = "Unbekanntes Produkt"

        products[product_url] = {
            "title": title,
            "url": product_url,
            "status": guess_status(combined_text),
            "price": guess_price(combined_text),
        }

    return list(products.values())


def normalize_display(text: str) -> str:
    return " ".join((text or "").split())


# ─────────────────────────────────────────────
# EVENT LOGIK
# ─────────────────────────────────────────────

def detect_event(product: dict):
    old = get_product(product["url"])

    if old is None:
        return "new_product"

    if old["status"] == "sold_out" and product["status"] == "available":
        return "restock"

    if old["price"] and product["price"] and old["price"] != product["price"]:
        return "price_change"

    return None


async def confirm_product(context, site: dict, target_url: str):
    wait = CONFIG["confirm_alert_after_seconds"]
    logger.info(f"Recheck in {wait} Sekunden...")
    await asyncio.sleep(wait)

    page = await context.new_page()

    try:
        products = await open_page_and_extract(page, site)

        for product in products:
            if product["url"] == target_url:
                logger.info("Recheck bestätigt.")
                return product

        logger.info("Recheck nicht bestätigt.")
        return None

    finally:
        await page.close()


async def check_site(context, site: dict):
    page = await context.new_page()

    try:
        products = await open_page_and_extract(page, site)
        logger.info(f"{len(products)} Produkte gefunden.")

        if len(products) == 0:
            log_check(site["name"], 0, "no_products_found")
            return "no_products_found"

        log_check(site["name"], len(products), "ok")

        events_to_send = []

        for product in products:
            if not is_relevant(product, site.get("keywords", [])):
                save_product(site["name"], product)
                continue

            event_type = detect_event(product)

            if event_type:
                event_id = build_event_id(event_type, product)

                if alert_allowed(event_id):
                    events_to_send.append((event_type, event_id, product))
                else:
                    logger.info("Alert wegen Cooldown übersprungen.")

            save_product(site["name"], product)

        for event_type, event_id, product in events_to_send:
            confirmed = await confirm_product(context, site, product["url"])

            if not confirmed:
                continue

            message = format_alert(site["name"], event_type, confirmed)

            if send_telegram_message(message):
                mark_alert_sent(event_id)

        return "ok"

    except PlaywrightTimeoutError:
        logger.warning("Timeout beim Laden.")
        log_check(site["name"], 0, "timeout")
        return "timeout"

    except Exception as e:
        logger.exception(f"Fehler bei check_site: {e}")
        log_check(site["name"], 0, "error")
        return "error"

    finally:
        await page.close()


# ─────────────────────────────────────────────
# HEALTHCHECK
# ─────────────────────────────────────────────

def should_send_healthcheck() -> bool:
    last = get_meta("last_healthcheck")

    if not last:
        return True

    last_time = datetime.fromisoformat(last)
    return datetime.now() - last_time > timedelta(hours=CONFIG["healthcheck_every_hours"])


def send_healthcheck():
    with db_connect() as conn:
        cur = conn.cursor()

        cur.execute("SELECT COUNT(*) FROM products")
        product_count = cur.fetchone()[0]

        cur.execute("""
        SELECT checked_at, site_name, products_found, result
        FROM checks
        ORDER BY id DESC
        LIMIT 1
        """)
        last_check = cur.fetchone()

    if last_check:
        checked_at, site_name, products_found, result = last_check
        last_info = (
            f"Letzter Check: {checked_at}\n"
            f"Seite: {site_name}\n"
            f"Produkte gefunden: {products_found}\n"
            f"Status: {result}"
        )
    else:
        last_info = "Noch kein Check vorhanden."

    message = (
        "✅ <b>Monitor Healthcheck</b>\n\n"
        f"Gespeicherte Produkte: <b>{product_count}</b>\n"
        f"{last_info}"
    )

    if send_telegram_message(message):
        set_meta("last_healthcheck", now_iso())


# ─────────────────────────────────────────────
# LOOP
# ─────────────────────────────────────────────

def calculate_wait(results: list[str]) -> int:
    if any(r in ["timeout", "error"] for r in results):
        wait = random.randint(900, 1800)
        logger.warning(f"Fehler-Backoff: {wait} Sekunden.")
        return wait

    if any(r in ["no_products_found"] for r in results):
        wait = random.randint(900, 1800)
        logger.warning(f"Selector/No-Products Backoff: {wait} Sekunden.")
        return wait

    return random.randint(
        CONFIG["min_interval_seconds"],
        CONFIG["max_interval_seconds"],
    )


async def run_monitor():
    db_init()

    logger.info("=" * 60)
    logger.info("Pokémon Restock Monitor v3 gestartet")
    logger.info("=" * 60)

    send_telegram_message("✅ Pokémon Restock Monitor v3 gestartet.")

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=CONFIG["headless"],
        )

        context = await browser.new_context(
            locale="de-DE",
            viewport={"width": 1365, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )

        try:
            while True:
                results = []

                for site in CONFIG["sites"]:
                    result = await check_site(context, site)
                    results.append(result)

                    await asyncio.sleep(random.randint(5, 12))

                if should_send_healthcheck():
                    send_healthcheck()

                wait = calculate_wait(results)
                logger.info(f"Nächster Check in {wait} Sekunden.")
                await asyncio.sleep(wait)

        except KeyboardInterrupt:
            logger.info("Monitor beendet.")

        finally:
            await context.close()
            await browser.close()


if __name__ == "__main__":
    asyncio.run(run_monitor())