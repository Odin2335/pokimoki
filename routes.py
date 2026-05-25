#!/usr/bin/env python3
"""
Route and location helper for Pokémon restock monitoring.
Generates Google Maps URLs and prioritizes store visits.
"""

import logging
from typing import Optional, List, Tuple
from urllib.parse import urlencode
from dataclasses import dataclass

logger = logging.getLogger("routes")


@dataclass
class StoreLocation:
    """Physical store location information."""
    shop_name: str
    address: str
    priority: int = 3
    current_status: str = "unknown"
    product_name: str = ""
    product_url: str = ""
    last_scan_time: Optional[str] = None
    
    def __lt__(self, other):
        """For sorting: higher priority first, then by shop name."""
        if self.priority != other.priority:
            return self.priority > other.priority  # Higher priority first
        return self.shop_name < other.shop_name


class GoogleMapsHelper:
    """Generate Google Maps URLs for store locations."""
    
    @staticmethod
    def search_url(location: str) -> str:
        """Generate Google Maps search URL for a location."""
        params = {"q": location}
        return f"https://www.google.com/maps/search/{urlencode(params)}"
    
    @staticmethod
    def directions_url(destination: str, origin: Optional[str] = None) -> str:
        """
        Generate Google Maps directions URL.
        
        Args:
            destination: Store address or location name
            origin: Starting point (if None, user's location used in Google Maps)
        """
        params = {
            "destination": destination,
            "travelmode": "driving"
        }
        
        if origin:
            params["origin"] = origin
        
        # Use the directions URL format
        url = "https://www.google.com/maps/dir/"
        if origin:
            url += f"?{urlencode(params)}"
        else:
            url += f"?destination={urlencode({'destination': destination})['destination']}"
        
        return url
    
    @staticmethod
    def simple_search(shop_name: str, product_name: str = "") -> str:
        """Generate simple Google Maps search for shop + product."""
        search_query = f"{product_name} {shop_name}".strip()
        return GoogleMapsHelper.search_url(search_query)


class StorePrioritizer:
    """Prioritize and sort store visits based on availability and priority."""
    
    def __init__(self):
        self.stores: List[StoreLocation] = []
    
    def add_store(self, shop_name: str, address: str, priority: int = 3,
                 status: str = "unknown", product_name: str = "",
                 product_url: str = ""):
        """Add a store to the prioritizer."""
        store = StoreLocation(
            shop_name=shop_name,
            address=address,
            priority=priority,
            current_status=status,
            product_name=product_name,
            product_url=product_url
        )
        self.stores.append(store)
    
    def get_prioritized_list(self) -> List[StoreLocation]:
        """Get stores sorted by: availability → priority → name."""
        # Sort: available first, then by priority, then by name
        available = [s for s in self.stores if s.current_status == "available"]
        unavailable = [s for s in self.stores if s.current_status != "available"]
        
        available.sort()  # Uses __lt__ from StoreLocation
        unavailable.sort()
        
        return available + unavailable
    
    def generate_route(self, available_only: bool = True) -> Tuple[str, List[str]]:
        """
        Generate a multi-stop route with all stores.
        
        Returns (route_description, list_of_maps_urls)
        """
        stores = self.get_prioritized_list()
        
        if available_only:
            stores = [s for s in stores if s.current_status == "available"]
        
        if not stores:
            return "No stores to visit", []
        
        urls = []
        descriptions = []
        
        for i, store in enumerate(stores, 1):
            maps_url = GoogleMapsHelper.simple_search(
                store.shop_name,
                store.product_name
            )
            urls.append(maps_url)
            
            status_emoji = "✓" if store.current_status == "available" else "?"
            descriptions.append(
                f"{i}. {status_emoji} {store.shop_name}\n"
                f"   📍 {store.address}\n"
                f"   🔗 {maps_url}"
            )
        
        route_text = "\n\n".join(descriptions)
        return route_text, urls
    
    def generate_summary(self) -> str:
        """Generate a summary of all stores and their statuses."""
        if not self.stores:
            return "No stores configured"
        
        prioritized = self.get_prioritized_list()
        
        lines = [
            "📍 STORE PRIORITIZATION:",
            f"Total: {len(self.stores)} stores",
            ""
        ]
        
        # Count by status
        available_count = sum(1 for s in self.stores if s.current_status == "available")
        lines.append(f"✓ Available: {available_count}")
        lines.append(f"✗ Unavailable: {len(self.stores) - available_count}")
        lines.append("")
        
        # List by priority
        lines.append("By Priority:")
        for store in prioritized[:10]:  # Show top 10
            status_icon = "✓" if store.current_status == "available" else "✗"
            lines.append(
                f"  {status_icon} [{store.priority}] {store.shop_name}"
            )
        
        if len(prioritized) > 10:
            lines.append(f"  ... and {len(prioritized) - 10} more")
        
        return "\n".join(lines)
    
    def clear(self):
        """Clear all stored stores."""
        self.stores = []
