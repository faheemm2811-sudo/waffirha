(function initWaffirhaMagV36() {
  function isEn() {
    return (typeof state !== 'undefined' && state.lang === 'en') || document.documentElement.lang === 'en';
  }
  function fmt(v) {
    return (typeof formatPrice === 'function') ? formatPrice(v) : (Number(v).toFixed(3) + (isEn() ? ' BHD' : ' د.ب'));
  }
  function storeName(key) {
    if (typeof STORES !== 'undefined' && Array.isArray(STORES)) {
      const f = STORES.find(s => s.id === key || s.key === key);
      if (f) return isEn() ? (f.nameEn || f.name) : f.name;
    }
    if (typeof state !== 'undefined' && Array.isArray(state.stores)) {
      const f = state.stores.find(s => s.id === key || s.key === key);
      if (f) return isEn() ? (f.nameEn || f.name) : f.name;
    }
    const map = {
      nesto: ['نستو هايبرماركت', 'Nesto'],
      lulu: ['لولو هايبرماركت', 'LuLu'],
      alhelli: ['سوبرماركت الحلي', 'Al Helli'],
      helli: ['سوبرماركت الحلي', 'Al Helli'],
      ramez: ['رامز هايبرماركت', 'Ramez'],
      carrefour: ['كارفور', 'Carrefour'],
      jazeera: ['الجزيرة', 'Al Jazeera'],
      aljazeera: ['الجزيرة', 'Al Jazeera'],
      family: ['أسواق الأسرة', 'Family Mart'],
      megamart: ['ميجامارت', 'Megamart'],
      midway: ['ميدوي', 'Midway'],
      alawafi: ['أسواق العوافي', 'Al Awafi'],
      jawad: ['جواد', 'Jawad'],
      ansar: ['أنصار جاليري', 'Ansar Gallery'],
      bahrainpride: ['بحرين برايد', 'Bahrain Pride']
    };
    const k = String(key || '').toLowerCase();
    if (map[k]) return isEn() ? map[k][1] : map[k][0];
    return key;
  }

  function buildDealsByStore() {
    if (typeof state === 'undefined' || !Array.isArray(state.products)) return { total: 0, stores: [] };
    const byStore = {};
    let total = 0;
    for (const p of state.products) {
      if (!p || !p.prices) continue;
      const entries = Object.entries(p.prices).map(([k, v]) => [k, Number(v)]).filter(([, v]) => v > 0);
      if (entries.length < 2) continue;
      entries.sort((a, b) => a[1] - b[1]);
      const [minKey, minP] = entries[0];
      const maxP = entries[entries.length - 1][1];
      if (maxP <= minP) continue;
      const pct = Math.round(((maxP - minP) / maxP) * 100);
      if (pct < 12) continue;
      total++;
      if (!byStore[minKey]) byStore[minKey] = [];
      byStore[minKey].push({ p, minP, maxP, pct });
    }
    const stores = Object.entries(byStore)
      .map(([key, items]) => {
        items.sort((a, b) => b.pct - a.pct);
        return { key, name: storeName(key), items: items.slice(0, 12), count: items.length };
      })
      .sort((a, b) => b.count - a.count)
      .slice(0, 10);
    return { total, stores };
  }

  window.wfMagAdd = function (pid, btn) {
    if (typeof state === 'undefined') return;
    if (!state.cart) state.cart = {};
    state.cart[pid] = (state.cart[pid] || 0) + 1;
    if (typeof saveState === 'function') saveState();
    if (typeof renderProducts === 'function') renderProducts();
    if (typeof renderCart === 'function') renderCart();
    if (btn) {
      btn.classList.add('in-cart');
      btn.textContent = (isEn() ? '✓ Added (' : '✓ أُضيف (') + state.cart[pid] + ')';
    }
    if (typeof showToast === 'function') {
      showToast(isEn() ? 'Added to basket ✓' : 'تمت الإضافة للسلة ✓');
    }
  };

  window.wfMagJump = function (idx) {
    const track = document.getElementById('wf-mag-track');
    if (!track) return;
    const page = track.children[idx];
    if (page) page.scrollIntoView({ behavior: 'smooth', inline: 'start', block: 'nearest' });
    document.querySelectorAll('.wf-mag-tab').forEach((t, i) => t.classList.toggle('active', i === idx));
  };

  window.wfMagOpen = function () {
    let ov = document.getElementById('wf-mag-overlay');
    if (!ov) {
      ov = document.createElement('div');
      ov.id = 'wf-mag-overlay';
      document.body.appendChild(ov);
    }
    const en = isEn();
    const data = buildDealsByStore();
    const today = new Date().toLocaleDateString(en ? 'en-GB' : 'ar-BH', { day: 'numeric', month: 'long', year: 'numeric' });

    const tabsHtml = [
      `<button type="button" class="wf-mag-tab active" onclick="wfMagJump(0)">${en ? 'Cover' : 'الغلاف'}</button>`,
      ...data.stores.map((s, i) => `<button type="button" class="wf-mag-tab" onclick="wfMagJump(${i + 1})">${s.name} (${s.count})</button>`)
    ].join('');

    const coverHtml = `
      <div class="wf-mag-page">
        <div class="wf-mag-cover">
          <div style="font-size:12px;font-weight:800;opacity:0.9;margin-bottom:8px;">${en ? 'WAFFIRHA WEEKLY FLYER' : 'مجلة وَفّرها الأسبوعية'} · ${today}</div>
          <div style="font-family:'Cairo',sans-serif;font-size:28px;font-weight:900;line-height:1.25;">${en ? 'Top Bahrain Deals' : 'أقوى عروض البحرين'}</div>
          <div style="font-size:14px;margin-top:10px;opacity:0.95;">${en ? `${data.total} verified discounts across ${data.stores.length} stores` : `${data.total} عرضاً وتخفيضاً مؤكداً في ${data.stores.length} متاجر`}</div>
          <div style="margin-top:18px;font-size:12px;font-weight:800;background:rgba(255,255,255,0.2);display:inline-block;padding:7px 14px;border-radius:9999px;">${en ? 'Swipe or pick a store below →' : 'اسحب لتصفّح الصفحات أو اختار متجر تحت ←'}</div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          ${data.stores.map((s, i) => `
            <button type="button" onclick="wfMagJump(${i + 1})" style="background:var(--wf-surface,#fff);color:var(--wf-text,#0F172A);border:1px solid rgba(15,23,42,0.1);border-radius:16px;padding:14px 10px;text-align:center;cursor:pointer;box-shadow:0 3px 10px rgba(15,23,42,0.05);">
              <div style="font-weight:900;font-size:14px;">${s.name}</div>
              <div style="color:#059669;font-size:12px;font-weight:800;margin-top:4px;">${s.count} ${en ? 'deals' : 'عرض'}</div>
            </button>
          `).join('')}
        </div>
      </div>`;

    const pagesHtml = data.stores.map((s, i) => `
      <div class="wf-mag-page">
        <div class="wf-mag-store-hdr">
          <div>
            <div style="font-family:'Cairo',sans-serif;font-size:19px;font-weight:900;">${s.name}</div>
            <div style="font-size:11.5px;opacity:0.9;">${en ? `Page ${i + 1} of ${data.stores.length}` : `صفحة ${i + 1} من ${data.stores.length}`} · ${s.count} ${en ? 'deals' : 'عرض'}</div>
          </div>
          <div style="font-size:22px;">🏷️</div>
        </div>
        ${s.items.map(({ p, minP, maxP, pct }) => {
          const qty = (state.cart && state.cart[p.id]) || 0;
          const label = qty > 0 ? (en ? `✓ (${qty})` : `✓ (${qty})`) : (en ? '+ Add' : '+ أضف');
          return `
            <div class="wf-mag-card">
              <div style="min-width:0;flex:1;">
                <span class="wf-mag-badge">${en ? `${pct}% OFF` : `أرخص ${pct}%`}</span>
                <div style="font-weight:800;font-size:13.5px;line-height:1.35;">${en ? (p.nameEn || p.name) : p.name}</div>
                <div style="margin-top:5px;display:flex;align-items:center;gap:8px;">
                  <strong style="color:#5B21B6;font-size:14.5px;">${fmt(minP)}</strong>
                  <span style="color:#94A3B8;font-size:12px;text-decoration:line-through;">${fmt(maxP)}</span>
                </div>
              </div>
              <button type="button" class="wf-mag-add ${qty > 0 ? 'in-cart' : ''}" onclick="wfMagAdd('${p.id}', this)">${label}</button>
            </div>`;
        }).join('')}
      </div>`).join('');

    ov.innerHTML = `
      <div id="wf-mag-topbar">
        <div style="font-family:'Cairo',sans-serif;font-weight:900;font-size:16px;">📖 ${en ? 'Offers Magazine' : 'مجلة العروض الأسبوعية'}</div>
        <button type="button" id="wf-mag-close" onclick="wfMagClose()">✕ ${en ? 'Close' : 'إغلاق'}</button>
      </div>
      <div id="wf-mag-tabs">${tabsHtml}</div>
      <div id="wf-mag-track">${coverHtml}${pagesHtml}</div>`;

    const track = document.getElementById('wf-mag-track');
    track.addEventListener('scroll', () => {
      const idx = Math.round(Math.abs(track.scrollLeft) / track.clientWidth);
      document.querySelectorAll('.wf-mag-tab').forEach((t, i) => t.classList.toggle('active', i === idx));
    }, { passive: true });

    ov.classList.add('open');
    document.body.style.overflow = 'hidden';
  };

  window.wfMagClose = function () {
    const ov = document.getElementById('wf-mag-overlay');
    if (ov) ov.classList.remove('open');
    document.body.style.overflow = '';
  };

  function injectMagBanner() {
    if (document.getElementById('wf-mag-banner')) return;
    const anchor = document.getElementById('wf-savings-strip') || document.getElementById('hero-card');
    if (!anchor) return;
    const en = isEn();
    const btn = document.createElement('button');
    btn.id = 'wf-mag-banner';
    btn.type = 'button';
    btn.onclick = window.wfMagOpen;
    const total = buildDealsByStore().total;
    btn.innerHTML = `
      <div style="min-width:0;flex:1;">
        <div class="wf-mag-title">📖 ${en ? 'Weekly Offers Magazine' : 'مجلة عروض الأسبوع'}</div>
        <div class="wf-mag-sub">${en ? 'Swipe verified deals & add to basket' : 'تصفّح العروض المؤكدة ✓ وأضف لسلتك'}</div>
      </div>
      <span class="wf-mag-cta">${en ? 'Open →' : 'افتح ←'}</span>`;
    anchor.insertAdjacentElement('afterend', btn);
  }

  injectMagBanner();
  setTimeout(injectMagBanner, 800);
})();

