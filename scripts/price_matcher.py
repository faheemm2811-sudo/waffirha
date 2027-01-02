import csv
import datetime
import json
import re
import statistics

PRICES_CSV = "prices.csv"
IMAGES_JSON = "images.json"
RAW_OFFERS_FILE = "raw_offers.json"

STOP_WORDS = {
    "the", "and", "with", "for", "pack", "pcs", "pc", "piece", "pieces",
    "special", "offer", "free", "fresh", "new", "original", "classic",
    "regular", "box", "bag", "jar", "bottle", "can", "tin", "pouch",
    "sachet", "per", "approx", "imported", "local", "bahrain", "size",
    "in", "of", "by", "x",
}

def normalize_text(s):
    s = (s or "").lower()
    # Common spelling unifications
    s = s.replace("yoghurt", "yogurt").replace("flavour", "flavor").replace("litre", "l")
    s = s.replace("colour", "color").replace("gms", "g").replace("gm", "g").replace("ltr", "l")
    s = re.sub(r"[^a-z0-9\u0600-\u06ff.\s]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def extract_size(text):
    """Return canonical (unit_family, value_in_base_unit) or None.
    Base units: weight -> grams, volume -> ml, count -> pcs.
    Handles multipacks like 2x500g -> ('g', 1000.0).
    """
    low = normalize_text(text)
    # Multipack: e.g. 2x500g, 6 x 200 ml
    mm = re.search(r"(\d+)\s*x\s*(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", low)
    if mm:
        mult = float(mm.group(1))
        val = float(mm.group(2)) * mult
        unit = mm.group(3)
        if unit == "kg":
            return ("g", round(val * 1000, 1))
        if unit == "l":
            return ("ml", round(val * 1000, 1))
        return (unit, round(val, 1))
    # Single size
    m = re.search(r"\b(\d+(?:\.\d+)?)\s*(kg|g|ml|l)\b", low)
    if m:
        val = float(m.group(1))
        unit = m.group(2)
        if unit == "kg":
            return ("g", round(val * 1000, 1))
        if unit == "l":
            return ("ml", round(val * 1000, 1))
        return (unit, round(val, 1))
    return None

def sizes_compatible(s1, s2):
    # If both have sizes, require same family and within 8% tolerance
    if s1 and s2:
        if s1[0] != s2[0]:
            return False
        hi = max(s1[1], s2[1])
        lo = min(s1[1], s2[1])
        return hi > 0 and (lo / hi) >= 0.92
    # If only one has a size, be conservative (don't falsely merge unknown pack)
    if s1 or s2:
        return False
    return True

def core_tokens(text):
    low = normalize_text(text)
    # Remove size expressions before token comparison
    low = re.sub(r"\b\d+(?:\.\d+)?\s*(kg|g|ml|l|pcs|pc)\b", " ", low)
    low = re.sub(r"\d+\s*x\s*\d+(?:\.\d+)?", " ", low)
    toks = [t for t in low.split() if len(t) >= 2 and t not in STOP_WORDS and not t.isdigit()]
    return set(toks)

def extract_numeric_prices(row, store_cols):
    vals = []
    for c in store_cols:
        raw = (row.get(c) or "").strip()
        if not raw:
            continue
        try:
            v = float(raw)
            if 0.05 <= v <= 100.0:
                vals.append(v)
        except Exception:
            pass
    return vals

def main():
    with open(RAW_OFFERS_FILE, encoding="utf-8") as f:
        raw_data = json.load(f)
    offers = raw_data.get("offers", [])

    with open(PRICES_CSV, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    with open(IMAGES_JSON, encoding="utf-8") as f:
        img_data = json.load(f)
    images_map = img_data.get("images", {}) if isinstance(img_data, dict) else {}

    meta_cols = {"id", "name", "en", "ar", "product", "category", "cat", "brand", "size", "unit", "barcode", "image", "updated_at", "best_price", "best_store"}
    store_cols = [c for c in fieldnames if c not in meta_cols]

    # Index existing rows
    by_barcode = {}
    indexed_rows = []
    for r in rows:
        bc = (r.get("barcode") or "").strip() if "barcode" in r else ""
        if bc and re.match(r"^\d{8,14}$", bc):
            by_barcode[bc] = r
        # Combine English/name/ar text for matching
        name_text = " ".join([(r.get(c) or "") for c in ("name", "en", "ar", "product") if c in r]).strip()
        toks = core_tokens(name_text)
        sz = extract_size(name_text + " " + (r.get("size") or ""))
        indexed_rows.append((r, toks, sz, name_text))

    # Build inverted index by token for fast matching
    inv = {}
    for idx, (_, toks, _, _) in enumerate(indexed_rows):
        for t in toks:
            inv.setdefault(t, []).append(idx)

    matched_barcode = 0
    matched_token_size = 0
    prices_filled = 0
    prices_updated = 0
    photos_filled = 0
    skipped_outlier = 0
    unmatched = 0
    sample_matches = []

    for o in offers:
        col = o.get("col", "")
        if col not in fieldnames:
            unmatched += 1
            continue
        price = float(o["price"])
        bc = (o.get("barcode") or "").strip()

        target = None
        method = ""
        if bc and bc in by_barcode:
            target = by_barcode[bc]
            method = "barcode"
        else:
            otoks = core_tokens(o["name"])
            osz = extract_size(o["name"])
            if len(otoks) < 2:
                unmatched += 1
                continue
            # Gather candidate rows sharing >= 2 tokens
            counts = {}
            for t in otoks:
                for idx in inv.get(t, []):
                    counts[idx] = counts.get(idx, 0) + 1
            best_score = 0.0
            best_row = None
            for idx, shared in counts.items():
                if shared < 2:
                    continue
                r, rtoks, rsz, _ = indexed_rows[idx]
                if not sizes_compatible(osz, rsz):
                    continue
                union = len(otoks | rtoks)
                if union == 0:
                    continue
                jacc = shared / union
                # Require high precision overlap (avoid false merges)
                if jacc >= 0.65 or (shared >= 3 and shared / max(1, min(len(otoks), len(rtoks))) >= 0.80):
                    if jacc > best_score:
                        best_score = jacc
                        best_row = r
            if best_row is not None:
                target = best_row
                method = f"tok+size({best_score:.2f})"

        if target is None:
            unmatched += 1
            continue

        # Median outlier protection against existing store prices
        existing_vals = extract_numeric_prices(target, store_cols)
        if len(existing_vals) >= 2:
            med = statistics.median(existing_vals)
            if med > 0 and (price >= med * 1.90 or price <= med * 0.42):
                skipped_outlier += 1
                continue

        if method == "barcode":
            matched_barcode += 1
        else:
            matched_token_size += 1

        rid = (target.get("id") or "").strip()
        old_raw = (target.get(col) or "").strip()
        new_str = f"{price:.3f}"
        if not old_raw:
            target[col] = new_str
            prices_filled += 1
            if len(sample_matches) < 12:
                sample_matches.append(f"FILL  {rid} | {col} | {new_str} | {method} | {o['name'][:45]}")
        else:
            try:
                old_val = float(old_raw)
                if abs(old_val - price) >= 0.005:
                    target[col] = new_str
                    prices_updated += 1
                    if len(sample_matches) < 12:
                        sample_matches.append(f"UPD   {rid} | {col} | {old_val:.3f}->{new_str} | {method} | {o['name'][:45]}")
            except Exception:
                target[col] = new_str
                prices_filled += 1

        if rid and o.get("image") and not images_map.get(rid):
            images_map[rid] = o["image"]
            photos_filled += 1

    # Write prices.csv preserving UTF-8 BOM
    with open(PRICES_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    # Write images.json
    if isinstance(img_data, dict):
        # wf-bad-img-guard
        import re as _wf_re
        _wf_bad_re = _wf_re.compile(r'(?:placeholder|no[-_]?image|default|logo|blank|banner|promo|offer|poster|collage|lifestyle|family[-_]?pack[-_]?banner|loader|spinner|data:image|[-_](?:[2-9]|10)\.(?:jpg|jpeg|png|webp))', _wf_re.I)
        images_map = {k: v for k, v in images_map.items() if isinstance(v, str) and not _wf_bad_re.search(v)}
        img_data["images"] = images_map
        img_data["count"] = len(images_map)
        img_data["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(IMAGES_JSON, "w", encoding="utf-8") as f:
            json.dump(img_data, f, ensure_ascii=False, indent=2)

    print(f"OFFERS_IN={len(offers)} ROWS_TOTAL={len(rows)}")
    print(f"MATCHED_BARCODE={matched_barcode} MATCHED_TOKEN_SIZE={matched_token_size}")
    print(f"PRICES_FILLED={prices_filled} PRICES_UPDATED={prices_updated} PHOTOS_FILLED={photos_filled}")
    print(f"SKIPPED_OUTLIER={skipped_outlier} UNMATCHED={unmatched}")
    for line in sample_matches:
        print(line)
    print("PRICE_MATCHER_OK")

if __name__ == "__main__":
    main()
