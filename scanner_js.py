#!/usr/bin/env python3
"""
Playwright-based scanner for JavaScript-heavy retail sites.
Falls back gracefully if Playwright is not installed.
"""

import logging
import time
import random
from typing import Tuple, Optional
from urllib.parse import urlparse

logger = logging.getLogger("scanner_js")

# Lazy-load flag
_PLAYWRIGHT_AVAILABLE = None


def is_playwright_available() -> bool:
    """Check if Playwright is installed and usable."""
    global _PLAYWRIGHT_AVAILABLE
    if _PLAYWRIGHT_AVAILABLE is None:
        try:
            from playwright.sync_api import sync_playwright
            _PLAYWRIGHT_AVAILABLE = True
        except ImportError:
            _PLAYWRIGHT_AVAILABLE = False
            logger.warning(
                "Playwright not installed. JS-heavy sites won't render properly. "
                "Install with: pip install playwright && playwright install chromium"
            )
    return _PLAYWRIGHT_AVAILABLE


class PlaywrightScanner:
    """
    Headless browser scanner for sites that require JavaScript rendering.
    MediaMarkt, Saturn, Müller, Rossmann etc. all need this.
    """

    # Shops known to require JS rendering
    JS_REQUIRED_DOMAINS = {
        "mediamarkt.de",
        "saturn.de",
        "mueller.de",
        "rossmann.de",
        "pokemoncenter.com",
        "otto.de",
        "kaufland.de",
    }

    def __init__(self, headless: bool = True, timeout_ms: int = 30000,
                 min_delay: int = 5, max_delay: int = 15,
                 proxy_rotator=None):
        self._pw = None
        self._browser = None
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.min_delay = min_delay
        self.max_delay = max_delay
        self._last_request_time = 0
        self.proxy_rotator = proxy_rotator

    def _ensure_browser(self):
        """Lazily start browser on first use."""
        if self._browser is not None:
            return

        if not is_playwright_available():
            raise RuntimeError(
                "Playwright is not installed. Run: pip install playwright && playwright install chromium"
            )

        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()

        launch_args = {
            "headless": self.headless,
            "args": [
                "--disable-blink-features=AutomationControlled",
                "--disable-dev-shm-usage",
                "--no-sandbox",
            ],
        }

        # Add proxy if available
        if self.proxy_rotator and self.proxy_rotator.enabled:
            proxy_url = self.proxy_rotator.get_next_url()
            if proxy_url:
                launch_args["proxy"] = {"server": proxy_url}
                logger.info(f"Playwright using proxy: {proxy_url[:30]}...")

        self._browser = self._pw.chromium.launch(**launch_args)
        logger.info("✓ Playwright browser started")

    def _apply_delay(self):
        """Random delay between requests."""
        elapsed = time.time() - self._last_request_time
        delay = random.uniform(self.min_delay, self.max_delay)
        if elapsed < delay:
            sleep_time = delay - elapsed
            logger.debug(f"JS scanner delay: {sleep_time:.1f}s")
            time.sleep(sleep_time)
        self._last_request_time = time.time()

    def fetch(self, url: str) -> Tuple[int, str]:
        """
        Fetch a URL with a real browser, wait for JS rendering.
        Returns (status_code, rendered_html).
        """
        self._ensure_browser()
        self._apply_delay()

        context = self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            viewport={"width": 1920, "height": 1080},
            locale="de-DE",
            timezone_id="Europe/Berlin",
        )

        page = context.new_page()

        # Block unnecessary resources to speed up loading
        page.route("**/*.{png,jpg,jpeg,gif,svg,ico,woff,woff2,ttf,eot}", 
                    lambda route: route.abort())
        page.route("**/analytics**", lambda route: route.abort())
        page.route("**/tracking**", lambda route: route.abort())
        page.route("**/google-analytics**", lambda route: route.abort())

        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            status_code = response.status if response else 0

            # Wait for dynamic content to load
            page.wait_for_timeout(3000)

            # Try to wait for common product containers
            for selector in [
                "[data-test='product-list']",
                ".product-list",
                ".search-results",
                ".product-grid",
                "main",
                "article",
            ]:
                try:
                    page.wait_for_selector(selector, timeout=5000)
                    break
                except Exception:
                    continue

            html = page.content()
            logger.info(f"✓ JS-rendered: {url} (HTTP {status_code}, {len(html)} chars)")
            return status_code, html

        except Exception as e:
            logger.error(f"Playwright fetch failed for {url}: {e}")
            raise
        finally:
            context.close()

    @classmethod
    def needs_js(cls, url: str, shop: str = "") -> bool:
        """Check if a URL/shop is known to need JavaScript rendering."""
        domain = urlparse(url).netloc.lower()
        # Check against known JS domains
        for js_domain in cls.JS_REQUIRED_DOMAINS:
            if js_domain in domain:
                return True
        return False

    def check_add_to_cart(self, url: str) -> dict:
        """
        Check if an 'Add to Cart' button exists and is clickable.
        Returns {'found': bool, 'enabled': bool, 'text': str}
        """
        self._ensure_browser()
        context = self._browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
            viewport={"width": 1920, "height": 1080},
            locale="de-DE",
        )
        page = context.new_page()
        result = {"found": False, "enabled": False, "text": ""}

        try:
            page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(3000)

            # Common add-to-cart selectors for German shops
            selectors = [
                "button[data-test='add-to-cart']",
                "button.add-to-cart",
                "button.addToCart",
                "#addToCart",
                "[data-testid='add-to-cart-button']",
                "button[name='add']",
                ".product-submit button",
                "button.buy-btn",
                "input[type='submit'][value*='Warenkorb']",
            ]

            # Also try text-based matching
            text_patterns = [
                "In den Warenkorb",
                "In den warenkorb",
                "Warenkorb",
                "Add to cart",
                "Add to basket",
                "Jetzt kaufen",
                "Kaufen",
            ]

            # Try selectors first
            for sel in selectors:
                try:
                    btn = page.query_selector(sel)
                    if btn:
                        result["found"] = True
                        result["text"] = btn.inner_text().strip()[:50]
                        result["enabled"] = btn.is_enabled() and btn.is_visible()
                        logger.info(f"🛒 Cart button found via selector: {sel} (enabled={result['enabled']})")
                        return result
                except Exception:
                    continue

            # Fallback: text-based search
            for text in text_patterns:
                try:
                    btn = page.query_selector(f"button:has-text('{text}')")
                    if not btn:
                        btn = page.query_selector(f"a:has-text('{text}')")
                    if btn:
                        result["found"] = True
                        result["text"] = btn.inner_text().strip()[:50]
                        result["enabled"] = btn.is_enabled() and btn.is_visible()
                        logger.info(f"🛒 Cart button found via text '{text}' (enabled={result['enabled']})")
                        return result
                except Exception:
                    continue

            logger.debug(f"No cart button found on {url}")
            return result

        except Exception as e:
            logger.warning(f"Cart check failed: {e}")
            return result
        finally:
            context.close()

    def close(self):
        """Clean up browser resources."""
        if self._browser:
            try:
                self._browser.close()
            except Exception:
                pass
            self._browser = None
        if self._pw:
            try:
                self._pw.stop()
            except Exception:
                pass
            self._pw = None

    def __del__(self):
        self.close()


