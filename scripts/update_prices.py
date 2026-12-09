import csv
import os
import random
import time
from re import IGNORECASE, findall, search as rx_search
from urllib.request import Request, urlopen

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'prices.csv')

HTML_SOURCES = [
    ("p1", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Tilda\s+Original\s+Basmati\s+Rice\s+5kg.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p27", "الأسرة أونلاين", "https://www.alosraonline.com/", r"White\s+Sandwich\s+Bread\s+600g.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p101", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Fresh\s+Local\s+Tomato.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p102", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Fresh\s+Red\s+Indian\s+Onion.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p103", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Potato\s+M\.E.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p104", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Fresh\s+Small\s+Cucumber.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p105", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Carrots.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p106", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Green\s+Capsicum.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p108", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Fresh\s+Eggplant.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p111", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Cabbage\s+White.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p112", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Cauliflower.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p114", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Garlic\s+China.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p115", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Fresh\s+Ginger.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p107", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Fresh\s+Lemon.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p117", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Banana.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p124", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Watermelon.{0,180}?BD\s*(\d+\.\d{2,3})"),
    ("p4", "سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AFIA/", r"BHD\s*(\d+\.\d{2,3})"),
    ("p31", "سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/HEINZ/", r"BHD\s*(\d+\.\d{2,3})"),
    ("p36", "سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/ALMARAI/", r"BHD\s*(\d+\.\d{2,3})"),
    ("p56", "سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/SADIA/", r"BHD\s*(\d+\.\d{2,3})"),
    ("p86", "سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TIDE/", r"BHD\s*(\d+\.\d{2,3})"),
    ("p89", "سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/FAIRY/", r"BHD\s*(\d+\.\d{2,3})"),
]

PW_SOURCES = [
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/grocery-food-cupboard-rice-pasta-noodles-rice/", [
        ("p1", r"Tilda[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
        ("p2", r"Abu\s*Kass[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
        ("p3", r"Sunwhite[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/Online-Exclusive/c/CPBHN037/", [
        ("p131", r"Al\s*Walimah[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
        ("p52", r"White\s*Egg[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
        ("p56", r"Sadia\s*Chicken[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Afia", [
        ("p4", r"Afia[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Noor", [
        ("p5", r"Noor[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Al%20Osra", [
        ("p10", r"Fine\s*Sugar[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Saudia", [
        ("p16", r"Tomato\s*Paste[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Almarai", [
        ("p36", r"UHT[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Nido", [
        ("p38", r"Nido[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("لولو هايبرماركت", "https://gcc.luluhypermarket.com/en-bh/list?attributes_brand=Tide", [
        ("p86", r"Tide[^0-9]{0,140}?(\d+\.\d{2,3})\s*BHD"),
    ]),
    ("نستو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/nesto-441/products/38/rice", [
        ("p1", r"Tilda"),
        ("p2", r"Abu\s*Kass"),
        ("p3", r"Sunwhite"),
    ]),
    ("نستو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/nesto-441/products/60/sugar-sweetener", [
        ("p10", r"Al\s*Osra"),
    ]),
    ("نستو هايبرماركت", "https://d4donline.com/en/bahrain/bahrain/offers/nesto-441/products/39/oil-ghee", [
        ("p4", r"Afia"),
        ("p5", r"Noor"),
        ("p6", r"Rahma"),
    ]),
]


def fetch_html(url):
    req = Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
    with urlopen(req, timeout=15) as resp:
        return getattr(resp, 'read')().decode('utf-8', errors='ignore')


def is_sane_price(old_val, new_val):
    if new_val < 0.050 or new_val > 40.000:
        return False
    if old_val > 0 and (new_val > old_val * 3.0 or new_val < old_val * 0.3):
        return False
    return True


def apply_price(by_id, pid, store, new_val, source_tag):
    if pid not in by_id or store not in by_id[pid]:
        return 0
    try:
        old_val = float(by_id[pid][store] or 0)
    except Exception:
        old_val = 0.0
    if not is_sane_price(old_val, new_val):
        print(f"SKIP_SANITY {pid} {store}: old={old_val:.3f} new={new_val:.3f}")
        return 0
    if abs(old_val - new_val) > 0.0005:
        by_id[pid][store] = f"{new_val:.3f}"
        print(f"UPDATED [{source_tag}] {pid} {store}: {old_val:.3f} -> {new_val:.3f}")
        return 1
    return 0


def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []

    by_id = {r['id']: r for r in rows}
    cache = {}
    updated = 0

    for pid, store, url, pattern in HTML_SOURCES:
        if url not in cache:
            try:
                cache[url] = fetch_html(url)
                time.sleep(random.uniform(2.0, 4.5))
            except Exception as exc:
                print(f"HTML_ERR {url}: {exc}")
                cache[url] = ''
        html = cache[url]
        if not html:
            continue
        m = rx_search(pattern, html, IGNORECASE)
        if m:
            try:
                updated += apply_price(by_id, pid, store, float(m[1]), 'HTML')
            except Exception:
                pass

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
                    page.wait_for_timeout(random.randint(4000, 7500))
                    body_text = page.inner_text('body')
                    html_text = page.content()
                    combined = body_text + "\n" + html_text
                    if 'd4donline.com' in url:
                        for pid, kw in items:
                            m = rx_search(kw + r'.{0,140}?BHD\s*(\d+\.\d{2,3})', combined, IGNORECASE)
                            if m:
                                updated += apply_price(by_id, pid, store, float(m[1]), 'PW-D4D')
                    else:
                        for pid, pat in items:
                            m = rx_search(pat, combined, IGNORECASE)
                            if m:
                                updated += apply_price(by_id, pid, store, float(m[1]), 'PW')
                except Exception as exc:
                    print(f"PW_ERR {url}: {exc}")
            browser.close()
    except Exception as exc:
        print(f"PLAYWRIGHT_UNAVAILABLE: {exc}")

    if updated > 0 and fields:
        with open(CSV_PATH, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print(f"Total updated prices: {updated}")


if __name__ == '__main__':
    main()
