#!/usr/bin/env python3
"""Balanced daily grocery discovery from Ansar Gallery Bahrain API.
Adds up to MAX_PER_CATEGORY new items per category (MAX_NEW_PER_RUN total)
so every category grows evenly every day.
"""
import csv, datetime, json, os, re, sys, time, urllib.request

API_URL = "https://www.ansargallery.bh/api/en/products/search"
IMG_BASE = "https://media.ansargallery.bh/media/catalog/product"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://www.ansargallery.bh",
    "Referer": "https://www.ansargallery.bh/en/grocery",
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
}

MAX_PER_CATEGORY = 2
MAX_NEW_PER_RUN = 24

QUERY_PLAN = [
    ("ألبان وأجبان", ("cheese", "yogurt", "butter", "milk")),
    ("أرز ومعكرونة", ("rice", "pasta", "noodles")),
    ("أساسيات", ("olive oil", "sugar", "flour")),
    ("معلبات", ("tuna", "tomato paste", "beans")),
    ("إفطار", ("honey", "oats", "cereal")),
    ("مشروبات", ("tea", "coffee", "juice", "water")),
    ("مخبوزات وحلويات", ("biscuit", "chocolate", "wafer")),
    ("سناكس", ("chips", "popcorn", "nuts")),
    ("لحوم ودواجن", ("chicken", "nuggets", "burger")),
    ("منظفات", ("detergent", "dishwash", "bleach")),
    ("عناية شخصية", ("shampoo", "soap", "toothpaste")),
    ("أطفال", ("diaper", "baby wipes", "cerelac")),
]

CATEGORY_RULES = [
    ("أطفال", ("nan ", "optipro", "stage 1", "stage 2", "stage 3", "infant", "baby", "formula", "diaper", "cerelac", "pampers", "huggies", "wipes")),
    ("مخبوزات وحلويات", ("chocolate", "choco", "wafer", "waffeletten", "biscuit", "cookie", "caramel", "candy", "sweet", "cake", "brownie", "toblerone", "kinder", "loacker", "bahlsen", "mcvities", "mc vities", "storck", "oreo", "kitkat", "snickers", "mars", "twix", "nutella")),
    ("عناية شخصية", ("shampoo", "conditioner", "soap", "body wash", "shower gel", "toothpaste", "toothbrush", "deodorant", "lotion", "sunscreen", "mouthwash")),
    ("منظفات", ("detergent", "dishwash", "bleach", "softener", "cleaner", "disinfectant", "laundry", "sponge", "trash bag", "garbage bag")),
    ("سناكس", ("chips", "crisp", "popcorn", "pretzel", "cracker", "salted nut", "cashew", "pistachio", "doritos", "pringles", "lays")),
    ("إفطار", ("honey", "oats", "oatmeal", "cereal", "cornflakes", "corn flakes", "muesli", "granola", "jam", "peanut butter", "pancake")),
    ("مشروبات", ("coffee", "nescafe", "espresso", "tea ", "green tea", "black tea", "teabag", "juice", "nectar", "water ", "sparkling", "cola", "soda", "energy drink")),
    ("أرز ومعكرونة", ("rice", "basmati", "pasta", "spaghetti", "macaroni", "penne", "fusilli", "noodle", "vermicelli")),
    ("معلبات", ("tuna", "sardine", "salmon", "tomato paste", "canned", "beans", "chickpeas", "olive ", "pickle", "ketchup", "mayo", "sauce", "vinegar")),
    ("لحوم ودواجن", ("chicken", "beef", "lamb", "mutton", "steak", "nugget", "burger", "sausage", "mince", "fillet", "wing")),
    ("أساسيات", ("cooking oil", "sunflower oil", "corn oil", "olive oil", "vegetable oil", "ghee", "sugar", "flour", "salt", "yeast", "baking powder", "coconut milk")),
    ("ألبان وأجبان", ("milk", "full cream", "cheese", "yogurt", "yoghurt", "butter", "labneh", "mozzarella", "cheddar", "feta", "kefir", "laban")),
]

