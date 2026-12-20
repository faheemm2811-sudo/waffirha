#!/usr/bin/env python3
"""Apply 10 field-verified receipt/shelf prices to prices.csv and verified.json."""
import csv
import json
import os
import sys

PRICES_CSV = "prices.csv"
VERIFIED_JSON = "verified.json"
VERIFIED_DATE = "2026-12-20"

# (store_column_name, product_id, exact_price_bhd, note)
UPDATES = [
    # نستو هايبرماركت (8 confirmed updates)
    ("نستو هايبرماركت", "p1196", "13.990", "Abu Shaiba Basmati Rice 20kg (shelf tag)"),
    ("نستو هايبرماركت", "p1168", "2.290", "Al Kbous Tea Powder 450g (5000311241456)"),
    ("نستو هايبرماركت", "p1177", "2.475", "Three Cows Mozzarella Cheese (6281048110805)"),
    ("نستو هايبرماركت", "p1175", "3.190", "Gold Sugar 20Lb (2010100009313)"),
    ("نستو هايبرماركت", "p2781", "1.790", "Nadec Cream Jar 2x500g (6281057001408)"),
    ("نستو هايبرماركت", "p1560", "3.190", "Noor Sunflower Oil 2x1.5L (6291003304316)"),
    ("نستو هايبرماركت", "p2234", "0.575", "KDD Thick Cream 250ml (6271002195511)"),
    ("نستو هايبرماركت", "p1759", "2.490", "Fairy 2x800ml (shelf tag)"),
    # ميغامارت (2 confirmed updates)
    ("ميغامارت", "p1196", "14.900", "Abu Shaiba Basmati Rice 20kg (6084001010460)"),
    ("ميغامارت", "p1179", "2.995", "Tayebat Chicken Burger (5033712260016)"),
]


def main():
    if not os.path.exists(PRICES_CSV):
        print(f"ERROR: {PRICES_CSV} not found.", file=sys.stderr)
        sys.exit(1)

    with open(PRICES_CSV, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        if not fieldnames:
            print("ERROR: Empty CSV header.", file=sys.stderr)
            sys.exit(1)
        rows = list(reader)

    id_col = "id" if "id" in fieldnames else fieldnames[0]
    row_by_id = {str(r.get(id_col, "")).strip(): r for r in rows}

    # Verify target store columns exist
    missing_cols = sorted({s for s, _, _, _ in UPDATES if s not in fieldnames})
    if missing_cols:
        print(f"ERROR: Missing store columns in {PRICES_CSV}: {missing_cols}", file=sys.stderr)
        sys.exit(1)

    updated_count = 0
    same_count = 0
    missing_pids = []

    for store, pid, new_val, note in UPDATES:
        row = row_by_id.get(pid)
        if row is None:
            print(f"MISS {pid} ({store}) - {note}")
            missing_pids.append((store, pid))
            continue
        old_val = str(row.get(store, "")).strip()
        if old_val == new_val:
            print(f"SAME {pid} | {store} | {new_val} | {note}")
            same_count += 1
        else:
            row[store] = new_val
            print(f"UPDATED {pid} | {store} | {old_val or 'BLANK'} -> {new_val} | {note}")
            updated_count += 1

    with open(PRICES_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    # Mark updated entries as freshly verified in verified.json (if present)
    if os.path.exists(VERIFIED_JSON):
        try:
            with open(VERIFIED_JSON, "r", encoding="utf-8") as f:
                vdata = json.load(f)
        except Exception:
            vdata = {}
        if isinstance(vdata, dict):
            verified_map = vdata.get("verified")
            if not isinstance(verified_map, dict):
                verified_map = {}
                vdata["verified"] = verified_map
            dates_map = vdata.get("verified_dates")
            if not isinstance(dates_map, dict):
                dates_map = {}
                vdata["verified_dates"] = dates_map

            for store, pid, _, _ in UPDATES:
                if pid not in row_by_id:
                    continue
                s_list = verified_map.get(store)
                if not isinstance(s_list, list):
                    s_list = []
                    verified_map[store] = s_list
                if pid not in s_list:
                    s_list.append(pid)
                s_dates = dates_map.get(store)
                if not isinstance(s_dates, dict):
                    s_dates = {}
                    dates_map[store] = s_dates
                s_dates[pid] = VERIFIED_DATE

            with open(VERIFIED_JSON, "w", encoding="utf-8") as f:
                json.dump(vdata, f, ensure_ascii=False, indent=2)
                f.write("\n")

    print(
        f"SUMMARY updated={updated_count} same={same_count} "
        f"missing={len(missing_pids)} date={VERIFIED_DATE}"
    )


if __name__ == "__main__":
    main()
