#!/usr/bin/env python3
"""Direct $0 HTML/Sitemap price sync for OPEN Bahrain grocery sites (Lulu BH, Alosra BH, Ansar Gallery BH).

Safety guarantees:
- Strict BHD/BD currency check only (never guesses currency).
- Strict size/unit signature match (never mixes 10kg vs 20kg or single vs multi-pack).
- Peer-median outlier guard (0.55x - 2.10x, min 3 peers) matching update_prices.py.
- Records verified date in verified.json (verified + verified_dates).
- Never fabricates or rounds prices. Stdlib only.
"""
import csv
import datetime as dt
import html
import json
import os
import re
import ssl
import statistics
import sys
import time
import urllib.error
import urllib.request

PRICES_CSV = "prices.csv"
VERIFIED_JSON = "verified.json"
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

CTX = ssl.create_default_context()

# Strict honesty bounds (aligned with update_prices.py)
MIN_PRICE = 0.050
MAX_PRICE = 50.000
OUTLIER_LOW_RATIO = 0.55
OUTLIER_HIGH_RATIO = 2.10
MIN_OUTLIER_PEERS = 3

# Per-run safety caps so daily GitHub Actions finishes in ~2-4 minutes
MAX_PAGES_PER_STORE = 80
REQUEST_DELAY = 0.35

# Store column candidate names (matched dynamically against prices.csv header)
STORE_ALIASES = {
    "lulu": ["لولو هايبرماركت", "لولو"],
    "alosra": ["الأسرة", "أسواق الأسرة", "الاسرة", "Alosra"],
    "ansar": ["أنصار جاليري", "أنصار غاليري", "انصار جاليري", "Ansar Gallery"],
}

# Stop words ignored during token similarity
STOP_WORDS = {
    "the", "and", "with", "for", "from", "pack", "packs", "pcs", "pc", "piece",
    "pieces", "offer", "special", "fresh", "original", "new", "in", "of", "x",
    "by", "per", "bottle", "jar", "tin", "can", "box", "bag", "pouch", "sachet",
    "bhd", "bd", "online", "bahrain", "buy", "shop", "price", "lulu", "alosra",
    "ansar", "gallery", "hypermarket", "supermarket",
}

