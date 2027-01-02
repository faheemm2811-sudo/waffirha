import csv
import datetime
import json
import os
import re
import ssl
import urllib.parse
import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json,text/html,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

MAX_NEW_PER_STORE = 6
MAX_TOTAL_NEW = 16
PRICES_CSV = "prices.csv"
IMAGES_JSON = "images.json"

BAD_KEYWORDS = [
    "rice cooker", "kettle", "blender", "toaster", "microwave", "air fryer",
    "iron ", "steam iron", "vacuum", "heater", "fan ", "hair dryer",
    "straightener", "trimer", "trimmer", "shaver", "epilator", "laptop",
    "mobile", "phone", "tablet", "tv ", "speaker", "headphone", "charger",
    "cable", "battery bank", "power bank", "dog food", "cat food", "pet ",
    "pork", "bacon", "ham ", "wine", "beer", "whisky", "vodka", "alcohol",
    "cigarette", "tobacco", "vape", "shisha", "charcoal", "pillow", "towel",
    "bedsheet", "curtain", "plate ", "mug ", "pot ", "pan ", "cookware",
    "frying pan", "pressure cooker", "flask", "gift box", "christmas",
    "bauble", "costume", "toy ", "lego", "doll ", "stationery", "notebook",
    "pen ", "pencil", "marker", "school bag", "shoe", "slipper", "shirt",
]

BAD_IMG_HINTS = ["placeholder", "no-image", "no_image", "default", "logo", "blank", "loader", "spinner"]

CATEGORY_RULES = [
    ("معلبات", ["tuna", "sardine", "corned", "baked beans", "chickpea", "foul", "tomato paste", "canned", "tin ", "olive ", "olives", "pickle", "mushroom"]),
    ("ألبان وأجبان", ["milk", "laban", "yogurt", "yoghurt", "labneh", "cheese", "butter", "margarine", "mozzarella", "cheddar", "halloumi", "feta", "ghee", "cream cheese", "egg", "eggs", "حليب", "لبن", "جبن", "زبادي", "زبدة"]),
    ("لحوم ودواجن", ["chicken", "beef", "lamb", "mutton", "steak", "mince", "burger", "nugget", "sausage", "kofta", "shrimp", "prawn", "salmon", "fish", "meat", "turkey", "دجاج", "لحم", "سمك"]),
    ("مخبوزات وحلويات", ["bread", "toast", "croissant", "brioche", "baguette", "wrap", "bun ", "roll ", "cake", "cookie", "biscuit", "wafer", "chocolate", "candy", "sweet", "pastry", "خبز", "بسكويت", "شوكولاته"]),
    ("إفطار", ["cereal", "oat", "granola", "muesli", "cornflakes", "honey", "jam ", "marmalade", "peanut butter", "nutella", "spread", "pancake", "عسل", "مربى", "شوفان"]),
    ("مشروبات", ["water", "juice", "soda", "cola", "pepsi", "sprite", "energy drink", "coffee", "nescafe", "tea ", "green tea", "drink", "beverage", "cordial", "squash", "ماء", "عصير", "قهوة", "شاي"]),
    ("أرز ومعكرونة", ["rice", "basmati", "pasta", "spaghetti", "macaroni", "noodle", "penne", "fusilli", "vermicelli", "flour", "lentil", "bean", "أرز", "معكرونة", "دقيق"]),
    ("سناكس", ["chips", "crisp", "pringles", "popcorn", "cracker", "nuts", "almond", "cashew", "pistachio", "pistachios", "peanut", "pretzel", "snack"]),
    ("منظفات", ["detergent", "liquid", "powder", "bleach", "clorox", "fairy", "downy", "softener", "cleaner", "disinfectant", "spray", "tissue", "toilet paper", "kitchen roll", "garbage bag", "sponge", "mop", "صابون", "منظف", "مناديل"]),
    ("عناية شخصية", ["shampoo", "conditioner", "soap", "shower gel", "body wash", "toothpaste", "toothbrush", "mouthwash", "deodorant", "lotion", "skincare", "serum", "face wash", "razor", "shaving", "pads", "napkin", "شامبو", "معجون"]),
    ("أطفال", ["baby", "diaper", "pampers", "wipe", "formula", "cerelac", "infant", "kids", "أطفال", "حفاضات"]),
    ("أساسيات", ["oil", "olive oil", "sunflower", "corn oil", "sugar", "salt", "pepper", "spice", "sauce", "ketchup", "mayonnaise", "vinegar", "mustard", "stock", "mayo", "زيت", "سكر", "ملح"]),
]

