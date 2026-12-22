#!/usr/bin/env python3
"""
patch_audit_v87.py
Applies all verified audit fixes across 4 files in one safe pass:
1. scripts/update_prices.py:
   - Adds /kg, /per kg, /l, /per l support in extract_size_sig() (fixes SKIP_NO_SIZE on produce/meat).
   - Retains real verified_dates up to 30 days honestly (FRESH_DAYS=7 stays unchanged for verified counts).
2. scripts/track_price_history.py:
   - Fixes parse_cheapest_prices() to read wide-format store columns (instead of missing 'price' column).
   - Fixes bump_sw() to increment waffirha-v<N> dynamically (never downgrade to waffirha-v89).
3. index.html:
   - Adds WF_V87 real per-store update date chip (e.g. '22 Dec' / '22 ديسمبر') using verified.json -> verified_dates.
   - Adds missing dates icon (🌴) rule inside window.wfPickIcon definition.
4. sw.js:
   - Adds ignoreSearch: true offline cache fallback for .json/.csv requests and bumps cache version by +1.

NEVER modifies prices.csv or electronics.json.
"""

from pathlib import Path
import re
import sys

ROOT = Path(".")
UPDATE_PRICES_PATH = ROOT / "scripts" / "update_prices.py"
TRACK_HIST_PATH = ROOT / "scripts" / "track_price_history.py"
INDEX_PATH = ROOT / "index.html"
SW_PATH = ROOT / "sw.js"

V87_MARKER_START = "<!-- === WF_V87_DATES_START === -->"
V87_MARKER_END = "<!-- === WF_V87_DATES_END === -->"

