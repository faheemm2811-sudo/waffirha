import csv
import json
import os
import random
import re
import time
from html import unescape
from urllib.request import Request, urlopen

ROOT_DIR = os.path.join(os.path.dirname(__file__), '..')
CSV_PATH = os.path.join(ROOT_DIR, 'prices.csv')
IMAGES_PATH = os.path.join(ROOT_DIR, 'images.json')

MAX_RUNTIME_SEC = 480
START_TIME = time.time()

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    'Accept-Language': 'en-BH,en;q=0.9',
}

# Expanded open Bahrain grocery category pages (fast, $0, zero Playwright)
LULU_URLS = [
    "https://gcc.luluhypermarket.com/en-bh/grocery/",
    "https://gcc.luluhypermarket.com/en-bh/fresh-food/",
    # REMOVED_404: "https://gcc.luluhypermarket.com/en-bh/fresh-food-dairy-eggs/",
    "https://gcc.luluhypermarket.com/en-bh/fresh-food-fruits-vegetables/",
    "https://gcc.luluhypermarket.com/en-bh/fresh-food-fresh-meat-poultry-fresh-chicken/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-cooking-ingredients/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-cooking-ingredients-condiments/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-beverage/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-breakfast-spreads/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-canned-foods/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-biscuits-confectionery/",
    # REMOVED_404: "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-snacks/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-frozen-food-ready-meals-snacks/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-household-laundry-essentials/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-household-cleaning-essentials/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-baby-products-baby-care/",
    "https://gcc.luluhypermarket.com/en-bh/grocery-health-beauty-hair-care/",
]

# Alosra Online categories (removed 404 health-beauty.html & deals.html, expanded pagination)
ALOSRA_BASES = [
    ("https://www.alosraonline.com/food-cupboard.html", 6),
    ("https://www.alosraonline.com/fresh-chilled/dairy-eggs.html", 5),
    ("https://www.alosraonline.com/beverages.html", 5),
    ("https://www.alosraonline.com/household.html", 4),
    ("https://www.alosraonline.com/frozen-food.html", 4),
    ("https://www.alosraonline.com/vegetables.html", 3),
    ("https://www.alosraonline.com/fruits.html", 3),
    ("https://www.alosraonline.com/bakery.html", 3),
    ("https://www.alosraonline.com/fresh-chilled.html", 3),
    # REMOVED_404: ("https://www.alosraonline.com/snacks-confectionery.html", 3),
    # REMOVED_404: ("https://www.alosraonline.com/meat-poultry.html", 2),
    ("https://www.alosraonline.com/baby-care.html", 2),
]

STOP_WORDS = {"with", "pack", "pcs", "bags", "size", "fresh", "pure", "original", "family", "bahrain", "local", "the", "and", "for", "of", "in", "available"}
VARIANT_TOKENS = {
    "zero", "diet", "light", "low", "skimmed", "full",
    "chocolate", "strawberry", "mango", "mint", "lemon", "orange", "apple",
    "wings", "night", "baby", "kitten", "cat", "dog", "decaf",
    "chicken", "beef", "lamb", "tuna", "salmon", "shrimp",
    "spicy", "salted", "unsalted", "sugar", "free",
    "liquid", "powder", "gel", "capsules", "pods", "loose",
    "classic", "gold",
}
TOKEN_SYNONYMS = {
    "yoghurt": "yogurt", "yougurt": "yogurt",
    "ltr": "l", "ltrs": "l", "litre": "l", "litres": "l", "liter": "l", "liters": "l",
    "gm": "g", "gms": "g", "gram": "g", "grams": "g",
    "kilo": "kg", "kgs": "kg", "mls": "ml",
}
UNIT_GROUPS = {
    "g": ("g", "gm", "gms", "gram", "grams"),
    "kg": ("kg", "kgs", "kilo"),
    "ml": ("ml", "mls"),
    "l": ("l", "ltr", "ltrs", "litre", "litres", "liter", "liters"),
    "oz": ("oz",),
    "pcs": ("pcs", "pc", "s", "pack", "packs", "bags", "bag", "rolls", "roll", "teabags", "count", "sticks", "cubes"),
}

BAD_IMG_RE = re.compile(r'(?:placeholder|no[-_]?image|default|logo|blank|banner|promo|offer|poster|collage|lifestyle|family[_-]?pack[_-]?banner|[_-](?:[2-9]|10)\.(?:jpg|jpeg|png|webp)(?:\?|$))', re.IGNORECASE)



