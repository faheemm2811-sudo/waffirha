#!/usr/bin/env python3
"""One-shot Playwright API sniffer for all 6 Bahrain online grocery sites ($0, read-only).

Opens each store in headless Chromium, executes JavaScript, counts real rendered BD/BHD prices,
and logs the exact backend JSON/GraphQL API endpoints that return live product prices.
"""
import re
import time
from playwright.sync_api import sync_playwright

STORES = [
    ("Lulu_BH", "https://gcc.luluhypermarket.com/en-bh/grocery/"),
    ("Alosra_BH", "https://www.alosraonline.com/alosra-savers.html"),
    ("Ansar_BH", "https://www.ansargallery.bh/en/promotions"),
    ("Ramez_BH", "https://ramezshopping.com/bh"),
    ("BahrainPride_BH", "https://bahrainpride.com/d/6"),
    ("HyperMax_BH", "https://www.hypermax.com.bh/mafbhr/en"),
]

PRICE_KEY_RE = re.compile(r'"(?:price|final_price|special_price|sale_price|unit_price|priceCurrency)"', re.I)
BD_TEXT_RE = re.compile(r'(?:\bBHD\b|\bBD\b)\s*\d+(?:\.\d{1,3})?|\d+\.\d{3}\s*(?:\bBHD\b|\bBD\b)', re.I)
SKIP_URL_RE = re.compile(
    r'(google|analytics|gtag|facebook|fbevents|tiktok|hotjar|clarity|sentry|cloudflare|doubleclick|fonts\.|static/|assets/)',
    re.I,
)


def probe_store(browser, name, url):
    context = browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        viewport={"width": 1280, "height": 800},
        locale="en-BH",
    )
    page = context.new_page()
    api_hits = []
    seen_apis = set()

    def on_response(resp):
        try:
            rurl = resp.url
            if resp.status != 200 or SKIP_URL_RE.search(rurl):
                return
            ctype = (resp.headers.get("content-type") or "").lower()
            is_json = "json" in ctype or "graphql" in rurl.lower() or "/api/" in rurl.lower()
            if not is_json:
                return
            text = resp.text()
            if not text or len(text) < 40:
                return
            if PRICE_KEY_RE.search(text) or ("bhd" in text.lower() and re.search(r"\d+\.\d{2,3}", text)):
                key = rurl.split("?")[0][:120]
                if key in seen_apis:
                    return
                seen_apis.add(key)
                pm = re.search(r'"(?:price|final_price|special_price|sale_price|unit_price)"\s*:\s*["\{]?([^"\}\s,]{1,25})', text, re.I)
                sample = pm.group(1) if pm else "bhd_hit"
                api_hits.append((resp.status, len(text), rurl[:140], sample))
        except Exception:
            pass

    page.on("response", on_response)
    t0 = time.time()
    status = 0
    bd_count = 0
    sample_bd = []
    title = "-"
    err_msg = None

    try:
        res = page.goto(url, wait_until="domcontentloaded", timeout=25000)
        status = res.status if res else 0
        page.wait_for_timeout(5500)
        try:
            title = (page.title() or "-")[:45]
        except Exception:
            pass
        try:
            body_text = page.inner_text("body")
            matches = BD_TEXT_RE.findall(body_text or "")
            bd_count = len(matches)
            sample_bd = [m.strip() for m in matches[:4]]
        except Exception:
            pass
    except Exception as e:
        err_msg = f"{type(e).__name__}: {str(e)[:80]}"
    finally:
        try:
            context.close()
        except Exception:
            pass

    elapsed = time.time() - t0
    if err_msg:
        print(f"STORE {name} | ERR ({elapsed:.1f}s) | {err_msg} | apis={len(api_hits)}")
    else:
        print(
            f"STORE {name} | HTTP {status} | {elapsed:.1f}s | "
            f"bd_rendered={bd_count} {sample_bd} | apis={len(api_hits)} | title={title}"
        )
    for st, sz, aurl, samp in api_hits[:3]:
        print(f"  API [{st}] {sz}B sample={samp} | {aurl}")


def main():
    print("=== WAFFIRHA PLAYWRIGHT API SNIFFER ===")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        try:
            for name, url in STORES:
                probe_store(browser, name, url)
        finally:
            browser.close()
    print("=== DONE ===")


if __name__ == "__main__":
    main()
