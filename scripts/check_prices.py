#!/usr/bin/env python3
"""Read-only price honesty & anomaly checker for Waffirha Bahrain (prices.csv).

Supports both:
  - Long format: one row per product + store offer
  - Wide format: one row per product with multiple store price columns

Never modifies prices.csv. Prints a clear report to GitHub Actions logs.
"""

from __future__ import annotations

import csv
import math
import os
import re
import statistics
import sys
from collections import defaultdict
from datetime import datetime, timezone

CSV_PATH = os.environ.get("PRICES_CSV", "prices.csv")

# Thresholds for flagging suspicious prices (read-only alerts)
MIN_VALID_PRICE = 0.050       # < 50 fils is suspicious unless packet/single piece
MAX_REASONABLE_PRICE = 150.0  # > 150 BHD is suspicious for groceries
LOW_RATIO_THRESHOLD = 0.55    # <= 55% of peer median (e.g. 1.290 vs 2.500 = 51.6%)
HIGH_RATIO_THRESHOLD = 2.10   # >= 210% of peer median
SPREAD_RATIO_THRESHOLD = 2.0  # max_price / min_price >= 2.0 across stores
MAX_PRINT = 40                # Keep Actions log clean and readable

NAME_KEYS = ("name", "product", "product_name", "title", "item", "name_en", "name_ar", "ar_name", "en_name")
ID_KEYS = ("id", "product_id", "sku", "code", "barcode")
STORE_KEYS = ("store", "store_name", "market", "shop", "supermarket", "retailer", "source", "merchant")
PRICE_KEYS = ("price", "current_price", "sale_price", "offer_price", "amount", "bhd")
OLD_PRICE_KEYS = ("old_price", "was_price", "original_price", "regular_price", "prev_price", "list_price")
CAT_KEYS = ("category", "cat", "subcategory", "group", "section")

SIZE_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:x|×|\*)\s*(\d+(?:\.\d+)?)\s*(kg|g|gm|ml|l|ltr|cl|pcs|pc|pack|rolls|bags)?\b"
    r"|(\d+(?:\.\d+)?)\s*(kg|g|gm|ml|l|ltr|cl|pcs|pc|pack|rolls|bags)\b",
    re.IGNORECASE,
)


def parse_float(raw: str | None) -> float | None:
    if raw is None:
        return None
    s = str(raw).strip()
    if not s or s.lower() in ("-", "n/a", "na", "none", "null", "nan", "—"):
        return None
    # Remove currency labels and commas
    s = re.sub(r"(?i)(bhd|bd|د\.ب|د\.ب\.|دينار|,|\s)", "", s)
    # Normalize Arabic-Indic digits if present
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
    # Substring fallback
    for h in headers:
        hl = h.strip().lower()
        for c in candidates:
            if c in hl and not any(bad in hl for bad in ("url", "link", "img", "image", "date", "time", "updated")):
                return h
    return None


def find_store_price_columns(headers: list[str], used: set[str], sample_rows: list[dict[str, str]]) -> list[str]:
    """Detect wide-format columns that mostly hold numeric prices."""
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


def print_section(title: str, items: list[str]) -> None:
    print(f"\n=== {title} ({len(items)}) ===")
    if not items:
        print("None found.")
        return
    for line in items[:MAX_PRINT]:
        print(f"  - {line}")
    if len(items) > MAX_PRINT:
        print(f"  ... and {len(items) - MAX_PRINT} more (showing first {MAX_PRINT}).")


