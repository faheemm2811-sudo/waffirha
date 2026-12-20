#!/usr/bin/env python3
"""Safe outlier quarantine script for Waffirha Bahrain (prices.csv).

Quarantines ONLY extreme cross-store price outliers (<= 55% or >= 210% of peer
median when >= 3 stores list the product). Never invents or replaces prices.

- Wide format (default in Waffirha): clears the single suspicious store cell.
- Long format: drops the single suspicious offer row.
- Saves every removed entry with full metadata to price_quarantine.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone

CSV_PATH = os.environ.get("PRICES_CSV", "prices.csv")
QUARANTINE_PATH = os.environ.get("QUARANTINE_JSON", "price_quarantine.json")

LOW_RATIO_THRESHOLD = 0.55   # <= 55% of peer median (e.g. carton/pack mismatch)
HIGH_RATIO_THRESHOLD = 2.10  # >= 210% of peer median (e.g. twin-pack/carton as single)
MIN_PEERS = 3                # Require at least 3 store prices to judge outliers
MAX_LOG_ITEMS = 60

NAME_KEYS = ("name", "product", "product_name", "title", "item", "name_en", "name_ar", "ar_name", "en_name")
ID_KEYS = ("id", "product_id", "sku", "code", "barcode")
STORE_KEYS = ("store", "store_name", "market", "shop", "supermarket", "retailer", "source", "merchant")
PRICE_KEYS = ("price", "current_price", "sale_price", "offer_price", "amount", "bhd")
OLD_PRICE_KEYS = ("old_price", "was_price", "original_price", "regular_price", "prev_price", "list_price")
CAT_KEYS = ("category", "cat", "subcategory", "group", "section")


def parse_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.lower() in ("-", "n/a", "na", "none", "null", "nan", "—"):
        return None
    s = re.sub(r"(?i)(bhd|bd|د\.ب|د\.ب\.|دينار|,|\s)", "", s)
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫", "0123456789."))
    m = re.search(r"\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        val = float(m.group(0))
    except ValueError:
        return None
    if math.isnan(val) or math.isinf(val) or val < 0:
        return None
    return val


def normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", (text or "").lower()).strip()


def find_column(headers: list[str], candidates: tuple[str, ...]) -> str | None:
    lower_map = {h.strip().lower(): h for h in headers}
    for c in candidates:
        if c in lower_map:
            return lower_map[c]
    for h in headers:
        hl = h.strip().lower()
        for c in candidates:
            if c in hl and not any(bad in hl for bad in ("url", "link", "img", "image", "date", "time", "updated")):
                return h
    return None


def find_store_price_columns(headers: list[str], used: set[str], sample_rows: list[dict[str, str]]) -> list[str]:
    price_cols: list[str] = []
    ignore_words = (
        "id", "sku", "code", "barcode", "name", "title", "item", "product",
        "cat", "group", "section", "sub", "brand", "unit", "size", "weight",
        "qty", "count", "url", "link", "img", "image", "photo", "desc",
        "date", "time", "updated", "note", "status", "verified", "offer",
        "discount", "pct", "percent", "emoji", "icon",
    )
    for h in headers:
        if h in used:
            continue
        hl = h.strip().lower()
        if any(w in hl for w in ignore_words):
            continue
        vals = [parse_float(r.get(h)) for r in sample_rows]
        non_empty = [r.get(h, "").strip() for r in sample_rows if (r.get(h) or "").strip()]
        if not non_empty:
            continue
        numeric_hits = sum(1 for v in vals if v is not None and 0 < v < 500)
        if numeric_hits >= max(3, int(len(non_empty) * 0.5)):
            price_cols.append(h)
    return price_cols


def fmt_bhd(val: float) -> str:
    return f"{val:.3f} BHD"


def main() -> int:
    parser = argparse.ArgumentParser(description="Quarantine extreme price outliers in prices.csv")
    parser.add_argument("--dry-run", action="store_true", help="Report what would be removed without writing files")
    args = parser.parse_args()

    if not os.path.exists(CSV_PATH):
        print(f"ERROR: Could not find {CSV_PATH}")
        return 1

    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        headers = list(reader.fieldnames or [])
        rows = list(reader)

    if not rows or not headers:
        print("ERROR: CSV is empty or missing headers.")
        return 1

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    id_col = find_column(headers, ID_KEYS)
    name_col = find_column(headers, NAME_KEYS)
    store_col = find_column(headers, STORE_KEYS)
    price_col = find_column(headers, PRICE_KEYS)
    old_price_col = find_column(headers, OLD_PRICE_KEYS)
    cat_col = find_column(headers, CAT_KEYS)

    quarantined: list[dict[str, object]] = []
    removed_low = 0
    removed_high = 0

    if store_col and price_col:
        mode = "LONG"
        groups: dict[str, list[tuple[int, str, float]]] = defaultdict(list)
        for idx, row in enumerate(rows):
            pid = (row.get(id_col or "") or "").strip() if id_col else ""
            name = (row.get(name_col or "") or "").strip() if name_col else f"row-{idx + 2}"
            store = (row.get(store_col) or "").strip() or "unknown"
            price = parse_float(row.get(price_col))
            if price is None or price <= 0:
                continue
            key = pid.lower() if pid else normalize_key(name)
            groups[key].append((idx, store, price))

        drop_indices: set[int] = set()
        for entries in groups.values():
            unique_stores = {e[1] for e in entries}
            if len(entries) < MIN_PEERS or len(unique_stores) < MIN_PEERS:
                continue
            med = statistics.median([e[2] for e in entries])
            if med <= 0:
                continue
            for idx, store, price in entries:
                ratio = price / med
                reason = None
                if ratio <= LOW_RATIO_THRESHOLD:
                    reason = "low_outlier"
                    removed_low += 1
                elif ratio >= HIGH_RATIO_THRESHOLD:
                    reason = "high_outlier"
                    removed_high += 1
                if reason:
                    drop_indices.add(idx)
                    row = rows[idx]
                    quarantined.append({
                        "product_id": (row.get(id_col or "") or "").strip() if id_col else "",
                        "product_name": (row.get(name_col or "") or "").strip() if name_col else f"row-{idx + 2}",
                        "store": store,
                        "removed_price": round(price, 3),
                        "peer_median": round(med, 3),
                        "ratio": round(ratio, 3),
                        "reason": reason,
                        "quarantined_at": now,
                    })

        new_rows = [r for idx, r in enumerate(rows) if idx not in drop_indices]
    else:
        mode = "WIDE"
        used = {c for c in (id_col, name_col, store_col, old_price_col, cat_col) if c}
        store_cols = find_store_price_columns(headers, used, rows[:100])
        if not store_cols:
            print("ERROR: Could not detect store price columns.")
            return 1
        print(f"Detected {len(store_cols)} store columns: {', '.join(store_cols)}")
        new_rows = []
        for idx, row in enumerate(rows):
            updated = dict(row)
            pid = (row.get(id_col or "") or "").strip() if id_col else ""
            name = (row.get(name_col or "") or "").strip() if name_col else f"row-{idx + 2}"

            store_vals: list[tuple[str, float]] = []
            for col in store_cols:
                price = parse_float(row.get(col))
                if price is not None and price > 0:
                    store_vals.append((col, price))

            if len(store_vals) >= MIN_PEERS:
                med = statistics.median([v for _, v in store_vals])
                if med > 0:
                    for col, price in store_vals:
                        ratio = price / med
                        reason = None
                        if ratio <= LOW_RATIO_THRESHOLD:
                            reason = "low_outlier"
                            removed_low += 1
                        elif ratio >= HIGH_RATIO_THRESHOLD:
                            reason = "high_outlier"
                            removed_high += 1
                        if reason:
                            updated[col] = ""
                            quarantined.append({
                                "product_id": pid,
                                "product_name": name,
                                "store": col,
                                "removed_price": round(price, 3),
                                "peer_median": round(med, 3),
                                "ratio": round(ratio, 3),
                                "reason": reason,
                                "quarantined_at": now,
                            })
            new_rows.append(updated)

    print(f"WAFFIRHA OUTLIER QUARANTINE — {now}")
    print(f"Mode: {mode} | Dry-run: {args.dry_run}")
    print(f"Total quarantined: {len(quarantined)} (low={removed_low}, high={removed_high})")

    for item in quarantined[:MAX_LOG_ITEMS]:
        print(
            f"  - [{item['reason']}] {item['product_id']} | {item['product_name']} "
            f"@ {item['store']}: removed {fmt_bhd(float(item['removed_price']))} "
            f"(median {fmt_bhd(float(item['peer_median']))}, {float(item['ratio']) * 100:.0f}%)"
        )
    if len(quarantined) > MAX_LOG_ITEMS:
        print(f"  ... and {len(quarantined) - MAX_LOG_ITEMS} more saved in {QUARANTINE_PATH}")

    if args.dry_run:
        print("DRY RUN: No files modified.")
        return 0

    if not quarantined:
        print("No extreme outliers found. prices.csv left unchanged.")
        return 0

    # Write cleaned prices.csv preserving exact delimiter & header order
    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=headers, delimiter=dialect.delimiter, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(new_rows)

    # Merge or write quarantine log
    existing_items: list[dict[str, object]] = []
    if os.path.exists(QUARANTINE_PATH):
        try:
            with open(QUARANTINE_PATH, "r", encoding="utf-8") as qf:
                loaded = json.load(qf)
                if isinstance(loaded, dict) and isinstance(loaded.get("items"), list):
                    existing_items = loaded["items"]
        except (ValueError, OSError):
            existing_items = []

    combined = existing_items + quarantined
    payload = {
        "updated_at": now,
        "last_run_removed": len(quarantined),
        "total_quarantined": len(combined),
        "thresholds": {
            "low_ratio": LOW_RATIO_THRESHOLD,
            "high_ratio": HIGH_RATIO_THRESHOLD,
            "min_peers": MIN_PEERS,
        },
        "items": combined,
    }
    with open(QUARANTINE_PATH, "w", encoding="utf-8") as qf:
        json.dump(payload, qf, ensure_ascii=False, indent=2)

    print(f"CLEANED {CSV_PATH} and logged {len(quarantined)} entries to {QUARANTINE_PATH}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
