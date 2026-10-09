// ניהול (אדמין בלבד): מלאי חנות + פרסום לאתר, מתג AI, סטטיסטיקות שימוש
import { CONFIG } from './config.js';
import { account, headers, checkStatus } from './api.js';
import { DB } from './data.js';
import { storage, haptic, saveFile } from './native.js';
import { el, esc, money, icon, toast, openSheet, push, $, $$ } from './ui.js';
import { confirmSheet } from './ai.js';

const nativeFetch = window.fetch.bind(window);
const TYPES = [
  ['used', '📱', 'יד 2 — מכשיר'], ['phone', '📱', 'טלפון יד 2'], ['tablet', '📟', 'טאבלט יד 2'],
  ['part', '🔧', 'חלק חילוף'], ['accessory', '🎧', 'אביזר'], ['service', '⚙️', 'שירות תיקון'],
];
const EMOJI = Object.fromEntries(TYPES.map(([k, e]) => [k, e]));
const CONDITIONS = ['מעולה', 'טוב מאוד', 'טוב', 'חדש'];
const STATUS = { available: ['זמין', 'ok'], reserved: ['שמור', 'warn'], sold: ['נמכר', 'bad'] };
const LABOR = 289;
const USED = (t) => t === 'used' || t === 'phone' || t === 'tablet';

// ── הגדרות פרסום (GitHub) — נשמרות רק בטלפון של המנהל ──
const pub = () => {
  const p = storage.get('xp_admin_pub', { repo: CONFIG.siteRepo, branch: 'main', path: CONFIG.siteRepoPath, token: '' });
  // המאגרים אוחדו: הגדרה ישנה (xpressphone-site / shop-data.json) מתעדכנת אוטומטית למאגר המאוחד
  if (!p.repo || /\/xpressphone-site$/i.test(p.repo)) { p.repo = CONFIG.siteRepo; if (!p.path || p.path === 'shop-data.json') p.path = CONFIG.siteRepoPath; }
  return p;
};

let inv = storage.get('xp_admin_inv', null); // עותק עבודה
let dirty = storage.get('xp_admin_dirty', false);
const saveLocal = () => { storage.set('xp_admin_inv', inv); storage.set('xp_admin_dirty', dirty); };

const b64 = (str) => { const bytes = new TextEncoder().encode(str); let bin = ''; for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000)); return btoa(bin); };
const gh = (path, opts = {}) => {
  const p = pub();
  return nativeFetch(`https://api.github.com/repos/${p.repo}${path ? "/" + path : ""}`, {
    ...opts, headers: { Accept: 'application/vnd.github+json', Authorization: `Bearer ${p.token}`, 'X-GitHub-Api-Version': '2022-11-28', ...(opts.headers || {}) },
  });
};

let loadedOk = !!inv; // האם המלאי נטען בהצלחה (בלי זה אסור לפרסם — כדי לא למחוק את המלאי באתר)
async function loadInventory(force) {
  if (inv && !force) return inv;
  const p = pub();
  let data = null;
  try {
    if (p.token) {
      const r = await gh(`contents/${p.path}?ref=${encodeURIComponent(p.branch)}`, { headers: { Accept: 'application/vnd.github.raw+json' } });
      if (r.ok) { const d = await r.json().catch(() => null); if (Array.isArray(d)) data = d; }
    }
    if (!data) {
      const r = await nativeFetch(CONFIG.siteUrl + CONFIG.liveShopData + '?ts=' + Date.now(), { cache: 'no-store' });
      if (r.ok) { const d = await r.json().catch(() => null); if (Array.isArray(d)) data = d; }
    }
  } catch (e) {}
  if (data) { inv = data; loadedOk = true; dirty = false; saveLocal(); }
  return inv;
}

