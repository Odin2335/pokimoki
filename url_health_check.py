#!/usr/bin/env python3
"""
URL Health Check module for monitoring endpoint availability and problems.
Tracks HTTP status, redirects, timeouts, captchas, and other issues.
"""

import logging
import requests
from typing import Optional, Dict, List
from datetime import datetime
from enum import Enum

logger = logging.getLogger("health_check")


class HealthProblemType(Enum):
    """Enumeration of URL health problem types."""
    HEALTHY = "200_OK"
    BLOCKED_403 = "403_Blocked"
    NOT_FOUND_404 = "404_NotFound"
    TIMEOUT = "Timeout"
    CONNECTION_ERROR = "ConnectionError"
    REDIRECT = "Redirect"
    CAPTCHA = "Captcha/BotProtection"
    SERVER_ERROR = "500_ServerError"
    SEARCH_PAGE = "SearchPage_NoProducts"
    NO_PRODUCTS = "NoProductsFound"
    INVALID_HTML = "InvalidHTML"
    UNKNOWN = "Unknown"


class URLHealthChecker:
    """Check URL health and detect common problems."""
    
    # Keywords indicating CAPTCHA/Bot protection
    CAPTCHA_KEYWORDS = [
        "captcha",
        "recaptcha",
        "challenge",
        "verify that you are human",
        "cloudflare",
        "please wait",
        "not a bot",
        "just a moment",
        "i am not a robot",
    ]
    
    # Keywords indicating a search page (not a product page)
    SEARCH_PAGE_KEYWORDS = [
        "search results",
        "suchergebnisse",
        "ergebnisse",
        "keine ergebnisse",
        "no results found",
        "0 results",
        "showing 1-",
        "page 1 of",
        "filter results",
    ]
    
    @classmethod
    def check_url(cls, url: str, timeout: int = 15) -> Dict:
        """
        Check URL health.
        Returns:
        {
            'url': str,
            'status_code': int or None,
            'problem_type': HealthProblemType,
            'is_working': bool,
            'reason': str,
            'checked_at': datetime,
        }
        """
        result = {
            'url': url,
            'status_code': None,
            'problem_type': HealthProblemType.UNKNOWN,
            'is_working': False,
            'reason': 'Not checked',
            'checked_at': datetime.now(),
        }
        
        try:
            response = requests.head(
                url,
                timeout=timeout,
                allow_redirects=True,
                headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
            )
            
            result['status_code'] = response.status_code
            
            # Check status code
            if response.status_code == 200:
                result['problem_type'] = HealthProblemType.HEALTHY
                result['is_working'] = True
                result['reason'] = 'OK'
            elif response.status_code == 403:
                result['problem_type'] = HealthProblemType.BLOCKED_403
                result['is_working'] = False
                result['reason'] = 'Blocked (403 Forbidden)'
            elif response.status_code == 404:
                result['problem_type'] = HealthProblemType.NOT_FOUND_404
                result['is_working'] = False
                result['reason'] = 'Not Found (404)'
            elif 500 <= response.status_code < 600:
                result['problem_type'] = HealthProblemType.SERVER_ERROR
                result['is_working'] = False
                result['reason'] = f'Server Error ({response.status_code})'
            elif 300 <= response.status_code < 400:
                result['problem_type'] = HealthProblemType.REDIRECT
                result['is_working'] = True
                result['reason'] = f'Redirect ({response.status_code})'
            
            # Additional check: is it CAPTCHA content?
            if result['is_working']:
                try:
                    content = response.text.lower()
                    if cls._contains_captcha_keywords(content):
                        result['problem_type'] = HealthProblemType.CAPTCHA
                        result['is_working'] = False
                        result['reason'] = 'CAPTCHA/Bot Protection detected'
                    elif cls._contains_search_page_keywords(content):
                        result['problem_type'] = HealthProblemType.SEARCH_PAGE
                        result['reason'] = 'Search page detected (no specific products)'
                except:
                    pass
        
        except requests.Timeout:
            result['problem_type'] = HealthProblemType.TIMEOUT
            result['is_working'] = False
            result['reason'] = f'Timeout (>{timeout}s)'
        
        except requests.ConnectionError as e:
            result['problem_type'] = HealthProblemType.CONNECTION_ERROR
            result['is_working'] = False
            result['reason'] = f'Connection Error: {str(e)[:50]}'
        
        except Exception as e:
            result['problem_type'] = HealthProblemType.UNKNOWN
            result['is_working'] = False
            result['reason'] = f'Error: {str(e)[:50]}'
        
        return result

    @classmethod
    def _contains_captcha_keywords(cls, content: str) -> bool:
        """Check if content contains CAPTCHA keywords."""
        content_lower = content.lower()
        return any(keyword in content_lower for keyword in cls.CAPTCHA_KEYWORDS)

    @classmethod
    def _contains_search_page_keywords(cls, content: str) -> bool:
        """Check if content indicates a search page."""
        content_lower = content.lower()
        return any(keyword in content_lower for keyword in cls.SEARCH_PAGE_KEYWORDS)


class HealthCheckRegistry:
    """Registry for tracking URL health checks over time."""
    
    def __init__(self, db=None):
        self.db = db
        self.checks = {}  # url -> last_check_result
    
    def add_result(self, product_id: int, shop: str, url: str, check_result: Dict):
        """Record a health check result."""
        if self.db:
            http_status = check_result.get('status_code')
            problem_type = check_result.get('problem_type', HealthProblemType.UNKNOWN).value
            is_working = 1 if check_result.get('is_working') else 0
            
            self.db.update_url_health(
                product_id=product_id,
                shop=shop,
                url=url,
                http_status=http_status,
                problem_type=problem_type,
                is_working=is_working,
            )
        
        # Also cache in memory
        self.checks[url] = check_result
    
    def get_problematic_urls(self) -> List[Dict]:
        """Get all URLs with problems."""
        if self.db:
            return self.db.get_problematic_urls()
        return []
    
    def health_summary(self) -> Dict:
        """Get summary of health check status."""
        if not self.checks:
            return {'total': 0, 'working': 0, 'blocked': 0, 'timeout': 0}
        
        working = sum(1 for c in self.checks.values() if c.get('is_working'))
        blocked = sum(1 for c in self.checks.values() if c.get('problem_type') == HealthProblemType.BLOCKED_403)
        timeout = sum(1 for c in self.checks.values() if c.get('problem_type') == HealthProblemType.TIMEOUT)
        
        return {
            'total': len(self.checks),
            'working': working,
            'blocked': blocked,
            'timeout': timeout,
            'percent_working': int(100 * working / len(self.checks)) if self.checks else 0,
        }


if __name__ == "__main__":
    # Example usage / testing
    test_urls = [
        "https://www.pokemon.com",
        "https://www.mediamarkt.de/de/search?query=pokemon",
        "https://httpstat.us/200",
        "https://httpstat.us/403",
        "https://httpstat.us/404",
    ]
    
    print("=" * 80)
    print("URL HEALTH CHECK TEST")
    print("=" * 80)
    
    for url in test_urls:
        result = URLHealthChecker.check_url(url, timeout=10)
        print(f"\nURL: {url[:60]}")
        print(f"Status: {result['status_code']} - {result['problem_type'].value}")
        print(f"Working: {'✓ YES' if result['is_working'] else '✗ NO'}")
        print(f"Reason: {result['reason']}")
