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
ALL_STORES = ("lulu", "extra", "sharaf", "jarir", "binhindi", "ansar", "imachines", "sonyworld")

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



IMACHINES_URL = "https://imachines.bh/iphone"
IMACHINES_URLS = [
    "https://imachines.bh/iphone",
    "https://imachines.bh/collections/iphone",
    "https://imachines.bh/ipad",
    "https://imachines.bh/buy/ipad-pro",
    "https://imachines.bh/buy/macbook-air",
]
IMACHINES_ACCESSORY_WORDS = (
    "case", "cover", "strap", "band", "cable", "charger", "adapter", "protector",
    "tempered", "glass", "sleeve", "bag", "stand", "mount", "hub", "dock", "skin",
    "pouch", "film", "lens", "tip", "nib", "loop", "keyboard", "mouse", "trackpad",
    "folio", "magic keyboard", "wallet", "airtag", "keychain", "applecare",
)


def parse_imachines_html(html_text: str, source_url: str = IMACHINES_URL) -> List[Dict]:
    """Extract Apple device offers (title, price BHD, url) from iMachines lineup/buy pages."""
    found: List[Dict] = []
    seen_keys = set()

    # Pass 1: anchor links pointing to /products/<handle> or /buy/<handle>
    for m in re.finditer(
        r'<a[^>]+href=["\']([^"\']*?/(?:products|buy)/[^"\'#?]+)[^"\']*["\'][^>]*>(.*?)</a>',
        html_text,
        re.S | re.I,
    ):
        href = m.group(1).strip()
        if href.startswith("/"):
            href = "https://imachines.bh" + href
        inner = m.group(2)
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner)).strip()
        if len(title) < 6:
            alt_m = re.search(r'alt=["\']([^"\']{6,140})["\']', inner, re.I)
            if alt_m:
                title = alt_m.group(1).strip()
        if len(title) < 6 or len(title) > 140:
            continue
        tl = title.lower()
        if not any(b in tl for b in ("iphone", "ipad", "macbook", "airpods", "watch")):
            continue
        if any(w in tl for w in IMACHINES_ACCESSORY_WORDS):
            continue
        window = re.sub(r"<[^>]+>", " ", html_text[m.end(): m.end() + 1400])
        pm = re.search(r"(?:BHD|BD)\s*([\d,]+\.\d{2,3})|([\d,]+\.\d{2,3})\s*(?:BHD|BD)\b", window, re.I)
        if not pm:
            continue
        price = _to_float(pm.group(1) or pm.group(2))
        if not price or price < 25.0:
            continue
        key = (tl[:50], price)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        found.append({"title": title, "price": price, "url": href})

    # Pass 2: embedded JSON objects with title/name + price/amount
    for jm in re.finditer(
        r'"(?:title|name)"\s*:\s*"([^"]{6,120}(?:iPhone|iPad|MacBook|AirPods|Watch)[^"]{0,80})"[^{}]{0,350}"(?:price|amount|sale_price|final_price)"\s*:\s*["\']?(\d+(?:\.\d{1,3})?)',
        html_text,
        re.I | re.S,
    ):
        title = jm.group(1).strip()
        tl = title.lower()
        if any(w in tl for w in IMACHINES_ACCESSORY_WORDS):
            continue
        price = _to_float(jm.group(2))
        if not price or price < 25.0:
            continue
        key = (tl[:50], price)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        found.append({"title": title, "price": price, "url": source_url})

    # Pass 3: stripped plain-text multi-line cards (e.g. "iPhone 17 Pro ... From BHD 534.985")
    text_only = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html_text, flags=re.S | re.I)
    text_only = re.sub(r"<[^>]+>", " ", text_only)
    text_only = re.sub(r"\s+", " ", text_only)
    card_pat = re.compile(
        r"((?:iPhone|iPad|MacBook|AirPods|Apple Watch)\s+[A-Za-z0-9][A-Za-z0-9\s\-inch+/.]{1,90}?)"
        r"\s+(?:From\s+)?(?:BHD|BD)\s*([\d,]+\.\d{2,3})",
        re.I,
    )
    for cm in card_pat.finditer(text_only):
        title = re.sub(r"\s+", " ", cm.group(1)).strip(" -|:,.")
        tl = title.lower()
        if len(title) < 7 or len(title) > 100:
            continue
        if any(w in tl for w in IMACHINES_ACCESSORY_WORDS):
            continue
        price = _to_float(cm.group(2))
        if not price or price < 25.0:
            continue
        key = (tl[:50], price)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        found.append({"title": title, "price": price, "url": source_url})

    # Diagnostic sample if still empty on this page
    if not found:
        samples = re.findall(r".{0,70}(?:BHD|BD)\s*\d+\.\d{2,3}.{0,70}", text_only, re.I)[:2]
        for i, s in enumerate(samples):
            print(f"IMACHINES_SAMPLE ({source_url}) #{i+1}: {s.strip()[:180]}")

    return found


