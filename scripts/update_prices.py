import csv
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
    ("p109", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"(?:Zucchini|Marrow).{0,220}?(\d+\.\d{2,3})"),
    ("p110", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Iceberg\s*Lettuce.{0,220}?(\d+\.\d{2,3})"),
    ("p111", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Cabbage\s*White.{0,220}?(\d+\.\d{2,3})"),
    ("p112", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Cauliflower.{0,220}?(\d+\.\d{2,3})"),
    ("p113", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Okra.{0,220}?(\d+\.\d{2,3})"),
    ("p114", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Garlic.{0,220}?(\d+\.\d{2,3})"),
    ("p115", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Ginger.{0,220}?(\d+\.\d{2,3})"),
    ("p116", "أسواق الأسرة", "https://www.alosraonline.com/vegetables.html", r"Coriander.{0,220}?(\d+\.\d{2,3})"),
    ("p107", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Lemon.{0,220}?(\d+\.\d{2,3})"),
    ("p117", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Banana.{0,220}?(\d+\.\d{2,3})"),
    ("p118", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Royal\s*Gala.{0,220}?(\d+\.\d{2,3})"),
    ("p119", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Granny\s*Smith.{0,220}?(\d+\.\d{2,3})"),
    ("p120", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Valencia\s*Orange.{0,220}?(\d+\.\d{2,3})"),
    ("p121", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Mandarin.{0,220}?(\d+\.\d{2,3})"),
    ("p122", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Grapes.{0,220}?(\d+\.\d{2,3})"),
    ("p123", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Pomegranate.{0,220}?(\d+\.\d{2,3})"),
    ("p124", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Watermelon.{0,220}?(\d+\.\d{2,3})"),
    ("p125", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Melon.{0,220}?(\d+\.\d{2,3})"),
    ("p127", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Strawberry.{0,220}?(\d+\.\d{2,3})"),
    ("p128", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Avocado.{0,220}?(\d+\.\d{2,3})"),
    ("p129", "أسواق الأسرة", "https://www.alosraonline.com/fruits.html", r"Kiwi.{0,220}?(\d+\.\d{2,3})"),
]

PW_SOURCES = [
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TILDA/", [("p1", r"Tilda.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AFIA/", [("p4", r"Afia.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/NOOR/", [("p5", r"Noor.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/QUAKER/", [("p21", r"Quaker.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/GOODY/", [("p23", r"Tuna.{0,180}?(\d+\.\d{2,3})"), ("p26", r"Peanut\s*Butter.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/HEINZ/", [("p31", r"Heinz.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/MAGGI/", [("p35", r"Maggi.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/PUCK/", [("p43", r"Cream\s*Cheese.{0,180}?(\d+\.\d{2,3})"), ("p50", r"Thick\s*Cream.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/KRAFT/", [("p44", r"Cheddar.{0,180}?(\d+\.\d{2,3})"), ("p47", r"Cream\s*Cheese.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/LURPAK/", [("p49", r"Lurpak.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/SADIA/", [("p56", r"Sadia.{0,180}?(\d+\.\d{2,3})")]),
    ("سوبرماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AMERICANA/", [("p62", r"Nuggets.{0,180}?(\d+\.\d{2,3})"), ("p63", r"Chicken\s*Burger.{0,180}?(\d+\.\d{2,3})")]),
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


def clean_html_text(html):
    txt = rx_sub(r'<script[^>]*>.*?</script>', ' ', html, flags=IGNORECASE | DOTALL)
    txt = rx_sub(r'<style[^>]*>.*?</style>', ' ', txt, flags=IGNORECASE | DOTALL)
    txt = rx_sub(r'<[^>]+>', ' ', txt)
    return rx_sub(r'\s+', ' ', txt)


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


def main():
    with open(CSV_PATH, 'r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
        fields = list(rows[0].keys()) if rows else []

    by_id = {r['id']: r for r in rows}
    cache = {}
    stats = {'updated': 0, 'same': 0, 'miss': 0}

    for pid, store, url, pattern in HTML_SOURCES:
        if url not in cache:
            try:
                raw = fetch_html(url)
                cache[url] = clean_html_text(raw)
                print(f"HTML_OK {url} text_len={len(cache[url])}")
                time.sleep(random.uniform(1.5, 3.0))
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
                    page.goto(url, wait_until='networkidle', timeout=25000)
                    page.wait_for_timeout(random.randint(2500, 3800))
                    body_text = page.inner_text('body')
                    for pid, pat in items:
                        m = rx_search(pat, body_text, IGNORECASE | DOTALL)
                        if m:
                            apply_price(by_id, pid, store, float(m[1]), 'PW', stats)
                        else:
                            stats['miss'] += 1
                except Exception as exc:
                    print(f"PW_ERR {url}: {exc}")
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
