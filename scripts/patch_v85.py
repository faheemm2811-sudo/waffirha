#!/usr/bin/env python3
"""WF_V85.7: Full-Site English Mode Fix (audited line-by-line against live index.html).
1) Fixes EVERY hardcoded Arabic string leaking into English mode across ALL views:
   - Home & Essentials bar/modal/chips/report-pill (live AR <-> EN sync)
   - Catalog search placeholder, Search button, and ALL 8 Arabic category filter chips
   - Cart saved-list placeholder/button and 'الأرخص' badge
   - Family Basket & Budget Basket (full page: Back to Shop, Target Budget, e.g. 15,
     Apply & Save Budget, 10/15/20/30 BHD, Confirm & Order Basket, Clear Budget, Cancel & Back)
   - WhatsApp Paste view (badge, buttons, review mode)
   - Checkout view (headings, dropdowns, governorate & delivery-time selects, placeholders, payment labels)
   - Voice Assistant placeholder
   - Tracking view (timeline steps, status badges, buttons, section headings)
   - Driver Portal summary & Account placeholders
2) Stores original Arabic strings in data-wf-ar-* attributes so toggling EN -> AR restores
   the exact original Arabic text cleanly with zero loss.
3) Preserves ALL v8.5.5 Essentials rules (balanced All tab, zero-sugar/soda & Fonzies blocks,
   cream cheeses & burger cheese slices kept, 12-category audit log) and bumps sw.js -> waffirha-v92.
"""
import csv
import os
import re
import sys

INDEX_PATH = "index.html"
SW_PATH = "sw.js"
PRICES_PATH = "prices.csv"
MARKER_START = "<!-- === WF_V85_START === -->"
MARKER_END = "<!-- === WF_V85_END === -->"

EXCLUDE_PATTERN = (
    r"دوريتوس|شيبس|بطاطس|بسكويت|كوكيز|ويفر|كيك|شوكولاتة|حلوى|سناكس|مقرمشات|فونزيز|بفك"
    r"|زيرو سكر|بدون سكر|بيبسي|سفن أب|سفن اب|كوكا|كولا|سبرايت|فانتا|ميرندا|ماونتن ديو|مشروب غازي|مشروبات غازية"
    r"|ماجي|مرق|مكعبات|نودلز|اندومي|إندومي|كورن فليكس|كرك|3\s*في\s*1|2\s*في\s*1"
    r"|بودرة|بهارات|تتبيلة|مسحوق|خلطة|نكهة|صوص|صلصة|كاتشب|مايونيز"
    r"|قطط|كلاب|مكافآت|طعام حيوان|حيوانات|دريميز|ويسكاس|فريسكيس|بيديغري"
    r"|نقانق|سجق|مرتديلا|هوت دوج|لانشون|بسطرمة|سلامي"
    r"|شامبو|صابون|لوشن|كريم وجه|كريم جسم|كريم يد|كريم شعر|كريم مرطب|كريم للبشرة|كريم أساس"
    r"|زيت شعر|زيت جسم|زيت مساج|زيت أطفال|زيت اطفال|عطر|معطر|مزيل|معجون أسنان|مناديل|فوط|حفاضات|منظف"
    r"|لحم بقري|ناجتس|فيليه مقلي|سمبوسة|سبرينج رول|بيتزا|باي|ساندويتش"
    r"|doritos|lays|cheetos|pringles|chips|crisps|biscuit|wafer|cookie|cake|chocolate|candy|snack|fonzies|puff"
    r"|zero sugar|sugar free|no sugar|pepsi|7up|7 up|coca|cola|sprite|fanta|mirinda|mountain dew|soda|soft drink"
    r"|maggi|knorr|bouillon|stock|cube|noodle|indomie|seasoning|flavor|flavour|spice|powder|mix|sauce|ketchup|mayo"
    r"|3\s*in\s*1|2\s*in\s*1|karak"
    r"|cat food|dog food|pet|treat|dreamies|whiskas|friskies|felix|pedigree|sheba|beef"
    r"|sausage|frank|mortadella|hot\s*dog|luncheon|salami|nugget|pizza|samosa"
    r"|hair oil|body oil|baby oil|massage oil|shampoo|soap|lotion"
    r"|face cream|body cream|hand cream|hair cream|skin cream|day cream|night cream|bb cream|cc cream"
    r"|perfume|deodorant|tissue|wipe|diaper|detergent|bleach"
    r"|rice cake|milk chocolate|cheese puff|cheese ball|tea bag holder|egg tray"
)

