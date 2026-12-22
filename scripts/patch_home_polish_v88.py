#!/usr/bin/env python3
"""
patch_home_polish_v88.py
1. Updates the Electronics banner subtitle on index.html to list all 4 active stores
   (لولو × إكسترا × بن هندي × شرف دي جي).
2. Extends WF_V87 real verified-date badges to ALSO appear on the home-screen
   'أقوى عروض اليوم' cards (next to 'مؤكد ✓').
3. Minor Arabic grammar polish: 'سعراً مؤكداً (${...} متاجر)' -> 'متجراً'.
4. Bumps sw.js cache version by +1 (e.g. waffirha-v96 -> waffirha-v97).
NEVER modifies prices.csv, electronics.json, or verified.json.
"""

from pathlib import Path
import re

ROOT = Path(".")
INDEX_PATH = ROOT / "index.html"
SW_PATH = ROOT / "sw.js"

V87_MARKER_START = "<!-- === WF_V87_DATES_START === -->"
V87_MARKER_END = "<!-- === WF_V87_DATES_END === -->"

V87_SNIPPET_V88 = r"""<!-- === WF_V87_DATES_START === -->
<style id="waffirha-v87-css">
  .wf87-date {
    display: inline-block;
    font-size: 9.5px;
    font-weight: 700;
    color: #64748b;
    background: #f1f5f9;
    border-radius: 999px;
    padding: 1px 6px;
    margin-inline-start: 4px;
    white-space: nowrap;
    font-variant-numeric: tabular-nums;
    vertical-align: middle;
  }
  html.waffirha-dark .wf87-date {
    color: #cbd5e1;
    background: rgba(148, 163, 184, 0.18);
  }
</style>
<script id="waffirha-v87-js">
(function () {
  var vDates = null;
  var nameToId = null;
  var rafId = 0;
  var MONTHS_EN = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  var MONTHS_AR = ['يناير','فبراير','مارس','أبريل','مايو','يونيو','يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];

  function normText(s) {
    return (s || '').replace(/\s+/g, ' ').trim().toLowerCase();
  }

  function isEn() {
    return (typeof state !== 'undefined' && state.lang === 'en') || document.documentElement.lang === 'en';
  }

  function fmtShortDate(iso) {
    if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return '';
    var parts = iso.split('-');
    var m = parseInt(parts[1], 10) - 1;
    var d = parseInt(parts[2], 10);
    if (m < 0 || m > 11 || !d) return '';
    return isEn() ? (d + ' ' + MONTHS_EN[m]) : (d + ' ' + MONTHS_AR[m]);
  }

  function buildNameIndex() {
    if (nameToId) return nameToId;
    if (typeof state === 'undefined' || !Array.isArray(state.products)) return null;
    nameToId = Object.create(null);
    for (var i = 0; i < state.products.length; i++) {
      var p = state.products[i];
      if (!p || !p.id) continue;
      if (p.name) nameToId[normText(p.name)] = String(p.id);
      if (p.nameEn) nameToId[normText(p.nameEn)] = String(p.id);
    }
    return nameToId;
  }

  function getPidByText(rawText) {
    var idx = buildNameIndex();
    if (!idx) return '';
    var key = normText(rawText);
    if (idx[key]) return idx[key];
    // Fallback: match when card text includes extra tags/size
    if (typeof state !== 'undefined' && Array.isArray(state.products)) {
      for (var i = 0; i < state.products.length; i++) {
        var p = state.products[i];
        if (!p || !p.id) continue;
        var nAr = normText(p.name);
        var nEn = normText(p.nameEn);
        if ((nAr && nAr.length >= 6 && key.indexOf(nAr) !== -1) ||
            (nEn && nEn.length >= 6 && key.indexOf(nEn) !== -1)) {
          return String(p.id);
        }
      }
    }
    return '';
  }

  function latestDateForPid(pid) {
    if (!vDates || !pid) return '';
    var best = '';
    var stores = Object.keys(vDates);
    for (var i = 0; i < stores.length; i++) {
      var stMap = vDates[stores[i]];
      if (stMap && stMap[pid] && stMap[pid] > best) best = stMap[pid];
    }
    return best;
  }

  function makeChip(iso) {
    var chip = document.createElement('span');
    chip.className = 'wf87-date';
    chip.textContent = fmtShortDate(iso);
    chip.title = isEn() ? ('Price verified: ' + iso) : ('تاريخ التحقق من السعر: ' + iso);
    return chip;
  }

  function annotate() {
    if (!vDates) return;

    // 1. Catalog / Shop cards (.wf4-card)
    var cards = document.querySelectorAll('.wf4-card');
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var nameEl = card.querySelector('.wf4-name');
      var metaEl = card.querySelector('.wf4-meta');
      if (!nameEl || !metaEl) continue;
      var pid = getPidByText(nameEl.textContent);
      var iso = latestDateForPid(pid);
      if (!iso) continue;
      var label = fmtShortDate(iso);
      if (!label) continue;
      var existing = metaEl.querySelector('.wf87-date');
      if (existing) {
        if (existing.textContent !== label) existing.textContent = label;
        continue;
      }
      metaEl.appendChild(makeChip(iso));
    }

    // 2. Home-screen 'أقوى عروض اليوم' cards (any card badge saying 'مؤكد ✓' or 'Verified ✓')
    var allBadges = document.querySelectorAll('span, div');
    for (var b = 0; b < allBadges.length; b++) {
      var el = allBadges[b];
      if (el.children.length > 0) continue;
      var t = (el.textContent || '').trim();
      if (t !== 'مؤكد ✓' && t !== 'Verified ✓') continue;
      var host = el.parentElement;
      if (!host) continue;
      var cardBox = el.closest('article, button, .card, .offer-card, [class*="deal"], [class*="offer"], [class*="rounded"]') || host.parentElement;
      if (!cardBox || cardBox.querySelector('.wf87-date')) continue;
      var cPid = getPidByText(cardBox.textContent || '');
      var cIso = latestDateForPid(cPid);
      if (!cIso) continue;
      host.appendChild(makeChip(cIso));
    }

    // 3. Per-store rows inside comparison/product modals
    var modalTitle = document.querySelector('.modal-title, #detail-name, #prod-detail-name, [data-wf-modal-title]');
    if (!modalTitle) return;
    var mPid = getPidByText(modalTitle.textContent);
    if (!mPid) return;
    var storeKeys = Object.keys(vDates);
    var rows = document.querySelectorAll('[data-store], .store-row, .price-row, .compare-row');
    for (var r = 0; r < rows.length; r++) {
      var row = rows[r];
      if (row.querySelector('.wf87-date')) continue;
      var rowText = row.textContent || '';
      var matchedDate = '';
      for (var s = 0; s < storeKeys.length; s++) {
        var sk = storeKeys[s];
        if (rowText.indexOf(sk) !== -1 && vDates[sk] && vDates[sk][mPid]) {
          matchedDate = vDates[sk][mPid];
          break;
        }
      }
      if (!matchedDate) continue;
      row.appendChild(makeChip(matchedDate));
    }
  }

  function schedule() {
    if (rafId) return;
    rafId = window.requestAnimationFrame(function () {
      rafId = 0;
      annotate();
    });
  }

  function load() {
    fetch('verified.json?t=' + Date.now())
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && d.verified_dates && typeof d.verified_dates === 'object') {
          vDates = d.verified_dates;
          annotate();
        }
      })
      .catch(function () {});
  }

  if (window.MutationObserver) {
    var obs = new MutationObserver(schedule);
    if (document.body) obs.observe(document.body, { childList: true, subtree: true });
    else document.addEventListener('DOMContentLoaded', function () {
      obs.observe(document.body, { childList: true, subtree: true });
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', load);
  else load();
})();
</script>
<!-- === WF_V87_DATES_END === -->"""


