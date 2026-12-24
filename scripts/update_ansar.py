import csv, os, re
from concurrent.futures import ThreadPoolExecutor, as_completed
from curl_cffi import requests

CSV_PATH = "prices.csv"
COL = "أنصار جاليري"
API_SEARCH = "https://www.ansargallery.bh/api/en/products/search"
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Content-Type": "application/json",
    "Origin": "https://www.ansargallery.bh",
    "Referer": "https://www.ansargallery.bh/en/grocery",
}

QUERIES = [
    "milk", "evaporated", "condensed", "soya", "oat milk", "rice", "basmati",
    "egyptian rice", "oil", "olive oil", "sunflower", "corn oil", "ghee",
    "sugar", "brown sugar", "flour", "water", "sparkling", "rose water",
    "tea", "green tea", "coffee", "instant coffee", "juice", "nectar",
    "butter", "margarine", "cheese", "mozzarella", "cheddar", "feta",
    "labneh", "cream", "yogurt", "laban", "pasta", "macaroni", "spaghetti",
    "noodles", "indomie", "ramen", "tuna", "sardine", "beans", "chickpeas",
    "foul", "tomato paste", "ketchup", "mayonnaise", "mustard", "soy sauce",
    "vinegar", "hot sauce", "sauce", "honey", "jam", "peanut butter", "oats",
    "corn flakes", "cereal", "chips", "lays", "pringles", "biscuits", "wafer",
    "cookies", "chocolate", "nutella", "detergent", "washing powder", "soap",
    "hand wash", "body wash", "shampoo", "conditioner", "toothpaste", "tissue",
    "kitchen roll", "bleach", "clorox", "dishwash", "fairy", "dettol", "softener",
    "comfort", "downy", "chicken", "nuggets", "fries", "burger", "peas", "corn",
    "dates", "salt", "pepper", "spices", "almarai", "nadec", "puck", "kdd",
    "pepsi", "coca", "mirinda", "sprite", "arwa", "masafi", "al ain", "aquafina",
    "nescafe", "alicafe", "lipton", "brooke bond", "kbous", "maggi", "knorr",
    "california garden", "tide", "ariel", "persil", "bahar", "colgate", "sensodyne",
    "dove", "pantene", "pampers", "nido", "anchor", "rainbow", "emborg", "kraft",
    "vimto", "tang", "selsabil", "sunwhite", "abu shaiba", "mango rice", "al fares",
]

SIZE_RE = re.compile(r"(?<!\d)(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|gram|grams|ml|ltr|litre|liter|l)\b", re.I)
UNITS_PAT = r"(?:kg|g|gm|gms|gram|grams|ml|ltr|litre|liter|l)"
PACK_RE = re.compile(r"\b(\d{1,3})\s*[x×]\s*\d+(?:\.\d+)?\s*" + UNITS_PAT + r"\b", re.I)
PACK_TRAIL_RE = re.compile(r"\b\d+(?:\.\d+)?\s*" + UNITS_PAT + r"\s*[x×]\s*(\d{1,3})\b", re.I)
PACK_RE2 = re.compile(r"\bpack\s*of\s*(\d{1,3})\b", re.I)
PACK_WORD_RE = re.compile(r"\b(?:value|combo|multi|family|bundle)\s*pack\s*(\d{1,3})\b", re.I)
PACK_DUO_RE = re.compile(r"\b(?:twin|duo|double)\s*pack\b", re.I)
PACK_END_X_RE = re.compile(r"[x×]\s*(\d{1,3})\s*$", re.I)

STOP = {
    "the", "and", "for", "with", "from", "new", "pack", "pcs", "pc", "box",
    "bottle", "can", "tin", "bag", "jar", "pouch", "bahrain", "fresh", "best",
    "regular", "family", "value", "size", "plus", "natural", "pure", "quality",
    "drinking", "bottled", "instant", "powder", "liquid", "automatic",
}

CONFLICT_GROUPS = [
    ({"salted"}, {"unsalted"}),
    ({"classic"}, {"gold"}),
    ({"brown"}, {"white"}),
    ({"full"}, {"low", "skimmed", "skim", "zero", "free", "lite", "light"}),
    ({"plain"}, {"chocolate", "vanilla", "strawberry", "mango", "banana"}),
    ({"original"}, {"light", "lite", "zero", "diet"}),
    ({"olive"}, {"sunflower", "corn", "canola", "vegetable", "blended"}),
]

SUGAR_VARIANTS = {
    "brown", "dark", "demerara", "muscovado",
    "icing", "caster", "castor", "organic", "raw", "stevia", "coconut",
}

DIET_VARIANTS = {"lite", "light", "zero", "diet", "skimmed", "skim", "lowfat", "decaf"}

def extract_pack(text):
    t = (text or "").strip()
    for pat in (PACK_RE, PACK_TRAIL_RE, PACK_RE2, PACK_WORD_RE, PACK_END_X_RE):
        m = pat.search(t)
        if m:
            return int(m.group(1))
    if PACK_DUO_RE.search(t):
        return 2
    return 1