def norm(s):
    s = (s or "").lower().strip()
    s = re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def is_bad_item(name):
    low = f" {name.lower()} "
    return any(k in low for k in BAD_KEYWORDS) or len(name.strip()) < 4

def is_good_img(url):
    if not url or not url.startswith("http"):
        return False
    low = url.lower()
    # wf-bad-img-guard
    if re.search(r'(?:banner|promo|offer|poster|collage|lifestyle|family[-_]?pack[-_]?banner|[-_](?:[2-9]|10)\.(?:jpg|jpeg|png|webp))', low):
        return False
    return not any(h in low for h in BAD_IMG_HINTS)

def classify(name, fallback="أساسيات"):
    low = f" {name.lower()} "
    for cat, kws in CATEGORY_RULES:
        if any(k in low for k in kws):
            return cat
    return fallback

def safe_price(val):
    try:
        if isinstance(val, str):
            m = re.search(r"(\d+(?:\.\d{1,3})?)", val.replace(",", ""))
            if not m:
                return None
            p = float(m.group(1))
        else:
            p = float(val)
        if 0.05 <= p <= 45.0:
            return round(p, 3)
    except Exception:
        pass
    return None

# ------------------------------------------------------------------
# 1) BAHRAIN PRIDE (api.bahrainpride.com/api/v1)
# ------------------------------------------------------------------
def fetch_bahrain_pride(session):
    items = []
    api_base = "https://api.bahrainpride.com/api/v1"
    endpoints = [
        f"{api_base}/products?limit=40&page=1",
        f"{api_base}/products?per_page=40&page=1",
        f"{api_base}/products",
        f"{api_base}/catalog/products?limit=40",
        f"{api_base}/items?limit=40",
    ]
    # Auto-discover exact endpoint paths from live JS bundle
    try:
        r = session.get("https://bahrainpride.com/", timeout=20)
        js_srcs = re.findall(r'src=["\']([^"\']*\.js[^"\']*)["\']', r.text)
        for js in js_srcs[:3]:
            jurl = js if js.startswith("http") else "https://bahrainpride.com/" + js.lstrip("/")
            jr = session.get(jurl, timeout=20)
            found = re.findall(r'["\'](/(?:products|items|catalog|categories|deals|offers)[a-zA-Z0-9_/-]{0,40})["\']', jr.text)
            for ep in sorted(set(found))[:10]:
                full = f"{api_base}{ep}"
                if full not in endpoints:
                    endpoints.append(full)
    except Exception as e:
        print(f"BP js discover warn: {e}")

    def extract_from_json(obj):
        out = []
        if isinstance(obj, list):
            for el in obj:
                out.extend(extract_from_json(el))
        elif isinstance(obj, dict):
            name = obj.get("name") or obj.get("title") or obj.get("product_name") or obj.get("en_name")
            price = (obj.get("sale_price") or obj.get("special_price") or obj.get("selling_price")
                     or obj.get("price") or obj.get("unit_price") or obj.get("regular_price"))
            if isinstance(price, dict):
                price = price.get("value") or price.get("amount") or price.get("price")
            img = (obj.get("image") or obj.get("image_url") or obj.get("thumbnail")
                   or obj.get("photo") or obj.get("img"))
            if isinstance(img, dict):
                img = img.get("url") or img.get("src") or img.get("path")
            if isinstance(name, str) and price is not None:
                sp = safe_price(price)
                if sp:
                    if isinstance(img, str) and img.startswith("/"):
                        img = "https://api.bahrainpride.com" + img
                    out.append({"name": name.strip(), "price": sp, "image": img if isinstance(img, str) else ""})
            for v in obj.values():
                if isinstance(v, (list, dict)):
                    out.extend(extract_from_json(v))
        return out

    for url in endpoints[:12]:
        try:
            rr = session.get(url, timeout=15)
            if rr.status_code == 200 and rr.text.strip()[:1] in "{[":
                data = rr.json()
                found = extract_from_json(data)
                if found:
                    print(f"BP OK {url} -> {len(found)} items")
                    items.extend(found)
                    if len(items) >= 40:
                        break
        except Exception:
            continue
    # Deduplicate
    seen = set()
    uniq = []
    for it in items:
        k = norm(it["name"])
        if k and k not in seen and not is_bad_item(it["name"]):
            seen.add(k)
            uniq.append(it)
    return uniq

