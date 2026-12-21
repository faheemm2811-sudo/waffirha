#!/usr/bin/env python3
"""Safely inject WF_UNITPRICE_V84 (per-kg & per-liter true unit price badges) into index.html
and bump sw.js cache version from waffirha-v83 -> waffirha-v84. Idempotent and zero-risk to base64 assets.
"""
import os
import re
import sys

INDEX_PATH = "index.html"
SW_PATH = "sw.js"
MARKER_START = "<!-- === WF_UNITPRICE_V84_START === -->"
MARKER_END = "<!-- === WF_UNITPRICE_V84_END === -->"

SNIPPET = """
<!-- === WF_UNITPRICE_V84_START === -->
<style id="waffirha-unitprice-v84-css">
  .wf84-unit-pill {
    display: inline-flex !important;
    align-items: center !important;
    gap: 2px !important;
    font-size: 10.5px !important;
    font-weight: 700 !important;
    line-height: 1.25 !important;
    padding: 2px 7px !important;
    border-radius: 999px !important;
    background: #EFF6FF !important;
    color: #1D4ED8 !important;
    border: 1px solid #BFDBFE !important;
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums !important;
  }
  html.waffirha-dark .wf84-unit-pill {
    background: rgba(59, 130, 246, 0.2) !important;
    color: #93C5FD !important;
    border-color: rgba(96, 165, 250, 0.4) !important;
  }
  /* Keep bottom content comfortable above mobile nav bar */
  #view-shop {
    padding-bottom: 112px !important;
  }
</style>
<script id="waffirha-unitprice-v84-js">
(function () {
  var rafId = 0;

  var WEIGHT_KG = {
    'kg': 1, 'kgs': 1, 'kilo': 1, 'كجم': 1, 'كيلو': 1, 'كغ': 1,
    'g': 0.001, 'gm': 0.001, 'gms': 0.001, 'gram': 0.001, 'grams': 0.001,
    'جم': 0.001, 'جرام': 0.001, 'غرام': 0.001, 'غ': 0.001
  };
  var VOLUME_L = {
    'l': 1, 'lt': 1, 'ltr': 1, 'ltrs': 1, 'liter': 1, 'litre': 1, 'liters': 1, 'litres': 1,
    'لتر': 1, 'ل': 1,
    'ml': 0.001, 'mls': 0.001, 'مل': 0.001, 'ملي': 0.001, 'مليلتر': 0.001
  };

  var UNIT_PAT = '(?:كجم|كيلو|كغ|جرام|غرام|جم|لتر|مليلتر|ملي|مل|kg|kgs|kilo|grams|gram|gms|gm|g|litres|litre|liters|liter|ltrs|ltr|lt|l|mls|ml)';
  var MULTI_RE = new RegExp('(?:^|[\\\\s(])(\\\\d{1,3})\\\\s*[x×\\\\*]\\\\s*(\\\\d+(?:\\\\.\\\\d+)?)\\\\s*(' + UNIT_PAT + ')(?=$|[\\\\s),/])', 'i');
  var SINGLE_RE = new RegExp('(?:^|[\\\\s(])(\\\\d+(?:\\\\.\\\\d+)?)\\\\s*(' + UNIT_PAT + ')(?=$|[\\\\s),/])', 'i');

  function isEn() {
    return (typeof state !== 'undefined' && state.lang === 'en') || document.documentElement.lang === 'en';
  }

  function parseUnitMeasure(text) {
    if (!text) return null;
    var s = String(text).replace(/[٠-٩]/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.indexOf(d); });
    var qty = 1;
    var val = 0;
    var unit = '';

    var m = s.match(MULTI_RE);
    if (m) {
      qty = parseFloat(m[1]);
      val = parseFloat(m[2]);
      unit = m[3].toLowerCase();
    } else {
      var m2 = s.match(SINGLE_RE);
      if (!m2) return null;
      val = parseFloat(m2[1]);
      unit = m2[2].toLowerCase();
    }
    if (!isFinite(qty) || !isFinite(val) || qty <= 0 || val <= 0) return null;

    var total = qty * val;
    if (Object.prototype.hasOwnProperty.call(WEIGHT_KG, unit)) {
      var kg = total * WEIGHT_KG[unit];
      if (kg < 0.05 || kg > 100) return null;
      return { amount: kg, kind: 'kg' };
    }
    if (Object.prototype.hasOwnProperty.call(VOLUME_L, unit)) {
      var ltr = total * VOLUME_L[unit];
      if (ltr < 0.05 || ltr > 100) return null;
      return { amount: ltr, kind: 'l' };
    }
    return null;
  }

  function formatUnitPrice(price, text) {
    var p = Number(price || 0);
    if (!isFinite(p) || p <= 0) return '';
    var meas = parseUnitMeasure(text);
    if (!meas) return '';
    var up = p / meas.amount;
    if (!isFinite(up) || up < 0.05 || up > 50) return '';
    var en = isEn();
    if (meas.kind === 'kg') {
      return up.toFixed(3) + (en ? ' BHD/kg' : ' د.ب/كجم');
    }
    return up.toFixed(3) + (en ? ' BHD/L' : ' د.ب/لتر');
  }

  function extractPrice(text) {
    if (!text) return 0;
    var m = String(text).match(/(\\d+\\.\\d{2,3})/);
    return m ? parseFloat(m[1]) : 0;
  }

  function ensurePill(container, label) {
    var existing = container.querySelector('.wf84-unit-pill');
    if (!label) {
      if (existing) existing.remove();
      return;
    }
    if (existing) {
      if (existing.textContent !== label) existing.textContent = label;
      return;
    }
    var pill = document.createElement('span');
    pill.className = 'wf84-unit-pill';
    pill.textContent = label;
    container.appendChild(pill);
  }

  function annotateCatalogCards() {
    var cards = document.querySelectorAll('.wf4-card');
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var nameEl = card.querySelector('.wf4-name');
      var priceEl = card.querySelector('.wf4-price');
      var metaEl = card.querySelector('.wf4-meta');
      if (!nameEl || !priceEl || !metaEl) continue;
      var price = extractPrice(priceEl.textContent);
      var lbl = formatUnitPrice(price, nameEl.textContent);
      // Fallback to English name from state if Arabic name didn't include size
      if (!lbl && typeof state !== 'undefined' && Array.isArray(state.products)) {
        var fav = card.querySelector('button[onclick*="toggleFavorite("]');
        var pm = fav && (fav.getAttribute('onclick') || '').match(/['"]([^'"]+)['"]/);
        if (pm && pm[1]) {
          var prod = state.products.find(function (x) { return x.id === pm[1]; });
          if (prod) lbl = formatUnitPrice(price, (prod.nameEn || '') + ' ' + (prod.name || ''));
        }
      }
      ensurePill(metaEl, lbl);
    }
  }

  function annotateVariantRows() {
    var listEl = document.getElementById('variants-modal-list');
    if (!listEl) return;
    var btns = listEl.querySelectorAll('button[onclick*="selectGroupVariant("]');
    for (var i = 0; i < btns.length; i++) {
      var btn = btns[i];
      var nameDiv = btn.querySelector('.font-extrabold');
      var metaDiv = btn.querySelector('.flex.flex-wrap');
      if (!nameDiv || !metaDiv) continue;
      var price = extractPrice(metaDiv.textContent);
      var lbl = formatUnitPrice(price, nameDiv.textContent);
      if (!lbl && typeof state !== 'undefined' && Array.isArray(state.products)) {
        var m = (btn.getAttribute('onclick') || '').match(/selectGroupVariant\\([^,]+,\\s*['"]([^'"]+)['"]/);
        if (m && m[1]) {
          var prod = state.products.find(function (x) { return x.id === m[1]; });
          if (prod) lbl = formatUnitPrice(price, (prod.nameEn || '') + ' ' + (prod.name || ''));
        }
      }
      ensurePill(metaDiv, lbl);
    }
  }

  function runAll() {
    annotateCatalogCards();
    annotateVariantRows();
  }

  function schedule() {
    if (rafId) return;
    rafId = window.requestAnimationFrame(function () {
      rafId = 0;
      runAll();
    });
  }

  if (window.MutationObserver) {
    var obs = new MutationObserver(schedule);
    if (document.body) {
      obs.observe(document.body, { childList: true, subtree: true });
    } else {
      document.addEventListener('DOMContentLoaded', function () {
        obs.observe(document.body, { childList: true, subtree: true });
      });
    }
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', runAll);
  } else {
    runAll();
  }
})();
</script>
<!-- === WF_UNITPRICE_V84_END === -->
"""


