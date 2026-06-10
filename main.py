"""
main.py — Restaurant Menu & Ordering Links Pipeline (Assignment 2)
Usage:
  python main.py                        # process all ZIPs in data/
  python main.py --input data/my.zip    # specific ZIP
  python main.py --input data/test.csv  # CSV for testing
  python main.py --skip-scrape          # use sample data only (demo mode)
"""
import argparse
import logging
import time
import sys
from pathlib import Path

# Create folders before FileHandler
Path("logs").mkdir(exist_ok=True)
Path("output").mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/pipeline.log"),
        logging.StreamHandler(),
    ],
)

sys.path.insert(0, str(Path(__file__).parent))

from src.loader import load_all_zips, load_from_csv, load_from_zip
from src.menu_scraper import get_menu_items
from src.links_scraper import get_ordering_links
from src.exporter import export

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/pipeline.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger(__name__)


# ── Sample data for demo / testing ────────────────────────────────────────────
SAMPLE_DATA = [
    {
        "shop_name": "Starbucks Coffee Company",
        "shop_code": "ChIJxwF5bhWR44kR4hLara3TO2M",
        "menu": [
            {"Name": "Iced Latte", "Description": "", "Price": "5.25"},
            {"Name": "Cappuccino", "Description": "Espresso with steamed milk foam", "Price": "4.95"},
            {"Name": "Cold Brew", "Description": "Slow-steeped for 20 hours", "Price": "4.45"},
            {"Name": "Caramel Macchiato", "Description": "Espresso with vanilla syrup and caramel", "Price": "5.75"},
            {"Name": "Pumpkin Spice Latte", "Description": "Seasonal favourite with pumpkin sauce", "Price": "5.95"},
        ],
        "ubereats": "https://www.ubereats.com/brand/starbucks",
        "doordash": "https://www.doordash.com/store/starbucks-boston-25459/",
    },
    {
        "shop_name": "Haute Coffee",
        "shop_code": "ChIJ1RckiTia44kRBS0RE6ps48Q",
        "menu": [
            {"Name": "Cold Brew", "Description": "Freshly Roasted and Brewed Cold brew", "Price": "5.5"},
            {"Name": "Espresso", "Description": "Double shot specialty espresso", "Price": "3.5"},
            {"Name": "Avocado Toast", "Description": "Sourdough with smashed avocado and sea salt", "Price": "12.0"},
        ],
        "ubereats": "https://www.ubereats.com/ca/store/haute-coffee-153-dupont-st/BSERPP2pQ6uHyIPgpZ_tFg",
        "doordash": "https://www.doordash.com/store/haute-coffee-toronto-27619/",
    },
]


def build_sample_output():
    """Build output rows from hardcoded sample data (demo mode)."""
    menu_rows = []
    links_rows = []
    for entry in SAMPLE_DATA:
        for item in entry["menu"]:
            menu_rows.append({
                "Shop Name": entry["shop_name"],
                "Shop Code": entry["shop_code"],
                "Name": item["Name"],
                "Description": item["Description"],
                "Price": item["Price"],
            })
        links_rows.append({
            "Shop Name": entry["shop_name"],
            "Shop Code": entry["shop_code"],
            "Ubareats Links": entry["ubereats"],
            "Doordash Links": entry["doordash"],
        })
    return menu_rows, links_rows


