#!/usr/bin/env python3
"""Daily live price & stock refresher for Jarir Bookstore Bahrain (LD+JSON)."""
import json, os, re, subprocess, sys

def _ensure_curl_cffi():
    try:
        from curl_cffi import requests as c_requests
        return c_requests
    except ImportError:
        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", "--quiet", "curl_cffi"]
            )
            from curl_cffi import requests as c_requests
            return c_requests
        except Exception as e:
            print(f"JARIR_SKIP: curl_cffi unavailable ({e})")
            return None

E_PATH = "electronics.json"

def walk_ld(obj):
    if isinstance(obj, list):
        for x in obj:
            yield from walk_ld(x)
    elif isinstance(obj, dict):
        t = str(obj.get("@type", "")).lower()
        if "product" in t or ("offers" in obj and isinstance(obj["offers"], (dict, list))):
            yield obj
        for v in obj.values():
            if isinstance(v, (dict, list)):
                yield from walk_ld(v)

def parse_jarir_ld(html):
    scripts = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html,
        re.S | re.I,
    )
    for block in scripts:
        try:
            data = json.loads(block.strip())
        except Exception:
            continue
        for prod in walk_ld(data):
            name = str(prod.get("name", "")).lower()
            if "renewed" in name or "مجدد" in name:
                return None
            offers = prod.get("offers")
            if isinstance(offers, dict):
                offers_list = [offers]
            elif isinstance(offers, list):
                offers_list = [o for o in offers if isinstance(o, dict)]
            else:
                continue
            for off in offers_list:
                raw_p = off.get("price") or off.get("lowPrice")
                if raw_p is None:
                    continue
                try:
                    price = round(float(str(raw_p).replace(",", "").strip()), 3)
                except Exception:
                    continue
                if price < 1.0 or price > 5000.0:
                    continue
                avail = str(off.get("availability", "")).lower()
                oos = ("outofstock" in avail or "soldout" in avail or "discontinued" in avail)
                return {"price": price, "oos": oos}
    return None

def main():
    c_requests = _ensure_curl_cffi()
    if c_requests is None:
        return
    if not os.path.exists(E_PATH):
        print("ERROR: electronics.json not found")
        return
    with open(E_PATH, "r", encoding="utf-8") as f:
        raw = json.load(f)
    items = raw if isinstance(raw, list) else raw.get("devices") or raw.get("items") or raw.get("products") or []
    headers = {"Accept-Language": "en-US,en;q=0.9"}
    ok = 0
    updated = 0
    missed = 0
    for item in items:
        j = item.get("jarir")
        if not isinstance(j, dict):
            continue
        url = str(j.get("url", "")).strip()
        if not url or "jarir.com/bh-" not in url:
            continue
        if not re.search(r'-\d{4,}\.html$', url.split("?")[0]):
            print(f"SKIP_CAT {item.get('id')} {url}")
            continue
        try:
            r = c_requests.get(url, impersonate="chrome", timeout=18, headers=headers)
            if r.status_code != 200:
                print(f"HTTP_{r.status_code} {item.get('id')}")
                missed += 1
                continue
            parsed = parse_jarir_ld(r.text)
            if not parsed:
                print(f"MISS_LD {item.get('id')}")
                missed += 1
                continue
            ok += 1
            old_p = j.get("price")
            old_oos = bool(j.get("outOfStock", False))
            new_p = parsed["price"]
            new_oos = parsed["oos"]
            if old_p != new_p or old_oos != new_oos:
                j["price"] = new_p
                j["outOfStock"] = new_oos
                updated += 1
                print(f"UPDATED {item.get('id')}: {old_p} (oos={old_oos}) -> {new_p} (oos={new_oos})")
            else:
                print(f"SAME {item.get('id')}: {new_p} BHD (oos={new_oos})")
        except Exception as e:
            print(f"ERR {item.get('id')}: {e}")
            missed += 1
    if updated > 0:
        with open(E_PATH, "w", encoding="utf-8") as f:
            json.dump(raw, f, ensure_ascii=False, indent=2)
    print(f"JARIR_SUMMARY ok={ok} updated={updated} missed={missed}")

if __name__ == "__main__":
    main()
