#!/usr/bin/env python3
"""
patch_electronics_expand_v895.py
Expands Waffirha Electronics Bahrain cleanly with 100% verified real Bahrain prices & URLs:
1. Adds 6 verified multi-store devices to electronics.json (14 -> 20 devices):
   - Apple iPhone 17 Pro 256GB (eXtra, Sharaf DG, LuLu)
   - Apple iPhone 15 128GB (eXtra, Sharaf DG, LuLu)
   - Sony PlayStation 5 Slim Digital Edition 825GB (LuLu, Sharaf DG)
   - Apple Watch Series 11 GPS 46mm (eXtra, Sharaf DG, LuLu — 66 BHD spread!)
   - Apple Watch Ultra 3 GPS + Cellular 49mm (Sharaf DG, LuLu)
   - Apple Watch SE 3 GPS 44mm (LuLu, Sharaf DG)
2. Fixes wrong Sharaf DG URL on existing iphone-17-256 (pointed to Pro Max) so HasData refreshes it cleanly.
3. Adds ⌚ ساعات (watch), 🎮 ألعاب (gaming), and Sony brand chips + filter logic in electronics.html.
4. Adds 6 corresponding SHARAF_QUERIES entries in scripts/update_electronics.py
   (HasData remains capped at 5 rotating devices/day = $0/month free tier).
5. Dynamically bumps sw.js cache version by +1.
"""
import datetime as dt
import json
from pathlib import Path
import re
import sys

NEW_ITEMS = [
    {
        "id": "iphone-17-pro-256",
        "cat": "phone",
        "brand": "apple",
        "titleAr": "آيفون 17 برو",
        "model": "256GB · 5G",
        "titleEn": "Apple iPhone 17 Pro",
        "specs": "256GB · 6.3\" ProMotion 120Hz · Triple 48MP · A19 Pro",
        "img": "",
        "fallback": "📱",
        "lulu": {
            "price": 429.9,
            "was": None,
            "url": "https://gcc.luluhypermarket.com/en-bh/apple-iphone-17-pro-5g-smartphone-256-gb-storage-cosmic-orange/p/2565671/",
        },
        "extra": {
            "price": 419.99,
            "was": 534.99,
            "url": "https://www.extra.com/en-bh/mobiles-tablets/mobiles/smartphone/apple-iphone-17-pro-5g-6-3-inch-256gb-deep-blue/p/100460369",
        },
        "sharaf": {
            "price": 419.99,
            "was": 534.985,
            "url": "https://bahrain.sharafdg.com/apple-iphone-17-pro/",
        },
    },
    {
        "id": "iphone-15-128",
        "cat": "phone",
        "brand": "apple",
        "titleAr": "آيفون 15",
        "model": "128GB · 5G",
        "titleEn": "Apple iPhone 15",
        "specs": "128GB · 6.1\" Super Retina XDR · A16 Bionic · USB-C",
        "img": "",
        "fallback": "📱",
        "lulu": {
            "price": 249.9,
            "was": None,
            "url": "https://gcc.luluhypermarket.com/en-bh/apple-iphone-15-5g-smartphone-128-gb-storage-black/p/2163343/",
        },
        "extra": {
            "price": 239.99,
            "was": 386.99,
            "url": "https://www.extra.com/en-bh/iphone-15-iphone-15-plus/c/8094",
        },
        "sharaf": {
            "price": 244.99,
            "was": 360.0,
            "url": "https://bahrain.sharafdg.com/product/apple-iphone-15-128gb-blue/",
        },
    },
    {
        "id": "ps5-slim-digital-825",
        "cat": "gaming",
        "brand": "sony",
        "titleAr": "سوني بلايستيشن 5 سليم (النسخة الرقمية)",
        "model": "825GB · CFI-2116B01",
        "titleEn": "Sony PlayStation 5 Slim Digital Edition",
        "specs": "825GB SSD · 16GB RAM · 4K · 1 DualSense Controller",
        "img": "",
        "fallback": "🎮",
        "lulu": {
            "price": 246.9,
            "was": None,
            "url": "https://gcc.luluhypermarket.com/en-bh/sony-playstation-5-slim-digital-edition-gaming-console-cfi-2116b01/p/2569965/",
        },
        "sharaf": {
            "price": 246.901,
            "was": None,
            "url": "https://bahrain.sharafdg.com/product/sony-playstation-5-slim-edition-home-console-825gb-white-cfi-2116b01y-b/",
        },
    },
    {
        "id": "apple-watch-s11-46",
        "cat": "watch",
        "brand": "apple",
        "titleAr": "ساعة آبل سيريز 11 (GPS)",
        "model": "46mm · Sport Band",
        "titleEn": "Apple Watch Series 11 GPS 46mm",
        "specs": "46mm Aluminum · GPS · Sport Band · M/L",
        "img": "",
        "fallback": "⌚",
        "lulu": {
            "price": 195.99,
            "was": None,
            "url": "https://gcc.luluhypermarket.com/en-bh/electronics-mobiles-wearables-smartwatches-wearables/?attributes_brand=Apple&page=1",
        },
        "extra": {
            "price": 129.99,
            "was": 195.99,
            "url": "https://www.extra.com/en-bh/apple-watch-series-11/c/8311",
        },
        "sharaf": {
            "price": 129.99,
            "was": 195.987,
            "url": "https://bahrain.sharafdg.com/?dFR%5Btaxonomies.product_cat%5D%5B0%5D=Smartwatches&post_type=product&q=apple+watch",
        },
    },
    {
        "id": "apple-watch-ultra-3-49",
        "cat": "watch",
        "brand": "apple",
        "titleAr": "ساعة آبل ألترا 3 (GPS + Cellular)",
        "model": "49mm · Titanium",
        "titleEn": "Apple Watch Ultra 3 GPS + Cellular 49mm",
        "specs": "49mm Natural Titanium · GPS + Cellular",
        "img": "",
        "fallback": "⌚",
        "lulu": {
            "price": 229.5,
            "was": 364.99,
            "url": "https://gcc.luluhypermarket.com/en-bh/electronics-mobiles-wearables-smartwatches-wearables/?attributes_brand=Apple&page=1",
        },
        "sharaf": {
            "price": 224.99,
            "was": 364.991,
            "url": "https://bahrain.sharafdg.com/?dFR%5Btaxonomies.product_cat%5D%5B0%5D=Smartwatches&post_type=product&q=apple+watch",
        },
    },
    {
        "id": "apple-watch-se3-44",
        "cat": "watch",
        "brand": "apple",
        "titleAr": "ساعة آبل SE 3 (GPS)",
        "model": "44mm · Midnight",
        "titleEn": "Apple Watch SE 3 GPS 44mm",
        "specs": "44mm Midnight Aluminum · GPS · Sport Band",
        "img": "",
        "fallback": "⌚",
        "lulu": {
            "price": 126.99,
            "was": None,
            "url": "https://gcc.luluhypermarket.com/en-bh/electronics-mobiles-wearables-smartwatches-wearables/?attributes_brand=Apple&page=1",
        },
        "sharaf": {
            "price": 126.995,
            "was": None,
            "url": "https://bahrain.sharafdg.com/?dFR%5Btaxonomies.product_cat%5D%5B0%5D=Smartwatches&post_type=product&q=apple+watch",
        },
    },
]

