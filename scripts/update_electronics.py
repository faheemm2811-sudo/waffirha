#!/usr/bin/env python3
"""Daily safe price updater + Bahrain multi-store probe for Waffirha Electronics (v3.2).

1) Uses curl_cffi (Chrome TLS fingerprint) when installed, with graceful urllib fallback.
2) Keeps LuLu BH direct product URLs updating safely (0.30x - 2.50x sanity bounds).
3) Probes verified Bahrain electronics storefronts:
   - eXtra BH (mobiles & laptops exact category pages)
   - Ansar Gallery BH (electronics)
   - Ishop BH (mobiles)
   - Bin Hindi / Samsung BH (bheshop.com)
4) Prints structured PROBE lines (http, len, bhd, ld, cf, next, links) so we can
   wire LuLu + eXtra (+ any other open store) into full daily auto-sync.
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

PROBE_URLS = (
    ("extra_mobiles", "https://www.extra.com/en-bh/mobiles-tablets/mobiles/c/2-212"),
    ("extra_laptops", "https://www.extra.com/en-bh/computer/laptops/c/3-303"),
    ("ansar_elec", "https://www.ansargallery.bh/en/electronics"),
    ("ishop_mobiles", "https://ishopbahrain.com/shop/categories/mobiles/"),
    ("bheshop_home", "https://www.bheshop.com/"),
)

MAX_BLOCKED_PER_STORE = 4


def is_product_url(url: str) -> bool:
    if not url or not url.startswith("http"):
        return False
    return not any(marker in url for marker in GENERIC_MARKERS)


def fetch_raw(url: str, timeout: int = 25) -> tuple[int, str, str]:
    if HAS_CFFI and cffi_requests is not None:
        try:
            resp = cffi_requests.get(
                url,
                headers=HEADERS,
                impersonate="chrome",
                timeout=timeout,
                allow_redirects=True,
            )
            return resp.status_code, (resp.text or ""), f"len={len(resp.text or '')}"
        except Exception as exc:
            return 0, "", f"cffi_err={exc}"

    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            return resp.status, raw, f"len={len(raw)}"
    except urllib.error.HTTPError as exc:
        return exc.code, "", f"http_err={exc.code}"
    except Exception as exc:
        return 0, "", f"err={exc}"


def fetch_html(url: str, timeout: int = 25) -> str | None:
    code, text, note = fetch_raw(url, timeout=timeout)
    if code == 200 and text:
        return text
    print(f"BLOCKED {url} -> HTTP {code} ({note})")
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


def count_jsonld_products(html: str) -> int:
    total = 0
    for data in _iter_jsonld_blocks(html):
        for node in _walk_jsonld(data):
            if str(node.get("@type", "")).lower() == "product":
                total += 1
    return total


def run_probes() -> None:
    print("PROBE_START")
    for label, url in PROBE_URLS:
        code, text, note = fetch_raw(url, timeout=25)
        bhd_hits = len(re.findall(r"\bBHD\b", text, flags=re.IGNORECASE)) if text else 0
        ld_hits = len(re.findall(r"application/ld\+json", text, flags=re.IGNORECASE)) if text else 0
        ld_prods = count_jsonld_products(text) if text else 0
        p_links = len(re.findall(r"/p/\d+", text)) if text else 0
        next_data = 1 if (text and "__NEXT_DATA__" in text) else 0
        cf_flag = 1 if (text and ("cf-challenge" in text.lower() or "just a moment" in text.lower())) else 0
        iphone_hits = len(re.findall(r"iphone\s*1[5678]", text, flags=re.IGNORECASE)) if text else 0
        print(
            f"PROBE {label} http={code} {note} "
            f"bhd={bhd_hits} ld={ld_hits} ld_prod={ld_prods} "
            f"p_links={p_links} iphone={iphone_hits} next={next_data} cf={cf_flag}"
        )
        time.sleep(1.0)
    print("PROBE_END")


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
    blocked_by_store = {"lulu": 0}

    # Part A: update existing LuLu direct product URLs (keep Sharaf DG untouched)
    for item in items:
        item_id = item.get("id", "unknown")
        slot = item.get("lulu") or {}
        url = slot.get("url", "")
        old_price = float(slot.get("price") or 0)

        if not is_product_url(url):
            skipped += 1
            continue

        if blocked_by_store["lulu"] >= MAX_BLOCKED_PER_STORE:
            skipped += 1
            continue

        html = fetch_html(url)
        time.sleep(1.0)
        if not html:
            blocked_by_store["lulu"] += 1
            continue

        new_price, new_was = extract_bhd_price(html)
        if new_price is None or not sane_price(new_price, old_price):
            print(f"SKIP_BAD {item_id} [lulu] old={old_price:.3f} got={new_price}")
            skipped += 1
            continue

        if abs(new_price - old_price) >= 0.05:
            print(f"UPDATED {item_id} [lulu] {old_price:.3f} -> {new_price:.3f}")
            slot["price"] = new_price
            if new_was and new_was > new_price:
                slot["was"] = new_was
            elif old_price > new_price and not slot.get("was"):
                slot["was"] = old_price
            updated += 1
        else:
            print(f"SAME {item_id} [lulu] {old_price:.3f}")
            same += 1

    if updated > 0 or same > 0:
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")
        payload["updatedAt"] = today
        DATA_FILE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    # Part B: probe Bahrain electronics stores (eXtra, Ansar, Ishop, Bin Hindi)
    run_probes()

    print(
        f"SUMMARY engine={'curl_cffi' if HAS_CFFI else 'urllib'} "
        f"updated={updated} same={same} skipped={skipped} "
        f"blocked_lulu={blocked_by_store['lulu']} total={len(items)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