# ------------------------------------------------------------------
# 2) AL JAZIRA SUPERMARKETS (aljazirasupermarkets.com - Wave Grocery)
# ------------------------------------------------------------------
def fetch_al_jazira(session):
    items = []
    urls = [
        "https://www.aljazirasupermarkets.com/",
        "https://www.aljazirasupermarkets.com/offers",
        "https://www.aljazirasupermarkets.com/category/dairy",
        "https://www.aljazirasupermarkets.com/category/grocery-dry",
        "https://www.aljazirasupermarkets.com/category/beverages",
        "https://www.aljazirasupermarkets.com/category/bakery",
    ]
    for url in urls:
        try:
            r = session.get(url, timeout=20)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            # A) JSON-LD Product / ItemList
            for sc in soup.find_all("script", type="application/ld+json"):
                try:
                    obj = json.loads(sc.string or "")
                    objs = obj if isinstance(obj, list) else [obj]
                    for o in objs:
                        if o.get("@type") == "Product" and o.get("name"):
                            offers = o.get("offers") or {}
                            sp = safe_price(offers.get("price") if isinstance(offers, dict) else None)
                            img = o.get("image")
                            if isinstance(img, list):
                                img = img[0] if img else ""
                            if sp:
                                items.append({"name": str(o["name"]).strip(), "price": sp, "image": str(img or "")})
                        elif o.get("@type") == "ItemList":
                            for li in o.get("itemListElement", []):
                                it = li.get("item") if isinstance(li, dict) else None
                                if isinstance(it, dict) and it.get("name"):
                                    offers = it.get("offers") or {}
                                    sp = safe_price(offers.get("price") if isinstance(offers, dict) else None)
                                    img = it.get("image") or ""
                                    if isinstance(img, list):
                                        img = img[0] if img else ""
                                    if sp:
                                        items.append({"name": str(it["name"]).strip(), "price": sp, "image": str(img)})
                except Exception:
                    pass
            # B) HTML cards with BHD prices
            for el in soup.select("a, div, article, li"):
                txt = " ".join(el.get_text(" ", strip=True).split())
                if "BHD" not in txt or len(txt) > 180 or len(txt) < 12:
                    continue
                m = re.search(r"BHD\s*(\d+(?:\.\d{1,3})?)", txt)
                if not m:
                    continue
                sp = safe_price(m.group(1))
                if not sp:
                    continue
                img_tag = el.find("img")
                if not img_tag:
                    continue
                name = (img_tag.get("alt") or "").strip()
                if len(name) < 4:
                    # strip price/noise from text
                    cand = re.sub(r"BHD\s*\d+(?:\.\d{1,3})?(?:/[A-Z]+)?", "", txt)
                    cand = re.sub(r"\b(Offer|New Arrival|Add|PCS|KG|GMS|\/)\b", "", cand, flags=re.I)
                    name = re.sub(r"\s+", " ", cand).strip(" -|/")
                src = img_tag.get("src") or img_tag.get("data-src") or ""
                if src.startswith("/"):
                    src = "https://www.aljazirasupermarkets.com" + src
                if 4 <= len(name) <= 90 and not is_bad_item(name):
                    items.append({"name": name, "price": sp, "image": src})
        except Exception as e:
            print(f"ALJAZIRA warn {url}: {e}")
    seen = set()
    uniq = []
    for it in items:
        k = norm(it["name"])
        if k and k not in seen and not is_bad_item(it["name"]):
            seen.add(k)
            uniq.append(it)
    return uniq