async function publish() {
  const p = pub();
  if (!p.token) { openPublishSettings(); toast('צריך להגדיר פעם אחת את החיבור לאתר'); return false; }
  if (!loadedOk || !Array.isArray(inv)) throw new Error('המלאי מהאתר לא נטען — בדקו חיבור לאינטרנט ונסו שוב');
  const json = JSON.stringify(inv, null, 2);
  const meta = await gh(`contents/${p.path}?ref=${encodeURIComponent(p.branch)}`);
  if (meta.status === 401 || meta.status === 403) throw new Error('הטוקן של GitHub לא תקין או בלי הרשאה');
  const sha = meta.ok ? (await meta.json()).sha : undefined;
  const r = await gh(`contents/${p.path}`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message: `עדכון מלאי מהאפליקציה (${new Date().toLocaleString('he-IL')})`, content: b64(json), sha, branch: p.branch }),
  });
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.message || 'הפרסום נכשל'); }
  dirty = false; saveLocal();
  // עדכון מיידי של החנות באפליקציה
  DB.shop.used = inv.filter((it) => it && it.status !== 'sold' && it.name && Number(it.price) > 0).map((it) => ({
    id: 'u' + it.id, name: String(it.name).trim(), price: Number(it.price), condition: it.condition || '', notes: it.notes || '',
    status: it.status, image: it.image || null, added: it.added || '', emoji: it.emoji || '📱',
  }));
  storage.set('xp_live_used', DB.shop.used);
  return true;
}

// ── מסך ניהול ראשי ──
export function openAdmin() {
  if (!account.admin) { toast('הניהול זמין רק למנהל'); return; }
  const scr = el(`<section>
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">ניהול</div><span></span></div>
      <h1 class="large-title">ניהול</h1><p class="subtitle">שלום ${esc(account.user)} 👑</p></header>
    <div class="scroll"><div class="section" style="margin-top:4px">
      <div class="group-title" style="margin-top:0">חנות</div>
      <div class="group">
        <button class="row-item with-ic" data-a="inv"><span class="ri-ic bg-ink">${icon('bag')}</span><div class="ri-main"><div class="ri-title">מלאי החנות</div><div class="ri-sub" id="ad-inv-sub">טוען…</div></div><span class="ri-end">${icon('chev')}</span></button>
        <button class="row-item with-ic" data-a="new"><span class="ri-ic bg-green">${icon('plus')}</span><div class="ri-main"><div class="ri-title">הוספת פריט חדש</div><div class="ri-sub">צילום, מחיר, מצב — ופרסום לאתר</div></div><span class="ri-end">${icon('chev')}</span></button>
      </div>
      <div class="group-title">העוזר החכם באתר ובאפליקציה</div>
      <div class="group">
        <div class="row-item with-ic"><span class="ri-ic bg-purple">${icon('spark')}</span><div class="ri-main"><div class="ri-title">AI פתוח לכולם</div><div class="ri-sub" id="ad-ai-sub">בודק…</div></div>
          <label class="switch-row" style="padding:0"><input type="checkbox" id="ad-ai" disabled><i class="switch"></i></label></div>
        <button class="row-item with-ic" data-a="stats"><span class="ri-ic bg-blue">${icon('list')}</span><div class="ri-main"><div class="ri-title">שימוש במודלים</div><div class="ri-sub">תשובות, נפילות וגיבוי</div></div><span class="ri-end">${icon('chev')}</span></button>
      </div>
      <div class="group-title">הגדרות</div>
      <div class="group">
        <button class="row-item with-ic" data-a="pub"><span class="ri-ic bg-gray">${icon('globe')}</span><div class="ri-main"><div class="ri-title">חיבור לאתר (פרסום)</div><div class="ri-sub" id="ad-pub-sub"></div></div><span class="ri-end">${icon('chev')}</span></button>
      </div>
    </div></div></section>`);
  push(scr);
  const paint = () => {
    $('#ad-inv-sub', scr).textContent = !inv && invTried ? 'לא נטען — בדקו חיבור' : inv ? `${inv.filter((i) => i.status !== 'sold').length} פעילים · ${inv.length} סה"כ${dirty ? ' · יש שינויים שלא פורסמו' : ''}` : 'טוען…';
    const p = pub();
    $('#ad-pub-sub', scr).textContent = p.token ? `מחובר · ${p.repo}` : 'לא מחובר — לחצו להגדרה';
  };
  let invTried = false;
  loadInventory(!dirty).then(() => { invTried = true; paint(); }); paint();
  // מתג AI
  const sw = $('#ad-ai', scr), sub = $('#ad-ai-sub', scr);
  const loadAi = async () => {
    try {
      const r = await nativeFetch(`${CONFIG.accountUrl}/api/ai/site-status?ts=${Date.now()}`, { cache: 'no-store', credentials: 'omit', headers: headers(false) });
      const d = await r.json();
      sw.checked = d.global_enabled !== false; sw.disabled = d.site_admin !== true;
      sub.textContent = sw.checked ? 'פתוח לכולם' : 'סגור — פתוח רק לך';
    } catch (e) { sub.textContent = 'אין חיבור לשרת'; }
  };
  loadAi();
  sw.addEventListener('change', async () => {
    const want = sw.checked;
    if (!want && !(await confirmSheet('לסגור את ה-AI לכולם?', 'העוזר החכם ייסגר באתר ובאפליקציה לכל המשתמשים, חוץ ממך.', 'סגירה', true))) { sw.checked = true; return; }
    sub.textContent = 'שומר…';
    try {
      const r = await nativeFetch(`${CONFIG.accountUrl}/api/ai/site-ai-switch`, { method: 'POST', credentials: 'omit', headers: headers(true), body: JSON.stringify({ enabled: want }) });
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.ok) throw new Error(d.error || 'לא נשמר');
      haptic.success(); sw.checked = d.enabled !== false; sub.textContent = sw.checked ? 'פתוח לכולם' : 'סגור — פתוח רק לך';
    } catch (e) { sw.checked = !want; sub.textContent = e.message; haptic.warn(); }
  });
  scr.addEventListener('click', (e) => {
    const a = e.target.closest('[data-a]'); if (!a) return;
    if (a.dataset.a === 'inv') openInventory(paint);
    if (a.dataset.a === 'new') { if (!inv) { toast('המלאי עוד נטען…'); loadInventory().then(paint); return; } openEditor(null, paint); }
    if (a.dataset.a === 'stats') openStats();
    if (a.dataset.a === 'pub') openPublishSettings(paint);
  });
}

