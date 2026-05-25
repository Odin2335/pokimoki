#!/usr/bin/env python3
"""
Quality control module for Pokémon TCG product detection.
Implements:
- Product type detection (ETB, Booster, Tin, etc.)
- Confidence scoring (0-100)
- Blacklist/Whitelist filtering
- Price validation
- False-positive reduction
"""

import re
import logging
from typing import Optional, Dict, List, Tuple
from enum import Enum

logger = logging.getLogger("quality")


# ============================================================================
# Product Type Enumeration
# ============================================================================
class ProductType(Enum):
    """Pokémon TCG product types."""
    ETB_TTB = "ETB / Top-Trainer-Box"
    BOOSTER_BUNDLE = "Booster Bundle"
    BOOSTER_DISPLAY = "Booster Display"
    SINGLE_BOOSTER = "Einzelbooster"
    TIN = "Tin"
    MINI_TIN = "Mini Tin"
    COLLECTION = "Kollektion / Collection"
    UPC = "UPC / Ultra Premium Collection"
    BLISTER = "Blister"
    BUILD_AND_BATTLE = "Build & Battle"
    STARTER_DECK = "Starter Deck / Kampfdeck"
    ACCESSORY = "Zubehör"
    UNKNOWN = "Unbekannt"


# ============================================================================
# Product Type Recognition
# ============================================================================
class ProductTypeDetector:
    """Detect product type from title and content."""
    
    PATTERNS = {
        ProductType.ETB_TTB: [
            r'elite\s+trainer\s+box',
            r'top.?trainer.?box',
            r'ttb',
            r'etb',
            r'elite\s+trainer',
            r'top.?trainer',
            r'sammlerbox',
        ],
        ProductType.BOOSTER_BUNDLE: [
            r'booster\s+bundle',
            r'booster.?pack\s+bundle',
            r'booster\s+collection',
        ],
        ProductType.BOOSTER_DISPLAY: [
            r'booster\s+display',
            r'display\s+booster',
            r'booster\s+box',
            r'36\s+booster',
            r'24\s+booster',
        ],
        ProductType.SINGLE_BOOSTER: [
            r'(?:^|\s)booster\s+(?:pack|single)',
            r'einzelbooster',
            r'booster\s+pack',
            r'single\s+booster',
        ],
        ProductType.TIN: [
            r'tin\s+(?:box)?',
            r'(?:^|\s)tin(?:\s|$)',
        ],
        ProductType.MINI_TIN: [
            r'mini\s+tin',
            r'mini.?tin',
        ],
        ProductType.UPC: [
            r'ultra\s+premium\s+collection',
            r'upc',
            r'premium\s+collection',
        ],
        ProductType.COLLECTION: [
            r'kollektion',
            r'collection',
            r'collector',
        ],
        ProductType.BLISTER: [
            r'blister\s+pack',
            r'blister',
        ],
        ProductType.BUILD_AND_BATTLE: [
            r'build\s+&\s+battle',
            r'build\s+and\s+battle',
        ],
        ProductType.STARTER_DECK: [
            r'starter\s+deck',
            r'kampfdeck',
            r'starter.?deck',
        ],
        ProductType.ACCESSORY: [
            r'sleeves?',
            r'deck\s+box',
            r'playmat',
            r'schutz?h[üu]lle',
            r'schutztasche',
            r'zubeh[öo]r',
        ],
    }
    
    @classmethod
    def detect(cls, title: str, content: str = "") -> Tuple[ProductType, float]:
        """
        Detect product type from title and content.
        Returns (product_type, confidence 0-1)
        """
        combined = (title + " " + content).lower()
        
        # Check each product type
        scores = {}
        for product_type, patterns in cls.PATTERNS.items():
            matches = 0
            for pattern in patterns:
                if re.search(pattern, combined, re.IGNORECASE):
                    matches += 1
            
            if matches > 0:
                # More matches = higher confidence
                score = min(matches / len(patterns), 1.0)
                scores[product_type] = score
        
        if not scores:
            return ProductType.UNKNOWN, 0.0
        
        # Return type with highest score
        best_type = max(scores.items(), key=lambda x: x[1])
        return best_type[0], best_type[1]


