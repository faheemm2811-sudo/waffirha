import csv, html as html_lib, os, re, time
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

def clean_txt(s):
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def extract_cards(raw_html, debug=False):
    found = []
    if debug:
        m0 = re.search(r"(?:BHD|BD)\s*\d+(?:\.\d{1,3})?", raw_html, re.I)
        if m0:
            s = max(0, m0.start() - 180)
            e = min(len(raw_html), m0.end() + 180)
            print("HTML_SNIPPET=" + re.sub(r"\s+", " ", raw_html[s:e])[:280])

    # Pattern 1: anchor linking to a product page (/p/<id>) + nearby BHD price
    for m in re.finditer(r'href="([^"]*?/p/\d+[^"]*)"[^>]*>(.*?)</a>', raw_html, re.I | re.S):
        slug = m.group(1)
        name = clean_txt(m.group(2))
        if len(name) < 4:
            # Try deriving name from URL slug
            sm = re.search(r"/([a-z0-9-]+)/p/\d+", slug, re.I)
            if sm:
                name = sm.group(1).replace("-", " ").title()
        window = raw_html[m.end():m.end() + 700]
        pm = re.search(r"(?:BHD|BD)\s*(\d+(?:\.\d{1,3})?)", clean_txt(window), re.I)
        if not pm:
            continue
        price = float(pm.group(1))
        if 0.05 <= price <= 30.0 and len(name) >= 4:
            found.append((name, round(price, 3)))

    # Pattern 2: inline JSON-like escaped objects with formattedPrice / priceValue
    for m in re.finditer(r'"name"\s*:\s*"([^"]{5,90})"[^{}]{0,220}?"(?:price|value)"\s*:\s*([0-9]+\.[0-9]{1,3})', raw_html):
        name = m.group(1).strip()
        price = float(m.group(2))
        if 0.05 <= price <= 30.0:
            found.append((name, round(price, 3)))

    # Deduplicate
    uniq = []
    seen = set()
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
    for i, q in enumerate(QUERIES):
        url = f"{BASE}/search/?keyword={q}"
        try:
            r = c_requests.get(url, impersonate="chrome", timeout=15, headers=HEADERS)
            prods = extract_cards(r.text or "", debug=(i == 0))
            print(f"QUERY={q} STATUS={r.status_code} PARSED={len(prods)}")
            all_products.extend(prods)
        except Exception as e:
            print(f"QUERY={q} ERR={type(e).__name__}")
        time.sleep(0.2)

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
