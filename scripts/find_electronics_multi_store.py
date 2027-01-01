#!/usr/bin/env python3
"""Find electronics sold across 3+ (or 4) Bahrain retailers with real price gaps.

Zero external dependencies (Python stdlib only). Reads existing electronics.json,
checks public listing/search endpoints across Sharaf DG, eXtra, LuLu, and Jarir
Bahrain, matches identical models strictly, and writes qualified candidates to
electronics_new_candidates.json without modifying electronics.json directly.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Dict, List, Optional, Tuple

ELECTRONICS_PATH = "electronics.json"
OUT_PATH = "electronics_new_candidates.json"

MIN_STORES = int(os.environ.get("MIN_STORES", "3"))
MIN_DIFF_BHD = float(os.environ.get("MIN_DIFF_BHD", "5.0"))
REQUEST_DELAY = float(os.environ.get("REQUEST_DELAY", "1.5"))

UA = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36"
)

# High-demand Bahrain electronics search seeds across categories (heavy on home & multi-store items)
SEED_QUERIES: List[Tuple[str, str, str]] = [
    ("home", "Philips", "Philips Airfryer NA230"),
    ("home", "Philips", "Philips Airfryer NA350"),
    ("home", "Philips", "Philips Airfryer NA555"),
    ("home", "Dyson", "Dyson V8"),
    ("home", "Dyson", "Dyson V15 Detect"),
    ("home", "Dyson", "Dyson V12 Detect"),
    ("home", "Samsung", "Samsung 55 QLED"),
    ("home", "Samsung", "Samsung 65 Crystal UHD"),
    ("home", "LG", "LG 55 OLED C4"),
    ("home", "LG", "LG 55 QNED"),
    ("home", "DeLonghi", "DeLonghi Dedica"),
    ("home", "Toshiba", "Toshiba Microwave"),
    ("gaming", "Sony", "PlayStation 5 Slim"),
    ("gaming", "Sony", "PlayStation 5 Pro"),
    ("gaming", "Sony", "PlayStation VR2"),
    ("gaming", "Microsoft", "Xbox Series X"),
    ("gaming", "Meta", "Meta Quest 3 512"),
    ("gaming", "Nintendo", "Nintendo Switch OLED"),
    ("audio", "Apple", "AirPods Pro 2"),
    ("audio", "Apple", "AirPods 4 ANC"),
    ("audio", "Sony", "Sony WH-1000XM5"),
    ("audio", "Bose", "Bose QuietComfort Ultra"),
    ("audio", "JBL", "JBL Charge 5"),
    ("audio", "JBL", "JBL Flip 6"),
    ("watch", "Apple", "Apple Watch Ultra 2"),
    ("watch", "Apple", "Apple Watch Series 10"),
    ("watch", "Samsung", "Samsung Galaxy Watch 7"),
    ("watch", "Garmin", "Garmin Fenix 8"),
    ("tablet", "Apple", "iPad Pro 13 M4"),
    ("tablet", "Samsung", "Samsung Galaxy Tab S10 Ultra"),
    ("laptop", "Apple", "MacBook Air 13 M3"),
    ("laptop", "Apple", "MacBook Pro 14 M4"),
]

# Stopwords ignored when matching titles
STOPWORDS = {
    "the", "with", "for", "and", "new", "edition", "version", "middle", "east",
    "international", "bahrain", "inch", "smart", "wireless", "cordless", "black",
    "white", "silver", "blue", "gray", "grey", "gold", "green", "pink", "purple",
    "midnight", "starlight", "titanium", "natural", "desert", "space", "series",
    "model", "gb", "tb", "wifi", "wi-fi", "lte", "5g", "4g", "gps", "cellular",
    "bluetooth", "color", "colour", "in", "of", "to", "a", "an",
}


def fetch_url(url: str, timeout: int = 18) -> Tuple[Optional[str], str]:
    """Fetch URL with polite headers. Returns (body_or_None, status_note)."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return raw, f"HTTP {resp.status}"
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, f"ERR {type(e).__name__}"


