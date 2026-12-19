#!/usr/bin/env python3
"""Daily multi-store safe price updater for Waffirha Electronics Bahrain (v4).

Updates all verified OPEN Bahrain electronics stores automatically via curl_cffi
(with graceful urllib fallback):
- lulu     (LuLu Hypermarket Bahrain)
- extra    (eXtra Bahrain)
- binhindi (Bin Hindi Informatics / Official Samsung Bahrain)
- ansar    (Ansar Gallery Bahrain)

Keeps existing sharaf (Sharaf DG Bahrain) prices safely untouched because
bahrain.sharafdg.com serves a Cloudflare challenge (HTTP 403, cf=1) to GitHub
Actions IPs.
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

ACTIVE_STORES = ("lulu", "extra", "binhindi", "ansar")
MAX_BLOCKED_PER_STORE = 4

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
    "/en/electronics",
)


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
            return resp.read().decode("utf-8", errors="ignore")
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
    # 1) JSON-LD Offer / AggregateOffer
    for data in _iter_jsonld_blocks(html):
        for node in _walk_jsonld(data):
            if str(node.get("@type", "")).lower() in ("offer", "aggregateoffer"):
                price = _to_float(node.get("price") or node.get("lowPrice"))
                if price:
                    was = _to_float(node.get("highPrice"))
                    return price, was

    # 2) Meta / embedded JSON price fields
    meta_patterns = [
        r'<meta[^>]+property=["\']product:price:amount["\'][^>]+content=["\']([\d.,]+)["\']',
        r'<meta[^>]+content=["\']([\d.,]+)["\'][^>]+property=["\']product:price:amount["\']',
        r'"sale_price"\s*:\s*["\']?([\d.]+)',
        r'"final_price"\s*:\s*["\']?([\d.]+)',
        r'"offerPrice"\s*:\s*["\']?([\d.]+)',
    ]
    for pat in meta_patterns:
        m = re.search(pat, html, flags=re.IGNORECASE)
        if m:
            p = _to_float(m.group(1))
            if p:
                return p, None

    # 3) Explicit BHD / د.ب text fallback (skip tiny warranty numbers < 10)
    for pat in (
        r"\bBHD\s*([\d,]+\.\d{2,3})\b",
        r"([\d,]+\.\d{3})\s*BHD\b",
        r"([\d,]+\.\d{3})\s*د\.ب",
    ):
        m = re.search(pat, html, flags=re.IGNORECASE)
        if m:
            p = _to_float(m.group(1))
            if p and p >= 10.0:
                return p, None

    return None, None


def sane_price(new_price: float, old_price: float) -> bool:
    if old_price <= 0:
        return 10.0 <= new_price <= 2000.0
    return (old_price * 0.30) <= new_price <= (old_price * 2.50)


def main() -> int:
    engine = "curl_cffi" if HAS_CFFI else "urllib"
    print(f"ENGINE {engine}")
    if not DATA_FILE.exists():
        print(f"MISSING {DATA_FILE}")
        return 1

    payload = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    items = payload.get("items", [])

    updated = 0
    same = 0
    skipped = 0
    blocked_by_store = {k: 0 for k in ACTIVE_STORES}

    for item in items:
        item_id = item.get("id", "unknown")
        for store_key in ACTIVE_STORES:
            slot = item.get(store_key)
            if not isinstance(slot, dict):
                continue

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

    if updated > 0 or same > 0:
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")
        payload["updatedAt"] = today
        DATA_FILE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(
        f"SUMMARY engine={engine} updated={updated} same={same} "
        f"skipped={skipped} blocked={blocked_by_store} total={len(items)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
