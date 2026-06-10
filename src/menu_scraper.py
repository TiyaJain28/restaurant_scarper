"""
menu_scraper.py
Collects menu items for each restaurant from:
1. Uber Eats
2. DoorDash
3. Official restaurant website
4. Grubhub (fallback)
"""

import re
import time
import logging
import requests
from bs4 import BeautifulSoup
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

RETRY_LIMIT = 3
RETRY_DELAY = 2


@dataclass
class MenuItem:
    name: str
    description: str = ""
    price: str = ""

    def is_valid(self) -> bool:
        return bool(self.name and self.name.strip())

    def to_dict(self, shop_name: str, shop_code: str) -> dict:
        return {
            "Shop Name": shop_name,
            "Shop Code": shop_code,
            "Name": self.name.strip(),
            "Description": self.description.strip(),
            "Price": self.price.strip(),
        }


def fetch(url: str, retries: int = RETRY_LIMIT) -> Optional[BeautifulSoup]:
    """Fetch URL with retry logic."""
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            return BeautifulSoup(r.text, "lxml")
        except requests.exceptions.HTTPError as e:
            log.warning(f"HTTP {e.response.status_code} for {url} (attempt {attempt})")
        except requests.exceptions.ConnectionError:
            log.warning(f"Connection error for {url} (attempt {attempt})")
        except requests.exceptions.Timeout:
            log.warning(f"Timeout for {url} (attempt {attempt})")
        except Exception as e:
            log.error(f"Unexpected error for {url}: {e}")
            break
        if attempt < retries:
            time.sleep(RETRY_DELAY * attempt)
    return None


def _clean_price(text: str) -> str:
    """Extract and normalize price string."""
    if not text:
        return ""
    match = re.search(r"\$?\d+\.?\d*", text.replace(",", ""))
    if match:
        val = match.group().replace("$", "")
        try:
            return str(round(float(val), 2))
        except ValueError:
            return val
    return ""


def scrape_ubereats(restaurant_name: str, address: str, city: str) -> list[MenuItem]:
    """
    Search Uber Eats for the restaurant and extract menu items.
    Uses Uber Eats search endpoint.
    """
    items = []
    try:
        # Search for the restaurant
        search_query = f"{restaurant_name} {city}".replace(" ", "%20")
        search_url = f"https://www.ubereats.com/api/getSearchSuggestionsV1?query={search_query}"

        soup = fetch(f"https://www.ubereats.com/search?q={search_query}")
        if not soup:
            return items

        # Look for menu item patterns in page
        scripts = soup.find_all("script")
        for script in scripts:
            content = script.string or ""
            if "menuItem" in content or "menu_item" in content:
                # Extract JSON data
                matches = re.findall(
                    r'"title"\s*:\s*"([^"]+)".*?"price"\s*:\s*(\d+)', content
                )
                for name, price_cents in matches[:20]:
                    price_dollars = str(round(int(price_cents) / 100, 2))
                    items.append(MenuItem(name=name, price=price_dollars))
                if items:
                    break

        # Fallback: look for structured data
        if not items:
            for tag in soup.find_all(["h3", "h4", "div"], class_=re.compile(r"menu|item|dish", re.I)):
                name = tag.get_text(strip=True)
                if 3 < len(name) < 80:
                    # Look for price nearby
                    price_tag = tag.find_next(string=re.compile(r"\$\d"))
                    price = _clean_price(price_tag) if price_tag else ""
                    items.append(MenuItem(name=name, price=price))
                if len(items) >= 20:
                    break

    except Exception as e:
        log.error(f"Uber Eats scrape error for {restaurant_name}: {e}")

    log.info(f"  UberEats: {len(items)} items for {restaurant_name}")
    return items