# WAFFIRHA_BRAND_GUARD
def _wf_brand_ok(pid, matched_title):
    t = (matched_title or '').lower()
    if pid in ('p1383', 'p1740'):
        if 'windex' not in t or 'clorox' in t:
            return False
    return True

def time_left():
    return MAX_RUNTIME_SEC - (time.time() - START_TIME)


def normalize_text(text):
    t = (text or "").lower()
    t = re.sub(r'\bfull\s+cream\b', 'full fat', t)
    t = re.sub(r'\bsemi\s*[-]?\s*skimmed\b', 'low fat', t)
    t = re.sub(r'\byoghurt\b|\byougurt\b', 'yogurt', t)
    return t


def norm_unit(u):
    u = u.lower()
    for k, grp in UNIT_GROUPS.items():
        if u in grp:
            return k
    return u


def to_base(num_str, unit):
    try:
        v = float(num_str)
    except Exception:
        return (num_str, unit)
    if unit == "kg":
        return (round(v * 1000, 1), "g")
    if unit == "g":
        return (round(v, 1), "g")
    if unit == "l":
        return (round(v * 1000, 1), "ml")
    if unit == "ml":
        return (round(v, 1), "ml")
    return (round(v, 3), unit)


def extract_size_sig(text):
    t = normalize_text(text)
    m = re.search(r'\b(\d+)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|g|gm|gms|ml|mls|l|ltr|ltrs|litre|litres|liter|liters|oz|pcs|s)?\b', t)
    if m:
        unit = norm_unit(m.group(3) or "")
        bv, bu = to_base(m.group(2), unit) if unit else (m.group(2), "")
        return ("multi", int(m.group(1)), bv, bu)
    s = re.search(r'\b(\d+(?:\.\d+)?)\s*(kg|kgs|kilo|g|gm|gms|gram|grams|ml|mls|l|ltr|ltrs|litre|litres|liter|liters|oz|pcs|pc|bags|rolls|teabags|count|sticks|cubes|s)\b', t)
    if s:
        bv, bu = to_base(s.group(1), norm_unit(s.group(2)))
        return ("single", bv, bu)
    return None


def sizes_match(sig, cand_sig):
    if not sig:
        return True
    if not cand_sig or sig[0] != cand_sig[0]:
        return False
    if sig[0] == "multi":
        return (
            sig[1] == cand_sig[1]
            and (not sig[3] or not cand_sig[3] or sig[3] == cand_sig[3])
            and abs(float(sig[2]) - float(cand_sig[2])) < 0.5
        )
    return sig[2] == cand_sig[2] and abs(float(sig[1]) - float(cand_sig[1])) < 0.5


def build_matchers(rows, existing_map):
    out = []
    for r in rows:
        pid = r.get('id', '')
        if not pid or pid in existing_map:
            continue
        en = normalize_text(r.get('name_en') or '')
        raw_tokens = [TOKEN_SYNONYMS.get(t, t) for t in re.findall(r'[a-z]+', en)]
        tokens = [t for t in raw_tokens if len(t) >= 3 and t not in STOP_WORDS]
        if len(tokens) < 2:
            continue
        variants = {t for t in tokens if t in VARIANT_TOKENS}
        sig = extract_size_sig(en)
        out.append((pid, tokens[:6], sig, variants))
    return out


def fetch_html(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=25) as resp:
        return resp.read().decode('utf-8', errors='ignore')


def extract_lulu_images(raw_html):
    results = []
    if not raw_html:
        return results
    unesc = raw_html.replace('\\"', '"').replace('\\/', '/')
    for m in re.finditer(r'"absolute_url"\s*:\s*"/([^/"]+)/p/[^"]*"', unesc):
        slug = m.group(1)
        start = max(0, m.start() - 650)
        end = min(len(unesc), m.end() + 650)
        chunk = unesc[start:end]
        img_m = re.search(
            r'(https://bf1af2\.akinoncloudcdn\.com/products/[^"\s\\]+?\.(?:jpg|jpeg|png|webp))',
            chunk,
            flags=re.IGNORECASE,
        )
        if img_m:
            img_url = img_m.group(1)
            if BAD_IMG_RE.search(img_url):
                continue
            title = slug.replace('-', ' ').strip()
            if len(title) >= 5:
                results.append((title, img_url))
    return results


def alosra_url_score(url):
    u = url.lower()
    if '_0_f.' in u or '_f.' in u:
        return 0
    if '_0_n.' in u or '_n.' in u:
        return 1
    if '_b.' in u:
        return 3
    return 2


