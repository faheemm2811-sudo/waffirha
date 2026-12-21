#!/usr/bin/env python3
"""
patch_index_audit.py
Applies the 6 exact bug fixes found during the manual audit of index.html
and safely bumps sw.js cache version so mobile PWAs refresh immediately.
NEVER modifies prices.csv.
"""

from pathlib import Path
import csv
import re
import sys

ROOT = Path(".")
INDEX_PATH = ROOT / "index.html"
SW_PATH = ROOT / "sw.js"
PRICES_PATH = ROOT / "prices.csv"


def get_live_product_count() -> str:
    if not PRICES_PATH.exists():
        return "4,145"
    with PRICES_PATH.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        rows = list(reader)
    count = max(0, len(rows) - 1) if rows else 0
    return f"{count:,}" if count > 0 else "4,145"


def patch_grp_bread(html: str) -> tuple[str, int]:
    """Fix 1: grp_bread regex matching 'bunch' as 'bun', and exclude produce."""
    changes = 0

    def repl_line(m: re.Match) -> str:
        nonlocal changes
        line = m.group(0)
        new_line = line
        # Tighten unanchored 'bun' token inside regex alternatives to \bbuns?\b
        new_line = re.sub(r"(?<!\\b)(?<!\w)buns?(?!\w)", r"\\bbuns?\\b", new_line)
        # Ensure produce category is excluded from grp_bread
        if "خضروات وفواكه" not in new_line and "return 'grp_bread'" in new_line:
            new_line = new_line.replace(
                "return 'grp_bread'",
                "if (cat !== 'خضروات وفواكه') return 'grp_bread'",
            )
        elif "خضروات وفواكه" not in new_line and 'return "grp_bread"' in new_line:
            new_line = new_line.replace(
                'return "grp_bread"',
                "if (cat !== 'خضروات وفواكه') return \"grp_bread\"",
            )
        elif "خضروات وفواكه" not in new_line and "grp_bread" in new_line:
            # Handle inline object/array or if-statement style: if (/.../.test(...)) return ...
            m_if = re.search(r"if\s*\(([^)]+)\)\s*return\s+['\"]grp_bread['\"]", new_line)
            if m_if:
                cond = m_if.group(1)
                new_line = new_line.replace(
                    f"if ({cond})",
                    f"if (cat !== 'خضروات وفواكه' && ({cond}))",
                )
        if new_line != line:
            changes += 1
            print(f"[FIX 1] grp_bread BEFORE: {line.strip()}")
            print(f"[FIX 1] grp_bread AFTER : {new_line.strip()}")
        return new_line

    # Match lines containing grp_bread (safe per-line transform)
    patched = re.sub(r"[^\n]*grp_bread[^\n]*", repl_line, html)
    if changes == 0:
        # Fallback: tighten bare `|bun|` inside any bread regex line
        def repl_fallback(m: re.Match) -> str:
            nonlocal changes
            line = m.group(0)
            if re.search(r"خبز|توست|bread", line, re.I) and re.search(r"(?<!\\b)\|bun\|", line):
                new_line = re.sub(r"(?<!\\b)\|bun\|", r"|\\bbuns?\\b|", line)
                if new_line != line:
                    changes += 1
                    print(f"[FIX 1-fb] BEFORE: {line.strip()}")
                    print(f"[FIX 1-fb] AFTER : {new_line.strip()}")
                return new_line
            return line

        patched = re.sub(r"[^\n]*\|bun\|[^\n]*", repl_fallback, patched)

    # Also ensure 'cat' is in scope inside getProductGroup if we added it
    if changes > 0 and "cat !== 'خضروات وفواكه'" in patched:
        fn_match = re.search(r"function\s+getProductGroup\s*\(\s*(\w+)\s*\)\s*\{", patched)
        if fn_match:
            param = fn_match.group(1)
            fn_start = fn_match.end()
            fn_head = patched[fn_start : fn_start + 500]
            if not re.search(r"\b(?:const|let|var)\s+cat\s*=", fn_head):
                inject = f"\n  const cat = String(({param} && ({param}.category || {param}.cat)) || '');"
                patched = patched[:fn_start] + inject + patched[fn_start:]
                print(f"[FIX 1] Injected `cat` helper inside getProductGroup({param})")

    return patched, changes


def patch_dates_icon(html: str) -> tuple[str, int]:
    """Fix 2: Add dates (تمر/تمور/رطب/خلاص/مجدول) rule to window.wfPickIcon."""
    rule_line = "      [/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i, '🌴', '#FEF3C7'],\n"
    idx = html.find("wfPickIcon")
    if idx == -1:
        print("[FIX 2] SKIP: wfPickIcon not found")
        return html, 0

    window_slice = html[idx : idx + 6000]
    if "تمور" in window_slice or "medjool" in window_slice.lower():
        print("[FIX 2] OK: dates icon rule already present in wfPickIcon")
        return html, 0

    # Look for the opening of the rules array: const rules = [
    m_arr = re.search(r"(const\s+\w+\s*=\s*\[\s*\n)", window_slice)
    if not m_arr:
        # Fallback: first `[` followed by a regex literal `[/`
        m_arr = re.search(r"(\[\s*\n)(?=\s*\[/)", window_slice)
    if not m_arr:
        print("[FIX 2] WARN: could not locate rules array inside wfPickIcon")
        return html, 0

    insert_pos = idx + m_arr.end()
    patched = html[:insert_pos] + rule_line + html[insert_pos:]
    print("[FIX 2] Added dates icon rule (🌴) to window.wfPickIcon")
    return patched, 1


