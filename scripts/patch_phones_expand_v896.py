#!/usr/bin/env python3
"""Patch v8.9.6: Expand phones section with 6 verified multi-store Bahrain devices.

- Adds 6 real verified multi-store phones to electronics.json (idempotent):
  1. samsung-s25-256 (Sharaf DG 289.890 vs eXtra 379.000, LuLu 379.000 Out of Stock)
  2. samsung-a56-128 (Sharaf DG 139.986 vs LuLu 175.000 Out of Stock)
  3. iphone-16-plus-128 (LuLu 318.900 vs Sharaf DG 339.990)
  4. samsung-a36-256 (Sharaf DG 152.980 vs LuLu 160.000 Out of Stock)
  5. samsung-s24-ultra-256 (Sharaf DG 537.000 vs Bin Hindi Samsung 537.000)
  6. iphone-16-pro-max-256 (LuLu 464.990 Out of Stock vs Sharaf DG 579.986)
- Adds 6 SHARAF_QUERIES entries to scripts/update_electronics.py (idempotent).
- Bumps sw.js cache version waffirha-v103 -> waffirha-v104.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ELEC_JSON = ROOT / "electronics.json"
UPDATER_PY = ROOT / "scripts" / "update_electronics.py"
SW_JS = ROOT / "sw.js"

TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")

NEW_ITEMS = [
    {
        "id": "samsung-s25-256",
        "cat": "phone",
        "brand": "samsung",
        "titleAr": "سامسونج جالاكسي S25",
        "model": "12GB · 256GB · 5G",
        "titleEn": "Samsung Galaxy S25 5G",
        "specs": "12GB RAM · 256GB · 5G · Navy / Mint",
        "img": "",
        "fallback": "📱",
        "sharaf": {
            "price": 289.89,
            "was": 305.0,
            "url": "https://bahrain.sharafdg.com/?dFR%5Btaxonomies.attr.Brand%5D%5B0%5D=Samsung&hFR%5Btaxonomies.taxonomies_hierarchical%5D%5B0%5D=Mobiles%20%26%20Tablets%20%3E%20Mobiles&post_type=product&q=Smartphones",
            "updatedAt": TODAY,
        },
        "extra": {
            "price": 379.0,
            "was": None,
            "url": "https://www.extra.com/en-bh/mobiles-tablets/mobiles/smartphone/samsung-galaxy-s25-5g-256-gb-navy/p/100392593",
            "updatedAt": TODAY,
        },
        "lulu": {
            "price": 379.0,
            "was": None,
            "outOfStock": True,
            "url": "https://gcc.luluhypermarket.com/en-bh/samsung-galaxy-s25-5g-smartphone-12-gb-ram-256-gb-storage-navy/p/2421033/",
            "updatedAt": TODAY,
        },
    },
    {
        "id": "samsung-a56-128",
        "cat": "phone",
        "brand": "samsung",
        "titleAr": "سامسونج جالاكسي A56 (128GB)",
        "model": "8GB · 128GB · 5G",
        "titleEn": "Samsung Galaxy A56 5G (128GB)",
        "specs": "8GB RAM · 128GB · 6.7\" Super AMOLED · 5000mAh",
        "img": "",
        "fallback": "📱",
        "sharaf": {
            "price": 139.986,
            "was": 175.0,
            "url": "https://bahrain.sharafdg.com/c/mobiles_tablets/mobiles/",
            "updatedAt": TODAY,
        },
        "lulu": {
            "price": 175.0,
            "was": None,
            "outOfStock": True,
            "url": "https://gcc.luluhypermarket.com/en-bh/samsung-galaxy-a56-5g-smartphone-8-ram-awesome-olive/p/2452044/",
            "updatedAt": TODAY,
        },
    },
    {
        "id": "iphone-16-plus-128",
        "cat": "phone",
        "brand": "apple",
        "titleAr": "آيفون 16 بلس (128GB)",
        "model": "128GB · 5G",
        "titleEn": "Apple iPhone 16 Plus (128GB)",
        "specs": "128GB · 6.7\" Super Retina XDR · A18 · 5G",
        "img": "",
        "fallback": "📱",
        "lulu": {
            "price": 318.9,
            "was": None,
            "url": "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Apple",
            "updatedAt": TODAY,
        },
        "sharaf": {
            "price": 339.99,
            "was": 431.992,
            "url": "https://bahrain.sharafdg.com/product/apple-iphone-16-plus-128gb-ultramarine/",
            "updatedAt": TODAY,
        },
    },
    {
        "id": "samsung-a36-256",
        "cat": "phone",
        "brand": "samsung",
        "titleAr": "سامسونج جالاكسي A36",
        "model": "8GB · 256GB · 5G",
        "titleEn": "Samsung Galaxy A36 5G",
        "specs": "8GB RAM · 256GB · 5G · Awesome Black",
        "img": "",
        "fallback": "📱",
        "sharaf": {
            "price": 152.98,
            "was": 160.0,
            "url": "https://bahrain.sharafdg.com/product/samsung-galaxy-a36-5g-256gb-8gb-ram-awesome-black-smartphone/",
            "updatedAt": TODAY,
        },
        "lulu": {
            "price": 160.0,
            "was": None,
            "outOfStock": True,
            "url": "https://gcc.luluhypermarket.com/en-bh/samsung-galaxy-a36-5g-smartphone-8-ram-awesome-black/p/2452041/",
            "updatedAt": TODAY,
        },
    },
    {
        "id": "samsung-s24-ultra-256",
        "cat": "phone",
        "brand": "samsung",
        "titleAr": "سامسونج جالاكسي S24 Ultra",
        "model": "12GB · 256GB · 5G",
        "titleEn": "Samsung Galaxy S24 Ultra",
        "specs": "12GB RAM · 256GB · 5G · Titanium Grey",
        "img": "",
        "fallback": "📱",
        "sharaf": {
            "price": 537.0,
            "was": None,
            "url": "https://bahrain.sharafdg.com/product/samsung-galaxy-s24-ultra-256gb-titanium-grey-5g-smartphone/",
            "updatedAt": TODAY,
        },
        "binhindi": {
            "price": 537.0,
            "was": None,
            "url": "https://www.bheshop.com/Products/ProductDetails/517",
            "updatedAt": TODAY,
        },
    },
    {
        "id": "iphone-16-pro-max-256",
        "cat": "phone",
        "brand": "apple",
        "titleAr": "آيفون 16 برو ماكس",
        "model": "256GB · 5G",
        "titleEn": "Apple iPhone 16 Pro Max",
        "specs": "256GB · 5G · Desert Titanium",
        "img": "",
        "fallback": "📱",
        "lulu": {
            "price": 464.99,
            "was": None,
            "outOfStock": True,
            "url": "https://gcc.luluhypermarket.com/en-bh/apple-iphone-16-pro-max-5g-smartphone-256-gb-storage-desert-titanium/p/2347814/",
            "updatedAt": TODAY,
        },
        "sharaf": {
            "price": 579.986,
            "was": None,
            "url": "https://bahrain.sharafdg.com/product/apple-iphone-16-pro-max-256gb-desert-titanium/",
            "updatedAt": TODAY,
        },
    },
]

NEW_SHARAF_QUERIES = {
    "samsung-s25-256": 'site:bahrain.sharafdg.com "Galaxy S25" 256GB -Ultra -FE BHD',
    "samsung-a56-128": 'site:bahrain.sharafdg.com "Galaxy A56" 128GB BHD',
    "iphone-16-plus-128": 'site:bahrain.sharafdg.com "iPhone 16 Plus" 128GB BHD',
    "samsung-a36-256": 'site:bahrain.sharafdg.com "Galaxy A36" 256GB BHD',
    "samsung-s24-ultra-256": 'site:bahrain.sharafdg.com "S24 Ultra" 256GB BHD',
    "iphone-16-pro-max-256": 'site:bahrain.sharafdg.com "iPhone 16 Pro Max" 256GB BHD',
}


def patch_electronics_json() -> tuple[int, int]:
    data = json.loads(ELEC_JSON.read_text(encoding="utf-8"))
    items = data.get("items", [])
    existing_ids = {it.get("id") for it in items}
    added = 0
    for new_item in NEW_ITEMS:
        if new_item["id"] not in existing_ids:
            items.append(new_item)
            existing_ids.add(new_item["id"])
            added += 1
    data["items"] = items
    if added:
        data["updatedAt"] = TODAY
        ELEC_JSON.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return added, len(items)


def patch_updater_py() -> int:
    src = UPDATER_PY.read_text(encoding="utf-8")
    to_add = [
        f'    "{k}": \'{v}\','
        for k, v in NEW_SHARAF_QUERIES.items()
        if f'"{k}":' not in src
    ]
    if not to_add:
        return 0
    match = re.search(r"(SHARAF_QUERIES\s*=\s*\{.*?)(^\})", src, flags=re.DOTALL | re.MULTILINE)
    if not match:
        print("WARN: SHARAF_QUERIES block not found in update_electronics.py")
        return 0
    insert_block = "\n".join(to_add) + "\n"
    new_src = src[: match.start(2)] + insert_block + src[match.start(2) :]
    UPDATER_PY.write_text(new_src, encoding="utf-8")
    return len(to_add)


def bump_sw() -> str:
    if not SW_JS.exists():
        return "missing"
    src = SW_JS.read_text(encoding="utf-8")
    if "waffirha-v104" in src:
        return "already-v104"
    new_src, count = re.subn(r"waffirha-v(\d+)", "waffirha-v104", src, count=1)
    if count:
        SW_JS.write_text(new_src, encoding="utf-8")
        return "bumped-to-v104"
    return "no-match"


def main() -> int:
    if not ELEC_JSON.exists():
        print(f"MISSING {ELEC_JSON}")
        return 1
    added, total = patch_electronics_json()
    q_added = patch_updater_py() if UPDATER_PY.exists() else 0
    sw_status = bump_sw()
    print(f"PATCHED electronics.json: added={added}, total_items={total}")
    print(f"PATCHED scripts/update_electronics.py: added_queries={q_added}")
    print(f"SW_BUMP: {sw_status}")
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