GROUPS = [
    ("rice", "أرز", "Rice", r"أرز|ارز|عيش|بسمتي|basmati|\brice\b"),
    ("oil", "زيت", "Oil", r"زيت|sunflower|corn oil|cooking oil|olive oil|زيتون|canola|vegetable oil"),
    ("water", "ماء", "Water", r"مياه|ماء|\bwater\b"),
    ("milk", "حليب", "Milk", r"حليب|\bmilk\b"),
    ("sugar", "سكر", "Sugar", r"سكر|\bsugar\b"),
    ("chicken", "دجاج", "Chicken", r"دجاج|\bchicken\b"),
    ("eggs", "بيض", "Eggs", r"بيض|\beggs?\b"),
    ("tea", "شاي وقهوة", "Tea & Coffee", r"شاي|قهوة|نسكافيه|ليبتون|\btea\b|\bcoffee\b|\bnescafe\b"),
    ("cheese", "جبن", "Cheese", r"جبن|جبنة|\bcheese\b"),
    ("flour", "طحين", "Flour", r"طحين|دقيق|\bflour\b"),
    ("pasta", "معكرونة", "Pasta", r"معكرونة|مكرونة|\bpasta\b|\bspaghetti\b|\bmacaroni\b"),
    ("tuna", "تونة", "Tuna", r"تونة|تونا|\btuna\b"),
]

BURGER_RE = re.compile(r"برجر|\bburger\b", re.I)
CHEESE_RE = re.compile(r"جبن|جبنة|\bcheese\b", re.I)


