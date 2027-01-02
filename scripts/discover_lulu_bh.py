import re
#!/usr/bin/env python3
"""Balanced daily product & photo discovery from Lulu Hypermarket Bahrain.
Extracts structured products (JSON-LD / __NEXT_DATA__ / embedded JSON),
fills missing photos on existing items, and adds up to MAX_NEW_PER_RUN
new products evenly across categories.
"""
import csv, datetime, json, os, re, sys, time, urllib.request

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/json",
    "Accept-Language": "en-BH,en;q=0.9",
}

MAX_PER_CATEGORY = 2
MAX_NEW_PER_RUN = 16

LULU_PAGES = [
    ("ألبان وأجبان", "https://gcc.luluhypermarket.com/en-bh/fresh-food-dairy-eggs/"),
    ("لحوم ودواجن", "https://gcc.luluhypermarket.com/en-bh/fresh-food-meat-poultry/"),
    ("مخبوزات وحلويات", "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-biscuits-confectionery/"),
    ("إفطار", "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-breakfast-spreads/"),
    ("معلبات", "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-canned-foods/"),
    ("مشروبات", "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-beverage/"),
    ("أساسيات", "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-cooking-ingredients/"),
    ("أطفال", "https://gcc.luluhypermarket.com/en-bh/grocery-baby-products-baby-care/"),
]

CATEGORY_RULES = [
    ("أطفال", ("nan ", "optipro", "stage 1", "stage 2", "stage 3", "infant", "baby", "formula", "diaper", "cerelac", "pampers", "huggies", "wipes")),
    ("مخبوزات وحلويات", ("chocolate", "choco", "wafer", "biscuit", "cookie", "caramel", "candy", "sweet", "cake", "brownie", "toblerone", "kinder", "loacker", "oreo", "kitkat", "snickers", "mars", "twix", "nutella")),
    ("عناية شخصية", ("shampoo", "conditioner", "soap", "body wash", "shower gel", "toothpaste", "toothbrush", "deodorant", "lotion", "sunscreen", "mouthwash")),
    ("منظفات", ("detergent", "dishwash", "bleach", "softener", "cleaner", "disinfectant", "laundry", "sponge", "trash bag")),
    ("سناكس", ("chips", "crisp", "popcorn", "pretzel", "cracker", "cashew", "pistachio", "doritos", "pringles", "lays")),
    ("إفطار", ("honey", "oats", "oatmeal", "cereal", "cornflakes", "corn flakes", "muesli", "granola", "jam", "peanut butter", "pancake")),
    ("أرز ومعكرونة", ("rice", "basmati", "pasta", "spaghetti", "macaroni", "penne", "fusilli", "noodle", "vermicelli")),
    ("معلبات", ("tuna", "sardine", "salmon", "tomato paste", "canned", "beans", "chickpeas", "olive ", "pickle", "ketchup", "mayo", "sauce", "vinegar")),
    ("مشروبات", ("coffee", "nescafe", "espresso", "tea ", "green tea", "black tea", "teabag", "juice", "nectar", "water ", "sparkling", "cola", "soda", "energy drink")),
    ("لحوم ودواجن", ("chicken", "beef", "lamb", "mutton", "steak", "nugget", "burger", "sausage", "mince", "fillet", "wing")),
    ("أساسيات", ("cooking oil", "sunflower oil", "corn oil", "olive oil", "vegetable oil", "ghee", "sugar", "flour", "salt", "yeast", "baking powder", "coconut milk")),
    ("ألبان وأجبان", ("milk", "full cream", "cheese", "yogurt", "yoghurt", "butter", "labneh", "mozzarella", "cheddar", "feta", "kefir", "laban", "egg")),
]

BAD_KEYWORDS = (
    "connector", "hose", "pipe", "cable", "adapter", "screw", "wrench",
    "drill", "bucket", "chair", "table", "pillow", "towel", "shoes",
    "shirt", "jacket", "toy", "phone", "charger", "pan ", "pot ", "kettle",
    "blender", "mixer", "cooker", "microwave", "toaster", "fryer",
    "black & decker", "iron", "heater", "lamp", "bulb", "battery", "glue", "paint"
)

