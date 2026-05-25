#!/usr/bin/env python3
"""
HTTP scanner base module for Pokémon restock monitoring.
Handles requests, headers, timeouts, block detection, rate limiting, retries.
"""

import requests
import hashlib
import logging
import time
import random
import functools
from typing import Tuple, Optional, Dict
from bs4 import BeautifulSoup
from urllib.parse import urlparse

logger = logging.getLogger("scanner")


# ---------------------------------------------------------------------------
# Retry decorator with exponential backoff
# ---------------------------------------------------------------------------
def retry_with_backoff(max_retries: int = 3, base_delay: float = 5.0, max_delay: float = 60.0):
    """Decorator: retry on transient errors with exponential backoff + jitter."""
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except BlockDetected:
                    raise  # Don't retry on blocks
                except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as e:
                    last_exception = e
                    if attempt == max_retries - 1:
                        raise
                    delay = min(base_delay * (2 ** attempt), max_delay)
                    delay += random.uniform(0, delay * 0.25)  # jitter
                    logger.warning(f"Retry {attempt + 1}/{max_retries} in {delay:.1f}s: {e}")
                    time.sleep(delay)
            raise last_exception
        return wrapper
    return decorator


# ---------------------------------------------------------------------------
# Per-domain rate limiter
# ---------------------------------------------------------------------------
class DomainRateLimiter:
    """Track per-domain request timing to avoid overwhelming any single server."""

    def __init__(self):
        self._last_request: Dict[str, float] = {}   # domain -> timestamp
        self._request_counts: Dict[str, int] = {}     # domain -> count in last hour
        self._block_until: Dict[str, float] = {}      # domain -> unblock timestamp

    @staticmethod
    def _domain(url: str) -> str:
        return urlparse(url).netloc.lower()

    def is_blocked(self, url: str) -> bool:
        domain = self._domain(url)
        if domain in self._block_until:
            if time.time() < self._block_until[domain]:
                return True
            del self._block_until[domain]
        return False

    def block_remaining(self, url: str) -> int:
        """Seconds remaining in block, or 0."""
        domain = self._domain(url)
        if domain in self._block_until:
            remaining = int(self._block_until[domain] - time.time())
            return max(0, remaining)
        return 0

    def mark_blocked(self, url: str, pause_seconds: int):
        domain = self._domain(url)
        self._block_until[domain] = time.time() + pause_seconds
        logger.warning(f"⏸️  {domain} blocked for {pause_seconds}s")

    def wait_for_domain(self, url: str, min_delay: float, max_delay: float):
        """Wait appropriate time before requesting this domain."""
        domain = self._domain(url)
        now = time.time()
        elapsed = now - self._last_request.get(domain, 0)
        delay = random.uniform(min_delay, max_delay)

        if elapsed < delay:
            sleep_time = delay - elapsed
            logger.debug(f"Rate limit {domain}: waiting {sleep_time:.1f}s")
            time.sleep(sleep_time)

        self._last_request[domain] = time.time()
        self._request_counts[domain] = self._request_counts.get(domain, 0) + 1


class BlockDetected(Exception):
    """Raised when server blocks or rate-limits the scanner."""
    pass


