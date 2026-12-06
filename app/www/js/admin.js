// ניהול (אדמין בלבד): העלאת מכשיר יד 2 בלחיצה אחת, מלאי החנות, מתג AI, סטטיסטיקות שימוש.
// המלאי חי בשרת האתר (www.expresphone.com/api/shop): כל שינוי מתפרסם מיד באתר ובאפליקציה — בלי טוקן GitHub ובלי שלב "פרסום".
import { CONFIG } from './config.js';
import { account, headers, checkStatus, login } from './api.js';
import { refreshLive } from './data.js';
import { haptic } from './native.js';
import { el, esc, money, icon, toast, openSheet, push, $, $$ } from './ui.js';
import { confirmSheet } from './ai.js';

const nativeFetch = window.fetch.bind(window);
const SHOP_API = CONFIG.shopApi || 'https://www.expresphone.com/api/shop';
const TYPES = [
  ['used', '📱', 'יד 2 — מכשיר'], ['phone', '📱', 'טלפון יד 2'], ['tablet', '📟', 'טאבלט יד 2'],
  ['part', '🔧', 'חלק חילוף'], ['accessory', '🎧', 'אביזר'], ['service', '⚙️', 'שירות תיקון'],
];
const EMOJI = Object.fromEntries(TYPES.map(([k, e]) => [k, e]));
const CONDITIONS = ['מעולה', 'טוב מאוד', 'טוב', 'חדש'];
const STATUS = { available: ['זמין', 'ok'], reserved: ['שמור', 'warn'], sold: ['נמכר', 'bad'] };
const LABOR = 289;

let inv = null;
async function loadInventory() {
  try {
    const r = await nativeFetch(`${SHOP_API}?ts=${Date.now()}`, { cache: 'no-store', credentials: 'omit' });
    const d = await r.json();
    if (Array.isArray(d)) inv = d;
  } catch (e) {}
  return inv;
}
// שולח שינוי לשרת — מתפרסם מיד
async function shopPost(body) {
  let r;
  try { r = await nativeFetch(SHOP_API, { method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'application/json', 'X-Site-Token': account.token || '' }, body: JSON.stringify(body) }); }
  catch (e) { throw new Error('אין חיבור לאינטרנט — נסו שוב'); }
  const d = await r.json().catch(() => ({}));
  if (r.status === 403) throw new Error('צריך להיות מחובר כמנהל — עוד ← כניסת מנהל');
  if (!r.ok || !d.ok) throw new Error(d.error || 'הפרסום נכשל — נסו שוב');
  if (Array.isArray(d.items)) inv = d.items;
  refreshLive();
  return d;
}
// בחירת / צילום תמונות (אפשר כמה יחד), כל אחת מוקטנת ל-1200px JPEG
const MAX_PHOTOS = 6;
async function shrink(f) {
  const url = URL.createObjectURL(f);
  try {
    const img = await new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = rej; im.src = url; });
    const sc = Math.min(1, 1200 / Math.max(img.naturalWidth, img.naturalHeight));
    const cv = document.createElement('canvas'); cv.width = Math.round(img.naturalWidth * sc); cv.height = Math.round(img.naturalHeight * sc);
    cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height);
    return cv.toDataURL('image/jpeg', 0.82);
  } finally { URL.revokeObjectURL(url); }
}
function pickPhotos(max, camera) {
  return new Promise((resolve) => {
    const i = document.createElement('input'); i.type = 'file'; i.accept = 'image/*'; i.style.display = 'none';
    if (camera) i.setAttribute('capture', 'environment'); else i.multiple = true;
    i.onchange = async () => {
      const files = Array.from(i.files || []).slice(0, max); i.remove();
      const out = [];
      for (const f of files) { try { out.push(await shrink(f)); } catch (e) { toast('לא ניתן לקרוא תמונה'); } }
      resolve(out);
    };
    document.body.appendChild(i); i.click();
  });
}
// שדה תמונות: תמונה גדולה ראשונה, ואחריה שורת תמונות עם × ו"+"
function photoField(box, photos) {
  const paint = () => {
    box.innerHTML = !photos.length
      ? `<button class="photo-pick" data-ph-add><span>${icon('plus')}<b>📸 הוספת תמונות</b><small class="muted">צילום או גלריה · עד ${MAX_PHOTOS}</small></span></button>`
      : `<div class="photo-row">${photos.map((src, n) => `<div class="ph ${n ? '' : 'main'}"><img src="${esc(src)}" alt=""><button class="x" data-ph-del="${n}" aria-label="הסר">✕</button></div>`).join('')}
         ${photos.length < MAX_PHOTOS ? `<button class="ph-add" data-ph-add>${icon('plus')}<br>עוד תמונה</button>` : ''}</div>`;
  };
  box.addEventListener('click', async (e) => {
    const d = e.target.closest('[data-ph-del]');
    if (d) { e.stopPropagation(); photos.splice(+d.dataset.phDel, 1); paint(); haptic.select(); return; }
    if (e.target.closest('[data-ph-add]')) {
      e.stopPropagation();
      const sh = openSheet(`<header class="sheet-head"><h2>הוספת תמונה</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
        <div class="sheet-actions"><button class="btn primary big" data-src="cam">📸 צילום במצלמה</button><button class="btn soft big" data-src="gal">🖼️ בחירה מהגלריה (כמה יחד)</button></div>`);
      sh.el.addEventListener('click', (ev) => {
        const b = ev.target.closest('[data-src]'); if (!b) return;
        // נפתח מיד בתוך הלחיצה (אחרת הדפדפן חוסם את בחירת הקובץ)
        pickPhotos(MAX_PHOTOS - photos.length, b.dataset.src === 'cam').then((add) => { if (add.length) { photos.push(...add); paint(); haptic.success(); } });
        sh.close();
      });
    }
  });
  paint();
}

