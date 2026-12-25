#!/usr/bin/env python3
"""
Live Al Helli Supermarket (Seef Arad, branchId=468) price updater v10.3 for Waffirha.
Strict brand-first + product-type + size + pack-count + variant + outlier guards.
"""
import csv
import re
import socket
import statistics
from playwright.sync_api import sync_playwright

PRICES_CSV = "prices.csv"
STORE_COL = "سوبرماركت الحلي"
BASE_URL = "https://alhelli.com/shop/stores/468/Seef%20Arad/home"

SEARCH_TERMS = [
    "rice", "basmati", "oil", "sunflower", "corn oil", "olive oil", "ghee",
    "milk", "yogurt", "laban", "cheese", "butter", "cream", "egg",
    "sugar", "salt", "flour", "pasta", "macaroni", "noodle", "oats",
    "tea", "coffee", "juice", "water", "cola", "pepsi", "sprite",
    "chicken", "beef", "tuna", "sardine", "tomato paste", "ketchup", "mayonnaise",
    "bread", "biscuit", "chocolate", "chips", "cereal", "honey", "jam",
    "detergent", "soap", "shampoo", "tissue", "diaper", "dishwash", "bleach",
    "almarai", "nadec", "puck", "kraft", "lurpak", "nido", "nestle",
    "tilda", "india gate", "abu kass", "sunwhite", "afia", "noor",
    "lipton", "nescafe", "nutella", "indomie", "maggi", "knorr", "heinz",
    "ariel", "tide", "fairy", "dettol", "clorox", "pampers", "huggies",
]

SUGAR_VARIANTS = {
    "brown", "dark", "demerara", "muscovado", "icing", "caster",
    "castor", "organic", "raw", "stevia", "coconut",
}
DIET_VARIANTS = {
    "lite", "light", "zero", "diet", "skimmed", "skim", "decaf",
    "sugarfree", "lowfat",
}
TYPE_GUARDS = {
    "pomace", "minced", "sausage", "cocktail", "nuggets", "strips",
    "fillet", "wings", "thigh", "breast", "drumstick", "burger",
    "spread", "slice", "slices", "shredded", "grated", "condensed",
    "evaporated", "salted", "unsalted", "spicy", "chili", "garlic",
    "smoked", "roasted", "strawberry", "vanilla", "mango", "banana",
    "orange", "apple", "peach", "lemon", "mint", "ginger",
    "powder", "liquid", "gel", "spray", "wipes",
    "jasmine", "brown", "sella", "parboiled", "egyptian", "calrose",
}
STOP_WORDS = {
    "the", "and", "with", "for", "pack", "pcs", "piece", "pieces",
    "bottle", "can", "box", "bag", "jar", "pouch", "carton", "tray",
    "tin", "tube", "roll", "rolls", "sachet", "sachets", "x", "in", "of",
    "fresh", "premium", "original", "classic", "new", "offer", "promo",
    "super", "best", "fine", "pure", "natural", "grade", "quality",
}
# Brand aliases where catalog and Al Helli use slightly different prefix words
BRAND_EQUIV = {
    "al": None,  # skip article 'al' when extracting brand
    "el": None,
    "la": None,
}

