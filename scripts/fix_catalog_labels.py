#!/usr/bin/env python3
"""
fix_catalog_labels.py — Safe catalog label & category cleanup for Waffirha Bahrain.

GUARANTEE:
  - NEVER modifies any store price column or product ID.
  - Verifies bit-for-bit integrity of every non-label column before writing.
  - Fixes verified Arabic translation bugs, wrong shared categories (affecting
    both AR & EN pages), gallon->جم unit bugs, and missing decimal points.

Usage:
  python3 scripts/fix_catalog_labels.py            # apply fixes to prices.csv
  python3 scripts/fix_catalog_labels.py --dry-run  # preview without writing
"""

import csv
import re
import sys
from pathlib import Path
from collections import Counter

CSV_PATH = Path("prices.csv")

# Verified categories used in Waffirha
CAT_ESSENTIALS = "أساسيات"
CAT_DRINKS = "مشروبات"
CAT_PRODUCE = "خضروات وفواكه"
CAT_DAIRY = "ألبان وأجبان"
CAT_MEAT = "لحوم ودواجن"
CAT_BAKERY = "مخبوزات وحلويات"
CAT_PERSONAL = "عناية شخصية"
CAT_CLEANERS = "منظفات"

# Explicit verified ID -> category overrides (from prices.csv audit)
ID_CATEGORY_OVERRIDES = {
    # Noodles / shower gel wrongly in مشروبات from Fantastic/Fantasy
    "p3615": CAT_ESSENTIALS,
    "p1941": CAT_PERSONAL,
    # Water wipes / micellar / watermelon / strips / lentils / slim noodles wrongly in مشروبات
    "p1428": CAT_PERSONAL,
    "p1804": CAT_PERSONAL,
    "p3299": CAT_PERSONAL,
    "p3335": CAT_PRODUCE,
    "p3957": CAT_PRODUCE,
    "p3634": CAT_PERSONAL,
    "p3010": CAT_ESSENTIALS,
    "p3978": CAT_ESSENTIALS,
    # Personal care / hair care wrongly in ألبان وأجبان from cream / butter
    "p1407": CAT_PERSONAL,
    "p1413": CAT_PERSONAL,
    "p1416": CAT_PERSONAL,
    "p1427": CAT_PERSONAL,
    "p1436": CAT_PERSONAL,
    "p1445": CAT_PERSONAL,
    "p1446": CAT_PERSONAL,
    "p2378": CAT_PERSONAL,
    "p3208": CAT_PERSONAL,
    "p3352": CAT_PERSONAL,
    "p3428": CAT_PERSONAL,
    "p3594": CAT_PERSONAL,
    "p3595": CAT_PERSONAL,
    "p3624": CAT_PERSONAL,
    "p3647": CAT_PERSONAL,
    "p3826": CAT_PERSONAL,
    "p3924": CAT_PERSONAL,
    "p4070": CAT_PERSONAL,
    # Scouring cream & dishwash/cleaners wrongly in ألبان وأجبان / خضروات وفواكه
    "p3047": CAT_CLEANERS,
    "p1925": CAT_CLEANERS,
    "p2318": CAT_CLEANERS,
    "p3461": CAT_CLEANERS,
    "p3601": CAT_CLEANERS,
    "p3681": CAT_CLEANERS,
    "p3850": CAT_CLEANERS,
    "p3911": CAT_CLEANERS,
    # Breads wrongly in لحوم ودواجن / خضروات وفواكه
    "p2049": CAT_BAKERY,
    "p2372": CAT_BAKERY,
    "p2780": CAT_BAKERY,
    "p2896": CAT_BAKERY,
    "p1801": CAT_BAKERY,
    "p2067": CAT_BAKERY,
}

# Explicit verified ID -> (old_substr, new_substr) missing-decimal fixes in Arabic names
ID_DECIMAL_FIXES = {
    "p1347": (r"(?<!\d\.)(?<!\d)48\s*لتر", "4.8 لتر"),
    "p1364": (r"(?<!\d\.)(?<!\d)29\s*لتر", "2.9 لتر"),
    "p1379": (r"(?<!\d\.)(?<!\d)89\s*لتر", "1.89 لتر"),
    "p1382": (r"(?<!\d\.)(?<!\d)78\s*لتر", "3.78 لتر"),
    "p1912": (r"(?<!\d\.)(?<!\d)25\s*لتر", "2.5 لتر"),
    "p3019": (r"(?<!\d\.)(?<!\d)185\s*لتر", "1.85 لتر"),
    "p3048": (r"(?<!\d\.)(?<!\d)78\s*لتر", "3.78 لتر"),
    "p3050": (r"(?<!\d\.)(?<!\d)235\s*لتر", "2.35 لتر"),
    "p4036": (r"(?<!\d\.)(?<!\d)78\s*لتر", "3.78 لتر"),
    "p4040": (r"(?<!\d\.)(?<!\d)189\s*لتر", "1.89 لتر"),
}

