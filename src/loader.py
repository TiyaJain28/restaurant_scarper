"""
loader.py
Reads county-wise Google Places ZIP files and returns a list of place records.
Supports: .zip containing .csv or .json files.
"""

import os
import csv
import json
import zipfile
import logging
from pathlib import Path
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


@dataclass
class PlaceRecord:
    place_id: str
    name: str
    address: str = ""
    city: str = ""
    state: str = ""
    phone: str = ""
    website: str = ""
    # Enriched fields (filled during scraping)
    menu_items: list = field(default_factory=list)
    ubereats_url: str = ""
    doordash_url: str = ""
    grubhub_url: str = ""
    errors: list = field(default_factory=list)


def load_from_zip(zip_path: str) -> list[PlaceRecord]:
    """
    Load place records from a ZIP file.
    The ZIP can contain one or more CSV/JSON files.
    """
    records = []
    zip_path = Path(zip_path)

    if not zip_path.exists():
        log.error(f"ZIP file not found: {zip_path}")
        return records

    log.info(f"Loading ZIP: {zip_path}")

    with zipfile.ZipFile(zip_path, "r") as zf:
        for filename in zf.namelist():
            log.info(f"  Reading: {filename}")
            with zf.open(filename) as f:
                if filename.endswith(".csv"):
                    records.extend(_parse_csv(f, filename))
                elif filename.endswith(".json"):
                    records.extend(_parse_json(f, filename))
                else:
                    log.warning(f"  Skipping unsupported file: {filename}")

    log.info(f"Loaded {len(records)} records from {zip_path.name}")
    return records


def _parse_csv(file_obj, filename: str) -> list[PlaceRecord]:
    """Parse a CSV file inside the ZIP."""
    records = []
    try:
        import io
        content = file_obj.read().decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(content))

        # Normalize column names (lowercase, strip spaces)
        for row in reader:
            row = {k.lower().strip(): v.strip() for k, v in row.items() if k}

            place_id = (
                row.get("place_id") or
                row.get("placeid") or
                row.get("google_place_id") or
                row.get("id", "")
            )
            name = (
                row.get("name") or
                row.get("business_name") or
                row.get("shop_name", "")
            )

            if not place_id:
                log.warning(f"Row missing place_id in {filename}, skipping")
                continue

            records.append(PlaceRecord(
                place_id=place_id,
                name=name,
                address=row.get("address") or row.get("formatted_address", ""),
                city=row.get("city") or row.get("locality", ""),
                state=row.get("state") or row.get("administrative_area_level_1", ""),
                phone=row.get("phone") or row.get("formatted_phone_number", ""),
                website=row.get("website") or row.get("url", ""),
            ))
    except Exception as e:
        log.error(f"Error parsing CSV {filename}: {e}")
    return records


def _parse_json(file_obj, filename: str) -> list[PlaceRecord]:
    """Parse a JSON file inside the ZIP."""
    records = []
    try:
        data = json.load(file_obj)
        if isinstance(data, dict):
            data = data.get("results", data.get("places", [data]))
        if not isinstance(data, list):
            log.warning(f"Unexpected JSON structure in {filename}")
            return records

        for item in data:
            place_id = item.get("place_id") or item.get("id", "")
            name = item.get("name") or item.get("business_name", "")

            if not place_id:
                continue

            # Handle nested address
            address = item.get("formatted_address", "")
            if not address and "address_components" in item:
                address = ", ".join(
                    c.get("long_name", "") for c in item["address_components"]
                )

            records.append(PlaceRecord(
                place_id=place_id,
                name=name,
                address=address,
                city=item.get("city", ""),
                state=item.get("state", ""),
                phone=item.get("formatted_phone_number", ""),
                website=item.get("website", ""),
            ))
    except Exception as e:
        log.error(f"Error parsing JSON {filename}: {e}")
    return records


def load_from_csv(csv_path: str) -> list[PlaceRecord]:
    """Load directly from a CSV file (for testing without ZIP)."""
    records = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row = {k.lower().strip(): v.strip() for k, v in row.items() if k}
            place_id = row.get("place_id", "")
            name = row.get("name", "")
            if not place_id:
                continue
            records.append(PlaceRecord(
                place_id=place_id,
                name=name,
                address=row.get("address", ""),
                city=row.get("city", ""),
                state=row.get("state", ""),
                phone=row.get("phone", ""),
                website=row.get("website", ""),
            ))
    log.info(f"Loaded {len(records)} records from {csv_path}")
    return records


def load_all_zips(data_dir: str = "data") -> list[PlaceRecord]:
    """Load all ZIP files from a directory."""
    all_records = []
    zip_files = list(Path(data_dir).glob("*.zip"))

    if not zip_files:
        log.warning(f"No ZIP files found in {data_dir}/")
        # Fall back to CSV files
        csv_files = list(Path(data_dir).glob("*.csv"))
        for csv_file in csv_files:
            all_records.extend(load_from_csv(str(csv_file)))
        return all_records

    for zip_file in zip_files:
        all_records.extend(load_from_zip(str(zip_file)))

    # Deduplicate by place_id
    seen = set()
    unique = []
    for r in all_records:
        if r.place_id not in seen:
            seen.add(r.place_id)
            unique.append(r)
        else:
            log.warning(f"Duplicate place_id skipped: {r.place_id} ({r.name})")

    log.info(f"Total unique records: {len(unique)}")
    return unique