#!/usr/bin/env python3
"""Daily multi-store safe price updater for Waffirha Electronics Bahrain (v5.1).

1) Updates all verified OPEN Bahrain electronics stores automatically via curl_cffi
   (with graceful urllib fallback):
   - lulu (LuLu Hypermarket Bahrain)
   - extra (eXtra Bahrain)
   - binhindi (Bin Hindi Informatics / Official Samsung Bahrain)
   - ansar (Ansar Gallery Bahrain)

2) Optionally updates sharaf (Sharaf DG Bahrain) via Google-indexed search results
   from HasData Google SERP Light API (5 credits/call, 1,000 free credits/month)
   when the HASDATA_API_KEY secret is configured in GitHub Secrets.
   By default, rotates through up to 5 Sharaf DG devices per day (~750 credits/month),
   keeping 250 free credits of monthly headroom.

v5.1 fix:
- Scans ALL matching bahrain.sharafdg.com search results and picks the lowest valid
  in-range price (catching promo prices even when one snippet only shows MSRP).
- Skips any candidate price matching the device's existing crossed-out `was` price
  (MSRP) so a partial Google snippet never overwrites an active sale price.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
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

HASDATA_ENDPOINT = "https://api.hasdata.com/scrape/google-light/serp"
SHARAF_DEFAULT_BATCH = 5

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

INSTALLMENT_WORDS = ("/mo", "per month", "monthly", "installment", "emi", "month")

SHARAF_QUERIES = {
    "samsung-s26-ultra-256": "Samsung Galaxy S26 Ultra 256GB Bahrain Sharaf DG",
    "apple-airpods-pro-3": "Apple AirPods Pro 3 Bahrain Sharaf DG",
    "samsung-tab-a11-plus-128-5g": "Samsung Galaxy Tab A11+ 5G 128GB Bahrain Sharaf DG",
    "ipad-11-a16-128-wifi": "iPad 11-inch A16 128GB Wi-Fi Bahrain Sharaf DG",
    "ps5-slim-disc-1tb": "PlayStation 5 Slim Disc 1TB Bahrain Sharaf DG",
    "samsung-watch-7-44-lte": "Samsung Galaxy Watch 7 44mm LTE Bahrain Sharaf DG",
    "samsung-s25-ultra-256": 'site:bahrain.sharafdg.com "S25 Ultra" 256GB BHD',
    "samsung-a56-256": 'site:bahrain.sharafdg.com "Galaxy A56" 256GB BHD',
    "samsung-s25-fe-256": 'site:bahrain.sharafdg.com "S25 FE" 256GB BHD',
    "iphone-17-256": 'site:bahrain.sharafdg.com "iPhone 17" 256GB BHD',
    "iphone-17-pro-max-256": 'site:bahrain.sharafdg.com "iPhone 17 Pro Max" 256GB BHD',
    "iphone-16-128": 'site:bahrain.sharafdg.com "iPhone 16" 128GB BHD',
    "airpods-4-anc": 'site:bahrain.sharafdg.com "AirPods 4" ANC BHD',
    "airpods-pro-3": 'site:bahrain.sharafdg.com "AirPods Pro 3" BHD',
    "ipad-11-a16-256": 'site:bahrain.sharafdg.com "iPad" A16 256GB BHD',
    "hp-15-fc0065ne": 'site:bahrain.sharafdg.com "15-fc0065ne" BHD',
    "hp-ai-15-fd2038ne": 'site:bahrain.sharafdg.com "15-fd2038ne" BHD',
    "hp-15-fc0070ne": 'site:bahrain.sharafdg.com "15-fc0070ne" BHD',
    "asus-go-15": 'site:bahrain.sharafdg.com "E1504TA" OR "Vivobook Go 15" N150 BHD',
    "lenovo-slim3-15abr8": 'site:bahrain.sharafdg.com "82XM0188AX" OR "IdeaPad Slim 3" 5825U BHD',
    "iphone-17-pro-256": 'site:bahrain.sharafdg.com "iPhone 17 Pro" 256GB BHD',
    "iphone-15-128": 'site:bahrain.sharafdg.com "iPhone 15" 128GB BHD',
    "ps5-slim-digital-825": 'site:bahrain.sharafdg.com "PlayStation 5 Slim" 825GB BHD',
    "apple-watch-s11-46": 'site:bahrain.sharafdg.com "Apple Watch Series 11" 46mm BHD',
    "apple-watch-ultra-3-49": 'site:bahrain.sharafdg.com "Apple Watch Ultra 3" 49mm BHD',
    "apple-watch-se3-44": 'site:bahrain.sharafdg.com "Apple Watch SE 3" 44mm BHD',
    "samsung-s25-256": 'site:bahrain.sharafdg.com "Galaxy S25" 256GB -Ultra -FE BHD',
    "samsung-a56-128": 'site:bahrain.sharafdg.com "Galaxy A56" 128GB BHD',
    "iphone-16-plus-128": 'site:bahrain.sharafdg.com "iPhone 16 Plus" 128GB BHD',
    "samsung-a36-256": 'site:bahrain.sharafdg.com "Galaxy A36" 256GB BHD',
    "samsung-s24-ultra-256": 'site:bahrain.sharafdg.com "S24 Ultra" 256GB BHD',
    "iphone-16-pro-max-256": 'site:bahrain.sharafdg.com "iPhone 16 Pro Max" 256GB BHD',
}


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
        r'"offerPrice"\s*:\s*["\']?([\d.]+)',
    ]
    for pat in meta_patterns:
        m = re.search(pat, html, flags=re.IGNORECASE)
        if m:
            p = _to_float(m.group(1))
            if p:
                return p, None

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


def sharaf_sane_price(new_price: float, old_price: float) -> bool:
    if old_price <= 0:
        return 15.0 <= new_price <= 1500.0
    return (old_price * 0.78) <= new_price <= (old_price * 1.45)


def extract_prices_from_text(text: str, old_price: float) -> list[float]:
    if not text:
        return []
    patterns = (
        r"\b(?:BHD|BD)\s*([\d,]+\.\d{2,3})\b",
        r"\b([\d,]+\.\d{2,3})\s*(?:BHD|BD)\b",
        r"([\d,]+\.\d{2,3})\s*د\.ب",
    )
    candidates: list[float] = []
    for pat in patterns:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            after = text[m.end(): m.end() + 18].lower()
            if any(w in after for w in INSTALLMENT_WORDS):
                continue
            p = _to_float(m.group(1))
            if p and sharaf_sane_price(p, old_price):
                candidates.append(p)
    return candidates


def query_hasdata_serp(api_key: str, query: str, timeout: int = 35) -> dict | None:
    params = urllib.parse.urlencode(
        {
            "q": query,
            "gl": "bh",
            "hl": "en",
            "num": 5,
        }
    )
    url = f"{HASDATA_ENDPOINT}?{params}"
    req = urllib.request.Request(
        url,
        headers={
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
            data = json.loads(raw)
            return data if isinstance(data, dict) else None
    except urllib.error.HTTPError as exc:
        print(f"HASDATA_HTTP {exc.code} for query={query}")
        return None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"HASDATA_ERR {exc} for query={query}")
        return None


def pick_sharaf_result(
    data: dict, old_price: float, old_was: float = 0.0
) -> tuple[float | None, str | None]:
    results = data.get("organicResults") or []
    if not isinstance(results, list):
        return None, None

    best_product_url: str | None = None
    all_candidates: list[float] = []

    for res in results:
        if not isinstance(res, dict):
            continue
        link = str(res.get("link") or "")
        if "bahrain.sharafdg.com" not in link:
            continue

        if "/product/" in link and not best_product_url:
            best_product_url = link

        chunks = [
            str(res.get("title") or ""),
            str(res.get("snippet") or ""),
        ]
        rich = res.get("richSnippet")
        if rich:
            chunks.append(json.dumps(rich, ensure_ascii=False))
        exts = res.get("extensions")
        if exts:
            chunks.append(" ".join(str(e) for e in exts))
        if res.get("price"):
            p = _to_float(res.get("price"))
            if p and sharaf_sane_price(p, old_price):
                all_candidates.append(p)

        combined = " | ".join(chunks)
        all_candidates.extend(extract_prices_from_text(combined, old_price))

    if not all_candidates:
        return None, best_product_url

    # Prefer the lowest valid in-range price (active sale price beats crossed-out MSRP)
    chosen = min(all_candidates)

    # Guard: never replace a lower sale price with the stored crossed-out `was` (MSRP)
    if old_was > old_price and abs(chosen - old_was) <= 0.10:
        return None, best_product_url

    return chosen, best_product_url


def run_sharaf_hasdata(items: list[dict]) -> tuple[int, int, int, int]:
    api_key = (os.environ.get("HASDATA_API_KEY") or "").strip()
    if not api_key:
        print("SHARAF_DISABLED (no HASDATA_API_KEY secret)")
        return 0, 0, 0, 0

    sharaf_items = [
        it for it in items if isinstance(it.get("sharaf"), dict) and it.get("id")
    ]
    if not sharaf_items:
        return 0, 0, 0, 0

    force_all = os.environ.get("SHARAF_FORCE_ALL", "").strip() == "1"
    try:
        batch_size = int(os.environ.get("SHARAF_BATCH_SIZE", str(SHARAF_DEFAULT_BATCH)))
    except ValueError:
        batch_size = SHARAF_DEFAULT_BATCH
    batch_size = max(1, min(batch_size, len(sharaf_items)))

    if force_all:
        selected = sharaf_items
    else:
        day_num = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).timetuple().tm_yday
        start = (day_num * batch_size) % len(sharaf_items)
        selected = [
            sharaf_items[(start + i) % len(sharaf_items)] for i in range(batch_size)
        ]

    today_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")
    print(
        f"SHARAF_HASDATA checking {len(selected)}/{len(sharaf_items)} devices"
        + (" (force_all)" if force_all else " (rotating batch)")
    )

    updated = 0
    same = 0
    skipped = 0
    errors = 0

    for item in selected:
        item_id = item["id"]
        slot = item["sharaf"]
        old_price = float(slot.get("price") or 0)
        old_was = float(slot.get("was") or 0)
        query = SHARAF_QUERIES.get(
            item_id,
            f'site:bahrain.sharafdg.com "{item.get("titleEn", item_id)}" BHD',
        )

        data = query_hasdata_serp(api_key, query)
        time.sleep(1.2)
        if not data:
            errors += 1
            if errors >= 2:
                print("SHARAF_ABORT (too many API errors, stopping to save credits)")
                break
            continue

        meta_status = str((data.get("requestMetadata") or {}).get("status", "")).lower()
        if meta_status and meta_status != "ok":
            print(f"SHARAF_META_FAIL {item_id} status={meta_status}")
            errors += 1
            continue

        new_price, found_url = pick_sharaf_result(data, old_price, old_was)
        if found_url and "/product/" in found_url and not is_product_url(slot.get("url", "")):
            print(f"SHARAF_URL_UPGRADE {item_id} -> {found_url}")
            slot["url"] = found_url

        if new_price is None:
            print(f"SHARAF_SKIP_OR_MSRP {item_id} old={old_price:.3f} was={old_was:.3f}")
            skipped += 1
            continue

        other_prices = [
            float(v.get("price") or 0)
            for k, v in item.items()
            if k != "sharaf" and isinstance(v, dict)
            and float(v.get("price") or 0) > 0
            and not v.get("outOfStock")
        ]
        if other_prices:
            peer_min = min(other_prices)
            peer_max = max(other_prices)
            if new_price < peer_min * 0.78 or new_price > peer_max * 1.45:
                print(
                    f"SHARAF_CROSS_STORE_REJECT {item_id} "
                    f"candidate={new_price:.3f} peers=[{peer_min:.3f}..{peer_max:.3f}]"
                )
                skipped += 1
                continue

        if abs(new_price - old_price) >= 0.05:
            print(f"UPDATED {item_id} [sharaf] {old_price:.3f} -> {new_price:.3f}")
            slot["price"] = new_price
            if old_price > new_price and not slot.get("was"):
                slot["was"] = old_price
            slot["updatedAt"] = today_str
            updated += 1
        else:
            print(f"SAME {item_id} [sharaf] {old_price:.3f}")
            slot["updatedAt"] = today_str
            same += 1

    return updated, same, skipped, errors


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

    today_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")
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
                slot["updatedAt"] = today_str
                updated += 1
            else:
                print(f"SAME {item_id} [{store_key}] {old_price:.3f}")
                slot["updatedAt"] = today_str
                same += 1

    s_upd, s_same, s_skip, s_err = run_sharaf_hasdata(items)

    if updated > 0 or same > 0 or s_upd > 0 or s_same > 0:
        today = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")
        payload["updatedAt"] = today
        DATA_FILE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    print(
        f"SUMMARY engine={engine} updated={updated} same={same} "
        f"skipped={skipped} blocked={blocked_by_store} "
        f"sharaf={{'updated': {s_upd}, 'same': {s_same}, 'skipped': {s_skip}, 'errors': {s_err}}} "
        f"total={len(items)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())


# JARIR_AUTO_HOOK_V101: auto-refresh Jarir Bookstore Bahrain daily
if __name__ == "__main__":
    try:
        import subprocess as _sp_j, sys as _sys_j
        _sp_j.run([_sys_j.executable, "scripts/update_jarir.py"], check=False)
    except Exception as _e_j:
        print(f"JARIR_HOOK_WARN: {_e_j}")
