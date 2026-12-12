// כל המסכים של האפליקציה (חוץ מה-AI)
import { CONFIG } from './config.js';
import { VERSION } from './version.js';
import { DB, onData } from './data.js';
import { cart, cartButton } from './cart.js';
import { themeButton } from './theme.js';
import { openAdmin, openQuickAdd, openAdminLogin } from './admin.js';
import { account, xpList } from './api.js';
import { openAuth, confirmLogout, confirmDelete } from './account.js';
import { haptic, openExternal, share, storage, copyText, platform } from './native.js';
import { el, esc, money, icon, toast, openSheet, push, showTab, tabEl, debounce, $, $$ } from './ui.js';

const WA = (text) => `https://wa.me/${CONFIG.whatsapp}?text=${encodeURIComponent(text)}`;
const TG = () => `https://t.me/${CONFIG.telegramBot}`;
const WAZE = () => `https://waze.com/ul?q=${encodeURIComponent(CONFIG.address)}&navigate=yes`;
const BOT = (t = 'שלום') => `https://wa.me/${CONFIG.whatsappBot}?text=${encodeURIComponent(t)}`;
const wordmark = () => `<img class="wordmark light-only" src="img/wordmark-black.png" alt="Xpressphone INC"><img class="wordmark dark-only" src="img/wordmark-white.png" alt="Xpressphone INC">`;

function rootBar(title, { logo = false, sub = '' } = {}) {
  return `<header class="appbar">
    <div class="row">${logo ? '<img class="wordmark glow" src="img/logo-glow.png" alt="Xpressphone INC">' : '<span></span>'}<div class="mini">${logo ? '' : esc(title)}</div><div class="actions">${themeButton()}${cartButton()}</div></div>
    ${logo ? '' : `<h1 class="large-title">${esc(title)}</h1>${sub ? `<p class="subtitle">${esc(sub)}</p>` : ''}`}
  </header>`;
}
function pushBar(title, { large = true, actions = '' } = {}) {
  return `<header class="appbar">
    <div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">${esc(title)}</div><div class="actions">${actions}</div></div>
    ${large ? `<h1 class="large-title">${esc(title)}</h1>` : ''}
  </header>`;
}

// פעולות גלובליות (data-go)
document.addEventListener('click', (e) => {
  const g = e.target.closest('[data-go]');
  if (!g) return;
  const v = g.dataset.go;
  haptic.tap();
  if (v === 'wa') openExternal(WA('שלום, אשמח לעזרה 🙂'));
  else if (v === 'call') openExternal('tel:' + CONFIG.phone);
  else if (v === 'tg') openExternal(TG());
  else if (v === 'waze') openExternal(WAZE());
  else if (v === 'wabot') openExternal(BOT('שלום'));
  else if (v === 'coupon') openExternal(BOT('קופון'));
  else if (v === 'book') openBooking();
  else if (v === 'pay') openPayment();
  else if (v === 'stories') openStories();
  else if (v === 'school') openSchool();
  else if (v === 'bot') openBot();
  else if (v === 'about') openAbout();
  else if (v === 'privacy') openPrivacy();
  else if (v === 'bookings') openMyBookings();
  else if (v === 'admin') openAdmin();
  else if (v === 'quickadd') openQuickAdd();
  else if (v === 'promo') openPromo();
  else if (v === 'others') openOthers();
  else if (v === 'site') openExternal(CONFIG.siteUrl, { inApp: true });
  else if (v.startsWith('tab:')) showTab(v.slice(4));
});

/* ═════════════ בית ═════════════ */
// תמונות מתחלפות בראש מסך הבית
let heroIdx = 0;
setInterval(() => {
  const slides = document.querySelectorAll('.hero-slides .hero-bg');
  if (!slides.length || document.hidden) return;
  const home = slides[0].closest('.screen');
  if (home && home.hidden) return;
  heroIdx = (heroIdx + 1) % slides.length;
  slides.forEach((el, i) => el.classList.toggle('on', i === heroIdx));
  document.querySelectorAll('.hero-dots i').forEach((el, i) => el.classList.toggle('on', i === heroIdx));
}, 4500);

export function homeScreen() {
  const s = el(`<section>${rootBar('Xpressphone', { logo: true })}<div class="scroll"></div></section>`);
  const sc = $('.scroll', s);
  const render = () => {
    const used = DB.shop.used.slice(0, 8);
    const g = DB.gallery;
    sc.innerHTML = `
    <div class="hero">
      <div class="hero-slides">${g.map((p, i) => `<div class="hero-bg${i === heroIdx % g.length ? ' on' : ''}" style="background-image:url(${p.src})"></div>`).join('')}</div>
      <div class="hero-dots">${g.map((_, i) => `<i class="${i === heroIdx % g.length ? 'on' : ''}"></i>`).join('')}</div>
      <span class="pill"><i></i> מעבדת תיקונים · ${esc(CONFIG.area)}</span>
      <h1>תיקון מהיר.<br>עבודה נקייה.</h1>
      <p>מעל 15 שנות ניסיון · ציוד מעבדה מקצועי · משלמים רק אחרי שזה עובד</p>
      <button class="btn white big" data-go="book">${icon('wrench')} הזמנת תיקון</button>
    </div>
    <div class="quick">
      <button class="qa wa" data-go="wa"><span class="bub">${icon('chat')}</span>וואטסאפ</button>
      <button class="qa call" data-go="call"><span class="bub">${icon('phone')}</span>חיוג</button>
      <button class="qa tg" data-go="tg"><span class="bub">${icon('send')}</span>טלגרם</button>
      <button class="qa nav" data-go="wabot"><span class="bub">${icon('bot')}</span>בוט חכם</button>
    </div>
    <div class="section">
      <button class="search search-fake" id="h-search">${icon('search')}<span>כמה עולה לתקן? חפשו דגם…</span></button>
    </div>
    <div class="section">
      <div class="stats">
        <div class="stat"><b dir="ltr">15+</b><span>שנות ניסיון</span></div>
        <div class="stat"><b>3</b><span>חודשי אחריות</span></div>
        <div class="stat"><b>24h</b><span>זמן תגובה</span></div>
        <div class="stat"><b>100%</b><span>תיקון לפני תשלום</span></div>
      </div>
    </div>
    <div class="section">
      <button class="bot-coupon pressable" data-go="coupon">
        <span class="bc-badge">₪50</span>
        <span class="bc-txt"><b>קופון ₪50 הנחה מהבוט</b>
          <small>שולחים לבוט את המילה "קופון" ← מקבלים קוד אישי ← מזינים אותו בעגלה</small>
          <small class="bc-fine">בקנייה מעל ₪${CONFIG.minCouponTotal} · הבוט: <span dir="ltr" style="white-space:nowrap">${CONFIG.whatsappBotDisplay}</span></small></span>
        ${icon('chev')}
      </button>
    </div>
    <div class="section ai-promo pressable" data-go="tab:ai">
      <div class="orb sm"><i></i><i></i><i></i>${icon('spark')}</div>
      <div><b>העוזר החכם — AI</b><span>צלמו תקלה וקבלו הסבר מיידי · 24/7</span></div>
      ${icon('chev')}
    </div>
    <div class="section">
      <div class="sec-head"><h3>המחירון שלנו</h3><button data-go="tab:repairs">מחירון מלא</button></div>
      <div class="hscroll">${XP_GROUPS.map((g) => `
        <button class="card svc pressable" data-grp="${g.id}"><span class="e">${g.icon}</span><b>${esc(g.label)}</b><span class="p">לפי מק״ט</span></button>`).join('')}
      </div>
    </div>
    ${used.length ? `<div class="section">
      <div class="sec-head"><h3>יד 2 במלאי</h3><button data-shop="used">הכל</button></div>
      <div class="hscroll">${used.map((p) => prodCard(p, 'used', 'used-card')).join('')}</div>
    </div>` : ''}
    <div class="section">
      <div class="sec-head"><h3>מהמעבדה</h3><button data-go="stories">סיפורים</button></div>
      <div class="hscroll">${g.map((p, i) => `<button class="photo pressable" data-photo="${i}"><img src="${p.src}" alt="${esc(p.caption)}" loading="lazy"><span>${esc(p.caption)}</span></button>`).join('')}</div>
    </div>
    <div class="section">
      <div class="sec-head"><h3>מהמאגר הטכנולוגי</h3><button data-go="stories">הכל</button></div>
      <div class="stories-col">${DB.stories.slice(0, 2).map(storyCard).join('')}</div>
    </div>
    <div class="section">
      <div class="card cta-card">
        <h3>רוצים לתאם תיקון?</h3>
        <p>בדרך כלל עונים תוך שעות ספורות.</p>
        <div class="pay-row"><button class="btn wa" data-go="wa">${icon('chat')} וואטסאפ</button><button class="btn soft" data-go="call">${icon('phone')} ${CONFIG.phoneDisplay}</button></div>
        <button class="btn soft big" data-go="waze" style="margin-top:10px">${icon('pin')} ${esc(CONFIG.address)} · ניווט</button>
      </div>
    </div>
    <div class="app-ver">גרסה ${VERSION.name}${VERSION.date ? ' · ' + VERSION.date : ''}</div>`;
  };
  render();
  onData(render);
  s.addEventListener('click', (e) => {
    if (e.target.closest('#h-search')) { showTab('repairs'); setTimeout(() => $('#r-q', tabEl('repairs'))?.focus(), 60); return; }
    const gr = e.target.closest('[data-grp]'); if (gr) { showTab('repairs'); setTimeout(() => tabEl('repairs')._setGroup?.(gr.dataset.grp), 30); return; }
    const sh = e.target.closest('[data-shop]'); if (sh) { showTab('shop'); tabEl('shop')._setSeg?.(sh.dataset.shop); return; }
    const ph = e.target.closest('[data-photo]'); if (ph) { lightbox(DB.gallery, +ph.dataset.photo); return; }
    const st = e.target.closest('[data-story]'); if (st) { openStory(DB.stories.find((x) => x.id === st.dataset.story)); return; }
    const pr = e.target.closest('[data-prod]'); if (pr) { productSheet(findProd(pr.dataset.kind, pr.dataset.prod), pr.dataset.kind); return; }
    const ad = e.target.closest('[data-add]'); if (ad) { e.stopPropagation(); const p = findProd(ad.dataset.kind, ad.dataset.add); cart.add({ id: p.id, name: p.name, price: p.price, emoji: p.icon || p.emoji || '📱' }); }
  });
  return s;
}

