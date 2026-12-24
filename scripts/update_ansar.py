import csv, json, os, re, sys, time
from curl_cffi import requests as c_requests

CSV_PATH = "prices.csv"
COL = "أنصار جاليري"
SITEMAP_URL = "https://www.ansargallery.bh/sitemap.xml"
MAX_URLS = 150
HEADERS = {
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

SKIP_PARTS = (
    "/about-us", "/delivery-information", "/privacy-policy", "/terms-and-conditions",
    "/return-policy", "/payment-policy", "/shipping-guide", "/contact", "/faq",
    "/brand", "/tags", "/blog", "/careers", "/stores", "/offers",
)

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
    if u in ("kg",):
        return f"{int(round(n * 1000))}g"
    if u in ("g", "gm", "gms", "gram", "grams"):
        return f"{int(round(n))}g"
    if u in ("l", "ltr", "litre", "liter"):
        return f"{int(round(n * 1000))}ml"
    if u in ("ml",):
        return f"{int(round(n))}ml"
    return f"{int(round(n))}pcs"

def extract_sizes(text):
    return {norm_unit(n, u) for n, u in SIZE_RE.findall(text or "")}

def tokens(text):
    words = re.findall(r"[a-z]{3,}", (text or "").lower())
    return {w for w in words if w not in STOP}

def parse_product_ld(html):
    blocks = re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        html, re.I | re.S,
    )
    for b in blocks:
        try:
            data = json.loads(b.strip())
        except Exception:
            continue
        objs = data if isinstance(data, list) else [data]
        for obj in objs:
            if not isinstance(obj, dict):
                continue
            if str(obj.get("@type", "")).lower() != "product":
                continue
            name = str(obj.get("name") or "").strip()
            offers = obj.get("offers")
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            if not isinstance(offers, dict):
                offers = {}
            raw_p = offers.get("price")
            if raw_p is None:
                m = re.search(r'"price"\s*:\s*["\']?([0-9]+(?:\.[0-9]{1,3})?)["\']?', html)
                raw_p = m.group(1) if m else None
            try:
                price = float(str(raw_p).replace(",", "").strip())
            except Exception:
                price = None
            if name and price is not None and 0.05 <= price <= 30.0:
                return name, round(price, 3), str(obj.get("sku") or "")
    return None

def get_candidate_urls():
    r = c_requests.get(SITEMAP_URL, impersonate="chrome", timeout=20, headers=HEADERS)
    if r.status_code != 200:
        print(f"SITEMAP_ERR status={r.status_code}")
        return []
    locs = re.findall(r"<loc>(.*?)</loc>", r.text or "")
    print(f"SITEMAP_TOTAL={len(locs)}")
    barcode_urls = []
    other_urls = []
    for u in locs:
        u = u.strip()
        low = u.lower()
        if not low.startswith("https://www.ansargallery.bh/en/"):
            continue
        if any(p in low for p in SKIP_PARTS):
            continue
        if re.search(r"-\d{8,14}$", low):
            barcode_urls.append(u)
        elif len(u.split("/")) == 5 and "-" in u.rsplit("/", 1)[-1]:
            other_urls.append(u)
    print(f"BARCODE_URLS={len(barcode_urls)} OTHER_PRODUCT_URLS={len(other_urls)}")
    for s in (barcode_urls or other_urls)[:5]:
        print(f"SAMPLE_URL={s}")
    return (barcode_urls if barcode_urls else other_urls)[:MAX_URLS]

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

    # Index rows by exact normalized size for fast, strict matching
    row_index = []
    for idx, row in enumerate(rows):
        en = row.get("name_en") or ""
        ar = row.get("name_ar") or ""
        sz = extract_sizes(en) or extract_sizes(ar)
        tok = tokens(en)
        if sz and tok:
            row_index.append((idx, sz, tok, en))

    urls = get_candidate_urls()
    scanned = 0
    parsed = 0
    matched = 0
    updated = 0
    for u in urls:
        scanned += 1
        try:
            r = c_requests.get(u, impersonate="chrome", timeout=15, headers=HEADERS)
            if r.status_code != 200:
                continue
            res = parse_product_ld(r.text or "")
            if not res:
                continue
            p_name, p_price, p_sku = res
            parsed += 1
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
                if score > best_score and score >= 0.65:
                    best_score = score
                    best = (idx, en, common)
            if best:
                idx, en, common = best
                matched += 1
                old = (rows[idx].get(COL) or "").strip()
                new_s = f"{p_price:.3f}"
                if old != new_s:
                    rows[idx][COL] = new_s
                    updated += 1
                    print(f"MATCH {old or 'EMPTY'} -> {new_s} | {en[:35]} == {p_name[:35]}")
        except Exception:
            continue
        time.sleep(0.15)

    if updated > 0:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    print(f"ANSAR_SUMMARY scanned={scanned} parsed={parsed} matched={matched} updated={updated}")

if __name__ == "__main__":
    main()
