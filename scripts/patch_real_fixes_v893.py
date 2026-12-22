#!/usr/bin/env python3
"""
patch_real_fixes_v893.py
Surgical, 100%-verified fixes based on reading the actual live index.html:
1. getProductGroup (grp_nuts): 'لوز' matched 'لوزين' (Lusine bread) -> add word boundary & exclude bread/toast/لوزين.
2. wfPickIcon: 'بيض' was checked before 'خبز' and matched 'أبيض' -> move bread above egg & add Arabic word boundary on 'بيض'.
3. waffirha-v85-js: '.wf4-grid, #product-grid, #view-shop .wf4-card' didn't match the real '#products-grid' container,
   hiding BOTH the existing 'الأساسيات اليومية' bar and the existing '⚡ الأرخص للكيلو / اللتر' sort bar!
   Fix selector to '#products-grid' AND add 'الأرخص أولاً' (total price low-to-high) button inside the existing sort bar.
4. Remove the unused/superseded WF_V892_ICON_FIX and WF_V892_SORT script blocks.
5. Dynamically bump sw.js cache version by +1 (e.g., waffirha-v100 -> waffirha-v101).
"""
from pathlib import Path
import re
import sys


def patch_index():
    p = Path("index.html")
    if not p.exists():
        print("ERROR: index.html not found")
        return False

    html = p.read_text(encoding="utf-8")
    orig = html
    changes = []

    # 1) Fix grp_nuts matching 'لوزين' (Lusine bread) via bare 'لوز'
    old_nuts = "فستق|كاجو|مكسرات|تمر|لوز|جوز|بندق"
    new_nuts = "فستق|كاجو|مكسرات|تمر|(?:^|\\s)لوز(?:\\s|$)|جوز|بندق"
    if old_nuts in html:
        html = html.replace(old_nuts, new_nuts, 1)
        changes.append("grp_nuts_almond_boundary")

    old_nuts_excl = "!/حليب لوز|almond milk|حلاوة|halwa|فستق 300|pistachio spread/.test(n)"
    new_nuts_excl = "!/حليب لوز|almond milk|حلاوة|halwa|فستق 300|pistachio spread|خبز|توست|لوزين|صامولي|bread|toast/.test(n)"
    if old_nuts_excl in html:
        html = html.replace(old_nuts_excl, new_nuts_excl, 1)
        changes.append("grp_nuts_exclude_bread")

    # 2) Fix wfPickIcon: bread above egg & word-boundary guard on بيض (so أبيض never triggers egg)
    old_rules = (
        "    [/بيض|egg/i, '🥚', '#F1F5F9'],\n"
        "    [/خبز|توست|صمون|كرواسون|كعك|كيك|bread|toast|bakery/i, '🍞', '#FFEDD5'],"
    )
    new_rules = (
        "    [/خبز|توست|صمون|كرواسون|كعك|كيك|bread|toast|bakery/i, '🍞', '#FFEDD5'],\n"
        "    [/(?:^|[\\s\\-\\(\\),،\\/])بيض(?:ة|تين)?(?=$|[\\s\\-\\(\\),،\\/])|\\beggs?\\b/i, '🥚', '#F1F5F9'],"
    )
    if old_rules in html:
        html = html.replace(old_rules, new_rules, 1)
        changes.append("wfPickIcon_bread_before_egg")

    # 3) Fix hidden Essentials bar & Sort bar selector ('#product-grid' -> '#products-grid')
    old_sel = 'document.querySelector(".wf4-grid, #product-grid, #view-shop .wf4-card")'
    new_sel = 'document.querySelector("#products-grid")'
    cnt_sel = html.count(old_sel)
    if cnt_sel:
        html = html.replace(old_sel, new_sel)
        changes.append(f"fix_products_grid_selector={cnt_sel}")

    # 4) Add 'الأرخص أولاً' (lowest total price first) button right inside the existing wf88-sort-bar
    old_sort_comment = 'var sortMode = "default";      // "default" | "unit"'
    if old_sort_comment in html:
        html = html.replace(
            old_sort_comment,
            'var sortMode = "default";      // "default" | "price" | "unit"',
            1,
        )
        changes.append("sort_mode_price_comment")

    old_extract_fn = "  function applyCardSorting() {"
    price_helper = (
        "  function extractCardPackPrice(card) {\n"
        "    var priceEl = card.querySelector('.wf4-price');\n"
        "    if (!priceEl) return Infinity;\n"
        "    var pm = (priceEl.textContent || '').match(/(\\d+(?:\\.\\d+)?)/);\n"
        "    if (!pm) return Infinity;\n"
        "    var v = parseFloat(pm[1]);\n"
        "    return (isFinite(v) && v > 0) ? v : Infinity;\n"
        "  }\n\n"
    )
    if old_extract_fn in html and "function extractCardPackPrice(" not in html:
        html = html.replace(old_extract_fn, price_helper + old_extract_fn, 1)
        changes.append("add_extractCardPackPrice")

    old_sort_branch = '    if (sortMode === "unit") {'
    new_sort_branch = (
        '    if (sortMode === "price") {\n'
        '      sorted.sort(function (a, b) {\n'
        '        var pa = extractCardPackPrice(a);\n'
        '        var pb = extractCardPackPrice(b);\n'
        '        if (pa !== pb) return pa - pb;\n'
        '        return parseInt(a.getAttribute("data-wf88-idx"), 10) - parseInt(b.getAttribute("data-wf88-idx"), 10);\n'
        '      });\n'
        '    } else if (sortMode === "unit") {'
    )
    if old_sort_branch in html and 'sortMode === "price"' not in html:
        html = html.replace(old_sort_branch, new_sort_branch, 1)
        changes.append("add_sort_price_branch")

    old_bar_sync = (
        '    var lblDef = en ? "Default" : "الافتراضي";\n'
        '    var lblUnit = en ? "⚡ Cheapest / kg or L" : "⚡ الأرخص للكيلو / اللتر";\n'
        '    var lblTitle = en ? "Sort:" : "الترتيب:";\n\n'
        '    if (bar) {\n'
        '      var t = bar.querySelector(".wf88-sort-label");\n'
        '      var bd = bar.querySelector(\'[data-wf88-mode="default"]\');\n'
        '      var bu = bar.querySelector(\'[data-wf88-mode="unit"]\');\n'
        '      if (t && t.textContent !== lblTitle) t.textContent = lblTitle;\n'
        '      if (bd) {\n'
        '        if (bd.textContent !== lblDef) bd.textContent = lblDef;\n'
        '        bd.classList.toggle("active", sortMode === "default");\n'
        '      }\n'
        '      if (bu) {\n'
        '        if (bu.textContent !== lblUnit) bu.textContent = lblUnit;\n'
        '        bu.classList.toggle("active", sortMode === "unit");\n'
        '      }\n'
        '      return;\n'
        '    }'
    )
    new_bar_sync = (
        '    var lblDef = en ? "Default" : "الافتراضي";\n'
        '    var lblPrice = en ? "Cheapest first" : "الأرخص أولاً";\n'
        '    var lblUnit = en ? "⚡ Cheapest / kg or L" : "⚡ الأرخص للكيلو / اللتر";\n'
        '    var lblTitle = en ? "Sort:" : "الترتيب:";\n\n'
        '    if (bar) {\n'
        '      var t = bar.querySelector(".wf88-sort-label");\n'
        '      var bd = bar.querySelector(\'[data-wf88-mode="default"]\');\n'
        '      var bp = bar.querySelector(\'[data-wf88-mode="price"]\');\n'
        '      var bu = bar.querySelector(\'[data-wf88-mode="unit"]\');\n'
        '      if (t && t.textContent !== lblTitle) t.textContent = lblTitle;\n'
        '      if (bd) {\n'
        '        if (bd.textContent !== lblDef) bd.textContent = lblDef;\n'
        '        bd.classList.toggle("active", sortMode === "default");\n'
        '      }\n'
        '      if (bp) {\n'
        '        if (bp.textContent !== lblPrice) bp.textContent = lblPrice;\n'
        '        bp.classList.toggle("active", sortMode === "price");\n'
        '      }\n'
        '      if (bu) {\n'
        '        if (bu.textContent !== lblUnit) bu.textContent = lblUnit;\n'
        '        bu.classList.toggle("active", sortMode === "unit");\n'
        '      }\n'
        '      return;\n'
        '    }'
    )
    if old_bar_sync in html:
        html = html.replace(old_bar_sync, new_bar_sync, 1)
        changes.append("sync_sort_price_btn")

    old_bar_html = (
        '        \'<button type="button" class="wf88-sort-btn\' + (sortMode === "default" ? " active" : "") + \'" data-wf88-mode="default">\' + lblDef + \'</button>\' +\n'
        '        \'<button type="button" class="wf88-sort-btn\' + (sortMode === "unit" ? " active" : "") + \'" data-wf88-mode="unit">\' + lblUnit + \'</button>\' +'
    )
    new_bar_html = (
        '        \'<button type="button" class="wf88-sort-btn\' + (sortMode === "default" ? " active" : "") + \'" data-wf88-mode="default">\' + lblDef + \'</button>\' +\n'
        '        \'<button type="button" class="wf88-sort-btn\' + (sortMode === "price" ? " active" : "") + \'" data-wf88-mode="price">\' + lblPrice + \'</button>\' +\n'
        '        \'<button type="button" class="wf88-sort-btn\' + (sortMode === "unit" ? " active" : "") + \'" data-wf88-mode="unit">\' + lblUnit + \'</button>\' +'
    )
    if old_bar_html in html:
        html = html.replace(old_bar_html, new_bar_html, 1)
        changes.append("render_sort_price_btn")

    old_runall_sort = '    if (sortMode === "unit") applyCardSorting();'
    new_runall_sort = '    if (sortMode === "unit" || sortMode === "price") applyCardSorting();'
    if old_runall_sort in html:
        html = html.replace(old_runall_sort, new_runall_sort, 1)
        changes.append("runall_sort_price")

    # 5) Remove superseded WF_V892_ICON_FIX and WF_V892_SORT script tags cleanly
    for marker in ("WF_V892_ICON_FIX", "WF_V892_SORT"):
        pat = re.compile(r"\s*<script>\s*/\*\s*" + marker + r"\s*\*/[\s\S]*?</script>", re.MULTILINE)
        html, n = pat.subn("", html)
        if n:
            changes.append(f"removed_{marker}={n}")

    if html == orig:
        print("NO_CHANGES: nothing matched")
        return False

    p.write_text(html, encoding="utf-8")
    print(f"PATCHED index.html: {', '.join(changes)}")
    return True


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
    if patch_index():
        bump_sw()
        print("RESULT: OK")
    else:
        print("RESULT: NO_CHANGES")
    return 0


if __name__ == "__main__":
    sys.exit(main())
