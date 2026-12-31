#!/usr/bin/env python3
"""
Conservatively fill missing product images in images.json using Open Food Facts.
- Zero external dependencies (Python stdlib only).
- NEVER deletes or overwrites existing entries in images.json.
- Strict token matching (brand/product words + size check) to avoid wrong photos.
- Processes a small polite batch per run (default: 120 products).
"""

import csv
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRICES_CSV = os.path.join(ROOT, "prices.csv")
IMAGES_JSON = os.path.join(ROOT, "images.json")
BATCH_LIMIT = int(os.environ.get("OFF_BATCH_LIMIT", "60"))
REQUEST_DELAY = max(3.5, float(os.environ.get("OFF_DELAY_SEC", "3.5")))
USER_AGENT = "WaffirhaBahrain/1.0 (+https://waffirha-1.vercel.app/)"

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
SIZE_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(kg|g|gm|ml|l|ltr|pack|pcs|pc|count|s)\b", re.I)
STOP_WORDS = {
    "the", "and", "for", "with", "pack", "pcs", "pc", "count", "fresh",
    "original", "classic", "new", "offer", "special", "mega", "value",
    "box", "bottle", "can", "jar", "bag", "tin", "each", "plus", "size",
    "kg", "gm", "g", "ml", "l", "ltr", "x", "in", "of", "to", "a",
}


def norm_tokens(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {w for w in words if len(w) >= 2 and w not in STOP_WORDS and not w.isdigit()}


def norm_sizes(text):
    found = set()
    for num, unit in SIZE_RE.findall(text or ""):
        u = unit.lower()
        if u in ("gm",):
            u = "g"
        elif u in ("ltr",):
            u = "l"
        elif u in ("pc", "count"):
            u = "pcs"
        found.add(f"{num}{u}")
    return found


def load_images():
    if not os.path.exists(IMAGES_JSON):
        return {}, False
    with open(IMAGES_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and isinstance(data.get("images"), dict):
        return data, True
    if isinstance(data, dict):
        return data, False
    raise ValueError("Unsupported images.json structure")


def get_existing_map(data, nested):
    return data["images"] if nested else data


def save_images(data):
    tmp = IMAGES_JSON + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, IMAGES_JSON)


def search_off(query):
    params = urllib.parse.urlencode({
        "search_terms": query,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 8,
        "fields": "product_name,brands,quantity,image_front_small_url,image_front_url,image_url",
    })
    url = f"https://world.openfoodfacts.org/cgi/search.pl?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return json.loads(resp.read().decode("utf-8", errors="ignore"))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            raise


def pick_strict_image(name_en, products):
    q_tokens = norm_tokens(name_en)
    if len(q_tokens) < 2:
        return ""
    q_sizes = norm_sizes(name_en)

    best_url = ""
    best_score = 0.0

    for p in products:
        img = (
            p.get("image_front_small_url")
            or p.get("image_front_url")
            or p.get("image_url")
            or ""
        ).strip()
        if not img.startswith("https://"):
            continue

        cand_text = " ".join([
            str(p.get("brands") or ""),
            str(p.get("product_name") or ""),
            str(p.get("quantity") or ""),
        ])
        c_tokens = norm_tokens(cand_text)
        if not c_tokens:
            continue

        overlap = len(q_tokens & c_tokens)
        coverage = overlap / len(q_tokens)
        if overlap < 2 or coverage < 0.60:
            continue

        c_sizes = norm_sizes(cand_text)
        # Reject explicit size mismatch when both specify a size
        if q_sizes and c_sizes and not (q_sizes & c_sizes):
            continue

        score = coverage + (0.25 if (q_sizes and c_sizes and (q_sizes & c_sizes)) else 0.0)
        if score > best_score:
            best_score = score
            best_url = img

    return best_url


def main():
    if not os.path.exists(PRICES_CSV):
        print("ERROR: prices.csv not found")
        sys.exit(1)

    data, nested = load_images()
    img_map = get_existing_map(data, nested)
    initial_count = len(img_map)

    candidates = []
    seen_keys = set()
    with open(PRICES_CSV, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = (row.get("id") or "").strip()
            nm_ar = (row.get("name_ar") or "").strip()
            nm_en = (row.get("name_en") or "").strip()
            if not nm_en or ARABIC_RE.search(nm_en):
                continue
            key = pid or nm_ar
            if not key or key in seen_keys:
                continue
            seen_keys.add(key)
            if img_map.get(pid) or img_map.get(nm_ar):
                continue
            if len(norm_tokens(nm_en)) < 2:
                continue
            candidates.append((pid, nm_ar, nm_en))

    print(f"Existing images: {initial_count}")
    print(f"Eligible missing products with clean English names: {len(candidates)}")
    batch = candidates[:BATCH_LIMIT]
    print(f"Processing batch: {len(batch)}")

    checked = 0
    added = 0
    skipped = 0

    for pid, nm_ar, nm_en in batch:
        checked += 1
        try:
            res = search_off(nm_en)
            url = pick_strict_image(nm_en, res.get("products") or [])
            if url:
                store_key = pid if pid else nm_ar
                img_map[store_key] = url
                added += 1
                print(f"[ADD] {nm_en} -> {url}")
            else:
                skipped += 1
        except Exception as exc:
            skipped += 1
            print(f"[SKIP] {nm_en} ({exc})")
        time.sleep(REQUEST_DELAY)

    if added > 0:
        save_images(data)

    print(
        f"DONE | checked={checked} added={added} skipped={skipped} "
        f"total_images={len(img_map)}"
    )


if __name__ == "__main__":
    main()