(function () {
    function syncMagBannerLang() {
      const btn = document.getElementById('wf-mag-banner');
      if (!btn) return;
      const en = (typeof state !== 'undefined' && state.lang === 'en') || document.documentElement.lang === 'en';
      const title = btn.querySelector('.wf-mag-title');
      const sub = btn.querySelector('.wf-mag-sub');
      const cta = btn.querySelector('.wf-mag-cta');
      if (title) title.textContent = en ? '📖 Weekly Offers Magazine' : '📖 مجلة عروض الأسبوع';
      if (cta) cta.textContent = en ? 'Open →' : 'افتح ←';
      if (sub) {
        const num = (sub.textContent.match(/\d+/) || [''])[0];
        sub.textContent = num
          ? (en ? `${num} verified deals ✓ · Swipe & add` : `${num} عرض مؤكد ✓ · اسحب وأضف لسلتك`)
          : (en ? 'Swipe store deals & add to basket' : 'تصفّح عروض المتاجر وأضف لسلتك');
      }
    }

    const langBtn = document.getElementById('wf-lang-visible-btn');
    if (langBtn) {
      langBtn.addEventListener('click', () => setTimeout(syncMagBannerLang, 120));
    }

    if (typeof window.wfMagOpen === 'function') {
      const _origMagOpen = window.wfMagOpen;
      window.wfMagOpen = function () {
        _origMagOpen.apply(this, arguments);
        setTimeout(() => {
          document.querySelectorAll('#wf-mag-track .wf-mag-card').forEach(card => {
            const b = card.querySelector('.wf-mag-badge');
            const m = b && b.textContent.match(/(\d+)\s*%/);
            if (m && parseInt(m[1], 10) > 65) {
              card.remove();
            }
          });
        }, 30);
      };
    }
  })();

