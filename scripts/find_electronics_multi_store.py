#!/usr/bin/env python3
"""Multi-store electronics price-gap finder & live verifier (Waffirha Bahrain).

Uses the exact working transport pattern from update_electronics.py and update_jarir.py:
- Auto-installs curl_cffi inside Python (_ensure_curl_cffi) so it works even without
  a separate pip step in GitHub Actions YAML.
- Reads verified direct product URLs from electronics.json (never guesses broken
  search URLs) and refreshes live prices for lulu, extra, jarir, binhindi, ansar.
- Filters & ranks devices available in >= MIN_STORES (default 3) with a real
  price spread >= MIN_DIFF_BHD (default 5.0 BHD).
- Also scans verified eXtra category pages (from check_electronics_stock.py + home)
  to list brand-new candidate models for review.
- Writes ONLY to electronics_new_candidates.json (never mutates electronics.json).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Dict, List, Optional, Tuple

DATA_PATH = "electronics.json"
OUT_PATH = "electronics_new_candidates.json"

MIN_STORES = int(os.environ.get("MIN_STORES", "3"))
MIN_DIFF_BHD = float(os.environ.get("MIN_DIFF_BHD", "5.0"))
CHECK_LIVE = os.environ.get("CHECK_LIVE", "1").strip() == "1"
MAX_LIVE_PER_RUN = int(os.environ.get("MAX_LIVE_PER_RUN", "60"))

OPEN_STORES = ("lulu", "extra", "jarir", "binhindi", "ansar")
ALL_STORES = ("lulu", "extra", "sharaf", "jarir", "binhindi", "ansar")

EXTRA_CATEGORIES = [
    ("phone", "https://www.extra.com/en-bh/mobiles-tablets/mobiles/c/2-201"),
    ("tablet", "https://www.extra.com/en-bh/mobiles-tablets/tablets/c/2-202"),
    ("laptop", "https://www.extra.com/en-bh/computer/laptops/c/3-301"),
    ("home", "https://www.extra.com/en-bh/small-appliances/food-beverage-appliances/fryers/c/5-502-7"),
    ("home", "https://www.extra.com/en-bh/electronics/television/c/1-109"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-BH,en;q=0.9,ar;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _ensure_curl_cffi():
    try:
        from curl_cffi import requests as c_requests
        return c_requests
    except ImportError:
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--quiet", "curl_cffi"]
            )
            from curl_cffi import requests as c_requests
            return c_requests
        except Exception as e:
            print(f"CFFI_UNAVAILABLE: {e}")
            return None


def fetch_html(url: str, c_requests=None, timeout: int = 18) -> Tuple[Optional[str], str]:
    if not url or not url.startswith("http"):
        return None, "BAD_URL"
    if c_requests is not None:
        try:
            r = c_requests.get(url, headers=HEADERS, impersonate="chrome", timeout=timeout, allow_redirects=True)
            if r.status_code == 200 and r.text:
                return r.text, "HTTP_200"
            return None, f"HTTP_{r.status_code}"
        except Exception as e:
            return None, f"CFFI_{type(e).__name__}"
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace"), f"HTTP_{r.status}"
    except urllib.error.HTTPError as e:
        return None, f"HTTP_{e.code}"
    except Exception as e:
        return None, f"ERR_{type(e).__name__}"


def _to_float(val) -> Optional[float]:
    try:
        cleaned = re.sub(r"[^\d.]", "", str(val))
        if not cleaned:
            return None
        num = float(cleaned)
        return round(num, 3) if 5.0 <= num <= 5000.0 else None
    except ValueError:
        return None


def _walk_ld(obj):
    if isinstance(obj, list):
        for x in obj:
            yield from _walk_ld(x)
    elif isinstance(obj, dict):
        yield obj
        for v in obj.values():
            if isinstance(v, (dict, list)):
                yield from _walk_ld(v)


def extract_live_price(html_text: str) -> Optional[float]:
    """Read ONLY the primary Product JSON-LD offer (ignoring related/recommended items)."""
    for block in re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html_text,
        re.S | re.I,
    ):
        try:
            data = json.loads(block.strip())
        except Exception:
            continue
        for node in _walk_ld(data):
            ntype = str(node.get("@type", "")).lower()
            if "product" not in ntype:
                continue
            name = str(node.get("name") or "").lower()
            if "renewed" in name or "مجدد" in name:
                continue
            offers = node.get("offers")
            if isinstance(offers, dict):
                off_list = [offers]
            elif isinstance(offers, list):
                off_list = [o for o in offers if isinstance(o, dict)]
            else:
                continue
            for off in off_list:
                otype = str(off.get("@type", "")).lower()
                raw_p = off.get("lowPrice") if otype == "aggregateoffer" else (off.get("price") or off.get("lowPrice"))
                p = _to_float(raw_p)
                if p:
                    return p

    # Fallback: product-level meta tags only (never sweep unrelated page offers)
    for pat in (
        r'<meta[^>]+property=["\']product:price:amount["\'][^>]+content=["\']([\d.,]+)["\']',
        r'"final_price"\s*:\s*["\']?([\d.]+)',
    ):
        m = re.search(pat, html_text, re.I)
        if m:
            p = _to_float(m.group(1))
            if p:
                return p
    return None


def accept_refreshed_price(new_price: Optional[float], old_price: float, old_was: float) -> bool:
    """Reject crossed-out MSRP (was) prices and extreme out-of-band jumps."""
    if not new_price:
        return False
    if old_was > old_price and abs(new_price - old_was) <= 0.15:
        return False
    if old_price > 0:
        if new_price < old_price * 0.55 or new_price > old_price * 1.40:
            return False
    return True


def compute_qualified(items: List[Dict], min_stores: int, min_diff_bhd: float) -> List[Dict]:
    qualified: List[Dict] = []
    for it in items:
        offers: Dict[str, Dict] = {}
        for sk in ALL_STORES:
            slot = it.get(sk)
            if not isinstance(slot, dict):
                continue
            price = _to_float(slot.get("price"))
            if not price:
                continue
            offers[sk] = {
                "price": price,
                "url": slot.get("url") or "",
                "outOfStock": bool(slot.get("outOfStock", False)),
            }
        if len(offers) < min_stores:
            continue
        prices = [v["price"] for v in offers.values()]
        low, high = min(prices), max(prices)
        diff = round(high - low, 3)
        if diff < min_diff_bhd:
            continue
        cheapest = min(offers, key=lambda k: offers[k]["price"])
        qualified.append({
            "id": it.get("id"),
            "cat": it.get("cat"),
            "titleAr": it.get("titleAr") or "",
            "titleEn": it.get("titleEn") or "",
            "storeCount": len(offers),
            "minPrice": low,
            "maxPrice": high,
            "priceDiffBHD": diff,
            "cheapestStore": cheapest,
            "offers": offers,
        })
    qualified.sort(key=lambda x: (-x["storeCount"], -x["priceDiffBHD"]))
    return qualified


def discover_extra_new_items(existing_titles: set, c_requests=None) -> Tuple[List[Dict], Dict[str, str]]:
    found: List[Dict] = []
    seen = set(t.lower()[:22] for t in existing_titles if t)
    statuses: Dict[str, str] = {}
    for cat, url in EXTRA_CATEGORIES:
        body, st = fetch_html(url, c_requests=c_requests, timeout=18)
        statuses[cat + ":" + url.split("/")[-1]] = st
        if not body:
            continue
        for m in re.finditer(r'href="(/en-bh/[^"]*?/p/\d+)"[^>]*>\s*([^<]{10,120})<', body):
            path, title = m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()
            key = title.lower()[:22]
            if key in seen:
                continue
            seen.add(key)
            found.append({
                "cat": cat,
                "title": title,
                "store": "extra",
                "url": "https://www.extra.com" + path,
            })
            if len(found) >= 20:
                return found, statuses
        time.sleep(0.8)
    return found, statuses


def main() -> int:
    c_requests = _ensure_curl_cffi()
    engine = "curl_cffi" if c_requests is not None else "urllib"
    print(f"ENGINE={engine} MIN_STORES={MIN_STORES} MIN_DIFF_BHD={MIN_DIFF_BHD:.3f}")

    if not os.path.exists(DATA_PATH):
        print(f"MISSING {DATA_PATH}")
        return 1

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", [])

    # Refresh live prices on multi-store devices first (3+ stores) to confirm real gaps
    checked = 0
    refreshed = 0
    diag: Dict[str, Dict[str, int]] = {s: {} for s in OPEN_STORES}
    if CHECK_LIVE:
        for it in items:
            active_keys = [
                k for k in ALL_STORES
                if isinstance(it.get(k), dict) and _to_float(it[k].get("price"))
            ]
            if len(active_keys) < MIN_STORES:
                continue
            for sk in OPEN_STORES:
                if checked >= MAX_LIVE_PER_RUN:
                    break
                slot = it.get(sk)
                if not isinstance(slot, dict) or not slot.get("url"):
                    continue
                body, st = fetch_html(slot["url"], c_requests=c_requests, timeout=18)
                diag[sk][st] = diag[sk].get(st, 0) + 1
                checked += 1
                if body:
                    p = extract_live_price(body)
                    old_p = _to_float(slot.get("price")) or 0.0
                    old_was = _to_float(slot.get("was")) or 0.0
                    if accept_refreshed_price(p, old_p, old_was):
                        slot["price"] = p
                        refreshed += 1
                time.sleep(0.7)

    qualified = compute_qualified(items, MIN_STORES, MIN_DIFF_BHD)
    existing_titles = {str(it.get("titleEn") or "") for it in items}
    new_extra, cat_diag = discover_extra_new_items(existing_titles, c_requests=c_requests)

    payload = {
        "updatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "engine": engine,
        "filters": {"minStores": MIN_STORES, "minDiffBHD": MIN_DIFF_BHD},
        "count": len(qualified),
        "qualifiedDeals": qualified,
        "newExtraCandidatesCount": len(new_extra),
        "candidates": new_extra,
        "liveDiagnostics": {"checked": checked, "refreshed": refreshed, "stores": diag, "categories": cat_diag},
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"DONE | qualified_deals={len(qualified)} new_extra_candidates={len(new_extra)} "
        f"live_checked={checked} live_refreshed={refreshed} diag={json.dumps(diag)}"
    )
    for q in qualified[:8]:
        print(
            f"  [DEAL] {q['id']} | stores={q['storeCount']} "
            f"low={q['minPrice']:.3f} ({q['cheapestStore']}) high={q['maxPrice']:.3f} diff={q['priceDiffBHD']:.3f} BHD"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