BAD_KEYWORDS = (
    "connector", "hose", "pipe", "cable", "adapter", "screw", "wrench",
    "drill", "bucket", "chair", "table", "pillow", "towel", "shoes",
    "shirt", "jacket", "toy", "phone", "charger", "pan ", "pot ", "kettle",
    "blender", "mixer", "cooker", "microwave", "toaster", "fryer", "black & decker", "iron", "heater", "lamp", "bulb", "battery", "glue", "paint"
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

def extract_products(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("products", "items", "results", "hits"):
        if isinstance(payload.get(key), list):
            return payload[key]
    data = payload.get("data")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("products", "items", "results", "hits"):
            if isinstance(data.get(key), list):
                return data[key]
    return []

def fetch_ansar(query):
    body = json.dumps({"query": query, "page": 1, "limit": 40}).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, headers=HEADERS, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return extract_products(json.loads(resp.read().decode("utf-8", errors="ignore")))
    except Exception as e:
        print(f"  WARN query='{query}': {e}")
        return []

def pick_price(item):
    for k in ("special_price", "sale_price", "final_price", "price", "regular_price"):
        v = item.get(k)
        if v is None:
            continue
        if isinstance(v, dict):
            v = v.get("value") or v.get("amount") or v.get("final")
        try:
            f = float(str(v).replace(",", "").strip())
            if 0.05 <= f <= 50.0:
                return round(f, 3)
        except Exception:
            pass
    return None

def pick_image(item):
    for k in ("image", "thumbnail", "small_image", "image_url", "img"):
        v = item.get(k)
        if isinstance(v, dict):
            v = v.get("url") or v.get("path")
        if not isinstance(v, str):
            continue
        v = v.strip()
        if not v or "placeholder" in v.lower():
            continue
        if v.startswith("http"):
            return v
        if v.startswith("/"):
            return IMG_BASE + v
        return IMG_BASE + "/" + v
    return None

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
    ansar_col = None
    for c in ("أنصار جاليري", "انصار جاليري", "Ansar Gallery"):
        if c in hi:
            ansar_col = hi[c]
            break
    if ansar_col is None:
        print("ERROR: Ansar Gallery column not found")
        sys.exit(1)

    en_i = hi.get("name_en", 2)
    existing_exact = set()
    existing_norms = []
    for r in rows:
        if len(r) > en_i and r[en_i]:
            tk = norm_tokens(r[en_i])
            if tk:
                existing_exact.add(" ".join(tk))
                existing_norms.append(tk)

    img_data = json.load(open(img_path, "r", encoding="utf-8-sig")) if os.path.isfile(img_path) else {}
    img_map = img_data.get("images", {}) if isinstance(img_data, dict) else {}

    nxt_id = next_pid_num(rows)
    added = []
    cat_counts = {}
    today = datetime.date.today().isoformat()

    for target_cat, queries in QUERY_PLAN:
        if len(added) >= MAX_NEW_PER_RUN:
            break
        cat_added = 0
        for q in queries:
            if cat_added >= MAX_PER_CATEGORY or len(added) >= MAX_NEW_PER_RUN:
                break
            for it in fetch_ansar(q):
                if cat_added >= MAX_PER_CATEGORY or len(added) >= MAX_NEW_PER_RUN:
                    break
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name") or it.get("title") or it.get("name_en") or "").strip()
                if len(name) < 5 or len(name) > 95:
                    continue
                low = name.lower()
                if any(bk in low for bk in BAD_KEYWORDS):
                    continue
                price = pick_price(it)
                img_url = pick_image(it)
                if price is None or not img_url:
                    continue
                tk = norm_tokens(name)
                if len(tk) < 2:
                    continue
                sig = " ".join(tk)
                if sig in existing_exact:
                    continue
                if any(jaccard(tk, ex) >= 0.80 for ex in existing_norms):
                    continue

                final_cat = classify_item(name, target_cat)
                if cat_counts.get(final_cat, 0) >= MAX_PER_CATEGORY:
                    continue

                pid = f"p{nxt_id}"
                nxt_id += 1
                new_row = [""] * len(hdr)
                new_row[hi.get("id", 0)] = pid
                new_row[hi.get("name_ar", 1)] = name
                new_row[hi.get("name_en", 2)] = name
                new_row[hi.get("category", 3)] = final_cat
                new_row[ansar_col] = f"{price:.3f}"
                rows.append(new_row)
                existing_exact.add(sig)
                existing_norms.append(tk)
                img_map[pid] = img_url

                cat_counts[final_cat] = cat_counts.get(final_cat, 0) + 1
                cat_added += 1
                added.append((pid, price, final_cat, name))
            time.sleep(0.25)

    print(f"BEFORE_ROWS={len(rows) - len(added)}")
    print(f"NEW_PRODUCTS_ADDED={len(added)}")
    print(f"CATEGORY_SPLIT={cat_counts}")
    for pid, pr, cat, nm in added:
        print(f"  + {pid} | {pr:.3f} BHD | {cat} | {nm}")

    if added:
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(hdr)
            w.writerows(rows)
        img_data["images"] = img_map
        img_data["count"] = len(img_map)
        img_data["updated_at"] = today
        with open(img_path, "w", encoding="utf-8") as f:
            json.dump(img_data, f, ensure_ascii=False, indent=2)
    print(f"AFTER_ROWS={len(rows)}")
    print("BALANCED_DISCOVERY_OK")

if __name__ == "__main__":
    main()
