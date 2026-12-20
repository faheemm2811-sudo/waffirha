#!/usr/bin/env python3
"""Diagnostic pass (15s): print exact HTML price markup & sitemap URLs for Lulu BH, Alosra BH, and Ansar Gallery BH."""
import html
import re
import ssl
import urllib.error
import urllib.request

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

CTX = ssl.create_default_context()


def fetch(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, r.read(1_500_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        print(f"ERR {url}: {type(e).__name__}: {str(e)[:60]}")
        return 0, ""


def clean_snip(s):
    s = re.sub(r"\s+", " ", html.unescape(s))
    return s.strip()[:220]


def show_price_snippets(label, body, max_snips=3):
    matches = list(re.finditer(r"(?:\bBHD\b|\bBD\b)\s*\d+(?:\.\d{1,3})?|\d+\.\d{3}\s*(?:\bBHD\b|\bBD\b)", body, re.I))
    print(f"[{label}] len={len(body)} price_hits={len(matches)}")
    for i, m in enumerate(matches[:max_snips]):
        start = max(0, m.start() - 140)
        end = min(len(body), m.end() + 80)
        print(f"  SNIP{i+1}: {clean_snip(body[start:end])}")


def diag_alosra():
    print("=== ALOSRA ===")
    s, body = fetch("https://www.alosraonline.com/alosra-savers.html")
    print(f"HTTP {s}")
    if s == 200 and body:
        show_price_snippets("ALOSRA_SAVERS", body, 3)
        # Check product link classes
        links = re.findall(r'<a[^>]+href="(https://www\.alosraonline\.com/[^"]+\.html)"[^>]*class="([^"]*)"', body)
        classes = sorted({c for _, c in links if "product" in c.lower()})
        print(f"  PROD_LINK_CLASSES: {classes[:5]}")
        li_classes = sorted(set(re.findall(r'<li[^>]+class="([^"]*product[^"]*)"', body, re.I)))
        print(f"  LI_CLASSES: {li_classes[:5]}")
        div_classes = sorted(set(re.findall(r'<div[^>]+class="([^"]*product-item[^"]*)"', body, re.I)))
        print(f"  DIV_CLASSES: {div_classes[:5]}")


def diag_ansar():
    print("=== ANSAR ===")
    s, body = fetch("https://www.ansargallery.bh/en")
    print(f"HTTP {s}")
    if s == 200 and body:
        show_price_snippets("ANSAR_HOME", body, 3)
        links = re.findall(r'href="((?:https://www\.ansargallery\.bh)?/en/[^"#?\s]+)"', body, re.I)
        uniq = []
        for l in links:
            if l not in uniq and len(l) < 80:
                uniq.append(l)
        print(f"  LINKS({len(uniq)}): {uniq[:10]}")


def diag_lulu():
    print("=== LULU ===")
    s, sm = fetch("https://gcc.luluhypermarket.com/en-bh/sitemap.xml")
    print(f"SITEMAP_INDEX HTTP {s} len={len(sm)}")
    locs = re.findall(r"<loc>(.*?)</loc>", sm)
    print(f"  MAPS({len(locs)}): {locs}")
    # Try finding a grocery product URL across product sitemaps
    grocery_kw = ("milk", "rice", "oil", "tea", "sugar", "water", "juice", "cheese", "chicken")
    chosen = None
    for murl in locs:
        if "product" not in murl.lower():
            continue
        ms, mbody = fetch(murl)
        if ms != 200:
            continue
        purls = re.findall(r"<loc>(https://gcc\.luluhypermarket\.com/en-bh/[^<]+)</loc>", mbody)
        g_hits = [u for u in purls if any(k in u.lower() for k in grocery_kw)]
        print(f"  {murl} -> urls={len(purls)} grocery_hits={len(g_hits)}")
        if g_hits and not chosen:
            chosen = g_hits[0]
            break
    if chosen:
        print(f"  SAMPLE_GROCERY: {chosen}")
        ps, pbody = fetch(chosen)
        print(f"  ITEM HTTP {ps} len={len(pbody)}")
        if ps == 200 and pbody:
            show_price_snippets("LULU_ITEM", pbody, 3)
            # Check JSON price/BHD inside scripts
            jp = re.findall(r'\"(?:price|special_price|final_price|regularPrice|amount)\"\s*:\s*[\"\{]?([^\"\}\,]{1,30})', pbody)
            print(f"  JSON_PRICES: {jp[:8]}")
            ld = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', pbody, re.I | re.S)
            print(f"  LD_JSON_COUNT: {len(ld)}")
            if ld:
                print(f"  LD_SAMPLE: {clean_snip(ld[0])}")


def main():
    diag_alosra()
    diag_ansar()
    diag_lulu()
    print("=== DIAG DONE ===")


if __name__ == "__main__":
    main()