// ── רשימת מלאי ──
function openInventory(onChange) {
  let filter = 'active';
  const scr = el(`<section class="has-cta">
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">מלאי החנות</div>
      <div class="actions"><button class="icon-btn" id="iv-new" aria-label="הוסף">${icon('plus')}</button></div></div>
      <h1 class="large-title">מלאי החנות</h1></header>
    <div class="search-wrap" style="padding-bottom:6px"><div class="segmented" id="iv-seg"><span class="thumb"></span>
      <button data-f="active" class="on">פעילים</button><button data-f="sold">נמכרו</button><button data-f="all">הכל</button></div></div>
    <div class="scroll"><div class="section" style="margin-top:10px" id="iv-list"></div></div>
    <div class="cta-bar"><button class="btn primary big" id="iv-pub">${icon('globe')} פרסום לאתר ולאפליקציה</button></div>
  </section>`);
  push(scr);
  const moveThumb = () => { const b = $(`#iv-seg [data-f="${filter}"]`, scr), t = $('#iv-seg .thumb', scr); if (!b.offsetWidth) return requestAnimationFrame(moveThumb); t.style.width = b.offsetWidth + 'px'; t.style.insetInlineStart = (b.parentNode.offsetWidth - b.offsetLeft - b.offsetWidth) + 'px'; };
  const render = () => {
    const list = (inv || []).filter((i) => filter === 'all' || (filter === 'sold' ? i.status === 'sold' : i.status !== 'sold'));
    $('#iv-pub', scr).classList.toggle('pulse', dirty);
    $('#iv-pub', scr).innerHTML = `${icon('globe')} ${dirty ? 'פרסום השינויים לאתר' : 'הכל מפורסם ✓'}`;
    $('#iv-list', scr).innerHTML = !inv ? (loadTried ? `<div class="empty"><div class="empty-ic">${icon('info')}</div><b>לא הצלחתי לטעון את המלאי מהאתר</b><span>בדקו חיבור לאינטרנט ונסו שוב</span><button class="btn soft" style="margin-top:12px" id="iv-retry">נסו שוב</button></div>` : '<div class="skeleton"></div><div class="skeleton"></div>') : list.length ? `<div class="group">${list.map((i) => `
      <div class="row-item inv-row" data-id="${esc(i.id)}">
        <div class="inv-thumb">${i.image ? `<img src="${esc(i.image)}" alt="">` : esc(i.emoji || EMOJI[i.type] || '📦')}</div>
        <div class="ri-main"><div class="ri-title ellip">${esc(i.name)}</div><div class="ri-sub">${money(i.price)}${i.condition ? ' · ' + esc(i.condition) : ''}${i.added ? ' · ' + esc(i.added) : ''}</div></div>
        <button class="st-chip ${STATUS[i.status]?.[1] || ''}" data-st="${esc(i.id)}">${STATUS[i.status]?.[0] || i.status}</button>
      </div>`).join('')}</div><p class="fine">לחיצה על הסטטוס: זמין ← שמור ← נמכר · לחיצה על פריט לעריכה</p>`
      : `<div class="empty"><div class="empty-ic">${icon('bag')}</div><b>אין פריטים כאן</b><span>הוסיפו פריט חדש בכפתור +</span></div>`;
    onChange && onChange();
  };
  let loadTried = false;
  loadInventory().then(() => { loadTried = true; render(); }); render(); requestAnimationFrame(moveThumb);
  scr.addEventListener('click', async (e) => {
    const f = e.target.closest('[data-f]'); if (f) { filter = f.dataset.f; $$('#iv-seg button', scr).forEach((b) => b.classList.toggle('on', b === f)); moveThumb(); render(); haptic.select(); return; }
    const st = e.target.closest('[data-st]');
    if (st) { e.stopPropagation(); const it = inv.find((i) => String(i.id) === st.dataset.st); it.status = { available: 'reserved', reserved: 'sold', sold: 'available' }[it.status] || 'available'; dirty = true; saveLocal(); haptic.select(); render(); return; }
    const row = e.target.closest('[data-id]'); if (row) { openEditor(inv.find((i) => String(i.id) === row.dataset.id), render); return; }
    if (e.target.closest('#iv-retry')) { loadTried = false; render(); loadInventory(true).then(() => { loadTried = true; render(); }); return; }
    if (e.target.closest('#iv-new')) { if (!inv) { toast('קודם צריך לטעון את המלאי מהאתר'); return; } openEditor(null, render); return; }
    if (e.target.closest('#iv-pub')) {
      if (!dirty) { toast('אין שינויים לפרסם'); return; }
      const btn = $('#iv-pub', scr); btn.disabled = true; btn.textContent = 'מפרסם…';
      try { if (await publish()) { haptic.success(); toast('פורסם! יופיע באתר תוך דקה-שתיים', 'ok'); } }
      catch (err) { haptic.warn(); toast(err.message); }
      btn.disabled = false; render();
    }
  });
}

