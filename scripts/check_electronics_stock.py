import json, os, re, sys, urllib.request, datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

DATA_PATH = "electronics.json"
CAND_PATH = "electronics_new_candidates.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
}

OOS_RE = re.compile(
    r"schema\.org/OutOfStock|\"availability\"\s*:\s*\"[^\"]*OutOfStock|\"inStock\"\s*:\s*false|\"in_stock\"\s*:\s*false|\bout\s+of\s+stock\b|\bsold\s+out\b|نفذت\s*الكمية|غير\s*متوفر\s*حالياً",
    re.I
)
IN_RE = re.compile(
    r"schema\.org/InStock|\"availability\"\s*:\s*\"[^\"]*InStock|\"inStock\"\s*:\s*true|\"in_stock\"\s*:\s*true",
    re.I
)

def fetch_text(url, timeout=15):
    if not url or not url.startswith("http"):
        return ""
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except Exception:
        return ""

def detect_stock(html):
    if not html:
        return None
    for blk in re.findall(r'<script[^>]*application/ld\+json[^>]*>([\s\S]*?)</script>', html, re.I):
        if re.search(r"OutOfStock", blk, re.I):
            return True
        if re.search(r"InStock", blk, re.I):
            return False
    if OOS_RE.search(html):
        return True
    if IN_RE.search(html):
        return False
    return None

def check_one(args):
    idx, store, url = args
    html = fetch_text(url)
    if not html:
        return (idx, store, None)
    return (idx, store, detect_stock(html))

def discover_new_models(existing_titles):
    queries = [
        ("phone", "https://www.extra.com/en-bh/mobiles-tablets/mobiles/c/2-201"),
        ("laptop", "https://www.extra.com/en-bh/computer/laptops/c/3-301"),
        ("tablet", "https://www.extra.com/en-bh/mobiles-tablets/tablets/c/2-202"),
    ]
    flagship_re = re.compile(
        r"(iphone\s*(?:16|17|18)|galaxy\s*s(?:24|25|26)|macbook\s*(?:air|pro)\s*m(?:3|4|5)|ipad\s*(?:air|pro)\s*m(?:2|3|4)|playstation\s*5)",
        re.I
    )
    seen = set(t.lower() for t in existing_titles)
    found = []
    for cat, url in queries:
        html = fetch_text(url, timeout=18)
        if not html:
            continue
        for m in re.finditer(r'href="(/en-bh/[^"]*?/p/\d+)"[^>]*>\s*([^<]{10,120})<', html):
            path, title = m.group(1), re.sub(r"\s+", " ", m.group(2)).strip()
            if not flagship_re.search(title):
                continue
            tl = title.lower()
            if any(tl[:22] in ex or ex[:22] in tl for ex in seen):
                continue
            seen.add(tl)
            found.append({
                "cat": cat,
                "title": title,
                "store": "extra",
                "url": "https://www.extra.com" + path,
                "foundAt": datetime.date.today().isoformat(),
            })
            if len(found) >= 25:
                return found
    return found

def main():
    if not os.path.exists(DATA_PATH):
        print("ELECTRONICS_JSON_MISSING")
        return 0

    with open(DATA_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    items = data.get("items", [])
    tasks, existing_titles = [], []
    for idx, it in enumerate(items):
        if it.get("titleEn"):
            existing_titles.append(str(it["titleEn"]))
        for store in ("extra", "binhindi"):
            obj = it.get(store)
            if isinstance(obj, dict) and obj.get("url"):
                tasks.append((idx, store, obj["url"]))

    checked = changed = marked_oos = marked_in = 0
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(check_one, t) for t in tasks]
        for fut in as_completed(futs):
            idx, store, is_oos = fut.result()
            if is_oos is None:
                continue
            checked += 1
            obj = items[idx][store]
            if obj.get("outOfStock") != is_oos:
                obj["outOfStock"] = bool(is_oos)
                obj["updatedAt"] = today
                changed += 1
            if is_oos:
                marked_oos += 1
            else:
                marked_in += 1

    if changed > 0:
        data["updatedAt"] = today
        with open(DATA_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    cands = discover_new_models(existing_titles)
    with open(CAND_PATH, "w", encoding="utf-8") as f:
        json.dump({"updatedAt": today, "count": len(cands), "candidates": cands}, f, ensure_ascii=False, indent=2)

    print(f"STOCK_CHECKED={checked}/{len(tasks)} CHANGED={changed} OOS={marked_oos} IN_STOCK={marked_in}")
    print(f"NEW_CANDIDATES_FOUND={len(cands)}")
    for c in cands[:8]:
        print(f"  [NEW] {c['cat']}: {c['title']} -> {c['url']}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
