import base64
import csv
import json
import os
import random
import time
from re import DOTALL, IGNORECASE, search as rx_search, sub as rx_sub
from urllib.request import Request, urlopen

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'prices.csv')

HTML_SOURCES = [
    ("p1", "أسواق الأسرة", "https://www.alosraonline.com/", r"Tilda.{0,220}?(\d+\.\d{2,3})"),
    ("p27", "أسواق الأسرة", "https://www.alosraonline.com/", r"Sandwich\s*Bread.{0,220}?(\d+\.\d{2,3})"),
    ("p101", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Local\s*Tomato.{0,220}?(\d+\.\d{2,3})"),
    ("p102", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Red\s*Indian\s*Onion.{0,220}?(\d+\.\d{2,3})"),
    ("p103", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Potato.{0,220}?(\d+\.\d{2,3})"),
    ("p104", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Small\s*Cucumber.{0,220}?(\d+\.\d{2,3})"),
    ("p105", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Carrots.{0,220}?(\d+\.\d{2,3})"),
    ("p106", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Green\s*Capsicum.{0,220}?(\d+\.\d{2,3})"),
    ("p108", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Eggplant.{0,220}?(\d+\.\d{2,3})"),
    ("p111", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Cabbage\s*White.{0,220}?(\d+\.\d{2,3})"),
    ("p112", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Cauliflower.{0,220}?(\d+\.\d{2,3})"),
    ("p114", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Garlic.{0,220}?(\d+\.\d{2,3})"),
    ("p115", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Ginger.{0,220}?(\d+\.\d{2,3})"),
    ("p116", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Coriander.{0,220}?(\d+\.\d{2,3})"),
    ("p107", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Lemon.{0,220}?(\d+\.\d{2,3})"),
    ("p117", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Banana.{0,220}?(\d+\.\d{2,3})"),
    ("p124", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Watermelon.{0,220}?(\d+\.\d{2,3})"),
    ("p125", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Melon.{0,220}?(\d+\.\d{2,3})"),
    ("p127", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Strawberry.{0,220}?(\d+\.\d{2,3})"),
]

PW_SOURCES = [
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TILDA/", [("p1", r"Tilda.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AFIA/", [("p4", r"Afia.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/NOOR/", [("p5", r"Noor.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/QUAKER/", [("p21", r"Quaker.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/GOODY/", [("p23", r"Tuna.{0,180}?(\d+\.\d{2,3})"), ("p26", r"Peanut\s*Butter.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/HEINZ/", [("p31", r"Heinz.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/MAGGI/", [("p35", r"Maggi.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PUCK/", [("p43", r"Cream\s*Cheese.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/KRAFT/", [("p44", r"Cheddar.{0,180}?(\d+\.\d{2,3})"), ("p47", r"Cream\s*Cheese.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/SADIA/", [("p56", r"Sadia.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/LIPTON/", [("p74", r"Lipton.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/NESCAFE/", [("p76", r"Nescafe.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PEPSI/", [("p82", r"Pepsi.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TIDE/", [("p86", r"Tide.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/ARIEL/", [("p87", r"Ariel.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/DOWNY/", [("p88", r"Downy.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/FAIRY/", [("p89", r"Fairy.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/CLOROX/", [("p90", r"Clorox.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/DETTOL/", [("p91", r"Dettol.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/KLEENEX/", [("p93", r"Kleenex.{0,180}?(\d+\.\d{2,3})")]),
]

FLYER_SOURCES = [
    ("نستو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/nesto-441"),
    ("لولو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/lulu-hypermarket-4"),
    ("رامز هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/ramez-224"),
]


def clean_html_text(html):
    txt = rx_sub(r'<script[^>]*>.*?</script>', ' ', html, flags=IGNORECASE | DOTALL)
    txt = rx_sub(r'<style[^>]*>.*?</style>', ' ', txt, flags=IGNORECASE | DOTALL)
    txt = rx_sub(r'<[^>]+>', ' ', txt)
    return rx_sub(r'\s+', ' ', txt)


def fetch_bytes(url):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    with urlopen(req, timeout=20) as resp:
        return getattr(resp, 'read')()


def is_sane_price(old_val, new_val):
    if new_val < 0.050 or new_val > 40.000:
        return False
    if old_val > 0 and (new_val > old_val * 3.0 or new_val < old_val * 0.3):
        return False
    return True


def apply_price(by_id, pid, store, new_val, source_tag, stats):
    if pid not in by_id or store not in by_id[pid]:
        return
    try:
        old_val = float(by_id[pid][store] or 0)
    except Exception:
        old_val = 0.0
    if not is_sane_price(old_val, new_val):
        print(f"SKIP_SANITY {pid} {store}: old={old_val:.3f} new={new_val:.3f}")
        return
    if abs(old_val - new_val) > 0.0005:
        by_id[pid][store] = f"{new_val:.3f}"
        stats['updated'] += 1
        print(f"UPDATED [{source_tag}] {pid} {store}: {old_val:.3f} -> {new_val:.3f}")
    else:
        stats['same'] += 1


def discover_gemini_model(api_key):
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    try:
        with urlopen(Request(url), timeout=15) as resp:
            data = json.loads(getattr(resp, 'read')().decode('utf-8', errors='ignore'))
        models = [
            m['name'].replace('models/', '')
            for m in data.get('models', [])
            if 'generateContent' in m.get('supportedGenerationMethods', [])
            and 'tts' not in m['name'].lower()
            and 'audio' not in m['name'].lower()
            and 'image' not in m['name'].lower()
        ]
        if 'gemini-flash-latest' in models:
            return 'gemini-flash-latest'
        for m in models:
            if 'flash' in m.lower() and 'lite' not in m.lower():
                return m
        return models[0] if models else 'gemini-flash-latest'
    except Exception as e:
        print("GEMINI_LIST_ERR:", e)
        return 'gemini-flash-latest'


def call_gemini_flyer(api_key, model_name, img_bytes, catalog_text):
    b64 = base64.b64encode(img_bytes).decode('ascii')
    prompt = (
        "Extract grocery item prices in Bahraini Dinar (BHD) from this supermarket flyer image. "
        "Match ONLY when BOTH the brand/product AND pack size/weight clearly match an item in this list:\n"
        + catalog_text
        + "\nReturn ONLY a valid JSON array of objects like [{\"id\":\"p1\",\"price\":4.990}]. "
        "If nothing matches with high confidence, return []."
    )
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/jpeg", "data": b64}}
            ]
        }]
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    req = Request(url, data=json.dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
    with urlopen(req, timeout=45) as resp:
        raw = getattr(resp, 'read')().decode('utf-8', errors='ignore')
    data = json.loads(raw)
    txt = data['candidates'][0]['content']['parts'][0]['text'].strip()
    m = rx_search(r'\[.*\]', txt, DOTALL)
    return json.loads(m[0]) if m else []


def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []

    by_id = {r['id']: r for r in rows}
    catalog_text = "\n".join(f"{r['id']}: {r['name_en']} ({r['name_ar']})" for r in rows[:140])
    cache = {}
    stats = {'updated': 0, 'same': 0, 'miss': 0}

    for pid, store, url, pattern in HTML_SOURCES:
        if url not in cache:
            try:
                raw = fetch_bytes(url).decode('utf-8', errors='ignore')
                cache[url] = clean_html_text(raw)
                time.sleep(random.uniform(1.5, 2.5))
            except Exception as exc:
                print(f"HTML_ERR {url}: {exc}")
                cache[url] = ''
        txt = cache[url]
        if not txt:
            continue
        m = rx_search(pattern, txt, IGNORECASE | DOTALL)
        if m:
            try:
                apply_price(by_id, pid, store, float(m[1]), 'HTML', stats)
            except Exception:
                stats['miss'] += 1
        else:
            stats['miss'] += 1

    api_key = os.environ.get('GEMINI_API_KEY', '').strip()

    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
                locale='en-BH'
            )
            page = context.new_page()

            for store, url, items in PW_SOURCES:
                try:
                    page.goto(url, wait_until='domcontentloaded', timeout=25000)
                    page.wait_for_timeout(random.randint(3000, 4200))
                    body_text = page.inner_text('body')
                    for pid, pat in items:
                        m = rx_search(pat, body_text, IGNORECASE | DOTALL)
                        if m:
                            apply_price(by_id, pid, store, float(m[1]), 'PW', stats)
                        else:
                            stats['miss'] += 1
                except Exception as exc:
                    print(f"PW_ERR {url}: {exc}")

            if api_key:
                model_name = discover_gemini_model(api_key)
                print("USING_GEMINI_MODEL:", model_name)
                for store, url in FLYER_SOURCES:
                    try:
                        page.goto(url, wait_until='domcontentloaded', timeout=25000)
                        page.wait_for_timeout(4500)
                        page.evaluate("window.scrollBy(0, 600)")
                        page.wait_for_timeout(1500)
                        imgs = page.eval_on_selector_all(
                            'img',
                            "els => els.map(e => ({src: e.currentSrc || e.src || '', w: e.naturalWidth || 0})).filter(x => x.w >= 250 && x.src.startsWith('http')).map(x => x.src)"
                        )
                        unique_imgs = list(dict.fromkeys(imgs))[:3]
                        print(f"FLYER_IMGS {store}: found={len(unique_imgs)}")
                        for img_url in unique_imgs:
                            try:
                                img_bytes = fetch_bytes(img_url)
                            except Exception as iexc:
                                print(f"IMG_ERR {store}: {iexc}")
                                continue
                            try:
                                matches = call_gemini_flyer(api_key, model_name, img_bytes, catalog_text)
                                print(f"GEMINI_MATCH {store}: count={len(matches)}")
                                for item in matches:
                                    apply_price(by_id, str(item.get('id', '')), store, float(item.get('price', 0)), 'GEMINI', stats)
                                time.sleep(6)
                            except Exception as gexc:
                                print(f"GEMINI_ERR {store}: {gexc}")
                    except Exception as exc:
                        print(f"FLYER_ERR {url}: {exc}")

            browser.close()
    except Exception as exc:
        print(f"PLAYWRIGHT_UNAVAILABLE: {exc}")

    if stats['updated'] > 0 and fields:
        with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print(f"SUMMARY updated={stats['updated']} same={stats['same']} miss={stats['miss']}")


if __name__ == '__main__':
    main()