UNIT_MAP = {
    "kg": ("g", 1000.0), "kgs": ("g", 1000.0), "kilo": ("g", 1000.0),
    "g": ("g", 1.0), "gm": ("g", 1.0), "gms": ("g", 1.0), "gram": ("g", 1.0), "grams": ("g", 1.0),
    "l": ("ml", 1000.0), "lt": ("ml", 1000.0), "ltr": ("ml", 1000.0), "ltrs": ("ml", 1000.0),
    "liter": ("ml", 1000.0), "litre": ("ml", 1000.0), "litres": ("ml", 1000.0),
    "ml": ("ml", 1.0),
    "pcs": ("pcs", 1.0), "pc": ("pcs", 1.0), "s": ("pcs", 1.0), "pack": ("pcs", 1.0),
    "lb": ("g", 453.592), "lbs": ("g", 453.592),
}


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, r.read(1_200_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


def norm_text(s):
    s = html.unescape(str(s or "")).lower()
    s = re.sub(r"[^a-z0-9\s\.]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def extract_size_sig(text):
    """Return comparable size signature ('single'|'multi', qty, base_val, unit) or None."""
    t = norm_text(text)
    # Multi-pack: e.g. 2 x 500 g, 3x725ml, 12x170g
    m = re.search(r"\b(\d{1,3})\s*x\s*(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|gm|gms|grams|gram|g|ltrs|ltr|lt|litres|litre|liter|ml|l|pcs|pc|lbs|lb)\b", t)
    if m:
        qty = int(m.group(1))
        val = float(m.group(2))
        unit_raw = m.group(3)
        base_u, mult = UNIT_MAP.get(unit_raw, (unit_raw, 1.0))
        return ("multi", qty, round(val * mult, 1), base_u)
    # Single size: e.g. 20kg, 450g, 1.5l, 250ml
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|gm|gms|grams|gram|g|ltrs|ltr|lt|litres|litre|liter|ml|l|pcs|pc|lbs|lb)\b", t)
    if m:
        val = float(m.group(1))
        unit_raw = m.group(2)
        base_u, mult = UNIT_MAP.get(unit_raw, (unit_raw, 1.0))
        return ("single", 1, round(val * mult, 1), base_u)
    return None


def tokens_of(text):
    t = norm_text(text)
    # Remove size tokens before word matching
    t = re.sub(r"\b\d+(?:\.\d+)?\s*(?:x\s*\d+(?:\.\d+)?\s*)?(?:kg|kgs|gm|gms|grams|gram|g|ltrs|ltr|lt|litres|litre|liter|ml|l|pcs|pc|lbs|lb)\b", " ", t)
    return {w for w in t.split() if len(w) >= 2 and w not in STOP_WORDS and not w.isdigit()}


def parse_price_val(raw):
    try:
        v = float(str(raw).strip().replace(",", ""))
        if MIN_PRICE <= v <= MAX_PRICE:
            return round(v, 3)
    except Exception:
        pass
    return None


def peer_median(row, store_cols, exclude_col):
    vals = []
    for c in store_cols:
        if c == exclude_col:
            continue
        v = parse_price_val(row.get(c, ""))
        if v is not None:
            vals.append(v)
    if len(vals) >= MIN_OUTLIER_PEERS:
        return statistics.median(vals)
    return None


def resolve_store_col(key, fieldnames):
    for cand in STORE_ALIASES.get(key, []):
        if cand in fieldnames:
            return cand
    return None


def build_catalog_index(rows):
    """Build lightweight index of catalog products that have English/Latin names & size signatures."""
    items = []
    for r in rows:
        pid = str(r.get("id", "")).strip()
        if not pid:
            continue
        name = " ".join(
            str(r.get(k, "")).strip()
            for k in ("name_en", "name", "product", "title", "en")
            if r.get(k)
        ).strip()
        if not name:
            # Fallback: scan all text columns before store columns
            for k, v in r.items():
                if k != "id" and v and re.search(r"[a-zA-Z]{3,}", str(v)):
                    name = str(v).strip()
                    break
        if not name:
            continue
        toks = tokens_of(name)
        if len(toks) < 2:
            continue
        sig = extract_size_sig(name)
        items.append((pid, name, toks, sig, r))
    return items


def match_product(scraped_name, catalog_items):
    """Strict match: requires >= 75% token overlap + exact size signature match when both present."""
    stoks = tokens_of(scraped_name)
    if len(stoks) < 2:
        return None, "few_tokens"
    ssig = extract_size_sig(scraped_name)

    best = None
    best_score = 0.0
    size_conflict = False

    for pid, cname, ctoks, csig, row in catalog_items:
        overlap = len(stoks & ctoks)
        if overlap < 2:
            continue
        ratio_cat = overlap / len(ctoks)
        ratio_scr = overlap / len(stoks)
        if ratio_cat < 0.75 or ratio_scr < 0.55:
            continue
        # Size guard: never mix different pack sizes or multi vs single
        if ssig and csig:
            if ssig[0] != csig[0] or ssig[1] != csig[1] or ssig[3] != csig[3]:
                size_conflict = True
                continue
            if abs(ssig[2] - csig[2]) > max(2.0, csig[2] * 0.03):
                size_conflict = True
                continue
        elif ssig or csig:
            # One has size and the other doesn't -> skip to avoid mismatch
            size_conflict = True
            continue

        score = (ratio_cat * 0.6) + (ratio_scr * 0.4)
        if score > best_score:
            best_score = score
            best = (pid, cname, row)

    if best:
        return best, "ok"
    return None, ("skip_size" if size_conflict else "no_match")


def extract_ld_json_offers(body):
    """Extract (name, price_bhd) from schema.org JSON-LD blocks strictly in BHD/BD."""
    results = []
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', body, re.I | re.S):
        raw = m.group(1).strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except Exception:
            continue
        stack = [obj] if not isinstance(obj, list) else list(obj)
        while stack:
            node = stack.pop()
            if not isinstance(node, dict):
                continue
            ntype = str(node.get("@type", "")).lower()
            if ntype == "product":
                pname = str(node.get("name", "")).strip()
                offers = node.get("offers")
                if isinstance(offers, dict):
                    offers = [offers]
                if isinstance(offers, list):
                    for off in offers:
                        if not isinstance(off, dict):
                            continue
                        curr = str(off.get("priceCurrency", "")).upper()
                        if curr in ("BHD", "BD"):
                            pv = parse_price_val(off.get("price"))
                            if pname and pv is not None:
                                results.append((pname, pv))
            for v in node.values():
                if isinstance(v, dict):
                    stack.append(v)
                elif isinstance(v, list):
                    stack.extend(v)
    return results


def extract_bhd_cards(body):
    """Fallback HTML card extractor for Alosra/Ansar Magento product listings with explicit BD/BHD."""
    results = []
    # Match Magento product-item blocks
    for block in re.findall(r'<li[^>]*class=["\'][^"\']*product-item[^"\']*["\'][^>]*>(.*?)</li>', body, re.I | re.S):
        nm = re.search(r'class=["\'][^"\']*product-item-link[^"\']*["\'][^>]*>(.*?)</a>', block, re.I | re.S)
        pm = re.search(r'(?:\bBHD\b|\bBD\b)\s*(\d+(?:\.\d{1,3})?)', block, re.I)
        if not pm:
            pm = re.search(r'(\d+\.\d{3})\s*(?:\bBHD\b|\bBD\b)', block, re.I)
        if nm and pm:
            name = re.sub(r"<[^>]+>", " ", nm.group(1))
            name = re.sub(r"\s+", " ", html.unescape(name)).strip()
            pv = parse_price_val(pm.group(1))
            if name and pv is not None:
                results.append((name, pv))
    return results


def scrape_lulu():
    """Fetch Lulu BH product pages via sitemap/products-1 (grocery keywords only)."""
    items = []
    checked = 0
    s, body = fetch("https://gcc.luluhypermarket.com/en-bh/sitemap/products-1")
    if s != 200 or not body:
        print(f"LULU_ERR sitemap HTTP {s}")
        return items, checked
    urls = re.findall(r"<loc>(https://gcc\.luluhypermarket\.com/en-bh/[^<]+)</loc>", body)
    # Prioritize grocery-like slugs (avoid phones/electronics/appliances)
    skip_slugs = ("iphone", "samsung", "ipad", "laptop", "macbook", "tv-", "air-conditioner", "washing-machine", "fridge", "playstation", "xbox")
    grocery_urls = [u for u in urls if not any(sk in u.lower() for sk in skip_slugs)]
    for u in grocery_urls[:MAX_PAGES_PER_STORE]:
        checked += 1
        st, pbody = fetch(u)
        if st == 200 and pbody:
            found = extract_ld_json_offers(pbody)
            items.extend(found)
        time.sleep(REQUEST_DELAY)
    return items, checked


def scrape_alosra():
    """Fetch Alosra Online Bahrain homepage & category listing HTML pages."""
    seed_urls = [
        "https://www.alosraonline.com/",
        "https://www.alosraonline.com/alosra-savers.html",
    ]
    items = []
    checked = 0
    seen_pages = set()
    # Pull category links from homepage
    st, home = fetch(seed_urls[0])
    checked += 1
    if st == 200 and home:
        items.extend(extract_bhd_cards(home))
        items.extend(extract_ld_json_offers(home))
        seen_pages.add(seed_urls[0])
        cat_links = re.findall(r'href=["\'](https://www\.alosraonline\.com/[a-z0-9\-/]+\.html)["\']', home, re.I)
        for cu in cat_links:
            if cu not in seen_pages and len(seen_pages) < min(MAX_PAGES_PER_STORE, 30):
                seed_urls.append(cu)
                seen_pages.add(cu)
    for u in seed_urls[1:]:
        checked += 1
        st2, cbody = fetch(u)
        if st2 == 200 and cbody:
            items.extend(extract_bhd_cards(cbody))
            items.extend(extract_ld_json_offers(cbody))
        time.sleep(REQUEST_DELAY)
    return items, checked


def scrape_ansar():
    """Fetch Ansar Gallery Bahrain homepage & grocery category HTML pages."""
    seed_urls = ["https://www.ansargallery.bh/en"]
    items = []
    checked = 0
    seen_pages = set(seed_urls)
    st, home = fetch(seed_urls[0])
    checked += 1
    if st == 200 and home:
        items.extend(extract_bhd_cards(home))
        items.extend(extract_ld_json_offers(home))
        links = re.findall(r'href=["\'](https://www\.ansargallery\.bh/en/[^"\'#?\s]+)["\']', home, re.I)
        for lu in links:
            low = lu.lower()
            if any(k in low for k in ("grocery", "food", "beverage", "dairy", "rice", "oil", "household", "clean", "snack")):
                if lu not in seen_pages and len(seen_pages) < min(MAX_PAGES_PER_STORE, 30):
                    seed_urls.append(lu)
                    seen_pages.add(lu)
    for u in seed_urls[1:]:
        checked += 1
        st2, cbody = fetch(u)
        if st2 == 200 and cbody:
            items.extend(extract_bhd_cards(cbody))
            items.extend(extract_ld_json_offers(cbody))
        time.sleep(REQUEST_DELAY)
    return items, checked


def main():
    t0 = time.time()
    if not os.path.exists(PRICES_CSV):
        print(f"ERROR: {PRICES_CSV} not found.", file=sys.stderr)
        sys.exit(1)

    with open(PRICES_CSV, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    store_cols = [c for c in fieldnames if any("\u0600" <= ch <= "\u06ff" for ch in c)]
    catalog_items = build_catalog_index(rows)
    print(f"LOADED rows={len(rows)} indexable={len(catalog_items)} stores={len(store_cols)}")

    jobs = [
        ("lulu", scrape_lulu),
        ("alosra", scrape_alosra),
        ("ansar", scrape_ansar),
    ]

    updated = 0
    same = 0
    skip_outlier = 0
    skip_size = 0
    no_match = 0
    total_pages = 0
    total_scraped = 0
    verified_updates = []

    for key, fn in jobs:
        col = resolve_store_col(key, fieldnames)
        if not col:
            print(f"SKIP_STORE {key} (column not found in {PRICES_CSV})")
            continue
        scraped, pages = fn()
        total_pages += pages
        total_scraped += len(scraped)
        print(f"SCRAPED {key} ({col}) | pages={pages} | items={len(scraped)}")
        seen_pids = set()
        for sname, sprice in scraped:
            match, reason = match_product(sname, catalog_items)
            if not match:
                if reason == "skip_size":
                    skip_size += 1
                else:
                    no_match += 1
                continue
            pid, cname, row = match
            if pid in seen_pids:
                continue
            seen_pids.add(pid)

            med = peer_median(row, store_cols, col)
            if med is not None and (sprice < med * OUTLIER_LOW_RATIO or sprice > med * OUTLIER_HIGH_RATIO):
                skip_outlier += 1
                continue

            old_str = str(row.get(col, "")).strip()
            new_str = f"{sprice:.3f}"
            if old_str == new_str:
                same += 1
            else:
                row[col] = new_str
                updated += 1
                print(f"UPDATED [DIRECT:{key}] {pid} | {col} | {old_str or 'BLANK'} -> {new_str} | {cname[:40]}")
            verified_updates.append((col, pid))

    if updated > 0:
        with open(PRICES_CSV, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)

    if verified_updates and os.path.exists(VERIFIED_JSON):
        try:
            with open(VERIFIED_JSON, "r", encoding="utf-8") as f:
                vdata = json.load(f)
        except Exception:
            vdata = {}
        if isinstance(vdata, dict):
            vmap = vdata.setdefault("verified", {})
            dmap = vdata.setdefault("verified_dates", {})
            for col, pid in verified_updates:
                lst = vmap.setdefault(col, [])
                if pid not in lst:
                    lst.append(pid)
                dm = dmap.setdefault(col, {})
                dm[pid] = TODAY
            with open(VERIFIED_JSON, "w", encoding="utf-8") as f:
                json.dump(vdata, f, ensure_ascii=False, indent=2)
                f.write("\n")

    elapsed = time.time() - t0
    print(
        f"SUMMARY pages={total_pages} scraped={total_scraped} updated={updated} same={same} "
        f"skip_outlier={skip_outlier} skip_size={skip_size} no_match={no_match} "
        f"verified={len(verified_updates)} elapsed={elapsed:.1f}s"
    )


if __name__ == "__main__":
    main()