# ---------------------------------------------------------------------------
# Proxy rotator
# ---------------------------------------------------------------------------
class ProxyRotator:
    """Rotate through a list of proxy servers."""

    def __init__(self, proxies: list = None, strategy: str = "round_robin"):
        """
        proxies: list of proxy URLs, e.g. ["http://user:pass@host:port", "socks5://host:port"]
        strategy: "round_robin" or "random"
        """
        self.proxies = proxies or []
        self.strategy = strategy
        self._index = 0
        self._failed: Dict[str, int] = {}  # proxy -> consecutive failures

    @property
    def enabled(self) -> bool:
        return len(self.proxies) > 0

    def get_next(self) -> Optional[Dict[str, str]]:
        """Get next proxy as requests-compatible dict, or None if no proxies."""
        if not self.proxies:
            return None

        # Filter out proxies with too many consecutive failures
        available = [p for p in self.proxies if self._failed.get(p, 0) < 5]
        if not available:
            # Reset all failures and try again
            logger.warning("All proxies failed, resetting failure counts")
            self._failed.clear()
            available = self.proxies

        if self.strategy == "random":
            proxy_url = random.choice(available)
        else:  # round_robin
            self._index = self._index % len(available)
            proxy_url = available[self._index]
            self._index += 1

        return {"http": proxy_url, "https": proxy_url}

    def get_next_url(self) -> Optional[str]:
        """Get next proxy as a single URL string (for Playwright)."""
        if not self.proxies:
            return None
        available = [p for p in self.proxies if self._failed.get(p, 0) < 5]
        if not available:
            self._failed.clear()
            available = self.proxies
        if self.strategy == "random":
            return random.choice(available)
        self._index = self._index % len(available)
        url = available[self._index]
        self._index += 1
        return url

    def mark_success(self, proxy_url: str):
        """Reset failure counter for a proxy."""
        # Extract the URL from the dict if needed
        if proxy_url in self._failed:
            self._failed[proxy_url] = 0

    def mark_failure(self, proxy_url: str):
        """Record a failure for a proxy."""
        self._failed[proxy_url] = self._failed.get(proxy_url, 0) + 1
        if self._failed[proxy_url] >= 3:
            logger.warning(f"Proxy {proxy_url[:30]}... has {self._failed[proxy_url]} failures")

    def health_check(self) -> list:
        """Test all proxies and remove dead ones. Returns list of working proxies."""
        if not self.proxies:
            return []
        working = []
        for proxy_url in self.proxies:
            try:
                proxies = {"http": proxy_url, "https": proxy_url}
                r = requests.get("https://httpbin.org/ip", proxies=proxies, timeout=10)
                if r.status_code == 200:
                    working.append(proxy_url)
                    logger.info(f"✓ Proxy OK: {proxy_url[:40]}...")
                else:
                    logger.warning(f"✗ Proxy failed (HTTP {r.status_code}): {proxy_url[:40]}...")
            except Exception as e:
                logger.warning(f"✗ Proxy dead: {proxy_url[:40]}... ({e})")
        removed = len(self.proxies) - len(working)
        if removed:
            logger.warning(f"Removed {removed} dead proxies, {len(working)} remaining")
        self.proxies = working
        return working

    def summary(self) -> str:
        if not self.proxies:
            return "No proxies configured"
        failed = sum(1 for v in self._failed.values() if v >= 5)
        return f"{len(self.proxies)} proxies ({self.strategy}), {failed} exhausted"