MAX_IMACHINES_DETAIL_PAGES = int(os.environ.get("MAX_IMACHINES_DETAIL_PAGES", "10"))
IMACHINES_IGNORE_PRICE_WORDS = (
    "/mo", "per month", "monthly", "installment", "emi", "trade-in", "trade in",
    "save ", "discount", "off", "deposit", "down payment", "was bhd", "was bd",
)


def _slug_to_model_name(url: str) -> str:
    slug = url.rstrip("/").split("/")[-1].split("?")[0]
    words = slug.replace("-", " ").split()
    out = []
    for w in words:
        wl = w.lower()
        if wl == "iphone":
            out.append("iPhone")
        elif wl == "ipad":
            out.append("iPad")
        elif wl == "macbook":
            out.append("MacBook")
        elif wl == "airpods":
            out.append("AirPods")
        else:
            out.append(w.upper() if re.fullmatch(r"m[2-5]|se|se3", wl) else w.capitalize())
    return " ".join(out)


def parse_imachines_detail_page(html_text: str, url: str) -> List[Dict]:
    """Extract exact capacity-specific Apple offers from an iMachines /buy/<slug> page."""
    found: List[Dict] = []
    seen = set()
    base_model = _slug_to_model_name(url)

    # Guard: skip if page URL is clearly not a device we track
    bl = base_model.lower()
    if not any(k in bl for k in ("iphone", "ipad", "macbook", "airpods", "watch")):
        return found
    if any(w in bl for w in IMACHINES_ACCESSORY_WORDS):
        return found

    def _add(title: str, price: Optional[float]):
        if not price or price < 60.0:
            return
        tl = title.lower()
        if any(w in tl for w in IMACHINES_ACCESSORY_WORDS):
            return
        sig = _apple_sig(title)
        if not sig:
            return
        key = (sig, price)
        if key in seen:
            return
        seen.add(key)
        found.append({"title": title, "price": price, "url": url})

    # Pass A: JSON-LD Product / Offer blocks with explicit capacity in name/title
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
            if "product" not in str(node.get("@type", "")).lower():
                continue
            name = str(node.get("name") or "").strip()
            if not name or "renewed" in name.lower():
                continue
            full_name = name if any(b in name.lower() for b in ("iphone", "ipad", "macbook")) else f"{base_model} {name}"
            offers = node.get("offers")
            off_list = [offers] if isinstance(offers, dict) else (offers if isinstance(offers, list) else [])
            for off in off_list:
                if not isinstance(off, dict):
                    continue
                p = _to_float(off.get("price") or off.get("lowPrice"))
                _add(full_name, p)

    # Pass B: embedded JSON variant objects containing capacity (128GB/256GB/512GB/1TB) + price
    for jm in re.finditer(
        r'"(?:title|name|label|option\d|storage|capacity)"\s*:\s*"([^"]{0,80}\b(?:128|256|512|1024)\s*GB\b[^"]{0,40}|\b1\s*TB\b[^"]{0,40})"[^{}]{0,260}"(?:price|amount|sale_price|final_price)"\s*:\s*["\']?(\d+(?:\.\d{1,3})?)',
        html_text,
        re.I | re.S,
    ):
        raw_label = re.sub(r"\s+", " ", jm.group(1)).strip()
        raw_price = _to_float(jm.group(2))
        if raw_price and raw_price > 5000:
            raw_price = None
        # Handle integer cents/fils-style price strings only if clearly in BHD range
        if not raw_price:
            try:
                v = float(jm.group(2))
                if 60000 <= v <= 1500000:
                    raw_price = round(v / 1000.0, 3)
            except ValueError:
                raw_price = None
        title = raw_label if base_model.lower() in raw_label.lower() else f"{base_model} {raw_label}"
        _add(title, raw_price)

    # Pass C: stripped text patterns like "256GB ... BHD 534.985" (skip monthly/installment/was)
    text_only = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html_text, flags=re.S | re.I)
    text_only = re.sub(r"<[^>]+>", " ", text_only)
    text_only = re.sub(r"\s+", " ", text_only)
    for cm in re.finditer(
        r"\b(128|256|512|1024)\s*GB\b|\b(1\s*TB)\b",
        text_only,
        re.I,
    ):
        cap = (cm.group(1) + "GB") if cm.group(1) else "1TB"
        win = text_only[cm.end(): cm.end() + 90]
        wl = win.lower()
        pm = re.search(r"(?:BHD|BD)\s*([\d,]+\.\d{2,3})", win, re.I)
        if not pm:
            continue
        before_price = wl[: pm.start()]
        after_price = wl[pm.end(): pm.end() + 20]
        if any(w in before_price for w in IMACHINES_IGNORE_PRICE_WORDS):
            continue
        if any(w in after_price for w in ("/mo", "per month", "month")):
            continue
        p = _to_float(pm.group(1))
        _add(f"{base_model} {cap}", p)

    if not found:
        sample_m = re.search(r".{0,60}(?:256\s*GB|BHD\s*\d+\.\d{2,3}).{0,80}", text_only, re.I)
        if sample_m:
            print(f"IMACHINES_DETAIL_SAMPLE ({url}): {sample_m.group(0).strip()[:180]}")

    return found


