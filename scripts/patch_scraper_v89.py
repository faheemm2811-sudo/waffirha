#!/usr/bin/env python3
"""
patch_scraper_v89.py
Fixes the 4 verified errors caught live in Waffirha Daily Price Sync #56 logs:
1. Removes the 4 dead 404 URLs from ALOSRA_CATEGORY_URLS
   (deals.html, mega-deals.html, deals-of-the-week.html, health-beauty.html).
2. Launches Playwright Chromium with args=["--disable-http2"]
   (fixes Hypermax net::ERR_HTTP2_PROTOCOL_ERROR).
3. Adds a 2-error circuit breaker on HYPERMAX_URLS so blocked runs stop fast.
4. Moves Megamart fetching into Playwright (fixes HTTP 403 Forbidden from urllib).

NEVER modifies prices.csv, index.html, electronics.html, or sw.js.
"""

from pathlib import Path

ROOT = Path(".")
UPD_PATH = ROOT / "scripts" / "update_prices.py"


def main() -> int:
    if not UPD_PATH.exists():
        print("ERROR: scripts/update_prices.py not found")
        return 1

    src = UPD_PATH.read_text(encoding="utf-8")
    orig = src
    changes = 0

    # 1. Remove 4 dead 404 Alosra URLs
    dead_urls = [
        '    "https://www.alosraonline.com/deals.html",\n',
        '    "https://www.alosraonline.com/mega-deals.html",\n',
        '    "https://www.alosraonline.com/deals-of-the-week.html",\n',
        '    "https://www.alosraonline.com/health-beauty.html",\n',
    ]
    for line in dead_urls:
        if line in src:
            src = src.replace(line, "", 1)
            changes += 1
            print(f"[ALOSRA] Removed dead 404 URL: {line.strip()}")

    # 2. Launch Playwright Chromium with --disable-http2
    old_launch = "browser = p.chromium.launch(headless=True)"
    new_launch = 'browser = p.chromium.launch(headless=True, args=["--disable-http2"])'
    if old_launch in src:
        src = src.replace(old_launch, new_launch, 1)
        changes += 1
        print('[PLAYWRIGHT] Enabled args=["--disable-http2"] for Chromium')
    elif "--disable-http2" in src:
        print("[PLAYWRIGHT] OK: --disable-http2 already enabled")

    # 3. Stop Hypermax loop after 2 consecutive errors (saves minutes)
    old_hm_block = """            for base_hm in HYPERMAX_URLS:
                max_pg = HYPERMAX_MAX_PAGES
                hm_pg = 0
                while hm_pg < max_pg:"""
    new_hm_block = """            hm_err_streak = 0
            for base_hm in HYPERMAX_URLS:
                if hm_err_streak >= 2:
                    print("HYPERMAX_STOP: 2 consecutive errors — skipping remaining Hypermax URLs.")
                    break
                max_pg = HYPERMAX_MAX_PAGES
                hm_pg = 0
                while hm_pg < max_pg:"""
    old_hm_except = """                    except Exception as exc:
                        print(f"HYPERMAX_ERR {url}: {exc}")
                        break"""
    new_hm_except = """                    except Exception as exc:
                        print(f"HYPERMAX_ERR {url}: {exc}")
                        hm_err_streak += 1
                        break"""
    if "hm_err_streak" not in src and old_hm_block in src and old_hm_except in src:
        src = src.replace(old_hm_block, new_hm_block, 1)
        src = src.replace(old_hm_except, new_hm_except, 1)
        changes += 1
        print("[HYPERMAX] Added 2-error circuit breaker")

    # 4. Move Megamart from urllib (HTTP 403) into Playwright
    old_mm_urllib = """    for pg in range(1, MEGAMART_PAGES + 1):
        url = f"https://megamart.bh/en/catalogue/?page={pg}"
        if url not in cache:
            try:
                raw = fetch_bytes(url).decode('utf-8', errors='ignore')
                cache[url] = extract_megamart_text(raw)
                time.sleep(random.uniform(0.5, 1.0))
            except Exception as exc:
                print(f"MEGAMART_ERR {url}: {exc}")
                cache[url] = ''
        if not cache[url]:
            break
        auto_match_text(cache[url], "ميغامارت", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)"""
    new_mm_skip = '    print("MEGAMART_DEFERRED: fetched via Playwright to avoid HTTP 403")'

    pw_anchor = "            for url in JAZIRA_EXTRA_URLS:"
    mm_pw = """            for pg in range(1, MEGAMART_PAGES + 1):
                mm_url = f"https://megamart.bh/en/catalogue/?page={pg}"
                try:
                    page.goto(mm_url, wait_until='domcontentloaded', timeout=25000)
                    page.wait_for_timeout(random.randint(1200, 1800))
                    mm_html = page.content()
                    mm_text = extract_megamart_text(mm_html)
                    if not mm_text:
                        break
                    auto_match_text(mm_text, "ميغامارت", matchers, by_id, stats, store_stats, seen, verified_map, store_cols, verified_dates, today_str)
                except Exception as exc:
                    print(f"MEGAMART_PW_ERR {mm_url}: {exc}")
                    break

"""
    if "MEGAMART_DEFERRED" not in src and old_mm_urllib in src and pw_anchor in src:
        src = src.replace(old_mm_urllib, new_mm_skip, 1)
        src = src.replace(pw_anchor, mm_pw + pw_anchor, 1)
        changes += 1
        print("[MEGAMART] Switched Megamart fetching from urllib (403) to Playwright")

    if src != orig:
        UPD_PATH.write_text(src, encoding="utf-8")
        print(f"\nSaved patched scripts/update_prices.py ({changes} improvements applied).")
    else:
        print("\nNo changes needed — scripts/update_prices.py already patched.")

    print("PRICES_CSV_TOUCHED: NO (0 edits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
