#!/usr/bin/env python3
"""
patch_verified_banner_v891.py
Small targeted honesty & MSA grammar fix for Waffirha's Daily Verified Deals view:
1. "المرصودة اليوم" -> "المؤكدة خلال آخر 7 أيام" (matches actual FRESH_DAYS=7 behavior)
2. "سعر مؤكد في <N> متاجر" -> "سعر مؤكد في <N> متجراً" (pure MSA grammar)
3. Dynamically bumps sw.js cache version by +1 (e.g. waffirha-v98 -> waffirha-v99)
"""
from pathlib import Path
import re
import sys

TARGETS = ["index.html", "verified.html", "offers.html", "deals.html"]

def patch_text(text: str):
    changes = []

    # 1) Banner wording: "المرصودة اليوم" -> "المؤكدة خلال آخر 7 أيام"
    # Keep scoped to the verified bulletin sentence when possible.
    banner_pat = re.compile(
        r"(تعرض هذه النشرة فقط الأسعار الحقيقية\s+)المرصودة اليوم(\s+من المتاجر الإلكترونية)"
    )
    new_text, n = banner_pat.subn(r"\1المؤكدة خلال آخر 7 أيام\2", text)
    if n:
        changes.append(f"banner_7days_scoped={n}")
        text = new_text
    elif "المرصودة اليوم" in text:
        new_text, n2 = re.subn(r"المرصودة اليوم", "المؤكدة خلال آخر 7 أيام", text)
        if n2:
            changes.append(f"banner_7days_fallback={n2}")
            text = new_text

    # 2) Grammar fix: "سعر مؤكد في <num or template or concat> متاجر" -> "... متجراً"
    patterns = [
        # Template literal or static number: سعر مؤكد في ${x} متاجر / سعر مؤكد في 13 متاجر
        (
            re.compile(r"(سعر(?:اً)?\s+مؤكد(?:اً)?\s+في\s+(?:\$\{[^}]+\}|\d+)\s*)متاجر"),
            r"\1متجراً",
            "grammar_tpl_or_num",
        ),
        # JS string concat: 'سعر مؤكد في ' + x + ' متاجر'
        (
            re.compile(r"(سعر(?:اً)?\s+مؤكد(?:اً)?\s+في\s*['\"]\s*\+\s*[^+;]+?\+\s*['\"]\s*)متاجر"),
            r"\1متجراً",
            "grammar_js_concat",
        ),
        # Generic template literal right before متاجر inside verified subtitle line
        (
            re.compile(r"(في\s+\$\{[^}]*(?:store|Store|متجر|count|Count)[^}]*\}\s*)متاجر"),
            r"\1متجراً",
            "grammar_store_tpl",
        ),
        # Python/HTML static span: في </span><b>13</b> متاجر
        (
            re.compile(r"(سعر(?:اً)?\s+مؤكد(?:اً)?\s+في\s+(?:<[^>]+>\s*)*\d+(?:\s*</[^>]+>)*\s*)متاجر"),
            r"\1متجراً",
            "grammar_html_num",
        ),
    ]
    for pat, repl, label in patterns:
        new_text, cnt = pat.subn(repl, text)
        if cnt:
            changes.append(f"{label}={cnt}")
            text = new_text

    # 3) Catch any leftover "متاجر" right after "في ${...}" inside lines containing "تحديث"
    lines = text.splitlines(keepends=True)
    line_fixes = 0
    for i, line in enumerate(lines):
        if ("تحديث" in line or "سعر مؤكد" in line) and "متاجر" in line:
            updated = re.sub(r"(\d+|\$\{[^}]+\}|['\"]\s*\+\s*[^+]+\+\s*['\"])(\s*)متاجر", r"\1\2متجراً", line)
            if updated != line:
                lines[i] = updated
                line_fixes += 1
    if line_fixes:
        changes.append(f"grammar_line_fallback={line_fixes}")
        text = "".join(lines)

    return text, changes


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
    updated = re.sub(r"waffirha-v\d+", f"waffirha-v{new_v}", content)
    sw.write_text(updated, encoding="utf-8")
    print(f"SW_BUMP: waffirha-v{old_v} -> waffirha-v{new_v}")
    return True


def main():
    total_changes = 0
    for name in TARGETS:
        p = Path(name)
        if not p.exists():
            continue
        orig = p.read_text(encoding="utf-8")
        new_text, changes = patch_text(orig)
        if changes and new_text != orig:
            p.write_text(new_text, encoding="utf-8")
            print(f"PATCHED {name}: {', '.join(changes)}")
            total_changes += len(changes)
        else:
            print(f"CHECKED {name}: no changes needed")

    if total_changes > 0:
        bump_sw()
        print(f"RESULT: OK ({total_changes} change groups applied)")
    else:
        print("RESULT: NO_MATCH (check manually — nothing modified)")
        # Help debug in Actions logs by printing matching lines if any
        for name in TARGETS:
            p = Path(name)
            if not p.exists():
                continue
            for idx, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
                if "المرصودة" in line or "سعر مؤكد" in line or "النشرة اليومية" in line:
                    print(f"  {name}:{idx}: {line.strip()[:220]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