// ── עריכת / הוספת פריט ──
function openEditor(item, onSave) {
  const isNew = !item;
  const it = item ? { ...item } : { type: 'used', condition: 'מעולה', status: 'available', name: '', cost: '', price: '', notes: '', image: '' };
  const scr = el(`<section class="has-cta">
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">${isNew ? 'פריט חדש' : 'עריכת פריט'}</div>
      <div class="actions">${isNew ? '' : `<button class="icon-btn" id="ed-del" aria-label="מחק" style="color:var(--bad)">${icon('trash')}</button>`}</div></div>
      <h1 class="large-title">${isNew ? 'פריט חדש' : 'עריכת פריט'}</h1></header>
    <div class="scroll"><div class="section" style="margin-top:4px">
      <button class="photo-pick" id="ed-photo">${it.image ? `<img src="${esc(it.image)}" alt="">` : `<span>${icon('plus')}<b>צילום או בחירת תמונה</b></span>`}</button>
      <div class="form-card" style="margin-top:14px">
        <label class="lbl">סוג</label>
        <div class="chips wrap" id="ed-type">${TYPES.map(([k, e, t]) => `<button class="chip ${it.type === k ? 'on' : ''}" data-t="${k}">${e} ${t}</button>`).join('')}</div>
        <label class="lbl" style="margin-top:6px">שם המוצר</label>
        <input class="field" id="ed-name" value="${esc(it.name)}" placeholder="לדוגמה: iPhone 14 128GB">
        <div class="two-col">
          <div><label class="lbl">עלות (₪)</label><input class="field" id="ed-cost" inputmode="decimal" value="${esc(it.cost || '')}" placeholder="0"></div>
          <div><label class="lbl">מחיר ללקוח (₪)</label><input class="field" id="ed-price" inputmode="decimal" value="${esc(it.price || '')}" placeholder="0"></div>
        </div>
        <div class="fine" id="ed-calc" style="justify-content:flex-start;margin-top:0"></div>
        <label class="lbl">מצב</label>
        <div class="chips wrap" id="ed-cond">${CONDITIONS.map((c) => `<button class="chip ${it.condition === c ? 'on' : ''}" data-c="${c}">${c}</button>`).join('')}</div>
        <label class="lbl" style="margin-top:6px">סטטוס</label>
        <div class="chips wrap" id="ed-st">${Object.entries(STATUS).map(([k, [t]]) => `<button class="chip ${it.status === k ? 'on' : ''}" data-s="${k}">${t}</button>`).join('')}</div>
        <label class="lbl" style="margin-top:6px">הערות</label>
        <textarea class="field" id="ed-notes" placeholder="לדוגמה: 90% בריאות סוללה, מגיע עם כבל">${esc(it.notes || '')}</textarea>
        <div class="err" id="ed-err"></div>
      </div>
    </div></div>
    <div class="cta-bar"><button class="btn primary big" id="ed-save">${isNew ? 'הוספה לחנות' : 'שמירת שינויים'}</button></div>
  </section>`);
  push(scr);
  const calc = () => {
    const cost = parseFloat($('#ed-cost', scr).value) || 0;
    if (!cost) { $('#ed-calc', scr).textContent = 'מזינים עלות — המחיר מחושב אוטומטית (אפשר גם לשנות ידנית)'; return; }
    const price = (it.type === 'service' || it.type === 'part') ? cost + LABOR : cost;
    $('#ed-price', scr).value = price;
    $('#ed-calc', scr).textContent = (it.type === 'service' || it.type === 'part') ? `עלות ₪${cost} + עבודה ₪${LABOR} = ₪${price}` : `מחיר מכירה: ₪${price}`;
  };
  calc();
  $('#ed-cost', scr).addEventListener('input', calc);
  scr.addEventListener('click', async (e) => {
    const t = e.target.closest('[data-t]'); if (t) { it.type = t.dataset.t; $$('#ed-type .chip', scr).forEach((x) => x.classList.toggle('on', x === t)); haptic.select(); calc(); return; }
    const c = e.target.closest('[data-c]'); if (c) { it.condition = c.dataset.c; $$('#ed-cond .chip', scr).forEach((x) => x.classList.toggle('on', x === c)); haptic.select(); return; }
    const s = e.target.closest('[data-s]'); if (s) { it.status = s.dataset.s; $$('#ed-st .chip', scr).forEach((x) => x.classList.toggle('on', x === s)); haptic.select(); return; }
    if (e.target.closest('#ed-photo')) {
      const i = document.createElement('input'); i.type = 'file'; i.accept = 'image/*'; i.style.display = 'none';
      i.onchange = async () => {
        const f = i.files[0]; i.remove(); if (!f) return;
        try {
          const url = URL.createObjectURL(f);
          const img = await new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = url; });
          URL.revokeObjectURL(url);
          const sc = Math.min(1, 900 / Math.max(img.naturalWidth, img.naturalHeight));
          const cv = document.createElement('canvas'); cv.width = Math.round(img.naturalWidth * sc); cv.height = Math.round(img.naturalHeight * sc);
          cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
          it.image = cv.toDataURL('image/jpeg', 0.8);
          $('#ed-photo', scr).innerHTML = `<img src="${it.image}" alt="">`;
          haptic.success();
        } catch (er) { toast('לא ניתן לקרוא את התמונה'); }
      };
      document.body.appendChild(i); i.click();
      return;
    }
    if (e.target.closest('#ed-del')) {
      if (!(await confirmSheet('למחוק את הפריט?', it.name, 'מחיקה', true))) return;
      inv = inv.filter((x) => String(x.id) !== String(it.id)); dirty = true; saveLocal();
      haptic.medium(); onSave && onSave(); scr.querySelector('[data-back]').click(); toast('נמחק · לא לשכוח לפרסם'); return;
    }
    if (e.target.closest('#ed-save')) {
      it.name = $('#ed-name', scr).value.trim();
      it.cost = parseFloat($('#ed-cost', scr).value) || 0;
      it.price = parseFloat($('#ed-price', scr).value) || 0;
      it.notes = $('#ed-notes', scr).value.trim();
      if (!it.name) { $('#ed-err', scr).textContent = 'נא להזין שם מוצר'; haptic.warn(); return; }
      if (!(it.price > 0)) { $('#ed-err', scr).textContent = 'נא להזין מחיר תקין'; haptic.warn(); return; }
      it.emoji = EMOJI[it.type] || '📦';
      it.category = USED(it.type) ? 'used' : 'shop';
      if (isNew) { it.id = Date.now(); it.added = new Date().toLocaleDateString('he-IL'); inv = [it, ...(inv || [])]; }
      else inv = inv.map((x) => (String(x.id) === String(it.id) ? it : x));
      dirty = true; saveLocal(); haptic.success();
      onSave && onSave();
      scr.querySelector('[data-back]').click();
      toast(isNew ? 'נוסף · לחצו "פרסום" כדי שיופיע לכולם' : 'נשמר · לא לשכוח לפרסם', 'ok');
    }
  });
}