def scrape_doordash(restaurant_name: str, address: str, city: str) -> list[MenuItem]:
    """
    Search DoorDash for the restaurant and extract menu items.
    """
    items = []
    try:
        search_query = f"{restaurant_name} {city}".replace(" ", "%20")
        url = f"https://www.doordash.com/search/store/{search_query}/"

        soup = fetch(url)
        if not soup:
            return items

        # DoorDash uses React/Next.js - look for __NEXT_DATA__ JSON
        script = soup.find("script", id="__NEXT_DATA__")
        if script and script.string:
            import json
            try:
                data = json.loads(script.string)
                # Navigate the nested structure to find menu items
                props = data.get("props", {}).get("pageProps", {})
                store = props.get("store", props.get("initialMenuState", {}))

                # Try to find menu categories and items
                categories = (
                    store.get("menuCategories") or
                    store.get("menu", {}).get("categories", [])
                )
                for cat in categories:
                    for item in cat.get("items", []):
                        name = item.get("name", "")
                        desc = item.get("description", "")
                        price_cents = item.get("price", 0)
                        price = str(round(price_cents / 100, 2)) if price_cents else ""
                        if name:
                            items.append(MenuItem(name=name, description=desc, price=price))
                    if len(items) >= 20:
                        break
            except json.JSONDecodeError:
                pass

        # Fallback: HTML parsing
        if not items:
            for tag in soup.find_all(["span", "div", "h3"],
                                      class_=re.compile(r"item|menu|dish|product", re.I)):
                name = tag.get_text(strip=True)
                if 3 < len(name) < 80 and not name.startswith("$"):
                    price_tag = tag.find_next(string=re.compile(r"\$\d"))
                    price = _clean_price(price_tag) if price_tag else ""
                    items.append(MenuItem(name=name, price=price))
                if len(items) >= 20:
                    break

    except Exception as e:
        log.error(f"DoorDash scrape error for {restaurant_name}: {e}")

    log.info(f"  DoorDash: {len(items)} items for {restaurant_name}")
    return items


def scrape_official_website(website: str, restaurant_name: str) -> list[MenuItem]:
    """
    Scrape menu from the restaurant's official website.
    Tries /menu page first, then homepage.
    """
    items = []
    if not website:
        return items

    base = website if website.startswith("http") else f"https://{website}"

    for path in ["/menu", "/our-menu", "/food", "/"]:
        url = base.rstrip("/") + path
        soup = fetch(url)
        if not soup:
            continue

        # Look for JSON-LD structured data (most reliable)
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                import json
                data = json.loads(script.string or "")
                if isinstance(data, list):
                    data = data[0]

                # Restaurant menu schema
                menu = data.get("hasMenu") or data.get("menu", {})
                sections = menu.get("hasMenuSection", []) if isinstance(menu, dict) else []
                for section in sections:
                    for item in section.get("hasMenuItem", []):
                        name = item.get("name", "")
                        desc = item.get("description", "")
                        price = ""
                        offers = item.get("offers", {})
                        if isinstance(offers, dict):
                            price = str(offers.get("price", ""))
                        if name:
                            items.append(MenuItem(name=name, description=desc, price=price))
            except Exception:
                pass

        if items:
            break

        # Fallback: look for price-bearing elements
        for tag in soup.find_all(["li", "div", "tr"],
                                  class_=re.compile(r"menu|item|dish|food", re.I)):
            name_tag = tag.find(["h3", "h4", "strong", "span"])
            price_tag = tag.find(string=re.compile(r"\$\d"))
            if name_tag:
                name = name_tag.get_text(strip=True)
                price = _clean_price(str(price_tag)) if price_tag else ""
                desc_tag = tag.find("p")
                desc = desc_tag.get_text(strip=True) if desc_tag else ""
                if 3 < len(name) < 80:
                    items.append(MenuItem(name=name, description=desc, price=price))
            if len(items) >= 20:
                break

        if items:
            break

    log.info(f"  Official site: {len(items)} items for {restaurant_name}")
    return items


def get_menu_items(place) -> list[MenuItem]:
    """
    Master function: try all sources in order, return deduplicated menu items.
    place: PlaceRecord
    """
    all_items = []

    # Try sources in priority order
    sources = [
        ("Official website", lambda: scrape_official_website(place.website, place.name)),
        ("UberEats", lambda: scrape_ubereats(place.name, place.address, place.city)),
        ("DoorDash", lambda: scrape_doordash(place.name, place.address, place.city)),
    ]

    for source_name, scrape_fn in sources:
        try:
            items = scrape_fn()
            if items:
                log.info(f"  Got {len(items)} items from {source_name}")
                all_items.extend(items)
                break  # Stop at first successful source
        except Exception as e:
            log.warning(f"  {source_name} failed: {e}")
        time.sleep(1)

    # Deduplicate by name
    seen_names = set()
    unique = []
    for item in all_items:
        key = item.name.lower().strip()
        if key not in seen_names and item.is_valid():
            seen_names.add(key)
            unique.append(item)

    return unique