# Explicit IDs where Arabic water rose/blossom labels should be clean MSA
ID_FLORAL_WATER_IDS = {"p2652", "p2795", "p3818"}

# Known store column names (extra safety guard — never modified)
KNOWN_NON_LABEL_HINTS = (
    "لولو", "نستو", "رامز", "هايبر", "الجزيرة", "الأسرة", "ميغامارت",
    "ميدوي", "العوافي", "الحلي", "جواد", "برايد", "أنصار", "طلال",
    "داي تو داي", "المنتزه", "price", "bhd", "updated", "date", "url", "image", "img"
)

# Regex patterns for conservative English-grounded verification
RE_FANTA_WORD = re.compile(r"\bfanta\b", re.IGNORECASE)
RE_NON_DRINKING_WATER = re.compile(
    r"\b(wipes?|micellar|cleansing|water\s*proof|waterproof|water\s*melon|"
    r"rose\s*water|orange\s*blossom|lentils?|noodles?|serum|toner|"
    r"spray|mist|shower\s*gel|shampoo|conditioner|soap|dish\s*wash|detergent)\b",
    re.IGNORECASE,
)
RE_NON_DAIRY_CREAM = re.compile(
    r"\b(sudocrem|sebamed|cream\s*silk|hair\s*cream|vatika|bebecom|"
    r"scouring|creme\s*21|glow\s*&\s*lovely|fair\s*&\s*lovely|soft\s*cream|"
    r"baby\s*cream|beauty\s*cream|color\s*cream|colour\s*cream|leave\s*in|"
    r"face\s*cream|body\s*cream|hand\s*cream|skin\s*cream|shaving\s*cream|"
    r"cold\s*cream|cleansing\s*cream|moisturiz\w*|nivea|dove|garnier|"
    r"himalaya|schwarzkopf|vaseline|johnson'?s?)\b",
    re.IGNORECASE,
)
RE_CLEANER_EN = re.compile(
    r"\b(smac|teepol|pril|dish\s*wash|dishwash|scouring|bleach|"
    r"detergent|floor\s*cleaner|glass\s*cleaner|toilet\s*cleaner)\b",
    re.IGNORECASE,
)
RE_PERSONAL_EN = re.compile(
    r"\b(dove\s*bar|shea\s*butter.*bar|soap\s*bar|leave\s*in|"
    r"conditioner|shampoo|shower\s*gel|hair\s*cream|baby\s*wipes?)\b",
    re.IGNORECASE,
)
RE_BAKERY_EN = re.compile(
    r"\b(burger\s*buns?|hamburger\s*buns?|hot\s*dog\s*buns?|garlic\s*naan|garlic\s*baguette)\b",
    re.IGNORECASE,
)
RE_GALLON_EN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:gallons?|gal)\b", re.IGNORECASE)
RE_GRAM_EN = re.compile(r"\b\d+(?:\.\d+)?\s*(?:g|gm|gms|gram|grams)\b", re.IGNORECASE)


def pick_col(fieldnames, candidates):
    lower_map = {f.strip().lower(): f for f in fieldnames}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    for cand in candidates:
        for lf, orig in lower_map.items():
            if cand in lf:
                return orig
    return None


def clean_spaces(text: str) -> str:
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"\s+([،,.])", r"\1", text)
    text = re.sub(r"\(\s+", "(", text)
    text = re.sub(r"\s+\)", ")", text)
    return text.strip(" -–—،")


