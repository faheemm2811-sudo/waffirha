#!/usr/bin/env python3
"""Fast probe to check which Bahrain grocery sites expose live prices/JSON directly from GitHub Actions."""
import re
import ssl
import time
import urllib.error
import urllib.request

TARGETS = [
    ("Lulu_BH_Home", "https://gcc.luluhypermarket.com/en-bh/"),
    ("Lulu_BH_Grocery", "https://gcc.luluhypermarket.com/en-bh/grocery/"),
    ("Lulu_BH_Robots", "https://gcc.luluhypermarket.com/robots.txt"),
    ("HyperMax_BH", "https://www.hypermax.com.bh/mafbhr/en"),
    ("HyperMax_Robots", "https://www.hypermax.com.bh/robots.txt"),
    ("MegaMart_BH", "https://megamartbahrain.com/"),
    ("MegaMart_Robots", "https://megamartbahrain.com/robots.txt"),
    ("AlJazira_BH", "https://www.aljaziragroup.com.bh/"),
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


def analyze_html(name, status, final_url, headers, body, elapsed, err):
    lower = body.lower()
    if err and status == 0:
        print(f"PROBE {name} | FAIL | {elapsed:.1f}s | {err}")
        return "FAIL"

    blocks = [m for m in BLOCK_MARKERS if m in lower]
    cf_mit = headers.get("cf-mitigated") or headers.get("Cf-Mitigated") or ""
    if cf_mit:
        blocks.append(f"cf-mitigated:{cf_mit}")

    if name.endswith("_Robots"):
        sitemaps = re.findall(r"(?i)sitemap:\s*(\S+)", body)
        print(
            f"PROBE {name} | HTTP {status} | {len(body)}B | {elapsed:.1f}s | "
            f"sitemaps={len(sitemaps)} {sitemaps[:2]}"
        )
        return "OK" if status == 200 else f"HTTP_{status}"

    has_next = "__NEXT_DATA__" in body
    ld_json = len(re.findall(r'type=["\']application/ld\+json["\']', body, re.I))
    has_algolia = "algolia" in lower
    has_magento = "mage/" in lower or "x-magento" in lower
    has_shopify = "cdn.shopify.com" in lower
    price_hits = len(re.findall(r"(?:\bBHD\b|\bBD\b)\s*\d+(?:\.\d{1,3})?|\d+\.\d{3}\s*(?:BHD|BD)", body, re.I))
    title_m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:55] if title_m else "-"

    flags = []
    if has_next:
        flags.append("NEXT_DATA")
    if ld_json:
        flags.append(f"LD_JSON({ld_json})")
    if has_algolia:
        flags.append("ALGOLIA")
    if has_magento:
        flags.append("MAGENTO")
    if has_shopify:
        flags.append("SHOPIFY")

    verdict = "BLOCKED" if (blocks or status in (403, 429, 503)) else ("OPEN" if status == 200 else f"HTTP_{status}")
    print(
        f"PROBE {name} | {verdict} | HTTP {status} | {len(body)}B | {elapsed:.1f}s | "
        f"prices={price_hits} | flags={','.join(flags) or 'none'} | "
        f"blocks={','.join(blocks[:3]) or 'none'} | title={title}"
    )
    return verdict


def main():
    print("=== WAFFIRHA LIVE STORE PROBE ===")
    summary = {}
    for name, url in TARGETS:
        status, final_url, headers, body, elapsed, err = fetch(url)
        summary[name] = analyze_html(name, status, final_url, headers, body, elapsed, err)
        time.sleep(0.5)

    open_sites = [k for k, v in summary.items() if v == "OPEN"]
    blocked_sites = [k for k, v in summary.items() if v == "BLOCKED"]
    failed_sites = [k for k, v in summary.items() if v not in ("OPEN", "BLOCKED", "OK")]
    print(f"PROBE_SUMMARY open={len(open_sites)} {open_sites} blocked={len(blocked_sites)} {blocked_sites} other={failed_sites}")


if __name__ == "__main__":
    main()
