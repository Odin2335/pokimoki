#!/usr/bin/env python3
"""
Status detection module for Pokémon restock monitoring.
Detects in-stock/out-of-stock status based on keyword matching.
Extracts prices from page content.
"""

import re
import logging
from typing import Optional, List, Tuple
from enum import Enum

logger = logging.getLogger("detector")


# ---------------------------------------------------------------------------
# Price extraction
# ---------------------------------------------------------------------------
PRICE_PATTERNS = [
    r'(\d{1,4}[.,]\d{2})\s*€',
    r'€\s*(\d{1,4}[.,]\d{2})',
    r'EUR\s*(\d{1,4}[.,]\d{2})',
    r'(\d{1,4}[.,]\d{2})\s*EUR',
    r'Preis[:\s]+(\d{1,4}[.,]\d{2})',
    r'price["\s:]+(\d{1,4}[.,]\d{2})',
]


def extract_prices(text: str) -> List[float]:
    """
    Extract all prices from page text.
    Returns sorted list of unique prices in EUR.
    """
    prices = []
    for pattern in PRICE_PATTERNS:
        for match in re.finditer(pattern, text, re.IGNORECASE):
            price_str = match.group(1).replace(',', '.')
            try:
                price = float(price_str)
                if 0.50 < price < 10000:  # reasonable Pokémon product range
                    prices.append(price)
            except ValueError:
                pass
    return sorted(set(prices))


def find_lowest_price(text: str) -> Optional[float]:
    """Find the lowest price mentioned on a page."""
    prices = extract_prices(text)
    return prices[0] if prices else None


# ---------------------------------------------------------------------------
# Stock quantity extraction
# ---------------------------------------------------------------------------
QUANTITY_PATTERNS = [
    r'[Nn]ur\s+noch\s+(\d+)\s+(?:verfügbar|auf Lager|Stück|vorrätig|übrig)',
    r'(\d+)\s+(?:Stück|Artikel)\s+(?:verfügbar|auf Lager|vorrätig)',
    r'(?:Verfügbar|Lagerbestand|Bestand)[:\s]+(\d+)',
    r'(?:Only|nur)\s+(\d+)\s+left',
    r'(\d+)\s+(?:left|remaining)\s+in\s+stock',
    r'Menge[:\s]+(\d+)',
    r'(?:quantity|qty)[:\s]+(\d+)',
]


def extract_stock_quantity(text: str) -> Optional[int]:
    """
    Extract stock quantity from page text.
    Returns the quantity if found, or None.
    E.g. "Nur noch 3 verfügbar" → 3
    """
    for pattern in QUANTITY_PATTERNS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            try:
                qty = int(match.group(1))
                if 0 < qty < 10000:
                    return qty
            except ValueError:
                pass
    return None


class StockStatus(Enum):
    """Stock status enumeration."""
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    OUT_OF_STOCK = "out_of_stock"
    UNKNOWN = "unknown"