def classify_item(name, fallback):
    low = f" {(name or '').lower()} "
    for cat, kws in CATEGORY_RULES:
        if any(kw in low for kw in kws):
            return cat
    return fallback

def norm_tokens(s):
    s = (s or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return [t for t in s.split() if len(t) > 1]

def jaccard(a, b):
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)

def clean_url(u):
    if isinstance(u, list):
        u = u[0] if u else ""
    if isinstance(u, dict):
        u = u.get("url") or u.get("src") or ""
    u = str(u or "").strip()
    # wf-bad-img-guard
    _wf_bad_re = re.compile(r"(?:placeholder|no[-_]?image|default|logo|blank|banner|promo|offer|poster|collage|lifestyle|family[-_]?pack[-_]?banner|loader|spinner|data:image|[-_](?:[2-9]|10)\.(?:jpg|jpeg|png|webp))", re.I)
    if not u or _wf_bad_re.search(u):
        return None
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("/"):
        u = "https://gcc.luluhypermarket.com" + u
    return u if u.startswith("http") else None

def clean_price(v):
    if isinstance(v, dict):
        v = v.get("price") or v.get("value") or v.get("amount") or v.get("lowPrice")
    try:
        f = float(re.sub(r"[^0-9.]", "", str(v)))
        if 0.05 <= f <= 50.0:
            return round(f, 3)
    except Exception:
        pass
    return None

def walk_products(obj, out, depth=0):
    if depth > 9 or len(out) > 400:
        return
    if isinstance(obj, list):
        for x in obj:
            walk_products(x, out, depth + 1)
        return
    if not isinstance(obj, dict):
        return
    t = str(obj.get("@type") or "").lower()
    name = obj.get("name") or obj.get("title") or obj.get("productName")
    offers = obj.get("offers")
    price = None
    if isinstance(offers, dict):
        price = clean_price(offers.get("price") or offers.get("lowPrice"))
    if price is None:
        for k in ("price", "salePrice", "sellingPrice", "finalPrice", "specialPrice", "value"):
            if k in obj:
                price = clean_price(obj.get(k))
                if price is not None:
                    break
    img = None
    for k in ("image", "imageUrl", "image_url", "thumbnail", "mediaUrl", "mainImage"):
        if k in obj:
            img = clean_url(obj.get(k))
            if img:
                break
    if isinstance(name, str) and len(name.strip()) >= 5 and img and (price is not None or t == "product"):
        out.append((name.strip(), price, img))
    for v in obj.values():
        if isinstance(v, (dict, list)):
            walk_products(v, out, depth + 1)