def extract_alosra_images(raw_html):
    results = []
    if not raw_html:
        return results
    for m in re.finditer(r'<img[^>]+>', raw_html, flags=re.IGNORECASE):
        tag = m.group(0)
        if 'media/catalog/product/' not in tag:
            continue
        src_m = re.search(r'(?:data-src|src)="([^"]*media/catalog/product/[^"]+)"', tag, flags=re.IGNORECASE)
        alt_m = re.search(r'(?:alt|title)="([^"]{5,160})"', tag, flags=re.IGNORECASE)
        if src_m and alt_m:
            img_url = unescape(src_m.group(1)).strip()
            if img_url.startswith('//'):
                img_url = 'https:' + img_url
            elif img_url.startswith('/'):
                img_url = 'https://www.alosraonline.com' + img_url
            if BAD_IMG_RE.search(img_url):
                continue
            title = unescape(alt_m.group(1)).strip()
            results.append((title, img_url))
    # Prefer clean front studio shots (_0_F / _F) before side/back shots
    results.sort(key=lambda pair: alosra_url_score(pair[1]))
    return results


def match_candidates(candidates, matchers, images_map):
    matched = 0
    for title_raw, img_url in candidates:
        t_norm = normalize_text(title_raw)
        c_words = {TOKEN_SYNONYMS.get(w, w) for w in re.findall(r'[a-z]+', t_norm)}
        c_vars = c_words & VARIANT_TOKENS
        c_sig = extract_size_sig(t_norm)
        for pid, req_tokens, size_sig, variants in matchers:
            if pid in images_map:
                continue
            if size_sig is not None and not sizes_match(size_sig, c_sig):
                continue
            if variants != c_vars:
                continue
            hits = sum(1 for tok in req_tokens if tok in c_words)
            if hits >= min(3, len(req_tokens)) or (len(req_tokens) == 2 and hits == 2):
                if not _wf_brand_ok(pid, title_raw):
                    continue
                images_map[pid] = img_url
                matched += 1
                print(f"IMG_MATCH {pid}: {title_raw[:50]} -> {img_url[:70]}")
                break
    return matched


def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))

    images_map = {}
    if os.path.exists(IMAGES_PATH):
        try:
            with open(IMAGES_PATH, 'r', encoding='utf-8') as jf:
                data = json.load(jf)
                images_map = dict(data.get('images', {}))
        except Exception as exc:
            print(f"IMG_LOAD_ERR: {exc}")

    before = len(images_map)
    matchers = build_matchers(rows, images_map)
    print(f"START cached={before} missing={len(matchers)}")

    # 1. LuLu Bahrain (pages 1..6, crisp Akinon CDN white-background studio photos)
    for base in LULU_URLS:
        if time_left() < 20:
            break
        for pg in range(1, 7):
            if time_left() < 20:
                break
            url = base if pg == 1 else f"{base}?page={pg}"
            try:
                raw = fetch_html(url)
                cands = extract_lulu_images(raw)
                if not cands:
                    break
                match_candidates(cands, matchers, images_map)
                time.sleep(random.uniform(0.35, 0.7))
            except Exception as exc:
                print(f"LULU_IMG_ERR {url}: {exc}")
                break

    # 2. Alosra Online (expanded pages, preferring clean front shots _0_F)
    for base, max_pg in ALOSRA_BASES:
        if time_left() < 15:
            break
        for pg in range(1, max_pg + 1):
            if time_left() < 15:
                break
            url = base if pg == 1 else f"{base}?p={pg}"
            try:
                raw = fetch_html(url)
                cands = extract_alosra_images(raw)
                if not cands:
                    break
                match_candidates(cands, matchers, images_map)
                time.sleep(random.uniform(0.35, 0.7))
            except Exception as exc:
                print(f"ALOSRA_IMG_ERR {url}: {exc}")
                break

    after = len(images_map)
    new_found = after - before
    out = {
        "updated_at": time.strftime("%Y-%m-%d"),
        "count": after,
        "images": {k: images_map[k] for k in sorted(images_map.keys())},
    }
    with open(IMAGES_PATH, 'w', encoding='utf-8') as jf:
        json.dump(out, jf, ensure_ascii=False, indent=2)

    print(f"SUMMARY total_cached={after} new_found={new_found} elapsed={int(time.time() - START_TIME)}s")


if __name__ == '__main__':
    main()