class StatusDetector:
    """Keyword-based stock status detection."""
    
    # Universal fallback keywords that work across many German shops
    UNIVERSAL_IN_STOCK = [
        "in den warenkorb",
        "zum warenkorb hinzufügen",
        "jetzt kaufen",
        "sofort lieferbar",
        "auf lager",
        "verfügbar",
        "add to cart",
        "add to bag",
        "buy now",
    ]
    
    UNIVERSAL_OUT_OF_STOCK = [
        "ausverkauft",
        "nicht verfügbar",
        "vergriffen",
        "sold out",
        "out of stock",
        "derzeit nicht",
        "leider nicht",
        "benachrichtigen",
        "notify me",
    ]
    
    def __init__(self, in_stock_keywords: List[str] = None, 
                 out_of_stock_keywords: List[str] = None):
        """
        Initialize detector with keywords.
        Keywords are case-insensitive and support partial matches.
        """
        self.in_stock_keywords = [kw.lower() for kw in (in_stock_keywords or [])]
        self.out_of_stock_keywords = [kw.lower() for kw in (out_of_stock_keywords or [])]
        # Merge universal keywords (deduplicated)
        for kw in self.UNIVERSAL_IN_STOCK:
            if kw not in self.in_stock_keywords:
                self.in_stock_keywords.append(kw)
        for kw in self.UNIVERSAL_OUT_OF_STOCK:
            if kw not in self.out_of_stock_keywords:
                self.out_of_stock_keywords.append(kw)
    
    def detect(self, html_text: str, page_title: str = "") -> Tuple[StockStatus, Optional[str]]:
        """
        Detect stock status from HTML content.
        Returns (status, detected_snippet) where snippet is the matching text.
        
        Strategy: count BOTH in-stock and out-of-stock matches, then decide.
        This prevents false negatives on category pages where both signals exist.
        """
        text = html_text.lower()
        
        # Count all matches for both categories
        in_stock_matches = []
        for keyword in self.in_stock_keywords:
            count = text.count(keyword)
            if count > 0:
                in_stock_matches.append((keyword, count))
        
        out_of_stock_matches = []
        for keyword in self.out_of_stock_keywords:
            count = text.count(keyword)
            if count > 0:
                out_of_stock_matches.append((keyword, count))
        
        in_stock_total = sum(c for _, c in in_stock_matches)
        out_of_stock_total = sum(c for _, c in out_of_stock_matches)
        
        # If we have in-stock signals, prioritize them (restocks are what we care about)
        if in_stock_matches and in_stock_total >= out_of_stock_total:
            best_keyword = in_stock_matches[0][0]
            snippet = self._extract_snippet(text, best_keyword, 50)
            logger.info(f"Available detected: '{best_keyword}' ({in_stock_total} in-stock vs {out_of_stock_total} oos signals)")
            return StockStatus.AVAILABLE, snippet
        
        # Clear out-of-stock with no in-stock signals
        if out_of_stock_matches and not in_stock_matches:
            best_keyword = out_of_stock_matches[0][0]
            snippet = self._extract_snippet(text, best_keyword, 50)
            logger.info(f"Out-of-stock detected: '{best_keyword}'")
            return StockStatus.OUT_OF_STOCK, snippet
        
        # Both present but out-of-stock dominates
        if out_of_stock_matches:
            best_keyword = out_of_stock_matches[0][0]
            snippet = self._extract_snippet(text, best_keyword, 50)
            logger.info(f"Out-of-stock dominant: {out_of_stock_total} oos vs {in_stock_total} in-stock")
            return StockStatus.OUT_OF_STOCK, snippet
        
        # No definitive status found
        logger.debug("No stock keywords matched")
        return StockStatus.UNKNOWN, None
    
    @staticmethod
    def _extract_snippet(text: str, keyword: str, context_chars: int = 50) -> str:
        """Extract a snippet of text around the matching keyword."""
        idx = text.find(keyword)
        if idx < 0:
            return keyword
        
        start = max(0, idx - context_chars)
        end = min(len(text), idx + len(keyword) + context_chars)
        
        snippet = text[start:end].strip()
        
        # Clean up for readability
        if start > 0:
            snippet = "..." + snippet
        if end < len(text):
            snippet = snippet + "..."
        
        return snippet
    
    def set_keywords(self, in_stock: List[str] = None, out_of_stock: List[str] = None):
        """Update keywords for detection."""
        if in_stock is not None:
            self.in_stock_keywords = [kw.lower() for kw in in_stock]
        if out_of_stock is not None:
            self.out_of_stock_keywords = [kw.lower() for kw in out_of_stock]


class ChangeDetector:
    """Detect meaningful status changes between scans."""
    
    # Status change type constants
    ALERT_WORTHY = [
        ("out_of_stock", "available"),
        ("unavailable", "available"),
        ("unknown", "available"),
        ("out_of_stock", "unknown"),
    ]
    
    SUPPRESS = [
        ("available", "available"),
        ("unavailable", "unavailable"),
        ("unknown", "unknown"),
    ]
    
    def __init__(self, alert_on_unknown: bool = False):
        """
        alert_on_unknown: if True, alert on unknown->something changes.
        """
        self.alert_on_unknown = alert_on_unknown
    
    def should_alert(self, prev_status: Optional[str], curr_status: Optional[str]) -> bool:
        """Determine if a status change warrants an alert."""
        if prev_status is None:
            # First scan - don't alert unless already available
            return curr_status == "available"
        
        change = (prev_status, curr_status)
        
        # Suppress redundant changes
        if change in self.SUPPRESS:
            return False
        
        # Check alert-worthy transitions
        if change in self.ALERT_WORTHY:
            return True
        
        # Optional: alert on unknown changes
        if self.alert_on_unknown:
            if prev_status != curr_status:
                return True
        
        return False
    
    def describe_change(self, prev_status: Optional[str], curr_status: Optional[str]) -> str:
        """Create human-readable description of status change."""
        if prev_status is None:
            return f"Initial scan: {curr_status}"
        
        if prev_status == curr_status:
            return f"No change: {curr_status}"
        
        return f"{prev_status} → {curr_status}"