# ------------------------------------------------------------------
# 3) ALOSRA ONLINE (alosraonline.com - Magento 2)
# ------------------------------------------------------------------
def fetch_alosra(session):
    items = []
    # A) Magento 2 GraphQL (cleanest structured feed)
    gql_url = "https://www.alosraonline.com/graphql"
    for qword in ["milk", "cheese", "bread", "rice", "juice", "oil", "tuna", "biscuit", "chicken", "coffee"]:
        query = {
            "query": """
            query ($s: String!) {
              products(search: $s, pageSize: 12) {
                items {
                  name
                  small_image { url }
                  price_range {
                    minimum_price {
                      final_price { value currency }
                    }
                  }
                }
              }
            }
            """,
            "variables": {"s": qword},
        }
        try:
            r = session.post(gql_url, json=query, timeout=15)
            if r.status_code == 200:
                prods = (((r.json() or {}).get("data") or {}).get("products") or {}).get("items") or []
                for p in prods:
                    name = (p.get("name") or "").strip()
                    val = (((p.get("price_range") or {}).get("minimum_price") or {}).get("final_price") or {}).get("value")
                    img = ((p.get("small_image") or {}).get("url") or "").strip()
                    sp = safe_price(val)
                    if name and sp and not is_bad_item(name):
                        items.append({"name": name, "price": sp, "image": img})
        except Exception:
            break

    # B) Fallback: HTML Magento 2 product-item cards
    if len(items) < 10:
        for url in [
            "https://www.alosraonline.com/",
            "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html",
            "https://www.alosraonline.com/food-cupboard.html",
            "https://www.alosraonline.com/beverages.html",
        ]:
            try:
                r = session.get(url, timeout=20)
                if r.status_code != 200:
                    continue
                soup = BeautifulSoup(r.text, "html.parser")
                for card in soup.select(".product-item, .product-item-info"):
                    name_el = card.select_one(".product-item-link, .product-item-name a, a[title]")
                    price_el = card.select_one("[data-price-amount], .special-price .price, .price")
                    img_el = card.select_one("img.product-image-photo, img")
                    if not name_el or not price_el:
                        continue
                    name = (name_el.get_text(" ", strip=True) or name_el.get("title") or "").strip()
                    raw_p = price_el.get("data-price-amount") or price_el.get_text(" ", strip=True)
                    sp = safe_price(raw_p)
                    img = (img_el.get("src") or img_el.get("data-src") or "") if img_el else ""
                    if name and sp and not is_bad_item(name):
                        items.append({"name": name, "price": sp, "image": img})
            except Exception:
                pass

    seen = set()
    uniq = []
    for it in items:
        k = norm(it["name"])
        if k and k not in seen and not is_bad_item(it["name"]):
            seen.add(k)
            uniq.append(it)
    return uniq

