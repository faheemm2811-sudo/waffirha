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

KNOWN_NON_STORE_HINTS = (
    "id", "name", "en", "ar", "title", "item", "product", "desc",
    "cat", "category", "sub", "brand", "size", "unit", "weight",
    "barcode", "ean", "upc", "sku", "img", "image", "photo", "url",
    "updated", "date", "best", "min", "max", "avg", "diff", "save",
    "verified", "note", "status",
)

def is_numeric_str(s):
    try:
        float(s)
        return True
    except Exception:
        return False

def normalize_text(s):
    s = (s or "").lower()
    s = s.replace("yoghurt", "yogurt").replace("flavour", "flavor").replace("litre", "l")
    s = s.replace("colour", "color").replace("gms", "g").replace("gm", "g").replace("ltr", "l")
    s = re.sub(r"[^a-z0-9\u0600-\u06ff.\s]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def extract_size(text):
    low = normalize_text(text)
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
    if s1 and s2:
        if s1[0] != s2[0]:
            return False
        hi = max(s1[1], s2[1])
        lo = min(s1[1], s2[1])
        return hi > 0 and (lo / hi) >= 0.90
    # If only one side has size, allow only via high token score check in caller
    return True

def core_tokens(text):
    low = normalize_text(text)
    low = re.sub(r"\b\d+(?:\.\d+)?\s*(kg|g|ml|l|pcs|pc)\b", " ", low)
    low = re.sub(r"\d+\s*x\s*\d+(?:\.\d+)?", " ", low)
    return {t for t in low.split() if len(t) >= 2 and t not in STOP_WORDS and not t.isdigit()}

def detect_columns(fieldnames, rows):
    """Automatically detect store price columns vs text/metadata columns."""
    store_cols = []
    text_cols = []
    barcode_cols = []
    for c in fieldnames:
        cl = c.lower().strip()
        if any(k in cl for k in ("barcode", "ean", "upc")):
            barcode_cols.append(c)
            continue
        if any(c == x or cl == x for x in ("id", "updated_at", "image", "url", "photo")):
            continue
        # Sample values to classify numeric store columns vs text columns
        vals = [(r.get(c) or "").strip() for r in rows[:300] if (r.get(c) or "").strip()]
        if not vals:
            # Empty column might still be a store column if Arabic store name
            if re.search(r"[\u0600-\u06ff]", c) and not any(k in cl for k in ("اسم", "فئة", "قسم", "تصنيف", "حجم", "ماركة")):
                store_cols.append(c)
            continue
        num_ratio = sum(1 for v in vals if is_numeric_str(v)) / len(vals)
        has_latin_or_ar = sum(1 for v in vals if re.search(r"[a-zA-Z\u0600-\u06ff]", v)) / len(vals)
        if num_ratio >= 0.70 and not any(k in cl for k in KNOWN_NON_STORE_HINTS):
            store_cols.append(c)
        elif has_latin_or_ar >= 0.50 and cl not in ("category", "cat", "قسم", "تصنيف", "فئة", "best_store"):
            text_cols.append(c)
    return store_cols, text_cols, barcode_cols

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

    store_cols, text_cols, barcode_cols = detect_columns(fieldnames, rows)
    print(f"DETECTED store_cols={store_cols}")
    print(f"DETECTED text_cols={text_cols} barcode_cols={barcode_cols}")

    by_barcode = {}
    indexed_rows = []
    for r in rows:
        for bc_col in barcode_cols:
            bc = (r.get(bc_col) or "").strip()
            if bc and re.match(r"^\d{8,14}$", bc):
                by_barcode[bc] = r
        # Combine ALL detected text columns (name, en, ar, brand, size, etc.)
        name_text = " ".join([(r.get(c) or "") for c in text_cols]).strip()
        toks = core_tokens(name_text)
        sz = extract_size(name_text)
        indexed_rows.append((r, toks, sz, name_text))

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
    by_store_stats = {}

    for o in offers:
        col = o.get("col", "")
        st = o.get("store", col)
        by_store_stats.setdefault(st, {"in": 0, "matched": 0, "filled": 0, "updated": 0, "photos": 0})
        by_store_stats[st]["in"] += 1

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
                both_sized = bool(osz and rsz)
                # Stricter threshold when one side lacks explicit size
                ok = (
                    (both_sized and (jacc >= 0.55 or (shared >= 3 and shared / max(1, min(len(otoks), len(rtoks))) >= 0.78)))
                    or (not both_sized and jacc >= 0.80)
                )
                if ok and jacc > best_score:
                    best_score = jacc
                    best_row = r
            if best_row is not None:
                target = best_row
                method = f"tok+size({best_score:.2f})"

        if target is None:
            unmatched += 1
            continue

        existing_vals = extract_numeric_prices(target, store_cols)
        if len(existing_vals) >= 2:
            med = statistics.median(existing_vals)
            if med > 0 and (price >= med * 1.90 or price <= med * 0.42):
                skipped_outlier += 1
                continue

        by_store_stats[st]["matched"] += 1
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
            by_store_stats[st]["filled"] += 1
            if len(sample_matches) < 15:
                sample_matches.append(f"FILL {rid} | {st} | {new_str} | {method} | {o['name'][:42]}")
        else:
            try:
                old_val = float(old_raw)
                if abs(old_val - price) >= 0.005:
                    target[col] = new_str
                    prices_updated += 1
                    by_store_stats[st]["updated"] += 1
                    if len(sample_matches) < 15:
                        sample_matches.append(f"UPD  {rid} | {st} | {old_val:.3f}->{new_str} | {method} | {o['name'][:42]}")
            except Exception:
                target[col] = new_str
                prices_filled += 1
                by_store_stats[st]["filled"] += 1

        if rid and o.get("image") and not images_map.get(rid):
            images_map[rid] = o["image"]
            photos_filled += 1
            by_store_stats[st]["photos"] += 1

    with open(PRICES_CSV, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    if isinstance(img_data, dict):
        img_data["images"] = images_map
        img_data["count"] = len(images_map)
        img_data["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(IMAGES_JSON, "w", encoding="utf-8") as f:
            json.dump(img_data, f, ensure_ascii=False, indent=2)

    print(f"OFFERS_IN={len(offers)} ROWS_TOTAL={len(rows)}")
    print(f"MATCHED_BARCODE={matched_barcode} MATCHED_TOKEN_SIZE={matched_token_size}")
    print(f"PRICES_FILLED={prices_filled} PRICES_UPDATED={prices_updated} PHOTOS_FILLED={photos_filled}")
    print(f"SKIPPED_OUTLIER={skipped_outlier} UNMATCHED={unmatched}")
    print(f"BY_STORE_STATS={by_store_stats}")
    for line in sample_matches:
        print(line)
    print("PRICE_MATCHER_V2_OK")

if __name__ == "__main__":
    main()
