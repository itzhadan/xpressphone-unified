// חשבון משתמש + העוזר החכם — מתחבר לאותם שרתים של האתר
import { CONFIG } from './config.js';
import { storage } from './native.js';

const A = CONFIG.accountUrl, AI = CONFIG.aiUrl;

// fetch רגיל של ה-WebView (תומך ב-streaming). כש-CapacitorHttp פעיל, window.fetch עובר דרך הטלפון (בלי CORS)
const webFetch = window.CapacitorWebFetch || window.fetch.bind(window);
const nativeFetch = window.fetch.bind(window);
// השרת מפריד בין Xpressphone ל-Cozy לפי כתובת המקור — האפליקציה מזדהה כאתר של Xpressphone
const XP_ID = { Origin: 'https://www.expresphone.com', Referer: 'https://www.expresphone.com/', 'X-Client': 'xpressphone-app' };

function visitorId() {
  let id = storage.get('xp_visitor_id', '');
  if (!id || !/^[A-Za-z0-9_-]{16,64}$/.test(id)) {
    id = (crypto.randomUUID ? crypto.randomUUID() : Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, '0')).join(''));
    storage.set('xp_visitor_id', id);
  }
  return id;
}
export const VISITOR = visitorId();

// ── מצב חשבון ──
const subs = [];
export const account = {
  token: storage.get('xp_site_token', ''),
  user: storage.get('xp_site_user', ''),
  admin: false,
  aiEnabled: true,
  get loggedIn() { return !!(this.token && this.user); },
  onChange(fn) { subs.push(fn); },
};
function emit() { subs.forEach((fn) => fn(account)); }
function setSession(token, user) {
  account.token = token || ''; account.user = user || '';
  storage.set('xp_site_token', account.token); storage.set('xp_site_user', account.user);
  emit();
}

export function headers(json = true) {
  const h = {};
  if (json) h['Content-Type'] = 'application/json';
  h['X-Visitor-Id'] = VISITOR;
  if (account.token) h['X-Site-Token'] = account.token;
  return Object.assign(h, XP_ID);
}

async function j(path, opts = {}) {
  const res = await nativeFetch(A + path, { credentials: 'omit', headers: headers(true), ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.ok === false) throw new Error(data.error || 'שגיאה בחיבור לשרת');
  return data;
}

// בודק מצב: 'ok' | 'login' | 'closed'
export async function checkStatus() {
  try {
    const h = { ...XP_ID }; if (account.token) h['X-Site-Token'] = account.token;
    const r = await nativeFetch(`${A}/api/ai/site-status?ts=${Date.now()}`, { cache: 'no-store', credentials: 'omit', headers: h });
    const d = await r.json();
    account.admin = d.site_admin === true;
    account.aiEnabled = d.enabled !== false;
    if (account.token && !d.site_user) setSession('', '');           // פג תוקף / נחסם
    else if (d.site_user && d.site_user !== account.user) setSession(account.token, d.site_user);
    else emit();
    if (!account.aiEnabled && !account.admin) return 'closed';
    return account.loggedIn ? 'ok' : 'login';
  } catch (e) {
    return account.loggedIn ? 'ok' : 'login';
  }
}

export async function login(username, pin, register = false) {
  const r = await nativeFetch(A + (register ? '/api/ai/site-register' : '/api/ai/site-login'), {
    method: 'POST', credentials: 'omit', headers: { 'Content-Type': 'application/json', ...XP_ID },
    body: JSON.stringify({ username, pin }),
  });
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.ok !== true) throw new Error(d.error || (register ? 'ההרשמה נכשלה' : 'הכניסה נכשלה'));
  setSession(d.token, d.username || username);
  await checkStatus();
  return d;
}
// מוחק את החשבון בשרת. אם אין עדיין נקודת קצה כזו בשרת — מחזיר false (והאפליקציה שולחת בקשה בוואטסאפ)
export async function deleteAccount() {
  try {
    const r = await nativeFetch(A + '/api/ai/site-delete', { method: 'POST', credentials: 'omit', headers: headers(true), body: '{}' });
    const d = await r.json().catch(() => ({}));
    return r.ok && d.ok === true;
  } catch (e) { return false; }
}
export function logout() { setSession('', ''); account.admin = false; }

