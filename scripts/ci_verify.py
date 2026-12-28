#!/usr/bin/env python3
"""Permanent Waffirha integrity verifier (JS, JSON, CSV, SW, core DOM IDs)."""
import csv, json, os, re, subprocess, sys, tempfile

ERRORS = []

def check_html_scripts(path):
    if not os.path.isfile(path):
        ERRORS.append(f"MISSING HTML: {path}")
        return 0
    raw = open(path, "r", encoding="utf-8-sig").read()
    scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)</script>", raw)
    checked = 0
    for i, sc in enumerate(scripts, 1):
        if not sc.strip():
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as tf:
            tf.write(sc)
            tmp = tf.name
        res = subprocess.run(["node", "--check", tmp], capture_output=True, text=True)
        os.unlink(tmp)
        checked += 1
        if res.returncode != 0:
            ERRORS.append(f"JS SYNTAX FAIL in {path} script#{i}: {res.stderr.strip()[:250]}")
    return checked

def check_json(path):
    if not os.path.isfile(path):
        ERRORS.append(f"MISSING JSON: {path}")
        return
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        size_kb = os.path.getsize(path) / 1000.0
        kind = type(data).__name__
        n = len(data) if hasattr(data, "__len__") else 1
        print(f"OK JSON {path} ({kind}, len={n}, {size_kb:.1f} KB)")
    except Exception as e:
        ERRORS.append(f"INVALID JSON {path}: {e}")

def check_csv(path):
    if not os.path.isfile(path):
        ERRORS.append(f"MISSING CSV: {path}")
        return
    with open(path, "r", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        hdr = next(reader, [])
        rows = sum(1 for _ in reader)
    req = {"id", "name_ar", "name_en", "category"}
    clean_hdr = {h.lstrip("\ufeff").strip().lower() for h in hdr}
    missing = req - clean_hdr
    if missing:
        ERRORS.append(f"CSV {path} missing columns: {sorted(missing)}")
    if rows < 3000:
        ERRORS.append(f"CSV {path} suspiciously low rows: {rows}")
    print(f"OK CSV  {path} (rows={rows}, cols={len(hdr)})")

def check_core_ids(path):
    raw = open(path, "r", encoding="utf-8-sig").read()
    core = ["deals-section", "deals-row", "basket-view", "catalog-view", "driver-view"]
    for cid in core:
        hits = len(re.findall(rf'id=["\']{re.escape(cid)}["\']', raw))
        if hits != 1:
            ERRORS.append(f"CORE ID {cid} in {path}: expected 1, found {hits}")
    print(f"OK DOM  {path} core IDs unique")

def check_sw(path):
    if not os.path.isfile(path):
        ERRORS.append(f"MISSING {path}")
        return
    txt = open(path, "r", encoding="utf-8-sig").read()
    m = re.search(r"waffirha-v(\d+)", txt)
    if not m:
        ERRORS.append(f"SW {path} missing waffirha-v<N> version tag")
    else:
        print(f"OK SW   {path} (version={m.group(0)})")

def main():
    print("=== WAFFIRHA CI VERIFY ===")
    n_idx = check_html_scripts("index.html")
    print(f"OK JS   index.html ({n_idx} inline scripts)")
    if os.path.isfile("electronics.html"):
        n_el = check_html_scripts("electronics.html")
        print(f"OK JS   electronics.html ({n_el} inline scripts)")
    for jf in ["electronics.json", "images.json", "verified.json", "price_history.json", "price_quarantine.json", "manifest.json"]:
        if os.path.isfile(jf):
            check_json(jf)
    check_csv("prices.csv")
    check_core_ids("index.html")
    check_sw("sw.js")
    if ERRORS:
        print("\nFAILURES:")
        for e in ERRORS:
            print(f"  - {e}")
        sys.exit(1)
    print("CI_VERIFY_ALL_OK")

if __name__ == "__main__":
    main()