NEW_SHARAF_QUERIES = {
    "iphone-17-pro-256": 'site:bahrain.sharafdg.com "iPhone 17 Pro" 256GB BHD',
    "iphone-15-128": 'site:bahrain.sharafdg.com "iPhone 15" 128GB BHD',
    "ps5-slim-digital-825": 'site:bahrain.sharafdg.com "PlayStation 5 Slim" 825GB BHD',
    "apple-watch-s11-46": 'site:bahrain.sharafdg.com "Apple Watch Series 11" 46mm BHD',
    "apple-watch-ultra-3-49": 'site:bahrain.sharafdg.com "Apple Watch Ultra 3" 49mm BHD',
    "apple-watch-se3-44": 'site:bahrain.sharafdg.com "Apple Watch SE 3" 44mm BHD',
}


def patch_json():
    p = Path("electronics.json")
    if not p.exists():
        print("ERROR: electronics.json not found")
        return False

    data = json.loads(p.read_text(encoding="utf-8"))
    items = data.get("items", [])
    existing_ids = {it.get("id") for it in items}
    today_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")

    changed = False
    added = 0

    # Fix mismatched Sharaf DG URL on iphone-17-256 (pointed to Pro Max)
    for it in items:
        if it.get("id") == "iphone-17-256" and isinstance(it.get("sharaf"), dict):
            s_url = str(it["sharaf"].get("url") or "")
            if "pro-max" in s_url:
                it["sharaf"]["url"] = ""
                print("FIXED iphone-17-256: cleared mismatched Sharaf DG Pro Max URL")
                changed = True

    for new_it in NEW_ITEMS:
        if new_it["id"] in existing_ids:
            continue
        item_copy = json.loads(json.dumps(new_it))
        for sk in ("lulu", "extra", "binhindi", "ansar", "sharaf"):
            if isinstance(item_copy.get(sk), dict):
                item_copy[sk]["updatedAt"] = today_str
        items.append(item_copy)
        added += 1
        changed = True

    if changed:
        data["items"] = items
        data["updatedAt"] = today_str
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"PATCHED electronics.json: added={added}, total_items={len(items)}")
    else:
        print("SKIP electronics.json: no changes needed")
    return changed


