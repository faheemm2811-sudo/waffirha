#!/usr/bin/env python3
"""Safely inject WF_V85 (Daily Essentials modal + Report Different Price mailto button)
into index.html and bump sw.js cache version -> waffirha-v86.
v8.5.2 fixes:
  1) Use lambda replacement in re.sub so JS regex escapes (\s, \b, \n) are preserved verbatim.
  2) flex-shrink:0 on modal header & filter chips bar so chips never clip.
  3) Exclude snacks/bouillon/seasonings so Essentials shows true household staples only.
Idempotent and zero-risk to base64 assets.
"""
import os
import re
import sys

INDEX_PATH = "index.html"
SW_PATH = "sw.js"
MARKER_START = "<!-- === WF_V85_START === -->"
MARKER_END = "<!-- === WF_V85_END === -->"

SNIPPET = r"""
<!-- === WF_V85_START === -->
<style id="waffirha-v85-css">
  .wf85-report-pill {
    display: inline-flex !important;
    align-items: center !important;
    gap: 3px !important;
    font-size: 10px !important;
    font-weight: 700 !important;
    line-height: 1.25 !important;
    padding: 2px 7px !important;
    border-radius: 999px !important;
    background: #FFF7ED !important;
    color: #C2410C !important;
    border: 1px solid #FED7AA !important;
    text-decoration: none !important;
    white-space: nowrap !important;
    cursor: pointer !important;
  }
  html.waffirha-dark .wf85-report-pill {
    background: rgba(249, 115, 22, 0.18) !important;
    color: #FDBA74 !important;
    border-color: rgba(251, 146, 60, 0.35) !important;
  }
  .wf85-ess-bar {
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 8px !important;
    margin: 8px 0 6px !important;
    padding: 8px 12px !important;
    border-radius: 14px !important;
    background: linear-gradient(135deg, #F5F3FF 0%, #EEF2FF 100%) !important;
    border: 1px solid #DDD6FE !important;
  }
  html.waffirha-dark .wf85-ess-bar {
    background: rgba(109, 40, 217, 0.18) !important;
    border-color: rgba(167, 139, 250, 0.35) !important;
  }
  .wf85-ess-btn {
    border: none !important;
    border-radius: 999px !important;
    padding: 7px 14px !important;
    font-size: 12px !important;
    font-weight: 800 !important;
    background: #6D28D9 !important;
    color: #FFFFFF !important;
    cursor: pointer !important;
    white-space: nowrap !important;
  }
  .wf85-ess-label {
    font-size: 12px !important;
    font-weight: 700 !important;
    color: #4C1D95 !important;
    line-height: 1.35 !important;
  }
  html.waffirha-dark .wf85-ess-label {
    color: #DDD6FE !important;
  }
  #wf85-ess-modal {
    position: fixed !important;
    inset: 0 !important;
    z-index: 9990 !important;
    background: rgba(15, 23, 42, 0.55) !important;
    display: none !important;
    align-items: flex-end !important;
    justify-content: center !important;
  }
  #wf85-ess-modal.wf85-open {
    display: flex !important;
  }
  .wf85-sheet {
    width: 100% !important;
    max-width: 560px !important;
    height: 86vh !important;
    max-height: 86vh !important;
    background: #FFFFFF !important;
    color: #0F172A !important;
    border-radius: 22px 22px 0 0 !important;
    display: flex !important;
    flex-direction: column !important;
    overflow: hidden !important;
    box-shadow: 0 -10px 30px rgba(15, 23, 42, 0.25) !important;
  }
  html.waffirha-dark .wf85-sheet {
    background: #0F172A !important;
    color: #F8FAFC !important;
  }
  .wf85-sheet-head {
    flex: 0 0 auto !important;
    flex-shrink: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    padding: 14px 16px !important;
    background: #6D28D9 !important;
    color: #FFFFFF !important;
  }
  .wf85-sheet-title {
    font-size: 15px !important;
    font-weight: 800 !important;
    margin: 0 !important;
  }
  .wf85-close-btn {
    border: none !important;
    background: rgba(255, 255, 255, 0.2) !important;
    color: #FFFFFF !important;
    border-radius: 999px !important;
    padding: 5px 12px !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    cursor: pointer !important;
  }
  .wf85-chips {
    flex: 0 0 auto !important;
    flex-shrink: 0 !important;
    display: flex !important;
    align-items: center !important;
    gap: 6px !important;
    min-height: 48px !important;
    overflow-x: auto !important;
    overflow-y: hidden !important;
    padding: 9px 14px !important;
    border-bottom: 1px solid #E2E8F0 !important;
    background: #FFFFFF !important;
    -webkit-overflow-scrolling: touch !important;
  }
  html.waffirha-dark .wf85-chips {
    background: #0F172A !important;
    border-color: #334155 !important;
  }
  .wf85-chip {
    flex: 0 0 auto !important;
    flex-shrink: 0 !important;
    border: 1px solid #CBD5E1 !important;
    background: #FFFFFF !important;
    color: #334155 !important;
    border-radius: 999px !important;
    padding: 6px 12px !important;
    font-size: 12px !important;
    font-weight: 700 !important;
    line-height: 1.2 !important;
    white-space: nowrap !important;
    cursor: pointer !important;
  }
  html.waffirha-dark .wf85-chip {
    background: #1E293B !important;
    border-color: #475569 !important;
    color: #E2E8F0 !important;
  }
  .wf85-chip.active {
    background: #6D28D9 !important;
    border-color: #6D28D9 !important;
    color: #FFFFFF !important;
  }
  .wf85-list {
    flex: 1 1 auto !important;
    min-height: 0 !important;
    padding: 12px 14px 28px !important;
    overflow-y: auto !important;
    display: flex !important;
    flex-direction: column !important;
    gap: 8px !important;
  }
  .wf85-row {
    flex-shrink: 0 !important;
    display: flex !important;
    align-items: center !important;
    justify-content: space-between !important;
    gap: 10px !important;
    padding: 10px 12px !important;
    border-radius: 14px !important;
    border: 1px solid #E2E8F0 !important;
    background: #F8FAFC !important;
  }
  html.waffirha-dark .wf85-row {
    background: #1E293B !important;
    border-color: #334155 !important;
  }
  .wf85-row-info {
    min-width: 0 !important;
    flex: 1 !important;
  }
  .wf85-row-name {
    font-size: 12.5px !important;
    font-weight: 800 !important;
    line-height: 1.35 !important;
  }
  .wf85-row-sub {
    margin-top: 3px !important;
    font-size: 11px !important;
    color: #475569 !important;
    display: flex !important;
    flex-wrap: wrap !important;
    gap: 6px !important;
    align-items: center !important;
  }
  html.waffirha-dark .wf85-row-sub {
    color: #CBD5E1 !important;
  }
  .wf85-row-price {
    font-size: 13px !important;
    font-weight: 900 !important;
    color: #047857 !important;
    font-variant-numeric: tabular-nums !important;
    white-space: nowrap !important;
  }
  html.waffirha-dark .wf85-row-price {
    color: #6EE7B7 !important;
  }
</style>
<script id="waffirha-v85-js">
(function () {
  var EMAIL = "wwaffirha@gmail.com";
  var rafId = 0;
  var activeGroup = "all";

  var ESS_GROUPS = [
    { id: "all", ar: "الكل", en: "All", re: null },
    { id: "rice", ar: "أرز", en: "Rice", re: /أرز|ارز|عيش|بسمتي|basmati|\brice\b/i },
    { id: "oil", ar: "زيت", en: "Oil", re: /زيت|sunflower|corn oil|cooking oil|olive oil|زيتون/i },
    { id: "water", ar: "ماء", en: "Water", re: /مياه|ماء|\bwater\b/i },
    { id: "milk", ar: "حليب", en: "Milk", re: /حليب|\bmilk\b/i },
    { id: "sugar", ar: "سكر", en: "Sugar", re: /سكر|\bsugar\b/i },
    { id: "chicken", ar: "دجاج", en: "Chicken", re: /دجاج|\bchicken\b/i },
    { id: "eggs", ar: "بيض", en: "Eggs", re: /بيض|\beggs?\b/i },
    { id: "tea", ar: "شاي وقهوة", en: "Tea & Coffee", re: /شاي|قهوة|نسكافيه|ليبتون|\btea\b|\bcoffee\b|\bnescafe\b/i },
    { id: "cheese", ar: "جبن", en: "Cheese", re: /جبن|جبنة|\bcheese\b/i },
    { id: "flour", ar: "طحين", en: "Flour", re: /طحين|دقيق|\bflour\b/i },
    { id: "pasta", ar: "معكرونة", en: "Pasta", re: /معكرونة|مكرونة|\bpasta\b|\bspaghetti\b/i },
    { id: "tuna", ar: "تونة", en: "Tuna", re: /تونة|تونا|\btuna\b/i }
  ];

  // Exclude snacks, crisps, biscuits, bouillon cubes, instant noodles & flavored sachets
  var EXCLUDE_RE = /دوريتوس|شيبس|بطاطس مقلي|بسكويت|كوكيز|ويفر|كيك|شوكولاتة|حلوى|ماجي|مرق|مكعبات|نودلز|اندومي|إندومي|كورن فليكس|كرك|3\s*في\s*1|doritos|lays|cheetos|pringles|chips|crisps|biscuit|wafer|cookie|cake|chocolate|candy|maggi|knorr|bouillon|stock|cube|noodle|indomie|seasoning|flavor|flavour|3\s*in\s*1|2\s*in\s*1|karak|cat food|dog food|pet|شامبو|صابون|لوشن|كريم|زيت شعر|hair oil|shampoo|soap|lotion/i;

  var ANY_ESS_RE = new RegExp(
    ESS_GROUPS.slice(1).map(function (g) { return g.re.source; }).join("|"),
    "i"
  );

  function isEn() {
    return (typeof state !== "undefined" && state.lang === "en") || document.documentElement.lang === "en";
  }

  function buildMailto(prodName, storeName, priceText) {
    var en = isEn();
    var subj = en
      ? "Price correction report - Waffirha"
      : "بلاغ سعر مختلف — وفّرها";
    var body = en
      ? ("Product: " + prodName + "\nStore: " + (storeName || "-") + "\nPrice shown in app: " + (priceText || "-") + "\nActual shelf price (BHD): \n\n(You can attach a shelf or receipt photo before sending)")
      : ("المنتج: " + prodName + "\nالمتجر: " + (storeName || "-") + "\nالسعر المعروض في التطبيق: " + (priceText || "-") + "\nالسعر الفعلي على الرف (د.ب): \n\n(تقدر ترفق صورة الرف أو الفاتورة قبل الإرسال)");
    return "mailto:" + EMAIL + "?subject=" + encodeURIComponent(subj) + "&body=" + encodeURIComponent(body);
  }

  function cleanStoreText(card, priceEl) {
    if (!priceEl || !priceEl.parentElement) return "";
    var txt = (priceEl.parentElement.textContent || "").replace(priceEl.textContent || "", "");
    return txt.replace(/\s+/g, " ").trim();
  }

  function annotateCards() {
    var en = isEn();
    var cards = document.querySelectorAll(".wf4-card");
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var nameEl = card.querySelector(".wf4-name");
      var priceEl = card.querySelector(".wf4-price");
      var metaEl = card.querySelector(".wf4-meta");
      if (!nameEl || !priceEl || !metaEl) continue;

      var existing = metaEl.querySelector(".wf85-report-pill");
      var label = en ? "Report price" : "السعر مختلف؟ أبلغنا";
      if (existing) {
        if (existing.textContent !== label) existing.textContent = label;
        continue;
      }

      var prodName = (nameEl.textContent || "").replace(/\s+/g, " ").trim();
      var priceTxt = (priceEl.textContent || "").replace(/\s+/g, " ").trim();
      var storeTxt = cleanStoreText(card, priceEl);

      var a = document.createElement("a");
      a.className = "wf85-report-pill";
      a.href = buildMailto(prodName, storeTxt, priceTxt);
      a.textContent = label;
      a.addEventListener("click", function (ev) { ev.stopPropagation(); });
      metaEl.appendChild(a);
    }
  }

  function getStoreNameById(sid) {
    if (typeof state === "undefined" || !Array.isArray(state.stores)) return sid || "";
    var s = state.stores.find(function (x) { return x.id === sid; });
    if (!s) return sid || "";
    return isEn() ? (s.nameEn || s.name) : (s.name || s.nameEn);
  }

  function getCheapestEntry(prod) {
    var bestPrice = Infinity;
    var bestStore = "";
    var prices = prod && prod.prices ? prod.prices : {};
    for (var sid in prices) {
      if (!Object.prototype.hasOwnProperty.call(prices, sid)) continue;
      var val = Number(prices[sid]);
      if (isFinite(val) && val > 0 && val < bestPrice) {
        bestPrice = val;
        bestStore = sid;
      }
    }
    if (!isFinite(bestPrice)) return null;
    return { price: bestPrice, storeId: bestStore, storeName: getStoreNameById(bestStore) };
  }

  function renderEssentialsList() {
    var modal = document.getElementById("wf85-ess-modal");
    if (!modal) return;
    var listEl = modal.querySelector(".wf85-list");
    var en = isEn();
    if (!listEl) return;

    var prods = (typeof state !== "undefined" && Array.isArray(state.products)) ? state.products : [];
    var grp = ESS_GROUPS.find(function (g) { return g.id === activeGroup; }) || ESS_GROUPS[0];
    var rx = grp.re || ANY_ESS_RE;

    var matches = [];
    for (var i = 0; i < prods.length; i++) {
      var p = prods[i];
      var hay = (p.name || "") + " " + (p.nameEn || "");
      if (EXCLUDE_RE.test(hay)) continue;
      if (!rx.test(hay)) continue;
      var best = getCheapestEntry(p);
      if (!best) continue;
      matches.push({ p: p, best: best });
    }
    matches.sort(function (a, b) { return a.best.price - b.best.price; });
    if (matches.length > 50) matches = matches.slice(0, 50);

    if (!matches.length) {
      listEl.innerHTML = '<div style="text-align:center;padding:24px;font-size:13px;opacity:0.7;">' +
        (en ? "No matching items loaded yet." : "لا توجد منتجات مطابقة حالياً.") +
        "</div>";
      return;
    }

    var html = "";
    for (var j = 0; j < matches.length; j++) {
      var m = matches[j];
      var name = en ? (m.p.nameEn || m.p.name) : (m.p.name || m.p.nameEn);
      var priceStr = m.best.price.toFixed(3) + (en ? " BHD" : " د.ب");
      var href = buildMailto(name, m.best.storeName, priceStr);
      html += '<div class="wf85-row">' +
        '<div class="wf85-row-info">' +
          '<div class="wf85-row-name">' + name.replace(/</g, "&lt;") + '</div>' +
          '<div class="wf85-row-sub">' +
            '<span>' + (m.best.storeName || "").replace(/</g, "&lt;") + '</span>' +
            '<a class="wf85-report-pill" href="' + href + '">' + (en ? "Report price" : "السعر مختلف؟ أبلغنا") + '</a>' +
          '</div>' +
        '</div>' +
        '<div class="wf85-row-price">' + priceStr + '</div>' +
      '</div>';
    }
    listEl.innerHTML = html;
  }

  function ensureModal() {
    var modal = document.getElementById("wf85-ess-modal");
    if (modal) return modal;
    var en = isEn();
    modal = document.createElement("div");
    modal.id = "wf85-ess-modal";
    modal.innerHTML =
      '<div class="wf85-sheet" role="dialog" aria-modal="true">' +
        '<div class="wf85-sheet-head">' +
          '<h3 class="wf85-sheet-title">' + (en ? "Daily Essentials (Top 50)" : "الأساسيات اليومية (أهم 50 سلعة)") + '</h3>' +
          '<button type="button" class="wf85-close-btn">' + (en ? "Close" : "إغلاق") + '</button>' +
        '</div>' +
        '<div class="wf85-chips"></div>' +
        '<div class="wf85-list"></div>' +
      '</div>';

    modal.addEventListener("click", function (ev) {
      if (ev.target === modal) modal.classList.remove("wf85-open");
    });
    modal.querySelector(".wf85-close-btn").addEventListener("click", function () {
      modal.classList.remove("wf85-open");
    });

    var chipsEl = modal.querySelector(".wf85-chips");
    for (var i = 0; i < ESS_GROUPS.length; i++) {
      (function (grp) {
        var btn = document.createElement("button");
        btn.type = "button";
        btn.className = "wf85-chip" + (grp.id === activeGroup ? " active" : "");
        btn.textContent = en ? grp.en : grp.ar;
        btn.addEventListener("click", function () {
          activeGroup = grp.id;
          var all = chipsEl.querySelectorAll(".wf85-chip");
          for (var k = 0; k < all.length; k++) all[k].classList.remove("active");
          btn.classList.add("active");
          renderEssentialsList();
        });
        chipsEl.appendChild(btn);
      })(ESS_GROUPS[i]);
    }

    document.body.appendChild(modal);
    return modal;
  }

  function openEssentials() {
    var modal = ensureModal();
    renderEssentialsList();
    modal.classList.add("wf85-open");
  }

  function ensureEssentialsBar() {
    var existing = document.getElementById("wf85-ess-bar");
    if (existing) return;
    var anchor = document.querySelector(".wf4-grid, #product-grid, #view-shop .wf4-card");
    var host = null;
    if (anchor) {
      host = anchor.closest ? (anchor.classList && anchor.classList.contains("wf4-card") ? anchor.parentElement : anchor) : null;
    }
    var target = host && host.parentElement ? host.parentElement : document.getElementById("view-shop");
    if (!target) return;

    var en = isEn();
    var bar = document.createElement("div");
    bar.id = "wf85-ess-bar";
    bar.className = "wf85-ess-bar";
    bar.innerHTML =
      '<div class="wf85-ess-label">' +
        (en ? "Everyday Bahrain essentials" : "أهم سلع البيت اليومية في البحرين") +
      '</div>' +
      '<button type="button" class="wf85-ess-btn">' +
        (en ? "Essentials" : "الأساسيات") +
      '</button>';
    bar.querySelector(".wf85-ess-btn").addEventListener("click", openEssentials);

    if (host && host.parentElement === target) {
      target.insertBefore(bar, host);
    } else {
      target.insertBefore(bar, target.firstChild);
    }
  }

  function runAll() {
    ensureEssentialsBar();
    annotateCards();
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
      document.addEventListener("DOMContentLoaded", function () {
        obs.observe(document.body, { childList: true, subtree: true });
      });
    }
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", runAll);
  } else {
    runAll();
  }
})();
</script>
<!-- === WF_V85_END === -->
"""


def main():
    if not os.path.exists(INDEX_PATH):
        print(f"ERROR: {INDEX_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    if MARKER_START in html:
        print("UPDATING: WF_V85 block already present — replacing with v8.5.2")
        pattern = re.compile(re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END), re.S)
        new_html = pattern.sub(lambda _: SNIPPET.strip(), html, count=1)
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
        new_sw = re.sub(r"waffirha-v\d+", "waffirha-v86", sw)
        if new_sw != sw:
            with open(SW_PATH, "w", encoding="utf-8") as f:
                f.write(new_sw)
            print("BUMPED sw.js cache name -> waffirha-v86")
        else:
            print("sw.js already at waffirha-v86 (or custom name)")

    print("DONE WF_V85.2")


if __name__ == "__main__":
    main()