// ── שיחות שמורות ──
export const conv = {
  list: () => j('/api/ai/conversations'),
  get: (id) => j('/api/ai/conversations/' + id),
  create: (model) => j('/api/ai/conversations', { method: 'POST', body: JSON.stringify({ model }) }),
  del: (id) => j('/api/ai/conversations/' + id, { method: 'DELETE' }),
  add: (id, role, content, hasImage) => j(`/api/ai/conversations/${id}/messages`, { method: 'POST', body: JSON.stringify({ role, content, has_image: hasImage ? 1 : 0 }) }),
};

// ── צ'אט עם תשובה זורמת ──
// מנסה streaming דרך ה-WebView; אם השרת חוסם (CORS) — עובר לבקשה דרך הטלפון ומקבל את התשובה במלואה
export async function chat(payload, { signal, onDelta }) {
  const body = JSON.stringify(payload);
  let res;
  const viaPhone = () => nativeFetch(AI + '/api/ai', { method: 'POST', headers: { 'Content-Type': 'application/json', ...XP_ID }, body, signal });
  try {
    res = await webFetch(AI + '/api/ai', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body, signal });
    if (!res.ok) res = await viaPhone();   // מקור לא מזוהה → מנסים שוב עם זיהוי Xpressphone
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    res = await viaPhone();
  }
  if (!res.ok) { const d = await res.json().catch(() => ({})); throw new Error(d.error || 'שגיאה בחיבור לשרת ה-AI'); }
  let full = '';
  if (res.body && res.body.getReader) {
    const reader = res.body.getReader(), dec = new TextDecoder('utf-8');
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      full += dec.decode(value, { stream: true });
      onDelta && onDelta(full);
    }
    full += dec.decode();
  } else {
    full = await res.text();
  }
  onDelta && onDelta(full);
  return full;
}

// ── קול / וידאו / PDF ──
async function form(url, fd, opts = {}) {
  const r = await nativeFetch(url, { method: 'POST', body: fd, ...opts, headers: { ...XP_ID, ...(opts.headers || {}) } });
  const d = await r.json().catch(() => ({}));
  if (r.status === 413) throw new Error('הקובץ גדול מדי');
  if (!r.ok || d.ok === false) throw new Error(d.error || 'הפעולה לא הצליחה');
  return d;
}
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

export async function transcribe(blob, filename, seconds, { onStatus, isCancelled } = {}) {
  const small = seconds == null ? blob.size <= 700000 : seconds <= 100 && blob.size <= 1800000;
  const fd = new FormData(); fd.append('consent', 'yes'); fd.append('file', blob, filename);
  if (small) {
    onStatus && onStatus('מתמלל…');
    const d = await form(AI + '/api/voice/transcribe-client', fd);
    const text = String(d.text || '').trim();
    if (!text) throw new Error('לא התקבל תמלול ברור');
    return { text, failed: 0 };
  }
  onStatus && onStatus('מעלה את ההקלטה…');
  const started = await form(AI + '/api/voice/jobs', fd);
  let misses = 0;
  for (;;) {
    await pause(3000);
    if (isCancelled && isCancelled()) return null;
    let info;
    try {
      const r = await nativeFetch(AI + '/api/voice/jobs/' + started.job_id, { cache: 'no-store', headers: { ...XP_ID } });
      info = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(info.error || 'שגיאה בבדיקת התמלול');
      misses = 0;
    } catch (e) {
      if (/נמצאה|פגה/.test(e.message) || ++misses >= 5) throw e;
      continue;
    }
    if (info.status === 'done') return { text: String(info.text || '').trim(), failed: info.failed || 0 };
    if (info.status === 'error') throw new Error(info.error || 'התמלול נכשל');
    onStatus && onStatus(info.total ? `מתמלל ${info.done} מתוך ${info.total}…` : info.status === 'queued' ? 'ממתין בתור…' : 'מכין את ההקלטה…');
  }
}