# ============================================================================
# Blacklist & Whitelist
# ============================================================================
class ProductFilter:
    """Filter products based on blacklist and whitelist."""
    
    # Words that indicate product is NOT Pokémon TCG
    BLACKLIST_KEYWORDS = [
        # Accessories (NOT cards)
        r'sleeves?',
        r'h[üu]llen?',
        r'schutztaschen?',
        r'deck\s+box',
        r'kartenbox',
        r'playmat',
        
        # Collectibles (NOT cards)
        r'plüsch',
        r'plüschtier',
        r'spielzeugfigur',
        r'figur',
        r'action\s+figure',
        
        # Media (NOT cards)
        r'funko\s+pop',
        r'dvd',
        r'blu-?ray',
        r'nintendo\s+switch',
        r'playstation',
        r'xbox',
        
        # Other products
        r'kalender',
        r'adventskalender',
        r'puzzle',
        r'buch',
        r'handbuch',
        r'poster',
        r'sticker',
        r'kleidung',
        r'shirt',
        r'hoodie',
        r'kappe',
        r'mütze',
        r'shampoo',
        r'seife',
        r'duschgel',
        r'kosmetik',
        
        # General filters
        r'zubeh[öo]r',
        r'sonstiges',
        r'sonstige',
    ]
    
    # If these words are found AND we have low confidence, filter out
    SUSPICIOUS_KEYWORDS = [
        r'suchseite',
        r'kategorieseite',
        r'übersicht',
        r'alle produkte',
        r'schlagwort',
    ]
    
    @classmethod
    def is_blacklisted(cls, title: str, content: str = "") -> Tuple[bool, Optional[str]]:
        """
        Check if product is on blacklist.
        Returns (is_blacklisted, blacklist_keyword_found)
        """
        combined = (title + " " + content).lower()
        
        for keyword in cls.BLACKLIST_KEYWORDS:
            if re.search(keyword, combined):
                return True, keyword
        
        return False, None
    
    @classmethod
    def is_suspicious(cls, title: str, content: str = "") -> Tuple[bool, List[str]]:
        """
        Check for suspicious patterns that suggest low-quality hit.
        Returns (is_suspicious, found_keywords)
        """
        combined = (title + " " + content).lower()
        found = []
        
        for keyword in cls.SUSPICIOUS_KEYWORDS:
            if re.search(keyword, combined):
                found.append(keyword)
        
        return len(found) > 0, found


# ============================================================================
# Price Validation
# ============================================================================
class PriceValidator:
    """Validate product price against expected ranges."""
    
    # Expected price ranges for each product type (in EUR)
    EXPECTED_PRICE_RANGES = {
        ProductType.ETB_TTB: (45.0, 75.0),
        ProductType.BOOSTER_BUNDLE: (20.0, 45.0),
        ProductType.BOOSTER_DISPLAY: (130.0, 200.0),
        ProductType.SINGLE_BOOSTER: (3.5, 8.0),
        ProductType.TIN: (12.0, 40.0),
        ProductType.MINI_TIN: (8.0, 18.0),
        ProductType.UPC: (90.0, 160.0),
        ProductType.COLLECTION: (25.0, 120.0),
        ProductType.BLISTER: (8.0, 25.0),
        ProductType.BUILD_AND_BATTLE: (15.0, 35.0),
        ProductType.STARTER_DECK: (10.0, 25.0),
        ProductType.ACCESSORY: (3.0, 50.0),
    }
    
    @classmethod
    def is_plausible(cls, price: Optional[float], product_type: ProductType) -> Tuple[bool, Optional[str]]:
        """
        Check if price is plausible for product type.
        Returns (is_plausible, reason)
        """
        if not price:
            return True, None  # No price = can't judge
        
        if product_type not in cls.EXPECTED_PRICE_RANGES:
            return True, None  # Unknown type = assume plausible
        
        min_price, max_price = cls.EXPECTED_PRICE_RANGES[product_type]
        
        if price < min_price * 0.5:  # Very cheap
            return False, f"Price {price}€ is suspiciously low (expected {min_price}€+)"
        
        if price > max_price * 2.0:  # Very expensive
            return False, f"Price {price}€ is suspiciously high (expected {max_price}€-)"
        
        return True, None