def norm_unit(num, unit):
    u = unit.lower()
    n = float(num)
    if u == "kg":
        return f"{int(round(n * 1000))}g"
    if u in ("g", "gm", "gms", "gram", "grams"):
        return f"{int(round(n))}g"
    if u in ("l", "ltr", "litre", "liter"):
        return f"{int(round(n * 1000))}ml"
    return f"{int(round(n))}ml"

def extract_sizes(text):
    return {norm_unit(n, u) for n, u in SIZE_RE.findall(text or "")}

def raw_words(text):
    return [w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in STOP]

def has_conflict(w1, w2):
    s1, s2 = set(w1), set(w2)
    for a, b in CONFLICT_GROUPS:
        if (s1 & a and s2 & b) or (s1 & b and s2 & a):
            return True
    if "sugar" in s1 or "sugar" in s2:
        if (s1 & SUGAR_VARIANTS) != (s2 & SUGAR_VARIANTS):
            return True
    # Symmetric guard for lite/light/zero/diet/skimmed/decaf
    if (s1 & DIET_VARIANTS) != (s2 & DIET_VARIANTS):
        return True
    return False

def pick_price(item):
    def to_f(v):
        if v is None or v == "":
            return None
        try:
            f = float(str(v).replace(",", "").strip())
            return f if 0.05 <= f <= 50.0 else None
        except Exception:
            return None

    special = None
    for k in ("special_price", "offer_price", "sale_price", "discount_price", "final_price"):
        fv = to_f(item.get(k))
        if fv is not None:
            special = fv
            break
    regular = None
    for k in ("price", "regular_price", "mrp", "base_price"):
        fv = to_f(item.get(k))
        if fv is not None:
            regular = fv
            break
    if special is not None and regular is not None:
        return min(special, regular)
    return special if special is not None else regular

def fetch_page(task):
    q, page = task
    out = []
    try:
        r = requests.post(
            API_SEARCH,
            headers=HEADERS,
            json={"query": q, "page": page, "limit": 50},
            impersonate="chrome120",
            timeout=14,
        )
        if r.status_code == 200:
            items = (r.json() or {}).get("items") or []
            for it in items:
                if not isinstance(it, dict):
                    continue
                nm = (it.get("name") or "").strip()
                pr = pick_price(it)
                if not nm or pr is None:
                    continue
                key = str(it.get("sku") or it.get("id") or nm.lower())
                out.append((key, nm, pr))
    except Exception:
        pass
    return out

def main():
    if not os.path.exists(CSV_PATH):
        print("ANSAR_V99_ERROR missing prices.csv")
        return

    with open(CSV_PATH, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)

    if COL not in fieldnames:
        print(f"ANSAR_V99_ERROR missing column {COL}")
        return

    row_index = []
    for idx, r in enumerate(rows):
        en = (r.get("name_en") or r.get("en") or r.get("product_en") or "").strip()
        if not en:
            continue
        rw = raw_words(en)
        sz = extract_sizes(en)
        if rw and sz:
            row_index.append((idx, extract_pack(en), sz, rw, en))

    tasks = [(q, 1) for q in QUERIES] + [(q, 2) for q in QUERIES[:40]]
    uniq = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(fetch_page, t) for t in tasks]
        for fut in as_completed(futs):
            for key, nm, pr in fut.result():
                if key not in uniq:
                    uniq[key] = (nm, pr)

    print(f"ANSAR_API_UNIQUE_PRODUCTS={len(uniq)}")

    matched = 0
    updated = 0
    skipped_outlier = 0

    for p_name, p_price in uniq.values():
        p_sz = extract_sizes(p_name)
        p_rw = raw_words(p_name)
        p_pack = extract_pack(p_name)
        if not p_sz or not p_rw:
            continue
        p_tok = set(p_rw)
        best = None
        best_score = 0
        for idx, r_pack, r_sz, r_rw, en in row_index:
            if p_pack != r_pack or p_sz != r_sz or p_rw[0] != r_rw[0]:
                continue
            if has_conflict(p_rw, r_rw):
                continue
            r_tok = set(r_rw)
            common = len(p_tok & r_tok)
            if common < 2:
                continue
            score = common / max(1, min(len(p_tok), len(r_tok)))
            if score > best_score and score >= 0.85:
                best_score = score
                best = (idx, en)
        if best:
            idx, en = best
            old_s = (rows[idx].get(COL) or "").strip()
            new_s = f"{p_price:.3f}"
            if old_s:
                try:
                    old_f = float(old_s)
                    if old_f > 0 and (p_price < 0.35 * old_f or p_price > 2.8 * old_f):
                        skipped_outlier += 1
                        continue
                except Exception:
                    pass
            matched += 1
            if old_s != new_s:
                rows[idx][COL] = new_s
                updated += 1
                if updated <= 25:
                    print(f"ANSAR_API_MATCH {old_s or 'EMPTY'} -> {new_s} | {en[:38]} == {p_name[:38]}")

    if updated > 0:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    total_filled = sum(1 for r in rows if (r.get(COL) or "").strip())
    print(f"ANSAR_V99_SUMMARY parsed={len(uniq)} matched={matched} updated={updated} skipped_outlier={skipped_outlier} total_filled={total_filled}")

if __name__ == "__main__":
    main()
