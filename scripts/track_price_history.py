#!/usr/bin/env python3
"""WF_V86: 30-Day Real Price History Tracker (كاشف السعر الحقيقي).
1) Reads prices.csv and records today's cheapest price per product into price_history.json
   (using Bahrain time UTC+3, keeping the last 30 distinct recorded days).
   Zero fabricated or guessed prices — starts honestly from Day 1.
2) Idempotently injects WF_V86 badge JS/CSS into index.html using lambda re.sub
   (safe against regex escape bugs) to display real badges once >= 2 days are recorded.
3) Bumps sw.js cache name -> waffirha-v89 when index.html changes.
"""
import csv
import datetime
import json
import os
import re
import sys

PRICES_PATH = "prices.csv"
HISTORY_PATH = "price_history.json"
INDEX_PATH = "index.html"
SW_PATH = "sw.js"
MAX_DAYS = 30

MARKER_START = "<!-- === WF_V86_START === -->"
MARKER_END = "<!-- === WF_V86_END === -->"


def bahrain_today():
    tz_bh = datetime.timezone(datetime.timedelta(hours=3))
    return datetime.datetime.now(tz_bh).strftime("%Y-%m-%d")


def load_history():
    if not os.path.exists(HISTORY_PATH):
        return {"updated": "", "days_tracked": 0, "items": {}}
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or "items" not in data:
            return {"updated": "", "days_tracked": 0, "items": {}}
        if not isinstance(data["items"], dict):
            data["items"] = {}
        return data
    except Exception as exc:
        print(f"WARN: could not read {HISTORY_PATH} ({exc}); starting fresh")
        return {"updated": "", "days_tracked": 0, "items": {}}


def parse_cheapest_prices():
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
    return cheapest, name_map


def update_history(today):
    hist = load_history()
    cheapest, name_map = parse_cheapest_prices()
    items = hist["items"]

    updated_count = 0
    for pid, price in cheapest.items():
        entry = items.get(pid)
        if not isinstance(entry, dict):
            entry = {}
            items[pid] = entry
        entry[today] = price
        updated_count += 1

    # Prune every item to keep only the last MAX_DAYS dates globally
    all_dates = sorted({d for entry in items.values() if isinstance(entry, dict) for d in entry.keys()})
    keep_dates = set(all_dates[-MAX_DAYS:])
    for pid in list(items.keys()):
        entry = items[pid]
        if not isinstance(entry, dict):
            del items[pid]
            continue
        pruned = {d: v for d, v in entry.items() if d in keep_dates}
        if pruned:
            items[pid] = pruned
        else:
            del items[pid]

    days_tracked = len(keep_dates)
    hist["updated"] = today
    hist["days_tracked"] = days_tracked
    hist["items"] = items

    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))

    multi_day = sum(1 for entry in items.values() if len(entry) >= 2)
    print(f"HISTORY UPDATED: date={today} products={updated_count} days_tracked={days_tracked} multi_day_items={multi_day}")
    print(f"HISTORY FILE: {HISTORY_PATH} ({os.path.getsize(HISTORY_PATH)} bytes)")
    return days_tracked