def patch_index() -> bool:
    if not INDEX_PATH.exists():
        print("[INDEX] index.html not found")
        return False
    html = INDEX_PATH.read_text(encoding="utf-8")
    orig = html

    # 1. Update Electronics banner store list (2 -> 4 active stores)
    new_html, n1 = re.subn(
        r"لولو\s*[×xX]\s*شرف دي جي",
        "لولو × إكسترا × بن هندي × شرف دي جي",
        html,
    )
    if n1 > 0:
        html = new_html
        print(f"[INDEX] Updated Electronics banner store list ({n1}x)")
    else:
        print("[INDEX] OK/SKIP: 'لولو × شرف دي جي' not found")

    # 2. Replace WF_V87 block with V88 (covers home-screen 'أقوى عروض اليوم' cards too)
    if V87_MARKER_START in html and V87_MARKER_END in html:
        pat = re.compile(re.escape(V87_MARKER_START) + r".*?" + re.escape(V87_MARKER_END), re.S)
        html = pat.sub(lambda _: V87_SNIPPET_V88, html, count=1)
        print("[INDEX] Upgraded WF_V87 date badges to cover home 'أقوى عروض اليوم' cards")
    elif "</body>" in html:
        html = html.replace("</body>", V87_SNIPPET_V88 + "\n\n</body>", 1)
        print("[INDEX] Inserted WF_V87 v88 date badges")

    # 3. Minor Arabic grammar polish: 'متاجر)' after >=11 count -> 'متجراً)'
    new_html2, n2 = re.subn(
        r"(\$\{[^}]+\}\s*)متاجر\)",
        r"\1متجراً)",
        html,
    )
    if n2 > 0:
        html = new_html2
        print(f"[INDEX] Grammar polish: 'متاجر)' -> 'متجراً)' ({n2}x)")

    if html != orig:
        INDEX_PATH.write_text(html, encoding="utf-8")
        return True
    return False


def bump_sw() -> bool:
    if not SW_PATH.exists():
        print("[SW] sw.js not found")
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
    changed = patch_index()
    if changed:
        bump_sw()
    print("PRICES_CSV_TOUCHED: NO (0 edits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