# ============================================================================
# Confidence Scoring
# ============================================================================
class ConfidenceScorer:
    """Calculate confidence score for a hit (0-100)."""
    
    SCORE_RULES = [
        # Positive indicators
        ("pokémon|pokemon", 15, "Title contains Pokémon"),
        ("tcg|sammelkarten|trading\s+card|card\s+game", 15, "Title mentions TCG/Card Game"),
        ("product_type_score", 20, "Known product type detected"),
        ("price_plausible", 15, "Price in expected range"),
        ("add_to_cart|warenkorbbutton|warenkorb", 15, "Cart/Buy button found"),
        ("product_page", 10, "Concrete product page (not search)"),
        ("priority_shop", 5, "Prioritized shop"),
        
        # Negative indicators
        ("blacklist_found", -40, "Blacklisted keyword found"),
        ("suspicious_page", -25, "Suspicious page type (search/category)"),
        ("no_title", -20, "No product title detected"),
        ("price_implausible", -30, "Price out of expected range"),
        ("only_search_page", -35, "Only search results, no concrete product"),
    ]
    
    @classmethod
    def calculate(
        cls,
        title: str,
        content: str,
        price: Optional[float],
        product_type: ProductType,
        is_blacklisted: bool,
        is_suspicious: bool,
        has_cart_button: bool = False,
    ) -> Tuple[int, Dict[str, int]]:
        """
        Calculate confidence score (0-100).
        Returns (score, breakdown_of_scoring)
        """
        score = 50  # Start with neutral 50
        breakdown = {}
        
        combined = (title + " " + content).lower()
        
        # Check Pokémon/TCG keywords
        if re.search(r'pokémon|pokemon', combined, re.IGNORECASE):
            score += 15
            breakdown["pokemon_keyword"] = 15
        
        if re.search(r'tcg|sammelkarten|trading\s+card|card\s+game', combined, re.IGNORECASE):
            score += 15
            breakdown["tcg_keyword"] = 15
        
        # Product type
        if product_type != ProductType.UNKNOWN:
            type_score = int(20 * (0.5 + 0.5))  # Adjust based on product_type confidence
            score += type_score
            breakdown["product_type"] = type_score
        else:
            score -= 15
            breakdown["unknown_type"] = -15
        
        # Price validation
        is_price_plausible, _ = PriceValidator.is_plausible(price, product_type)
        if is_price_plausible and price:
            score += 12
            breakdown["price_valid"] = 12
        elif not is_price_plausible and price:
            score -= 25
            breakdown["price_invalid"] = -25
        
        # Cart button
        if has_cart_button:
            score += 15
            breakdown["cart_button"] = 15
        
        # Check for blacklist
        if is_blacklisted:
            score -= 50
            breakdown["blacklist"] = -50
        
        # Check for suspicious patterns
        if is_suspicious:
            score -= 20
            breakdown["suspicious"] = -20
        
        # Check for missing title
        if not title or len(title) < 10:
            score -= 25
            breakdown["no_title"] = -25
        
        # Normalize to 0-100
        score = max(0, min(100, score))
        
        return score, breakdown