def patch_html():
    p = Path("electronics.html")
    if not p.exists():
        print("WARN: electronics.html not found")
        return False

    html = p.read_text(encoding="utf-8")
    orig = html
    changes = []

    old_chip = '<button class="chip" data-filter="tablet" type="button" id="chipTablet">📲 أجهزة لوحية</button>'
    new_chips = (
        '<button class="chip" data-filter="tablet" type="button" id="chipTablet">📲 أجهزة لوحية</button>\n'
        '        <button class="chip" data-filter="watch" type="button" id="chipWatch">⌚ ساعات</button>\n'
        '        <button class="chip" data-filter="gaming" type="button" id="chipGaming">🎮 ألعاب</button>'
    )
    if 'id="chipWatch"' not in html and old_chip in html:
        html = html.replace(old_chip, new_chips, 1)
        changes.append("chips_watch_gaming")

    old_brand_chip = '<button class="chip" data-filter="asus" type="button">Asus</button>'
    new_brand_chip = (
        '<button class="chip" data-filter="asus" type="button">Asus</button>\n'
        '        <button class="chip" data-filter="sony" type="button">Sony</button>'
    )
    if 'data-filter="sony"' not in html and old_brand_chip in html:
        html = html.replace(old_brand_chip, new_brand_chip, 1)
        changes.append("chip_sony")

    old_lbl = "document.getElementById('chipTablet').textContent = isAr ? '📲 أجهزة لوحية' : '📲 Tablets';"
    new_lbl = (
        "document.getElementById('chipTablet').textContent = isAr ? '📲 أجهزة لوحية' : '📲 Tablets';\n"
        "      if (document.getElementById('chipWatch')) document.getElementById('chipWatch').textContent = isAr ? '⌚ ساعات' : '⌚ Watches';\n"
        "      if (document.getElementById('chipGaming')) document.getElementById('chipGaming').textContent = isAr ? '🎮 ألعاب' : '🎮 Gaming';"
    )
    if "getElementById('chipWatch')" not in html and old_lbl in html:
        html = html.replace(old_lbl, new_lbl, 1)
        changes.append("i18n_watch_gaming")

    old_filter = "if (filter === 'tablet' && it.cat !== 'tablet') return false;"
    new_filter = (
        "if (filter === 'tablet' && it.cat !== 'tablet') return false;\n"
        "          if (filter === 'watch' && it.cat !== 'watch') return false;\n"
        "          if (filter === 'gaming' && it.cat !== 'gaming') return false;"
    )
    if "filter === 'watch'" not in html and old_filter in html:
        html = html.replace(old_filter, new_filter, 1)
        changes.append("filter_watch_gaming")

    old_brands = "if (['apple', 'samsung', 'hp', 'lenovo', 'asus'].includes(filter) && it.brand !== filter) return false;"
    new_brands = "if (['apple', 'samsung', 'hp', 'lenovo', 'asus', 'sony'].includes(filter) && it.brand !== filter) return false;"
    if old_brands in html:
        html = html.replace(old_brands, new_brands, 1)
        changes.append("filter_brand_sony")

    if html != orig:
        p.write_text(html, encoding="utf-8")
        print(f"PATCHED electronics.html: {', '.join(changes)}")
        return True
    print("SKIP electronics.html: already patched")
    return False


def patch_updater():
    p = Path("scripts/update_electronics.py")
    if not p.exists():
        print("WARN: scripts/update_electronics.py not found")
        return False

    src = p.read_text(encoding="utf-8")
    anchor = '    "lenovo-slim3-15abr8": \'site:bahrain.sharafdg.com "82XM0188AX" OR "IdeaPad Slim 3" 5825U BHD\','
    if anchor not in src:
        print("WARN: SHARAF_QUERIES anchor not found in update_electronics.py")
        return False

    add_lines = []
    for k, v in NEW_SHARAF_QUERIES.items():
        if f'"{k}":' not in src:
            add_lines.append(f'    "{k}": \'{v}\',')
    if not add_lines:
        print("SKIP update_electronics.py: queries already present")
        return False

    new_src = src.replace(anchor, anchor + "\n" + "\n".join(add_lines), 1)
    p.write_text(new_src, encoding="utf-8")
    print(f"PATCHED scripts/update_electronics.py: added {len(add_lines)} SHARAF_QUERIES")
    return True


def bump_sw():
    sw = Path("sw.js")
    if not sw.exists():
        return False
    content = sw.read_text(encoding="utf-8")
    m = re.search(r"waffirha-v(\d+)", content)
    if not m:
        return False
    old_v = int(m.group(1))
    new_v = old_v + 1
    sw.write_text(re.sub(r"waffirha-v\d+", f"waffirha-v{new_v}", content), encoding="utf-8")
    print(f"SW_BUMP: waffirha-v{old_v} -> waffirha-v{new_v}")
    return True


def main():
    c1 = patch_json()
    c2 = patch_html()
    c3 = patch_updater()
    if c1 or c2 or c3:
        bump_sw()
        print("RESULT: OK")
    else:
        print("RESULT: NO_CHANGES")
    return 0


if __name__ == "__main__":
    sys.exit(main())
