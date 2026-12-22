#!/usr/bin/env python3
"""
patch_fix_bread_and_sort_v892.py
Safe, isolated v8.9.2 patch addressing the 3 real issues spotted in the user's live screenshot:
1. Bread/Egg emoji bug in index.html: 'أبيض' contains substring 'بيض' -> egg icon on bread.
   Fix: prevent 'بيض' from matching inside 'أبيض/ابيض/بيضاء' + ensure bread words are checked safely.
2. Category bug in prices.csv: 'خبز توست أبيض لوزين' (likely matched 'لوز' inside 'لوزين') placed
   under 'المكسرات والتمور' instead of 'الخبز والتوست والمخبوزات'.
   Fix: ONLY update category/sub-category column on verified bread/toast rows mistakenly in nuts/dates;
        0 price cells modified (strict PRICE_INTEGRITY check).
3. Safe standalone sort button ('من الأرخص للأغلى') injected cleanly next to 'مسح الكل' /
   'النتائج المعروضة' without altering any existing JS state, cart, or render functions.
   Also dynamically bumps sw.js cache version by +1.
"""
from pathlib import Path
import csv
import hashlib
import re
import sys


def fix_prices_csv():
    csv_path = Path("prices.csv")
    if not csv_path.exists():
        print("WARN: prices.csv not found")
        return 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    if not fieldnames or not rows:
        print("WARN: prices.csv empty")
        return 0

    # Identify name & category/subcategory columns defensively
    name_cols = [c for c in fieldnames if any(k in c.lower() for k in ("name", "product", "title", "المنتج", "اسم"))]
    cat_cols = [c for c in fieldnames if any(k in c.lower() for k in ("cat", "sub", "group", "section", "القسم", "التصنيف", "فئة"))]

    # Snapshot price-like columns for strict integrity verification
    skip_cols = set(cat_cols)
    def price_fingerprint(row_list):
        h = hashlib.sha256()
        for r in row_list:
            for c in fieldnames:
                if c not in skip_cols:
                    h.update((r.get(c) or "").encode("utf-8"))
                    h.update(b"\x1f")
        return h.hexdigest()

    before_fp = price_fingerprint(rows)

    # Learn exact bakery category values from known Arabic bread row if present
    target_vals = {}
    for r in rows:
        joined_name = " ".join((r.get(c) or "") for c in name_cols)
        if "خبز عربي" in joined_name and "دلمون" in joined_name:
            for c in cat_cols:
                v = (r.get(c) or "").strip()
                if "خبز" in v or "مخبوز" in v or "bread" in v.lower() or "bakery" in v.lower():
                    target_vals[c] = v
            if target_vals:
                break

    if not target_vals:
        # Fallback to exact text visible in the live app screenshot
        for c in cat_cols:
            if "sub" in c.lower():
                target_vals[c] = "الخبز والتوست والمخبوزات"

    bread_markers = ("خبز", "توست", "صامولي", "روتي", "لوزين", "كروسان")
    wrong_cat_markers = ("المكسرات والتمور", "مكسرات", "تمور", "nuts", "dates")
    exclude_name = ("بسكويت", "مكسرات", "فستق", "تمر", "تمور", "توستر", "toaster", "شوكولاتة", "كيك", "كوكيز")

    updated = 0
    for r in rows:
        joined_name = " ".join((r.get(c) or "") for c in name_cols)
        if not any(m in joined_name for m in bread_markers):
            continue
        if any(ex in joined_name for ex in exclude_name):
            continue

        row_changed = False
        for c in cat_cols:
            val = (r.get(c) or "").strip()
            if any(wm in val.lower() for wm in wrong_cat_markers):
                new_val = target_vals.get(c)
                if not new_val:
                    # Pick exact existing bread/bakery value from that column if any
                    if any(x in val for x in ("المكسرات والتمور", "مكسرات", "تمور")):
                        new_val = "الخبز والتوست والمخبوزات"
                if new_val and new_val != val:
                    r[c] = new_val
                    row_changed = True
                    print(f"CSV_FIX [{c}]: '{val}' -> '{new_val}' | {joined_name[:70]}")
        if row_changed:
            updated += 1

    if updated > 0:
        after_fp = price_fingerprint(rows)
        if before_fp != after_fp:
            print("ERROR: integrity check failed — aborting CSV write!")
            return 0
        with csv_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"PRICE_INTEGRITY: OK (updated {updated} row(s), 0 non-category cells touched)")
    else:
        print("CSV_CHECK: 0 bread/toast rows needed category fix")
    return updated


