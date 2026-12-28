#!/usr/bin/env python3
"""Daily safe grocery product discovery from Ansar Gallery Bahrain API.
Adds up to MAX_NEW_PER_RUN unique, priced, photo-backed products to prices.csv
and updates images.json without breaking schema.
"""
import csv, datetime, json, os, re, sys, time, urllib.request, urllib.error

API_URL = "https://www.ansargallery.bh/api/en/products/search"
IMG_BASE = "https://media.ansargallery.bh/media/catalog/product"
HEADERS = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "Origin": "https://www.ansargallery.bh",
    "Referer": "https://www.ansargallery.bh/en/grocery",
    "User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
}

MAX_NEW_PER_RUN = 25
QUERY_PLAN = [
    ("milk", "ألبان وأجبان"),
    ("cheese", "ألبان وأجبان"),
    ("yogurt", "ألبان وأجبان"),
    ("butter", "ألبان وأجبان"),
    ("rice", "أرز ومعكرونة"),
    ("pasta", "أرز ومعكرونة"),
    ("oil", "أساسيات"),
    ("sugar", "أساسيات"),
    ("flour", "أساسيات"),
    ("tuna", "معلبات"),
    ("sauce", "معلبات"),
    ("honey", "إفطار"),
    ("oats", "إفطار"),
    ("cereal", "إفطار"),
    ("tea", "مشروبات"),
    ("coffee", "مشروبات"),
    ("juice", "مشروبات"),
    ("water", "مشروبات"),
    ("biscuit", "مخبوزات وحلويات"),
    ("chocolate", "مخبوزات وحلويات"),
    ("chips", "سناكس"),
    ("chicken", "لحوم ودواجن"),
    ("detergent", "منظفات"),
    ("soap", "عناية شخصية"),
    ("shampoo", "عناية شخصية"),
]


CATEGORY_RULES = [('أطفال', ('nan ', 'optipro', 'stage 1', 'stage 2', 'stage 3', 'infant', 'baby', 'formula', 'diaper', 'cerelac', 'pampers', 'huggies')), ('مخبوزات وحلويات', ('chocolate', 'choco', 'wafer', 'waffeletten', 'biscuit', 'cookie', 'caramel', 'candy', 'sweet', 'cake', 'brownie', 'toblerone', 'kinder', 'loacker', 'bahlsen', 'mcvities', 'mc vities', 'storck', 'oreo', 'kitkat', 'snickers', 'mars', 'twix', 'nutella')), ('عناية شخصية', ('shampoo', 'conditioner', 'soap', 'body wash', 'shower gel', 'toothpaste', 'toothbrush', 'deodorant', 'lotion', 'cream ', 'sunscreen', 'mouthwash')), ('منظفات', ('detergent', 'dishwash', 'bleach', 'softener', 'cleaner', 'disinfectant', 'laundry', 'sponge', 'trash bag', 'garbage bag')), ('سناكس', ('chips', 'crisp', 'popcorn', 'pretzel', 'cracker', 'salted nut', 'cashew', 'almond ', 'pistachio', 'doritos', 'pringles', 'lays')), ('إفطار', ('honey', 'oats', 'oatmeal', 'cereal', 'cornflakes', 'corn flakes', 'muesli', 'granola', 'jam', 'peanut butter', 'pancake')), ('مشروبات', ('coffee', 'nescafe', 'espresso', 'tea ', 'green tea', 'black tea', 'teabag', 'juice', 'nectar', 'water ', 'sparkling', 'cola', 'soda', 'energy drink')), ('أرز ومعكرونة', ('rice', 'basmati', 'pasta', 'spaghetti', 'macaroni', 'penne', 'fusilli', 'noodle', 'vermicelli')), ('معلبات', ('tuna', 'sardine', 'salmon', 'tomato paste', 'canned', 'beans', 'chickpeas', 'corn ', 'olive ', 'pickle', 'ketchup', 'mayo', 'sauce', 'vinegar')), ('لحوم ودواجن', ('chicken', 'beef', 'lamb', 'mutton', 'steak', 'nugget', 'burger', 'sausage', 'mince', 'fillet', 'wing')), ('أساسيات', ('cooking oil', 'sunflower oil', 'corn oil', 'olive oil', 'vegetable oil', 'ghee', 'sugar', 'flour', 'salt', 'yeast', 'baking powder', 'coconut milk', 'powder')), ('ألبان وأجبان', ('milk', 'cheese', 'yogurt', 'yoghurt', 'butter', 'labneh', 'cream cheese', 'mozzarella', 'cheddar', 'feta', 'kefir', 'laban'))]