SNIPPET = r"""
<!-- === WF_V86_START === -->
<style id="waffirha-v86-css">
  .wf86-badge {
    display: inline-flex !important;
    align-items: center !important;
    gap: 3px !important;
    font-size: 10px !important;
    font-weight: 800 !important;
    line-height: 1.25 !important;
    padding: 2px 7px !important;
    border-radius: 999px !important;
    white-space: nowrap !important;
    font-variant-numeric: tabular-nums !important;
  }
  .wf86-low {
    background: #ECFDF5 !important;
    color: #047857 !important;
    border: 1px solid #A7F3D0 !important;
  }
  .wf86-high {
    background: #FEF2F2 !important;
    color: #B91C1C !important;
    border: 1px solid #FECACA !important;
  }
  .wf86-stable {
    background: #F1F5F9 !important;
    color: #475569 !important;
    border: 1px solid #CBD5E1 !important;
  }
  html.waffirha-dark .wf86-low {
    background: rgba(16, 185, 129, 0.18) !important;
    color: #6EE7B7 !important;
    border-color: rgba(16, 185, 129, 0.35) !important;
  }
  html.waffirha-dark .wf86-high {
    background: rgba(239, 68, 68, 0.18) !important;
    color: #FCA5A5 !important;
    border-color: rgba(239, 68, 68, 0.35) !important;
  }
  html.waffirha-dark .wf86-stable {
    background: rgba(148, 163, 184, 0.18) !important;
    color: #CBD5E1 !important;
    border-color: rgba(148, 163, 184, 0.3) !important;
  }
</style>
<script id="waffirha-v86-js">
(function () {
  var histData = null;
  var nameToId = null;
  var rafId = 0;

  function normName(s) {
    return (s || "").replace(/\s+/g, " ").trim().toLowerCase();
  }

  function isEn() {
    return (typeof state !== "undefined" && state.lang === "en") || document.documentElement.lang === "en";
  }

  function buildNameMap() {
    if (nameToId) return nameToId;
    if (typeof state === "undefined" || !Array.isArray(state.products)) return null;
    var map = Object.create(null);
    for (var i = 0; i < state.products.length; i++) {
      var p = state.products[i];
      if (!p || !p.id) continue;
      if (p.name) map[normName(p.name)] = String(p.id);
      if (p.nameEn) map[normName(p.nameEn)] = String(p.id);
    }
    nameToId = map;
    return map;
  }

  function getVerdict(pid) {
    if (!histData || !histData.items) return null;
    var entry = histData.items[pid];
    if (!entry || typeof entry !== "object") return null;
    var dates = Object.keys(entry).sort();
    if (dates.length < 2) return null;

    var vals = [];
    for (var i = 0; i < dates.length; i++) {
      var v = Number(entry[dates[i]]);
      if (isFinite(v) && v > 0) vals.push(v);
    }
    if (vals.length < 2) return null;

    var latest = vals[vals.length - 1];
    var minV = vals[0];
    var maxV = vals[0];
    var sum = 0;
    for (var j = 0; j < vals.length; j++) {
      if (vals[j] < minV) minV = vals[j];
      if (vals[j] > maxV) maxV = vals[j];
      sum += vals[j];
    }
    var avg = sum / vals.length;
    var en = isEn();
    var days = vals.length;

    if (maxV - minV < 0.001) {
      return {
        cls: "wf86-stable",
        text: en ? ("Stable (" + days + "d)") : ("ثابت منذ " + days + " يوم")
      };
    }
    if (latest <= minV + 0.001) {
      return {
        cls: "wf86-low",
        text: en ? ("Lowest in " + days + "d ✓") : ("أقل سعر خلال " + days + " يوم ✓")
      };
    }
    if (latest >= avg * 1.03) {
      return {
        cls: "wf86-high",
        text: en ? "Above usual" : "أعلى من المعتاد"
      };
    }
    return {
      cls: "wf86-stable",
      text: en ? ("Usual (" + days + "d)") : ("السعر معتاد (" + days + " يوم)")
    };
  }

  function annotate() {
    if (!histData || !histData.items || (histData.days_tracked || 0) < 2) return;
    var map = buildNameMap();
    if (!map) return;

    var cards = document.querySelectorAll(".wf4-card");
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var nameEl = card.querySelector(".wf4-name");
      var metaEl = card.querySelector(".wf4-meta");
      if (!nameEl || !metaEl) continue;

      var pid = map[normName(nameEl.textContent)];
      if (!pid) continue;
      var verdict = getVerdict(pid);
      if (!verdict) continue;

      var existing = metaEl.querySelector(".wf86-badge");
      if (existing) {
        if (existing.textContent !== verdict.text) existing.textContent = verdict.text;
        continue;
      }
      var span = document.createElement("span");
      span.className = "wf86-badge " + verdict.cls;
      span.textContent = verdict.text;
      metaEl.insertBefore(span, metaEl.firstChild);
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
    var todayKey = new Date().toISOString().slice(0, 10);
    fetch("price_history.json?d=" + todayKey)
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (d && d.items) {
          histData = d;
          annotate();
        }
      })
      .catch(function () {});
  }

  if (window.MutationObserver) {
    var obs = new MutationObserver(schedule);
    if (document.body) {
      obs.observe(document.body, { childList: true, subtree: true });
    } else {
      document.addEventListener("DOMContentLoaded", function () {
        obs.observe(document.body, { childList: true, subtree: true });
      });
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", load);
  } else {
    load();
  }
})();
</script>
<!-- === WF_V86_END === -->
"""


def patch_index():
    if not os.path.exists(INDEX_PATH):
        print(f"ERROR: {INDEX_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    final_snippet = SNIPPET.strip()
    if MARKER_START in html:
        print("UPDATING: WF_V86 block already present")
        pattern = re.compile(re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END), re.S)
        new_html = pattern.sub(lambda _: final_snippet, html, count=1)
    else:
        if "</body>" not in html:
            print("ERROR: </body> not found in index.html", file=sys.stderr)
            sys.exit(1)
        new_html = html.replace("</body>", final_snippet + "\n\n</body>", 1)

    if new_html != html:
        with open(INDEX_PATH, "w", encoding="utf-8") as f:
            f.write(new_html)
        print(f"PATCHED index.html ({len(html)} -> {len(new_html)} bytes)")
        bump_sw()
    else:
        print("index.html already up to date with WF_V86")


def bump_sw():
    if not os.path.exists(SW_PATH):
        return
    with open(SW_PATH, "r", encoding="utf-8") as f:
        sw = f.read()
    new_sw = re.sub(r"(waffirha-v)(\d+)", lambda m: m.group(1) + str(int(m.group(2)) + 1), sw, count=1)
    if new_sw != sw:
        with open(SW_PATH, "w", encoding="utf-8") as f:
            f.write(new_sw)
        print("BUMPED sw.js cache name by +1")


def main():
    today = bahrain_today()
    update_history(today)
    patch_index()
    print("DONE WF_V86")


if __name__ == "__main__":
    main()