def _apple_sig(text: str) -> Optional[Tuple[str, ...]]:
    """Build strict Apple model signature so variants never collide."""
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    if "iphone" in t:
        for model in ("18 pro max", "18 pro", "18", "17 pro max", "17 pro", "17", "16e", "16 plus", "16 pro max", "16 pro", "16", "15 pro max", "15 pro", "15", "14", "air"):
            if re.search(rf"iphone\s+{model}\b", t):
                cap = re.search(r"\b(128|256|512|1024|1tb)(?:gb)?\b", t)
                if not cap:
                    return None
                c = "1tb" if cap.group(1) in ("1024", "1tb") else cap.group(1)
                return ("iphone", model, c)
    if "airpods" in t:
        if "pro 3" in t:
            return ("airpods", "pro 3")
        if "pro 2" in t:
            return ("airpods", "pro 2")
        if "max 2" in t or "max" in t and "usb" in t:
            return ("airpods", "max 2")
        if "airpods 4" in t:
            return ("airpods", "4", "anc" if "anc" in t or "noise" in t else "std")
    if "macbook air" in t:
        chip = re.search(r"\b(m2|m3|m4|m5)\b", t)
        sz = re.search(r"\b(13|15)\b", t)
        cap = re.search(r"\b(256|512)(?:gb)?\b", t)
        if chip and sz and cap:
            return ("macbook_air", chip.group(1), sz.group(1), cap.group(1))
    if "macbook pro" in t:
        chip = re.search(r"\b(m3|m4|m5)\b", t)
        sz = re.search(r"\b(14|16)\b", t)
        cap = re.search(r"\b(512|1tb)(?:gb)?\b", t)
        if chip and sz and cap:
            return ("macbook_pro", chip.group(1), sz.group(1), cap.group(1))
    if "ipad" in t:
        if "mini 7" in t or ("mini" in t and "a17" in t):
            cap = re.search(r"\b(128|256|512)(?:gb)?\b", t)
            if cap:
                return ("ipad_mini", "7", cap.group(1))
        if "air" in t:
            chip = re.search(r"\b(m2|m3|m4)\b", t)
            sz = re.search(r"\b(11|13)\b", t)
            cap = re.search(r"\b(128|256|512)(?:gb)?\b", t)
            if chip and sz and cap:
                return ("ipad_air", chip.group(1), sz.group(1), cap.group(1))
        if "pro" in t:
            chip = re.search(r"\b(m4|m5)\b", t)
            sz = re.search(r"\b(11|13)\b", t)
            cap = re.search(r"\b(256|512)(?:gb)?\b", t)
            if chip and sz and cap:
                return ("ipad_pro", chip.group(1), sz.group(1), cap.group(1))
        if "a16" in t:
            cap = re.search(r"\b(128|256)(?:gb)?\b", t)
            if cap:
                return ("ipad", "a16", cap.group(1))
    if "apple watch" in t or "watch s" in t:
        if "ultra 3" in t:
            return ("watch", "ultra 3", "49")
        if "ultra 2" in t:
            return ("watch", "ultra 2", "49")
        s_m = re.search(r"(?:series|s)\s*(10|11|se\s*3|se3)\b", t)
        sz = re.search(r"\b(40|42|44|46)\b", t)
        if s_m and sz:
            return ("watch", s_m.group(1).replace(" ", ""), sz.group(1))
    return None


