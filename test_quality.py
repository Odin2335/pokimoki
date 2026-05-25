#!/usr/bin/env python3
"""
Quick Test Script for Quality Module and Hit Validation.
Run this to verify quality filtering is working correctly.
"""

import sys
sys.path.insert(0, '/app')

from quality import (
    ProductTypeDetector,
    ProductFilter,
    PriceValidator,
    ConfidenceScorer,
    HitValidator,
    validate_hit
)

def test_product_type_detection():
    """Test if product types are correctly detected."""
    print("\n" + "="*80)
    print("TEST 1: Product Type Detection")
    print("="*80)
    
    test_cases = [
        ("Pokémon TCG Elite Trainer Box", "ETB / Top-Trainer-Box"),
        ("Pokémon TCG Booster Display 36", "Booster Display"),
        ("Pokémon TCG Tin", "Tin"),
        ("Ultra Premium Collection Pokémon", "UPC / Ultra Premium Collection"),
        ("Pokémon Sleeves 100er", "Accessory"),
    ]
    
    for title, expected_type in test_cases:
        detected_type, confidence = ProductTypeDetector.detect(title)
        status = "✓" if detected_type.value.startswith(expected_type[:20]) else "✗"
        print(f"{status} '{title}' → {detected_type.value} ({confidence:.2f})")

def test_blacklist():
    """Test if blacklist correctly filters false positives."""
    print("\n" + "="*80)
    print("TEST 2: Blacklist Filtering")
    print("="*80)
    
    bad_hits = [
        "Pokémon TCG Sleeves",
        "Pokémon Shampoo für Kinder",
        "Pokémon Plüschtier",
        "Pokémon Poster",
        "Pokémon Adventskalender",
        "Pokémon Puzzle 1000 Teile",
    ]
    
    for title in bad_hits:
        is_blacklisted, keyword = ProductFilter.is_blacklisted(title)
        status = "✓" if is_blacklisted else "✗"
        print(f"{status} '{title}' → Blacklisted: {is_blacklisted} ({keyword})")

def test_price_validation():
    """Test if price validation works."""
    print("\n" + "="*80)
    print("TEST 3: Price Validation")
    print("="*80)
    
    from quality import ProductType
    
    test_cases = [
        (59.99, ProductType.ETB_TTB, "Valid ETB price"),
        (2.49, ProductType.ETB_TTB, "Suspiciously cheap ETB"),
        (199.99, ProductType.ETB_TTB, "Suspiciously expensive ETB"),
        (14.99, ProductType.TIN, "Valid Tin price"),
        (4.99, ProductType.SINGLE_BOOSTER, "Valid Booster price"),
    ]
    
    for price, product_type, description in test_cases:
        is_plausible, reason = PriceValidator.is_plausible(price, product_type)
        status = "✓" if is_plausible else "✗"
        print(f"{status} {price}€ for {product_type.value}: {description}")
        if reason:
            print(f"   → {reason}")

def test_confidence_scoring():
    """Test confidence scoring on real-world examples."""
    print("\n" + "="*80)
    print("TEST 4: Confidence Scoring (0-100)")
    print("="*80)
    
    test_hits = [
        {
            "title": "Pokémon TCG Elite Trainer Box - Verfügbar",
            "content": "In den Warenkorb. Preis: 59,99€",
            "price": 59.99,
            "status": "available",
            "cart": True,
            "description": "Good hit: ETB with cart button"
        },
        {
            "title": "Pokémon Suchergebnisse",
            "content": "Zeigt 1-20 von 500 Ergebnissen. Available lieferbar",
            "price": None,
            "status": "available",
            "cart": False,
            "description": "Bad hit: Search page, not specific product"
        },
        {
            "title": "Pokémon TCG Sleeves 100er Pack",
            "content": "Schutzhüllen. Preis: 4,99€",
            "price": 4.99,
            "status": "available",
            "cart": True,
            "description": "Bad hit: Accessories (blacklist)"
        },
        {
            "title": "Pokémon TCG Booster Display 36x",
            "content": "Verfügbar in München. Preis: 149,99€",
            "price": 149.99,
            "status": "available",
            "cart": False,
            "description": "Good hit: Display with reasonable price"
        },
    ]
    
    for hit in test_hits:
        result = validate_hit(
            title=hit["title"],
            content=hit["content"],
            price=hit["price"],
            detected_status=hit["status"],
            cart_button=hit["cart"],
            min_confidence=70
        )
        
        confidence = result["confidence"]
        recommendation = result["recommendation"]
        
        # Determine recommendation color
        if recommendation == "alert":
            symbol = "🟢"
        elif recommendation == "review":
            symbol = "🟡"
        else:
            symbol = "🔴"
        
        print(f"\n{symbol} {hit['description']}")
        print(f"   Title: {hit['title'][:50]}...")
        print(f"   Confidence: {confidence}/100")
        print(f"   Recommendation: {recommendation.upper()}")
        if result["warnings"]:
            print(f"   ⚠️  Warnings: {result['warnings']}")
        if result["reasons"]:
            print(f"   Reasons: {result['reasons']}")

def test_hit_validator():
    """Test the complete HitValidator."""
    print("\n" + "="*80)
    print("TEST 5: Complete Hit Validator")
    print("="*80)
    
    validator = HitValidator(min_confidence_alert=75)
    
    real_world_hits = [
        # Real good hit
        {
            "title": "Elite Trainer Box Pokémon Sammelkarten",
            "content": "Verfügbar. In den Warenkorb. Preis 59,99€",
            "price": 59.99,
            "status": "available",
            "shop": "MediaMarkt",
        },
        # Search page (bad)
        {
            "title": "MediaMarkt Suchergebnisse: pokemon sammelkarten",
            "content": "Zeigt 1-50 von 500 Ergebnissen. Verfügbar. lieferbar",
            "price": None,
            "status": "available",
            "shop": "MediaMarkt",
        },
        # Shampoo (blacklist)
        {
            "title": "Pokémon Shampoo 250ml",
            "content": "Mit Pikachu. Verfügbar. In den Warenkorb.",
            "price": 4.99,
            "status": "available",
            "shop": "Rossmann",
        },
    ]
    
    for i, hit in enumerate(real_world_hits, 1):
        result = validator.validate(
            title=hit["title"],
            content=hit["content"],
            price=hit["price"],
            detected_status=hit["status"],
            cart_button_found=("warenkorb" in hit["content"].lower()),
            shop=hit["shop"],
        )
        
        print(f"\nHit #{i}: {hit['shop']}")
        print(f"  Status: {result['recommendation'].upper()} (Confidence: {result['confidence']}/100)")
        print(f"  Type: {result['product_type']}")
        if result['blacklisted']:
            print(f"  ⛔ BLACKLISTED!")

if __name__ == "__main__":
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + " POKÉMON TCG QUALITY FILTER - COMPREHENSIVE TEST SUITE ".center(78) + "║")
    print("╚" + "="*78 + "╝")
    
    try:
        test_product_type_detection()
        test_blacklist()
        test_price_validation()
        test_confidence_scoring()
        test_hit_validator()
        
        print("\n" + "="*80)
        print("✓ ALL TESTS COMPLETED SUCCESSFULLY")
        print("="*80 + "\n")
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
