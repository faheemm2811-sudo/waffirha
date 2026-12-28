import datetime
import json
import re
import requests
from bs4 import BeautifulSoup

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/json,text/html,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

BAD_IMG_HINTS = ["placeholder", "no-image", "no_image", "default", "logo", "blank", "loader"]
RAW_OFFERS_FILE = "raw_offers.json"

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

def clean_img(url):
    if not url or not isinstance(url, str):
        return ""
    u = url.strip()
    if not u.startswith("http"):
        return ""
    low = u.lower()
    if any(h in low for h in BAD_IMG_HINTS):
        return ""
    return u

def collect_ansar(session, now_iso):
    offers = []
    api_url = "https://www.ansargallery.bh/api/en/products/search"
    queries = [
        "milk", "cheese", "butter", "labneh", "bread", "rice",
        "pasta", "tuna", "oil", "sugar", "chicken", "coffee",
        "tea", "juice", "water", "biscuit", "chips", "detergent",
        "shampoo", "baby"
    ]
    for q in queries:
        try:
            r = session.post(api_url, json={"query": q, "page": 1, "limit": 40}, timeout=15)
            if r.status_code != 200:
                continue
            data = r.json()
            # Handle common Ansar response shapes
            items = (
                data.get("products")
                or (data.get("data") or {}).get("products")
                or (data.get("data") or {}).get("items")
                or (data.get("items") if isinstance(data.get("items"), list) else [])
                or []
            )
            for it in items:
                if not isinstance(it, dict):
                    continue
                name = (it.get("name") or it.get("title") or it.get("en_name") or "").strip()
                raw_p = (
                    it.get("special_price") or it.get("sale_price")
                    or it.get("discount_price") or it.get("price")
                )
                price = safe_price(raw_p)
                if not name or not price:
                    continue
                barcode = str(it.get("barcode") or it.get("ean") or it.get("upc") or it.get("sku") or "").strip()
                if not re.match(r"^\d{8,14}$", barcode):
                    barcode = ""
                img = it.get("image") or it.get("image_url") or it.get("thumbnail") or ""
                if isinstance(img, dict):
                    img = img.get("url") or img.get("src") or ""
                if isinstance(img, str) and img.startswith("/"):
                    img = "https://www.ansargallery.bh" + img
                offers.append({
                    "store": "Ansar Gallery",
                    "col": "أنصار جاليري",
                    "name": name,
                    "price": price,
                    "barcode": barcode,
                    "image": clean_img(img),
                    "source_url": api_url,
                    "fetched_at": now_iso,
                })
        except Exception as e:
            print(f"ANSAR warn [{q}]: {e}")
    return offers

def collect_alosra(session, now_iso):
    offers = []
    # Balanced Magento 2 category pages across store departments
    urls = [
        "https://www.alosraonline.com/fresh-chilled/dairy-eggs.html",
        "https://www.alosraonline.com/fresh-chilled/yoghurt.html",
        "https://www.alosraonline.com/bakery/bread-rolls.html",
        "https://www.alosraonline.com/food-cupboard/rice-pulses.html",
        "https://www.alosraonline.com/food-cupboard/pasta-spaghetti-noodles.html",
        "https://www.alosraonline.com/food-cupboard/oils-vinegars.html",
        "https://www.alosraonline.com/food-cupboard/tins-cans-packets.html",
        "https://www.alosraonline.com/food-cupboard/biscuits.html",
        "https://www.alosraonline.com/food-cupboard/cereals.html",
        "https://www.alosraonline.com/beverages/water.html",
        "https://www.alosraonline.com/beverages/juices.html",
        "https://www.alosraonline.com/beverages/coffee.html",
        "https://www.alosraonline.com/household/laundry-detergents.html",
        "https://www.alosraonline.com/health-beauty-personal-care/hair-care.html",
        "https://www.alosraonline.com/baby-care/diapers-wipes.html",
    ]
    for url in urls:
        try:
            r = session.get(url, timeout=20)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            for card in soup.select(".product-item, .product-item-info"):
                name_el = card.select_one(".product-item-link, .product-item-name a, a[title]")
                price_el = card.select_one(".special-price [data-price-amount], [data-price-amount], .special-price .price, .price")
                img_el = card.select_one("img.product-image-photo, img")
                if not name_el or not price_el:
                    continue
                name = (name_el.get_text(" ", strip=True) or name_el.get("title") or "").strip()
                raw_p = price_el.get("data-price-amount") or price_el.get_text(" ", strip=True)
                price = safe_price(raw_p)
                if not name or not price:
                    continue
                img = (img_el.get("src") or img_el.get("data-src") or "") if img_el else ""
                offers.append({
                    "store": "Alosra",
                    "col": "أسواق الأسرة",
                    "name": name,
                    "price": price,
                    "barcode": "",
                    "image": clean_img(img),
                    "source_url": url,
                    "fetched_at": now_iso,
                })
        except Exception as e:
            print(f"ALOSRA warn [{url}]: {e}")
    return offers

def main():
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    session = requests.Session()
    session.headers.update(HEADERS)

    ansar = collect_ansar(session, now_iso)
    alosra = collect_alosra(session, now_iso)
    all_offers = ansar + alosra

    # Deduplicate within same (col, normalized name) keeping lowest valid price
    dedup = {}
    for o in all_offers:
        nk = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", o["name"].lower())).strip()
        key = (o["col"], nk)
        if key not in dedup or o["price"] < dedup[key]["price"]:
            dedup[key] = o

    final_offers = list(dedup.values())
    payload = {
        "updated_at": now_iso,
        "count": len(final_offers),
        "by_store": {
            "Ansar Gallery": sum(1 for o in final_offers if o["store"] == "Ansar Gallery"),
            "Alosra": sum(1 for o in final_offers if o["store"] == "Alosra"),
        },
        "offers": final_offers,
    }
    with open(RAW_OFFERS_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"COLLECTED_RAW_OFFERS={len(final_offers)} by_store={payload['by_store']}")

if __name__ == "__main__":
    main()