def match_imachines_to_items(items: List[Dict], im_catalog: List[Dict]) -> List[Dict]:
    """Attach verified iMachines price onto matching Apple items (in-memory only)."""
    by_sig: Dict[Tuple[str, ...], Dict] = {}
    for p in im_catalog:
        sig = _apple_sig(p.get("title", ""))
        if not sig:
            continue
        if sig not in by_sig or p["price"] < by_sig[sig]["price"]:
            by_sig[sig] = p

    matches: List[Dict] = []
    for it in items:
        label = f"{it.get('titleEn', '')} {it.get('model', '')} {it.get('specs', '')}"
        sig = _apple_sig(label)
        if not sig or sig not in by_sig:
            continue
        m_offer = by_sig[sig]
        # Sanity check against existing average price so wrong variants never sneak in
        existing = [
            _to_float(it[k].get("price"))
            for k in ("lulu", "extra", "sharaf", "jarir", "binhindi")
            if isinstance(it.get(k), dict) and _to_float(it[k].get("price"))
        ]
        if existing:
            avg = sum(existing) / len(existing)
            if m_offer["price"] < avg * 0.55 or m_offer["price"] > avg * 1.45:
                continue
        it["imachines"] = {
            "price": m_offer["price"],
            "url": m_offer["url"],
            "outOfStock": False,
        }
        matches.append({
            "id": it.get("id"),
            "titleEn": it.get("titleEn"),
            "imachinesPrice": m_offer["price"],
            "imachinesTitle": m_offer["title"],
            "url": m_offer["url"],
        })
    return matches


SONYWORLD_JSON_URL = "https://sonyworld.bh/products.json?limit=250"


