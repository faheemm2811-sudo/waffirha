#!/usr/bin/env python3
"""
patch_electronics_dates.py
Adds REAL per-store `updatedAt` timestamps:
1. scripts/update_electronics.py: sets slot["updatedAt"] = today (Bahrain UTC+3)
   ONLY when a store price is actually verified (UPDATED or SAME) — never when skipped/blocked.
2. electronics.html: renders a compact date pill (e.g. '22 Dec' / '22 ديسمبر')
   inside each store card ONLY when slot.updatedAt exists.
3. sw.js: bumps cache version by +1 (e.g. waffirha-v97 -> waffirha-v98).
NEVER modifies prices.csv or electronics.json.
"""

from pathlib import Path
import re

ROOT = Path(".")
UPD_ELEC_PATH = ROOT / "scripts" / "update_electronics.py"
ELEC_HTML_PATH = ROOT / "electronics.html"
SW_PATH = ROOT / "sw.js"


def patch_update_electronics() -> bool:
    if not UPD_ELEC_PATH.exists():
        print("[UPD_ELEC] scripts/update_electronics.py not found")
        return False
    src = UPD_ELEC_PATH.read_text(encoding="utf-8")
    orig = src

    if 'slot["updatedAt"] = today_str' in src:
        print("[UPD_ELEC] OK: per-store updatedAt already present")
        return False

    # 1. Add today_str in run_sharaf_hasdata()
    anchor_s = '    print(\n        f"SHARAF_HASDATA checking {len(selected)}/{len(sharaf_items)} devices"'
    if anchor_s in src:
        src = src.replace(
            anchor_s,
            '    today_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")\n' + anchor_s,
            1,
        )

    old_s_upd = '            updated += 1\n        else:\n            print(f"SAME {item_id} [sharaf] {old_price:.3f}")\n            same += 1'
    new_s_upd = (
        '            slot["updatedAt"] = today_str\n'
        '            updated += 1\n'
        '        else:\n'
        '            print(f"SAME {item_id} [sharaf] {old_price:.3f}")\n'
        '            slot["updatedAt"] = today_str\n'
        '            same += 1'
    )
    if old_s_upd in src:
        src = src.replace(old_s_upd, new_s_upd, 1)
        print("[UPD_ELEC] Added per-store updatedAt to Sharaf DG loop")

    # 2. Add today_str in main() before direct store loop
    anchor_m = "    for item in items:\n        item_id = item.get(\"id\", \"unknown\")"
    if anchor_m in src:
        src = src.replace(
            anchor_m,
            '    today_str = dt.datetime.now(dt.timezone(dt.timedelta(hours=3))).strftime("%Y-%m-%d")\n' + anchor_m,
            1,
        )

    old_m_upd = (
        '                updated += 1\n'
        '            else:\n'
        '                print(f"SAME {item_id} [{store_key}] {old_price:.3f}")\n'
        '                same += 1'
    )
    new_m_upd = (
        '                slot["updatedAt"] = today_str\n'
        '                updated += 1\n'
        '            else:\n'
        '                print(f"SAME {item_id} [{store_key}] {old_price:.3f}")\n'
        '                slot["updatedAt"] = today_str\n'
        '                same += 1'
    )
    if old_m_upd in src:
        src = src.replace(old_m_upd, new_m_upd, 1)
        print("[UPD_ELEC] Added per-store updatedAt to direct stores loop")

    if src != orig:
        UPD_ELEC_PATH.write_text(src, encoding="utf-8")
        return True
    return False


def patch_electronics_html() -> bool:
    if not ELEC_HTML_PATH.exists():
        print("[ELEC_HTML] electronics.html not found")
        return False
    html = ELEC_HTML_PATH.read_text(encoding="utf-8")
    orig = html

    if ".date-tag" not in html:
        css_anchor = "    .ref-tag {"
        css_add = (
            "    .date-tag {\n"
            "      font-size: 10px;\n"
            "      font-weight: 700;\n"
            "      color: #64748b;\n"
            "      font-variant-numeric: tabular-nums;\n"
            "      margin-top: 1px;\n"
            "    }\n"
        )
        if css_anchor in html:
            html = html.replace(css_anchor, css_add + css_anchor, 1)
            print("[ELEC_HTML] Added .date-tag CSS")

    if "function fmtShortDate(" not in html:
        fn_anchor = "    function fmt(n) {"
        fn_add = (
            "    function fmtShortDate(iso) {\n"
            "      if (!iso || !/^\\d{4}-\\d{2}-\\d{2}$/.test(iso)) return '';\n"
            "      const p = iso.split('-');\n"
            "      const m = parseInt(p[1], 10) - 1;\n"
            "      const d = parseInt(p[2], 10);\n"
            "      if (m < 0 || m > 11 || !d) return '';\n"
            "      const EN = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];\n"
            "      const AR = ['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];\n"
            "      return lang === 'ar' ? `${d} ${AR[m]}` : `${d} ${EN[m]}`;\n"
            "    }\n\n"
        )
        if fn_anchor in html:
            html = html.replace(fn_anchor, fn_add + fn_anchor, 1)
            print("[ELEC_HTML] Added fmtShortDate() helper")

    old_offer = "url: safeUrl(slot.url)\n          });"
    new_offer = "url: safeUrl(slot.url),\n            updatedAt: String(slot.updatedAt || '').trim()\n          });"
    if "updatedAt: String(slot.updatedAt" not in html and old_offer in html:
        html = html.replace(old_offer, new_offer, 1)
        print("[ELEC_HTML] Passed slot.updatedAt inside getOffers()")

    old_render = "          const refBadge = o.key === 'sharaf'"
    date_code = (
        "          const dTxt = fmtShortDate(o.updatedAt);\n"
        "          const dateBadge = dTxt ? `<div class=\"date-tag\">${isAr ? 'آخر تحقق:' : 'Verified:'} ${dTxt}</div>` : '';\n"
    )
    if "const dateBadge =" not in html and old_render in html:
        html = html.replace(old_render, date_code + old_render, 1)
        html = html.replace("${refBadge}\n              ${linkHtml}", "${refBadge}\n              ${dateBadge}\n              ${linkHtml}", 1)
        print("[ELEC_HTML] Rendered real per-store dateBadge inside store cards")

    if html != orig:
        ELEC_HTML_PATH.write_text(html, encoding="utf-8")
        return True
    return False


def bump_sw() -> bool:
    if not SW_PATH.exists():
        return False
    sw = SW_PATH.read_text(encoding="utf-8")
    m = re.search(r"(waffirha-v)(\d+)", sw)
    if not m:
        return False
    old_ver = f"{m.group(1)}{m.group(2)}"
    new_ver = f"{m.group(1)}{int(m.group(2)) + 1}"
    SW_PATH.write_text(sw.replace(old_ver, new_ver, 1), encoding="utf-8")
    print(f"[SW] Bumped cache version: {old_ver} -> {new_ver}")
    return True


def main() -> int:
    c1 = patch_update_electronics()
    c2 = patch_electronics_html()
    if c1 or c2:
        bump_sw()
    print(f"DONE patch_electronics_dates: update_electronics={c1} electronics_html={c2}")
    print("PRICES_CSV_TOUCHED: NO (0 edits)")
    print("ELECTRONICS_JSON_TOUCHED: NO (0 edits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