(function () {
  const PAGE_STEP = 20;
  let _magData = { total: 0, stores: [] };
  let _magLimits = {};
  let _magQueries = {};

  function isEn() {
    return (typeof state !== 'undefined' && state.lang === 'en') || document.documentElement.lang === 'en';
  }
  function fmt(v) {
    return (typeof formatPrice === 'function') ? formatPrice(v) : (Number(v).toFixed(3) + (isEn() ? ' BHD' : ' د.ب'));
  }
  function storeName(key) {
    if (typeof STORES !== 'undefined' && Array.isArray(STORES)) {
      const f = STORES.find(s => s.id === key || s.key === key);
      if (f) return isEn() ? (f.nameEn || f.name) : f.name;
    }
    if (typeof state !== 'undefined' && Array.isArray(state.stores)) {
      const f = state.stores.find(s => s.id === key || s.key === key);
      if (f) return isEn() ? (f.nameEn || f.name) : f.name;
    }
    const map = {
      nesto: ['نستو هايبرماركت', 'Nesto'],
      lulu: ['لولو هايبرماركت', 'LuLu'],
      alhelli: ['سوبرماركت الحلي', 'Al Helli'],
      helli: ['سوبرماركت الحلي', 'Al Helli'],
      ramez: ['رامز هايبرماركت', 'Ramez'],
      carrefour: ['كارفور', 'Carrefour'],
      hypermax: ['هايبر ماكس', 'HyperMax'],
      jazeera: ['الجزيرة', 'Al Jazeera'],
      aljazeera: ['الجزيرة', 'Al Jazeera'],
      family: ['أسواق الأسرة', 'Family Mart'],
      megamart: ['ميغامارت', 'Megamart'],
      midway: ['ميدوي', 'Midway'],
      alawafi: ['أسواق العوافي', 'Al Awafi'],
      jawad: ['سوبرماركت جواد', 'Jawad'],
      ansar: ['أنصار جاليري', 'Ansar Gallery'],
      bahrainpride: ['بحرين برايد', 'Bahrain Pride']
    };
    const k = String(key || '').toLowerCase();
    if (map[k]) return isEn() ? map[k][1] : map[k][0];
    return key;
  }

  function buildLogicalDeals() {
    if (typeof state === 'undefined' || !Array.isArray(state.products)) return { total: 0, stores: [] };
    const byStore = {};
    let total = 0;
    for (const p of state.products) {
      if (!p || !p.prices) continue;
      const entries = Object.entries(p.prices).map(([k, v]) => [k, Number(v)]).filter(([, v]) => v > 0);
      if (entries.length < 2) continue;
      entries.sort((a, b) => a[1] - b[1]);
      const [minKey, minP] = entries[0];
      const maxP = entries[entries.length - 1][1];
      if (maxP <= minP) continue;
      const pct = Math.round(((maxP - minP) / maxP) * 100);
      if (pct < 12 || pct > 65) continue;
      total++;
      if (!byStore[minKey]) byStore[minKey] = [];
      byStore[minKey].push({ p, minP, maxP, pct });
    }
    const stores = Object.entries(byStore)
      .map(([key, items]) => {
        items.sort((a, b) => b.pct - a.pct);
        return { key, name: storeName(key), items, count: items.length };
      })
      .sort((a, b) => b.count - a.count);
    return { total, stores };
  }

  function renderStoreItems(idx) {
    const s = _magData.stores[idx];
    const box = document.getElementById('wf-mag-list-' + idx);
    if (!s || !box) return;
    const en = isEn();
    const q = (_magQueries[idx] || '').trim().toLowerCase();
    const filtered = q
      ? s.items.filter(({ p }) => String((p.name || '') + ' ' + (p.nameEn || '')).toLowerCase().includes(q))
      : s.items;
    const lim = _magLimits[idx] || PAGE_STEP;
    const shown = filtered.slice(0, lim);
    const left = Math.max(0, filtered.length - shown.length);

    const cardsHtml = shown.map(({ p, minP, maxP, pct }) => {
      const qty = (state.cart && state.cart[p.id]) || 0;
      const label = qty > 0 ? `✓ (${qty})` : (en ? '+ Add' : '+ أضف');
      return `
        <div class="wf-mag-card">
          <div style="min-width:0;flex:1;">
            <span class="wf-mag-badge">${en ? `${pct}% OFF` : `أرخص ${pct}%`}</span>
            <div style="font-weight:800;font-size:13.5px;line-height:1.35;">${en ? (p.nameEn || p.name) : p.name}</div>
            <div style="margin-top:5px;display:flex;align-items:center;gap:8px;">
              <strong style="color:#5B21B6;font-size:14.5px;">${fmt(minP)}</strong>
              <span style="color:#94A3B8;font-size:12px;text-decoration:line-through;">${fmt(maxP)}</span>
            </div>
          </div>
          <button type="button" class="wf-mag-add ${qty > 0 ? 'in-cart' : ''}" onclick="wfMagAdd('${p.id}', this)">${label}</button>
        </div>`;
    }).join('');

    const countHtml = `<div class="wf-mag-count-pill">${en ? `Showing ${shown.length} of ${filtered.length} deals` : `معروض ${shown.length} من ${filtered.length} عرض`}</div>`;
    const moreBtn = left > 0
      ? `<button type="button" class="wf-mag-more-btn" onclick="wfMagShowMore(${idx})">${en ? `Load more (+${Math.min(PAGE_STEP, left)})` : `عرض المزيد (+${Math.min(PAGE_STEP, left)})`}</button>`
      : '';
    box.innerHTML = countHtml + (cardsHtml || `<div style="text-align:center;padding:24px;color:#64748B;font-weight:700;">${en ? 'No matching items' : 'لا توجد نتائج مطابقة'}</div>`) + moreBtn;
  }

  window.wfMagShowMore = function (idx) {
    _magLimits[idx] = (_magLimits[idx] || PAGE_STEP) + PAGE_STEP;
    renderStoreItems(idx);
  };
  window.wfMagFilter = function (idx, val) {
    _magQueries[idx] = val;
    _magLimits[idx] = PAGE_STEP;
    renderStoreItems(idx);
  };

  window.wfMagOpen = function () {
    let ov = document.getElementById('wf-mag-overlay');
    if (!ov) {
      ov = document.createElement('div');
      ov.id = 'wf-mag-overlay';
      document.body.appendChild(ov);
    }
    const en = isEn();
    _magData = buildLogicalDeals();
    _magLimits = {};
    _magQueries = {};
    const today = new Date().toLocaleDateString(en ? 'en-GB' : 'ar-BH', { day: 'numeric', month: 'long', year: 'numeric' });

    const tabsHtml = [
      `<button type="button" class="wf-mag-tab active" onclick="wfMagJump(0)">${en ? 'Cover' : 'الغلاف'}</button>`,
      ..._magData.stores.map((s, i) => `<button type="button" class="wf-mag-tab" onclick="wfMagJump(${i + 1})">${s.name} (${s.count})</button>`)
    ].join('');

    const coverHtml = `
      <div class="wf-mag-page">
        <div class="wf-mag-cover">
          <div style="font-size:12px;font-weight:800;opacity:0.9;margin-bottom:8px;">${en ? 'WAFFIRHA WEEKLY FLYER' : 'مجلة وَفّرها الأسبوعية'} · ${today}</div>
          <div style="font-family:'Cairo',sans-serif;font-size:28px;font-weight:900;line-height:1.25;">${en ? 'Top Bahrain Deals' : 'أقوى عروض البحرين'}</div>
          <div style="font-size:14px;margin-top:10px;opacity:0.95;">${en ? `${_magData.total} verified logical deals (12%–65% off)` : `${_magData.total} عرضاً حقيقياً ومنطقياً (12%–65% خصم)`}</div>
          <div style="margin-top:18px;font-size:12px;font-weight:800;background:rgba(255,255,255,0.2);display:inline-block;padding:7px 14px;border-radius:9999px;">${en ? 'Swipe or pick a store below →' : 'اسحب أو اختار متجر تحت ←'}</div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          ${_magData.stores.map((s, i) => `
            <button type="button" onclick="wfMagJump(${i + 1})" style="background:var(--wf-surface,#fff);color:var(--wf-text,#0F172A);border:1px solid rgba(15,23,42,0.1);border-radius:16px;padding:14px 10px;text-align:center;cursor:pointer;box-shadow:0 3px 10px rgba(15,23,42,0.05);">
              <div style="font-weight:900;font-size:14px;">${s.name}</div>
              <div style="color:#059669;font-size:12px;font-weight:800;margin-top:4px;">${s.count} ${en ? 'deals' : 'عرض'}</div>
            </button>
          `).join('')}
        </div>
      </div>`;

    const pagesHtml = _magData.stores.map((s, i) => `
      <div class="wf-mag-page">
        <div class="wf-mag-store-hdr">
          <div>
            <div style="font-family:'Cairo',sans-serif;font-size:19px;font-weight:900;">${s.name}</div>
            <div style="font-size:11.5px;opacity:0.9;">${en ? `Page ${i + 1} of ${_magData.stores.length}` : `صفحة ${i + 1} من ${_magData.stores.length}`} · ${s.count} ${en ? 'deals' : 'عرض'}</div>
          </div>
          <div style="font-size:22px;">🏷️</div>
        </div>
        <input type="search" class="wf-mag-search" placeholder="${en ? 'Search inside this store...' : '🔍 ابحث داخل هذا المتجر...'}" oninput="wfMagFilter(${i}, this.value)" />
        <div id="wf-mag-list-${i}"></div>
      </div>`).join('');

    ov.innerHTML = `
      <div id="wf-mag-topbar">
        <div style="font-family:'Cairo',sans-serif;font-weight:900;font-size:16px;">📖 ${en ? 'Offers Magazine' : 'مجلة العروض الأسبوعية'}</div>
        <button type="button" id="wf-mag-close" onclick="wfMagClose()">✕ ${en ? 'Close' : 'إغلاق'}</button>
      </div>
      <div id="wf-mag-tabs">${tabsHtml}</div>
      <div id="wf-mag-track">${coverHtml}${pagesHtml}</div>`;

    _magData.stores.forEach((_, i) => renderStoreItems(i));

    const track = document.getElementById('wf-mag-track');
    track.addEventListener('scroll', () => {
      const idx = Math.round(Math.abs(track.scrollLeft) / track.clientWidth);
      document.querySelectorAll('.wf-mag-tab').forEach((t, i) => t.classList.toggle('active', i === idx));
    }, { passive: true });

    ov.classList.add('open');
    document.body.style.overflow = 'hidden';
  };

  setTimeout(() => {
    const b = document.getElementById('wf-mag-banner');
    if (b) {
      const en = isEn();
      const total = buildLogicalDeals().total;
      const sub = b.querySelector('.wf-mag-sub');
      if (sub && total) {
        /* V36.5 owns banner count */
      }
    }
  }, 1100);
})();

