#!/usr/bin/env python3
"""
patch_electronics_audit.py
1. Replaces electronics.html with the audited, cleaned version fixing all 6 verified issues.
2. Smartly adds the missing dates icon (🌴) rule inside index.html's wfPickIcon.
3. Bumps sw.js cache version (e.g. waffirha-v94 -> waffirha-v95).
NEVER modifies prices.csv or electronics.json.
"""

from pathlib import Path
import re
import sys

ROOT = Path(".")
ELECTRONICS_PATH = ROOT / "electronics.html"
INDEX_PATH = ROOT / "index.html"
SW_PATH = ROOT / "sw.js"

CLEAN_ELECTRONICS_HTML = r"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="theme-color" content="#059669" />
  <title>وَفّرها إلكترونيات | مقارنة متاجر البحرين</title>
  <style>
    :root {
      --bg: #f4f7f5;
      --card: #ffffff;
      --ink: #12211a;
      --muted: #5a6f64;
      --line: #e1eae5;
      --mint: #ecfdf5;
      --mint-border: #a7f3d0;
      --brand: #059669;
      --brand-dark: #047857;
      --warn-bg: #fff7ed;
      --warn-ink: #9a3412;
      --warn-border: #fed7aa;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Tahoma, Arial, sans-serif;
      background: var(--bg);
      color: var(--ink);
      line-height: 1.55;
      padding-bottom: 48px;
    }
    header {
      position: sticky;
      top: 0;
      z-index: 20;
      background: rgba(255, 255, 255, 0.94);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--line);
      padding: 12px 14px;
    }
    .hdr-inner {
      max-width: 720px;
      margin: 0 auto;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .brand { display: flex; flex-direction: column; }
    .brand strong { font-size: 17px; color: var(--brand-dark); line-height: 1.2; }
    .brand span { font-size: 11.5px; color: var(--muted); }
    .hdr-actions { display: flex; gap: 8px; align-items: center; }
    .pill-link, .lang-btn {
      text-decoration: none;
      border: 1px solid var(--line);
      background: #fff;
      color: var(--ink);
      border-radius: 999px;
      padding: 7px 12px;
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
    }
    .pill-link {
      background: var(--mint);
      border-color: var(--mint-border);
      color: var(--brand-dark);
    }
    main { max-width: 720px; margin: 0 auto; padding: 16px 14px 0; }
    .hero {
      background: linear-gradient(135deg, #065f46, #059669);
      color: #fff;
      border-radius: 20px;
      padding: 18px 16px;
      margin-bottom: 14px;
      box-shadow: 0 10px 24px rgba(5, 150, 105, 0.16);
    }
    .hero h1 { margin: 0 0 6px; font-size: 20px; line-height: 1.3; }
    .hero p { margin: 0; font-size: 13px; opacity: 0.92; }
    .stats {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 8px;
      margin-bottom: 14px;
    }
    .stat {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 10px 8px;
      text-align: center;
    }
    .stat strong { display: block; font-size: 16px; color: var(--brand-dark); }
    .stat span { font-size: 11.5px; color: var(--muted); }
    .controls { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px; }
    .search {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 11px 14px;
      font-size: 14px;
      background: #fff;
      color: var(--ink);
      outline: none;
    }
    .search:focus { border-color: var(--brand); }
    .chips {
      display: flex;
      gap: 8px;
      overflow-x: auto;
      padding-bottom: 2px;
      scrollbar-width: none;
      -ms-overflow-style: none;
    }
    .chips::-webkit-scrollbar { display: none; }
    .chip {
      border: 1px solid var(--line);
      background: #fff;
      color: var(--muted);
      border-radius: 999px;
      padding: 7px 13px;
      font-size: 12.5px;
      font-weight: 700;
      white-space: nowrap;
      cursor: pointer;
    }
    .chip.active { background: var(--brand); border-color: var(--brand); color: #fff; }
    .list { display: flex; flex-direction: column; gap: 12px; }
    .empty-state {
      background: var(--card);
      border: 1px dashed var(--line);
      border-radius: 16px;
      padding: 28px 16px;
      text-align: center;
      color: var(--muted);
      font-size: 13.5px;
    }
    .retry-btn {
      margin-top: 10px;
      border: 1px solid var(--brand);
      background: var(--mint);
      color: var(--brand-dark);
      border-radius: 999px;
      padding: 7px 16px;
      font-size: 12.5px;
      font-weight: 700;
      cursor: pointer;
    }
    .item {
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 14px;
      box-shadow: 0 4px 16px rgba(18, 33, 26, 0.04);
    }
    .item-head {
      display: flex;
      align-items: center;
      gap: 12px;
      margin-bottom: 12px;
    }
    .thumb {
      width: 82px;
      height: 82px;
      border-radius: 14px;
      border: 1px solid var(--line);
      background: #ffffff;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      flex-shrink: 0;
      padding: 4px;
      font-size: 28px;
    }
    .thumb img { width: 100%; height: 100%; object-fit: contain; }
    .head-info { flex: 1; min-width: 0; }
    .item-top {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
      margin-bottom: 4px;
      flex-wrap: wrap;
    }
    .item-title { font-size: 14.5px; font-weight: 800; margin: 0; line-height: 1.4; }
    .model-tag { display: inline-block; direction: ltr; unicode-bidi: isolate; font-weight: 700; color: #334155; font-size: 12px; }
    .badge {
      background: var(--mint);
      color: var(--brand-dark);
      border: 1px solid var(--mint-border);
      border-radius: 999px;
      padding: 3px 9px;
      font-size: 11px;
      font-weight: 800;
      white-space: nowrap;
    }
    .specs { font-size: 12px; color: var(--muted); margin: 0; }
    .compare { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
    .store-box {
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 10px;
      background: #fafcfb;
      display: flex;
      flex-direction: column;
      gap: 3px;
    }
    .store-box.win { background: var(--mint); border-color: var(--mint-border); }
    .store-name {
      font-size: 11.5px;
      font-weight: 700;
      color: var(--muted);
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 4px;
    }
    .store-box.win .store-name { color: var(--brand-dark); }
    .price { font-size: 16.5px; font-weight: 900; color: var(--ink); }
    .store-box.win .price { color: var(--brand-dark); }
    .was { font-size: 11px; color: #94a3b8; text-decoration: line-through; }
    .ref-tag {
      display: inline-block;
      align-self: flex-start;
      margin-top: 2px;
      background: var(--warn-bg);
      color: var(--warn-ink);
      border: 1px solid var(--warn-border);
      border-radius: 6px;
      padding: 2px 6px;
      font-size: 10.2px;
      font-weight: 700;
      line-height: 1.3;
    }
    .go { margin-top: 4px; font-size: 11.5px; font-weight: 700; color: var(--brand-dark); text-decoration: none; }
    .go-muted { margin-top: 4px; font-size: 11px; color: var(--muted); }
    .note {
      margin-top: 18px;
      background: var(--warn-bg);
      color: var(--warn-ink);
      border: 1px solid var(--warn-border);
      border-radius: 14px;
      padding: 12px 14px;
      font-size: 12px;
    }
  </style>
</head>
<body>
  <header>
    <div class="hdr-inner">
      <div class="brand">
        <strong id="brandTitle">وَفّرها · إلكترونيات</strong>
        <span id="brandSub">لولو × إكسترا × بن هندي × أنصار غاليري × شرف دي جي</span>
      </div>
      <div class="hdr-actions">
        <a class="pill-link" href="./" id="backLink">🛒 البقالة</a>
        <button class="lang-btn" id="langBtn" type="button">EN</button>
      </div>
    </div>
  </header>

  <main>
    <section class="hero">
      <h1 id="heroTitle">مقارنة أسعار الإلكترونيات في البحرين ⚡</h1>
      <p id="heroSub">جارٍ تحميل أحدث الأسعار من متاجر البحرين...</p>
    </section>

    <section class="stats">
      <div class="stat">
        <strong id="statCount">—</strong>
        <span id="statCountLbl">جهاز متطابق</span>
      </div>
      <div class="stat">
        <strong id="statMax">—</strong>
        <span id="statMaxLbl">أعلى فرق سعر</span>
      </div>
      <div class="stat">
        <strong id="statStores">—</strong>
        <span id="statStoresLbl">متاجر بالبحرين</span>
      </div>
    </section>

    <section class="controls">
      <input class="search" id="searchInput" type="search" placeholder="ابحث باسم الجهاز أو الماركة (iPhone, Samsung, HP...)" />
      <div class="chips">
        <button class="chip active" data-filter="all" type="button" id="chipAll">الكل</button>
        <button class="chip" data-filter="phone" type="button" id="chipPhone">📱 جوالات</button>
        <button class="chip" data-filter="laptop" type="button" id="chipLaptop">💻 لابتوبات</button>
        <button class="chip" data-filter="audio" type="button" id="chipAudio">🎧 سماعات</button>
        <button class="chip" data-filter="tablet" type="button" id="chipTablet">📲 أجهزة لوحية</button>
        <button class="chip" data-filter="big" type="button" id="chipBig">فرق 50+ د.ب</button>
        <button class="chip" data-filter="apple" type="button">Apple</button>
        <button class="chip" data-filter="samsung" type="button">Samsung</button>
        <button class="chip" data-filter="hp" type="button">HP</button>
        <button class="chip" data-filter="lenovo" type="button">Lenovo</button>
        <button class="chip" data-filter="asus" type="button">Asus</button>
      </div>
    </section>

    <section class="list" id="cardsList"></section>

    <div class="note" id="noteBox">
      ملاحظة أمانة: أسعار لولو وإكسترا وبن هندي سامسونج وأنصار غاليري تُحدَّث يومياً مباشرة من صفحة المنتج عند توفرها، أما شرف دي جي فيُحدَّث مرجعياً عبر بحث جوجل. اضغط رابط المتجر للتأكد من السعر النهائي والتوفر قبل الشراء.
    </div>
  </main>

  <script>
    const STORE_META = {
      lulu: { ar: 'لولو البحرين', en: 'LuLu Bahrain' },
      extra: { ar: 'إكسترا البحرين', en: 'eXtra Bahrain' },
      binhindi: { ar: 'بن هندي (سامسونج)', en: 'Bin Hindi Samsung' },
      ansar: { ar: 'أنصار غاليري', en: 'Ansar Gallery' },
      sharaf: { ar: 'شرف دي جي', en: 'Sharaf DG' }
    };
    const STORE_ORDER = ['lulu', 'extra', 'binhindi', 'ansar', 'sharaf'];

    let ITEMS = [];
    let updatedAt = '';
    let loadError = false;
    let isLoading = true;
    let lang = (function () {
      try {
        const saved = localStorage.getItem('wf_lang') || localStorage.getItem('waffirha_lang');
        return saved === 'en' ? 'en' : 'ar';
      } catch (_) {
        return 'ar';
      }
    })();
    let filter = 'all';

    function escHtml(v) {
      return String(v == null ? '' : v)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function safeUrl(u) {
      const s = String(u || '').trim();
      return /^https?:\/\//i.test(s) ? s : '';
    }

    function fmt(n) {
      return Number(n).toFixed(3) + (lang === 'ar' ? ' د.ب' : ' BHD');
    }

    function getOffers(it) {
      const out = [];
      for (const key of STORE_ORDER) {
        const slot = it[key];
        if (slot && Number(slot.price) > 0) {
          out.push({
            key,
            price: Number(slot.price),
            was: slot.was ? Number(slot.was) : null,
            url: safeUrl(slot.url)
          });
        }
      }
      out.sort((a, b) => a.price - b.price);
      return out;
    }

    function calcStats(it) {
      const offers = getOffers(it);
      if (offers.length === 0) return { offers, min: 0, max: 0, diff: 0 };
      const min = offers[0].price;
      const max = offers[offers.length - 1].price;
      return { offers, min, max, diff: Math.max(0, max - min) };
    }

    function activeStoreCount() {
      const set = new Set();
      ITEMS.forEach(it => getOffers(it).forEach(o => set.add(o.key)));
      return set.size;
    }

    function maxSavings() {
      if (!ITEMS.length) return 0;
      return Math.max(...ITEMS.map(it => calcStats(it).diff));
    }

    function render() {
      const isAr = lang === 'ar';
      const top = maxSavings();
      const topShort = top.toFixed(1);
      const topFloor = Math.floor(top);
      const storesCount = activeStoreCount();

      document.documentElement.lang = lang;
      document.documentElement.dir = isAr ? 'rtl' : 'ltr';
      document.title = isAr
        ? 'وَفّرها إلكترونيات | مقارنة متاجر البحرين'
        : 'Waffirha Electronics | Bahrain Price Comparison';
      document.getElementById('langBtn').textContent = isAr ? 'EN' : 'عربي';
      document.getElementById('brandTitle').textContent = isAr ? 'وَفّرها · إلكترونيات' : 'Waffirha · Electronics';
      document.getElementById('brandSub').textContent = isAr
        ? 'لولو × إكسترا × بن هندي × أنصار غاليري × شرف دي جي'
        : 'LuLu × eXtra × Bin Hindi × Ansar Gallery × Sharaf DG';
      document.getElementById('backLink').textContent = isAr ? '🛒 البقالة' : '🛒 Groceries';

      if (ITEMS.length > 0) {
        document.getElementById('heroTitle').textContent = isAr
          ? `وفّر حتى ${topFloor} ديناراً في الجهاز الواحد ⚡`
          : `Save up to ${topFloor} BHD on the exact same device ⚡`;
        document.getElementById('heroSub').textContent = isAr
          ? `مقارنة مباشرة بين متاجر البحرين (لولو، إكسترا، بن هندي، أنصار غاليري، شرف دي جي)${updatedAt ? ` — آخر تحديث: ${updatedAt}.` : '.'}`
          : `Side-by-side comparison across Bahrain stores (LuLu, eXtra, Bin Hindi, Ansar Gallery, Sharaf DG)${updatedAt ? ` — updated ${updatedAt}.` : '.'}`;
      } else {
        document.getElementById('heroTitle').textContent = isAr
          ? 'مقارنة أسعار الإلكترونيات في البحرين ⚡'
          : 'Bahrain Electronics Price Comparison ⚡';
        document.getElementById('heroSub').textContent = isLoading
          ? (isAr ? 'جارٍ تحميل أحدث الأسعار من متاجر البحرين...' : 'Loading latest prices from Bahrain stores...')
          : (isAr ? 'تعذّر تحميل بيانات الأسعار حالياً.' : 'Unable to load price data right now.');
      }

      document.getElementById('statCountLbl').textContent = isAr ? 'جهاز متطابق' : 'Matched devices';
      document.getElementById('statMax').textContent = ITEMS.length
        ? (isAr ? `${topShort} د.ب` : `${topShort} BHD`)
        : '—';
      document.getElementById('statMaxLbl').textContent = isAr ? 'أعلى فرق سعر' : 'Top savings';
      document.getElementById('statStores').textContent = ITEMS.length ? storesCount : '0';
      document.getElementById('statStoresLbl').textContent = isAr ? 'متاجر بالبحرين' : 'Bahrain stores';
      document.getElementById('chipAll').textContent = isAr ? 'الكل' : 'All';
      document.getElementById('chipPhone').textContent = isAr ? '📱 جوالات' : '📱 Phones';
      document.getElementById('chipLaptop').textContent = isAr ? '💻 لابتوبات' : '💻 Laptops';
      document.getElementById('chipAudio').textContent = isAr ? '🎧 سماعات' : '🎧 Audio';
      document.getElementById('chipTablet').textContent = isAr ? '📲 أجهزة لوحية' : '📲 Tablets';
      document.getElementById('chipBig').textContent = isAr ? 'فرق 50+ د.ب' : 'Save 50+ BHD';
      document.getElementById('searchInput').placeholder = isAr
        ? 'ابحث باسم الجهاز أو الماركة (iPhone, Samsung, HP...)'
        : 'Search by device or brand (iPhone, Samsung, HP...)';
      document.getElementById('noteBox').textContent = isAr
        ? `ملاحظة أمانة: أسعار لولو وإكسترا وبن هندي سامسونج وأنصار غاليري تُحدَّث يومياً مباشرة من صفحة المنتج عند توفرها، أما شرف دي جي فيُحدَّث مرجعياً عبر بحث جوجل${updatedAt ? ` (آخر تحديث: ${updatedAt})` : ''}. اضغط رابط المتجر للتأكد من السعر النهائي والتوفر قبل الشراء.`
        : `Transparency note: LuLu, eXtra, Bin Hindi Samsung, and Ansar Gallery prices refresh daily from each product page when available. Sharaf DG prices are Google-indexed references${updatedAt ? ` (updated ${updatedAt})` : ''}. Tap any store link to verify final price and stock before buying.`;

      const listEl = document.getElementById('cardsList');

      if (loadError) {
        document.getElementById('statCount').textContent = '0';
        listEl.innerHTML = `
          <div class="empty-state">
            <div>${isAr ? 'تعذّر تحميل قائمة الأجهزة حالياً. تحقّق من الاتصال بالإنترنت وحاول مرة أخرى.' : 'Could not load devices right now. Please check your connection and try again.'}</div>
            <button class="retry-btn" id="retryLoadBtn" type="button">${isAr ? 'إعادة المحاولة' : 'Retry'}</button>
          </div>
        `;
        const btn = document.getElementById('retryLoadBtn');
        if (btn) btn.addEventListener('click', loadLive);
        return;
      }

      if (isLoading && ITEMS.length === 0) {
        document.getElementById('statCount').textContent = '—';
        listEl.innerHTML = `<div class="empty-state">${isAr ? 'جارٍ تحميل الأجهزة...' : 'Loading devices...'}</div>`;
        return;
      }

      const q = (document.getElementById('searchInput').value || '').trim().toLowerCase();
      const filtered = ITEMS
        .map(it => ({ ...it, stats: calcStats(it) }))
        .filter(it => {
          if (filter === 'phone' && it.cat !== 'phone') return false;
          if (filter === 'laptop' && it.cat !== 'laptop') return false;
          if (filter === 'audio' && it.cat !== 'audio') return false;
          if (filter === 'tablet' && it.cat !== 'tablet') return false;
          if (filter === 'big' && it.stats.diff < 50) return false;
          if (['apple', 'samsung', 'hp', 'lenovo', 'asus'].includes(filter) && it.brand !== filter) return false;
          const hay = [it.titleAr, it.titleEn, it.model, it.specs].map(x => String(x || '')).join(' ').toLowerCase();
          if (q && !hay.includes(q)) return false;
          return true;
        })
        .sort((a, b) => b.stats.diff - a.stats.diff);

      document.getElementById('statCount').textContent = filtered.length;

      if (filtered.length === 0) {
        listEl.innerHTML = `<div class="empty-state">${isAr ? 'لا توجد أجهزة مطابقة لبحثك أو الفلتر المختار.' : 'No devices match your search or selected filter.'}</div>`;
        return;
      }

      listEl.innerHTML = filtered.map(it => {
        const safeModel = escHtml(it.model || '');
        const safeTitle = isAr ? escHtml(it.titleAr || it.titleEn || '') : escHtml(it.titleEn || it.titleAr || '');
        const title = safeModel ? `${safeTitle} <span class="model-tag">(${safeModel})</span>` : safeTitle;
        const diff = it.stats.diff;
        const badgeText = diff < 0.5
          ? (isAr ? 'نفس السعر تقريباً' : 'Nearly same')
          : (isAr ? `وفر ${fmt(diff)}` : `Save ${fmt(diff)}`);
        const minPrice = it.stats.min;
        const boxesHtml = it.stats.offers.map(o => {
          const isWin = Math.abs(o.price - minPrice) < 0.005;
          const label = STORE_META[o.key] ? STORE_META[o.key][isAr ? 'ar' : 'en'] : escHtml(o.key);
          const refBadge = o.key === 'sharaf'
            ? `<span class="ref-tag">${isAr ? 'مرجعي من جوجل — تأكد بالمتجر' : 'Google ref — verify in store'}</span>`
            : '';
          const linkHtml = o.url
            ? `<a class="go" href="${escHtml(o.url)}" target="_blank" rel="noopener noreferrer">${isAr ? 'عرض في المتجر ↗' : 'View store ↗'}</a>`
            : `<span class="go-muted">${isAr ? 'الرابط غير متوفر حالياً' : 'Link unavailable'}</span>`;
          return `
            <div class="store-box ${isWin ? 'win' : ''}">
              <div class="store-name">
                <span>${label}</span>
                ${isWin ? `<span>${isAr ? 'الأرخص ✓' : 'Cheapest ✓'}</span>` : ''}
              </div>
              <div class="price">${fmt(o.price)}</div>
              ${o.was && o.was > o.price ? `<div class="was">${fmt(o.was)}</div>` : ''}
              ${refBadge}
              ${linkHtml}
            </div>
          `;
        }).join('');

        const fallbackEmoji = escHtml(it.fallback || '📦');
        const imgSrc = safeUrl(it.img);
        const imgHtml = imgSrc
          ? `<img src="${escHtml(imgSrc)}" alt="${escHtml(it.titleEn || it.titleAr || '')}" loading="lazy" referrerpolicy="no-referrer" data-fallback="${fallbackEmoji}" onerror="this.parentElement.textContent=this.dataset.fallback||'📦'" />`
          : fallbackEmoji;

        return `
          <article class="item">
            <div class="item-head">
              <div class="thumb">${imgHtml}</div>
              <div class="head-info">
                <div class="item-top">
                  <h2 class="item-title">${title}</h2>
                  <span class="badge">${badgeText}</span>
                </div>
                <p class="specs" dir="ltr" style="text-align:${isAr ? 'right' : 'left'}">${escHtml(it.specs || '')}</p>
              </div>
            </div>
            <div class="compare">${boxesHtml}</div>
          </article>
        `;
      }).join('');
    }

    async function loadLive() {
      isLoading = true;
      loadError = false;
      render();
      try {
        const res = await fetch(`./electronics.json?t=${Date.now()}`, { cache: 'no-store' });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = await res.json();
        if (!data || !Array.isArray(data.items)) throw new Error('Invalid JSON');
        ITEMS = data.items;
        updatedAt = data.updatedAt || '';
        loadError = false;
      } catch (_) {
        loadError = true;
      } finally {
        isLoading = false;
        render();
      }
    }

    document.getElementById('langBtn').addEventListener('click', () => {
      lang = lang === 'ar' ? 'en' : 'ar';
      try {
        localStorage.setItem('wf_lang', lang);
        localStorage.setItem('waffirha_lang', lang);
      } catch (_) {}
      render();
    });
    document.getElementById('searchInput').addEventListener('input', render);
    document.querySelectorAll('.chip').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.chip').forEach(c => c.classList.remove('active'));
        btn.classList.add('active');
        filter = btn.dataset.filter;
        render();
      });
    });

    loadLive();
  </script>
</body>
</html>
"""


def patch_dates_icon_in_index() -> bool:
    if not INDEX_PATH.exists():
        print("[INDEX] index.html not found, skipping dates icon patch")
        return False

    html = INDEX_PATH.read_text(encoding="utf-8")
    idx = html.find("wfPickIcon")
    if idx == -1:
        print("[INDEX] wfPickIcon not found")
        return False

    window = html[idx : idx + 6000]
    if "تمور" in window or "medjool" in window.lower():
        print("[INDEX] OK: dates icon rule already present in wfPickIcon")
        return False

    rule_array_line = "      [/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i, '🌴', '#FEF3C7'],\n"
    rule_if_line = "    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test(t)) return { e: '🌴', bg: '#FEF3C7' };\n"

    # Pattern A: first regex-tuple entry inside wfPickIcon: [/.../i, '...', '...']
    m_tuple = re.search(r"([ \t]*\[/[^\n]+/i,\s*['\"][^\n]*?\],?\s*\n)", window)
    if m_tuple:
        pos = idx + m_tuple.start()
        patched = html[:pos] + rule_array_line + html[pos:]
        INDEX_PATH.write_text(patched, encoding="utf-8")
        print("[INDEX] Added dates icon rule (🌴) before first regex tuple in wfPickIcon")
        return True

    # Pattern B: if (/.../.test(VAR)) return { e: '...', bg: '...' } or return [...]
    m_if = re.search(
        r"([ \t]*if\s*\(\s*/[^\n]+/i\.test\((\w+)\)\s*\)\s*return\s*[^\n]+\n)",
        window,
    )
    if m_if:
        var_name = m_if.group(2)
        orig_line = m_if.group(1)
        if "return [" in orig_line:
            new_rule = f"    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test({var_name})) return ['🌴', '#FEF3C7'];\n"
        elif "e:" in orig_line:
            new_rule = rule_if_line.replace("(t)", f"({var_name})")
        elif "emoji:" in orig_line:
            new_rule = f"    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test({var_name})) return {{ emoji: '🌴', bg: '#FEF3C7' }};\n"
        else:
            new_rule = f"    if (/تمر|تمور|رطب|خلاص|مجدول|dates?|khalas|medjool/i.test({var_name})) return '🌴';\n"
        pos = idx + m_if.start()
        patched = html[:pos] + new_rule + html[pos:]
        INDEX_PATH.write_text(patched, encoding="utf-8")
        print(f"[INDEX] Added dates icon rule (🌴) using var `{var_name}` in wfPickIcon")
        return True

    # Diagnostic snippet if still unmatched
    preview = "\n".join(window.splitlines()[:12])
    print("[INDEX] WARN: Could not auto-match wfPickIcon format. First 12 lines:")
    print(preview)
    return False


def bump_sw_cache() -> bool:
    if not SW_PATH.exists():
        print("[SW] sw.js not found, skipping")
        return False
    sw = SW_PATH.read_text(encoding="utf-8")
    m = re.search(r"(waffirha-v)(\d+)", sw)
    if not m:
        print("[SW] No waffirha-v<N> pattern found")
        return False
    old_ver = f"{m.group(1)}{m.group(2)}"
    new_ver = f"{m.group(1)}{int(m.group(2)) + 1}"
    SW_PATH.write_text(sw.replace(old_ver, new_ver, 1), encoding="utf-8")
    print(f"[SW] Bumped cache version: {old_ver} -> {new_ver}")
    return True


def main() -> int:
    changed = False

    # 1. Update electronics.html
    old_elec = ELECTRONICS_PATH.read_text(encoding="utf-8") if ELECTRONICS_PATH.exists() else ""
    if old_elec != CLEAN_ELECTRONICS_HTML:
        ELECTRONICS_PATH.write_text(CLEAN_ELECTRONICS_HTML, encoding="utf-8")
        print("[ELECTRONICS] Updated electronics.html (all 6 audit fixes applied)")
        changed = True
    else:
        print("[ELECTRONICS] Already up to date")

    # 2. Try fixing dates icon (🌴) in index.html
    if patch_dates_icon_in_index():
        changed = True

    # 3. Bump sw.js cache
    if changed:
        bump_sw_cache()

    print("PRICES_CSV_TOUCHED: NO (0 edits)")
    print("ELECTRONICS_JSON_TOUCHED: NO (0 edits)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