def fetch_page_products(url):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=20) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"  WARN fetch {url}: {e}")
        return []

    found = []
    # 1) JSON-LD blocks
    for m in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>', html, re.I):
        raw = m.group(1).strip()
        try:
            walk_products(json.loads(raw), found)
        except Exception:
            pass
    # 2) __NEXT_DATA__ block
    m_next = re.search(r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>([\s\S]*?)</script>', html, re.I)
    if m_next:
        try:
            walk_products(json.loads(m_next.group(1).strip()), found)
        except Exception:
            pass
    # 3) Next.js RSC escaped JSON fallback (\"name\":\"...\",\"price\":... )
    if len(found) < 5:
        unesc = html.replace('\\"', '"')
        for m in re.finditer(r'"name"\s*:\s*"([^"]{6,90})"[^}]{0,350}"price"\s*:\s*"?(\d+\.\d{1,3})"?[^}]{0,350}"(?:image|imageUrl|thumbnail)"\s*:\s*"(https?:[^"]+)"', unesc):
            nm, pr, im = m.group(1).strip(), clean_price(m.group(2)), clean_url(m.group(3))
            if nm and pr and im:
                found.append((nm, pr, im))
    # Dedup while preserving order
    seen, uniq = set(), []
    for nm, pr, im in found:
        key = nm.lower()
        if key not in seen:
            seen.add(key)
            uniq.append((nm, pr, im))
    return uniq

def next_pid_num(rows):
    mx = 0
    for r in rows:
        m = re.match(r"^p(\d+)$", (r[0] or "").strip())
        if m:
            mx = max(mx, int(m.group(1)))
    return mx + 1

def main():
    csv_path = "prices.csv"
    img_path = "images.json"
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        hdr = [h.lstrip("\ufeff").strip() for h in next(reader)]
        rows = list(reader)

    hi = {h: i for i, h in enumerate(hdr)}
    lulu_col = None
    for c in ("لولو هايبرماركت", "لولو", "Lulu Hypermarket"):
        if c in hi:
            lulu_col = hi[c]
            break
    if lulu_col is None:
        print("ERROR: Lulu column not found in prices.csv")
        sys.exit(1)

    id_i, en_i = hi.get("id", 0), hi.get("name_en", 2)
    existing = []
    for r in rows:
        if len(r) > en_i and r[en_i]:
            tk = norm_tokens(r[en_i])
            if tk:
                existing.append((r[id_i], tk, " ".join(tk)))

    img_data = json.load(open(img_path, "r", encoding="utf-8-sig"))
    img_map = img_data.get("images", {})
    nxt_id = next_pid_num(rows)

    added = []
    filled_photos = 0
    cat_counts = {}
    today = datetime.date.today().isoformat()

    for target_cat, url in LULU_PAGES:
        prods = fetch_page_products(url)
        print(f"LULU [{target_cat}] parsed={len(prods)}")
        cat_added = 0
        for name, price, img_url in prods:
            low = name.lower()
            if any(bk in low for bk in BAD_KEYWORDS):
                continue
            tk = norm_tokens(name)
            if len(tk) < 2:
                continue
            sig = " ".join(tk)

            # First check if existing product matches and is missing a photo
            matched_pid = None
            for pid, ex_tk, ex_sig in existing:
                if sig == ex_sig or jaccard(tk, ex_tk) >= 0.80:
                    matched_pid = pid
                    break
            if matched_pid:
                if matched_pid not in img_map or not img_map.get(matched_pid):
                    img_map[matched_pid] = img_url
                    filled_photos += 1
                continue

            if price is None or cat_added >= MAX_PER_CATEGORY or len(added) >= MAX_NEW_PER_RUN:
                continue
            final_cat = classify_item(name, target_cat)
            pid = f"p{nxt_id}"
            nxt_id += 1
            new_row = [""] * len(hdr)
            new_row[id_i] = pid
            new_row[hi.get("name_ar", 1)] = name
            new_row[en_i] = name
            new_row[hi.get("category", 3)] = final_cat
            new_row[lulu_col] = f"{price:.3f}"
            rows.append(new_row)
            existing.append((pid, tk, sig))
            img_map[pid] = img_url
            cat_counts[final_cat] = cat_counts.get(final_cat, 0) + 1
            cat_added += 1
            added.append((pid, price, final_cat, name))
        time.sleep(0.5)

    print(f"BEFORE_ROWS={len(rows) - len(added)}")
    print(f"NEW_LULU_PRODUCTS={len(added)}")
    print(f"FILLED_EXISTING_PHOTOS={filled_photos}")
    print(f"LULU_CATEGORY_SPLIT={cat_counts}")
    for pid, pr, cat, nm in added[:16]:
        print(f"  + {pid} | {pr:.3f} BHD | {cat} | {nm}")

    if added or filled_photos:
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(hdr)
            w.writerows(rows)
        img_data["images"] = img_map
        img_data["count"] = len(img_map)
        img_data["updated_at"] = today
        with open(img_path, "w", encoding="utf-8") as f:
            json.dump(img_data, f, ensure_ascii=False, indent=2)
    print(f"AFTER_ROWS={len(rows)} IMAGES_COUNT={len(img_map)}")
    print("LULU_DISCOVERY_OK")

if __name__ == "__main__":
    main()
