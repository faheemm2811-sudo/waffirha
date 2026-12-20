#!/usr/bin/env python3
"""Probe v3: Live BHD price test for Lulu BH, Alosra BH, Ramez BH, Ansar Gallery BH, and Bahrain Pride."""
import json
import re
import ssl
import time
import urllib.error
import urllib.request

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

CTX = ssl.create_default_context()

GQL_QUERY = {
    "query": (
        '{ products(search: "milk", pageSize: 3) { '
        'total_count items { name sku price_range { minimum_price { '
        'final_price { value currency } } } } } }'
    )
}


def get(url, timeout=15):
    req = urllib.request.Request(url, headers=HEADERS)
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, r.read(300_000).decode("utf-8", errors="replace"), time.time() - t0, None
    except urllib.error.HTTPError as e:
        return e.code, "", time.time() - t0, f"HTTP {e.code}"
    except Exception as e:
        return 0, "", time.time() - t0, f"{type(e).__name__}: {str(e)[:60]}"


def post_gql(name, url, extra_headers=None, timeout=15):
    h = {
        "User-Agent": HEADERS["User-Agent"],
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if extra_headers:
        h.update(extra_headers)
    data = json.dumps(GQL_QUERY).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            body = r.read(150_000).decode("utf-8", errors="replace")
            elapsed = time.time() - t0
            obj = json.loads(body)
            prods = ((obj.get("data") or {}).get("products")) or {}
            total = prods.get("total_count", 0)
            items = prods.get("items") or []
            if items:
                it = items[0]
                p = (((it.get("price_range") or {}).get("minimum_price") or {}).get("final_price")) or {}
                print(
                    f"GQL {name} | LIVE! | {elapsed:.1f}s | total={total} | "
                    f"sample='{it.get('name','')[:35]}' sku={it.get('sku')} "
                    f"price={p.get('value')} {p.get('currency')}"
                )
            else:
                errs = (obj.get("errors") or [{}])[0].get("message", "")[:60]
                print(f"GQL {name} | EMPTY | HTTP {r.status} | {elapsed:.1f}s | errs={errs}")
    except urllib.error.HTTPError as e:
        print(f"GQL {name} | HTTP {e.code} | {time.time()-t0:.1f}s")
    except Exception as e:
        print(f"GQL {name} | FAIL | {type(e).__name__}: {str(e)[:70]}")


def probe_lulu():
    s, body, el, err = get("https://gcc.luluhypermarket.com/en-bh/sitemap/products-1")
    if s != 200 or not body:
        print(f"LULU_PROD_MAP | FAIL | HTTP {s} | {err}")
        return
    urls = re.findall(r"<loc>(https://gcc\.luluhypermarket\.com/en-bh/[^<]+)</loc>", body)
    print(f"LULU_PROD_MAP | HTTP 200 | {el:.1f}s | urls={len(urls)} | sample={urls[:1]}")
    if not urls:
        return
    pu = urls[0]
    s2, pbody, el2, err2 = get(pu)
    if s2 != 200 or not pbody:
        print(f"LULU_ITEM | FAIL | HTTP {s2} | {err2}")
        return
    prices = re.findall(r'"price"\s*:\s*"?(\d+(?:\.\d{1,3})?)"?', pbody)
    curr = re.findall(r'"priceCurrency"\s*:\s*"([A-Z]{3})"', pbody)
    title_m = re.search(r"<title[^>]*>(.*?)</title>", pbody, re.I | re.S)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:45] if title_m else "-"
    print(
        f"LULU_ITEM | HTTP 200 | {el2:.1f}s | {len(pbody)}B | "
        f"prices={prices[:3]} curr={curr[:2]} | title={title}"
    )


def probe_page(name, url):
    s, body, el, err = get(url)
    if s != 200 or not body:
        print(f"PAGE {name} | FAIL | HTTP {s} | {el:.1f}s | {err}")
        return
    low = body.lower()
    flags = []
    if "__NEXT_DATA__" in body:
        flags.append("NEXT")
    if "application/ld+json" in low:
        flags.append("LD_JSON")
    if "magento" in low or "mage/" in low:
        flags.append("MAGENTO")
    if "graphql" in low:
        flags.append("GRAPHQL")
    if "flutter" in low:
        flags.append("FLUTTER")
    bd = re.findall(r"(?:BHD|BD)\s*(\d+(?:\.\d{1,3})?)|(\d+\.\d{3})\s*(?:BHD|BD)", body, re.I)
    dec_prices = re.findall(r'"price"\s*:\s*"?(\d+(?:\.\d{1,3})?)"?', body)
    title_m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    title = re.sub(r"\s+", " ", title_m.group(1)).strip()[:40] if title_m else "-"
    print(
        f"PAGE {name} | HTTP 200 | {len(body)}B | {el:.1f}s | "
        f"bd={len(bd)} json_p={dec_prices[:3]} | flags={','.join(flags) or 'none'} | title={title}"
    )


def main():
    print("=== WAFFIRHA PROBE V3 (LIVE PRICES) ===")
    post_gql("Alosra_GQL", "https://www.alosraonline.com/graphql")
    post_gql("Lulu_GQL", "https://gcc.luluhypermarket.com/graphql", {"Store": "en-bh"})
    post_gql("Ramez_GQL", "https://ramezshopping.com/graphql")
    probe_lulu()
    probe_page("AnsarGallery_BH", "https://www.ansargallery.bh/en")
    probe_page("BahrainPride_Item", "https://bahrainpride.com/p/3547")
    probe_page("BahrainPride_Cat", "https://bahrainpride.com/d/6")
    print("=== DONE ===")


if __name__ == "__main__":
    main()