def parse_bhd_price(text: str) -> Optional[float]:
    """Extract a realistic BHD price from text."""
    if not text:
        return None
    cleaned = text.replace(",", "")
    m = re.search(r"(?:BHD|BD\.?)\s*(\d+(?:\.\d{1,3})?)", cleaned, re.IGNORECASE)
    if not m:
        m = re.search(r"(\d+(?:\.\d{1,3})?)\s*(?:BHD|BD)\b", cleaned, re.IGNORECASE)
    if not m:
        return None
    try:
        val = round(float(m.group(1)), 3)
        if 5.0 <= val <= 5000.0:
            return val
    except ValueError:
        return None
    return None


def normalize_tokens(text: str) -> set:
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return {w for w in t.split() if len(w) >= 2 and w not in STOPWORDS}


def extract_json_ld_products(page_html: str) -> List[Dict]:
    """Extract Product objects from JSON-LD <script> tags."""
    out: List[Dict] = []
    for m in re.finditer(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        page_html,
        re.DOTALL | re.IGNORECASE,
    ):
        blob = html.unescape(m.group(1)).strip()
        if not blob:
            continue
        try:
            data = json.loads(blob)
        except Exception:
            continue
        stack = [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
            elif isinstance(node, dict):
                if "@graph" in node and isinstance(node["@graph"], list):
                    stack.extend(node["@graph"])
                if node.get("@type") == "ItemList" and isinstance(node.get("itemListElement"), list):
                    for el in node["itemListElement"]:
                        if isinstance(el, dict) and isinstance(el.get("item"), dict):
                            stack.append(el["item"])
                if node.get("@type") == "Product":
                    name = str(node.get("name") or "").strip()
                    url = str(node.get("url") or "").strip()
                    offers = node.get("offers")
                    price = None
                    if isinstance(offers, dict):
                        raw_p = offers.get("price") or offers.get("lowPrice")
                        if raw_p is not None:
                            try:
                                price = round(float(str(raw_p).replace(",", "")), 3)
                            except ValueError:
                                price = None
                        if not url and offers.get("url"):
                            url = str(offers["url"]).strip()
                    if name and price and 5.0 <= price <= 5000.0:
                        out.append({"name": name, "price": price, "url": url})
    return out


def title_matches_query(query: str, title: str) -> bool:
    q_toks = normalize_tokens(query)
    t_toks = normalize_tokens(title)
    if not q_toks or not t_toks:
        return False
    overlap = q_toks & t_toks
    needed = max(2, len(q_toks) - 1) if len(q_toks) >= 3 else len(q_toks)
    return len(overlap) >= needed


def pick_best_offer(query: str, products: List[Dict], base_domain: str) -> Optional[Dict]:
    best = None
    best_score = -1
    q_toks = normalize_tokens(query)
    for p in products:
        name = p.get("name", "")
        if not title_matches_query(query, name):
            continue
        url = p.get("url", "")
        if url.startswith("/"):
            url = base_domain.rstrip("/") + url
        score = len(q_toks & normalize_tokens(name))
        if score > best_score:
            best_score = score
            best = {
                "name": name,
                "price": p["price"],
                "url": url,
            }
    return best


def search_store(store: str, query: str) -> Tuple[Optional[Dict], str]:
    q = urllib.parse.quote_plus(query)
    if store == "extra":
        url = f"https://www.extra.com/en-bh/search/?text={q}"
        base = "https://www.extra.com"
    elif store == "sharaf":
        url = f"https://bahrain.sharafdg.com/?q={q}&post_type=product"
        base = "https://bahrain.sharafdg.com"
    elif store == "lulu":
        url = f"https://gcc.luluhypermarket.com/en-bh/search/?text={q}"
        base = "https://gcc.luluhypermarket.com"
    elif store == "jarir":
        url = f"https://www.jarir.com/bh-en/catalogsearch/result?search={q}"
        base = "https://www.jarir.com"
    else:
        return None, "UNKNOWN_STORE"

    body, status = fetch_url(url)
    if not body:
        return None, status

    products = extract_json_ld_products(body)
    best = pick_best_offer(query, products, base)
    if best:
        return best, f"{status} (hit)"
    return None, f"{status} (no match, ld={len(products)})"


def evaluate_candidate(
    cat: str,
    brand: str,
    query: str,
    offers: Dict[str, Dict],
    min_stores: int,
    min_diff_bhd: float,
) -> Optional[Dict]:
    """Return candidate dict iff it meets store-count & price-spread rules."""
    valid = {
        sk: sv
        for sk, sv in offers.items()
        if isinstance(sv, dict) and isinstance(sv.get("price"), (int, float)) and sv["price"] > 0
    }
    if len(valid) < min_stores:
        return None
    prices = [v["price"] for v in valid.values()]
    low, high = min(prices), max(prices)
    diff = round(high - low, 3)
    if diff < min_diff_bhd:
        return None

    slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
    cheapest_store = min(valid, key=lambda k: valid[k]["price"])
    return {
        "id": slug,
        "cat": cat,
        "brand": brand,
        "query": query,
        "titleEn": valid[cheapest_store].get("name") or query,
        "storeCount": len(valid),
        "minPrice": low,
        "maxPrice": high,
        "priceDiffBHD": diff,
        "cheapestStore": cheapest_store,
        "offers": valid,
        "foundAt": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def load_existing_index(path: str) -> Tuple[set, set]:
    if not os.path.exists(path):
        return set(), set()
    try:
        with open(path, "r", encoding="utf-8") as f:
            items = json.load(f).get("items", [])
    except Exception:
        return set(), set()
    urls = set()
    ids = set()
    for x in items:
        ids.add((x.get("id") or "").lower())
        for sk in ("lulu", "extra", "sharaf", "jarir", "binhindi", "ansar"):
            sv = x.get(sk)
            if isinstance(sv, dict) and sv.get("url"):
                urls.add(sv["url"].strip().rstrip("/"))
    return ids, urls


def main() -> int:
    existing_ids, existing_urls = load_existing_index(ELECTRONICS_PATH)
    print(f"Loaded existing electronics.json: ids={len(existing_ids)} urls={len(existing_urls)}")
    print(f"Filter rules: MIN_STORES={MIN_STORES} MIN_DIFF_BHD={MIN_DIFF_BHD:.3f}")

    stores = ("sharaf", "extra", "lulu", "jarir")
    candidates: List[Dict] = []
    store_status_counts: Dict[str, Dict[str, int]] = {s: {} for s in stores}

    for cat, brand, query in SEED_QUERIES:
        offers: Dict[str, Dict] = {}
        for sk in stores:
            offer, note = search_store(sk, query)
            bucket = note.split(" ")[0] if note else "OTHER"
            store_status_counts[sk][bucket] = store_status_counts[sk].get(bucket, 0) + 1
            if offer:
                # Skip if exact URL is already in electronics.json
                u_norm = (offer.get("url") or "").strip().rstrip("/")
                if u_norm and u_norm in existing_urls:
                    offer["alreadyTrackedUrl"] = True
                offers[sk] = offer
            time.sleep(REQUEST_DELAY)

        cand = evaluate_candidate(cat, brand, query, offers, MIN_STORES, MIN_DIFF_BHD)
        if cand:
            # Skip only if ALL matched URLs already exist in electronics.json
            all_tracked = all(v.get("alreadyTrackedUrl") for v in cand["offers"].values())
            if all_tracked:
                print(f"[SKIP-DUP] {query} (already tracked)")
            else:
                candidates.append(cand)
                print(
                    f"[ADD] {query} | stores={cand['storeCount']} "
                    f"min={cand['minPrice']} max={cand['maxPrice']} diff={cand['priceDiffBHD']} BHD"
                )
        else:
            print(f"[SKIP] {query} | matched_stores={len(offers)}")

    candidates.sort(key=lambda c: (-c["storeCount"], -c["priceDiffBHD"]))

    payload = {
        "updatedAt": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "filters": {
            "minStores": MIN_STORES,
            "minDiffBHD": MIN_DIFF_BHD,
        },
        "count": len(candidates),
        "candidates": candidates,
        "storeDiagnostics": store_status_counts,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(
        f"DONE | checked_queries={len(SEED_QUERIES)} qualified={len(candidates)} "
        f"diagnostics={json.dumps(store_status_counts)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
