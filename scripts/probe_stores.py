#!/usr/bin/env python3
"""Probe v2: Test Lulu BH sitemap/product, Alosra BH, Ramez BH, and HyperMax product page."""
import re
import ssl
import time
import urllib.error
import urllib.request

TARGETS = [
    ("Lulu_BH_Sitemap", "https://gcc.luluhypermarket.com/en-bh/sitemap.xml"),
    ("Lulu_AE_Sitemap", "https://gcc.luluhypermarket.com/en-ae/sitemap.xml"),
    ("Alosra_Home", "https://www.alosraonline.com/"),
    ("Alosra_Savers", "https://www.alosraonline.com/alosra-savers.html"),
    ("Alosra_Robots", "https://www.alosraonline.com/robots.txt"),
    ("Ramez_BH", "https://ramezshopping.com/bh"),
    ("Ramez_Robots", "https://ramezshopping.com/robots.txt"),
    ("HyperMax_Item", "https://www.hypermax.com.bh/mafbhr/en/indian-food/awal-kari-kari-chips-22gr/p/636357"),
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

BLOCK_MARKERS = [
    "just a moment",
    "cf-browser-verification",
    "attention required",
    "access denied",
    "request unsuccessful",
    "akamai",
    "incapsula",
    "perimeterx",
    "px-captcha",
    "hcaptcha",
    "recaptcha",
]


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    ctx = ssl.create_default_context()
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            raw = resp.read(300_000)
            elapsed = time.time() - t0
            return resp.status, resp.geturl(), dict(resp.headers), raw.decode("utf-8", errors="replace"), elapsed, None
    except urllib.error.HTTPError as e:
        raw = b""
        try:
            raw = e.read(100_000)
        except Exception:
            pass
        elapsed = time.time() - t0
        return e.code, url, dict(e.headers or {}), raw.decode("utf-8", errors="replace"), elapsed, f"HTTPError {e.code}"
    except Exception as e:
        elapsed = time.time() - t0
        return 0, url, {}, "", elapsed, f"{type(e).__name__}: {str(e)[:80]}"


def main():
    print("=== WAFFIRHA PROBE V2 ===")
    for name, url in TARGETS:
        status, final_url, headers, body, elapsed, err = fetch(url)
        if err and status == 0:
            print(f"PROBE {name} | FAIL | {elapsed:.1f}s | {err}")
            continue

        lower = body.lower()
        blocks = [m for m in BLOCK_MARKERS if m in lower]
        cf_mit = headers.get("cf-mitigated") or headers.get("Cf-Mitigated") or ""
        if cf_mit:
            blocks.append(f"cf-mitigated:{cf_mit}")

        if name.endswith("_Robots"):
            sitemaps = re.findall(r"(?i)sitemap:\s*(\S+)", body)
            print(f"PROBE {name} | HTTP {status} | {len(body)}B | {elapsed:.1f}s | sitemaps={len(sitemaps)} {sitemaps[:2]}")
            continue

        if name.endswith("_Sitemap"):
            locs = re.findall(r"<loc>(.*?)</loc>", body)
            prod_locs = [u for u in locs if "/p/" in u or "product" in u.lower()]
            print(f"PROBE {name} | HTTP {status} | {len(body)}B | {elapsed:.1f}s | locs={len(locs)} | sample={prod_locs[:2] or locs[:2]}")
            continue

        has_next = "__NEXT_DATA__" in body
        ld_json = len(re.findall(r'type=["\']application/ld\+json["\']', body, re.I))
        has_magento = "mage/" in lower or "x-magento" in lower or "magento" in lower
        has_graphql = "graphql" in lower
        price_hits = len(re.findall(r"(?:\bBHD\b|\bBD\b)\s*\d+(?:\.\d{1,3})?|\d+\.\d{3}\s*(?:BHD|BD)", body, re.I))
        raw_dec3 = len(re.findall(r"[\"']price[\"']\s*:\s*[\"']?\d+(?:\.\d{1,3})?", body, re.I))
        title_m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
        title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:55] if title_m else "-"

        flags = []
        if has_next:
            flags.append("NEXT_DATA")
        if ld_json:
            flags.append(f"LD_JSON({ld_json})")
        if has_magento:
            flags.append("MAGENTO")
        if has_graphql:
            flags.append("GRAPHQL")

        verdict = "BLOCKED" if (blocks or status in (403, 429, 503)) else ("OPEN" if status == 200 else f"HTTP_{status}")
        print(
            f"PROBE {name} | {verdict} | HTTP {status} | {len(body)}B | {elapsed:.1f}s | "
            f"bd={price_hits} json_price={raw_dec3} | flags={','.join(flags) or 'none'} | "
            f"blocks={','.join(blocks[:3]) or 'none'} | title={title}"
        )
        time.sleep(0.4)


if __name__ == "__main__":
    main()