// ── כניסת מנהל בקוד (כמו באתר) ──
export function openAdminLogin(then) {
  const s = openSheet(`<header class="sheet-head"><h2>כניסת מנהל</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
    <p class="muted" style="font-size:14px;margin-bottom:12px">אותו קוד כמו בכניסה לניהול באתר.</p>
    <input class="field" id="al-pin" type="password" inputmode="numeric" autocomplete="current-password" placeholder="קוד מנהל" style="text-align:center;font-size:22px;letter-spacing:6px">
    <div class="err" id="al-err"></div>
    <div class="sheet-actions"><button class="btn primary big" id="al-go">כניסה</button></div>`);
  const pin = $('#al-pin', s.el), err = $('#al-err', s.el), btn = $('#al-go', s.el);
  setTimeout(() => pin.focus(), 300);
  const go = async () => {
    if (!pin.value.trim()) return;
    btn.disabled = true; err.textContent = '';
    try {
      await login('leviydan', pin.value.trim());
      if (!account.admin) throw new Error('החשבון הזה אינו מנהל');
      haptic.success(); s.close(); toast('מחובר כמנהל 👑', 'ok'); then && then();
    } catch (e) { err.textContent = e.message; haptic.warn(); }
    btn.disabled = false;
  };
  btn.onclick = go;
  pin.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); });
}
const needAdmin = (fn) => { if (account.admin) return fn(); openAdminLogin(fn); };

