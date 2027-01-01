#!/usr/bin/env python3
"""Find electronics sold across 3+ (or 4) Bahrain retailers with real price gaps.

Reuses the working transport stack from update_electronics.py:
- curl_cffi (impersonate="chrome") with graceful urllib fallback for:
  lulu (LuLu BH), extra (eXtra BH), jarir (Jarir BH)
- Optional HasData Google SERP Light API for bahrain.sharafdg.com when
  HASDATA_API_KEY is set in GitHub Secrets (capped conservatively per run).

Writes ONLY to electronics_new_candidates.json (never modifies electronics.json).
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

try:
    from curl_cffi import requests as cffi_requests
    HAS_CFFI = True
except Exception:
    cffi_requests = None
    HAS_CFFI = False

ELECTRONICS_PATH = "electronics.json"
OUT_PATH = "electronics_new_candidates.json"

MIN_STORES = int(os.environ.get("MIN_STORES", "3"))
MIN_DIFF_BHD = float(os.environ.get("MIN_DIFF_BHD", "5.0"))
REQUEST_DELAY = float(os.environ.get("REQUEST_DELAY", "1.4"))

HASDATA_ENDPOINT = "https://api.hasdata.com/scrape/google-light/serp"
HASDATA_MAX_QUERIES = int(os.environ.get("HASDATA_MAX_QUERIES", "4"))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-BH,en;q=0.9,ar;q=0.8",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Upgrade-Insecure-Requests": "1",
}

# Prioritized high-demand Bahrain models across categories (home-heavy)
SEED_QUERIES: List[Tuple[str, str, str]] = [
    ("home", "Dyson", "Dyson V15 Detect"),
    ("home", "Dyson", "Dyson V8"),
    ("home", "Philips", "Philips Airfryer NA230"),
    ("home", "Philips", "Philips Airfryer NA555"),
    ("home", "Samsung", "Samsung 65 Crystal UHD"),
    ("home", "LG", "LG 55 OLED C4"),
    ("home", "Toshiba", "Toshiba Microwave"),
    ("gaming", "Sony", "PlayStation 5 Slim"),
    ("gaming", "Sony", "PlayStation 5 Pro"),
    ("gaming", "Microsoft", "Xbox Series X"),
    ("gaming", "Meta", "Meta Quest 3 512"),
    ("gaming", "Nintendo", "Nintendo Switch OLED"),
    ("audio", "Apple", "AirPods Pro 2"),
    ("audio", "Apple", "AirPods 4 ANC"),
    ("audio", "Sony", "Sony WH-1000XM5"),
    ("audio", "Bose", "Bose QuietComfort Ultra"),
    ("audio", "JBL", "JBL Charge 5"),
    ("watch", "Apple", "Apple Watch Ultra 2"),
    ("watch", "Apple", "Apple Watch Series 10"),
    ("watch", "Samsung", "Samsung Galaxy Watch 7"),
    ("tablet", "Apple", "iPad Pro 13 M4"),
    ("tablet", "Samsung", "Samsung Galaxy Tab S10 Ultra"),
    ("laptop", "Apple", "MacBook Air 13 M3"),
    ("laptop", "Apple", "MacBook Pro 14 M4"),
]

STOPWORDS = {
    "the", "with", "for", "and", "new", "edition", "version", "middle", "east",
    "international", "bahrain", "inch", "smart", "wireless", "cordless", "black",
    "white", "silver", "blue", "gray", "grey", "gold", "green", "pink", "purple",
    "midnight", "starlight", "titanium", "natural", "desert", "space", "series",
    "model", "gb", "tb", "wifi", "wi-fi", "lte", "5g", "4g", "gps", "cellular",
    "bluetooth", "color", "colour", "in", "of", "to", "a", "an",
}

INSTALLMENT_WORDS = ("/mo", "per month", "monthly", "installment", "emi", "month")


def fetch_url(url: str, timeout: int = 22) -> Tuple[Optional[str], str]:
    """Fetch URL with curl_cffi Chrome impersonation (fallback to urllib)."""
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
                return resp.text, "HTTP_200"
            return None, f"HTTP_{resp.status_code}"
        except Exception as e:
            return None, f"CFFI_{type(e).__name__}"

    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return raw, f"HTTP_{resp.status}"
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


def normalize_tokens(text: str) -> set:
    t = re.sub(r"[^a-z0-9]+", " ", (text or "").lower())
    return {w for w in t.split() if len(w) >= 2 and w not in STOPWORDS}


def title_matches_query(query: str, title: str) -> bool:
    q_toks = normalize_tokens(query)
    t_toks = normalize_tokens(title)
    if not q_toks or not t_toks:
        return False
    overlap = q_toks & t_toks
    needed = max(2, len(q_toks) - 1) if len(q_toks) >= 3 else len(q_toks)
    return len(overlap) >= needed


def extract_json_ld_products(page_html: str) -> List[Dict]:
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
                if str(node.get("@type", "")).lower() == "product":
                    name = str(node.get("name") or "").strip()
                    url = str(node.get("url") or "").strip()
                    offers = node.get("offers")
                    price = None
                    if isinstance(offers, dict):
                        price = _to_float(offers.get("price") or offers.get("lowPrice"))
                        if not url and offers.get("url"):
                            url = str(offers["url"]).strip()
                    if name and price:
                        out.append({"name": name, "price": price, "url": url})
    return out


def extract_anchor_price_cards(page_html: str, base_domain: str, query: str) -> List[Dict]:
    """Fallback parser: find <a> product links with nearby BHD price text."""
    out: List[Dict] = []
    for m in re.finditer(
        r'<a[^>]+href=["\']([^"\']*(?:/p/\d+|/product/|-\d{6}\.html)[^"\']*)["\'][^>]*>(.*?)</a>',
        page_html,
        re.DOTALL | re.IGNORECASE,
    ):
        href = html.unescape(m.group(1)).strip()
        label = re.sub(r"<[^>]+>", " ", m.group(2))
        label = re.sub(r"\s+", " ", html.unescape(label)).strip()
        if len(label) < 6 or not title_matches_query(query, label):
            continue
        window = re.sub(r"<[^>]+>", " ", page_html[m.end(): m.end() + 900])
        pm = re.search(
            r"(?:BHD|BD)\s*([\d,]+\.\d{2,3})|([\d,]+\.\d{2,3})\s*(?:BHD|BD)\b",
            window,
            re.IGNORECASE,
        )
        if not pm:
            continue
        after = window[pm.end(): pm.end() + 18].lower()
        if any(w in after for w in INSTALLMENT_WORDS):
            continue
        price = _to_float(pm.group(1) or pm.group(2))
        if not price:
            continue
        if href.startswith("/"):
            href = base_domain.rstrip("/") + href
        out.append({"name": label[:120], "price": price, "url": href})
    return out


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
            best = {"name": name, "price": p["price"], "url": url}
    return best


def search_open_store(store: str, query: str) -> Tuple[Optional[Dict], str]:
    q = urllib.parse.quote_plus(query)
    if store == "extra":
        url = f"https://www.extra.com/en-bh/search/?text={q}"
        base = "https://www.extra.com"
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
        return best, f"{status}_LD_HIT"

    cards = extract_anchor_price_cards(body, base, query)
    best = pick_best_offer(query, cards, base)
    if best:
        return best, f"{status}_CARD_HIT"

    return None, f"{status}_NOMATCH"


def search_sharaf_hasdata(api_key: str, query: str) -> Tuple[Optional[Dict], str]:
    q = f'site:bahrain.sharafdg.com "{query}" BHD'
    params = urllib.parse.urlencode({"q": q, "gl": "bh", "hl": "en", "num": 5})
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
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except urllib.error.HTTPError as e:
        return None, f"HASDATA_{e.code}"
    except Exception as e:
        return None, f"HASDATA_{type(e).__name__}"

    results = data.get("organicResults") or []
    best_url = ""
    best_name = query
    prices: List[float] = []
    for res in results:
        if not isinstance(res, dict):
            continue
        link = str(res.get("link") or "")
        if "bahrain.sharafdg.com" not in link:
            continue
        if "/product/" in link and not best_url:
            best_url = link
            best_name = str(res.get("title") or query)
        blob = " | ".join([
            str(res.get("title") or ""),
            str(res.get("snippet") or ""),
            json.dumps(res.get("richSnippet") or {}, ensure_ascii=False),
        ])
        for m in re.finditer(
            r"\b(?:BHD|BD)\s*([\d,]+\.\d{2,3})\b|\b([\d,]+\.\d{2,3})\s*(?:BHD|BD)\b",
            blob,
            re.IGNORECASE,
        ):
            after = blob[m.end(): m.end() + 18].lower()
            if any(w in after for w in INSTALLMENT_WORDS):
                continue
            p = _to_float(m.group(1) or m.group(2))
            if p:
                prices.append(p)

    if prices and best_url:
        return {"name": best_name, "price": min(prices), "url": best_url}, "HASDATA_HIT"
    return None, "HASDATA_NOMATCH"


def evaluate_candidate(
    cat: str,
    brand: str,
    query: str,
    offers: Dict[str, Dict],
    min_stores: int,
    min_diff_bhd: float,
) -> Optional[Dict]:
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
        "foundAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def load_existing_urls(path: str) -> set:
    if not os.path.exists(path):
        return set()
    try:
        items = json.load(open(path, "r", encoding="utf-8")).get("items", [])
    except Exception:
        return set()
    urls = set()
    for x in items:
        for sk in ("lulu", "extra", "sharaf", "jarir", "binhindi", "ansar"):
            sv = x.get(sk)
            if isinstance(sv, dict) and sv.get("url"):
                urls.add(sv["url"].strip().rstrip("/"))
    return urls


def main() -> int:
    engine = "curl_cffi" if HAS_CFFI else "urllib"
    hasdata_key = (os.environ.get("HASDATA_API_KEY") or "").strip()
    print(f"ENGINE={engine} HASDATA={'on' if hasdata_key else 'off'} MIN_STORES={MIN_STORES} MIN_DIFF_BHD={MIN_DIFF_BHD:.3f}")

    existing_urls = load_existing_urls(ELECTRONICS_PATH)
    open_stores = ("extra", "lulu", "jarir")
    diag: Dict[str, Dict[str, int]] = {s: {} for s in ("extra", "lulu", "jarir", "sharaf")}
    candidates: List[Dict] = []
    hasdata_used = 0

    for cat, brand, query in SEED_QUERIES:
        offers: Dict[str, Dict] = {}
        for sk in open_stores:
            offer, note = search_open_store(sk, query)
            diag[sk][note] = diag[sk].get(note, 0) + 1
            if offer:
                u_norm = (offer.get("url") or "").strip().rstrip("/")
                if u_norm and u_norm in existing_urls:
                    offer["alreadyTrackedUrl"] = True
                offers[sk] = offer
            time.sleep(REQUEST_DELAY)

        # Call HasData for Sharaf DG ONLY when query already matched 2+ open stores (saves free credits!)
        if hasdata_key and hasdata_used < HASDATA_MAX_QUERIES and len(offers) >= max(2, MIN_STORES - 1):
            hasdata_used += 1
            s_offer, s_note = search_sharaf_hasdata(hasdata_key, query)
            diag["sharaf"][s_note] = diag["sharaf"].get(s_note, 0) + 1
            if s_offer:
                u_norm = (s_offer.get("url") or "").strip().rstrip("/")
                if u_norm and u_norm in existing_urls:
                    s_offer["alreadyTrackedUrl"] = True
                offers["sharaf"] = s_offer
            time.sleep(1.2)

        cand = evaluate_candidate(cat, brand, query, offers, MIN_STORES, MIN_DIFF_BHD)
        if cand:
            if all(v.get("alreadyTrackedUrl") for v in cand["offers"].values()):
                print(f"[SKIP-DUP] {query}")
            else:
                candidates.append(cand)
                print(f"[ADD] {query} | stores={cand['storeCount']} diff={cand['priceDiffBHD']} BHD")
        else:
            print(f"[SKIP] {query} | matched={list(offers.keys())}")

    candidates.sort(key=lambda c: (-c["storeCount"], -c["priceDiffBHD"]))

    payload = {
        "updatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "engine": engine,
        "filters": {"minStores": MIN_STORES, "minDiffBHD": MIN_DIFF_BHD},
        "count": len(candidates),
        "candidates": candidates,
        "storeDiagnostics": diag,
        "hasdataQueriesUsed": hasdata_used,
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"DONE | checked={len(SEED_QUERIES)} qualified={len(candidates)} hasdata_used={hasdata_used} diag={json.dumps(diag)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