def _sony_sig(text: str) -> Optional[Tuple[str, ...]]:
    """Strict Sony / PlayStation model signature so colors/editions never collide."""
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    # Skip games, bundles, charging stations, cameras, covers
    if any(w in t for w in ("charging station", "camera", "skin", "cover", "stand", "cable", "limited edition", "wolverine", "death stranding", "bundle")):
        return None
    if "portal" in t and ("playstation" in t or "ps5" in t or "sony" in t):
        if "black" in t or "midnight" in t:
            return ("ps_portal", "black")
        return ("ps_portal", "white")
    if "pulse elite" in t:
        return ("ps5_pulse_elite",)
    if "dualsense edge" in t:
        if "black" in t or "midnight" in t:
            return ("ps5_dualsense_edge", "black")
        return ("ps5_dualsense_edge", "white")
    if "dualsense" in t:
        if any(c in t for c in ("indigo", "pearl", "teal", "cobalt", "volcanic", "sterling", "pink", "purple", "red", "blue", "camo", "gray", "grey", "30th")):
            return None
        if "black" in t or "midnight" in t:
            return ("ps5_dualsense", "black")
        return ("ps5_dualsense", "white")
    if "vr2" in t or "psvr2" in t or "ps vr2" in t:
        return ("psvr2",)
    if "playstation 5" in t or "ps5" in t:
        if "pro" in t:
            return ("ps5_pro",)
        if "digital" in t:
            return ("ps5_slim", "digital")
        if "disc" in t:
            return ("ps5_slim", "disc")
    if "wh 1000xm6" in t or "wh1000xm6" in t:
        return ("sony_wh1000xm6",)
    if "wh 1000xm5" in t or "wh1000xm5" in t:
        return ("sony_wh1000xm5",)
    if "wh ch720n" in t or "whch720n" in t:
        return ("sony_wh_ch720n",)
    if "wh ch520" in t or "whch520" in t:
        return ("sony_wh_ch520",)
    return None


def fetch_sonyworld_catalog(c_requests=None) -> Tuple[List[Dict], str]:
    """Fetch Ashrafs' official Sony World BH Shopify JSON catalog."""
    catalog: List[Dict] = []
    statuses: List[str] = []
    for page in (1, 2):
        url = f"{SONYWORLD_JSON_URL}&page={page}"
        body, st = fetch_html(url, c_requests=c_requests, timeout=20)
        statuses.append(f"p{page}:{st}")
        if not body or not body.lstrip().startswith("{"):
            break
        try:
            data = json.loads(body)
        except Exception:
            break
        prods = data.get("products") or []
        for prod in prods:
            title = str(prod.get("title") or "").strip()
            handle = str(prod.get("handle") or "").strip()
            prod_url = f"https://sonyworld.bh/products/{handle}" if handle else "https://sonyworld.bh/collections/gaming"
            variants = prod.get("variants") or []
            for v in variants:
                if v.get("available") is False:
                    continue
                price = _to_float(v.get("price"))
                if not price or price < 10.0:
                    continue
                vtitle = str(v.get("title") or "").strip()
                full = title if not vtitle or vtitle.lower() == "default title" else f"{title} {vtitle}"
                catalog.append({"title": full, "price": price, "url": prod_url})
        if len(prods) < 250:
            break
        time.sleep(0.4)
    return catalog, ",".join(statuses)