// ── העלאה מהירה: תמונה + שם + מחיר → פרסום ──
export function openQuickAdd() {
  if (!account.admin) return needAdmin(openQuickAdd);
  const it = { condition: 'מעולה' }, photos = [];
  const scr = el(`<section class="has-cta">
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">מכשיר יד 2</div><span></span></div>
      <h1 class="large-title">מכשיר יד 2 חדש</h1><p class="subtitle">תמונה, שם ומחיר — ולחיצה אחת</p></header>
    <div class="scroll"><div class="section" style="margin-top:4px">
      <div id="qa-photos"></div>
      <div class="form-card" style="margin-top:12px">
        <label class="lbl">שם המכשיר</label>
        <input class="field" id="qa-name" placeholder="לדוגמה: iPhone 14 128GB" autocomplete="off">
        <label class="lbl">מחיר (₪)</label>
        <input class="field" id="qa-price" inputmode="decimal" placeholder="0">
        <label class="lbl">מצב</label>
        <div class="chips wrap" id="qa-cond">${CONDITIONS.map((c) => `<button class="chip ${c === it.condition ? 'on' : ''}" data-c="${c}">${c}</button>`).join('')}</div>
        <label class="lbl" style="margin-top:6px">הערות (לא חובה)</label>
        <textarea class="field" id="qa-notes" placeholder="לדוגמה: סוללה 90%, עם קופסה וכבל"></textarea>
        <div class="err" id="qa-err"></div>
      </div>
    </div></div>
    <div class="cta-bar"><button class="btn primary big" id="qa-go">${icon('globe')} פרסום בחנות</button></div>
  </section>`);
  push(scr);
  photoField($('#qa-photos', scr), photos);
  scr.addEventListener('click', async (e) => {
    const c = e.target.closest('[data-c]'); if (c) { it.condition = c.dataset.c; $$('#qa-cond .chip', scr).forEach((x) => x.classList.toggle('on', x === c)); haptic.select(); return; }
    if (e.target.closest('#qa-go')) {
      const err = $('#qa-err', scr), btn = $('#qa-go', scr);
      const name = $('#qa-name', scr).value.trim(), price = parseFloat($('#qa-price', scr).value);
      if (!name) { err.textContent = 'נא להזין שם מכשיר'; haptic.warn(); return; }
      if (!(price > 0)) { err.textContent = 'נא להזין מחיר'; haptic.warn(); return; }
      if (!photos.length && !(await confirmSheet('לפרסם בלי תמונה?', 'מכשיר עם תמונה נמכר הרבה יותר מהר.', 'לפרסם בכל זאת'))) return;
      err.textContent = ''; btn.disabled = true; btn.textContent = 'מפרסם…';
      try {
        await shopPost({ action: 'add', images: photos, item: { type: 'used', name, price, cost: price, condition: it.condition, status: 'available', notes: $('#qa-notes', scr).value.trim() } });
        haptic.success(); toast(`"${name}" פורסם בחנות ✓`, 'ok');
        scr.querySelector('[data-back]').click();
      } catch (er) { err.textContent = er.message; haptic.warn(); btn.disabled = false; btn.innerHTML = `${icon('globe')} פרסום בחנות`; }
    }
  });
}

