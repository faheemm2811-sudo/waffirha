import csv, json, os, re, time
from curl_cffi import requests as c_requests

CSV_PATH = "prices.csv"
COL = "هايبر ماكس"
BASE = "https://www.hypermax.com.bh/mafbhr/en"
QUERIES = [
    "milk", "rice", "oil", "butter", "cheese", "bread",
    "sugar", "tea", "coffee", "water", "juice", "pasta",
    "tuna", "detergent", "tissue",
]
HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

SIZE_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(kg|g|gm|gms|gram|grams|ml|l|ltr|litre|liter|pcs|pc|pack|packs)\b",
    re.I,
)
STOP = {
    "the", "and", "for", "with", "from", "new", "pack", "pcs", "pc", "box",
    "bottle", "can", "tin", "bag", "jar", "pouch", "bahrain", "fresh", "best",
    "original", "classic", "regular", "family", "value", "size", "plus",
}

def norm_unit(num, unit):
    u = unit.lower()
    n = float(num)
    if u == "kg":
        return f"{int(round(n * 1000))}g"
    if u in ("g", "gm", "gms", "gram", "grams"):
        return f"{int(round(n))}g"
    if u in ("l", "ltr", "litre", "liter"):
        return f"{int(round(n * 1000))}ml"
    if u == "ml":
        return f"{int(round(n))}ml"
    return f"{int(round(n))}pcs"

def extract_sizes(text):
    return {norm_unit(n, u) for n, u in SIZE_RE.findall(text or "")}

def tokens(text):
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in STOP}

def walk_products(obj, out):
    if isinstance(obj, dict):
        name = obj.get("name") or obj.get("title")
        price_obj = obj.get("price") or obj.get("prices") or obj.get("sellingPrice")
        p_val = None
        if isinstance(price_obj, (int, float, str)):
            try:
                p_val = float(str(price_obj).replace(",", "").strip())
            except Exception:
                p_val = None
        elif isinstance(price_obj, dict):
            for k in ("value", "price", "final", "minPrice", "discount", "formattedValue"):
                v = price_obj.get(k)
                if isinstance(v, (int, float)):
                    p_val = float(v)
                    break
                if isinstance(v, dict) and isinstance(v.get("value"), (int, float)):
                    p_val = float(v["value"])
                    break
                if isinstance(v, str):
                    m = re.search(r"(\d+\.\d{1,3})", v)
                    if m:
                        p_val = float(m.group(1))
                        break
        if isinstance(name, str) and len(name) >= 4 and p_val is not None and 0.05 <= p_val <= 30.0:
            out.append((name.strip(), round(p_val, 3)))
        for v in obj.values():
            walk_products(v, out)
    elif isinstance(obj, list):
        for item in obj:
            walk_products(item, out)

def extract_from_html(html):
    found = []
    # 1. __NEXT_DATA__
    m = re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', html, re.I | re.S)
    if m:
        try:
            walk_products(json.loads(m.group(1).strip()), found)
        except Exception:
            pass
    # 2. JSON-LD blocks
    for b in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.I | re.S):
        try:
            walk_products(json.loads(b.strip()), found)
        except Exception:
            continue
    # Deduplicate
    seen = set()
    uniq = []
    for n, p in found:
        k = (n.lower(), p)
        if k not in seen:
            seen.add(k)
            uniq.append((n, p))
    return uniq

def main():
    if not os.path.exists(CSV_PATH):
        print("NO_CSV")
        return
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)
    if COL not in fieldnames:
        print(f"MISSING_COL={COL}")
        return

    row_index = []
    for idx, row in enumerate(rows):
        en = row.get("name_en") or ""
        ar = row.get("name_ar") or ""
        sz = extract_sizes(en) or extract_sizes(ar)
        tok = tokens(en)
        if sz and tok:
            row_index.append((idx, sz, tok, en))

    all_products = []
    for q in QUERIES:
        url = f"{BASE}/search/?keyword={q}"
        try:
            r = c_requests.get(url, impersonate="chrome", timeout=15, headers=HEADERS)
            html = r.text or ""
            prods = extract_from_html(html)
            bhd_hits = len(re.findall(r"(?:BHD|BD)\s*\d+(?:\.\d{1,3})?", html, re.I))
            has_next = "__NEXT_DATA__" in html
            print(f"QUERY={q} STATUS={r.status_code} LEN={len(html)} NEXT={has_next} BHD={bhd_hits} PARSED={len(prods)}")
            all_products.extend(prods)
        except Exception as e:
            print(f"QUERY={q} ERR={type(e).__name__}")
        time.sleep(0.25)

    # Deduplicate products across queries
    uniq = []
    seen = set()
    for n, p in all_products:
        k = (n.lower(), p)
        if k not in seen:
            seen.add(k)
            uniq.append((n, p))

    matched = 0
    updated = 0
    for p_name, p_price in uniq:
        p_sz = extract_sizes(p_name)
        p_tok = tokens(p_name)
        if not p_sz or not p_tok:
            continue
        best = None
        best_score = 0
        for idx, sz, tok, en in row_index:
            if not (p_sz & sz):
                continue
            common = len(p_tok & tok)
            if common < 2:
                continue
            score = common / max(1, min(len(p_tok), len(tok)))
            if score > best_score and score >= 0.70:
                best_score = score
                best = (idx, en)
        if best:
            idx, en = best
            matched += 1
            old = (rows[idx].get(COL) or "").strip()
            new_s = f"{p_price:.3f}"
            if old != new_s:
                rows[idx][COL] = new_s
                updated += 1
                print(f"MATCH {old or 'EMPTY'} -> {new_s} | {en[:35]} == {p_name[:35]}")

    if updated > 0:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    print(f"HYPERMAX_SUMMARY queries={len(QUERIES)} parsed={len(uniq)} matched={matched} updated={updated}")

if __name__ == "__main__":
    main()