def run_pipeline(input_path: str = None, skip_scrape: bool = False):
    """Main pipeline."""
    print("\n" + "=" * 60)
    print("  RESTAURANT DATA COLLECTION PIPELINE")
    print("=" * 60)

    menu_rows = []
    links_rows = []
    missing_rows = []

    # ── Step 1: Load records ──────────────────────────────────────────────────
    if skip_scrape:
        print("\n[1/4] Demo mode — using sample data")
        menu_rows, links_rows = build_sample_output()
        print(f"  {len(links_rows)} restaurants loaded from sample")

    else:
        print("\n[1/4] Loading place records...")
        if input_path:
            p = Path(input_path)
            if p.suffix == ".zip":
                records = load_from_zip(input_path)
            else:
                records = load_from_csv(input_path)
        else:
            records = load_all_zips("data")

        if not records:
            print("  No records found. Check your data/ folder for ZIP or CSV files.")
            return

        print(f"  Loaded {len(records)} place records")

        # ── Step 2: Collect menus ─────────────────────────────────────────────
        print(f"\n[2/4] Collecting menu data for {len(records)} restaurants...")
        for i, place in enumerate(records, 1):
            print(f"  [{i}/{len(records)}] {place.name}")
            try:
                items = get_menu_items(place)
                if items:
                    for item in items:
                        menu_rows.append(item.to_dict(place.name, place.place_id))
                    print(f"    ✓ {len(items)} menu items found")
                else:
                    print(f"    ✗ No menu items found")
                    missing_rows.append({
                        "Shop Name": place.name,
                        "Shop Code": place.place_id,
                        "Place ID": place.place_id,
                        "Failure Reason": "Menu not found on any source",
                    })
            except Exception as e:
                log.error(f"Menu error for {place.name}: {e}")
                missing_rows.append({
                    "Shop Name": place.name,
                    "Shop Code": place.place_id,
                    "Place ID": place.place_id,
                    "Failure Reason": f"Processing error: {e}",
                })
            time.sleep(1)

        # ── Step 3: Collect ordering links ────────────────────────────────────
        print(f"\n[3/4] Collecting ordering links...")
        for i, place in enumerate(records, 1):
            print(f"  [{i}/{len(records)}] {place.name}")
            try:
                links = get_ordering_links(place)
                place.ubereats_url = links["ubereats_url"]
                place.doordash_url = links["doordash_url"]
                place.grubhub_url = links["grubhub_url"]

                links_rows.append({
                    "Shop Name": place.name,
                    "Shop Code": place.place_id,
                    "Ubareats Links": place.ubereats_url,
                    "Doordash Links": place.doordash_url,
                })
                print(f"    UberEats: {'✓' if place.ubereats_url else '✗'}  "
                      f"DoorDash: {'✓' if place.doordash_url else '✗'}")

                if not place.ubereats_url and not place.doordash_url:
                    missing_rows.append({
                        "Shop Name": place.name,
                        "Shop Code": place.place_id,
                        "Place ID": place.place_id,
                        "Failure Reason": "No ordering links found (UberEats + DoorDash both missing)",
                    })
            except Exception as e:
                log.error(f"Links error for {place.name}: {e}")
                missing_rows.append({
                    "Shop Name": place.name,
                    "Shop Code": place.place_id,
                    "Place ID": place.place_id,
                    "Failure Reason": f"Links error: {e}",
                })
            time.sleep(1)

    # ── Step 4: Export ────────────────────────────────────────────────────────
    print("\n[4/4] Exporting Excel file...")
    export(menu_rows, links_rows, missing_rows)

    # Summary
    print("\n" + "=" * 60)
    print("  PIPELINE COMPLETE")
    print("=" * 60)
    print(f"  Menu rows collected    : {len(menu_rows)}")
    print(f"  Restaurants with links : {len(links_rows)}")
    print(f"  Missing / errors       : {len(missing_rows)}")
    print(f"\n  Output: output/restaurant_data.xlsx")
    print()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Restaurant Data Collection Pipeline")
    parser.add_argument("--input", help="Path to ZIP or CSV input file")
    parser.add_argument(
        "--skip-scrape",
        action="store_true",
        help="Use sample data only (demo mode, no web requests)",
    )
    args = parser.parse_args()

    Path("logs").mkdir(exist_ok=True)
    Path("output").mkdir(exist_ok=True)

    run_pipeline(input_path=args.input, skip_scrape=args.skip_scrape)