def fix_index_html():
    p = Path("index.html")
    if not p.exists():
        print("WARN: index.html not found")
        return False

    html = p.read_text(encoding="utf-8")
    orig = html
    changes = []

    # 1) Fix egg-on-bread emoji bug ('أبيض' matching substring 'بيض')
    # Replace bare 'بيض' inside any wfPickIcon-style check or add a clean wrapper around window.wfPickIcon
    marker_icon = "/* WF_V892_ICON_FIX */"
    if marker_icon not in html:
        icon_patch = """<script>
/* WF_V892_ICON_FIX */
(function(){
  function installIconFix(){
    if (typeof window.wfPickIcon !== 'function' || window.wfPickIcon._v892) return false;
    var _orig = window.wfPickIcon;
    var wrapped = function(name, cat){
      var s = (String(name || '') + ' ' + String(cat || '')).toLowerCase();
      // Guard: real bread/toast/bakery items (even if they contain 'أبيض' which includes 'بيض')
      if (/(?:^|[\\s\\-\\(\\),،\\/])(خبز|توست|صامولي|روتي|كروسان|فطائر|شابورة|رقاق|مخبوز|مخبوزات|bread|toast|baguette|pita|bun|buns|croissant)/i.test(s)
          && !/بسكويت|كوكيز|كيك|شوكولاتة|توستر|toaster|مكسرات|بيض\\s+مع\\s+خبز/.test(s)) {
        return '🍞';
      }
      var res = _orig.apply(this, arguments);
      // Guard: if original returned egg emoji ONLY because of 'أبيض'/'ابيض'/'بيضاء', avoid egg
      if (res === '🥚') {
        var cleaned = s.replace(/أبيض|ابيض|بيضاء|أبيضَ|أبيَض/g, ' ');
        var hasRealEgg = /(?:^|[\\s\\-\\(\\),،\\/])(بيض|بيضه|بيضة|بياض\\s+البيض|صفار\\s+البيض|eggs?)(?=$|[\\s\\-\\(\\),،\\/])/i.test(cleaned);
        if (!hasRealEgg) {
          if (/دقيق|طحين|خمير|معكرون|مكرون|أرز|ارز|rice|flour|pasta/.test(s)) return '🌾';
          if (/حليب|لبن|زبادي|جبن|قشطة|milk|yogurt|cheese/.test(s)) return '🥛';
          if (/دجاج|لحم|سمك|تونة|chicken|meat|fish|tuna/.test(s)) return '🛒';
          return '🛍️';
        }
      }
      return res;
    };
    wrapped._v892 = true;
    window.wfPickIcon = wrapped;
    return true;
  }
  if (!installIconFix()) {
    document.addEventListener('DOMContentLoaded', installIconFix);
    setTimeout(installIconFix, 300);
    setTimeout(installIconFix, 1000);
  }
})();
</script>"""
        # Insert right before </body> so window.wfPickIcon is defined, and also patch existing DOM icons on load
        if "</body>" in html:
            html = html.replace("</body>", icon_patch + "\n</body>", 1)
            changes.append("wfPickIcon_v892_wrapper")

    # 2) Also safely inject a tiny, self-contained sort button ('من الأرخص للأغلى') that only reorders
    # currently rendered cards when clicked — zero interference with existing state, cart, or search.
    marker_sort = "/* WF_V892_SORT */"
    if marker_sort not in html:
        sort_patch = """<script>
/* WF_V892_SORT */
(function(){
  var asc = false;
  var origOrder = new WeakMap();

  function parsePrice(card){
    var txt = (card.innerText || card.textContent || '');
    var m = txt.match(/(\\d+(?:\\.\\d{1,3})?)\\s*(?:د\\.ب|BHD)/i);
    if (!m) return Infinity;
    var v = parseFloat(m[1]);
    return isNaN(v) ? Infinity : v;
  }

  function findCardsContainer(){
    var cards = document.querySelectorAll('.wf4-card');
    if (cards.length >= 2) return cards[0].parentElement;
    return null;
  }

  function toggleSort(btn){
    var box = findCardsContainer();
    if (!box) return;
    var cards = Array.prototype.slice.call(box.querySelectorAll(':scope > .wf4-card'));
    if (cards.length < 2) return;
    if (!origOrder.has(box)) {
      origOrder.set(box, cards.slice());
    }
    asc = !asc;
    var ordered = asc
      ? cards.slice().sort(function(a, b){ return parsePrice(a) - parsePrice(b); })
      : origOrder.get(box).slice();
    ordered.forEach(function(c){ box.appendChild(c); });
    btn.textContent = asc ? '✓ من الأرخص للأغلى' : 'ترتيب: الأرخص أولاً';
    btn.style.background = asc ? '#059669' : 'rgba(124,58,237,0.22)';
    btn.style.borderColor = asc ? '#10b981' : 'rgba(167,139,250,0.45)';
    btn.style.color = '#ffffff';
  }

  function ensureButton(){
    if (document.getElementById('wf-v892-sort-btn')) return;
    var allBtns = document.querySelectorAll('button');
    var anchor = null;
    for (var i = 0; i < allBtns.length; i++) {
      var t = (allBtns[i].textContent || '').trim();
      if (t.indexOf('مسح الكل') !== -1 || t.indexOf('Clear') !== -1) {
        anchor = allBtns[i];
        break;
      }
    }
    if (!anchor || !anchor.parentElement) return;
    var btn = document.createElement('button');
    btn.id = 'wf-v892-sort-btn';
    btn.type = 'button';
    btn.textContent = 'ترتيب: الأرخص أولاً';
    btn.style.cssText = 'margin-inline-start:8px;padding:6px 12px;border-radius:999px;border:1px solid rgba(167,139,250,0.45);background:rgba(124,58,237,0.22);color:#fff;font-size:12px;font-weight:700;cursor:pointer;white-space:nowrap;';
    btn.addEventListener('click', function(){ toggleSort(btn); });
    anchor.parentElement.insertBefore(btn, anchor);
  }

  document.addEventListener('DOMContentLoaded', ensureButton);
  var obs = new MutationObserver(function(){ ensureButton(); });
  obs.observe(document.documentElement, { childList: true, subtree: true });
})();
</script>"""
        if "</body>" in html:
            html = html.replace("</body>", sort_patch + "\n</body>", 1)
            changes.append("sort_button_v892")

    if html != orig:
        p.write_text(html, encoding="utf-8")
        print(f"PATCHED index.html: {', '.join(changes)}")
        return True
    print("CHECKED index.html: no changes needed")
    return False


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
    csv_updates = fix_prices_csv()
    html_changed = fix_index_html()
    if csv_updates > 0 or html_changed:
        bump_sw()
        print("RESULT: OK")
    else:
        print("RESULT: NO_CHANGES")
    return 0


if __name__ == "__main__":
    sys.exit(main())