def main() -> int:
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

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    print(f"WAFFIRHA PRICE HONESTY AUDIT — {now}")
    print(f"File: {CSV_PATH} | Rows: {len(rows)} | Columns: {len(headers)}")
    print(f"Headers: {', '.join(headers)}")

    if not rows or not headers:
        print("ERROR: CSV is empty or missing headers.")
        return 1

    id_col = find_column(headers, ID_KEYS)
    name_col = find_column(headers, NAME_KEYS)
    store_col = find_column(headers, STORE_KEYS)
    price_col = find_column(headers, PRICE_KEYS)
    old_price_col = find_column(headers, OLD_PRICE_KEYS)
    cat_col = find_column(headers, CAT_KEYS)

    # Collect normalized observations: (product_key, display_name, store, price, old_price, category)
    observations: list[tuple[str, str, str, float, float | None, str]] = []
    zero_or_bad: list[str] = []

    if store_col and price_col:
        mode = "LONG"
        for i, row in enumerate(rows, start=2):
            name = (row.get(name_col or "") or "").strip() if name_col else f"row-{i}"
            pid = (row.get(id_col or "") or "").strip() if id_col else ""
            store = (row.get(store_col) or "").strip() or "unknown"
            cat = (row.get(cat_col) or "").strip() if cat_col else ""
            price = parse_float(row.get(price_col))
            old_price = parse_float(row.get(old_price_col)) if old_price_col else None
            label = f"{pid} | {name}" if pid else name
            if price is None:
                continue
            if price == 0:
                zero_or_bad.append(f"Row {i}: {label} @ {store} = 0.000")
                continue
            key = pid.lower() if pid else normalize_key(name)
            observations.append((key, label, store, price, old_price, cat))
    else:
        used = {c for c in (id_col, name_col, store_col, old_price_col, cat_col) if c}
        wide_cols = find_store_price_columns(headers, used, rows[:100])
        if not wide_cols and price_col:
            mode = "SINGLE_PRICE"
            wide_cols = [price_col]
        else:
            mode = "WIDE"
        print(f"Detected store/price columns: {', '.join(wide_cols) if wide_cols else 'NONE'}")
        for i, row in enumerate(rows, start=2):
            name = (row.get(name_col or "") or "").strip() if name_col else f"row-{i}"
            pid = (row.get(id_col or "") or "").strip() if id_col else ""
            cat = (row.get(cat_col) or "").strip() if cat_col else ""
            old_price = parse_float(row.get(old_price_col)) if old_price_col else None
            label = f"{pid} | {name}" if pid else name
            key = pid.lower() if pid else normalize_key(name)
            for col in wide_cols:
                price = parse_float(row.get(col))
                if price is None:
                    continue
                if price == 0:
                    zero_or_bad.append(f"Row {i}: {label} @ {col} = 0.000")
                    continue
                observations.append((key, label, col, price, old_price, cat))

    print(f"Mode: {mode} | Total numeric price points: {len(observations)}")

    if not observations:
        print("WARNING: No numeric prices detected. Check column names above.")
        return 0

    # Group by product key (when multiple stores exist)
    by_product: dict[str, list[tuple[str, str, float, float | None, str]]] = defaultdict(list)
    by_store: dict[str, int] = defaultdict(int)
    extreme_low: list[str] = []
    extreme_high: list[str] = []
    fake_discount: list[str] = []

    for key, label, store, price, old_price, cat in observations:
        by_product[key].append((label, store, price, old_price, cat))
        by_store[store] += 1
        if price < MIN_VALID_PRICE:
            extreme_low.append(f"{label} @ {store}: {fmt_bhd(price)}")
        elif price > MAX_REASONABLE_PRICE:
            extreme_high.append(f"{label} @ {store}: {fmt_bhd(price)}")
        if old_price is not None and old_price > 0 and price >= old_price:
            fake_discount.append(f"{label} @ {store}: now {fmt_bhd(price)} >= old {fmt_bhd(old_price)}")

    # Cross-store spread & low/high outlier detection
    low_outliers: list[tuple[float, str]] = []
    high_outliers: list[tuple[float, str]] = []
    big_spreads: list[tuple[float, str]] = []

    multi_store_products = 0
    for key, entries in by_product.items():
        if len(entries) < 2:
            continue
        unique_stores = {e[1] for e in entries}
        if len(unique_stores) < 2:
            continue
        multi_store_products += 1
        label = entries[0][0]
        prices = [e[2] for e in entries]
        med = statistics.median(prices)
        min_p = min(prices)
        max_p = max(prices)
        min_store = next(e[1] for e in entries if e[2] == min_p)
        max_store = next(e[1] for e in entries if e[2] == max_p)

        # Big spread between cheapest and most expensive store
        if min_p > 0 and (max_p / min_p) >= SPREAD_RATIO_THRESHOLD:
            ratio = max_p / min_p
            big_spreads.append((
                ratio,
                f"{label}: {min_store} {fmt_bhd(min_p)} vs {max_store} {fmt_bhd(max_p)} ({ratio:.2f}x | median {fmt_bhd(med)})",
            ))

        # Individual outlier vs median when >= 3 offers exist
        if len(entries) >= 3 and med > 0:
            for _, store, price, _, _ in entries:
                ratio = price / med
                if ratio <= LOW_RATIO_THRESHOLD:
                    low_outliers.append((
                        ratio,
                        f"{label} @ {store}: {fmt_bhd(price)} vs median {fmt_bhd(med)} ({ratio * 100:.0f}%)",
                    ))
                elif ratio >= HIGH_RATIO_THRESHOLD:
                    high_outliers.append((
                        ratio,
                        f"{label} @ {store}: {fmt_bhd(price)} vs median {fmt_bhd(med)} ({ratio * 100:.0f}%)",
                    ))

    # Also spot potential duplicate store rows for same product key
    store_counts = sorted(by_store.items(), key=lambda x: -x[1])
    print("\n=== STORE COVERAGE ===")
    for st, cnt in store_counts:
        print(f"  - {st}: {cnt}")

    low_outliers.sort(key=lambda x: x[0])
    high_outliers.sort(key=lambda x: -x[0])
    big_spreads.sort(key=lambda x: -x[0])

    print_section("SUSPICIOUS LOW PRICES (< 0.050 BHD)", extreme_low)
    print_section("SUSPICIOUS HIGH PRICES (> 150.000 BHD)", extreme_high)
    print_section("ZERO PRICES", zero_or_bad)
    print_section("POSSIBLE FAKE DISCOUNTS (price >= old_price)", fake_discount)
    print_section(
        f"LOW OUTLIERS VS MEDIAN (<= {int(LOW_RATIO_THRESHOLD * 100)}% of peers)",
        [s for _, s in low_outliers],
    )
    print_section(
        f"HIGH OUTLIERS VS MEDIAN (>= {int(HIGH_RATIO_THRESHOLD * 100)}% of peers)",
        [s for _, s in high_outliers],
    )
    print_section(
        f"BIG CROSS-STORE SPREAD (>= {SPREAD_RATIO_THRESHOLD:.1f}x)",
        [s for _, s in big_spreads],
    )

    print(
        "\nSUMMARY "
        f"rows={len(rows)} "
        f"price_points={len(observations)} "
        f"products={len(by_product)} "
        f"multi_store={multi_store_products} "
        f"zero={len(zero_or_bad)} "
        f"low_outliers={len(low_outliers)} "
        f"high_outliers={len(high_outliers)} "
        f"big_spreads={len(big_spreads)} "
        f"fake_discounts={len(fake_discount)}"
    )
    print("NOTE: Read-only audit complete. No files were modified.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
