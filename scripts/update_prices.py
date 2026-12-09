import csv
import os
import random
import time
from re import DOTALL, IGNORECASE, search as rx_search, sub as rx_sub
from urllib.request import Request, urlopen

CSV_PATH = os.path.join(os.path.dirname(__file__), '..', 'prices.csv')

HTML_SOURCES = [
    ("p1", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Tilda.{0,220}?(\d+\.\d{2,3})"),
    ("p27", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Sandwich\s*Bread.{0,220}?(\d+\.\d{2,3})"),
    ("p101", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Local\s*Tomato.{0,220}?(\d+\.\d{2,3})"),
    ("p102", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Red\s*Indian\s*Onion.{0,220}?(\d+\.\d{2,3})"),
    ("p103", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Potato.{0,220}?(\d+\.\d{2,3})"),
    ("p104", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Small\s*Cucumber.{0,220}?(\d+\.\d{2,3})"),
    ("p105", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Carrots.{0,220}?(\d+\.\d{2,3})"),
    ("p106", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Green\s*Capsicum.{0,220}?(\d+\.\d{2,3})"),
    ("p108", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Eggplant.{0,220}?(\d+\.\d{2,3})"),
    ("p111", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Cabbage\s*White.{0,220}?(\d+\.\d{2,3})"),
    ("p112", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Cauliflower.{0,220}?(\d+\.\d{2,3})"),
    ("p114", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Garlic.{0,220}?(\d+\.\d{2,3})"),
    ("p115", "الأسرة أونلاين", "https://www.alosraonline.com/vegetables.html", r"Ginger.{0,220}?(\d+\.\d{2,3})"),
    ("p107", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Lemon.{0,220}?(\d+\.\d{2,3})"),
    ("p117", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Banana.{0,220}?(\d+\.\d{2,3})"),
    ("p124", "الأسرة أونلاين", "https://www.alosraonline.com/", r"Watermelon.{0,220}?(\d+\.\d{2,3})"),
]

PW_SOURCES = [
    ("سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/AFIA/", [
        ("p4", r"Afia.{0,180}?(\d+\.\d{2,3})"),
    ]),
    ("سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/HEINZ/", [
        ("p31", r"Heinz.{0,180}?(\d+\.\d{2,3})"),
    ]),
    ("سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/ALMARAI/", [
        ("p36", r"Almarai.{0,180}?(\d+\.\d{2,3})"),
    ]),
    ("سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/SADIA/", [
        ("p56", r"Sadia.{0,180}?(\d+\.\d{2,3})"),
    ]),
    ("سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/TIDE/", [
        ("p86", r"Tide.{0,180}?(\d+\.\d{2,3})"),
    ]),
    ("سوبر ماركت الجزيرة", "https://www.aljazirasupermarkets.com/brand/FAIRY/", [
        ("p89", r"Fairy.{0,180}?(\d+\.\d{2,3})"),
    ]),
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
        print(f"SAME [{source_tag}] {pid} {store}: {new_val:.3f}")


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
                time.sleep(random.uniform(2.0, 3.5))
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
                    page.goto(url, wait_until='networkidle', timeout=30000)
                    page.wait_for_timeout(random.randint(3500, 5500))
                    body_text = page.inner_text('body')
                    print(f"PW_PAGE {store} len={len(body_text)}")
                    matched_here = 0
                    for pid, pat in items:
                        m = rx_search(pat, body_text, IGNORECASE | DOTALL)
                        if m:
                            apply_price(by_id, pid, store, float(m[1]), 'PW', stats)
                            matched_here += 1
                        else:
                            stats['miss'] += 1
                    if matched_here == 0:
                        sample = rx_sub(r'\s+', ' ', body_text)[:200]
                        print(f"PW_SAMPLE {store}: {sample}")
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