def audit_prices_csv():
    if not os.path.exists(PRICES_PATH):
        print(f"AUDIT_SKIP: {PRICES_PATH} not found")
        return
    exc_re = re.compile(EXCLUDE_PATTERN, re.I)
    seen = {}
    with open(PRICES_PATH, "r", encoding="utf-8-sig", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            pid = (row.get("id") or row.get("product_id") or "").strip()
            name_ar = (row.get("name_ar") or row.get("name") or "").strip()
            name_en = (row.get("name_en") or "").strip()
            cat = (row.get("category") or "").strip()
            if not pid or pid in seen:
                continue
            seen[pid] = (name_ar, name_en, cat)

    print(f"=== ESSENTIALS AUDIT v8.5.7 ({len(seen)} unique products in {PRICES_PATH}) ===")
    total_blocked = 0
    for gid, ar, en, pat in GROUPS:
        grp_re = re.compile(pat, re.I)
        kept = 0
        blocked = []
        for pid, (nar, nen, cat) in seen.items():
            hay = f"{nar} {nen}"
            if not grp_re.search(hay):
                continue
            is_burger_non_cheese = bool(BURGER_RE.search(hay)) and not bool(CHEESE_RE.search(hay))
            is_tiny_pouch = False
            if gid == "chicken":
                m = re.search(r"(\d+)\s*(?:جم|جرام|غرام|g|gm)\b", hay, re.I)
                if m and int(m.group(1)) <= 120:
                    is_tiny_pouch = True
            if exc_re.search(hay) or is_burger_non_cheese or is_tiny_pouch:
                blocked.append(nar or nen)
            else:
                kept += 1
        total_blocked += len(blocked)
        print(f"[{gid} / {ar}] kept={kept} blocked={len(blocked)}")
    print(f"=== AUDIT DONE: total_blocked_entries={total_blocked} ===")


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
    { id: "oil", ar: "زيت", en: "Oil", re: /زيت|sunflower|corn oil|cooking oil|olive oil|زيتون|canola|vegetable oil/i },
    { id: "water", ar: "ماء", en: "Water", re: /مياه|ماء|\bwater\b/i },
    { id: "milk", ar: "حليب", en: "Milk", re: /حليب|\bmilk\b/i },
    { id: "sugar", ar: "سكر", en: "Sugar", re: /سكر|\bsugar\b/i },
    { id: "chicken", ar: "دجاج", en: "Chicken", re: /دجاج|\bchicken\b/i },
    { id: "eggs", ar: "بيض", en: "Eggs", re: /بيض|\beggs?\b/i },
    { id: "tea", ar: "شاي وقهوة", en: "Tea & Coffee", re: /شاي|قهوة|نسكافيه|ليبتون|\btea\b|\bcoffee\b|\bnescafe\b/i },
    { id: "cheese", ar: "جبن", en: "Cheese", re: /جبن|جبنة|\bcheese\b/i },
    { id: "flour", ar: "طحين", en: "Flour", re: /طحين|دقيق|\bflour\b/i },
    { id: "pasta", ar: "معكرونة", en: "Pasta", re: /معكرونة|مكرونة|\bpasta\b|\bspaghetti\b|\bmacaroni\b/i },
    { id: "tuna", ar: "تونة", en: "Tuna", re: /تونة|تونا|\btuna\b/i }
  ];

  // Comprehensive dictionary audited line-by-line from live index.html
  var AR_TO_EN = {
    // Navigation & shared buttons
    "العودة للمتجر": "Back to Shop",
    "← رجوع للمتجر": "Back to Shop",
    "بحث": "Search",
    "حفظ": "Save",
    "إلغاء": "Cancel",
    "إلغاء ورجوع": "Cancel & Back",
    "✕ إلغاء ورجوع": "✕ Cancel & Back",
    "إغلاق": "Close",
    // All 8 category filter chips
    "خضروات وفواكه": "Fruits & Veg",
    "أساسيات": "Pantry Staples",
    "ألبان وأجبان": "Dairy & Eggs",
    "لحوم ودواجن": "Meat & Poultry",
    "مشروبات": "Beverages",
    "مخبوزات وحلويات": "Bakery",
    "عناية شخصية": "Personal Care",
    "منظفات": "Cleaning",
    // Cart & comparison badges
    "الأرخص": "Cheapest",
    "👑 الأرخص": "👑 Cheapest",
    // Budget page
    "كم ميزانيتك المطلوبة؟ (د.ب)": "Target Budget (BHD)",
    "الميزانية المطلوبة (د.ب)": "Target Budget (BHD)",
    "تطبيق وحفظ الميزانية": "Apply & Save Budget",
    "10 د.ب": "10 BHD",
    "15 د.ب": "15 BHD",
    "20 د.ب": "20 BHD",
    "30 د.ب": "30 BHD",
    "25 د.ب": "25 BHD",
    "40 د.ب": "40 BHD",
    "د.ب 10": "10 BHD",
    "د.ب 15": "15 BHD",
    "د.ب 20": "20 BHD",
    "د.ب 30": "30 BHD",
    "اعتماد وطلب السلة": "Confirm & Order Basket",
    "مسح الميزانية": "Clear Budget",
    // WhatsApp paste page
    "📋 واتساب": "📋 WhatsApp",
    "تنفيذ وإضافة للسلة مباشرة": "Add & Order Now",
    "مراجعة الأصناف المطابقة": "Review Matched Items",
    "تعديل النص": "Edit Text",
    "تنفيذ الطلب مباشرة": "Place Order Now",
    "حفظ في السلة": "Save to Basket",
    // Checkout page
    "تنفيذ الطلب (بدون رسوم بوابة دفع)": "Place Order (No payment gateway fee)",
    "اختر السوبرماركت اللي تبيه (الأرخص مرشّح تلقائياً):": "Choose your supermarket (Cheapest recommended):",
    "طريقة الدفع (مباشرة للمندوب عند الباب — لا تتطلب سجل تجاري):": "Payment Method (Directly to driver at your door):",
    "نقداً عند الاستلام (Cash on Delivery)": "Cash on Delivery",
    "تحويل BenefitPay مباشر للمندوب عند التوصيل": "Direct BenefitPay transfer to driver",
    // Tracking page
    "لا يوجد طلب نشط": "No Active Order",
    "تفاصيل المندوب والدفع": "Driver & Payment Details",
    "توفر المنتجات في الفرع": "Item Availability at Store",
    "تم استلام وإسناد الطلب": "Order Received & Assigned",
    "في السوبرماركت (فحص التوفر)": "Shopping & Checking Stock",
    "في الطريق إليك": "On the Way",
    "تم التوصيل بنجاح": "Delivered",
    "متوفر ✓": "Available ✓",
    "غير متوفر ✕": "Unavailable ✕",
    "قيد التأكيد": "Pending",
    "تأكيد وإرسال للمندوب (واتساب)": "Confirm & Send to Driver (WhatsApp)",
    "تعديل السلة": "Edit Basket",
    "إلغاء الطلب": "Cancel Order",
    "نسخ رابط المندوب": "Copy Driver Link",
    "إرسال رابط الطلب للمندوب (واتساب)": "Send Order Link (WhatsApp)",
    // Driver portal
    "🚗 اشتراك المندوبين": "🚗 Driver Registration",
    "اضغط للفتح ▾": "Tap to open ▾"
  };

  var PLACEHOLDER_AR_TO_EN = {
    "ابحث عن أي منتج...": "Search any product...",
    "...ابحث عن أي منتج": "Search any product...",
    "مثال: 15": "e.g. 15",
    "مثلاً: مقاضي الأسبوع": "e.g. Weekly Groceries",
    "الاسم الكامل": "Full Name",
    "رقم الهاتف / الواتساب في البحرين": "Phone / WhatsApp Number (Bahrain)",
    "المنطقة / المجمع / الطريق / المنزل": "Area / Block / Road / House",
    "اكتب أو اضغط الميكروفون (مثلاً: عيش أبو كاس ودهن عافية)...": "Type or tap mic (e.g. rice, milk, cooking oil)...",
    "مثال: أحمد": "e.g. Ahmed",
    "مجمع / طريق / بيت": "Block / Road / House"
  };

  var OPTION_AR_TO_EN = {
    "المحافظة الجنوبية": "Southern Governorate",
    "محافظة العاصمة": "Capital Governorate",
    "محافظة المحرق": "Muharraq Governorate",
    "المحافظة الشمالية": "Northern Governorate",
    "توصيل فوري (45-60 دقيقة)": "Instant Delivery (45-60 min)",
    "جدولة لاحقاً اليوم": "Schedule Later Today"
  };

  var EXCLUDE_RE = new RegExp("__WF85_EXCLUDE__", "i");
  var BURGER_RE = /برجر|\bburger\b/i;
  var CHEESE_RE = /جبن|جبنة|\bcheese\b/i;

  function isExcludedItem(p, groupId) {
    var hay = ((p.name || "") + " " + (p.nameEn || ""));
    if (EXCLUDE_RE.test(hay)) return true;
    if (BURGER_RE.test(hay) && !CHEESE_RE.test(hay)) return true;
    if (groupId === "chicken" || (groupId === "all" && /دجاج|\bchicken\b/i.test(hay))) {
      var m = hay.match(/(\d+)\s*(?:جم|جرام|غرام|g|gm)\b/i);
      if (m && parseInt(m[1], 10) <= 120) return true;
    }
    return false;
  }

  function isEn() {
    if (typeof state !== "undefined" && state.lang) {
      return state.lang === "en";
    }
    if (document.documentElement.lang === "en") return true;
    if (document.documentElement.dir === "ltr") return true;
    return false;
  }

  function syncHardcodedUiLang() {
    var en = isEn();

    // 1) Input / textarea placeholders
    var inputs = document.querySelectorAll("input[placeholder], textarea[placeholder]");
    for (var i = 0; i < inputs.length; i++) {
      var inp = inputs[i];
      var curPh = (inp.getAttribute("placeholder") || "").trim();
      var savedAr = inp.getAttribute("data-wf-ar-ph");
      if (!savedAr && PLACEHOLDER_AR_TO_EN[curPh]) {
        inp.setAttribute("data-wf-ar-ph", curPh);
        savedAr = curPh;
      }
      if (savedAr) {
        var targetPh = en ? PLACEHOLDER_AR_TO_EN[savedAr] : savedAr;
        if (inp.getAttribute("placeholder") !== targetPh) {
          inp.setAttribute("placeholder", targetPh);
        }
      }
    }

    // 2) Select options (Governorate / Delivery Time / Checkout Store tag)
    var opts = document.querySelectorAll("select option");
    for (var k = 0; k < opts.length; k++) {
      var opt = opts[k];
      var curO = (opt.textContent || "").trim();
      var savedO = opt.getAttribute("data-wf-ar-opt");
      if (!savedO && OPTION_AR_TO_EN[curO]) {
        opt.setAttribute("data-wf-ar-opt", curO);
        savedO = curO;
      }
      if (savedO) {
        var targetO = en ? OPTION_AR_TO_EN[savedO] : savedO;
        if (opt.textContent.trim() !== targetO) {
          opt.textContent = targetO;
        }
      } else if (en && curO.indexOf("(الأرخص · ترشيح)") !== -1) {
        opt.textContent = curO.replace("(الأرخص · ترشيح)", "(Cheapest · Pick)").replace(/د\.ب/g, "BHD");
      }
    }

    // 3) Buttons / labels / spans / headings / summaries / divs with leftover Arabic UI text
    var els = document.querySelectorAll("button, label, span, a, h3, summary, div");
    for (var j = 0; j < els.length; j++) {
      var el = els[j];
      if (el.children && el.children.length > 0) continue;
      if (el.closest && el.closest("#wf85-ess-modal, #wf85-ess-bar")) continue;

      var savedTxt = el.getAttribute("data-wf-ar-txt");
      var raw = (el.textContent || "").trim();
      if (!savedTxt && raw) {
        var matchedKey = null;
        if (AR_TO_EN[raw]) {
          matchedKey = raw;
        } else {
          for (var key in AR_TO_EN) {
            if (!Object.prototype.hasOwnProperty.call(AR_TO_EN, key)) continue;
            if (raw.indexOf(key) !== -1 && raw.length <= key.length + 6) {
              matchedKey = key;
              break;
            }
          }
        }
        if (matchedKey) {
          el.setAttribute("data-wf-ar-txt", raw);
          el.setAttribute("data-wf-ar-key", matchedKey);
          savedTxt = raw;
        }
      }
      if (savedTxt) {
        var mKey = el.getAttribute("data-wf-ar-key");
        var desired = en ? savedTxt.replace(mKey, AR_TO_EN[mKey]) : savedTxt;
        if (el.textContent.trim() !== desired) {
          el.textContent = desired;
        }
      }
    }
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

  function collectBalancedAll(prods) {
    var buckets = [];
    var realGroups = ESS_GROUPS.slice(1);
    for (var g = 0; g < realGroups.length; g++) {
      var grp = realGroups[g];
      var list = [];
      for (var i = 0; i < prods.length; i++) {
        var p = prods[i];
        var hay = (p.name || "") + " " + (p.nameEn || "");
        if (!grp.re.test(hay)) continue;
        if (isExcludedItem(p, grp.id)) continue;
        var best = getCheapestEntry(p);
        if (!best) continue;
        list.push({ p: p, best: best, grpId: grp.id });
      }
      list.sort(function (a, b) { return a.best.price - b.best.price; });
      buckets.push(list);
    }

    var picked = [];
    var used = Object.create(null);
    for (var round = 0; round < 10 && picked.length < 50; round++) {
      for (var b = 0; b < buckets.length && picked.length < 50; b++) {
        var blist = buckets[b];
        var idx = round;
        while (idx < blist.length) {
          var cand = blist[idx];
          var key = String(cand.p.id || cand.p.name || "");
          if (!used[key]) {
            used[key] = true;
            picked.push(cand);
            break;
          }
          idx++;
        }
      }
    }
    return picked;
  }

  function renderEssentialsList() {
    var modal = document.getElementById("wf85-ess-modal");
    if (!modal) return;
    var listEl = modal.querySelector(".wf85-list");
    var en = isEn();
    if (!listEl) return;

    var prods = (typeof state !== "undefined" && Array.isArray(state.products)) ? state.products : [];
    var matches = [];

    if (activeGroup === "all") {
      matches = collectBalancedAll(prods);
    } else {
      var grp = ESS_GROUPS.find(function (g) { return g.id === activeGroup; });
      if (grp && grp.re) {
        for (var i = 0; i < prods.length; i++) {
          var p = prods[i];
          var hay = (p.name || "") + " " + (p.nameEn || "");
          if (!grp.re.test(hay)) continue;
          if (isExcludedItem(p, activeGroup)) continue;
          var best = getCheapestEntry(p);
          if (!best) continue;
          matches.push({ p: p, best: best });
        }
        matches.sort(function (a, b) { return a.best.price - b.best.price; });
        if (matches.length > 50) matches = matches.slice(0, 50);
      }
    }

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

  function syncModalLang() {
    var modal = document.getElementById("wf85-ess-modal");
    if (!modal) return;
    var en = isEn();
    var titleEl = modal.querySelector(".wf85-sheet-title");
    var closeEl = modal.querySelector(".wf85-close-btn");
    if (titleEl) titleEl.textContent = en ? "Daily Essentials (Top 50)" : "الأساسيات اليومية (أهم 50 سلعة)";
    if (closeEl) closeEl.textContent = en ? "Close" : "إغلاق";
    var chips = modal.querySelectorAll(".wf85-chip");
    for (var i = 0; i < chips.length && i < ESS_GROUPS.length; i++) {
      chips[i].textContent = en ? ESS_GROUPS[i].en : ESS_GROUPS[i].ar;
    }
  }

  function ensureModal() {
    var modal = document.getElementById("wf85-ess-modal");
    if (modal) {
      syncModalLang();
      return modal;
    }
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
    syncModalLang();
    renderEssentialsList();
    modal.classList.add("wf85-open");
  }

  function ensureEssentialsBar() {
    var en = isEn();
    var existing = document.getElementById("wf85-ess-bar");
    if (existing) {
      var lbl = existing.querySelector(".wf85-ess-label");
      var btn = existing.querySelector(".wf85-ess-btn");
      var wantLbl = en ? "Everyday Bahrain essentials" : "أهم سلع البيت اليومية في البحرين";
      var wantBtn = en ? "Essentials" : "الأساسيات";
      if (lbl && lbl.textContent !== wantLbl) lbl.textContent = wantLbl;
      if (btn && btn.textContent !== wantBtn) btn.textContent = wantBtn;
      return;
    }
    var anchor = document.querySelector(".wf4-grid, #product-grid, #view-shop .wf4-card");
    var host = null;
    if (anchor) {
      host = anchor.closest ? (anchor.classList && anchor.classList.contains("wf4-card") ? anchor.parentElement : anchor) : null;
    }
    var target = host && host.parentElement ? host.parentElement : document.getElementById("view-shop");
    if (!target) return;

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
    syncModalLang();
    syncHardcodedUiLang();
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
    var htmlObs = new MutationObserver(schedule);
    htmlObs.observe(document.documentElement, { attributes: true, attributeFilter: ["lang", "dir"] });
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
    audit_prices_csv()

    if not os.path.exists(INDEX_PATH):
        print(f"ERROR: {INDEX_PATH} not found.", file=sys.stderr)
        sys.exit(1)

    js_exclude = EXCLUDE_PATTERN.replace("\\", "\\\\").replace('"', '\\"')
    final_snippet = SNIPPET.replace("__WF85_EXCLUDE__", js_exclude).strip()

    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        html = f.read()

    if MARKER_START in html:
        print("UPDATING: WF_V85 block already present — replacing with v8.5.7")
        pattern = re.compile(re.escape(MARKER_START) + r".*?" + re.escape(MARKER_END), re.S)
        new_html = pattern.sub(lambda _: final_snippet, html, count=1)
    else:
        if "</body>" not in html:
            print("ERROR: </body> not found in index.html", file=sys.stderr)
            sys.exit(1)
        new_html = html.replace("</body>", final_snippet + "\n\n</body>", 1)

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        f.write(new_html)
    print(f"PATCHED index.html ({len(html)} -> {len(new_html)} bytes)")

    if os.path.exists(SW_PATH):
        with open(SW_PATH, "r", encoding="utf-8") as f:
            sw = f.read()
        new_sw = re.sub(r"waffirha-v\d+", "waffirha-v92", sw)
        if new_sw != sw:
            with open(SW_PATH, "w", encoding="utf-8") as f:
                f.write(new_sw)
            print("BUMPED sw.js cache name -> waffirha-v92")
        else:
            print("sw.js already at waffirha-v92 (or custom name)")

    print("DONE WF_V85.7")


if __name__ == "__main__":
    main()