def classify_item(name, fallback):
    low = f" {(name or '').lower()} "
    for cat, kws in CATEGORY_RULES:
        if any(kw in low for kw in kws):
            return cat
    return fallback

BAD_KEYWORDS = (
    "connector", "hose", "pipe", "cable", "adapter", "screw", "wrench",
    "drill", "bucket", "chair", "table", "pillow", "towel", "shoes",
    "shirt", "jacket", "toy", "phone", "charger", "pan ", "pot ", "kettle",
    "blender", "mixer", "heater", "lamp", "bulb", "battery", "glue", "paint"
)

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
        v = payload.get(key)
        if isinstance(v, list):
            return v
    data = payload.get("data")
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("products", "items", "results", "hits"):
            v = data.get(key)
            if isinstance(v, list):
                return v
    return []

def fetch_ansar(query):
    body = json.dumps({"query": query, "page": 1, "limit": 50}).encode("utf-8")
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
        if not v:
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

def find_images_map(img_data):
    if not isinstance(img_data, dict):
        return None
    for k in ("images", "items", "products", "map", "by_id"):
        if isinstance(img_data.get(k), dict):
            return img_data[k]
    # fallback: largest dict value
    best = None
    for v in img_data.values():
        if isinstance(v, dict) and (best is None or len(v) > len(best)):
            best = v
    return best

def main():
    csv_path = "prices.csv"
    img_path = "images.json"
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        hdr = next(reader)
        rows = list(reader)

    clean_hdr = [h.lstrip("\ufeff").strip() for h in hdr]
    hdr_idx = {h: i for i, h in enumerate(clean_hdr)}
    ansar_col = None
    for candidate in ("أنصار جاليري", "انصار جاليري", "Ansar Gallery"):
        if candidate in hdr_idx:
            ansar_col = hdr_idx[candidate]
            break
    if ansar_col is None:
        print("ERROR: Ansar Gallery column not found in prices.csv header:", clean_hdr)
        sys.exit(1)

    existing_norms = []
    existing_exact = set()
    en_i = hdr_idx.get("name_en", 2)
    for r in rows:
        if len(r) > en_i and r[en_i]:
            tk = norm_tokens(r[en_i])
            if tk:
                existing_exact.add(" ".join(tk))
                existing_norms.append(tk)

    img_data = json.load(open(img_path, "r", encoding="utf-8-sig")) if os.path.isfile(img_path) else {}
    img_map = find_images_map(img_data)
    if isinstance(img_data, dict):
        print("IMAGES_TOP_KEYS=", sorted(img_data.keys()))

    nxt_id = next_pid_num(rows)
    added = []
    seen_new = set()
    today = datetime.date.today().isoformat()

    for query, category in QUERY_PLAN:
        if len(added) >= MAX_NEW_PER_RUN:
            break
        items = fetch_ansar(query)
        if not items:
            continue
        for it in items:
            if len(added) >= MAX_NEW_PER_RUN:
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
            if sig in existing_exact or sig in seen_new:
                continue
            # Prevent near-duplicates against existing catalog
            if any(jaccard(tk, ex) >= 0.80 for ex in existing_norms):
                continue

            pid = f"p{nxt_id}"
            nxt_id += 1
            new_row = [""] * len(clean_hdr)
            new_row[hdr_idx.get("id", 0)] = pid
            new_row[hdr_idx.get("name_ar", 1)] = name
            new_row[hdr_idx.get("name_en", 2)] = name
            new_row[hdr_idx.get("category", 3)] = classify_item(name, category)
            new_row[ansar_col] = f"{price:.3f}"
            rows.append(new_row)
            existing_exact.add(sig)
            existing_norms.append(tk)
            seen_new.add(sig)

            if img_map is not None:
                img_map[pid] = img_url
            added.append((pid, name, category, price, img_url))
        time.sleep(0.35)

    print(f"BEFORE_ROWS={len(rows) - len(added)}")
    print(f"NEW_PRODUCTS_ADDED={len(added)}")
    for pid, nm, cat, pr, _ in added[:15]:
        print(f"  + {pid} | {pr:.3f} BHD | {cat} | {nm}")

    if added:
        with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(clean_hdr)
            w.writerows(rows)
        if img_map is not None:
            if "updatedAt" in img_data:
                img_data["updatedAt"] = today
            with open(img_path, "w", encoding="utf-8") as f:
                json.dump(img_data, f, ensure_ascii=False, indent=2)
    print(f"AFTER_ROWS={len(rows)}")
    print("DISCOVER_GROCERIES_OK")

if __name__ == "__main__":
    main()
