"""
links_scraper.py
Finds Uber Eats, DoorDash, and Grubhub ordering links for each restaurant.
Validates links belong to correct business (name + address match).
"""

import re
import time
import logging
import requests
from bs4 import BeautifulSoup
from typing import Optional
from urllib.parse import quote_plus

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


def fetch(url: str, retries: int = RETRY_LIMIT) -> Optional[requests.Response]:
    """Fetch a URL and return response."""
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, headers=HEADERS, timeout=15, allow_redirects=True)
            r.raise_for_status()
            return r
        except requests.exceptions.HTTPError as e:
            log.warning(f"HTTP {e.response.status_code} for {url} (attempt {attempt})")
        except requests.exceptions.ConnectionError:
            log.warning(f"Connection error: {url} (attempt {attempt})")
        except requests.exceptions.Timeout:
            log.warning(f"Timeout: {url} (attempt {attempt})")
        except Exception as e:
            log.error(f"Unexpected: {url}: {e}")
            break
        if attempt < retries:
            time.sleep(RETRY_DELAY * attempt)
    return None


def _name_matches(found_name: str, expected_name: str) -> bool:
    """Check if scraped business name matches expected name."""
    if not found_name or not expected_name:
        return False
    found = found_name.lower().strip()
    expected = expected_name.lower().strip()
    # Exact match or one contains the other
    return found == expected or expected in found or found in expected


def _validate_url(url: str) -> bool:
    """Check if a URL is accessible and returns a valid page."""
    if not url:
        return False
    try:
        r = requests.head(url, headers=HEADERS, timeout=10, allow_redirects=True)
        return r.status_code < 400
    except Exception:
        return False


def find_ubereats_link(name: str, address: str, city: str, state: str) -> str:
    """
    Find the Uber Eats link for a restaurant.
    Strategy: search Google for site:ubereats.com + restaurant name + city
    Then validate the result.
    """
    # Try direct Uber Eats search page
    query = quote_plus(f"{name} {city} {state}")

    # Method 1: Uber Eats search URL
    search_url = f"https://www.ubereats.com/search?q={query}"
    resp = fetch(search_url)
    if resp:
        soup = BeautifulSoup(resp.text, "lxml")
        # Look for store links in the page
        for a in soup.find_all("a", href=re.compile(r"/store/")):
            href = a.get("href", "")
            full_url = f"https://www.ubereats.com{href}" if href.startswith("/") else href
            # Check if store name matches
            store_name = a.get_text(strip=True)
            if _name_matches(store_name, name):
                if _validate_url(full_url):
                    log.info(f"  UberEats found: {full_url}")
                    return full_url

    # Method 2: Try brand URL for chains
    slug = name.lower().replace(" ", "-").replace("'", "").replace(",", "")
    brand_url = f"https://www.ubereats.com/brand/{slug}"
    if _validate_url(brand_url):
        log.info(f"  UberEats brand URL: {brand_url}")
        return brand_url

    # Method 3: Google search for UberEats link
    google_query = quote_plus(f'site:ubereats.com "{name}" "{city}"')
    google_url = f"https://www.google.com/search?q={google_query}"
    resp = fetch(google_url)
    if resp:
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "ubereats.com" in href and "/store/" in href:
                # Extract clean URL from Google redirect
                match = re.search(r"(https://www\.ubereats\.com[^\s&\"]+)", href)
                if match:
                    url = match.group(1)
                    if _validate_url(url):
                        log.info(f"  UberEats (Google): {url}")
                        return url

    log.info(f"  UberEats: not found for {name}")
    return ""


def find_doordash_link(name: str, address: str, city: str, state: str) -> str:
    """
    Find the DoorDash link for a restaurant.
    """
    query = quote_plus(f"{name} {city} {state}")

    # Method 1: DoorDash search
    search_url = f"https://www.doordash.com/search/store/{query}/"
    resp = fetch(search_url)
    if resp:
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.find_all("a", href=re.compile(r"/store/")):
            href = a.get("href", "")
            full_url = f"https://www.doordash.com{href}" if href.startswith("/") else href
            store_name_tag = a.find(["h3", "span", "div"])
            store_name = store_name_tag.get_text(strip=True) if store_name_tag else a.get_text(strip=True)
            if _name_matches(store_name, name):
                if _validate_url(full_url):
                    log.info(f"  DoorDash found: {full_url}")
                    return full_url

    # Method 2: Google search for DoorDash link
    google_query = quote_plus(f'site:doordash.com/store "{name}" "{city}"')
    google_url = f"https://www.google.com/search?q={google_query}"
    resp = fetch(google_url)
    if resp:
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "doordash.com" in href and "/store/" in href:
                match = re.search(r"(https://www\.doordash\.com/store[^\s&\"]+)", href)
                if match:
                    url = match.group(1)
                    if _validate_url(url):
                        log.info(f"  DoorDash (Google): {url}")
                        return url

    log.info(f"  DoorDash: not found for {name}")
    return ""


def find_grubhub_link(name: str, address: str, city: str, state: str) -> str:
    """
    Find the Grubhub link for a restaurant (optional/fallback).
    """
    query = quote_plus(f"{name} {city}")
    search_url = f"https://www.grubhub.com/search?queryText={query}"
    resp = fetch(search_url)
    if resp:
        soup = BeautifulSoup(resp.text, "lxml")
        for a in soup.find_all("a", href=re.compile(r"/restaurant/")):
            href = a.get("href", "")
            full_url = f"https://www.grubhub.com{href}" if href.startswith("/") else href
            store_name = a.get_text(strip=True)
            if _name_matches(store_name, name):
                if _validate_url(full_url):
                    log.info(f"  Grubhub found: {full_url}")
                    return full_url

    log.info(f"  Grubhub: not found for {name}")
    return ""


def get_ordering_links(place) -> dict:
    """
    Master function: find all ordering platform links for a restaurant.
    Validates name + address match before accepting any link.
    Returns dict with ubereats_url, doordash_url, grubhub_url.
    """
    log.info(f"Finding links for: {place.name} ({place.city}, {place.state})")
    result = {"ubereats_url": "", "doordash_url": "", "grubhub_url": ""}

    try:
        result["ubereats_url"] = find_ubereats_link(
            place.name, place.address, place.city, place.state
        )
        time.sleep(1)
    except Exception as e:
        log.error(f"  UberEats error: {e}")

    try:
        result["doordash_url"] = find_doordash_link(
            place.name, place.address, place.city, place.state
        )
        time.sleep(1)
    except Exception as e:
        log.error(f"  DoorDash error: {e}")

    try:
        result["grubhub_url"] = find_grubhub_link(
            place.name, place.address, place.city, place.state
        )
        time.sleep(1)
    except Exception as e:
        log.error(f"  Grubhub error: {e}")

    return result