// ── מסך ניהול ראשי ──
export function openAdmin() {
  if (!account.admin) return needAdmin(openAdmin);
  const scr = el(`<section>
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">ניהול</div><span></span></div>
      <h1 class="large-title">ניהול</h1><p class="subtitle">שלום ${esc(account.user)} 👑</p></header>
    <div class="scroll"><div class="section" style="margin-top:4px">
      <button class="card admin-card pressable" data-a="quick" style="margin-bottom:6px">
        <span class="ri-ic bg-green" style="width:44px;height:44px;border-radius:12px">${icon('plus')}</span>
        <div class="ri-main"><div class="ri-title" style="font-weight:700">📸 העלאת מכשיר יד 2</div><div class="ri-sub">תמונה, שם ומחיר — מתפרסם מיד</div></div>${icon('chev')}</button>
      <div class="group-title">חנות</div>
      <div class="group">
        <button class="row-item with-ic" data-a="inv"><span class="ri-ic bg-ink">${icon('bag')}</span><div class="ri-main"><div class="ri-title">מלאי החנות</div><div class="ri-sub" id="ad-inv-sub">טוען…</div></div><span class="ri-end">${icon('chev')}</span></button>
        <button class="row-item with-ic" data-a="new"><span class="ri-ic bg-blue">${icon('list')}</span><div class="ri-main"><div class="ri-title">פריט אחר (חלק, אביזר, שירות)</div><div class="ri-sub">כל השדות</div></div><span class="ri-end">${icon('chev')}</span></button>
      </div>
      <div class="group-title">העוזר החכם באתר ובאפליקציה</div>
      <div class="group">
        <div class="row-item with-ic"><span class="ri-ic bg-purple">${icon('spark')}</span><div class="ri-main"><div class="ri-title">AI פתוח לכולם</div><div class="ri-sub" id="ad-ai-sub">בודק…</div></div>
          <label class="switch-row" style="padding:0"><input type="checkbox" id="ad-ai" disabled><i class="switch"></i></label></div>
        <button class="row-item with-ic" data-a="stats"><span class="ri-ic bg-blue">${icon('list')}</span><div class="ri-main"><div class="ri-title">שימוש במודלים</div><div class="ri-sub">תשובות, נפילות וגיבוי</div></div><span class="ri-end">${icon('chev')}</span></button>
      </div>
    </div></div></section>`);
  push(scr);
  const paint = () => { $('#ad-inv-sub', scr).textContent = inv ? `${inv.filter((i) => i.status !== 'sold').length} פעילים · ${inv.length} סה"כ` : 'טוען…'; };
  loadInventory().then(paint); paint();
  scr.addEventListener('screen:show', () => loadInventory().then(paint));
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
    if (a.dataset.a === 'quick') openQuickAdd();
    if (a.dataset.a === 'inv') openInventory(paint);
    if (a.dataset.a === 'new') openEditor(null, paint);
    if (a.dataset.a === 'stats') openStats();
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
    <div class="cta-bar"><button class="btn primary big" id="iv-quick">${icon('plus')} מכשיר יד 2 חדש</button></div>
  </section>`);
  push(scr);
  const moveThumb = () => { const b = $(`#iv-seg [data-f="${filter}"]`, scr), t = $('#iv-seg .thumb', scr); if (!b.offsetWidth) return requestAnimationFrame(moveThumb); t.style.width = b.offsetWidth + 'px'; t.style.insetInlineStart = (b.parentNode.offsetWidth - b.offsetLeft - b.offsetWidth) + 'px'; };
  let loadTried = false;
  const render = () => {
    const list = (inv || []).filter((i) => filter === 'all' || (filter === 'sold' ? i.status === 'sold' : i.status !== 'sold'));
    $('#iv-list', scr).innerHTML = !inv ? (loadTried ? `<div class="empty"><div class="empty-ic">${icon('info')}</div><b>לא הצלחתי לטעון את המלאי</b><span>בדקו חיבור לאינטרנט ונסו שוב</span><button class="btn soft" style="margin-top:12px" id="iv-retry">נסו שוב</button></div>` : '<div class="skeleton"></div><div class="skeleton"></div>') : list.length ? `<div class="group">${list.map((i) => `
      <div class="row-item inv-row" data-id="${esc(i.id)}">
        <div class="inv-thumb">${i.image ? `<img src="${esc(i.image)}" alt="" loading="lazy">` : esc(i.emoji || EMOJI[i.type] || '📦')}</div>
        <div class="ri-main"><div class="ri-title ellip">${esc(i.name)}</div><div class="ri-sub">${money(i.price)}${i.condition ? ' · ' + esc(i.condition) : ''}${i.added ? ' · ' + esc(i.added) : ''}</div></div>
        <button class="st-chip ${STATUS[i.status]?.[1] || ''}" data-st="${esc(i.id)}">${STATUS[i.status]?.[0] || esc(i.status)}</button>
      </div>`).join('')}</div><p class="fine">לחיצה על הסטטוס: זמין ← שמור ← נמכר (מתעדכן מיד) · לחיצה על פריט לעריכה</p>`
      : `<div class="empty"><div class="empty-ic">${icon('bag')}</div><b>אין פריטים כאן</b><span>הוסיפו מכשיר בכפתור למטה</span></div>`;
    onChange && onChange();
  };
  const reload = () => loadInventory().then(() => { loadTried = true; render(); });
  reload(); render(); requestAnimationFrame(moveThumb);
  scr.addEventListener('screen:show', reload);
  scr.addEventListener('click', async (e) => {
    const f = e.target.closest('[data-f]'); if (f) { filter = f.dataset.f; $$('#iv-seg button', scr).forEach((b) => b.classList.toggle('on', b === f)); moveThumb(); render(); haptic.select(); return; }
    const st = e.target.closest('[data-st]');
    if (st) {
      e.stopPropagation();
      const it = inv.find((i) => String(i.id) === st.dataset.st); if (!it) return;
      const next = { available: 'reserved', reserved: 'sold', sold: 'available' }[it.status] || 'available';
      st.disabled = true; haptic.select();
      try { await shopPost({ action: 'status', id: it.id, status: next }); } catch (er) { toast(er.message); }
      render(); return;
    }
    const row = e.target.closest('[data-id]'); if (row) { openEditor(inv.find((i) => String(i.id) === row.dataset.id), render); return; }
    if (e.target.closest('#iv-retry')) { loadTried = false; render(); reload(); return; }
    if (e.target.closest('#iv-new')) { openEditor(null, render); return; }
    if (e.target.closest('#iv-quick')) { openQuickAdd(); return; }
  });
}