def main():
    dry_run = "--dry-run" in sys.argv
    if not CSV_PATH.exists():
        print(f"ERROR: {CSV_PATH} not found.")
        sys.exit(1)

    raw_bytes = CSV_PATH.read_bytes()
    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    encoding = "utf-8-sig" if has_bom else "utf-8"

    with CSV_PATH.open("r", encoding=encoding, newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        rows = list(reader)

    if not fieldnames or not rows:
        print("ERROR: prices.csv is empty or missing headers.")
        sys.exit(1)

    col_id = pick_col(fieldnames, ["id", "product_id", "sku"])
    col_ar = pick_col(fieldnames, ["name_ar", "ar_name", "arabic_name", "arabic", "title_ar", "name"])
    col_en = pick_col(fieldnames, ["name_en", "en_name", "english_name", "english", "title_en"])
    col_cat = pick_col(fieldnames, ["category", "cat", "section"])

    print(f"Detected columns -> id={col_id!r}, ar={col_ar!r}, en={col_en!r}, category={col_cat!r}")
    print(f"Total rows: {len(rows)}")

    if not col_ar or not col_cat:
        print("ERROR: Could not safely identify Arabic name and category columns.")
        sys.exit(1)

    # Extra safety: ensure detected label columns are never store/price columns
    for col in (col_ar, col_cat):
        low = col.lower()
        if any(h in low for h in KNOWN_NON_LABEL_HINTS):
            print(f"ERROR: Refusing to modify suspicious column {col!r}.")
            sys.exit(1)

    # Snapshot every non-label column for strict integrity assertion
    mutable_cols = {col_ar, col_cat}
    protected_cols = [c for c in fieldnames if c not in mutable_cols]
    protected_snapshot = [tuple(r[c] for c in protected_cols) for r in rows]

    stats = Counter()
    changes = []

    for row in rows:
        pid = (row.get(col_id) or "").strip() if col_id else ""
        ar_orig = row.get(col_ar) or ""
        en_text = (row.get(col_en) or "").strip() if col_en else ""
        cat_orig = row.get(col_cat) or ""

        ar_new = ar_orig
        cat_new = cat_orig
        reasons = []

        # 1. Explicit verified category override
        if pid in ID_CATEGORY_OVERRIDES and cat_new != ID_CATEGORY_OVERRIDES[pid]:
            cat_new = ID_CATEGORY_OVERRIDES[pid]
            reasons.append("id_cat_override")
            stats["id_cat_override"] += 1

        # 2. False فانتا from Fantastic / Fantasy
        if "فانتا" in ar_new and not RE_FANTA_WORD.search(en_text):
            if re.search(r"\bfantastic\b", en_text, re.IGNORECASE):
                ar_new = re.sub(r"\bفانتا\b", "فانتاستيك", ar_new)
            elif re.search(r"\bfantasy\b", en_text, re.IGNORECASE):
                ar_new = re.sub(r"\bفانتا\b", "فانتازي", ar_new)
            else:
                ar_new = re.sub(r"\bفانتا\b", "", ar_new)
            ar_new = clean_spaces(ar_new)
            reasons.append("fix_fanta")
            stats["fix_fanta"] += 1

        # 3. Floral waters (rose water / orange blossom water)
        if pid in ID_FLORAL_WATER_IDS and "مياه شرب" in ar_new:
            if re.search(r"orange\s*blossom", en_text, re.IGNORECASE):
                ar_new = ar_new.replace("مياه شرب", "ماء زهر")
            else:
                ar_new = ar_new.replace("مياه شرب", "ماء ورد")
            ar_new = clean_spaces(ar_new)
            reasons.append("fix_floral_water")
            stats["fix_floral_water"] += 1

        # 4. False مياه شرب on non-drinking-water products
        elif "مياه شرب" in ar_new and en_text and RE_NON_DRINKING_WATER.search(en_text):
            if re.search(r"rose\s*water", en_text, re.IGNORECASE):
                ar_new = ar_new.replace("مياه شرب", "ماء ورد")
            elif re.search(r"orange\s*blossom", en_text, re.IGNORECASE):
                ar_new = ar_new.replace("مياه شرب", "ماء زهر")
            else:
                ar_new = ar_new.replace("مياه شرب", "")
            ar_new = clean_spaces(ar_new)
            reasons.append("fix_water_label")
            stats["fix_water_label"] += 1

            # Fix category if still مشروبات
            if cat_new == CAT_DRINKS:
                if re.search(r"water\s*melon", en_text, re.IGNORECASE):
                    cat_new = CAT_PRODUCE
                elif re.search(r"\b(lentils?|noodles?)\b", en_text, re.IGNORECASE):
                    cat_new = CAT_ESSENTIALS
                elif re.search(r"\b(wipes?|micellar|cleansing|water\s*proof|waterproof|serum|toner|shampoo|soap|shower\s*gel)\b", en_text, re.IGNORECASE):
                    cat_new = CAT_PERSONAL
                elif re.search(r"\b(dish\s*wash|detergent)\b", en_text, re.IGNORECASE):
                    cat_new = CAT_CLEANERS
                if cat_new != cat_orig:
                    reasons.append("cat_from_water")
                    stats["cat_from_water"] += 1

        # 5. False قشطة on skincare / haircare / scouring cream
        if "قشطة" in ar_new and en_text and RE_NON_DAIRY_CREAM.search(en_text):
            ar_new = re.sub(r"\bقشطة\b", "كريم", ar_new)
            ar_new = clean_spaces(ar_new)
            reasons.append("fix_cream_label")
            stats["fix_cream_label"] += 1
            if cat_new == CAT_DAIRY:
                if re.search(r"\bscouring\b", en_text, re.IGNORECASE):
                    cat_new = CAT_CLEANERS
                else:
                    cat_new = CAT_PERSONAL
                reasons.append("cat_from_cream")
                stats["cat_from_cream"] += 1

        # 6. Pattern-based category fixes for cleaners, personal care, breads
        if en_text:
            if cat_new in (CAT_PRODUCE, CAT_DAIRY) and RE_CLEANER_EN.search(en_text):
                cat_new = CAT_CLEANERS
                reasons.append("cat_cleaner")
                stats["cat_cleaner"] += 1
            elif cat_new == CAT_DAIRY and RE_PERSONAL_EN.search(en_text):
                cat_new = CAT_PERSONAL
                reasons.append("cat_personal")
                stats["cat_personal"] += 1
            elif cat_new in (CAT_MEAT, CAT_PRODUCE) and RE_BAKERY_EN.search(en_text):
                cat_new = CAT_BAKERY
                reasons.append("cat_bakery")
                stats["cat_bakery"] += 1

        # 7. gallon -> جالون (instead of جم)
        if en_text and not RE_GRAM_EN.search(en_text):
            m_gal = RE_GALLON_EN.search(en_text)
            if m_gal:
                num_str = m_gal.group(1)
                pat = re.compile(rf"({re.escape(num_str)})\s*جم\b")
                if pat.search(ar_new):
                    ar_new = pat.sub(r"\1 جالون", ar_new)
                    reasons.append("fix_gallon")
                    stats["fix_gallon"] += 1
                elif pid in {"p1586", "p1926", "p2421", "p3837", "p3838", "p4107"} and re.search(r"(\d+(?:\.\d+)?)\s*جم\b", ar_new):
                    ar_new = re.sub(r"(\d+(?:\.\d+)?)\s*جم\b", r"\1 جالون", ar_new, count=1)
                    reasons.append("fix_gallon")
                    stats["fix_gallon"] += 1

        # 8. Missing decimal points in Arabic liter labels
        if pid in ID_DECIMAL_FIXES:
            pat, repl = ID_DECIMAL_FIXES[pid]
            updated = re.sub(pat, repl, ar_new)
            if updated != ar_new:
                ar_new = updated
                reasons.append("fix_decimal")
                stats["fix_decimal"] += 1

        # Record change
        if ar_new != ar_orig or cat_new != cat_orig:
            row[col_ar] = ar_new
            row[col_cat] = cat_new
            changes.append((pid, reasons, ar_orig, ar_new, cat_orig, cat_new))

    # Strict integrity check: ZERO protected / price cells modified
    for idx, row in enumerate(rows):
        after = tuple(row[c] for c in protected_cols)
        assert after == protected_snapshot[idx], f"ABORT: protected column changed at row {idx}!"

    print(f"PRICE_INTEGRITY: OK (0 of {len(rows) * len(protected_cols)} protected cells touched)")
    print(f"Total rows modified: {len(changes)}")
    if stats:
        print("Breakdown by rule:")
        for k, v in sorted(stats.items()):
            print(f"  - {k}: {v}")

    print("\n=== CHANGES LOG ===")
    for pid, reasons, ar_o, ar_n, cat_o, cat_n in changes[:200]:
        parts = [f"[{pid or '?'}] ({','.join(reasons)})"]
        if ar_o != ar_n:
            parts.append(f"AR: {ar_o!r} -> {ar_n!r}")
        if cat_o != cat_n:
            parts.append(f"CAT: {cat_o!r} -> {cat_n!r}")
        print("  " + " | ".join(parts))

    if len(changes) > 200:
        print(f"  ... ({len(changes) - 200} more changes)")

    if dry_run:
        print("\nDRY RUN: prices.csv was NOT modified.")
        return

    if not changes:
        print("\nNo changes needed.")
        return

    with CSV_PATH.open("w", encoding=encoding, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nSaved cleaned {CSV_PATH} ({len(rows)} rows, {len(changes)} updated).")


if __name__ == "__main__":
    main()
