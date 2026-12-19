#!/usr/bin/env python3
"""Daily safe price updater + gentle auto-discovery for Waffirha Electronics (v3).

Features:
1) Uses curl_cffi (Chrome TLS fingerprint) when installed, with graceful urllib fallback.
2) Tracks blocked counts per store so one store's 403 never stops the other store.
3) Safely updates prices for existing direct product pages in electronics.json
   (0.30x - 2.50x sanity bounds so blocked pages or accessories never overwrite).
4) Gently scans public LuLu BH & Sharaf DG BH listing pages (JSON-LD only)
   to discover newly matched phones/laptops with strict brand + model + storage
   matching and an accessory blacklist (MAX_NEW_PER_RUN=3).
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

try:
    from curl_cffi import requests as cffi_requests
    HAS_CFFI = True
except Exception:
    cffi_requests = None
    HAS_CFFI = False

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "electronics.json"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-BH,en;q=0.9,ar;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Upgrade-Insecure-Requests": "1",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
}

GENERIC_MARKERS = (
    "?q=",
    "/electronics-mobiles-wearables-mobiles/",
    "/electronics-computer-accessories-laptops-pcs/",
    "/mobiles-iphone/",
    "/c/computing/laptops/",
    "/apple-iphone-17/",
    "/c/mobiles_tablets/",
    "/4-Days-Mega-Offer/",
)

DISCOVERY_PAGES = {
    "phone": {
        "lulu": "https://gcc.luluhypermarket.com/en-bh/electronics-mobiles-wearables-mobiles/",
        "sharaf": "https://bahrain.sharafdg.com/c/mobiles_tablets/mobiles/",
    },
    "laptop": {
        "lulu": "https://gcc.luluhypermarket.com/en-bh/electronics-computer-accessories-laptops-pcs/",
        "sharaf": "https://bahrain.sharafdg.com/c/computing/laptops/",
    },
}

ACCESSORY_WORDS = (
    "case", "cover", "charger", "adapter", "cable", "protector", "glass",
    "tempered", "strap", "band", "bag", "sleeve", "backpack", "stand",
    "holder", "dock", "hub", "mouse", "keyboard", "power bank", "skin",
    "folio", "pencil", "stylus", "cleaner", "mount", "wallet", "ring",
)

BRAND_MAP = {
    "apple": ("iphone", "ipad", "airpods", "macbook", "apple"),
    "samsung": ("samsung", "galaxy"),
    "hp": ("hp ", "hewlett"),
    "lenovo": ("lenovo", "ideapad", "thinkpad", "yoga"),
    "asus": ("asus", "vivobook", "zenbook", "rog"),
    "xiaomi": ("xiaomi", "redmi", "poco"),
    "honor": ("honor",),
    "huawei": ("huawei", "matepad"),
    "dell": ("dell", "inspiron", "xps", "latitude"),
    "acer": ("acer", "aspire", "nitro"),
}

MAX_NEW_PER_RUN = 3
MAX_BLOCKED_PER_STORE = 4


def is_product_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    return not any(marker in url for marker in GENERIC_MARKERS)


def fetch_html(url: str, timeout: int = 25) -> str | None:
    if HAS_CFFI and cffi_requests is not None:
        try:
            resp = cffi_requests.get(
                url,
                headers=HEADERS,
                impersonate="chrome",
                timeout=timeout,
                allow_redirects=True,
            )
            if resp.status_code == 200 and resp.text:
                return resp.text
            print(f"BLOCKED {url} -> HTTP {resp.status_code}")
            return None
        except Exception as exc:
            print(f"CFFI_ERR {url} -> {exc}")

    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            return raw.decode("utf-8", errors="ignore")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
        print(f"BLOCKED {url} -> {exc}")
        return None


def _to_float(val) -> float | None:
    try:
        cleaned = re.sub(r"[^\d.]", "", str(val))
        if not cleaned:
            return None
        num = float(cleaned)
        return round(num, 3) if num > 0 else None
    except ValueError:
        return None


def _walk_jsonld(obj):
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from _walk_jsonld(v)
    elif isinstance(obj, list):
        for el in obj:
            yield from _walk_jsonld(el)


def _iter_jsonld_blocks(html: str):
    for match in re.finditer(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        flags=re.IGNORECASE | re.DOTALL,
    ):
        blob = match.group(1).strip()
        try:
            yield json.loads(blob)
        except json.JSONDecodeError:
            continue


def extract_bhd_price(html: str) -> tuple[float | None, float | None]:
    for data in _iter_jsonld_blocks(html):
        for node in _walk_jsonld(data):
            if str(node.get("@type", "")).lower() in ("offer", "aggregateoffer"):
                price = _to_float(node.get("price") or node.get("lowPrice"))
                if price:
                    was = _to_float(node.get("highPrice"))
                    return price, was

    meta_patterns = [
        r'<meta[^>]+property=["\']product:price:amount["\'][^>]+content=["\']([\d.,]+)["\']',
        r'<meta[^>]+content=["\']([\d.,]+)["\'][^>]+property=["\']product:price:amount["\']',
        r'"sale_price"\s*:\s*["\']?([\d.]+)',
        r'"final_price"\s*:\s*["\']?([\d.]+)',
    ]
    for pat in meta_patterns:
        m = re.search(pat, html, flags=re.IGNORECASE)
        if m:
            p = _to_float(m.group(1))
            if p:
                return p, None

    m = re.search(r"\bBHD\s*([\d,]+\.\d{2,3})\b", html, flags=re.IGNORECASE)
    if m:
        p = _to_float(m.group(1))
        if p:
            return p, None

    return None, None


def sane_price(new_price: float, old_price: float) -> bool:
    if old_price <= 0:
        return 10.0 <= new_price <= 2000.0
    return (old_price * 0.30) <= new_price <= (old_price * 2.50)


def detect_brand(title_lower: str) -> str:
    for brand, keys in BRAND_MAP.items():
        if any(k in title_lower for k in keys):
            return brand
    return "other"


def is_accessory(title_lower: str) -> bool:
    return any(w in title_lower for w in ACCESSORY_WORDS)


def match_key(title: str, cat: str) -> tuple[str, str] | None:
    """Strict canonical key to match the exact same device across two stores."""
    low = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    if is_accessory(low):
        return None
    brand = detect_brand(low)
    if brand == "other":
        return None

    stor_m = re.search(r"\b(64|128|256|512)\s*gb\b|\b(1|2)\s*tb\b", low)
    storage = stor_m.group(0).replace(" ", "") if stor_m else ""

    if cat == "phone":
        ip = re.search(r"\biphone\s+(\d{2})(?:\s+(pro\s+max|pro|plus|air|e))?\b", low)
        if ip and storage:
            gen = ip.group(1)
            var = (ip.group(2) or "").replace(" ", "")
            return brand, f"iphone-{gen}{'-' + var if var else ''}-{storage}"
        sg = re.search(r"\bgalaxy\s+([aszm]\d{1,2})(?:\s+(ultra|plus|fe|fold|flip|edge))?\b", low)
        if sg and storage:
            mod = sg.group(1)
            var = sg.group(2) or ""
            return brand, f"galaxy-{mod}{'-' + var if var else ''}-{storage}"
        sku = re.search(r"\bsm\s*([a-z0-9]{5,8})\b", low)
        if sku:
            return brand, f"sm-{sku.group(1)}"
        return None

    if cat == "laptop":
        orig_low = title.lower()
        code = re.search(r"\b([a-z0-9]{2,6}-[a-z0-9]{5,12}|8[0-9][a-z0-9]{8}|e\d{4}[a-z]{2}-[a-z0-9]+)\b", orig_low)
        if code:
            return brand, f"lap-{code.group(1)}"
        return None

    return None


def extract_listing_candidates(html: str, cat: str, base_url: str) -> list[dict]:
    """Extracts candidate products from JSON-LD ItemList / Product blocks."""
    out = []
    min_price = 45.0 if cat == "phone" else 95.0
    for data in _iter_jsonld_blocks(html):
        for node in _walk_jsonld(data):
            if str(node.get("@type", "")).lower() != "product":
                continue
            name = str(node.get("name") or "").strip()
            if not name:
                continue
            offers = node.get("offers")
            offer = offers[0] if isinstance(offers, list) and offers else (offers if isinstance(offers, dict) else {})
            price = _to_float(offer.get("price") or offer.get("lowPrice"))
            if not price or price < min_price or price > 2000.0:
                continue
            url = str(node.get("url") or offer.get("url") or base_url).strip()
            if url.startswith("/"):
                origin = re.match(r"^(https?://[^/]+)", base_url)
                url = (origin.group(1) + url) if origin else base_url
            img = node.get("image")
            if isinstance(img, list):
                img = img[0] if img else ""
            elif isinstance(img, dict):
                img = img.get("url", "")
            img = str(img or "").strip()

            mk = match_key(name, cat)
            if not mk:
                continue
            brand, key = mk
            out.append({
                "key": key,
                "brand": brand,
                "cat": cat,
                "name": name,
                "price": price,
                "url": url,
                "img": img,
            })
    return out


def discover_new_items(existing_items: list[dict]) -> list[dict]:
    existing_keys = set()
    for it in existing_items:
        existing_keys.add(it.get("id", "").lower())
        mk = match_key(f"{it.get('titleEn', '')} {it.get('model', '')}", it.get("cat", ""))
        if mk:
            existing_keys.add(mk[1])

    new_items = []
    for cat, stores in DISCOVERY_PAGES.items():
        if len(new_items) >= MAX_NEW_PER_RUN:
            break
        print(f"DISCOVER_SCAN cat={cat}")
        lulu_html = fetch_html(stores["lulu"])
        time.sleep(1.5)
        sharaf_html = fetch_html(stores["sharaf"])
        time.sleep(1.5)

        lulu_map = {c["key"]: c for c in extract_listing_candidates(lulu_html, cat, stores["lulu"])} if lulu_html else {}
        sharaf_map = {c["key"]: c for c in extract_listing_candidates(sharaf_html, cat, stores["sharaf"])} if sharaf_html else {}
        print(f"DISCOVER_POOL cat={cat} lulu={len(lulu_map)} sharaf={len(sharaf_map)}")

        if not lulu_map or not sharaf_map:
            continue

        for key in sorted(set(lulu_map) & set(sharaf_map)):
            if key in existing_keys:
                continue
            lc, sc = lulu_map[key], sharaf_map[key]
            lo, hi = min(lc["price"], sc["price"]), max(lc["price"], sc["price"])
            if hi > lo * 2.2:
                continue

            img = sc["img"] or lc["img"] or ""
            if not img.startswith("http"):
                continue

            short_en = re.sub(r"\s*[-|,].*$", "", sc["name"]).strip()[:60]
            new_item = {
                "id": key,
                "cat": cat,
                "brand": lc["brand"],
                "titleAr": short_en,
                "model": key.upper().replace("-", " "),
                "titleEn": short_en,
                "specs": f"{'Smartphone' if cat == 'phone' else 'Laptop'} · Auto-matched",
                "img": img,
                "fallback": "📱" if cat == "phone" else "💻",
                "lulu": {"price": lc["price"], "was": None, "url": lc["url"]},
                "sharaf": {"price": sc["price"], "was": None, "url": sc["url"]},
            }
            new_items.append(new_item)
            existing_keys.add(key)
            print(f"DISCOVERED {key} lulu={lc['price']:.3f} sharaf={sc['price']:.3f}")
            if len(new_items) >= MAX_NEW_PER_RUN:
                break

    return new_items


def main() -> int:
    print(f"ENGINE {'curl_cffi' if HAS_CFFI else 'urllib'}")
    if not DATA_FILE.exists():
        print(f"MISSING {DATA_FILE}")
        return 1

    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    items = payload.get("items", [])

    updated = 0
    same = 0
    skipped = 0
    blocked_by_store = {"lulu": 0, "sharaf": 0}

    # Part A: update existing direct product URLs (per-store block limit)
    for item in items:
        item_id = item.get("id", "unknown")
        for store_key in ("lulu", "sharaf"):
            slot = item.get(store_key) or {}
            url = slot.get("url", "")
            old_price = float(slot.get("price") or 0)

            if not is_product_url(url):
                skipped += 1
                continue

            if blocked_by_store[store_key] >= MAX_BLOCKED_PER_STORE:
                skipped += 1
                continue

            html = fetch_html(url)
            time.sleep(1.0)
            if not html:
                blocked_by_store[store_key] += 1
                continue

            new_price, new_was = extract_bhd_price(html)
            if new_price is None or not sane_price(new_price, old_price):
                print(f"SKIP_BAD {item_id} [{store_key}] old={old_price:.3f} got={new_price}")
                skipped += 1
                continue

            if abs(new_price - old_price) >= 0.05:
                print(f"UPDATED {item_id} [{store_key}] {old_price:.3f} -> {new_price:.3f}")
                slot["price"] = new_price
                if new_was and new_was > new_price:
                    slot["was"] = new_was
                elif old_price > new_price and not slot.get("was"):
                    slot["was"] = old_price
                updated += 1
            else:
                print(f"SAME {item_id} [{store_key}] {old_price:.3f}")
                same += 1

    # Part B: gentle auto-discovery for new matched devices
    discovered_items = discover_new_items(items)
    discovered = len(discovered_items)
    if discovered_items:
        items.extend(discovered_items)
        payload["items"] = items

    if updated > 0 or same > 0 or discovered > 0:
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")
        payload["updatedAt"] = today
        DATA_FILE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    blocked_total = blocked_by_store["lulu"] + blocked_by_store["sharaf"]
    print(
        f"SUMMARY engine={'curl_cffi' if HAS_CFFI else 'urllib'} "
        f"updated={updated} same={same} discovered={discovered} "
        f"skipped={skipped} blocked_lulu={blocked_by_store['lulu']} "
        f"blocked_sharaf={blocked_by_store['sharaf']} blocked={blocked_total} "
        f"total={len(items)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