# ============================================================================
# Hit Validator (Main Quality Gate)
# ============================================================================
class HitValidator:
    """Validate and score a single hit."""
    
    # Minimum confidence for different alert levels
    MIN_CONFIDENCE_ALERT = 70  # Default: only alert if >= 70
    MIN_CONFIDENCE_REVIEW = 50
    MIN_CONFIDENCE_IGNORE = 0
    
    def __init__(self, min_confidence_alert: int = 70):
        self.min_confidence_alert = min_confidence_alert
    
    def validate(
        self,
        title: str,
        content: str,
        price: Optional[float] = None,
        detected_status: str = "unknown",
        cart_button_found: bool = False,
        shop: str = "",
    ) -> Dict:
        """
        Validate a single hit.
        
        Returns:
        {
            'is_valid': bool,
            'confidence': 0-100,
            'product_type': ProductType,
            'recommendation': 'alert' | 'review' | 'ignore',
            'reasons': [str],
            'warnings': [str],
        }
        """
        reasons = []
        warnings = []
        
        # 1. Check for blacklist
        is_blacklisted, blacklist_keyword = ProductFilter.is_blacklisted(title, content)
        if is_blacklisted:
            reasons.append(f"Blacklisted: {blacklist_keyword}")
            warnings.append(f"Keyword '{blacklist_keyword}' is on blacklist")
        
        # 2. Check for suspicious patterns
        is_suspicious, suspicious_keywords = ProductFilter.is_suspicious(title, content)
        if is_suspicious:
            reasons.append(f"Suspicious patterns: {', '.join(suspicious_keywords)}")
        
        # 3. Detect product type
        product_type, type_confidence = ProductTypeDetector.detect(title, content)
        
        # 4. Validate price
        is_price_plausible, price_reason = PriceValidator.is_plausible(price, product_type)
        if not is_price_plausible and price:
            warnings.append(price_reason)
        
        # 5. Calculate confidence
        confidence, breakdown = ConfidenceScorer.calculate(
            title=title,
            content=content,
            price=price,
            product_type=product_type,
            is_blacklisted=is_blacklisted,
            is_suspicious=is_suspicious,
            has_cart_button=cart_button_found,
        )
        
        # 6. Determine recommendation
        if is_blacklisted:
            recommendation = "ignore"
            is_valid = False
        elif confidence >= self.min_confidence_alert:
            recommendation = "alert"
            is_valid = True
        elif confidence >= self.min_confidence_review:
            recommendation = "review"
            is_valid = True
        else:
            recommendation = "ignore"
            is_valid = False
        
        if detected_status != "available":
            is_valid = False
            recommendation = "ignore"
        
        return {
            "is_valid": is_valid,
            "confidence": confidence,
            "product_type": product_type.value,
            "recommendation": recommendation,
            "detected_status": detected_status,
            "reasons": reasons,
            "warnings": warnings,
            "breakdown": breakdown,
            "blacklisted": is_blacklisted,
            "price": price,
            "title": title,
            "shop": shop,
        }


# ============================================================================
# Helper Functions
# ============================================================================
def validate_hit(
    title: str,
    content: str,
    price: Optional[float] = None,
    detected_status: str = "unknown",
    cart_button: bool = False,
    shop: str = "",
    min_confidence: int = 70,
) -> Dict:
    """
    Quick hit validation.
    
    Returns recommendation dict with confidence and reasons.
    """
    validator = HitValidator(min_confidence_alert=min_confidence)
    return validator.validate(
        title=title,
        content=content,
        price=price,
        detected_status=detected_status,
        cart_button_found=cart_button,
        shop=shop,
    )


if __name__ == "__main__":
    # Example usage / testing
    test_cases = [
        # Good hit
        ("Pokémon TCG Elite Trainer Box", "Verfügbar, Preis: 59,99€", 59.99, "available"),
        # False positive: Sleeves
        ("Pokémon TCG Sleeves 100er Pack", "Schutzhüllen für Karten", 5.99, "available"),
        # False positive: Shampoo
        ("Pokémon Shampoo für Kinder", "Mit Pikachu Duft", 4.99, "available"),
        # Search page (suspicious)
        ("Pokémon Sammelkarten Suchergebnisse", "Zeigt 1-20 von 500 Ergebnissen", None, "available"),
    ]
    
    print("=" * 80)
    print("QUALITY CONTROL TEST")
    print("=" * 80)
    
    for title, content, price, status in test_cases:
        result = validate_hit(title, content, price, status, shop="Test Shop")
        print(f"\nTitle: {title}")
        print(f"Status: {result['recommendation'].upper()} (Confidence: {result['confidence']}/100)")
        print(f"Product Type: {result['product_type']}")
        if result['warnings']:
            print(f"Warnings: {result['warnings']}")
        if result['reasons']:
            print(f"Reasons: {result['reasons']}")
        print("-" * 80)