def main():
    session = requests.Session()
    session.headers.update(HEADERS)

    # Load prices.csv (UTF-8 BOM safe)
    with open(PRICES_CSV, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    before_rows = len(rows)
    print(f"BEFORE_ROWS={before_rows} COLS={len(fieldnames)}")

    # Load images.json
    with open(IMAGES_JSON, encoding="utf-8") as f:
        img_data = json.load(f)
    images_map = img_data.get("images", {}) if isinstance(img_data, dict) else {}

    # Build normalized lookup for existing rows
    existing_by_norm = {}
    max_id = 0
    for r in rows:
        rid = (r.get("id") or "").strip()
        m = re.match(r"p(\d+)", rid)
        if m:
            max_id = max(max_id, int(m.group(1)))
        for col in ("name", "en", "ar", "product"):
            if col in r and r[col]:
                existing_by_norm[norm(r[col])] = r

    def find_col(candidates):
        for c in candidates:
            if c in fieldnames:
                return c
        return None

    # Fetch all 3 stores
    stores_config = [
        ("Bahrain Pride", fetch_bahrain_pride, ["بحرين برايد", "Bahrain Pride"]),
        ("Al Jazira", fetch_al_jazira, ["سوبرماركت الجزيرة", "الجزيرة", "Al Jazira"]),
        ("Alosra", fetch_alosra, ["أسواق الأسرة", "الأسرة", "Alosra"]),
    ]

    total_new = 0
    total_prices_filled = 0
    total_photos_filled = 0
    added_log = []

    for label, fn, col_cands in stores_config:
        col = find_col(col_cands)
        try:
            found = fn(session)
        except Exception as e:
            print(f"STORE_ERROR {label}: {e}")
            found = []

        store_new = 0
        store_price = 0
        store_photo = 0

        for it in found:
            k = norm(it["name"])
            if not k:
                continue
            if k in existing_by_norm:
                row = existing_by_norm[k]
                rid = (row.get("id") or "").strip()
                # Fill missing price for matching store column
                if col and not (row.get(col) or "").strip():
                    row[col] = f"{it['price']:.3f}"
                    store_price += 1
                    total_prices_filled += 1
                # Fill missing photo
                if rid and is_good_img(it.get("image", "")) and not images_map.get(rid):
                    images_map[rid] = it["image"]
                    store_photo += 1
                    total_photos_filled += 1
            else:
                # Add new product if store column exists and under caps
                if col and store_new < MAX_NEW_PER_STORE and total_new < MAX_TOTAL_NEW:
                    max_id += 1
                    nid = f"p{max_id}"
                    cat = classify(it["name"])
                    new_row = {fn_col: "" for fn_col in fieldnames}
                    if "id" in new_row:
                        new_row["id"] = nid
                    if "name" in new_row:
                        new_row["name"] = it["name"]
                    if "en" in new_row:
                        new_row["en"] = it["name"]
                    if "category" in new_row:
                        new_row["category"] = cat
                    elif "cat" in new_row:
                        new_row["cat"] = cat
                    new_row[col] = f"{it['price']:.3f}"
                    rows.append(new_row)
                    existing_by_norm[k] = new_row
                    if is_good_img(it.get("image", "")):
                        images_map[nid] = it["image"]
                        store_photo += 1
                        total_photos_filled += 1
                    store_new += 1
                    total_new += 1
                    added_log.append(f"+ {nid} | {label} | {it['price']:.3f} BHD | {cat} | {it['name'][:55]}")

        print(f"STORE {label:14s} | col={col or 'NONE':18s} | parsed={len(found):3d} | new={store_new} | prices_filled={store_price} | photos_filled={store_photo}")

    for line in added_log:
        print(line)

    # Save prices.csv (preserve UTF-8 BOM)
    with open(PRICES_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Save images.json
    if isinstance(img_data, dict):
        # wf-save-img-guard
        _wf_bad_re = re.compile(r"(?:placeholder|no[-_]?image|default|logo|blank|banner|promo|offer|poster|collage|lifestyle|family[-_]?pack[-_]?banner|loader|spinner|data:image|[-_](?:[2-9]|10)\.(?:jpg|jpeg|png|webp))", re.I)
        images_map = {k: v for k, v in images_map.items() if isinstance(v, str) and not _wf_bad_re.search(v)}
        img_data["images"] = images_map
        img_data["count"] = len(images_map)
        img_data["updated_at"] = datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(IMAGES_JSON, "w", encoding="utf-8") as f:
            json.dump(img_data, f, ensure_ascii=False, indent=2)

    print(f"AFTER_ROWS={len(rows)} TOTAL_NEW={total_new} TOTAL_PRICES_FILLED={total_prices_filled} TOTAL_PHOTOS_FILLED={total_photos_filled} IMAGES_COUNT={len(images_map)}")
    print("DISCOVER_3_STORES_OK")

if __name__ == "__main__":
    main()