(function () {
    function rebind() {
      const b = document.getElementById('wf-mag-banner');
      if (b && typeof window.wfMagOpen === 'function') {
        b.onclick = function () { window.wfMagOpen(); };
      }
    }
    rebind();
    setTimeout(rebind, 1200);
  })();

(function () {
  const PAGE_STEP = 20;
  let _verMap = null;
  let _verData = { total: 0, stores: [] };
  let _verLim = {};
  let _verQ = {};

  function isEn() {
    return (typeof state !== 'undefined' && state.lang === 'en') || document.documentElement.lang === 'en';
  }
  function fmt(v) {
    return (typeof formatPrice === 'function') ? formatPrice(v) : (Number(v).toFixed(3) + (isEn() ? ' BHD' : ' د.ب'));
  }
  function getStoreLabel(key) {
    if (typeof STORES !== 'undefined' && Array.isArray(STORES)) {
      const f = STORES.find(s => s.id === key || s.key === key);
      if (f) return isEn() ? (f.nameEn || f.name) : f.name;
    }
    if (typeof state !== 'undefined' && Array.isArray(state.stores)) {
      const f = state.stores.find(s => s.id === key || s.key === key);
      if (f) return isEn() ? (f.nameEn || f.name) : f.name;
    }
    return key;
  }

  async function ensureVerified() {
    if (_verMap) return _verMap;
    try {
      const res = await fetch('./verified.json?t=' + Date.now());
      const json = await res.json();
      const raw = (json && json.verified) || {};
      _verMap = {};
      for (const [store, ids] of Object.entries(raw)) {
        _verMap[store] = new Set(ids || []);
      }
    } catch (e) {
      _verMap = {};
    }
    return _verMap;
  }

  function getStoreArName(key) {
    if (typeof STORES !== 'undefined' && Array.isArray(STORES)) {
      const f = STORES.find(s => s.id === key || s.key === key);
      if (f && f.name) return f.name;
    }
    if (typeof state !== 'undefined' && Array.isArray(state.stores)) {
      const f = state.stores.find(s => s.id === key || s.key === key);
      if (f && f.name) return f.name;
    }
    return key;
  }

  function isVerified(storeKey, pid) {
    if (!_verMap) return false;
    if (_verMap[storeKey] && _verMap[storeKey].has(pid)) return true;
    const ar = getStoreArName(storeKey);
    if (ar && _verMap[ar] && _verMap[ar].has(pid)) return true;
    return false;
  }

  function buildVerifiedDeals() {
    if (typeof state === 'undefined' || !Array.isArray(state.products)) return { total: 0, stores: [] };
    const byStore = {};
    let total = 0;
    for (const p of state.products) {
      if (!p || !p.prices) continue;
      const entries = Object.entries(p.prices)
        .map(([k, v]) => [k, Number(v)])
        .filter(([k, v]) => v > 0 && isVerified(k, p.id));
      if (entries.length < 2) continue;
      entries.sort((a, b) => a[1] - b[1]);
      const [minKey, minP] = entries[0];
      const maxP = entries[entries.length - 1][1];
      if (maxP <= minP || maxP > minP * 1.55) continue;
      const pct = Math.round(((maxP - minP) / maxP) * 100);
      if (pct < 10 || pct > 35) continue;
      total++;
      if (!byStore[minKey]) byStore[minKey] = [];
      byStore[minKey].push({ p, minP, maxP, pct });
    }
    const stores = Object.entries(byStore)
      .map(([key, items]) => {
        items.sort((a, b) => b.pct - a.pct);
        return { key, name: getStoreLabel(key), items, count: items.length };
      })
      .sort((a, b) => b.count - a.count);
    return { total, stores };
  }

  function renderVerItems(idx) {
    const s = _verData.stores[idx];
    const box = document.getElementById('wf-mag-list-' + idx);
    if (!s || !box) return;
    const en = isEn();
    const q = (_verQ[idx] || '').trim().toLowerCase();
    const filtered = q
      ? s.items.filter(({ p }) => String((p.name || '') + ' ' + (p.nameEn || '')).toLowerCase().includes(q))
      : s.items;
    const lim = _verLim[idx] || PAGE_STEP;
    const shown = filtered.slice(0, lim);
    const left = Math.max(0, filtered.length - shown.length);

    const cards = shown.map(({ p, minP, maxP, pct }) => {
      const qty = (state.cart && state.cart[p.id]) || 0;
      const ctrlHtml = qty > 0
        ? `<div class="wf-mag-qty" data-pid="${p.id}" style="display:flex;align-items:center;gap:6px;flex-shrink:0;"><button type="button" onclick="wfMagQty('${p.id}', -1, this)" aria-label="remove" style="width:32px;height:32px;border-radius:10px;border:none;background:#EF4444;color:#fff;font-size:18px;font-weight:900;line-height:1;cursor:pointer;">−</button><span style="min-width:20px;text-align:center;font-weight:900;font-size:14px;">${qty}</span><button type="button" onclick="wfMagQty('${p.id}', 1, this)" aria-label="add" style="width:32px;height:32px;border-radius:10px;border:none;background:#059669;color:#fff;font-size:18px;font-weight:900;line-height:1;cursor:pointer;">+</button></div>`
        : `<button type="button" class="wf-mag-add" onclick="wfMagQty('${p.id}', 1, this)">${en ? '+ Add' : '+ أضف'}</button>`;
      return `
        <div class="wf-mag-card">
          <div style="min-width:0;flex:1;">
            <span class="wf-mag-badge">${en ? `${pct}% OFF · Verified ✓` : `أرخص ${pct}% · مؤكد ✓`}</span>
            <div style="font-weight:800;font-size:13.5px;line-height:1.35;">${en ? (p.nameEn || p.name) : p.name}</div>
            <div style="margin-top:5px;display:flex;align-items:center;gap:8px;">
              <strong style="color:#5B21B6;font-size:14.5px;">${fmt(minP)}</strong>
              <span style="color:#94A3B8;font-size:12px;text-decoration:line-through;">${fmt(maxP)}</span>
            </div>
          </div>
          ${ctrlHtml}
        </div>`;
    }).join('');

    const countHtml = `<div class="wf-mag-count-pill">${en ? `Showing ${shown.length} of ${filtered.length} verified deals` : `معروض ${shown.length} من ${filtered.length} عرض مؤكد ✓`}</div>`;
    const moreBtn = left > 0
      ? `<button type="button" class="wf-mag-more-btn" onclick="wfVerMore(${idx})">${en ? `Load more (+${Math.min(PAGE_STEP, left)})` : `عرض المزيد (+${Math.min(PAGE_STEP, left)})`}</button>`
      : '';
    box.innerHTML = countHtml + (cards || `<div style="text-align:center;padding:24px;color:#64748B;font-weight:700;">${en ? 'No matching verified items' : 'لا توجد عروض مؤكدة مطابقة'}</div>`) + moreBtn;
  }

  window.wfMagQty = function (pid, delta, btn) {
    if (typeof state === 'undefined') return;
    if (!state.cart) state.cart = {};
    const next = Math.max(0, (state.cart[pid] || 0) + delta);
    if (next > 0) state.cart[pid] = next;
    else delete state.cart[pid];
    if (typeof saveState === 'function') saveState();
    if (typeof renderProducts === 'function') renderProducts();
    if (typeof renderCart === 'function') renderCart();
    const en = isEn();
    const card = btn && btn.closest('.wf-mag-card');
    if (card) {
      const oldCtrl = card.querySelector('.wf-mag-qty, .wf-mag-add');
      if (oldCtrl) {
        oldCtrl.outerHTML = next > 0
          ? `<div class="wf-mag-qty" data-pid="${pid}" style="display:flex;align-items:center;gap:6px;flex-shrink:0;"><button type="button" onclick="wfMagQty('${pid}', -1, this)" aria-label="remove" style="width:32px;height:32px;border-radius:10px;border:none;background:#EF4444;color:#fff;font-size:18px;font-weight:900;line-height:1;cursor:pointer;">−</button><span style="min-width:20px;text-align:center;font-weight:900;font-size:14px;">${next}</span><button type="button" onclick="wfMagQty('${pid}', 1, this)" aria-label="add" style="width:32px;height:32px;border-radius:10px;border:none;background:#059669;color:#fff;font-size:18px;font-weight:900;line-height:1;cursor:pointer;">+</button></div>`
          : `<button type="button" class="wf-mag-add" onclick="wfMagQty('${pid}', 1, this)">${en ? '+ Add' : '+ أضف'}</button>`;
      }
    }
    if (typeof showToast === 'function') {
      showToast(next > 0
        ? (delta > 0 ? (en ? 'Added to basket ✓' : 'تمت الإضافة للسلة ✓') : (en ? 'Quantity updated' : 'تم تعديل الكمية'))
        : (en ? 'Removed from basket' : 'تم الحذف من السلة'));
    }
  };

  window.wfVerMore = function (idx) {
    _verLim[idx] = (_verLim[idx] || PAGE_STEP) + PAGE_STEP;
    renderVerItems(idx);
  };
  window.wfVerFilter = function (idx, val) {
    _verQ[idx] = val;
    _verLim[idx] = PAGE_STEP;
    renderVerItems(idx);
  };

  async function waitForFullCatalog() {
    const start = Date.now();
    let notified = false;
    while (typeof state !== 'undefined' && Array.isArray(state.products) && state.products.length < 500 && (Date.now() - start) < 6000) {
      if (!notified && typeof showToast === 'function') {
        showToast(isEn() ? 'Loading all verified deals...' : 'جاري تحميل كل العروض المؤكدة...');
        notified = true;
      }
      await new Promise(r => setTimeout(r, 150));
    }
  }

  window.wfMagOpen = async function () {
    await ensureVerified();
    await waitForFullCatalog();
    let ov = document.getElementById('wf-mag-overlay');
    if (!ov) {
      ov = document.createElement('div');
      ov.id = 'wf-mag-overlay';
      document.body.appendChild(ov);
    }
    const en = isEn();
    _verData = buildVerifiedDeals();
    _verLim = {};
    _verQ = {};
    const today = new Date().toLocaleDateString(en ? 'en-GB' : 'ar-BH', { day: 'numeric', month: 'long', year: 'numeric' });

    const tabsHtml = [
      `<button type="button" class="wf-mag-tab active" onclick="wfMagJump(0)">${en ? 'Cover' : 'الغلاف'}</button>`,
      ..._verData.stores.map((s, i) => `<button type="button" class="wf-mag-tab" onclick="wfMagJump(${i + 1})">${s.name} (${s.count})</button>`)
    ].join('');

    const coverHtml = `
      <div class="wf-mag-page">
        <div class="wf-mag-cover">
          <div style="font-size:12px;font-weight:800;opacity:0.9;margin-bottom:8px;">${en ? 'WAFFIRHA VERIFIED DEALS' : 'مجلة وَفّرها · عروض مؤكدة ✓'} · ${today}</div>
          <div style="font-family:'Cairo',sans-serif;font-size:27px;font-weight:900;line-height:1.25;">${en ? '100% Verified Prices' : 'أسعار مؤكدة ومقارنة حقيقية'}</div>
          <div style="font-size:14px;margin-top:10px;opacity:0.95;">${en ? `${_verData.total} verified deals (10%–35% off) across ${_verData.stores.length} stores` : `${_verData.total} عرض مؤكد ✓ (خصم 10%–35%) في ${_verData.stores.length} متاجر`}</div>
          <div style="margin-top:18px;font-size:12px;font-weight:800;background:rgba(255,255,255,0.2);display:inline-block;padding:7px 14px;border-radius:9999px;">${en ? 'Swipe or pick a store below →' : 'اسحب أو اختار متجر تحت ←'}</div>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
          ${_verData.stores.map((s, i) => `
            <button type="button" onclick="wfMagJump(${i + 1})" style="background:var(--wf-surface,#fff);color:var(--wf-text,#0F172A);border:1px solid rgba(15,23,42,0.1);border-radius:16px;padding:14px 10px;text-align:center;cursor:pointer;box-shadow:0 3px 10px rgba(15,23,42,0.05);">
              <div style="font-weight:900;font-size:14px;">${s.name}</div>
              <div style="color:#059669;font-size:12px;font-weight:800;margin-top:4px;">${s.count} ${en ? 'verified' : 'عرض مؤكد'}</div>
            </button>
          `).join('')}
        </div>
      </div>`;

    const pagesHtml = _verData.stores.map((s, i) => `
      <div class="wf-mag-page">
        <div class="wf-mag-store-hdr">
          <div>
            <div style="font-family:'Cairo',sans-serif;font-size:19px;font-weight:900;">${s.name}</div>
            <div style="font-size:11.5px;opacity:0.9;">${en ? `Page ${i + 1} of ${_verData.stores.length}` : `صفحة ${i + 1} من ${_verData.stores.length}`} · ${s.count} ${en ? 'verified deals' : 'عرض مؤكد'}</div>
          </div>
          <div style="font-size:22px;">✅</div>
        </div>
        <input type="search" class="wf-mag-search" placeholder="${en ? 'Search inside this store...' : '🔍 ابحث داخل هذا المتجر...'}" oninput="wfVerFilter(${i}, this.value)" />
        <div id="wf-mag-list-${i}"></div>
      </div>`).join('');

    ov.innerHTML = `
      <div id="wf-mag-topbar">
        <div style="font-family:'Cairo',sans-serif;font-weight:900;font-size:16px;">📖 ${en ? 'Verified Deals Magazine' : 'مجلة العروض المؤكدة ✓'}</div>
        <button type="button" id="wf-mag-close" onclick="wfMagClose()">✕ ${en ? 'Close' : 'إغلاق'}</button>
      </div>
      <div id="wf-mag-tabs">${tabsHtml}</div>
      <div id="wf-mag-track">${coverHtml}${pagesHtml}</div>`;

    _verData.stores.forEach((_, i) => renderVerItems(i));

    const track = document.getElementById('wf-mag-track');
    track.addEventListener('scroll', () => {
      const idx = Math.round(Math.abs(track.scrollLeft) / track.clientWidth);
      document.querySelectorAll('.wf-mag-tab').forEach((t, i) => t.classList.toggle('active', i === idx));
    }, { passive: true });

    ov.classList.add('open');
    document.body.style.overflow = 'hidden';
  };

  function bindAndSync() {
    ensureVerified().then(() => {
      const b = document.getElementById('wf-mag-banner');
      if (b) {
        b.onclick = function () { window.wfMagOpen(); };
        const en = isEn();
        const total = buildVerifiedDeals().total;
        const sub = b.querySelector('.wf-mag-sub');
        if (sub && total) {
          sub.textContent = en ? `${total} verified deals ✓ · Swipe & add` : `${total} عرض مؤكد ✓ · اسحب وأضف لسلتك`;
        }
      }
    });
  }
  bindAndSync();
  /* v36.5 lang sync */
  const _wfLangBtn = document.getElementById('wf-lang-visible-btn');
  if (_wfLangBtn) _wfLangBtn.addEventListener('click', () => setTimeout(bindAndSync, 220));
  setTimeout(bindAndSync, 1300);
  setTimeout(bindAndSync, 2800);
  setTimeout(bindAndSync, 4500);
})();

