#!/usr/bin/env python3
"""Read-only probe for candidate Bahrain stores (electronics & groceries).

Auto-installs curl_cffi (impersonate="chrome") and reports HTTP status,
JSON API / JSON-LD availability, Cloudflare block signals, and sample BHD prices.
Does NOT modify any project data files.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

TARGETS = [
    ("iMachines (Shopify JSON)", "https://imachines.bh/products.json?limit=5"),
    ("iMachines (HTML)", "https://imachines.bh/collections/all"),
    ("Virgin Megastore BH", "https://www.virginmegastore.bh/en/electronics-accessories/apple/airpods-earpods/c/n010808"),
    ("Ashrafs BH E-Shop", "https://www.ashrafsbahrain.com/"),
    ("Ashrafs BH Corporate", "https://ashrafsbh.com/"),
    ("Mega Mart BH", "https://megamartbahrain.com/"),
    ("Mega Mart (Talabat)", "https://www.talabat.com/bahrain/mega-mart"),
]


def ensure_cffi():
    try:
        from curl_cffi import requests as c_req
        return c_req
    except ImportError:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "curl_cffi"])
            from curl_cffi import requests as c_req
            return c_req
        except Exception as e:
            print(f"CFFI_WARN: {e}")
            return None


def main() -> int:
    c_req = ensure_cffi()
    if c_req is None:
        print("ERROR: curl_cffi unavailable")
        return 1

    headers = {
        "Accept-Language": "en-BH,en;q=0.9,ar;q=0.8",
        "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
    }

    for label, url in TARGETS:
        try:
            r = c_req.get(url, headers=headers, impersonate="chrome", timeout=18, allow_redirects=True)
            text = r.text or ""
            status = r.status_code
            cf_block = bool(re.search(r"cf-browser-verification|Just a moment\.\.\.|Attention Required!", text, re.I))
            bhd_hits = len(re.findall(r"(?:BHD|BD)\s*\d|\d\.\d{2,3}\s*(?:BHD|BD)\b", text, re.I))
            ld_hits = len(re.findall(r'application/ld\+json', text, re.I))

            extra = ""
            if "products.json" in url and status == 200:
                try:
                    data = json.loads(text)
                    prods = data.get("products") or []
                    extra = f" shopify_products={len(prods)}"
                    if prods:
                        p0 = prods[0]
                        v0 = (p0.get("variants") or [{}])[0]
                        extra += f" sample=\"{p0.get('title','')[:40]}\" price={v0.get('price')}"
                except Exception:
                    extra = " json_parse=fail"

            verdict = "OPEN" if (status == 200 and not cf_block) else ("CF_BLOCK" if cf_block else f"HTTP_{status}")
            print(f"[{verdict}] {label} | status={status} len={len(text)} bhd_hits={bhd_hits} ld_blocks={ld_hits}{extra}")
        except Exception as e:
            print(f"[ERR] {label} | {type(e).__name__}: {e}")

    print("PROBE_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