V87_SNIPPET = r"""<!-- === WF_V87_DATES_START === -->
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

  function getPidByName(nameStr) {
    if (!nameToId) {
      if (typeof state === 'undefined' || !Array.isArray(state.products)) return '';
      nameToId = Object.create(null);
      for (var i = 0; i < state.products.length; i++) {
        var p = state.products[i];
        if (!p || !p.id) continue;
        if (p.name) nameToId[normText(p.name)] = String(p.id);
        if (p.nameEn) nameToId[normText(p.nameEn)] = String(p.id);
      }
    }
    return nameToId[normText(nameStr)] || '';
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

  function annotate() {
    if (!vDates) return;
    // 1. Annotate product cards with latest real verified date for that item
    var cards = document.querySelectorAll('.wf4-card');
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var nameEl = card.querySelector('.wf4-name');
      var metaEl = card.querySelector('.wf4-meta');
      if (!nameEl || !metaEl) continue;
      var pid = getPidByName(nameEl.textContent);
      var iso = latestDateForPid(pid);
      if (!iso) continue;
      var label = fmtShortDate(iso);
      if (!label) continue;
      var existing = metaEl.querySelector('.wf87-date');
      if (existing) {
        if (existing.textContent !== label) existing.textContent = label;
        continue;
      }
      var chip = document.createElement('span');
      chip.className = 'wf87-date';
      chip.textContent = label;
      chip.title = isEn() ? ('Price verified: ' + iso) : ('تاريخ التحقق من السعر: ' + iso);
      metaEl.appendChild(chip);
    }

    // 2. Annotate per-store rows inside comparison/product modals when store name & product title are visible
    var modalTitle = document.querySelector('.modal-title, #detail-name, #prod-detail-name, [data-wf-modal-title]');
    if (!modalTitle) return;
    var mPid = getPidByName(modalTitle.textContent);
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
      var dLabel = fmtShortDate(matchedDate);
      if (!dLabel) continue;
      var badge = document.createElement('span');
      badge.className = 'wf87-date';
      badge.textContent = dLabel;
      badge.title = isEn() ? ('Verified: ' + matchedDate) : ('آخر تحقق: ' + matchedDate);
      row.appendChild(badge);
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


def patch_update_prices() -> bool:
    if not UPDATE_PRICES_PATH.exists():
        print("[UPDATE_PRICES] Not found, skipping")
        return False
    src = UPDATE_PRICES_PATH.read_text(encoding="utf-8")
    orig = src

    # 1. Support trailing /kg, /per kg, /l, /per l in extract_size_sig()
    anchor = '    return None\n\n\ndef _is_teabag_count_equiv'
    addition = (
        "    per_kg = rx_search(r'(?:/|\\bper\\s+)\\s*(kg|kgs|kilo)\\b', t)\n"
        "    if per_kg:\n"
        '        return ("single", 1000.0, "g")\n'
        "    per_l = rx_search(r'(?:/|\\bper\\s+)\\s*(l|ltr|ltrs|litre|litres|liter|liters)\\b', t)\n"
        "    if per_l:\n"
        '        return ("single", 1000.0, "ml")\n'
        "    return None\n\n\n"
        "def _is_teabag_count_equiv"
    )
    if "per_kg = rx_search" in src:
        print("[UPDATE_PRICES] OK: /kg and /per kg support already present")
    elif anchor in src:
        src = src.replace(anchor, addition, 1)
        print("[UPDATE_PRICES] Added /kg, /per kg, /l, /per l support to extract_size_sig()")
    else:
        print("[UPDATE_PRICES] WARN: extract_size_sig anchor not found")

    # 2. Keep verified_dates for up to 30 days honestly while FRESH_DAYS=7 stays for verified counts
    old_date_check = (
        "if pid in by_id and isinstance(dstr, str) and dstr >= cutoff_str:\n"
        "                            verified_dates.setdefault(st_name, {})[pid] = dstr\n"
        "                            verified_map.setdefault(st_name, set()).add(pid)"
    )
    new_date_check = (
        "if pid in by_id and isinstance(dstr, str) and dstr >= history_cutoff_str:\n"
        "                            verified_dates.setdefault(st_name, {})[pid] = dstr\n"
        "                            if dstr >= cutoff_str:\n"
        "                                verified_map.setdefault(st_name, set()).add(pid)"
    )
    if "history_cutoff_str" in src:
        print("[UPDATE_PRICES] OK: 30-day verified_dates retention already present")
    elif old_date_check in src and 'cutoff_str = (today_dt - timedelta(days=FRESH_DAYS)).strftime("%Y-%m-%d")' in src:
        src = src.replace(
            'cutoff_str = (today_dt - timedelta(days=FRESH_DAYS)).strftime("%Y-%m-%d")',
            'cutoff_str = (today_dt - timedelta(days=FRESH_DAYS)).strftime("%Y-%m-%d")\n    history_cutoff_str = (today_dt - timedelta(days=30)).strftime("%Y-%m-%d")',
            1,
        )
        src = src.replace(old_date_check, new_date_check, 1)
        print("[UPDATE_PRICES] Retained real verified_dates for 30 days (FRESH_DAYS=7 unchanged)")

    if src != orig:
        UPDATE_PRICES_PATH.write_text(src, encoding="utf-8")
        return True
    return False


def patch_track_price_history() -> bool:
    if not TRACK_HIST_PATH.exists():
        print("[TRACK_HIST] Not found, skipping")
        return False
    src = TRACK_HIST_PATH.read_text(encoding="utf-8")
    orig = src

    # 1. Fix parse_cheapest_prices() to read wide-format store columns instead of non-existent 'price' column
    old_fn_pat = re.compile(r"def parse_cheapest_prices\(\):.*?return cheapest, name_map", re.S)
    new_fn = '''def parse_cheapest_prices():
    if not os.path.exists(PRICES_PATH):
        print(f"ERROR: {PRICES_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    meta_cols = {"id", "product_id", "name_ar", "name_en", "name", "category"}
    cheapest = {}
    name_map = {}
    with open(PRICES_PATH, "r", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = (row.get("id") or row.get("product_id") or "").strip()
            if not pid:
                continue
            if pid not in name_map:
                nar = (row.get("name_ar") or row.get("name") or "").strip()
                if nar:
                    name_map[pid] = nar
            # Support both wide-format (one column per store) and legacy narrow format
            for col, raw in row.items():
                if not col or col.strip().lower() in meta_cols:
                    continue
                s = (raw or "").strip().replace(",", "")
                if not s:
                    continue
                try:
                    val = float(s)
                except ValueError:
                    continue
                if val <= 0 or val > 200:
                    continue
                val = round(val, 3)
                if pid not in cheapest or val < cheapest[pid]:
                    cheapest[pid] = val
    return cheapest, name_map'''

    if "meta_cols" not in src and old_fn_pat.search(src):
        src = old_fn_pat.sub(lambda _: new_fn, src, count=1)
        print("[TRACK_HIST] Fixed parse_cheapest_prices() to read wide-format store columns")
    elif "meta_cols" in src:
        print("[TRACK_HIST] OK: parse_cheapest_prices() already fixed")

    # 2. Fix bump_sw() so it increments dynamically instead of downgrading to waffirha-v89
    old_bump = 'new_sw = re.sub(r"waffirha-v\\d+", "waffirha-v89", sw)'
    new_bump = 'new_sw = re.sub(r"(waffirha-v)(\\d+)", lambda m: m.group(1) + str(int(m.group(2)) + 1), sw, count=1)'
    if old_bump in src:
        src = src.replace(old_bump, new_bump, 1)
        src = src.replace('print("BUMPED sw.js cache name -> waffirha-v89")', 'print("BUMPED sw.js cache name by +1")', 1)
        print("[TRACK_HIST] Fixed bump_sw() to increment version dynamically (no downgrade to v89)")

    if src != orig:
        TRACK_HIST_PATH.write_text(src, encoding="utf-8")
        return True
    return False


def patch_index() -> bool:
    if not INDEX_PATH.exists():
        print("[INDEX] index.html not found, skipping")
        return False
    html = INDEX_PATH.read_text(encoding="utf-8")
    orig = html

    # 1. Inject WF_V87 verified date chip JS/CSS
    if V87_MARKER_START in html:
        pat = re.compile(re.escape(V87_MARKER_START) + r".*?" + re.escape(V87_MARKER_END), re.S)
        html = pat.sub(lambda _: V87_SNIPPET, html, count=1)
        print("[INDEX] Updated WF_V87 date badge block")
    elif "</body>" in html:
        html = html.replace("</body>", V87_SNIPPET + "\n\n</body>", 1)
        print("[INDEX] Injected WF_V87 real verified-date badges")

    # 2. Fix dates icon inside window.wfPickIcon DEFINITION (not caller!)
    def_idx = html.find("window.wfPickIcon =")
    if def_idx == -1:
        def_idx = html.find("window.wfPickIcon=")
    if def_idx != -1:
        win = html[def_idx : def_idx + 4000]
        if "تمور" in win or "medjool" in win.lower():
            print("[INDEX] OK: dates icon rule already present in window.wfPickIcon")
        else:
            m_tuple = re.search(r"([ \t]*\[/[^\n]+/i,\s*['\"][^\n]*?\],?\s*\n)", win)
            m_if = re.search(r"([ \t]*if\s*\(\s*/[^\n]+/i\.test\((\w+)\)\s*\)\s*return\s*[^\n]+\n)", win)
            if m_tuple:
                pos = def_idx + m_tuple.start()
                rule = "      [/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i, '🌴', '#FEF3C7'],\n"
                html = html[:pos] + rule + html[pos:]
                print("[INDEX] Added dates icon (🌴) rule (array style) in window.wfPickIcon")
            elif m_if:
                var_name = m_if.group(2)
                orig_line = m_if.group(1)
                if "emoji:" in orig_line:
                    rule = f"    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test({var_name})) return {{ emoji: '🌴', bg: '#FEF3C7' }};\n"
                elif "return [" in orig_line:
                    rule = f"    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test({var_name})) return ['🌴', '#FEF3C7'];\n"
                else:
                    rule = f"    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test({var_name})) return {{ e: '🌴', bg: '#FEF3C7' }};\n"
                pos = def_idx + m_if.start()
                html = html[:pos] + rule + html[pos:]
                print(f"[INDEX] Added dates icon (🌴) rule (if style, var={var_name}) in window.wfPickIcon")
            else:
                preview = "\n".join(win.splitlines()[:10])
                print("[INDEX] WARN: Unmatched window.wfPickIcon body:\n" + preview)
    else:
        print("[INDEX] WARN: window.wfPickIcon definition not found")

    if html != orig:
        INDEX_PATH.write_text(html, encoding="utf-8")
        return True
    return False


def patch_sw() -> bool:
    if not SW_PATH.exists():
        print("[SW] sw.js not found, skipping")
        return False
    sw = SW_PATH.read_text(encoding="utf-8")
    orig = sw

    # 1. Improve offline cache match for ?t=... on .json/.csv + offline navigate fallback
    old_catch = ".catch(() => caches.match(req))"
    new_catch = (
        ".catch(() => caches.match(req, { ignoreSearch: /\\.(json|csv)(\\?|$)/i.test(url.pathname) })"
        ".then((r) => r || (req.mode === 'navigate' ? caches.match('./') : undefined)))"
    )
    if old_catch in sw:
        sw = sw.replace(old_catch, new_catch, 1)
        print("[SW] Added ignoreSearch offline matching for .json/.csv and navigate fallback")

    # 2. Bump cache version by +1
    m = re.search(r"(waffirha-v)(\d+)", sw)
    if m:
        old_ver = f"{m.group(1)}{m.group(2)}"
        new_ver = f"{m.group(1)}{int(m.group(2)) + 1}"
        sw = sw.replace(old_ver, new_ver, 1)
        print(f"[SW] Bumped cache version: {old_ver} -> {new_ver}")

    if sw != orig:
        SW_PATH.write_text(sw, encoding="utf-8")
        return True
    return False


def main() -> int:
    c1 = patch_update_prices()
    c2 = patch_track_price_history()
    c3 = patch_index()
    c4 = patch_sw()
    print(f"\nDONE patch_audit_v87: update_prices={c1} track_price_history={c2} index={c3} sw={c4}")
    print("PRICES_CSV_TOUCHED: NO (0 edits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