// ── סטטיסטיקות שימוש במודלים ──
const MODEL_LABEL = {
  'deepseek-v4.1-flash': ['⚡ DeepSeek 4.1 Flash', 'מודל 1 · ענן'], 'kimi-k3': ['🧠 Kimi K3', 'מודל 2 · ענן'],
  'deepseek-v4-flash': ['DeepSeek 4 Flash (ישן)', 'הוצא משימוש'], 'qwen3.5:4b': ['👁️ Qwen 3.5', 'מקומי'],
  'hf.co/dicta-il/DictaLM-3.0-Nemotron-12B-Instruct-GGUF:Q4_K_M': ['🖥️ DictaLM', 'מקומי'], 'gemma3:4b': ['Gemma 3', 'מקומי · חיפוש'],
};
function openStats() {
  let range = 'today', data = null;
  const scr = el(`<section>
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">שימוש במודלים</div><span></span></div>
      <h1 class="large-title">שימוש במודלים</h1><p class="subtitle" id="stt-upd">טוען…</p></header>
    <div class="search-wrap" style="padding-bottom:6px"><div class="segmented" id="stt-seg"><span class="thumb"></span>
      <button data-r="today" class="on">היום</button><button data-r="week">7 ימים</button><button data-r="month">החודש</button></div></div>
    <div class="scroll"><div class="section" style="margin-top:10px" id="stt-body"></div></div></section>`);
  push(scr);
  const fmt = (n) => { n = Number(n) || 0; return n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1000 ? (n / 1000).toFixed(1) + 'K' : String(n); };
  const moveThumb = () => { const b = $(`#stt-seg [data-r="${range}"]`, scr), t = $('#stt-seg .thumb', scr); if (!b.offsetWidth) return requestAnimationFrame(moveThumb); t.style.width = b.offsetWidth + 'px'; t.style.insetInlineStart = (b.parentNode.offsetWidth - b.offsetLeft - b.offsetWidth) + 'px'; };
  const render = () => {
    const body = $('#stt-body', scr);
    if (!data) return;
    const rows = Object.entries(data[range] || {}).sort((a, b) => (b[1].answers + b[1].failures) - (a[1].answers + a[1].failures));
    body.innerHTML = (rows.length ? `<div class="group">${rows.map(([m, r]) => {
      const l = MODEL_LABEL[m] || (m.startsWith('gemini') ? ['🖼️ Gemini', 'תמונות'] : [m, '']);
      return `<div class="row-item"><div class="ri-main"><div class="ri-title">${esc(l[0])}</div><div class="ri-sub">${esc(l[1])}${(r.in || r.out) ? ' · ' + fmt((r.in || 0) + (r.out || 0)) + ' טוקנים' : ''}</div></div>
        <div class="stat-cells"><span><b class="ok">${fmt(r.answers)}</b>תשובות</span><span><b class="${r.failures ? 'bad' : ''}">${fmt(r.failures)}</b>נפילות</span><span><b class="${r.fallbacks ? 'warn' : ''}">${fmt(r.fallbacks)}</b>גיבוי</span></div></div>`;
    }).join('')}</div>` : `<div class="empty"><b>אין עדיין שימוש בתקופה הזאת</b></div>`)
      + ((data.errors || []).length ? `<div class="group-title">נפילות אחרונות</div><div class="group">${data.errors.slice(0, 5).map((e) => `<div class="row-item"><div class="ri-main"><div class="ri-title" style="font-size:14px">${esc((MODEL_LABEL[e.model] || [e.model])[0])}</div><div class="ri-sub">${esc(new Date(e.time).toLocaleString('he-IL'))} · ${esc(e.error)}</div></div></div>`).join('')}</div>` : '')
      + '<p class="fine">ספירה בלבד — השאלות והתשובות עצמן לא נשמרות</p>';
  };
  (async () => {
    try {
      const r = await nativeFetch(`${CONFIG.aiUrl}/api/stats?ts=${Date.now()}`, { cache: 'no-store', credentials: 'omit' });
      if (!r.ok) throw new Error();
      data = await r.json();
      $('#stt-upd', scr).textContent = 'עודכן ' + new Date().toLocaleTimeString('he-IL', { hour: '2-digit', minute: '2-digit' });
      render();
    } catch (e) { $('#stt-upd', scr).textContent = 'שרת ה-AI לא עונה כרגע'; }
  })();
  requestAnimationFrame(moveThumb);
  scr.addEventListener('click', (e) => { const b = e.target.closest('[data-r]'); if (!b) return; range = b.dataset.r; $$('#stt-seg button', scr).forEach((x) => x.classList.toggle('on', x === b)); moveThumb(); render(); haptic.select(); });
}