/* ═════════════ מחירון (Total Phone × 3 לפי מק"ט, מתעדכן אוטומטית) ═════════════ */
const XP_GROUPS = [
  { id: 'parts', label: 'תיקונים', icon: '🛠' },
  { id: 'lab', label: 'ציוד למעבדה', icon: '🔬' },
  { id: 'acc', label: 'אביזרים', icon: '🎧' },
  { id: 'devices', label: 'מכשירים', icon: '📱' },
];
const XP_LAB = /מדבק|דבק|ברגים|בורג|קיט|ערכת|שבלונ|בדיל|פלאקס|משחת|שעוות|טייפ|קפטון|כפפ|פינצט|מברג|סכין|תער|ספוג|אלכוהול|נוזל|מנקה|ניקוי|מזרק|מגנט|כלי|עמדת|ספק כוח|מיקרוסקופ|מפריד|חימום|מכונ|תבנית|מסגרת למינציה|למינציה|OCA|פוליגון/i;
const XP_REPAIR = /תצוגה|מסך|טאץ|סולל|שקע|טעינה|מצלמ|עדשה|עדשת|גב |גב$|זכוכית|רמקול|אפרכסת|מיקרופון|כפתור|פלט|מגירת|רטט|ויברצ|חיישן|פייס|face|אנטנה|לוח|מקלדת|LCD|OLED|display|battery|camera/i;
const xpGroup = (cat = '', name = '') => cat === 'כלי מעבדה' ? 'lab' : cat === 'אביזרים' ? 'acc' : /^מכשירי|^טאבלטים$/.test(cat) ? 'devices' : XP_LAB.test(name) ? 'lab' : XP_REPAIR.test(name + ' ' + cat) ? 'parts' : 'lab';
const xpRepairName = (n = '') => (/^(החלפת|תיקון)/.test(n) ? n : 'החלפת ' + n);
const xpIcon = (cat = '') => /מסכי/.test(cat) ? '📱' : /סוללות/.test(cat) ? '🔋' : /כלי מעבדה/.test(cat) ? '🔬' : /פלטים|שקעים/.test(cat) ? '🔌' : /אביזרים/.test(cat) ? '🎧' : /מכשירי|טאבלטים/.test(cat) ? '📲' : '🔧';
const XP_SYN = [['iphone', 'אייפון', 'איפון', 'אפל', 'apple'], ['ipad', 'אייפד', 'איפד'], ['samsung', 'סמסונג', 'סאמסונג', 'galaxy', 'גלקסי'], ['xiaomi', 'שיאומי', 'שיומי'], ['redmi', 'רדמי'], ['pixel', 'פיקסל', 'גוגל', 'google'], ['screen', 'מסך', 'מסכים', 'מסכי', 'תצוגה', 'display', 'lcd'], ['battery', 'סוללה', 'סוללות'], ['back', 'גב', 'מכסה'], ['camera', 'מצלמה'], ['charging', 'טעינה', 'שקע'], ['flex', 'פלט'], ['pro', 'פרו'], ['max', 'מקס'], ['mini', 'מיני'], ['plus', 'פלוס'], ['ultra', 'אולטרה']];
const XP_ALT = {}; XP_SYN.forEach((g) => g.forEach((w) => (XP_ALT[w] = g)));
const xpNorm = (s) => String(s || '').toLowerCase().replace(/[״"׳']/g, '').replace(/יי/g, 'י').replace(/וו/g, 'ו').replace(/(\d)\s*(pro|plus|max|mini|פרו|פלוס|מקס|מיני)/g, '$1 $2').replace(/([a-z])(\d)/g, '$1 $2').replace(/(\d)([a-z])/g, '$1 $2');
function xpSearch(items, q) {
  const ws = xpNorm(q).split(/[\s,./\-()]+/).filter(Boolean).map((w) => {
    const o = new Set([w, ...(XP_ALT[w] || [])]);
    const bare = w.replace(/^(?:[והבלמשכ]|של)(?=.{2,})/, '');
    if (bare !== w) { o.add(bare); (XP_ALT[bare] || []).forEach((x) => o.add(x)); }
    return [...o];
  });
  if (!ws.length) return items;
  return items.filter((i) => {
    const hay = i._s || (i._s = ' ' + xpNorm(`${i.name} ${i.type} ${i.cat} ${i.sku}`) + ' ');
    return ws.every((opts) => opts.some((o) => (/^\d+$/.test(o) ? new RegExp('(^|[^0-9])' + o + '([^0-9]|$)').test(hay) : hay.includes(o))));
  });
}
let XP = null, XPAt = 0, XPToken = null;
async function loadXP() {
  if (XP && XPToken === account.token && Date.now() - XPAt < 5 * 60 * 1000) return XP;
  XP = await xpList(); XPAt = Date.now(); XPToken = account.token;
  return XP;
}

export function repairsScreen() {
  let group = 'parts', q = '', shown = 60;
  const s = el(`<section>${rootBar('מחירון תיקונים', { sub: 'מחירי תיקון לפי דגם, ציוד, אביזרים ומכשירים · מתעדכן אוטומטית' })}
    <div class="sticky-tools">
      <div class="search-wrap"><label class="search">${icon('search')}<input id="r-q" type="search" placeholder="חיפוש דגם, חלק או מק״ט · מסך A52, סוללה אייפון 13…" autocomplete="off"><button class="clear" id="r-clear" hidden>${icon('x')}</button></label></div>
      <div class="chips" id="r-chips">${XP_GROUPS.map((g) => `<button class="chip${g.id === group ? ' on' : ''}" data-g="${g.id}">${g.icon} ${esc(g.label)}</button>`).join('')}</div>
    </div>
    <div class="scroll" id="r-scroll">${group === 'parts' ? servicesBlock() : ''}<div class="empty"><b>טוען את המחירון…</b></div></div></section>`);
  const sc = $('#r-scroll', s);
  let data = null;
  const render = () => {
    if (!data) return;
    const rows = q ? xpSearch(data.items, q) : data.items.filter((i) => xpGroup(i.cat, i.name) === group);
    let html = '';
    if (!q && group === 'parts') html += servicesBlock();
    if (data.admin) html += `<div class="section" style="margin-top:12px"><div class="notice">${icon('info')}<span>👑 מנהל: מוצג גם מחיר Total Phone והמלאי שלך. ניהול מלאי ומדבקות: expresphone.com/stock</span></div></div>`;
    if (!rows.length) {
      html += `<div class="empty"><div class="empty-ic">${icon('search')}</div><b>לא מצאנו את הפריט</b><span>שלחו לנו הודעה ונחזור עם מחיר</span>
        <button class="btn wa" style="margin-top:14px" data-askprice>${icon('chat')} שאלו על מחיר</button></div>`;
    } else {
      html += `<div class="count-line">${rows.length.toLocaleString('he-IL')} פריטים${q ? ' בכל המחירון' : ''}</div>`;
      const byCat = {};
      rows.slice(0, shown).forEach((r) => ((byCat[r.cat] ||= []).push(r)));
      Object.entries(byCat).forEach(([cat, items]) => {
        html += `<div class="series-title">${xpIcon(cat)} ${esc(group === 'parts' && !q ? cat.replace(/^חלקי /, 'תיקוני ').replace(/^פירוקים$/, 'מסכים מקוריים (פירוק)') : cat)}</div>
          <div class="section" style="margin-top:0"><div class="grid2">${items.map((r) => {
            const rp = xpGroup(r.cat, r.name) === 'parts';
            const nm = rp && !(q && group !== 'parts') ? xpRepairName(r.name) : r.name;
            const pic = r.img ? `<img src="${esc(r.img)}" alt="" loading="lazy" style="object-fit:contain;background:#fff" onerror="this.replaceWith(Object.assign(document.createElement('span'),{textContent:'${xpIcon(r.cat)}'}))">` : `<span>${xpIcon(r.cat)}</span>`;
            const sub = rp ? (r.inStock ? 'כולל חלק ועבודה' : 'כולל חלק ועבודה · החלק בהזמנה') : `${r.type ? r.type + ' · ' : ''}${r.inStock ? 'במלאי' : 'אזל מהמלאי'}`;
            return `<div class="card prod pressable" data-sku="${esc(r.sku)}">
              <div class="pimg">${pic}</div>
              <div class="pbody"><div class="pname">${esc(nm)}</div><div class="psub">${esc(rp && r.type ? r.type + ' · ' + sub : sub)}</div>${data.admin ? `<div class="psub">TP ${money(r.tpPrice)} · שלי ${r.mine || 0}</div>` : ''}
              <div class="pfoot"><span class="price">${money(r.price)}</span>${r.inStock || rp ? `<button class="add" data-xpadd="${esc(r.sku)}" aria-label="הוסף לעגלה">${icon('plus')}</button>` : ''}</div></div>
            </div>`;
          }).join('')}</div></div>`;
      });
      if (rows.length > shown) html += `<div class="section"><button class="btn soft big" data-more>הצג עוד</button></div>`;
    }
    sc.innerHTML = html;
  };
  const setGroup = (g) => {
    group = g; shown = 60; haptic.select();
    $$('#r-chips .chip', s).forEach((c) => c.classList.toggle('on', c.dataset.g === g));
    render(); sc.scrollTop = 0;
  };
  s._setGroup = (g) => { showTab('repairs'); setGroup(g); };
  s._setBrand = () => showTab('repairs');
  const load = () => loadXP().then((d) => { data = d; render(); }).catch(() => {
    sc.innerHTML = (group === 'parts' ? servicesBlock() : '') + `<div class="empty"><b>המחירון לא נטען</b><span>בדקו חיבור לאינטרנט</span><button class="btn soft" style="margin-top:14px" data-retry>נסו שוב</button></div>`;
  });
  load();
  account.onChange(() => { XP = null; load(); });
  const inp = $('#r-q', s);
  inp.addEventListener('input', debounce(() => { q = inp.value.trim(); shown = 60; $('#r-clear', s).hidden = !q; render(); sc.scrollTop = 0; }, 150));
  $('#r-clear', s).onclick = (e) => { e.preventDefault(); inp.value = ''; q = ''; $('#r-clear', s).hidden = true; render(); };
  s.addEventListener('click', (e) => {
    const c = e.target.closest('[data-g]'); if (c) { setGroup(c.dataset.g); return; }
    if (e.target.closest('[data-more]')) { shown += 60; render(); return; }
    if (e.target.closest('[data-retry]')) { load(); return; }
    const sv = e.target.closest('[data-svc]'); if (sv) { const v = labServices()[+sv.dataset.svc]; cart.add({ id: 'svc-' + v.name, name: v.name, price: v.price, emoji: v.emoji }); return; }
    const xa = e.target.closest('[data-xpadd]'); if (xa && data) { e.stopPropagation(); const it = data.items.find((x) => x.sku === xa.dataset.xpadd); if (it) { const rp = xpGroup(it.cat, it.name) === 'parts'; const n = (rp ? xpRepairName(it.name) : it.name) + (it.type ? ' (' + it.type + ')' : ''); cart.add({ id: 'xp' + it.sku, name: `${n} · מק״ט ${it.sku}`, price: it.price, emoji: xpIcon(it.cat) }); } return; }
    const r = e.target.closest('[data-sku]'); if (r && data) { const it = data.items.find((x) => x.sku === r.dataset.sku); if (it) itemSheet(it, data.admin); return; }
    if (e.target.closest('[data-askprice]')) openExternal(WA(`שלום, אשמח לקבל מחיר: ${inp.value}`));
  });
  return s;
}

// Lab services (repair price list on the site: expresphone.com/repairs.html), each with its own add-to-cart.
function labServices() {
  const out = [];
  (DB.repairs?.services || []).forEach((v) => {
    if (/העברת נתונים/.test(v.name)) {
      out.push({ emoji: v.emoji, name: 'העברת נתונים (ללא היסטוריית WhatsApp)', price: 299, note: 'כל התמונות, אנשי הקשר והקבצים' });
      out.push({ emoji: v.emoji, name: 'העברת נתונים כולל היסטוריית WhatsApp', price: 399, note: 'כולל כל השיחות בוואטסאפ' });
    } else out.push({ emoji: v.emoji, name: v.name, price: v.price, note: v.note, label: v.label });
  });
  const rank = (n) => ['העברת נתונים', 'חיישן', 'שקע', 'רמקול', 'קורוזיה'].findIndex((k) => n.includes(k));
  return out.sort((x, y) => rank(x.name) - rank(y.name) || 0);
}
const svcImg = (n) => (/WhatsApp/.test(n) && /כולל/.test(n) ? 'data-wa' : /העברת נתונים/.test(n) ? 'data' : /חיישן/.test(n) ? 'sensor' : /שקע/.test(n) ? 'charging' : /רמקול|מסרק/.test(n) ? 'speaker' : 'water');
const svcShort = (n) => (/WhatsApp/.test(n) && /כולל/.test(n) ? 'העברת נתונים + WhatsApp' : /העברת נתונים/.test(n) ? 'העברת נתונים' : n.replace(/^החלפת /, '').replace(' / ', '/'));
function servicesBlock() {
  const list = labServices();
  if (!list.length) return '';
  return `<div class="section" style="margin-top:12px"><div class="svc-box" style="border:2px solid var(--accent, #00d4ff);border-radius:18px;padding:12px 10px 6px;background:rgba(0,212,255,.06)">
    <div class="series-title" style="margin:0 6px 8px">🛠 תיקונים נפוצים</div>
    <div style="display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;padding:0 2px 6px">${list.map((v, i) => `
      <div class="card" style="padding:8px 6px;display:flex;flex-direction:column;align-items:center;text-align:center;gap:4px">
        <img src="img/svc/${svcImg(v.name)}.svg" alt="" width="44" height="44" style="width:44px;height:44px;border-radius:11px">
        <div style="font-size:12px;font-weight:700;line-height:1.25;min-height:30px">${esc(svcShort(v.name))}</div>
        <div class="price" style="font-size:13px">${v.label && /–/.test(v.label) ? 'מ־' : ''}${money(v.price)}</div>
        <button class="add" data-svc="${i}" aria-label="הוספה לעגלה" style="width:30px;height:30px">${icon('plus')}</button>
      </div>`).join('')}</div></div></div>
    <div class="series-title">🔧 כל התיקונים לפי דגם</div>`;
}

function itemSheet(r, admin) {
  const name = `${r.name}${r.type ? ' (' + r.type + ')' : ''}`;
  const sh = openSheet(`
    <header class="sheet-head"><span class="tag accent">${xpIcon(r.cat)} ${esc(r.cat)}</span><button class="icon-btn" data-close>${icon('x')}</button></header>
    ${r.img ? `<img src="${esc(r.img)}" alt="" style="display:block;max-width:100%;max-height:180px;margin:0 auto 10px;border-radius:12px;background:#fff;object-fit:contain">` : ''}
    <div class="detail-title">${esc(name)}</div>
    <div class="detail-price">${money(r.price)} <small>כולל מע"מ</small></div>
    <div class="kv">
      <div><span>מק״ט</span><span dir="ltr">${esc(r.sku)}</span></div>
      <div><span>מלאי</span><span>${r.inStock ? 'במלאי' : 'אזל מהמלאי'}</span></div>
      ${admin ? `<div><span>מחיר Total Phone</span><span>${money(r.tpPrice)} · ${r.tpStock ? 'במלאי אצלם' : 'אזל אצלם'}</span></div><div><span>המלאי שלי</span><span>${r.mine || 0}</span></div>` : ''}
    </div>
    <div class="sheet-actions">
      ${xpGroup(r.cat, r.name) === 'parts' ? `<button class="btn primary big" id="rs-book">${icon('wrench')} הזמנת תיקון</button>` : ''}
      <div class="pay-row">${r.inStock ? `<button class="btn soft" id="rs-cart">${icon('cart')} לעגלה</button>` : ''}<button class="btn wa" id="rs-ask">${icon('chat')} שאלה</button></div>
    </div>`);
  $('#rs-book', sh.el)?.addEventListener('click', () => { sh.close(); openBooking({ device: r.name, problem: /סולל/.test(r.cat + r.name) ? 'battery' : /מסכי/.test(r.cat) ? 'screen' : 'other', note: `${name} · מק״ט ${r.sku} · ${money(r.price)}` }); });
  $('#rs-cart', sh.el)?.addEventListener('click', () => { cart.add({ id: 'xp' + r.sku, name: `${name} · מק״ט ${r.sku}`, price: r.price, emoji: xpIcon(r.cat) }); sh.close(); });
  $('#rs-ask', sh.el).onclick = () => openExternal(WA(`שלום, לגבי ${name} · מק״ט ${r.sku} — ${money(r.price)}`));
}

/* ═════════════ חנות ═════════════ */
function findProd(kind, id) {
  if (kind === 'used') return DB.shop.used.find((p) => p.id === id);
  if (kind === 'new') return DB.shop.new.find((p) => p.id === id);
  return DB.gadgets.items[+id];
}
function prodCard(p, kind, cls = '', idx) {
  const id = kind === 'gadget' ? idx : p.id;
  const img = p.image ? `<img src="${esc(p.image)}" alt="" loading="lazy">` : `<span>${esc(p.icon || p.emoji || '📱')}</span>`;
  const tag = (kind === 'used' ? `<span class="tag">${p.status === 'reserved' ? 'שמור' : 'יד 2'}</span>` : kind === 'new' ? '<span class="tag">חדש</span>' : '')
    + ((p.images || []).length > 1 ? `<span class="pcount">📷 ${p.images.length}</span>` : '');
  const sub = kind === 'used' ? [p.condition && 'מצב ' + p.condition, p.notes].filter(Boolean).join(' · ') : kind === 'new' ? (p.sub || p.warranty.replace('🛡️', '').trim()) : p.cat.replace(/^\S+\s/, '');
  return `<div class="card prod pressable ${cls}" data-prod="${esc(id)}" data-kind="${kind}">
    <div class="pimg">${img}${tag}</div>
    <div class="pbody"><div class="pname">${esc(p.name)}</div><div class="psub">${esc(sub)}</div>
    <div class="pfoot"><span class="price">${money(p.price)}</span><button class="add" data-add="${esc(id)}" data-kind="${kind}" aria-label="הוסף לעגלה">${icon('plus')}</button></div></div>
  </div>`;
}
function productSheet(p, kind) {
  if (!p) return;
  const isG = kind === 'gadget';
  const sh = openSheet(`
    <header class="sheet-head"><span class="tag accent">${kind === 'used' ? 'יד 2' : kind === 'new' ? 'חדש · יבואן רשמי' : esc(p.cat)}</span><button class="icon-btn" data-close>${icon('x')}</button></header>
    ${(p.images || []).length > 1 ? `<div class="gal-strip">${p.images.map((src) => `<img class="big-img" src="${esc(src)}" alt="">`).join('')}</div><div class="gal-dots">${p.images.map((_, i) => `<i class="${i ? '' : 'on'}"></i>`).join('')}</div>` : p.image ? `<img class="big-img" src="${esc(p.image)}" alt="">` : `<div class="big-emoji">${esc(p.icon || p.emoji || '📱')}</div>`}
    <div class="detail-title">${esc(p.name)}</div>
    <div class="detail-price">${money(p.price)} <small>כולל הכל</small></div>
    <div class="kv">
      ${kind === 'used' ? `${p.condition ? `<div><span>מצב</span><span>${esc(p.condition)}</span></div>` : ''}${p.notes ? `<div><span>הערות</span><span>${esc(p.notes)}</span></div>` : ''}<div><span>אחריות</span><span>3 חודשים</span></div>${p.added ? `<div><span>נוסף</span><span>${esc(p.added)}</span></div>` : ''}` : ''}
      ${kind === 'new' ? `<div><span>יבואן</span><span>${esc(p.warranty.replace('🛡️', '').trim())}</span></div>${p.sub ? `<div><span>פרטים</span><span>${esc(p.sub)}</span></div>` : ''}<div><span>הנחה</span><span>50% על תיקון לרוכשי מכשיר</span></div>` : ''}
      ${isG ? `<div><span>קטגוריה</span><span>${esc(p.cat)}</span></div><div><span>משלוח</span><span>עד הבית · ${money(CONFIG.deliveryFee)}</span></div>` : ''}
    </div>
    <div class="sheet-actions">
      <button class="btn primary big" id="ps-add">${icon('cart')} הוספה לעגלה</button>
      <div class="pay-row"><button class="btn wa" id="ps-ask">${icon('chat')} שאלה על המוצר</button><button class="btn soft" id="ps-share">${icon('share')} שיתוף</button></div>
    </div>`);
  const strip = $('.gal-strip', sh.el);
  if (strip) strip.addEventListener('scroll', () => { const i = Math.round(Math.abs(strip.scrollLeft) / strip.clientWidth); $$('.gal-dots i', sh.el).forEach((d, n) => d.classList.toggle('on', n === i)); });
  $('#ps-add', sh.el).onclick = () => { cart.add({ id: kind === 'gadget' ? 'g-' + p.name : p.id, name: p.name, price: p.price, emoji: p.icon || p.emoji || '📱' }); sh.close(); };
  $('#ps-ask', sh.el).onclick = () => openExternal(WA(`שלום, מתעניין/ת ב: ${p.name} (${money(p.price)})`));
  $('#ps-share', sh.el).onclick = () => share({ title: p.name, text: `${p.name} — ${money(p.price)} ב-Xpressphone`, url: CONFIG.siteUrl + '/shop.html' });
}

export function shopScreen() {
  let seg = 'new', q = '', gcat = 'all';
  const s = el(`<section>${rootBar('חנות', { sub: 'מכשירים חדשים, יד 2 ואביזרים · משלוח עד הבית' })}
    <div class="sticky-tools">
      <div class="search-wrap" style="padding-bottom:10px"><div class="segmented" id="s-seg"><span class="thumb"></span>
        <button data-seg="new" class="on">מכשירים</button><button data-seg="used">יד 2</button><button data-seg="gadgets">אביזרים</button></div></div>
      <div class="search-wrap"><label class="search">${icon('search')}<input id="s-q" type="search" placeholder="חיפוש מוצר…" autocomplete="off"></label></div>
      <div class="chips" id="s-cats" hidden></div>
    </div>
    <div class="scroll" id="s-scroll"></div></section>`);
  const sc = $('#s-scroll', s);
  const cats = DB.gadgets.cats;
  $('#s-cats', s).innerHTML = `<button class="chip on" data-c="all">הכל</button>` + cats.map((c) => `<button class="chip" data-c="${esc(c)}">${esc(c)}</button>`).join('');
  const match = (n) => !q || n.toLowerCase().includes(q.toLowerCase());
  const render = () => {
    let html = '';
    if (seg === 'new') {
      const list = DB.shop.new.filter((p) => match(p.name));
      const secs = {}; list.forEach((p) => ((secs[p.section] ||= []).push(p)));
      html = Object.entries(secs).map(([t, ps]) => `<div class="section"><div class="sec-head"><h3>${esc(t)}</h3></div><div class="grid2">${ps.map((p) => prodCard(p, 'new')).join('')}</div></div>`).join('');
      if (list.length) html = `<div class="section"><div class="banner">${icon('tag')}<span><b>50% הנחה</b> על העברת נתונים לכל רוכש מכשיר · יבואן רשמי</span></div></div>` + html;
    } else if (seg === 'used') {
      const list = DB.shop.used.filter((p) => match(p.name));
      const add = account.admin ? `<div class="section"><button class="btn primary big" data-go="quickadd" style="width:100%">${icon('plus')} 📸 העלאת מכשיר יד 2</button></div>` : '';
      html = add + (list.length ? `<div class="section"><div class="banner">${icon('shield')}<span>כל מכשיר יד 2 נבדק במעבדה · <b>3 חודשי אחריות</b></span></div></div>
        <div class="section"><div class="grid2">${list.map((p) => prodCard(p, 'used')).join('')}</div></div>` : '');
    } else {
      const list = DB.gadgets.items.map((p, i) => [p, i]).filter(([p]) => (gcat === 'all' || p.cat === gcat) && match(p.name));
      const secs = {}; list.forEach(([p, i]) => ((secs[p.cat] ||= []).push([p, i])));
      html = Object.entries(secs).map(([t, ps]) => `<div class="section"><div class="sec-head"><h3>${esc(t)}</h3><span class="muted" style="font-size:13px">${ps.length}</span></div><div class="grid2">${ps.map(([p, i]) => prodCard(p, 'gadget', '', i)).join('')}</div></div>`).join('');
    }
    sc.innerHTML = html || `<div class="empty"><div class="empty-ic">${icon('search')}</div><b>לא נמצאו מוצרים</b><span>נסו חיפוש אחר או שאלו אותנו</span></div>`;
  };
  const moveThumb = () => {
    const b = $(`#s-seg [data-seg="${seg}"]`, s), t = $('#s-seg .thumb', s);
    if (!b.offsetWidth) return requestAnimationFrame(moveThumb);
    t.style.width = b.offsetWidth + 'px'; t.style.insetInlineStart = (b.parentNode.offsetWidth - b.offsetLeft - b.offsetWidth) + 'px';
  };
  const setSeg = (v) => {
    seg = v; haptic.select();
    $$('#s-seg button', s).forEach((b) => b.classList.toggle('on', b.dataset.seg === v));
    $('#s-cats', s).hidden = v !== 'gadgets';
    moveThumb(); render(); sc.scrollTop = 0;
  };
  s._setSeg = setSeg;
  s.addEventListener('screen:show', moveThumb);
  window.addEventListener('resize', moveThumb);
  render(); requestAnimationFrame(moveThumb);
  onData(render);
  account.onChange(() => { if (seg === 'used') render(); });
  $('#s-q', s).addEventListener('input', debounce((e) => { q = e.target.value.trim(); render(); }, 120));
  s.addEventListener('click', (e) => {
    const sg = e.target.closest('[data-seg]'); if (sg) { setSeg(sg.dataset.seg); return; }
    const c = e.target.closest('[data-c]'); if (c) { gcat = c.dataset.c; haptic.select(); $$('#s-cats .chip', s).forEach((x) => x.classList.toggle('on', x === c)); render(); return; }
    const ad = e.target.closest('[data-add]');
    if (ad) { const p = findProd(ad.dataset.kind, ad.dataset.add); cart.add({ id: ad.dataset.kind === 'gadget' ? 'g-' + p.name : p.id, name: p.name, price: p.price, emoji: p.icon || p.emoji || '📱' }); return; }
    const pr = e.target.closest('[data-prod]'); if (pr) productSheet(findProd(pr.dataset.kind, pr.dataset.prod), pr.dataset.kind);
  });
  return s;
}

/* ═════════════ עוד / פרופיל ═════════════ */
export function moreScreen() {
  const s = el(`<section>${rootBar('עוד')}<div class="scroll"></div></section>`);
  const sc = $('.scroll', s);
  const row = (go, ic, bg, title, sub = '', end = '') => `<button class="row-item with-ic" data-go="${go}"><span class="ri-ic ${bg}">${icon(ic)}</span><div class="ri-main"><div class="ri-title">${title}</div>${sub ? `<div class="ri-sub">${sub}</div>` : ''}</div><span class="ri-end">${end}${icon('chev')}</span></button>`;
  const render = () => {
    const nb = storage.get('xp_bookings', []).length;
    sc.innerHTML = `
    <div class="section" style="margin-top:4px">
      ${account.loggedIn ? `<div class="card profile">
          <div class="avatar big">${esc(account.user.slice(0, 1).toUpperCase())}</div>
          <div class="pf-main"><b>${esc(account.user)}${account.admin ? ' 👑' : ''}</b><span>${account.admin ? 'מנהל · ' : ''}חשבון פעיל · העוזר החכם פתוח</span></div>
          <button class="btn sm soft" id="m-out">יציאה</button>
        </div>` : `<div class="card profile guest">
          <div class="avatar big">${icon('user')}</div>
          <div class="pf-main"><b>אורח</b><span>הירשמו בחינם כדי לפתוח את העוזר החכם</span></div>
          <button class="btn sm primary" id="m-in">כניסה</button>
        </div>`}
    </div>
    ${account.admin ? `<div class="section" style="margin-top:14px"><button class="card admin-card pressable" data-go="admin">
      <span class="ri-ic bg-ink" style="width:44px;height:44px;border-radius:12px">${icon('shield')}</span>
      <div class="ri-main"><div class="ri-title" style="font-weight:700">ניהול 👑</div><div class="ri-sub">מלאי החנות, פרסום לאתר, מתג AI וסטטיסטיקות</div></div>${icon('chev')}</button></div>` : ''}
    ${promoUser() ? `<div class="section" style="margin-top:10px"><button class="card admin-card pressable" data-go="promo">
      <span class="ri-ic bg-tg" style="width:44px;height:44px;border-radius:12px">${icon('send')}</span>
      <div class="ri-main"><div class="ri-title" style="font-weight:700">קידום ברשתות 📣</div><div class="ri-sub">טלגרם: מנויים, חברים לקבוצה וצפיות</div></div>${icon('chev')}</button></div>` : ''}
    <div class="section" style="margin-top:10px"><button class="card admin-card pressable" data-go="others">
      <span class="ri-ic bg-ink" style="width:44px;height:44px;border-radius:12px">${icon('globe')}</span>
      <div class="ri-main"><div class="ri-title" style="font-weight:700">Others 🔒</div><div class="ri-sub">כל השירותים של Xpressphone · בקוד גישה</div></div>${icon('chev')}</button></div>
    <div class="group-title">השירות שלי</div>
    <div class="section" style="margin-top:0"><div class="group">
      ${row('book', 'wrench', 'bg-ink', 'הזמנת תיקון', 'תיקון עד הבית או במעבדה')}
      ${row('bookings', 'clock', 'bg-orange', 'הפניות שלי', '', nb ? `<span class="count">${nb}</span>` : '')}
      ${row('pay', 'pay', 'bg-green', 'תשלום', 'אשראי · ביט · פייבוקס · PayPal')}
      ${row('tab:ai', 'spark', 'bg-purple', 'העוזר החכם — AI', account.loggedIn ? 'פתוח' : 'למשתמשים רשומים')}
    </div></div>
    <div class="group-title">Xpressphone</div>
    <div class="section" style="margin-top:0"><div class="group">
      ${row('stories', 'book', 'bg-blue', 'מאגר טכנולוגי', 'סיפורים ותקלות מהמעבדה')}
      ${row('school', 'cap', 'bg-teal', 'School — הכשרה מקצועית', 'קורס טכנאי סלולר מוסמך')}
      ${row('bot', 'bot', 'bg-tg', 'הבוט החכם', 'WhatsApp ו-Telegram · 24/7')}
      ${row('about', 'shield', 'bg-gray', 'אודות ותעודות', 'עסק רשום · שותף עמל הישגים')}
    </div></div>
    <div class="group-title">יצירת קשר</div>
    <div class="section" style="margin-top:0"><div class="group">
      ${row('wa', 'chat', 'bg-wa', 'וואטסאפ', CONFIG.phoneDisplay)}
      ${row('call', 'phone', 'bg-green', 'חיוג', CONFIG.phoneDisplay)}
      ${row('tg', 'send', 'bg-tg', 'טלגרם', '@' + CONFIG.telegramBot)}
      ${row('waze', 'pin', 'bg-blue', 'ניווט ב-Waze', esc(CONFIG.address))}
      ${row('wabot', 'bot', 'bg-wa', 'בוט חכם בוואטסאפ', 'אבחון, מחיר ותור · 24/7')}
      ${row('coupon', 'tag', 'bg-orange', 'קופון ₪50 הנחה', 'מקבלים מהבוט בוואטסאפ · בקנייה מעל ₪499')}
    </div></div>
    <div class="group-title">כללי</div>
    <div class="section" style="margin-top:0"><div class="group">
      ${row('site', 'globe', 'bg-gray', 'לאתר המלא', 'expresphone.com')}
      ${row('privacy', 'lock', 'bg-gray', 'מדיניות פרטיות')}
      ${account.loggedIn ? `<button class="row-item with-ic" id="m-del"><span class="ri-ic bg-red">${icon('trash')}</span><div class="ri-main"><div class="ri-title" style="color:var(--bad)">מחיקת חשבון</div></div><span class="ri-end">${icon('chev')}</span></button>` : ''}
      ${account.admin ? '' : `<button class="row-item with-ic" id="m-admin"><span class="ri-ic bg-gray">${icon('shield')}</span><div class="ri-main"><div class="ri-title">כניסת מנהל</div></div><span class="ri-end">${icon('chev')}</span></button>`}
      <button class="row-item with-ic" id="m-share"><span class="ri-ic bg-orange">${icon('share')}</span><div class="ri-main"><div class="ri-title">שיתוף האפליקציה</div></div><span class="ri-end">${icon('chev')}</span></button>
    </div></div>
    <div class="brand-foot">${wordmark()}<span dir="rtl">גרסה ${VERSION.name}${VERSION.date ? ' · ' + VERSION.date : ''} · © ${new Date().getFullYear()} Xpressphone INC</span></div>`;
  };
  render();
  account.onChange(render);
  s.addEventListener('screen:show', render);
  s.addEventListener('click', (e) => {
    if (e.target.closest('#m-in')) openAuth();
    if (e.target.closest('#m-admin')) openAdminLogin(openAdmin);
    if (e.target.closest('#m-out')) confirmLogout();
    if (e.target.closest('#m-del')) confirmDelete();
    if (e.target.closest('#m-share')) share({ title: 'Xpressphone', text: 'מעבדת תיקונים, חנות ועוזר AI — Xpressphone INC', url: CONFIG.siteUrl });
  });
  return s;
}

/* ═════════════ הזמנת תיקון ═════════════ */
const PROBLEMS = [
  ['screen', '📱', 'מסך שבור'], ['battery', '🔋', 'סוללה'], ['charge', '🔌', 'לא נטען'],
  ['water', '💧', 'נזקי מים'], ['power', '⚡', 'לא נדלק'], ['lock', '🔒', 'נעילה / קוד'],
  ['camera', '📷', 'מצלמה'], ['speaker', '🔊', 'שמע / רמקול'], ['data', '📲', 'העברת נתונים'],
  ['back', '🪟', 'גב זכוכית'], ['computer', '💻', 'מחשב / טאבלט'], ['other', '❓', 'אחר'],
];
const WHERE = [['home', 'house', 'עד הבית', 'מגיעים אליכם'], ['lab', 'cpu', 'במעבדה', 'מביאים אלינו'], ['remote', 'globe', 'מרחוק', 'תוכנה ונעילות']];
const WHEN = ['כמה שיותר מהר', 'היום', 'מחר', 'השבוע', 'גמיש'];

export function openBooking(pre = {}) {
  const saved = storage.get('xp_contact', {});
  const st = { problem: pre.problem || '', where: 'home', when: WHEN[0] };
  const scr = el(`<section class="has-cta">${pushBar('הזמנת תיקון')}
    <div class="scroll"><div class="section" style="margin-top:4px">
      <p class="muted" style="margin:-4px 4px 16px">ממלאים פרטים — ונחזור אליכם בוואטסאפ עם מחיר ומועד. התשלום רק אחרי שהתיקון עובד.</p>
      <div class="form-card">
        <label class="lbl">איזה מכשיר?</label>
        <input class="field" id="b-dev" placeholder="לדוגמה: iPhone 13 Pro, Galaxy S23" value="${esc(pre.device || '')}" autocomplete="off">
        <label class="lbl" style="margin-top:6px">מה הבעיה?</label>
        <div class="opt-grid" id="b-prob">${PROBLEMS.map(([k, e, t]) => `<button class="opt ${st.problem === k ? 'on' : ''}" data-p="${k}"><span class="e">${e}</span>${t}</button>`).join('')}</div>
        <textarea class="field" id="b-desc" placeholder="ספרו בקצרה מה קרה (לא חובה)">${esc(pre.note || '')}</textarea>
      </div>
      <div class="form-card" style="margin-top:14px">
        <label class="lbl">איפה לתקן?</label>
        <div class="opt-row" id="b-where">${WHERE.map(([k, ic, t, s]) => `<button class="opt ${st.where === k ? 'on' : ''}" data-w="${k}">${icon(ic)}${t}<small>${s}</small></button>`).join('')}</div>
        <label class="lbl" style="margin-top:6px">מתי נוח?</label>
        <div class="chips" style="margin:0 -16px;padding:0 16px" id="b-when">${WHEN.map((w, i) => `<button class="chip ${i === 0 ? 'on' : ''}" data-t="${w}">${w}</button>`).join('')}</div>
      </div>
      <div class="form-card" style="margin-top:14px">
        <label class="lbl">פרטי התקשרות</label>
        <input class="field" id="b-name" placeholder="שם מלא" value="${esc(saved.name || account.user || '')}" autocomplete="name">
        <input class="field" id="b-phone" placeholder="טלפון" inputmode="tel" value="${esc(saved.phone || '')}" autocomplete="tel" dir="ltr" style="text-align:right">
        <input class="field" id="b-addr" placeholder="עיר וכתובת" value="${esc(saved.addr || '')}" autocomplete="street-address">
        <div class="err" id="b-err"></div>
      </div>
      <p class="fine" style="margin-top:14px">${icon('shield')} 3 חודשי אחריות על כל תיקון · אבחון מדויק לפני כל עבודה</p>
    </div></div>
    <div class="cta-bar"><button class="btn wa big" id="b-send">${icon('chat')} שליחה בוואטסאפ</button></div>
  </section>`);
  push(scr);
  scr.addEventListener('click', (e) => {
    const p = e.target.closest('[data-p]'); if (p) { st.problem = p.dataset.p; haptic.select(); $$('#b-prob .opt', scr).forEach((x) => x.classList.toggle('on', x === p)); return; }
    const w = e.target.closest('[data-w]'); if (w) { st.where = w.dataset.w; haptic.select(); $$('#b-where .opt', scr).forEach((x) => x.classList.toggle('on', x === w)); $('#b-addr', scr).placeholder = st.where === 'home' ? 'עיר וכתובת' : 'עיר'; return; }
    const t = e.target.closest('[data-t]'); if (t) { st.when = t.dataset.t; haptic.select(); $$('#b-when .chip', scr).forEach((x) => x.classList.toggle('on', x === t)); return; }
    if (e.target.closest('#b-send')) {
      const v = (id) => $(id, scr).value.trim();
      const err = $('#b-err', scr);
      if (!v('#b-dev')) { err.textContent = 'נא לכתוב איזה מכשיר'; $('#b-dev', scr).focus(); haptic.warn(); return; }
      if (!st.problem) { err.textContent = 'נא לבחור מה הבעיה'; haptic.warn(); $('#b-prob', scr).scrollIntoView({ behavior: 'smooth', block: 'center' }); return; }
      if (!v('#b-name') || v('#b-phone').replace(/\D/g, '').length < 9) { err.textContent = 'נא למלא שם וטלפון תקין'; haptic.warn(); return; }
      if (st.where === 'home' && !v('#b-addr')) { err.textContent = 'לתיקון עד הבית צריך כתובת'; haptic.warn(); $('#b-addr', scr).focus(); return; }
      err.textContent = '';
      storage.set('xp_contact', { name: v('#b-name'), phone: v('#b-phone'), addr: v('#b-addr') });
      const prob = PROBLEMS.find((x) => x[0] === st.problem), where = WHERE.find((x) => x[0] === st.where);
      const ref = 'XP' + Date.now().toString(36).slice(-5).toUpperCase();
      const msg = `שלום, פנייה חדשה מהאפליקציה 🛠️\nמספר פנייה: ${ref}\n\n📱 מכשיר: ${v('#b-dev')}\n${prob[1]} בעיה: ${prob[2]}${v('#b-desc') ? '\n📝 פרטים: ' + v('#b-desc') : ''}\n📍 איפה: ${where[2]}${v('#b-addr') ? ' — ' + v('#b-addr') : ''}\n🕐 מתי: ${st.when}\n\n👤 ${v('#b-name')}\n📞 ${v('#b-phone')}`;
      const list = storage.get('xp_bookings', []);
      list.unshift({ ref, device: v('#b-dev'), problem: prob[2], emoji: prob[1], where: where[2], when: st.when, at: Date.now() });
      storage.set('xp_bookings', list.slice(0, 50));
      haptic.success();
      openExternal(WA(msg));
      setTimeout(() => { scr.querySelector('[data-back]').click(); toast('הפנייה נשלחה · ' + ref, 'ok'); }, 400);
    }
  });
}

function openMyBookings() {
  const list = storage.get('xp_bookings', []);
  const scr = el(`<section>${pushBar('הפניות שלי')}<div class="scroll"><div class="section" style="margin-top:4px">
    ${list.length ? `<div class="group">${list.map((b) => `
      <div class="row-item"><span class="c-emoji" style="width:42px;height:42px;font-size:20px">${b.emoji}</span>
        <div class="ri-main"><div class="ri-title">${esc(b.device)} · ${esc(b.problem)}</div><div class="ri-sub">${esc(b.ref)} · ${esc(b.where)} · ${new Date(b.at).toLocaleDateString('he-IL')}</div></div>
        <button class="btn sm soft" data-follow="${esc(b.ref)}">מעקב</button></div>`).join('')}</div>`
      : `<div class="empty"><div class="empty-ic">${icon('clock')}</div><b>אין פניות עדיין</b><span>פניות שתשלחו מהאפליקציה יופיעו כאן</span><button class="btn primary" style="margin-top:14px" data-go="book">הזמנת תיקון</button></div>`}
  </div></div></section>`);
  push(scr);
  scr.addEventListener('click', (e) => { const f = e.target.closest('[data-follow]'); if (f) openExternal(WA(`שלום, אשמח לעדכון לגבי פנייה ${f.dataset.follow}`)); });
}

/* ═════════════ תשלום ═════════════ */
function openPayment() {
  let amount = '';
  const scr = el(`<section class="has-cta">${pushBar('תשלום')}<div class="scroll"><div class="section" style="margin-top:4px">
    <div class="card pay-card">
      <span class="muted">סכום לתשלום</span>
      <label class="amount"><span>₪</span><input id="p-amt" inputmode="decimal" placeholder="0" autocomplete="off"></label>
      <div class="chips" style="justify-content:center;margin:6px 0 0">${[[100, 'תיקון קטן'], [200, 'בינוני'], [399, 'תיקון מלא']].map(([a, t]) => `<button class="chip" data-a="${a}">₪${a} · ${t}</button>`).join('')}</div>
    </div>
    <div class="group-title">שיטות תשלום נוספות</div>
    <div class="group">
      <button class="row-item with-ic" data-m="bit"><span class="ri-ic bg-red">${icon('phone')}</span><div class="ri-main"><div class="ri-title">Bit</div><div class="ri-sub">העברה למספר ${CONFIG.phoneDisplay}</div></div><span class="ri-end">${icon('chev')}</span></button>
      <button class="row-item with-ic" data-m="paybox"><span class="ri-ic bg-blue">${icon('pay')}</span><div class="ri-main"><div class="ri-title">PayBox</div><div class="ri-sub">העברה למספר ${CONFIG.phoneDisplay}</div></div><span class="ri-end">${icon('chev')}</span></button>
      <button class="row-item with-ic" data-m="paypal"><span class="ri-ic bg-ink">${icon('globe')}</span><div class="ri-main"><div class="ri-title">PayPal</div><div class="ri-sub">תשלום בינלאומי</div></div><span class="ri-end">${icon('chev')}</span></button>
    </div>
    <p class="fine" style="margin-top:16px">${icon('lock')} כל התשלומים מאובטחים ומוצפנים · לא שומרים פרטי כרטיס</p>
  </div></div>
  <div class="cta-bar"><button class="btn primary big" id="p-go" disabled>${icon('card')} תשלום בכרטיס אשראי</button></div></section>`);
  push(scr);
  const inp = $('#p-amt', scr), go = $('#p-go', scr);
  const sync = () => { amount = inp.value.replace(/[^\d.]/g, ''); inp.value = amount; go.disabled = !(+amount > 0); go.innerHTML = `${icon('card')} ${+amount > 0 ? 'תשלום ' + money(amount) + ' באשראי' : 'תשלום בכרטיס אשראי'}`; };
  inp.addEventListener('input', sync);
  scr.addEventListener('click', async (e) => {
    const a = e.target.closest('[data-a]'); if (a) { inp.value = a.dataset.a; haptic.select(); sync(); return; }
    const m = e.target.closest('[data-m]');
    if (m) {
      if (m.dataset.m === 'paypal') { openExternal(CONFIG.paypal, { inApp: true }); return; }
      await copyText(CONFIG.phone); toast('המספר הועתק · ' + CONFIG.phoneDisplay, 'ok');
      openExternal(m.dataset.m === 'bit' ? CONFIG.bit : CONFIG.paybox);
      return;
    }
    if (e.target.closest('#p-go') && +amount > 0) {
      haptic.medium();
      openExternal(`${CONFIG.robinPay}?amount=${encodeURIComponent(amount)}&order_id=exp${Date.now().toString(36).slice(-9)}`, { inApp: true });
    }
  });
}

/* ═════════════ מאגר טכנולוגי ═════════════ */
function storyCard(s, i) {
  return `<button class="card story pressable" data-story="${esc(s.id)}">
    <div class="tags">${s.tags.map((t) => `<span class="tag">${esc(t)}</span>`).join('')}</div>
    <h4>${esc(s.title)}</h4><p>${esc(s.summary)}</p>
    <div class="meta"><span>${esc(s.date || 'מהמעבדה')}</span><span class="read">לקריאה ${icon('chev')}</span></div>
  </button>`;
}
export function openStories() {
  const scr = el(`<section>${pushBar('מאגר טכנולוגי')}<div class="scroll">
    <p class="subtitle" style="margin:-4px 20px 14px">סיפורים מהמעבדה, תקלות אמיתיות, אבחון ותובנות</p>
    <div class="section" style="margin-top:0">
      <div class="hscroll" style="margin-bottom:14px">${DB.gallery.map((p, i) => `<button class="photo pressable" style="width:150px;height:190px" data-photo="${i}"><img src="${p.src}" alt="" loading="lazy"><span>${esc(p.caption)}</span></button>`).join('')}</div>
      <div class="stories-col">${DB.stories.map(storyCard).join('')}</div>
    </div></div></section>`);
  push(scr);
  scr.addEventListener('click', (e) => {
    const s = e.target.closest('[data-story]'); if (s) openStory(DB.stories.find((x) => x.id === s.dataset.story));
    const p = e.target.closest('[data-photo]'); if (p) lightbox(DB.gallery, +p.dataset.photo);
  });
}
function openStory(s) {
  if (!s) return;
  const scr = el(`<section>${pushBar(s.title, { large: false, actions: `<button class="icon-btn" id="st-share" aria-label="שיתוף">${icon('share')}</button>` })}
    <div class="scroll"><article class="reader">
      <div class="reader-meta">${s.tags.map((t) => `<span class="tag accent">${esc(t)}</span>`).join('')}${s.date ? `<span>${esc(s.date)}</span>` : ''}</div>
      <h1>${esc(s.title)}</h1>
      ${s.summary ? `<p class="lead">${esc(s.summary)}</p>` : ''}
      <div class="body">${s.body}</div>
      <div class="card cta-card" style="margin-top:26px"><h3>יש לכם תקלה דומה?</h3><p>נשמח לעזור — אבחון מדויק, בלי ניחושים.</p>
        <div class="pay-row"><button class="btn primary" data-go="book">הזמנת תיקון</button><button class="btn wa" data-go="wa">${icon('chat')} וואטסאפ</button></div></div>
    </article></div></section>`);
  push(scr);
  $('#st-share', scr).onclick = () => share({ title: s.title, text: s.summary, url: `${CONFIG.siteUrl}/${s.id}.html` });
}

function lightbox(list, start = 0) {
  const lb = el(`<div class="lightbox"><button class="lb-close" aria-label="סגור">${icon('x')}</button>
    <div class="lb-track" dir="ltr">${list.map((p) => `<figure><img src="${p.src}" alt=""><figcaption dir="rtl">${esc(p.caption)}</figcaption></figure>`).join('')}</div></div>`);
  document.getElementById('app').appendChild(lb);
  const tr = $('.lb-track', lb);
  requestAnimationFrame(() => { tr.scrollLeft = start * tr.clientWidth; lb.classList.add('open'); });
  const close = () => { lb.classList.remove('open'); setTimeout(() => lb.remove(), 260); window.__lbClose = null; };
  window.__lbClose = close;
  $('.lb-close', lb).onclick = close;
  haptic.tap();
}

/* ═════════════ School / בוט / אודות / פרטיות ═════════════ */
function openSchool() {
  const scr = el(`<section class="has-cta">${pushBar('School')}<div class="scroll"><div class="section" style="margin-top:4px">
    <div class="card feature-hero"><span class="big-emoji" style="padding:0">🎓</span><h2>ידע מהשטח, לא מתיאוריה</h2><p>הכשרה מעשית לתיקון סלולר, מחשבים ואלקטרוניקה — בשיתוף רשת מכללות <b>עמל הישגים</b>, עם תעודה מוכרת.</p></div>
    <div class="group-title">מה לומדים</div>
    <div class="group">${['יסודות חשמל ואלקטרוניקה', 'אבחון תקלות אמיתי', 'תיקון סלולר – חומרה ותוכנה', 'Face ID, חיישנים ומצלמות', 'צריבות, שחזורים ו-Boot'].map((t) => `<div class="row-item"><span class="checkmark">${icon('check')}</span><div class="ri-main"><div class="ri-title">${t}</div></div></div>`).join('')}</div>
    <div class="group-title">למי זה מתאים</div>
    <div class="group">${['למתחילים ללא רקע', 'לטכנאים בתחילת הדרך', 'לטכנאים שרוצים העמקה'].map((t) => `<div class="row-item"><span class="checkmark">${icon('check')}</span><div class="ri-main"><div class="ri-title">${t}</div></div></div>`).join('')}</div>
    <div class="group-title">מה מייחד אותנו</div>
    <div class="group">${['למידה מתוך תקלות אמיתיות', 'אין חומר מיותר', 'חשיבה טכנית ולא שינון', 'חשיפה ישירה לשוק העבודה'].map((t) => `<div class="row-item"><span class="checkmark">${icon('check')}</span><div class="ri-main"><div class="ri-title">${t}</div></div></div>`).join('')}</div>
  </div></div>
  <div class="cta-bar"><button class="btn primary big" id="sc-go">הרשמה והתעניינות</button></div></section>`);
  push(scr);
  $('#sc-go', scr).onclick = () => {
    const c = storage.get('xp_contact', {});
    const sh = openSheet(`<header class="sheet-head"><h2>הרשמה לקורס</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
      <div class="form-card" style="box-shadow:none;background:transparent;padding:0">
        <input class="field" id="sc-name" placeholder="שם מלא" value="${esc(c.name || '')}">
        <input class="field" id="sc-phone" placeholder="טלפון" inputmode="tel" value="${esc(c.phone || '')}" dir="ltr" style="text-align:right">
        <label class="lbl">רמת ניסיון</label>
        <div class="chips" style="margin:0" id="sc-lvl">${['ללא רקע', 'טכנאי מתחיל', 'טכנאי מנוסה'].map((t, i) => `<button class="chip ${i === 0 ? 'on' : ''}" data-l="${t}">${t}</button>`).join('')}</div>
        <button class="btn wa big" id="sc-send" style="margin-top:8px">${icon('chat')} שליחה</button>
      </div>`);
    let lvl = 'ללא רקע';
    sh.el.addEventListener('click', (e) => { const l = e.target.closest('[data-l]'); if (l) { lvl = l.dataset.l; $$('#sc-lvl .chip', sh.el).forEach((x) => x.classList.toggle('on', x === l)); } });
    $('#sc-send', sh.el).onclick = () => {
      const n = $('#sc-name', sh.el).value.trim(), p = $('#sc-phone', sh.el).value.trim();
      if (!n || !p) { toast('נא למלא שם וטלפון'); return; }
      openExternal(WA(`שלום, אשמח לפרטים על קורס טכנאי סלולר 🎓\nשם: ${n}\nטלפון: ${p}\nניסיון: ${lvl}`)); sh.close();
    };
  };
}
function openBot() {
  const items = [['🧠', 'אבחון חכם', 'מספרים מה קרה — הבוט שואל, מבין ומציע פתרון'], ['📅', 'קביעת תור', 'מציע תור פנוי ומאשר מיד'], ['🔧', 'הזמנת חלק', 'בודק זמינות ומאשר הזמנה'], ['💳', 'תשלום מאובטח', 'אשראי, PayPal או העברה'], ['🧾', 'חשבונית אוטומטית', 'PDF נשלח ישירות לצ\'אט'], ['💰', 'מחירון', 'כמה עולה תיקון? תשובה תוך שניות']];
  const scr = el(`<section>${pushBar('הבוט החכם')}<div class="scroll"><div class="section" style="margin-top:4px">
    <div class="card feature-hero"><span class="big-emoji" style="padding:0">🤖</span><h2>תגידו לבוט מה קרה. הוא יבין לבד.</h2><p>"נשבר לי האייפון" · "ננעל לי המסך" · "נרטב לי הטלפון" — כמו לדבר עם טכנאי, רק 24/7.</p>
      <div class="pay-row" style="margin-top:14px"><button class="btn wa" data-go="wabot">${icon('chat')} WhatsApp</button><button class="btn soft" data-go="tg" style="color:#229ed9">${icon('send')} Telegram</button></div></div>
    <div class="group-title">מה הבוט עושה</div>
    <div class="group">${items.map(([e, t, s]) => `<div class="row-item"><span class="model-e">${e}</span><div class="ri-main"><div class="ri-title">${t}</div><div class="ri-sub">${s}</div></div></div>`).join('')}</div>
  </div></div></section>`);
  push(scr);
}
function openAbout() {
  const certs = [['🎓', 'תעודת סיום — עמל הישגים', 'קורס טכנאי סלולר מקצועי · מאי 2025'], ['📜', 'תעודת טכנאי סלולר — Cell School', 'טכנאי שירות לטלפונים סלולריים · 2013'], ['🏅', 'אות הצטיינות — מדליית ברונזה', 'מצוינות מקצועית בשירות לקוחות · 2015'], ['🏛️', 'תאגיד רשום — North Carolina', 'XPRESSPHONE INC · Articles of Incorporation · 2024']];
  const scr = el(`<section>${pushBar('אודות')}<div class="scroll"><div class="section" style="margin-top:4px">
    <div class="card brand-card">${wordmark()}<p>מעבדת תיקונים מקצועית · ${esc(CONFIG.area)}<br>מעל 15 שנות ניסיון בתיקון סלולר, מחשבים וטאבלטים. פתרונות אמיתיים מהשטח — בלי חירטוטים.</p></div>
    <div class="group-title">תעודות ואמינות</div>
    <div class="group">${certs.map(([e, t, s]) => `<div class="row-item"><span class="model-e">${e}</span><div class="ri-main"><div class="ri-title">${t}</div><div class="ri-sub">${s}</div></div></div>`).join('')}</div>
    <div class="group-title">מה עוד אנחנו עושים</div>
    <div class="group">${[['🔬', 'תיקון לוחות ברמת הרכיב'], ['💧', 'שיקום נזקי מים'], ['🔓', 'שחרור נעילות iCloud / FRP / רשת'], ['🌐', 'בניית אתרים'], ['🤖', 'בוטים ואוטומציה לעסקים'], ['📱', 'אפליקציות ל-iPhone ול-Android']].map(([e, t]) => `<div class="row-item"><span class="model-e">${e}</span><div class="ri-main"><div class="ri-title">${t}</div></div></div>`).join('')}</div>
    <div style="margin-top:16px"><button class="btn soft big" data-go="site">${icon('globe')} לאתר המלא</button></div>
  </div></div></section>`);
  push(scr);
}
/* ═════════════ קידום ברשתות (מנהל בלבד) ═════════════ */
// Only the admin (the account server says site_admin, i.e. Leviydan) sees the entry or can open the screen.
let promoMsg = null;
// Only the user Leviydan (or whoever the account server marks as site admin)
const PROMO_USERS = ['leviydan'];
function promoUser() { return account.loggedIn && (account.admin || PROMO_USERS.includes(String(account.user).toLowerCase())); }
function openPromo() {
  if (!promoUser()) { toast('המסך הזה פתוח רק למנהל'); return; }
  const scr = el(`<section>${pushBar('קידום ברשתות', { large: false })}<iframe src="promo.html" title="קידום ברשתות" style="flex:1;width:100%;border:0;background:#05070d"></iframe></section>`);
  if (!promoMsg) {
    promoMsg = (e) => { const d = e.data; if (d && d.type === 'xp-open' && /^https:\/\/wa\.me\//.test(d.url)) openExternal(d.url); };
    window.addEventListener('message', promoMsg);
  }
  push(scr);
}
/* ═════════════ Others: all Xpressphone services (same code lock as the site's others.html) ═════════════ */
let othersMsg = null;
function openOthers() {
  const scr = el(`<section>${pushBar('Others', { large: false })}<iframe src="others.html" title="Others" style="flex:1;width:100%;border:0;background:#000"></iframe></section>`);
  if (!othersMsg) {
    // Only expresphone.com addresses may be opened from that page.
    othersMsg = (e) => { const d = e.data; if (d && d.type === 'xp-open' && d.inApp && /^https:\/\/([a-z0-9-]+\.)?expresphone\.com(\/|$)/i.test(d.url)) openExternal(d.url, { inApp: true }); };
    window.addEventListener('message', othersMsg);
  }
  push(scr);
}

function openPrivacy() {
  const fix = (t) => t.replace(/\n(.{1,3})\n/g, ' $1 ').trim();
  const scr = el(`<section>${pushBar('מדיניות פרטיות')}<div class="scroll"><div class="reader">
    <p class="lead" style="margin-top:6px">אנחנו מכבדים את פרטיותכם ומחויבים להגן על המידע האישי שלכם.</p>
    <div class="card" style="padding:14px 16px;margin-bottom:18px"><b>באפליקציה:</b> <span class="muted">העגלה, הפניות ופרטי הקשר נשמרים רק במכשיר שלכם. חשבון העוזר החכם (שם משתמש וסיסמה) והשיחות נשמרים בשרת שלנו. הקלטות, סרטונים ומסמכים נשלחים לעיבוד רק אחרי אישור שלכם ואינם נשמרים.</span></div>
    <div class="body">${DB.privacy.map((s) => `<h3>${esc(s.title)}</h3><p style="white-space:pre-line">${esc(fix(s.text))}</p>`).join('')}</div>
  </div></div></section>`);
  push(scr);
}