window.wfVarQty = function (pid, delta, groupKey) {
  if (typeof state === 'undefined') return;
  if (!state.cart) state.cart = {};
  const next = (state.cart[pid] || 0) + delta;
  if (next <= 0) delete state.cart[pid];
  else state.cart[pid] = next;
  if (typeof saveState === 'function') saveState();
  if (typeof renderAll === 'function') renderAll();
  if (typeof openVariantsModal === 'function' && groupKey) openVariantsModal(groupKey);
};

/* === wf-unit-price-v1 === */
(function () {
  function normDigits(s) {
    return String(s || '').replace(/[٠-٩]/g, d => '٠١٢٣٤٥٦٧٨٩'.indexOf(d));
  }

  function parseUnitSize(name) {
    const s = normDigits(name).replace(/[×*✕]/g, 'x').replace(/\s+/g, ' ').trim();

    // 1) Multipack with unit: e.g. 24x500ml, 8x135 gm, 2x1.5L
    const multi = s.match(/(?:^|[\s(])(\d{1,3})\s*x\s*(\d+(?:\.\d+)?)\s*(كجم|كيلو|kg|kilo|جم|جرام|غرام|gm|g|لتر|ليتر|ltr|lt|l|ملل|مل|ml)(?=$|[\s),·،])/i);
    if (multi) {
      const count = parseFloat(multi[1]);
      const qty = parseFloat(multi[2]);
      const u = multi[3].toLowerCase();
      if (count > 0 && qty > 0 && count <= 200) {
        if (/^(كجم|كيلو|kg|kilo)$/i.test(u)) return toResult(count * qty, 'kg');
        if (/^(جم|جرام|غرام|gm|g)$/i.test(u)) return toResult((count * qty) / 1000, 'kg');
        if (/^(لتر|ليتر|ltr|lt|l)$/i.test(u)) return toResult(count * qty, 'l');
        if (/^(ملل|مل|ml)$/i.test(u)) return toResult((count * qty) / 1000, 'l');
      }
    }

    // 2) Single pack with unit: e.g. 5 كجم, 1.5 لتر, 500 ml, 900g
    const single = s.match(/(?:^|[\s(])(\d+(?:\.\d+)?)\s*(كجم|كيلو|kg|kilo|جم|جرام|غرام|gm|g|لتر|ليتر|ltr|lt|l|ملل|مل|ml)(?=$|[\s),·،])/i);
    if (single) {
      const qty = parseFloat(single[1]);
      const u = single[2].toLowerCase();
      if (qty > 0) {
        if (/^(كجم|كيلو|kg|kilo)$/i.test(u)) return toResult(qty, 'kg');
        if (/^(جم|جرام|غرام|gm|g)$/i.test(u)) return toResult(qty / 1000, 'kg');
        if (/^(لتر|ليتر|ltr|lt|l)$/i.test(u)) return toResult(qty, 'l');
        if (/^(ملل|مل|ml)$/i.test(u)) return toResult(qty / 1000, 'l');
      }
    }

    return null;
  }

  function toResult(amount, unit) {
    if (!amount || amount <= 0 || amount > 100) return null;
    return { amount, unit };
  }

  function isEnMode() {
    try {
      if (typeof state !== 'undefined' && state && state.lang === 'en') return true;
    } catch (e) {}
    return document.documentElement.lang === 'en';
  }

  function annotateVariantsModal() {
    const en = isEnMode();
    const rows = Array.from(document.querySelectorAll('div')).filter(el => {
      if (el.dataset && el.dataset.wfUnitDone === '1') return false;
      const cls = typeof el.className === 'string' ? el.className : '';
      return cls.includes('rounded-2xl') && cls.includes('justify-between') && el.querySelector('button[onclick*="wfVarQty"]');
    });
    if (!rows.length) return;

    const parsed = [];
    rows.forEach(row => {
      const txt = normDigits(row.textContent || '');
      const pm = txt.match(/(\d+(?:\.\d{1,3}))\s*(?:د\.ب|BHD)/i);
      if (!pm) return;
      const price = parseFloat(pm[1]);
      if (!price || price <= 0) return;

      const sizeInfo = parseUnitSize(txt);
      if (!sizeInfo) return;

      const unitPrice = price / sizeInfo.amount;
      if (!isFinite(unitPrice) || unitPrice <= 0 || unitPrice > 200) return;

      parsed.push({ row, unit: sizeInfo.unit, unitPrice });
    });

    // Find best (lowest) unit price per unit when >= 2 comparable rows exist
    const bestByUnit = {};
    const countByUnit = {};
    parsed.forEach(p => {
      countByUnit[p.unit] = (countByUnit[p.unit] || 0) + 1;
      if (bestByUnit[p.unit] === undefined || p.unitPrice < bestByUnit[p.unit]) {
        bestByUnit[p.unit] = p.unitPrice;
      }
    });

    parsed.forEach(p => {
      if (p.row.querySelector('.wf-unit-wrap')) return;
      const unitLabel = p.unit === 'kg'
        ? (en ? '/ kg' : '/ كجم')
        : (en ? '/ L' : '/ لتر');
      const curLabel = en ? 'BHD' : 'د.ب';
      const isBest = (countByUnit[p.unit] >= 2) && Math.abs(p.unitPrice - bestByUnit[p.unit]) < 0.0005;
      const bestText = p.unit === 'kg'
        ? (en ? 'Best value ✓' : 'الأوفر ✓')
        : (en ? 'Best value ✓' : 'الأوفر ✓');

      const wrap = document.createElement('div');
      wrap.className = 'wf-unit-wrap';
      wrap.innerHTML =
        `<span class="wf-unit-pill">${p.unit === 'kg' ? (en ? 'Per kg: ' : 'سعر الكيلو الواحد: ') : (en ? 'Per L: ' : 'سعر اللتر الواحد: ')}${p.unitPrice.toFixed(3)} ${curLabel}</span>` +
        (isBest ? `<span class="wf-best-val">${bestText}</span>` : '');

      // Append inside the text column (first div child that contains product text)
      const targetCol = p.row.querySelector('div.min-w-0') || p.row.firstElementChild;
      if (targetCol) {
        targetCol.appendChild(wrap);
        p.row.dataset.wfUnitDone = '1';
      }
    });
  }

  function hookOpenVariants() {
    if (typeof window.openVariantsModal !== 'function') return false;
    if (window.openVariantsModal._wfUnitHooked) return true;
    const orig = window.openVariantsModal;
    const wrapped = function () {
      const r = orig.apply(this, arguments);
      setTimeout(annotateVariantsModal, 40);
      setTimeout(annotateVariantsModal, 180);
      return r;
    };
    wrapped._wfUnitHooked = true;
    window.openVariantsModal = wrapped;
    return true;
  }

  if (!hookOpenVariants()) {
    let tries = 0;
    const iv = setInterval(() => {
      tries++;
      if (hookOpenVariants() || tries > 30) clearInterval(iv);
    }, 300);
  }
})();
/* === end wf-unit-price-v1 === */