// ── עריכת / הוספת פריט (כל השדות) — נשמר ומתפרסם מיד ──
function openEditor(item, onSave) {
  const isNew = !item;
  const it = item ? { ...item } : { type: 'used', condition: 'מעולה', status: 'available', name: '', cost: '', price: '', notes: '', image: '' };
  const photos = Array.isArray(it.images) && it.images.length ? [...it.images] : (it.image ? [it.image] : []);
  const before = JSON.stringify(photos);
  const scr = el(`<section class="has-cta">
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">${isNew ? 'פריט חדש' : 'עריכת פריט'}</div>
      <div class="actions">${isNew ? '' : `<button class="icon-btn" id="ed-del" aria-label="מחק" style="color:var(--bad)">${icon('trash')}</button>`}</div></div>
      <h1 class="large-title">${isNew ? 'פריט חדש' : 'עריכת פריט'}</h1></header>
    <div class="scroll"><div class="section" style="margin-top:4px">
      <div id="ed-photos"></div>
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
    <div class="cta-bar"><button class="btn primary big" id="ed-save">${isNew ? 'פרסום בחנות' : 'שמירה ופרסום'}</button></div>
  </section>`);
  push(scr);
  const calc = () => {
    const cost = parseFloat($('#ed-cost', scr).value) || 0;
    if (!cost) { $('#ed-calc', scr).textContent = 'מזינים עלות — המחיר מחושב אוטומטית (אפשר גם לשנות ידנית)'; return; }
    const price = (it.type === 'service' || it.type === 'part') ? cost + LABOR : cost;
    $('#ed-price', scr).value = price;
    $('#ed-calc', scr).textContent = (it.type === 'service' || it.type === 'part') ? `עלות ₪${cost} + עבודה ₪${LABOR} = ₪${price}` : `מחיר מכירה: ₪${price}`;
  };
  if (isNew) calc();
  photoField($('#ed-photos', scr), photos);
  $('#ed-cost', scr).addEventListener('input', calc);
  scr.addEventListener('click', async (e) => {
    const t = e.target.closest('[data-t]'); if (t) { it.type = t.dataset.t; $$('#ed-type .chip', scr).forEach((x) => x.classList.toggle('on', x === t)); haptic.select(); calc(); return; }
    const c = e.target.closest('[data-c]'); if (c) { it.condition = c.dataset.c; $$('#ed-cond .chip', scr).forEach((x) => x.classList.toggle('on', x === c)); haptic.select(); return; }
    const s = e.target.closest('[data-s]'); if (s) { it.status = s.dataset.s; $$('#ed-st .chip', scr).forEach((x) => x.classList.toggle('on', x === s)); haptic.select(); return; }
    if (e.target.closest('#ed-del')) {
      if (!(await confirmSheet('למחוק את הפריט?', it.name, 'מחיקה', true))) return;
      try { await shopPost({ action: 'delete', id: it.id }); } catch (er) { toast(er.message); return; }
      haptic.medium(); onSave && onSave(); scr.querySelector('[data-back]').click(); toast('נמחק מהחנות'); return;
    }
    if (e.target.closest('#ed-save')) {
      const err = $('#ed-err', scr), btn = $('#ed-save', scr);
      it.name = $('#ed-name', scr).value.trim();
      it.cost = parseFloat($('#ed-cost', scr).value) || 0;
      it.price = parseFloat($('#ed-price', scr).value) || 0;
      it.notes = $('#ed-notes', scr).value.trim();
      if (!it.name) { err.textContent = 'נא להזין שם מוצר'; haptic.warn(); return; }
      if (!(it.price > 0)) { err.textContent = 'נא להזין מחיר תקין'; haptic.warn(); return; }
      const item = { id: it.id, type: it.type, name: it.name, price: it.price, cost: it.cost, condition: it.condition, status: it.status, notes: it.notes };
      err.textContent = ''; btn.disabled = true; btn.textContent = 'מפרסם…';
      try { await shopPost({ action: isNew ? 'add' : 'update', item, images: (isNew || JSON.stringify(photos) !== before) ? photos : undefined }); }
      catch (er) { err.textContent = er.message; haptic.warn(); btn.disabled = false; btn.textContent = isNew ? 'פרסום בחנות' : 'שמירה ופרסום'; return; }
      haptic.success(); onSave && onSave();
      scr.querySelector('[data-back]').click();
      toast(isNew ? 'פורסם בחנות ✓' : 'נשמר ופורסם ✓', 'ok');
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


export async function refreshAdminFlag() { await checkStatus(); return account.admin; }