def main():
    if not os.path.exists(INDEX_PATH):
        print(f"ERROR: {INDEX_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    if MARKER_START in html:
        print("ALREADY_PATCHED: WF_UNITPRICE_V84 already present in index.html")
        # Replace existing block cleanly so re-runs stay up to date
        pattern = re.compile(re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END), re.S)
        new_html = pattern.sub(SNIPPET.strip(), html, count=1)
    else:
        if "</body>" not in html:
            print("ERROR: </body> not found in index.html", file=sys.stderr)
            sys.exit(1)
        new_html = html.replace("</body>", SNIPPET.strip() + "\n\n</body>", 1)

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write(new_html)
    print(f"PATCHED index.html ({len(html)} -> {len(new_html)} bytes)")

    if os.path.exists(SW_PATH):
        with open(SW_PATH, "r", encoding="utf-8") as f:
            sw = f.read()
        new_sw = re.sub(r"waffirha-v\d+", "waffirha-v84", sw)
        if new_sw != sw:
            with open(SW_PATH, "w", encoding="utf-8") as f:
                f.write(new_sw)
            print("BUMPED sw.js cache name -> waffirha-v84")
        else:
            print("sw.js already at waffirha-v84 (or custom name)")

    print("DONE WF_UNITPRICE_V84")


if __name__ == "__main__":
    main()
