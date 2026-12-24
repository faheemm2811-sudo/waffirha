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

UNITS_PAT = r"(?:kg|g|gm|gms|gram|grams|ml|l|ltr|litre|liter)"
PACK_RE = re.compile(rf"\b(\d+)\s*[x×]\s*\d+(?:\.\d+)?\s*{UNITS_PAT}\b", re.I)
PACK_TRAIL_RE = re.compile(rf"\b\d+(?:\.\d+)?\s*{UNITS_PAT}\s*[x×]\s*(\d+)\b", re.I)
PACK_RE2 = re.compile(r"\b(?:pack\s*of|set\s*of)\s*(\d+)\b", re.I)
PACK_WORD_RE = re.compile(r"\b(?:value\s*pack|multi\s*pack|bundle|pack)\s*(\d+)\b", re.I)
PACK_DUO_RE = re.compile(r"\b(?:twin|duo|double)\s*pack\b", re.I)
PACK_END_X_RE = re.compile(r"\s[x×]\s*(\d+)\s*$", re.I)
SIZE_RE = re.compile(rf"\b(\d+(?:\.\d+)?)\s*({UNITS_PAT})\b", re.I)

STOP = {
    "the", "and", "for", "with", "from", "new", "pack", "pcs", "pc", "box",
    "bottle", "can", "tin", "bag", "jar", "pouch", "bahrain", "fresh", "best",
    "regular", "family", "value", "size", "plus", "natural", "pure", "quality",
    "drinking", "bottled", "instant", "powder", "liquid", "automatic",
}

CONFLICT_GROUPS = [
    ({"salted"}, {"unsalted"}),
    ({"classic"}, {"gold"}),
    ({"brown"}, {"white"}),
    ({"full"}, {"low", "skimmed", "zero", "free"}),
    ({"plain"}, {"chocolate", "vanilla", "strawberry", "mango", "banana"}),
    ({"original"}, {"light", "zero", "diet"}),
    ({"olive"}, {"sunflower", "corn", "canola", "vegetable", "blended"}),
]

def extract_pack(text):
    t = (text or "").strip()
    for pat in (PACK_RE, PACK_TRAIL_RE, PACK_RE2, PACK_WORD_RE, PACK_END_X_RE):
        m = pat.search(t)
        if m:
            return int(m.group(1))
    if PACK_DUO_RE.search(t):
        return 2
    return 1

def norm_unit(num, unit):
    u = unit.lower()
    n = float(num)
    if u == "kg":
        return f"{int(round(n * 1000))}g"
    if u in ("g", "gm", "gms", "gram", "grams"):
        return f"{int(round(n))}g"
    if u in ("l", "ltr", "litre", "liter"):
        return f"{int(round(n * 1000))}ml"
    return f"{int(round(n))}ml"

def extract_sizes(text):
    return {norm_unit(n, u) for n, u in SIZE_RE.findall(text or "")}

def raw_words(text):
    return [w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in STOP]

SUGAR_VARIANTS = {
    "brown", "dark", "demerara", "muscovado",
    "icing", "caster", "castor", "organic", "raw", "stevia", "coconut",
}

def has_conflict(w1, w2):
    s1, s2 = set(w1), set(w2)
    for a, b in CONFLICT_GROUPS:
        if (s1 & a and s2 & b) or (s1 & b and s2 & a):
            return True
    if "sugar" in s1 or "sugar" in s2:
        if (s1 & SUGAR_VARIANTS) != (s2 & SUGAR_VARIANTS):
            return True
    return False

def clean_txt(s):
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()

def extract_cards(raw_html):
    found = []
    for m in re.finditer(r'href="([^"]*?/p/\d+[^"]*)"[^>]*>(.*?)</a>', raw_html, re.I | re.S):
        slug = m.group(1)
        name = clean_txt(m.group(2))
        if len(name) < 4:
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
    for m in re.finditer(r'"name"\s*:\s*"([^"]{5,90})"[^{}]{0,220}?"(?:price|value)"\s*:\s*([0-9]+\.[0-9]{1,3})', raw_html):
        name = m.group(1).strip()
        price = float(m.group(2))
        if 0.05 <= price <= 30.0:
            found.append((name, round(price, 3)))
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
        sz = extract_sizes(en)
        rw = raw_words(en)
        if sz and rw:
            row_index.append((idx, extract_pack(en), sz, rw, en))

    all_products = []
    for q in QUERIES:
        url = f"{BASE}/search/?keyword={q}"
        try:
            r = c_requests.get(url, impersonate="chrome", timeout=15, headers=HEADERS)
            prods = extract_cards(r.text or "")
            all_products.extend(prods)
        except Exception:
            pass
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
    skipped_outlier = 0
    for p_name, p_price in uniq:
        p_pack = extract_pack(p_name)
        p_sz = extract_sizes(p_name)
        p_rw = raw_words(p_name)
        if not p_sz or not p_rw:
            continue
        p_tok = set(p_rw)
        best = None
        best_score = 0
        for idx, r_pack, r_sz, r_rw, en in row_index:
            if p_pack != r_pack:
                continue
            if p_sz != r_sz:
                continue
            if p_rw[0] != r_rw[0]:
                continue
            if has_conflict(p_rw, r_rw):
                continue
            r_tok = set(r_rw)
            common = len(p_tok & r_tok)
            if common < 2:
                continue
            score = common / max(1, min(len(p_tok), len(r_tok)))
            if score > best_score and score >= 0.85:
                best_score = score
                best = (idx, en)
        if best:
            idx, en = best
            old_s = (rows[idx].get(COL) or "").strip()
            new_s = f"{p_price:.3f}"
            if old_s:
                try:
                    old_f = float(old_s)
                    if old_f > 0 and (p_price < 0.35 * old_f or p_price > 2.8 * old_f):
                        skipped_outlier += 1
                        continue
                except Exception:
                    pass
            matched += 1
            if old_s != new_s:
                rows[idx][COL] = new_s
                updated += 1
                print(f"STRICT_MATCH {old_s or 'EMPTY'} -> {new_s} | {en[:38]} == {p_name[:38]}")

    if updated > 0:
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(rows)

    print(f"HYPERMAX_V96_SUMMARY parsed={len(uniq)} matched={matched} updated={updated} skipped_outlier={skipped_outlier}")

if __name__ == "__main__":
    main()