class HTTPScanner:
    """HTTP request scanner with defensive monitoring."""
    
    # Common User-Agent strings (rotate for naturalness)
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.2 Safari/605.1.15",
    ]
    
    BLOCK_SIGNALS = [
        "access denied",
        "403 forbidden",
        "error 15",
        "blocked by our security",
        "request was blocked",
        "too many requests",
        "please try again later",
        "cloudflare",
        "security check",
    ]
    
    def __init__(self, timeout: int = 20, min_delay: int = 3, max_delay: int = 12,
                 max_retries: int = 3, proxy_rotator: Optional[ProxyRotator] = None):
        self.timeout = timeout
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_retries = max_retries
        self.rate_limiter = DomainRateLimiter()
        self.proxy_rotator = proxy_rotator or ProxyRotator()
    
    def _get_headers(self, url: str) -> dict:
        """Generate realistic headers for HTTP request."""
        domain = urlparse(url).netloc
        return {
            "User-Agent": random.choice(self.USER_AGENTS),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
            "Accept-Encoding": "gzip, deflate, br",
            "DNT": "1",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Referer": f"https://{domain}/",
        }
    
    def _apply_delay(self, url: str):
        """Apply per-domain rate limiting."""
        self.rate_limiter.wait_for_domain(url, self.min_delay, self.max_delay)
    
    def _is_blocked(self, status_code: int, html: str) -> bool:
        """Detect if server blocked the request."""
        if status_code in [403, 429]:
            logger.warning(f"Blocking status code: {status_code}")
            return True
        
        html_lower = html.lower()
        for signal in self.BLOCK_SIGNALS:
            if signal in html_lower:
                logger.warning(f"Block signal detected: {signal}")
                return True
        
        return False
    
    @retry_with_backoff(max_retries=3, base_delay=5.0, max_delay=60.0)
    def fetch(self, url: str) -> Tuple[int, str]:
        """
        Fetch a URL with defensive request handling + automatic retry.
        Returns (status_code, html_content) or raises BlockDetected.
        """
        if self.rate_limiter.is_blocked(url):
            remaining = self.rate_limiter.block_remaining(url)
            raise BlockDetected(f"Domain still blocked ({remaining}s remaining)")

        self._apply_delay(url)
        
        proxies = self.proxy_rotator.get_next() if self.proxy_rotator.enabled else None
        proxy_url = list(proxies.values())[0] if proxies else None

        try:
            response = requests.get(
                url,
                headers=self._get_headers(url),
                timeout=self.timeout,
                allow_redirects=True,
                proxies=proxies
            )
            
            if self._is_blocked(response.status_code, response.text):
                if proxy_url:
                    self.proxy_rotator.mark_failure(proxy_url)
                self.rate_limiter.mark_blocked(url, 1800)
                raise BlockDetected(f"Server blocked request (status: {response.status_code})")
            
            if proxy_url:
                self.proxy_rotator.mark_success(proxy_url)

            via = f" via proxy" if proxy_url else ""
            logger.info(f"✓ Fetched: {url} (HTTP {response.status_code}{via})")
            return response.status_code, response.text
        
        except requests.Timeout:
            logger.error(f"Timeout fetching {url}")
            raise
        except requests.RequestException as e:
            logger.error(f"Request failed: {e}")
            raise
    
    def extract_text(self, html: str) -> str:
        """Extract clean text from HTML, removing scripts/styles."""
        soup = BeautifulSoup(html, "html.parser")
        
        # Remove script and style tags
        for tag in soup(["script", "style", "noscript", "meta"]):
            tag.decompose()
        
        # Get text
        text = soup.get_text(separator=" ", strip=True)
        
        # Clean up excessive whitespace
        text = " ".join(text.split())
        
        return text
    
    def get_page_title(self, html: str) -> Optional[str]:
        """Extract page title from HTML."""
        soup = BeautifulSoup(html, "html.parser")
        title_tag = soup.find("title")
        return title_tag.get_text(strip=True) if title_tag else None
    
    @staticmethod
    def hash_content(content: str) -> str:
        """Create SHA256 hash of content."""
        return hashlib.sha256(content.encode('utf-8')).hexdigest()

    def extract_by_selector(self, html: str, css_selector: str) -> Optional[str]:
        """Extract text from a specific CSS selector (for targeted detection)."""
        try:
            soup = BeautifulSoup(html, "html.parser")
            elements = soup.select(css_selector)
            if elements:
                return " ".join(el.get_text(strip=True) for el in elements)
        except Exception as e:
            logger.debug(f"Selector '{css_selector}' failed: {e}")
        return None


class ScanResult:
    """Result of a single product scan."""
    
    def __init__(self, product_name: str, url: str, shop: str):
        self.product_name = product_name
        self.url = url
        self.shop = shop
        self.status = None
        self.detected_text = None
        self.page_title = None
        self.content_hash = None
        self.http_status = None
        self.error = None
        self.timestamp = time.time()
    
    def __repr__(self):
        return f"<ScanResult {self.shop}/{self.product_name}: {self.status}>"