// ── הגדרת חיבור לאתר (GitHub) ──
function openPublishSettings(onChange) {
  const p = pub();
  const s = openSheet(`<header class="sheet-head"><h2>חיבור לאתר</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
    <p class="muted" style="font-size:14px;margin-bottom:12px">האפליקציה מעדכנת את קובץ המלאי (<b dir="ltr">shop-data.json</b>) ישירות במאגר האתר ב-GitHub, ו-Netlify מעלה את האתר לבד. מגדירים פעם אחת — הטוקן נשמר רק בטלפון הזה.</p>
    <div class="form-card" style="box-shadow:none;background:var(--surface2)">
      <label class="lbl">מאגר האתר ב-GitHub</label>
      <input class="field" id="ps-repo" dir="ltr" value="${esc(p.repo)}" placeholder="itzhadan/xpressphone-unified" style="background:var(--surface)">
      <div class="two-col">
        <div><label class="lbl">ענף</label><input class="field" id="ps-branch" dir="ltr" value="${esc(p.branch)}" style="background:var(--surface)"></div>
        <div><label class="lbl">קובץ</label><input class="field" id="ps-path" dir="ltr" value="${esc(p.path)}" style="background:var(--surface)"></div>
      </div>
      <label class="lbl">GitHub Token</label>
      <input class="field" id="ps-token" dir="ltr" type="password" value="${esc(p.token)}" placeholder="github_pat_…" autocomplete="off" style="background:var(--surface)">
      <p class="fine" style="justify-content:flex-start;text-align:start;display:block">יוצרים ב-github.com ← Settings ← Developer settings ← Fine-grained tokens. בוחרים רק את מאגר האתר, והרשאה <b>Contents: Read and write</b>.</p>
      <div class="err" id="ps-err"></div>
    </div>
    <div class="sheet-actions two"><button class="btn soft" id="ps-export">${icon('download')} ייצוא קובץ</button><button class="btn primary" id="ps-save">שמירה ובדיקה</button></div>`, { cls: 'tall' });
  $('#ps-save', s.el).onclick = async () => {
    const clean = (v) => v.trim().replace(/^https?:\/\/github\.com\//i, '').replace(/\.git$/i, '').replace(/^\/+|\/+$/g, '');
    const np = { repo: clean($('#ps-repo', s.el).value), branch: $('#ps-branch', s.el).value.trim() || 'main', path: clean($('#ps-path', s.el).value) || CONFIG.siteRepoPath, token: $('#ps-token', s.el).value.replace(/\s+/g, '') };
    // המאגרים אוחדו — תיקון אוטומטי של שם המאגר והנתיב הישנים
    if (!np.repo || /\/xpressphone-site$/i.test(np.repo)) np.repo = CONFIG.siteRepo;
    if (np.repo === CONFIG.siteRepo && np.path === 'shop-data.json') np.path = CONFIG.siteRepoPath;
    $('#ps-repo', s.el).value = np.repo; $('#ps-path', s.el).value = np.path;
    storage.set('xp_admin_pub', np);
    const err = $('#ps-err', s.el); err.textContent = 'בודק…'; err.style.color = 'var(--muted)';
    try {
      if (!np.token) throw new Error('חסר טוקן — הדביקו את הטוקן מ-GitHub');
      const rr = await gh('');
      if (rr.status === 401) throw new Error('הטוקן לא תקין (אולי הועתק חלקית או פג תוקפו) — צרו טוקן חדש');
      if (rr.status === 404 || rr.status === 403) throw new Error(`הטוקן לא רואה את המאגר ${np.repo} — ביצירת הטוקן בחרו ב-Repository access את xpressphone-unified`);
      if (!rr.ok) throw new Error('שגיאה בחיבור ל-GitHub (' + rr.status + ')');
      const r = await gh(`contents/${np.path}?ref=${encodeURIComponent(np.branch)}`);
      if (r.status === 404) throw new Error(`המאגר תקין, אבל הקובץ ${np.path} לא נמצא בענף ${np.branch}`);
      if (r.status === 403) throw new Error('לטוקן אין הרשאת Contents — בחרו Contents: Read and write');
      if (!r.ok) throw new Error('הטוקן לא תקין או בלי הרשאה למאגר (' + r.status + ')');
      haptic.success(); toast('מחובר לאתר ✓', 'ok'); s.close(); onChange && onChange();
    } catch (e) { err.style.color = 'var(--bad)'; err.textContent = e.message; haptic.warn(); }
  };
  $('#ps-export', s.el).onclick = () => saveFile(new Blob([JSON.stringify(inv || [], null, 2)], { type: 'application/json' }), 'shop-data.json', 'קובץ מלאי');
}

export async function refreshAdminFlag() { await checkStatus(); return account.admin; }
