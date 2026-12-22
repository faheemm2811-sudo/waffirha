#!/usr/bin/env python3
"""
patch_nuts_and_labels_v894.py
Surgical, safe v8.9.4 polish:
1. Add nuts icon rule (🥜) inside window.wfPickIcon in index.html
   (placed after milk/cheese and right before bread, with word boundary on لوز
    so حليب لوز stays 🥛 and لوزين stays 🍞).
2. Fix 5 reversed literal Arabic product names in prices.csv (name_ar column ONLY;
   zero price cells, zero IDs, zero row counts modified).
3. Dynamically bump sw.js cache version by +1 (e.g., waffirha-v101 -> waffirha-v102).
"""
import csv
from pathlib import Path
import re
import sys

LABEL_FIXES = {
    "زبدة كيك 300 جم (Sara)": "كيك زبدة 300 جم (Sara)",
    "شوكولاتة كيك 300 جم (Sara)": "كيك شوكولاتة 300 جم (Sara)",
    "قليل الدسم أرز 130 جم": "كعك أرز قليل الدسم 130 جم",
    "زبدة خبز وولكرز 150 جم": "بسكويت زبدة وولكرز 150 جم",
    "زبدة وولكرز 40 جم": "بسكويت زبدة وولكرز 40 جم",
}


def patch_index():
    p = Path("index.html")
    if not p.exists():
        print("ERROR: index.html not found")
        return False

    html = p.read_text(encoding="utf-8")
    if "['\\u1f95c'" in html or "'🥜'" in html:
        print("SKIP index.html: nuts icon rule already present")
        return False

    # Anchor on the bread rule (v8.9.3 moved bread right above egg)
    bread_line = "    [/خبز|توست|صمون|كرواسون|كعك|كيك|bread|toast|bakery/i, '🍞', '#FFEDD5'],"
    nuts_rule = (
        "    [/مكسرات|فستق|كاجو|بندق|فول\\s*سوداني|(?:^|[\\s\\-\\(\\),،\\/])(?:لوز|جوز)(?=$|[\\s\\-\\(\\),،\\/])|\\b(?:mixed\\s+)?nuts\\b|\\balmonds?\\b|\\bcashews?\\b|\\bpistachios?\\b|\\bwalnuts?\\b|\\bhazelnuts?\\b|\\bpeanuts?\\b/i, '🥜', '#FEF3C7'],\n"
    )
    if bread_line not in html:
        print("WARN: bread rule anchor not found in index.html")
        return False

    new_html = html.replace(bread_line, nuts_rule + bread_line, 1)
    p.write_text(new_html, encoding="utf-8")
    print("PATCHED index.html: added nuts_icon_rule (🥜) before bread rule")
    return True


def patch_csv():
    updated_files = 0
    for csv_path in (Path("prices.csv"), Path("data/prices.csv")):
        if not csv_path.exists():
            continue
        raw = csv_path.read_text(encoding="utf-8-sig")
        has_bom = csv_path.read_bytes().startswith(b"\xef\xbb\xbf")
        lines = raw.splitlines()
        if not lines:
            continue
        rows = list(csv.reader(lines))
        header = rows[0]
        try:
            name_idx = header.index("name_ar")
        except ValueError:
            name_idx = 1 if len(header) > 1 else -1
        if name_idx < 0:
            print(f"WARN: no name_ar column in {csv_path}")
            continue

        fixed_count = 0
        for r in rows[1:]:
            if name_idx >= len(r):
                continue
            cur = r[name_idx].strip()
            if cur in LABEL_FIXES:
                r[name_idx] = LABEL_FIXES[cur]
                fixed_count += 1
            else:
                # Safe fallback: exact substring replace only if whole label matches after stripping extra spaces
                norm = " ".join(cur.split())
                if norm in LABEL_FIXES:
                    r[name_idx] = LABEL_FIXES[norm]
                    fixed_count += 1

        if fixed_count > 0:
            out_enc = "utf-8-sig" if has_bom else "utf-8"
            with csv_path.open("w", encoding=out_enc, newline="") as f:
                writer = csv.writer(f)
                writer.writerows(rows)
            print(f"PATCHED {csv_path}: fixed {fixed_count} reversed Arabic names (0 prices touched)")
            updated_files += 1
        else:
            print(f"CSV_CHECK {csv_path}: 0 matching reversed names found")
    return updated_files > 0


def bump_sw():
    sw = Path("sw.js")
    if not sw.exists():
        print("WARN: sw.js not found")
        return False
    content = sw.read_text(encoding="utf-8")
    m = re.search(r"waffirha-v(\d+)", content)
    if not m:
        print("WARN: no waffirha-vN marker found in sw.js")
        return False
    old_v = int(m.group(1))
    new_v = old_v + 1
    sw.write_text(re.sub(r"waffirha-v\d+", f"waffirha-v{new_v}", content), encoding="utf-8")
    print(f"SW_BUMP: waffirha-v{old_v} -> waffirha-v{new_v}")
    return True


def main():
    c1 = patch_index()
    c2 = patch_csv()
    if c1 or c2:
        bump_sw()
        print("RESULT: OK")
    else:
        print("RESULT: NO_CHANGES")
    return 0


if __name__ == "__main__":
    sys.exit(main())