class SmartScanner:
    """
    Automatically picks HTTP or Playwright based on the target shop.
    Falls back to Playwright if HTTP returns too little content.
    """

    MIN_CONTENT_LENGTH = 200  # If extracted text is shorter, page probably needs JS

    def __init__(self, http_scanner, js_scanner: Optional[PlaywrightScanner] = None):
        self.http = http_scanner
        self.js = js_scanner
        self._js_fallback_domains = set()  # domains that needed JS previously

    def fetch(self, url: str, shop: str = "") -> Tuple[int, str]:
        """
        Fetch URL with best available method.
        1. Known JS shops → Playwright directly
        2. Previously-failed domains → Playwright
        3. Try HTTP first → fallback to Playwright if empty
        """
        domain = urlparse(url).netloc.lower()

        # Route 1: Known JS shop or previously failed with HTTP
        use_js = (
            PlaywrightScanner.needs_js(url, shop) or
            domain in self._js_fallback_domains
        )

        if use_js and self.js:
            logger.info(f"Using Playwright for {shop or domain}")
            return self.js.fetch(url)

        # Route 2: Try HTTP first
        try:
            from scanner import BlockDetected
            status_code, html = self.http.fetch(url)

            # Check if we got meaningful content
            text = self.http.extract_text(html)
            if len(text.strip()) < self.MIN_CONTENT_LENGTH and self.js:
                logger.info(
                    f"HTTP returned only {len(text)} chars for {shop or domain}, "
                    f"retrying with Playwright"
                )
                self._js_fallback_domains.add(domain)
                return self.js.fetch(url)

            return status_code, html

        except BlockDetected:
            # Don't fallback to Playwright on blocks - respect the block
            raise
        except Exception as e:
            # On HTTP error, try Playwright as fallback
            if self.js:
                logger.warning(f"HTTP failed ({e}), trying Playwright for {shop or domain}")
                return self.js.fetch(url)
            raise

    def close(self):
        """Clean up resources."""
        if self.js:
            self.js.close()