def norm_text(s):
    s = (s or "").lower()
    s = s.replace("sugar-free", "sugarfree").replace("low-fat", "lowfat")
    s = re.sub(r"[^a-z0-9\s\.]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def extract_size_sig(name):
    s = norm_text(name)
    pack = 1
    m_pk = re.search(r"(?:\bx\s*(\d{1,2})\b|\b(\d{1,2})\s*x\b|\bpack\s*(?:of\s*)?(\d{1,2})\b)", s)
    if m_pk:
        val = int(next(g for g in m_pk.groups() if g))
        if 2 <= val <= 48:
            pack = val
    if "twin pack" in s or "value pack 2" in s:
        pack = max(pack, 2)

    m = re.search(r"(\d+(?:\.\d+)?)\s*(kg|kilo|g|gm|gms|gram|grams|l|ltr|litre|liter|ml)\b", s)
    if not m:
        return None, pack
    val = float(m.group(1))
    u = m.group(2)
    if u in ("kg", "kilo"):
        return ("g", round(val * 1000)), pack
    if u in ("g", "gm", "gms", "gram", "grams"):
        return ("g", round(val)), pack
    if u in ("l", "ltr", "litre", "liter"):
        return ("ml", round(val * 1000)), pack
    if u == "ml":
        return ("ml", round(val)), pack
    return None, pack

def clean_words(name):
    s = norm_text(name)
    s = re.sub(r"\b\d+(?:\.\d+)?\s*(?:kg|kilo|g|gm|gms|gram|grams|l|ltr|litre|liter|ml|pcs|pc|x\d+)\b", " ", s)
    return [t for t in s.split() if len(t) >= 2 and t not in STOP_WORDS and not t.isdigit()]

def extract_brand_key(words):
    # Use first non-article word (or combine 'al'+next as 'al_<word>' for Almarai/Al Kabeer/Al Shaalan/etc.)
    if not words:
        return ""
    if words[0] in BRAND_EQUIV and len(words) >= 2:
        return f"{words[0]}_{words[1]}"
    return words[0]

def tokens(name):
    return set(clean_words(name))

def variants_ok(a_toks, b_toks, variant_set):
    return (a_toks & variant_set) == (b_toks & variant_set)

def collect_items():
    try:
        ip = socket.gethostbyname("www.alhelli.com")
    except Exception:
        ip = "104.21.72.254"
    print(f"ALHELLI_IP={ip}")

    seen_ids = {}

    def ingest(obj):
        if isinstance(obj, dict):
            if "name" in obj and "price" in obj and ("itemId" in obj or "id" in obj):
                try:
                    price = float(obj.get("price") or 0)
                except Exception:
                    price = 0.0
                if 0.05 <= price <= 99.0 and not obj.get("isInventoryOOS", False):
                    pid = obj.get("itemId") or obj.get("id")
                    nm = str(obj.get("name") or "").strip()
                    unit = str(obj.get("unitMeasureDisplayOnApp") or "").strip()
                    if nm and pid not in seen_ids:
                        full_name = nm
                        if unit and unit.lower() not in ("piece", "pcs", "each") and unit.lower() not in nm.lower():
                            full_name = f"{nm} {unit}"
                        seen_ids[pid] = (full_name, round(price, 3))
            for v in obj.values():
                if isinstance(v, (dict, list)):
                    ingest(v)
        elif isinstance(obj, list):
            for v in obj:
                if isinstance(v, (dict, list)):
                    ingest(v)

    def on_response(resp):
        try:
            if resp.status != 200 or "api.suppy.app" not in resp.url:
                return
            if "json" not in (resp.headers.get("content-type") or "").lower():
                return
            ingest(resp.json())
        except Exception:
            pass

    with sync_playwright() as p:
        browser = p.chromium.launch(args=[f"--host-resolver-rules=MAP alhelli.com {ip}"])
        ctx = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
        page = ctx.new_page()
        page.on("response", on_response)
        page.goto(BASE_URL, wait_until="domcontentloaded", timeout=35000)

        inp = page.locator("input[placeholder*='Search in all categories']").first
        inp.wait_for(state="visible", timeout=15000)
        page.wait_for_timeout(2500)
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass

        for idx, term in enumerate(SEARCH_TERMS, 1):
            try:
                inp.fill(term, force=True, timeout=3000)
                inp.press("Enter", timeout=3000)
                page.wait_for_timeout(1350)
            except Exception:
                continue
            if idx % 20 == 0 or idx == len(SEARCH_TERMS):
                print(f"  search {idx}/{len(SEARCH_TERMS)} unique_items={len(seen_ids)}")

        browser.close()

    return list(seen_ids.values())

def main():
    items = collect_items()
    print(f"PARSED_UNIQUE_ITEMS={len(items)}")
    if not items:
        print("ALHELLI_V103_SUMMARY parsed=0 matched=0 updated=0 skipped_outlier=0")
        return

    indexed = []
    for nm, pr in items:
        ws = clean_words(nm)
        sig, pk = extract_size_sig(nm)
        if ws and sig is not None:
            bkey = extract_brand_key(ws)
            indexed.append((nm, pr, set(ws), sig, pk, bkey))

    by_brand_size = {}
    for i, (_, _, _, sig, pk, bkey) in enumerate(indexed):
        by_brand_size.setdefault((bkey, sig, pk), []).append(i)

    with open(PRICES_CSV, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    store_cols = [c for c in fieldnames if c not in ("id", "name_ar", "name_en", "category", "unit", "image")]

    matched = 0
    updated = 0
    skipped_outlier = 0
    samples = []

    for row in rows:
        name_en = (row.get("name_en") or "").strip()
        if not name_en:
            continue
        r_ws = clean_words(name_en)
        if len(r_ws) < 2:
            continue
        r_sig, r_pk = extract_size_sig(name_en)
        if r_sig is None:
            continue
        r_bkey = extract_brand_key(r_ws)
        r_toks = set(r_ws)

        cands = by_brand_size.get((r_bkey, r_sig, r_pk), ())
        if not cands:
            continue

        best = None
        best_score = 0.0
        for i in cands:
            s_nm, s_pr, s_toks, _, _, _ = indexed[i]
            if not variants_ok(r_toks, s_toks, SUGAR_VARIANTS):
                continue
            if not variants_ok(r_toks, s_toks, DIET_VARIANTS):
                continue
            if not variants_ok(r_toks, s_toks, TYPE_GUARDS):
                continue
            hit_cnt = len(r_toks & s_toks)
            if hit_cnt < 2:
                continue
            overlap = hit_cnt / max(len(r_toks), 1)
            jaccard = hit_cnt / max(len(r_toks | s_toks), 1)
            if overlap >= 0.70 and jaccard >= 0.50:
                score = overlap * 0.55 + jaccard * 0.45
                if score > best_score:
                    best_score = score
                    best = (s_nm, s_pr)

        if not best:
            continue

        s_nm, s_pr = best
        matched += 1

        peer_vals = []
        for c in store_cols:
            if c == STORE_COL:
                continue
            try:
                v = float(row.get(c) or 0)
                if 0.05 <= v <= 99.0:
                    peer_vals.append(v)
            except Exception:
                pass
        if len(peer_vals) >= 3:
            med = statistics.median(peer_vals)
            if med > 0 and abs(s_pr - med) / med > 0.45:
                skipped_outlier += 1
                continue

        old_raw = (row.get(STORE_COL) or "").strip()
        new_str = f"{s_pr:.3f}"
        if old_raw != new_str:
            row[STORE_COL] = new_str
            updated += 1
            if len(samples) < 15:
                samples.append(f"  {name_en} <= '{s_nm}' | {old_raw or 'EMPTY'} -> {new_str}")

    if updated > 0:
        with open(PRICES_CSV, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    print("=== SAMPLE UPDATES (STRICT BRAND + TYPE) ===")
    for s in samples:
        print(s)
    print(f"ALHELLI_V103_SUMMARY parsed={len(items)} matched={matched} updated={updated} skipped_outlier={skipped_outlier}")

if __name__ == "__main__":
    main()