def match_sonyworld_to_items(items: List[Dict], sw_catalog: List[Dict]) -> List[Dict]:
    """Attach verified Sony World BH (Ashrafs) prices onto matching items (in-memory only)."""
    by_sig: Dict[Tuple[str, ...], Dict] = {}
    for entry in sw_catalog:
        sig = _sony_sig(entry.get("title", ""))
        if not sig:
            continue
        if sig not in by_sig or entry["price"] < by_sig[sig]["price"]:
            by_sig[sig] = entry

    matches: List[Dict] = []
    for it in items:
        label = f"{it.get('titleEn', '')} {it.get('model', '')} {it.get('id', '')}"
        sig = _sony_sig(label)
        if not sig or sig not in by_sig:
            continue
        offer = by_sig[sig]
        existing = [
            _to_float(it[k].get("price"))
            for k in ("lulu", "extra", "sharaf", "jarir", "binhindi", "imachines")
            if isinstance(it.get(k), dict) and _to_float(it[k].get("price"))
        ]
        if existing:
            avg = sum(existing) / len(existing)
            if offer["price"] < avg * 0.55 or offer["price"] > avg * 1.45:
                continue
        it["sonyworld"] = {
            "price": offer["price"],
            "url": offer["url"],
            "outOfStock": False,
        }
        matches.append({
            "id": it.get("id"),
            "titleEn": it.get("titleEn"),
            "sonyworldPrice": offer["price"],
            "sonyworldTitle": offer["title"],
            "url": offer["url"],
        })
    return matches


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

    # Fetch iMachines Bahrain lightweight lineup/buy pages (Apple devices)
    im_matches: List[Dict] = []
    im_catalog: List[Dict] = []
    im_page_statuses: Dict[str, str] = {}
    for im_url in IMACHINES_URLS:
        im_body, st = fetch_html(im_url, c_requests=c_requests, timeout=25)
        short = im_url.replace("https://imachines.bh", "") or "/"
        im_page_statuses[short] = st
        if im_body:
            page_items = parse_imachines_html(im_body, source_url=im_url)
            im_catalog.extend(page_items)
        time.sleep(0.5)
    # Follow individual /buy/<slug> pages discovered from lineup to grab exact GB variant prices
    detail_urls: List[str] = []
    seen_detail = set(IMACHINES_URLS)
    for it_im in im_catalog:
        u = str(it_im.get("url") or "").split("#")[0].split("?")[0].rstrip("/")
        if "/buy/" not in u or u in seen_detail:
            continue
        ul = u.lower()
        if any(w in ul for w in IMACHINES_ACCESSORY_WORDS):
            continue
        if not any(b in ul for b in ("iphone", "ipad", "macbook", "airpods", "watch")):
            continue
        seen_detail.add(u)
        detail_urls.append(u)

    detail_fetched = 0
    detail_parsed = 0
    for durl in detail_urls[:MAX_IMACHINES_DETAIL_PAGES]:
        dbody, dst = fetch_html(durl, c_requests=c_requests, timeout=22)
        short = durl.replace("https://imachines.bh", "")
        im_page_statuses[short] = dst
        detail_fetched += 1
        if dbody:
            d_items = parse_imachines_detail_page(dbody, durl)
            detail_parsed += len(d_items)
            for di in d_items[:3]:
                print(f"IMACHINES_DETAIL: {di['title']} | BHD {di['price']:.3f} | {di['url']}")
            im_catalog.extend(d_items)
        time.sleep(0.5)

    im_status = ",".join(f"{k}:{v}" for k, v in im_page_statuses.items())
    im_parsed = len(im_catalog)
    for sample in im_catalog[:6]:
        print(f"IMACHINES_ITEM: {sample['title']} | BHD {sample['price']:.3f} | {sample['url']}")
    if im_catalog:
        im_matches = match_imachines_to_items(items, im_catalog)
    print(f"IMACHINES_DETAIL_SUMMARY: fetched={detail_fetched} parsed={detail_parsed} matched={len(im_matches)}")

    # Fetch Sony World BH (Ashrafs official Sony/PlayStation Shopify JSON)
    sw_catalog, sw_status = fetch_sonyworld_catalog(c_requests=c_requests)
    sw_matches = match_sonyworld_to_items(items, sw_catalog) if sw_catalog else []
    for sm in sw_matches:
        print(f"SONYWORLD_MATCH: {sm['id']} | BHD {sm['sonyworldPrice']:.3f} | {sm['sonyworldTitle']} | {sm['url']}")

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
        "imachinesMatchesCount": len(im_matches),
        "imachinesMatches": im_matches,
        "sonyworldMatchesCount": len(sw_matches),
        "sonyworldMatches": sw_matches,
        "liveDiagnostics": {"checked": checked, "refreshed": refreshed, "stores": diag, "categories": cat_diag, "imachines": {"status": im_status, "parsed": im_parsed, "matched": len(im_matches)}, "sonyworld": {"status": sw_status, "parsed": len(sw_catalog), "matched": len(sw_matches)}},
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"DONE | qualified_deals={len(qualified)} new_extra_candidates={len(new_extra)} "
        f"live_checked={checked} live_refreshed={refreshed} imachines_matched={len(im_matches)} sonyworld_status={sw_status} sonyworld_parsed={len(sw_catalog)} sonyworld_matched={len(sw_matches)} diag={json.dumps(diag)}"
    )
    for q in qualified[:8]:
        print(
            f"  [DEAL] {q['id']} | stores={q['storeCount']} "
            f"low={q['minPrice']:.3f} ({q['cheapestStore']}) high={q['maxPrice']:.3f} diff={q['priceDiffBHD']:.3f} BHD"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
