import csv, html as html_lib, json, os, re, time
from urllib.parse import urljoin, urlparse
from curl_cffi import requests

CSV_PATH = "prices.csv"
COL = "أنصار جاليري"
BASE = "https://www.ansargallery.bh"
HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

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
    ({"full"}, {"low", "skimmed", "zero", "free"}),
    ({"plain"}, {"chocolate", "vanilla", "strawberry", "mango", "banana"}),
    ({"original"}, {"light", "zero", "diet"}),
    ({"olive"}, {"sunflower", "corn", "canola", "vegetable", "blended"}),
]

SUGAR_VARIANTS = {
    "brown", "dark", "demerara", "muscovado",
    "icing", "caster", "castor", "organic", "raw", "stevia", "coconut",
}

GROCERY_SLUGS = (
    "grocery", "food", "rice", "oil", "ghee", "sugar", "flour", "pasta",
    "noodle", "sauce", "ketchup", "spice", "canned", "bean", "tuna", "milk",
    "dairy", "cheese", "butter", "cream", "yogurt", "laban", "egg", "bread",
    "bakery", "water", "juice", "drink", "beverage", "soda", "coffee", "tea",
    "snack", "chips", "biscuit", "chocolate", "sweet", "candy", "cereal",
    "oats", "honey", "jam", "frozen", "chicken", "meat", "fish", "seafood",
    "vegetable", "fruit", "produce", "detergent", "cleaning", "dishwash",
    "laundry", "tissue", "soap", "shampoo", "toothpaste",
)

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
    return False

def clean_txt(s):
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def fetch(url, timeout=18):
    try:
        r = requests.get(url, headers=HEADERS, impersonate="chrome120", timeout=timeout)
        if r.status_code == 200 and r.text:
            return r.text
    except Exception:
        pass
    return ""

def parse_jsonld_products(raw_html):
    out = []
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', raw_html, re.S | re.I):
        try:
            data = json.loads(m.group(1).strip())
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            obj = stack.pop()
            if not isinstance(obj, dict):
                continue
            if "@graph" in obj and isinstance(obj["@graph"], list):
                stack.extend(obj["@graph"])
            t = str(obj.get("@type", "")).lower()
            if t == "itemlist" and isinstance(obj.get("itemListElement"), list):
                for el in obj["itemListElement"]:
                    if isinstance(el, dict) and isinstance(el.get("item"), dict):
                        stack.append(el["item"])
            elif t == "product":
                name = clean_txt(obj.get("name", ""))
                offers = obj.get("offers")
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                if isinstance(offers, dict):
                    p_raw = str(offers.get("price", "")).replace(",", "").strip()
                    try:
                        price = float(p_raw)
                        if name and 0.05 <= price <= 50.0:
                            out.append((name, price))
                    except Exception:
                        pass
    return out

def parse_card_prices(raw_html):
    out = []
    # Anchor around BHD price blocks commonly rendered on ansargallery.bh
    for m in re.finditer(r'<(?:a|h2|h3|div)[^>]*>([^<]{5,120})</(?:a|h2|h3|div)>.{0,450}?BHD\s*(\d{1,3})\s*\.\s*(\d{2,3})', raw_html, re.S | re.I):
        name = clean_txt(m.group(1))
        if len(name) < 5 or "bhd" in name.lower():
            continue
        try:
            price = float(f"{m.group(2)}.{m.group(3).ljust(3, '0')[:3]}")
            if 0.05 <= price <= 50.0:
                out.append((name, price))
        except Exception:
            pass
    # Also handle "1 .295.BHD" pattern seen on ansargallery homepage
    for m in re.finditer(r'<(?:a|h2|h3|div)[^>]*>([^<]{5,120})</(?:a|h2|h3|div)>.{0,450}?(\d{1,3})\s*\.\s*(\d{3})\s*\.?\s*BHD', raw_html, re.S | re.I):
        name = clean_txt(m.group(1))
        if len(name) < 5 or "bhd" in name.lower():
            continue
        try:
            price = float(f"{m.group(2)}.{m.group(3)}")
            if 0.05 <= price <= 50.0:
                out.append((name, price))
        except Exception:
            pass
    return out

def discover_grocery_urls():
    urls = [f"{BASE}/en"]
    seen = set(urls)

    # 1. Try homepage grocery links
    home = fetch(f"{BASE}/en", timeout=20)
    if home:
        for href in re.findall(r'href=["\']([^"\']+)["\']', home, re.I):
            full = urljoin(BASE, html_lib.unescape(href))
            parsed = urlparse(full)
            if "ansargallery.bh" not in parsed.netloc:
                continue
            low = parsed.path.lower()
            if "/en/" in low and any(k in low for k in GROCERY_SLUGS):
                if full not in seen:
                    seen.add(full)
                    urls.append(full)

    # 2. Try sitemap.xml for grocery category URLs (bounded & polite)
    sm = fetch(f"{BASE}/sitemap.xml", timeout=20)
    if sm:
        locs = re.findall(r"<loc>\s*([^<]+?)\s*</loc>", sm, re.I)
        print(f"ANSAR_SITEMAP_LOCS={len(locs)}")
        for loc in locs:
            low = loc.lower()
            if "/en/" in low and any(k in low for k in GROCERY_SLUGS):
                if loc not in seen:
                    seen.add(loc)
                    urls.append(loc)
            if len(urls) >= 35:
                break
    return urls[:35]

def main():
    if not os.path.exists(CSV_PATH):
        print("ANSAR_V97_ERROR missing prices.csv")
        return

    with open(CSV_PATH, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames)
        rows = list(reader)

    if COL not in fieldnames:
        print(f"ANSAR_V97_ERROR missing column {COL}")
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

    urls = discover_grocery_urls()
    print(f"ANSAR_URLS_QUEUED={len(urls)}")

    uniq = {}
    pages_ok = 0
    for u in urls:
        body = fetch(u, timeout=16)
        if not body:
            continue
        pages_ok += 1
        found = parse_jsonld_products(body) + parse_card_prices(body)
        for name, price in found:
            key = (name.lower(), round(price, 3))
            if key not in uniq:
                uniq[key] = (name, price)
        time.sleep(0.25)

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
                print(f"ANSAR_STRICT_MATCH {old_s or 'EMPTY'} -> {new_s} | {en[:38]} == {p_name[:38]}")

    if updated > 0:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    print(f"ANSAR_V97_SUMMARY pages_ok={pages_ok} parsed={len(uniq)} matched={matched} updated={updated} skipped_outlier={skipped_outlier}")

if __name__ == "__main__":
    main()