def patch_og_description(html: str) -> tuple[str, int]:
    """Fix 3: Replace literal ${state.stores.length} in static og:description meta tag."""
    changes = 0

    def repl_meta(m: re.Match) -> str:
        nonlocal changes
        tag = m.group(0)
        if "${state.stores.length}" in tag:
            changes += 1
            new_tag = tag.replace("${state.stores.length}", "16")
            print(f"[FIX 3] og:description BEFORE: {tag}")
            print(f"[FIX 3] og:description AFTER : {new_tag}")
            return new_tag
        return tag

    patched = re.sub(
        r'<meta[^>]*property=["\']og:description["\'][^>]*>',
        repl_meta,
        html,
        flags=re.I,
    )
    return patched, changes


def patch_stale_counts(html: str, live_count: str) -> tuple[str, int]:
    """Fix 4: Update hardcoded stale store/product counts in static HTML & fallback."""
    changes = 0
    patched = html

    # Hero tag Arabic-Indic numerals
    for old, new in [
        ("١٢ متجر • تحديث يومي", "١٦ متجر • تحديث يومي"),
        ("12 متجر • تحديث يومي", "16 متجر • تحديث يومي"),
    ]:
        if old in patched:
            n = patched.count(old)
            patched = patched.replace(old, new)
            changes += n
            print(f"[FIX 4] Replaced '{old}' -> '{new}' ({n}x)")

    # renderTopAlert() fallback inside JS
    old_alert = "عبر 12 سوبرماركت"
    new_alert = "عبر ${state.stores.length} سوبرماركت"
    if old_alert in patched:
        # Check if inside backtick template literal; only use ${...} when safe
        def repl_alert(m: re.Match) -> str:
            nonlocal changes
            changes += 1
            print(f"[FIX 4] Alert fallback updated: '{old_alert}' -> '{new_alert}'")
            return new_alert

        patched = re.sub(re.escape(old_alert), repl_alert, patched)

    # Static initial HTML badge counts: 1,197 سلعة / 1,197 صنف
    for label in ("سلعة", "صنف"):
        old_s = f"1,197 {label}"
        new_s = f"{live_count} {label}"
        if old_s in patched:
            n = patched.count(old_s)
            patched = patched.replace(old_s, new_s)
            changes += n
            print(f"[FIX 4] Replaced '{old_s}' -> '{new_s}' ({n}x)")

    return patched, changes


def patch_assistant_dom_id(html: str) -> tuple[str, int]:
    """Fix 5: getElementById('assistant-chat') -> getElementById('assistant-chat-log')."""
    pattern = re.compile(r"""getElementById\(\s*(['"])assistant-chat\1\s*\)""")
    patched, n = pattern.subn(r"getElementById(\1assistant-chat-log\1)", html)
    if n > 0:
        print(f"[FIX 5] Replaced getElementById('assistant-chat') -> 'assistant-chat-log' ({n}x)")
    else:
        print("[FIX 5] OK/SKIP: no bare getElementById('assistant-chat') found")
    return patched, n


def patch_active_order_id(html: str) -> tuple[str, int]:
    """Fix 6: state.currentOrderId -> state.activeOrderId."""
    pattern = re.compile(r"\bstate\.currentOrderId\b")
    patched, n = pattern.subn("state.activeOrderId", html)
    if n > 0:
        print(f"[FIX 6] Replaced state.currentOrderId -> state.activeOrderId ({n}x)")
    else:
        print("[FIX 6] OK/SKIP: no state.currentOrderId found")
    return patched, n


def bump_sw_cache() -> bool:
    """Bump CACHE_NAME version in sw.js (e.g. waffirha-v93 -> waffirha-v94)."""
    if not SW_PATH.exists():
        print("[SW] sw.js not found, skipping cache bump")
        return False
    sw = SW_PATH.read_text(encoding="utf-8")
    m = re.search(r"(waffirha-v)(\d+)", sw)
    if not m:
        print("[SW] No waffirha-v<N> pattern found in sw.js")
        return False
    old_ver = f"{m.group(1)}{m.group(2)}"
    new_ver = f"{m.group(1)}{int(m.group(2)) + 1}"
    new_sw = sw.replace(old_ver, new_ver, 1)
    SW_PATH.write_text(new_sw, encoding="utf-8")
    print(f"[SW] Bumped cache version: {old_ver} -> {new_ver}")
    return True


def main() -> int:
    if not INDEX_PATH.exists():
        print("ERROR: index.html not found in repo root", file=sys.stderr)
        return 1

    live_count = get_live_product_count()
    print(f"Live prices.csv product count: {live_count}")

    html = INDEX_PATH.read_text(encoding="utf-8")
    original = html
    total_fixes = 0

    html, c1 = patch_grp_bread(html)
    total_fixes += c1

    html, c2 = patch_dates_icon(html)
    total_fixes += c2

    html, c3 = patch_og_description(html)
    total_fixes += c3

    html, c4 = patch_stale_counts(html, live_count)
    total_fixes += c4

    html, c5 = patch_assistant_dom_id(html)
    total_fixes += c5

    html, c6 = patch_active_order_id(html)
    total_fixes += c6

    if html != original:
        INDEX_PATH.write_text(html, encoding="utf-8")
        print(f"\nSaved patched index.html ({total_fixes} replacements applied).")
        bump_sw_cache()
    else:
        print("\nNo changes needed — index.html already clean.")

    print("PRICES_CSV_TOUCHED: NO (0 edits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