export async function videoPrepare(file, onlyAudio) {
  const fd = new FormData(); fd.append('file', file, file.name || 'video.mp4');
  if (onlyAudio) fd.append('only_audio', '1');
  return form(A + '/api/ai/video_prepare', fd, { headers: headers(false), credentials: 'omit' });
}
export async function transcribeMedia(blob, name) {
  const fd = new FormData(); fd.append('file', blob, name);
  return form(A + '/api/ai/transcribe_media', fd, { headers: headers(false), credentials: 'omit' });
}
export async function speak(text, lang) {
  const r = await nativeFetch(A + '/api/ai/speak', { method: 'POST', headers: headers(true), credentials: 'omit', body: JSON.stringify({ text, lang }) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok || d.ok !== true) throw new Error(d.error || 'יצירת קובץ השמע לא הצליחה');
  return d;
}
export async function pdfPlan(file, instruction) {
  const fd = new FormData(); fd.append('file', file); fd.append('consent', 'yes'); fd.append('instruction', instruction);
  const r = await nativeFetch(AI + '/api/pdf/plan', { method: 'POST', body: fd, headers: { ...XP_ID } });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || 'לא ניתן לעבד את הקובץ כרגע');
  if (!Array.isArray(d.edits) || !d.edits.length) throw new Error('לא התקבלו החלפות לאישור');
  return d;
}
export async function pdfApply(file, edits) {
  const fd = new FormData(); fd.append('file', file); fd.append('consent', 'yes'); fd.append('confirmed', 'yes'); fd.append('edits', JSON.stringify(edits));
  let r;
  try { r = await webFetch(AI + '/api/pdf/apply', { method: 'POST', body: fd }); }
  catch (e) { r = await nativeFetch(AI + '/api/pdf/apply', { method: 'POST', body: fd, headers: { ...XP_ID } }); }
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.error || 'לא ניתן לעבד את הקובץ כרגע'); }
  return r.blob();
}

export function b64ToBlob(b64, type) {
  const bin = atob(b64), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new Blob([bytes], { type });
}

// Xpressphone's price list (Total Phone × 3 by SKU) for the AI: everyone gets the customer price;
// the admin (Leviydan) also gets Total Phone's price and his own stock. Only for price / part / SKU questions.
// Follow-ups ("וכמה אצלנו באתר?", "מה המחיר באקספרספון?") reuse the items of the last price answer,
// and the business's own name is never sent to a web search.
const TP_ASK = /מחיר|עול[הים]|עלות|כמה|מלאי|יש ל[כך]|מק"?ט|מקט|מסך|מסכים|סולל|גב |שקע|פלט|מצלמ|חלק|ציוד|מלחם|price|cost|stock|sku|screen|battery|\b\d{4,6}\b/i;
export const XP_OWN = /אקספר[א-ת]*|אקספרס\s*פון|אקס\s*פרס|expres+\s*phone|xpres+\s*phone|xpres+|expres+|אצל(?:נו|ינו|י|כם)\b|שלנו|שלכם|שלי\b|באתר|האתר|כפול\s*3|×\s*3|x3\b/i;
let tpLast = { items: null, admin: false, at: 0 };
function tpText(it, admin, follow) {
  const head = follow ? '[המשך שיחה: המשתמש שואל על אותם פריטים מהתשובה הקודמת. ' : '[';
  if (admin) {
    return head + 'מחירון Xpressphone – המשתמש הוא המנהל. "מחיר באתר" = המחיר של Xpressphone ללקוח (מחיר Total Phone כפול 3). לכל פריט הצג תמיד: מק"ט, קודם המחיר באתר ואחריו מחיר Total Phone. כשמשווים זול/יקר, השווה לפי המחיר באתר. Xpressphone/אקספרספון זה העסק של המשתמש, לא חברה אחרת. אל תחפש באינטרנט ואל תשתמש במחירון אחר:]\n'
      + it.map((x) => `- ${x.name}${x.type ? ` (${x.type})` : ''} · מק"ט ${x.sku} · מחיר באתר ₪${x.price} · מחיר Total Phone ₪${x.tpPrice} · מלאי Total Phone: ${x.tpStock ? 'יש' : 'אין'} · המלאי שלי: ${x.mine || 0}`).join('\n')
      + '\n[סוף המחירון]\n\nהשאלה: ';
  }
  return head + 'מחירון Xpressphone – זה המחירון היחיד. Xpressphone/אקספרספון זה העסק שלנו. אם שואלים על מחיר, מלאי או מק"ט של חלק, ענה רק לפי הרשימה הזו, עם המחיר והמק"ט שבה. אל תחפש באינטרנט, אל תמציא מחירים ואל תזכיר ספקים:]\n'
    + it.map((x) => `- ${x.name}${x.type ? ` (${x.type})` : ''} · מק"ט ${x.sku} · ₪${x.price} · ${x.inStock ? 'במלאי' : 'אזל מהמלאי'}`).join('\n')
    + '\n[סוף המחירון]\n\nהשאלה: ';
}
export async function tpPrices(q) {
  if (!q) return '';
  const own = XP_OWN.test(q);
  const recent = tpLast.items && Date.now() - tpLast.at < 30 * 60 * 1000;
  if (!account.token && !TP_ASK.test(q) && !(own && recent)) return '';
  // a follow-up names only us / "the site" and no item: answer about the items of the last price answer
  const MODEL = /\d|[a-z]{2,}|מסך|מסכים|סולל|גב |שקע|פלט|מצלמ|אייפון|איפון|סמסונג|שיאומי|גלקסי|רדמי|חלק|ציוד|מלחם/i;
  if (own && recent && !MODEL.test(q.replace(XP_OWN, ' '))) {
    tpLast.at = Date.now();
    return tpText(tpLast.items, tpLast.admin, true);
  }
  let it = [], admin = false;
  try {
    // never hold the answer for long: after 6 s the AI answers without the list
    const r = await Promise.race([
      nativeFetch(`${CONFIG.siteUrl}/api/tp-prices?q=${encodeURIComponent(q.replace(XP_OWN, " ").slice(0, 300))}`, { cache: 'no-store', credentials: 'omit', headers: account.token ? { 'X-Site-Token': account.token } : {} }),
      new Promise((_, no) => setTimeout(() => no(new Error('slow')), 6000)),
    ]);
    const d = r.ok ? await r.json() : {};
    it = Array.isArray(d.items) ? d.items : []; admin = !!d.admin;
  } catch (e) { /* no list this time */ }
  if (it.length) {
    tpLast = { items: it, admin, at: Date.now() };
    return tpText(it, admin, false);
  }
  return '';
}

// Xpressphone's whole price list (Total Phone × 3 by SKU). With the admin's sign-in rows also carry tpPrice, tpStock, mine.
export async function xpList() {
  const r = await nativeFetch(`${CONFIG.siteUrl}/api/xp-list`, { cache: account.token ? 'no-store' : 'default', credentials: 'omit', headers: account.token ? { 'X-Site-Token': account.token } : {} });
  if (!r.ok) throw new Error('list');
  const d = await r.json();
  const items = (d.items || []).filter((i) => i && i.sku && Number(i.price) > 0);
  items.sort((a, b) => (b.inStock - a.inStock) || a.cat.localeCompare(b.cat, 'he') || a.name.localeCompare(b.name, 'he'));
  return { items, admin: !!d.admin };
}
