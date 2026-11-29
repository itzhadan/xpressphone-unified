// לשונית העוזר החכם (AI) — צ'אט, תמונה, קול, וידאו, תרגום קולי ו-PDF
import { CONFIG } from './config.js';
import { account, checkStatus, conv, chat, tpPrices, XP_OWN, transcribe, videoPrepare, transcribeMedia, speak, pdfPlan, pdfApply, b64ToBlob } from './api.js';
import { openAuth, confirmLogout } from './account.js';
import { haptic, storage, saveFile, copyText, share } from './native.js';
import { el, esc, icon, toast, openSheet, push, $, $$ } from './ui.js';

const SUGGEST = [
  { e: '📱', t: 'נשבר לי המסך', s: 'מה עושים ומה זה יעלה?', q: 'נשבר לי המסך בטלפון. מה כדאי לעשות עכשיו ומה האפשרויות לתיקון?' },
  { e: '💧', t: 'הטלפון נרטב', s: 'מה לעשות בדקות הראשונות', q: 'הטלפון שלי נרטב. מה לעשות עכשיו ומה לא לעשות?' },
  { e: '🔋', t: 'הסוללה נגמרת מהר', s: 'איך יודעים אם צריך להחליף', q: 'הסוללה בטלפון נגמרת מהר מאוד. איך יודעים אם צריך להחליף סוללה?' },
  { e: '🔒', t: 'המכשיר ננעל', s: 'iCloud / Google / קוד', q: 'המכשיר שלי ננעל ואני לא זוכר את הסיסמה. מה האפשרויות?' },
];
const TOOLS = [
  { id: 'image', e: '🖼️', t: 'תמונה', s: 'צילום או מהגלריה' },
  { id: 'record', e: '🎙️', t: 'הקלטה', s: 'עד 20 דקות לתמלול' },
  { id: 'audio', e: '🎧', t: 'קובץ קול', s: 'תמלול לעברית' },
  { id: 'video', e: '🎥', t: 'וידאו', s: 'תמלול + הסבר' },
  { id: 'video_t', e: '🎬', t: 'תמלול וידאו', s: 'רק הטקסט' },
  { id: 'speak', e: '🗣️', t: 'קול בשפה אחרת', s: 'מדברים עברית ← שמע' },
  { id: 'pdf', e: '📄', t: 'עריכת PDF', s: 'החלפת טקסט במסמך' },
];
const LANGS = ['אנגלית', 'רוסית', 'ערבית', 'צרפתית', 'ספרדית', 'אמהרית', 'גרמנית', 'איטלקית'];

let S; // מצב המסך
const st = {
  model: storage.get('xp_ai_model', 'auto'),
  convId: null, msgs: [], busy: false, runId: 0, ctrl: null,
  image: null, video: null, speakText: null, rec: null,
};

export function aiScreen() {
  S = el(`<section class="ai-screen">
    <header class="appbar ai-bar">
      <div class="row">
        <button class="icon-btn" id="ai-hist" aria-label="שיחות קודמות">${icon('list')}</button>
        <button class="model-pill" id="ai-model"><span id="ai-model-name"></span>${icon('chev', 'down')}</button>
        <button class="icon-btn" id="ai-new" aria-label="שיחה חדשה">${icon('plus')}</button>
      </div>
    </header>
    <div class="scroll ai-scroll" id="ai-scroll"><div class="ai-msgs" id="ai-msgs"></div></div>
    <div class="composer" id="ai-composer">
      <div class="attach-preview" id="ai-attach" hidden><img alt=""><span></span><button aria-label="הסר">${icon('x')}</button></div>
      <div class="lang-row" id="ai-langs" hidden></div>
      <div class="comp-row">
        <button class="comp-btn" id="ai-tools" aria-label="כלים">${icon('plus')}</button>
        <div class="comp-input"><textarea id="ai-input" rows="1" placeholder="שאלו כל דבר…" enterkeyhint="send"></textarea></div>
        <button class="comp-btn mic" id="ai-mic" aria-label="הקלטה">${icon('mic')}</button>
        <button class="comp-send" id="ai-send" aria-label="שליחה" hidden>${icon('up')}</button>
        <button class="comp-send stop" id="ai-stop" aria-label="עצור" hidden><i></i></button>
      </div>
      <div class="rec-row" id="ai-rec" hidden>
        <button class="comp-btn" id="rec-cancel" aria-label="ביטול">${icon('trash')}</button>
        <div class="rec-mid"><i class="rec-dot"></i><span id="rec-time">0:00</span><div class="wave">${'<b></b>'.repeat(24)}</div></div>
        <button class="comp-send" id="rec-done" aria-label="סיום">${icon('up')}</button>
      </div>
    </div>
  </section>`);

  $('#ai-model', S).onclick = pickModel;
  $('#ai-new', S).onclick = () => { if (!guard()) return; newChat(); haptic.tap(); };
  $('#ai-hist', S).onclick = () => { if (!guard()) return; openHistory(); };
  $('#ai-tools', S).onclick = () => { if (!guard()) return; openTools(); };
  $('#ai-send', S).onclick = send;
  $('#ai-stop', S).onclick = stop;
  $('#ai-mic', S).onclick = () => { if (!guard()) return; startRec(false); };
  $('#rec-cancel', S).onclick = () => stopRec(true);
  $('#rec-done', S).onclick = () => stopRec(false);
  $('#ai-attach button', S).onclick = clearAttach;
  const inp = $('#ai-input', S);
  inp.addEventListener('input', () => { autosize(); syncButtons(); });
  inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !matchMedia('(pointer:coarse)').matches) { e.preventDefault(); send(); } });
  inp.addEventListener('focus', () => { if (!account.loggedIn) { inp.blur(); guard(); } });
  S.addEventListener('click', onMsgClick);
  S.addEventListener('screen:show', () => { refresh(); });
  account.onChange(() => paint());
  paintModel();
  paint();
  return S;
}

function guard() {
  if (account.loggedIn) return true;
  openAuth({ reason: 'העוזר החכם זמין למשתמשים רשומים. ההרשמה חינמית ולוקחת 10 שניות.' });
  return false;
}

async function refresh() {
  const state = await checkStatus();
  S.dataset.state = state;
  paint();
}

function paint() {
  if (!S) return;
  const box = $('#ai-msgs', S);
  S.classList.toggle('guest', !account.loggedIn);
  if (!account.loggedIn) {
    box.innerHTML = `<div class="ai-welcome">
      <div class="orb"><i></i><i></i><i></i>${icon('spark')}</div>
      <h1>העוזר החכם<br>של Xpressphone</h1>
      <p>טכנאי מומחה בכיס — 24/7. שואלים על תקלה, מצלמים, מקליטים, ומקבלים תשובה ברורה.</p>
      <div class="feat-grid">
        ${[['💬', 'שאלות ותקלות'], ['🖼️', 'ניתוח תמונה'], ['🎙️', 'תמלול קול'], ['🎥', 'הסבר וידאו'], ['🗣️', 'תרגום קולי'], ['📄', 'עריכת PDF']].map(([e, t]) => `<div><span>${e}</span>${t}</div>`).join('')}
      </div>
      <button class="btn primary big" data-auth="register">הרשמה חינם</button>
      <button class="btn soft big" data-auth="login">כבר יש לי חשבון</button>
      <p class="fine">ההרשמה לא חובה — כל שאר האפליקציה פתוחה לכולם</p>
    </div>`;
    $$('[data-auth]', box).forEach((b) => (b.onclick = () => openAuth({ register: b.dataset.auth === 'register' })));
    return;
  }
  if (S.dataset.state === 'closed') {
    box.innerHTML = `<div class="ai-welcome"><div class="empty-ic">${icon('clock')}</div><h1 style="font-size:24px">העוזר החכם סגור כרגע</h1><p>נסו שוב מאוחר יותר, או דברו איתנו ישירות.</p>
      <a class="btn wa big" href="https://wa.me/${CONFIG.whatsapp}" target="_blank">${icon('chat')} וואטסאפ</a></div>`;
    return;
  }
  if (!st.msgs.length && !box.querySelector('.msg')) intro();
}

function intro() {
  const box = $('#ai-msgs', S);
  const hour = new Date().getHours();
  const hi = hour < 5 ? 'לילה טוב' : hour < 12 ? 'בוקר טוב' : hour < 18 ? 'צהריים טובים' : 'ערב טוב';
  box.innerHTML = `<div class="ai-intro">
      <div class="orb sm"><i></i><i></i><i></i>${icon('spark')}</div>
      <h1>${hi}, ${esc(account.user)}${account.admin ? ' 👑' : ''}</h1>
      <p>במה אפשר לעזור היום?</p>
    </div>
    <div class="suggest">${SUGGEST.map((s, i) => `<button class="sug pressable" data-sug="${i}"><span class="e">${s.e}</span><b>${s.t}</b><small>${s.s}</small></button>`).join('')}</div>
    <div class="tool-chips">${TOOLS.map((t) => `<button class="chip" data-tool="${t.id}">${t.e} ${t.t}</button>`).join('')}</div>`;
}

function onMsgClick(e) {
  const sug = e.target.closest('[data-sug]');
  if (sug) { $('#ai-input', S).value = SUGGEST[sug.dataset.sug].q; send(); return; }
  const tool = e.target.closest('[data-tool]');
  if (tool) { runTool(tool.dataset.tool); return; }
  const act = e.target.closest('[data-act]');
  if (act) {
    const m = act.closest('.msg'); const text = m?._text || '';
    if (act.dataset.act === 'copy') copyText(text).then(() => { toast('הועתק', 'ok'); haptic.success(); });
    if (act.dataset.act === 'share') share({ title: 'Xpressphone AI', text });
    if (act.dataset.act === 'dl') saveFile(new Blob(['﻿' + text], { type: 'text/plain;charset=utf-8' }), 'transcript.txt', 'תמלול');
    if (act.dataset.act === 'mp3' && m._blob) saveFile(m._blob, m._fname || 'audio.mp3', 'קובץ שמע');
    if (act.dataset.act === 'use') { const i = $('#ai-input', S); i.value = text; autosize(); syncButtons(); i.focus(); }
    return;
  }
  const lang = e.target.closest('[data-lang]');
  if (lang) speakTo(lang.dataset.lang);
}

// ── הודעות ──
function addMsg(role, text, { image, cls = '' } = {}) {
  const box = $('#ai-msgs', S);
  box.querySelector('.ai-intro') && (box.innerHTML = '');
  const m = el(`<div class="msg ${role} ${cls}">${image ? `<img class="msg-img" src="${esc(image)}" alt="">` : ''}<div class="bubble"></div></div>`);
  m._text = text;
  if (role === 'assistant') renderText($('.bubble', m), text); else $('.bubble', m).textContent = text;
  box.appendChild(m);
  scrollEnd();
  return m;
}
function setText(m, text, final = false) {
  m._text = text;
  const b = $('.bubble', m);
  m.classList.toggle('thinking', !text && !final);
  if (final) renderText(b, text); else b.textContent = text;
  scrollEnd(true);
}
function addActions(m, extra = '') {
  if (m.querySelector('.msg-acts')) return;
  m.appendChild(el(`<div class="msg-acts"><button data-act="copy" aria-label="העתק">${icon('copy')}</button><button data-act="share" aria-label="שתף">${icon('share')}</button>${extra}</div>`));
}
// טקסט בטוח: לא מפרשים HTML מהמודל, רק הופכים קישורים ו**הדגשה**
// קישורי החיפוש שהשרת מצרף לסוף התשובה — לא מציגים אותם בגוף ההודעה, רק כ"מקורות" מקופלים קטנים
const SRC_RE = /\n*[ \t]*(?:🔗\s*)?קישורים שנמצאו בחיפוש:?[\s\S]*$/;
function splitSources(text) {
  const m = text.match(SRC_RE);
  if (!m) return [text, []];
  const links = [...m[0].matchAll(/https?:\/\/[^\s<>"')\]]+/g)].map((x) => x[0]).slice(0, 5);
  return [text.slice(0, m.index).trimEnd(), links];
}
// קישורים מוצגים רק אם הלקוח ביקש אותם בשאלה האחרונה (קישור / לינק / מקור / אתר...)
const ASKED_LINKS = /קישור|לינק|לינקים|link|url|מקור|אתר של|באיזה אתר|כתובת אתר/i;
function askedForLinks() {
  const us = document.querySelectorAll('#ai-msgs .msg.user');
  const last = us[us.length - 1];
  return !!(last && ASKED_LINKS.test(last._text || last.textContent || ''));
}
function renderText(node, full) {
  const [text, links] = splitSources(full || '');
  renderBody(node, text);
  if (links.length && askedForLinks()) {
    const d = document.createElement('details'); d.className = 'ai-src'; d.open = true;
    const sm = document.createElement('summary'); sm.textContent = `קישורים (${links.length})`; d.append(sm);
    for (const href of links) {
      try { const u = new URL(href); const a = document.createElement('a'); a.href = u.href; a.target = '_blank'; a.rel = 'noopener'; a.dir = 'ltr'; a.textContent = u.hostname.replace(/^www\./, ''); d.append(a); } catch (_) {}
    }
    node.append(d);
  }
}
function renderBody(node, text) {
  node.replaceChildren();
  const re = /\[([^\]\n]+)\]\((https?:\/\/[^\s<>"']+)\)|(https?:\/\/[^\s<>"']+)|\*\*([^*\n]+)\*\*/g;
  let last = 0;
  for (const mt of text.matchAll(re)) {
    node.append(document.createTextNode(text.slice(last, mt.index)));
    if (mt[4]) { const b = document.createElement('strong'); b.textContent = mt[4]; node.append(b); }
    else {
      let addr = mt[2] || mt[3], suffix = '';
      if (!mt[2]) while (/[.,!?;:)\]]$/.test(addr)) { suffix = addr.slice(-1) + suffix; addr = addr.slice(0, -1); }
      try {
        const u = new URL(addr); if (!/^https?:$/.test(u.protocol) || u.username) throw 0;
        const a = document.createElement('a'); a.href = u.href; a.target = '_blank'; a.rel = 'noopener'; a.textContent = mt[1] || addr; if (!mt[1]) a.dir = 'ltr';
        node.append(a, document.createTextNode(suffix));
      } catch (_) { node.append(document.createTextNode(mt[0])); }
    }
    last = mt.index + mt[0].length;
  }
  node.append(document.createTextNode(text.slice(last)));
}
let scrollRaf;
function scrollEnd(soft) {
  cancelAnimationFrame(scrollRaf);
  scrollRaf = requestAnimationFrame(() => {
    const sc = $('#ai-scroll', S);
    if (soft && sc.scrollHeight - sc.scrollTop - sc.clientHeight > 220) return; // המשתמש גלל למעלה
    sc.scrollTo({ top: sc.scrollHeight, behavior: soft ? 'auto' : 'smooth' });
  });
}

function autosize() { const t = $('#ai-input', S); t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 140) + 'px'; }
function syncButtons() {
  const has = $('#ai-input', S).value.trim() || st.image;
  $('#ai-send', S).hidden = st.busy || !has;
  $('#ai-mic', S).hidden = st.busy || !!has;
  $('#ai-stop', S).hidden = !st.busy;
  $('#ai-tools', S).disabled = st.busy;
}
function setBusy(v) { st.busy = v; syncButtons(); }

function newChat() {
  stop(true);
  st.convId = null; st.msgs = []; st.speakText = null; clearAttach(); showLangs(false);
  $('#ai-msgs', S).innerHTML = ''; intro();
  $('#ai-input', S).placeholder = 'שאלו כל דבר…';
}
function stop(silent) {
  st.runId++; st.ctrl?.abort(); st.ctrl = null; setBusy(false);
}

async function ensureConv() {
  if (st.convId) return st.convId;
  try { st.convId = (await conv.create(st.model)).id; } catch (_) {}
  return st.convId;
}
const save = (role, text, img) => st.convId && text && conv.add(st.convId, role, text, img).catch(() => {});

// ── שליחה ──
async function send() {
  if (!guard()) return;
  const inp = $('#ai-input', S);
  const text = inp.value.trim(), pic = st.image, video = pic ? st.video : null;
  if (st.speakText && !pic && text) { speakTo(text); return; }
  if ((!text && !pic) || st.busy) return;
  const state = await checkStatus();
  if (state !== 'ok') { S.dataset.state = state; paint(); if (state === 'login') guard(); return; }
  haptic.tap();
  const run = ++st.runId;
  const shown = video ? '🎥 ' + (text || 'תמלל והסבר מה רואים בסרטון') : (text || 'מה רואים בתמונה?');
  addMsg('user', shown, { image: pic });
  inp.value = ''; autosize(); clearAttach();
  const header = video ? `📝 תמלול:\n${video.transcript}\n\n🎥 מה רואים בסרטון:\n` : '';
  const ans = addMsg('assistant', '', { cls: 'thinking' });
  if (header) setText(ans, header);
  setBusy(true);
  const ctrl = new AbortController(); st.ctrl = ctrl;
  let full = '';
  try {
    await ensureConv();
    if (run !== st.runId) return;
    const modelText = video ? video.note + '\n\nהבקשה של המשתמש: ' + (text || 'הסבר מה רואים בסרטון ומה קורה בו.') : null;
    const history = st.msgs.slice(-12).map((m) => ({ role: m.role, content: m.content.slice(0, 4000) }));
    save('user', shown, !!pic); st.msgs.push({ role: 'user', content: modelText || shown });
    const tpCtx = (!pic && !video && text) ? await tpPrices(text) : '';
    if (run !== st.runId) return;
    const payload = { message: modelText || (tpCtx ? tpCtx + text : text) || 'תאר מה רואים בתמונה וקרא טקסט ברור. אל תנחש פרטים שאינם קריאים.', model: st.model };
    if (tpCtx || XP_OWN.test(text || '')) payload.web = 'off'; // price list attached, or a question about our own business: never a web search
    if (pic) payload.images = [pic.split(',')[1]];
    if (st.convId) payload.conversation_id = st.convId;
    if (history.length) payload.history = history;
    full = await chat(payload, { signal: ctrl.signal, onDelta: (t) => { if (run === st.runId) setText(ans, header + t); } });
    if (run !== st.runId) return;
    setText(ans, header + (full || 'לא התקבלה תשובה.'), true);
    addActions(ans);
    haptic.select();
    if (full.trim()) { save('assistant', header + full.trim()); st.msgs.push({ role: 'assistant', content: full.trim() }); }
  } catch (e) {
    const t = e.name === 'AbortError' ? (full ? full + '\n\n[נעצר]' : '[נעצר]') : (/Failed to fetch|NetworkError|Load failed/i.test(e.message) ? 'אין חיבור לשרת ה-AI. בדקו את האינטרנט ונסו שוב.' : e.message);
    setText(ans, header + t, true); ans.classList.add('err-msg');
  } finally {
    ans.classList.remove('thinking');
    if (run === st.runId) { st.ctrl = null; setBusy(false); }
  }
}

// ── בחירת מודל ──
function paintModel() {
  const m = CONFIG.aiModels.find((x) => x.id === st.model) || CONFIG.aiModels[0];
  $('#ai-model-name', S).innerHTML = `Xpressphone AI <small>${esc(m.name)}</small>`;
}
function pickModel() {
  const s = openSheet(`<header class="sheet-head"><h2>בחירת מודל</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
    <div class="group">${CONFIG.aiModels.map((m) => `<button class="row-item" data-m="${m.id}"><span class="model-e">${m.e}</span><div class="ri-main"><div class="ri-title">${esc(m.name)}</div><div class="ri-sub">${esc(m.sub)}</div></div><span class="ri-end">${m.id === st.model ? `<span class="checkmark">${icon('check')}</span>` : ''}</span></button>`).join('')}</div>
    <p class="fine" style="margin-top:14px">לתמונות מומלץ "אוטומטי" או Qwen</p>`);
  s.el.addEventListener('click', (e) => {
    const b = e.target.closest('[data-m]'); if (!b) return;
    st.model = b.dataset.m; storage.set('xp_ai_model', st.model); paintModel(); haptic.select(); s.close();
  });
}

// ── היסטוריית שיחות ──
function openHistory() {
  const scr = el(`<section>
    <header class="appbar"><div class="row"><button class="back-btn" data-back>${icon('back')} חזרה</button><div class="mini">השיחות שלי</div><span></span></div>
      <h1 class="large-title">השיחות שלי</h1></header>
    <div class="scroll"><div class="section" style="margin-top:6px">
      <div class="profile-mini"><div class="avatar">${esc((account.user || '?').slice(0, 1).toUpperCase())}</div><div><b>${esc(account.user)}</b><span>${account.admin ? 'מנהל · ' : ''}השיחות נשמרות בחשבון</span></div><button class="btn sm soft" id="h-out">התנתקות</button></div>
      <button class="btn primary big" id="h-new" style="margin-top:14px">${icon('plus')} שיחה חדשה</button>
      <div id="h-list" style="margin-top:18px"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>
    </div></div></section>`);
  push(scr);
  $('#h-new', scr).onclick = () => { newChat(); scr.querySelector('[data-back]').click(); };
  $('#h-out', scr).onclick = () => { scr.querySelector('[data-back]').click(); confirmLogout(); };
  const load = async () => {
    const list = $('#h-list', scr);
    try {
      const d = await conv.list();
      if (!d.conversations?.length) { list.innerHTML = `<div class="empty"><div class="empty-ic">${icon('chat')}</div><b>עדיין אין שיחות</b><span>השיחה תישמר אוטומטית אחרי ההודעה הראשונה</span></div>`; return; }
      list.innerHTML = `<div class="group">${d.conversations.map((c) => `
        <div class="row-item hist-row ${c.id === st.convId ? 'cur' : ''}" data-open="${esc(c.id)}">
          <div class="ri-main"><div class="ri-title ellip">${esc(c.title || 'שיחה ללא כותרת')}</div><div class="ri-sub">${esc(c.when || '')}</div></div>
          <button class="del-btn" data-del="${esc(c.id)}" aria-label="מחק">${icon('trash')}</button>
        </div>`).join('')}</div>`;
    } catch (e) { list.innerHTML = `<div class="empty"><b>לא ניתן לטעון שיחות</b><span>נסו שוב בעוד רגע</span></div>`; }
  };
  scr.addEventListener('click', async (e) => {
    const del = e.target.closest('[data-del]');
    if (del) {
      e.stopPropagation();
      if (!(await confirmSheet('למחוק את השיחה?', 'לא ניתן לשחזר אותה אחרי המחיקה.', 'מחיקה', true))) return;
      try { await conv.del(del.dataset.del); haptic.medium(); if (del.dataset.del == st.convId) newChat(); load(); } catch (_) { toast('המחיקה נכשלה'); }
      return;
    }
    const op = e.target.closest('[data-open]');
    if (op) { scr.querySelector('[data-back]').click(); openConversation(op.dataset.open); }
  });
  load();
}
async function openConversation(id) {
  stop(true);
  try {
    const d = await conv.get(id);
    st.convId = d.conversation.id; st.msgs = [];
    $('#ai-msgs', S).innerHTML = '';
    d.messages.forEach((m) => {
      const isU = m.role === 'user';
      const node = addMsg(isU ? 'user' : 'assistant', (m.has_image ? '🖼️ ' : '') + m.content);
      if (!isU) addActions(node);
      st.msgs.push({ role: m.role, content: m.content });
    });
    scrollEnd();
  } catch (_) { toast('טעינת השיחה נכשלה'); }
}

// ── כלים ──
function openTools() {
  const s = openSheet(`<header class="sheet-head"><h2>כלים</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
    <div class="tools-grid">${TOOLS.map((t) => `<button class="tool pressable" data-t="${t.id}"><span class="e">${t.e}</span><b>${t.t}</b><small>${t.s}</small></button>`).join('')}</div>`);
  s.el.addEventListener('click', (e) => { const b = e.target.closest('[data-t]'); if (!b) return; s.close(); setTimeout(() => runTool(b.dataset.t), 250); });
}
function runTool(id) {
  if (!guard() || st.busy) return;
  if (id === 'image') pickFile('image/*', chooseImage);
  if (id === 'record') startRec(false);
  if (id === 'audio') pickFile('audio/*,.m4a,.mp3,.wav,.ogg,.opus,.webm', chooseAudio);
  if (id === 'video') pickFile('video/*', (f) => chooseVideo(f, false));
  if (id === 'video_t') pickFile('video/*', (f) => chooseVideo(f, true));
  if (id === 'speak') startRec(true);
  if (id === 'pdf') openPdf();
}
function pickFile(accept, cb) {
  const i = document.createElement('input'); i.type = 'file'; i.accept = accept; i.style.display = 'none';
  i.onchange = () => { const f = i.files[0]; i.remove(); f && cb(f); };
  document.body.appendChild(i); i.click();
}
export function confirmSheet(title, text, ok = 'אישור', danger = false) {
  return new Promise((resolve) => {
    let done = false;
    const s = openSheet(`<div style="padding:4px 2px 0"><h2 class="detail-title">${esc(title)}</h2><p class="muted" style="margin:8px 0 18px;font-size:15px">${esc(text)}</p>
      <div class="sheet-actions two"><button class="btn soft" data-c="0">ביטול</button><button class="btn primary" data-c="1" ${danger ? 'style="background:var(--bad);color:#fff"' : ''}>${esc(ok)}</button></div></div>`);
    s.el.addEventListener('click', (e) => { const b = e.target.closest('[data-c]'); if (!b) return; done = true; resolve(b.dataset.c === '1'); s.close(); });
    const obs = new MutationObserver(() => { if (!s.el.isConnected) { obs.disconnect(); if (!done) resolve(false); } });
    obs.observe(document.getElementById('sheets'), { childList: true });
  });
}

function showAttach(src, label) {
  const a = $('#ai-attach', S); a.hidden = false; $('img', a).src = src; $('span', a).textContent = label; syncButtons();
}
function clearAttach() { st.image = null; st.video = null; const a = $('#ai-attach', S); if (a) { a.hidden = true; $('img', a).removeAttribute('src'); } syncButtons(); }

async function chooseImage(file) {
  try {
    if (!/^image\//.test(file.type) && !/\.(heic|heif)$/i.test(file.name)) throw new Error('יש לבחור קובץ תמונה');
    if (file.size > 15 * 1024 * 1024) throw new Error('התמונה גדולה מדי');
    const url = URL.createObjectURL(file);
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error('לא ניתן לקרוא את התמונה. נסו צילום מסך.')); i.src = url; });
    URL.revokeObjectURL(url);
    const sc = Math.min(1, 1600 / img.naturalWidth, 1600 / img.naturalHeight);
    const c = document.createElement('canvas'); c.width = Math.round(img.naturalWidth * sc); c.height = Math.round(img.naturalHeight * sc);
    const ctx = c.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height); ctx.drawImage(img, 0, 0, c.width, c.height);
    st.image = c.toDataURL('image/jpeg', 0.88); st.video = null;
    showAttach(st.image, 'תמונה מצורפת');
    if (!st.model || st.model === 'dicta') toast('לתמונות עדיף מודל "אוטומטי" או Qwen');
    $('#ai-input', S).focus();
  } catch (e) { toast(e.message); haptic.warn(); }
}

// ── הקלטה ──
const fmt = (s) => Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0');
async function startRec(speakMode) {
  if (st.busy || st.rec) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { toast('ההקלטה לא נתמכת במכשיר הזה'); return; }
  const ok = await confirmSheet(speakMode ? 'קול בשפה אחרת' : 'הקלטה לתמלול',
    speakMode ? 'מדברים בעברית (עד 3 דקות), ואז בוחרים שפה ומקבלים קובץ שמע מתורגם. ההקלטה נשלחת ל-Google לתמלול ולתרגום ואינה נשמרת.'
      : 'מקליטים עד 20 דקות ומקבלים תמלול בעברית (גם משפה אחרת). ההקלטה נשלחת ל-Google לתמלול ואינה נשמרת.', 'התחלת הקלטה');
  if (!ok) return;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mime = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find((t) => MediaRecorder.isTypeSupported(t)) || '';
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const chunks = [];
    rec.ondataavailable = (e) => e.data?.size && chunks.push(e.data);
    st.rec = { rec, stream, chunks, mime: rec.mimeType || mime, t0: Date.now(), speakMode, cancelled: false };
    rec.onstop = finishRec;
    rec.start(1000);
    $('#ai-rec', S).hidden = false; $('.comp-row', S).hidden = true;
    haptic.medium();
    const max = speakMode ? 180 : 1200;
    st.rec.tick = setInterval(() => {
      const s = (Date.now() - st.rec.t0) / 1000;
      $('#rec-time', S).textContent = fmt(s) + ' / ' + fmt(max);
      if (s >= max) stopRec(false);
    }, 250);
  } catch (e) {
    toast('אין הרשאה למיקרופון — אפשר לאשר בהגדרות הטלפון'); haptic.warn();
  }
}
function stopRec(cancel) {
  if (!st.rec) return;
  st.rec.cancelled = cancel;
  if (st.rec.rec.state === 'recording') st.rec.rec.stop();
}
function extFor(mime) { return /mp4|aac|m4a/.test(mime) ? 'm4a' : /ogg/.test(mime) ? 'ogg' : 'webm'; }
async function finishRec() {
  const r = st.rec; st.rec = null;
  clearInterval(r.tick);
  r.stream.getTracks().forEach((t) => t.stop());
  $('#ai-rec', S).hidden = true; $('.comp-row', S).hidden = false;
  if (r.cancelled) { haptic.tap(); return; }
  const secs = (Date.now() - r.t0) / 1000;
  const blob = new Blob(r.chunks, { type: r.mime || 'audio/webm' });
  if (blob.size < 1000) { toast('לא נקלט קול'); return; }
  await runTranscribe(blob, 'voice.' + extFor(r.mime), secs, r.speakMode);
}
async function chooseAudio(file) {
  if (file.size > 48 * 1024 * 1024) { toast('קובץ הקול גדול מדי (עד 48MB)'); return; }
  if (!(await confirmSheet('תמלול קובץ קול', 'הקובץ (עד 20 דקות) יישלח לתמלול ותרגום לעברית ואינו נשמר.', 'תמלול'))) return;
  await runTranscribe(file, file.name || 'voice.' + extFor(file.type), null, false);
}
async function runTranscribe(blob, name, secs, speakMode) {
  const run = ++st.runId; setBusy(true);
  const note = addMsg('assistant', '', { cls: 'thinking status-msg' });
  try {
    const res = await transcribe(blob, name, secs, { onStatus: (t) => setText(note, t), isCancelled: () => run !== st.runId });
    note.remove();
    if (!res || run !== st.runId) return;
    if (res.failed) addMsg('assistant', `שימו לב: ${res.failed} קטעים לא תומללו.`);
    const text = res.text.replace(/[ \t]+/g, ' ').trim();
    if (!text) throw new Error('לא התקבל תמלול ברור');
    if (speakMode) { startSpeak(text); return; }
    if (text.length <= 11000) {
      const i = $('#ai-input', S); i.value = text; autosize(); i.focus(); toast('התמלול מוכן · אפשר לערוך ולשלוח', 'ok');
    } else {
      const m = addMsg('assistant', `📝 התמלול מוכן (${text.split(/\s+/).length} מילים):\n\n${text}`);
      m._text = text; addActions(m, `<button data-act="dl" aria-label="הורד">${icon('download')}</button>`);
    }
    haptic.success();
  } catch (e) {
    note.remove(); addMsg('assistant', e.message || 'התמלול לא הצליח', { cls: 'err-msg' });
  } finally { if (run === st.runId) setBusy(false); }
}

// ── קול בשפה אחרת ──
function startSpeak(hebrew) {
  st.speakText = hebrew;
  addMsg('user', '🎙️ ' + hebrew);
  addMsg('assistant', 'באיזו שפה ליצור את קובץ השמע? בחרו למטה או כתבו שם של שפה.');
  showLangs(true);
  $('#ai-input', S).placeholder = 'שם של שפה…';
}
function showLangs(on) {
  const r = $('#ai-langs', S); r.hidden = !on;
  r.innerHTML = on ? LANGS.map((l) => `<button class="chip" data-lang="${l}">${l}</button>`).join('') + `<button class="chip" data-lang="ביטול">ביטול</button>` : '';
}
async function speakTo(lang) {
  const hebrew = st.speakText; if (!hebrew || st.busy) return;
  $('#ai-input', S).value = ''; autosize();
  addMsg('user', lang);
  if (['ביטול', 'בטל', 'cancel'].includes(lang.toLowerCase())) { st.speakText = null; showLangs(false); addMsg('assistant', 'בוטל.'); $('#ai-input', S).placeholder = 'שאלו כל דבר…'; return; }
  const ans = addMsg('assistant', '', { cls: 'thinking' }); setText(ans, '🔊 מתרגם ויוצר קובץ שמע…');
  const run = ++st.runId; setBusy(true);
  try {
    const d = await speak(hebrew, lang);
    if (run !== st.runId) return;
    st.speakText = null; showLangs(false); $('#ai-input', S).placeholder = 'שאלו כל דבר…';
    const text = `🔊 ${d.language || lang}:\n${d.translated || ''}`;
    setText(ans, text, true); ans._text = d.translated || '';
    const blob = b64ToBlob(d.audio, 'audio/mpeg'); ans._blob = blob; ans._fname = `xpressphone_${d.lang || 'audio'}.mp3`;
    const au = document.createElement('audio'); au.controls = true; au.src = URL.createObjectURL(blob); au.className = 'msg-audio';
    ans.appendChild(au); addActions(ans, `<button data-act="mp3" aria-label="שמור MP3">${icon('download')}</button>`);
    au.play().catch(() => {}); haptic.success();
    await ensureConv(); save('user', '🎙️ ' + hebrew + '\n← ' + lang); save('assistant', text);
    st.msgs.push({ role: 'user', content: '🎙️ ' + hebrew }, { role: 'assistant', content: text });
  } catch (e) { setText(ans, (e.message || 'יצירת קובץ השמע לא הצליחה') + '\nבחרו שפה שוב או "ביטול".', true); }
  finally { ans.classList.remove('thinking'); if (run === st.runId) setBusy(false); }
}

// ── וידאו ──
async function chooseVideo(file, onlyAudio) {
  if (file.size > 60 * 1024 * 1024) { toast('הסרטון גדול מדי (עד 60MB)'); return; }
  const ok = await confirmSheet(onlyAudio ? 'תמלול וידאו' : 'הסבר וידאו',
    onlyAudio ? 'השמע מהסרטון (עד 20 דקות) יישלח לתמלול ותרגום לעברית. הסרטון נמחק מהשרת מיד.'
      : 'הסרטון (עד 20 דקות) יועלה: יילקחו ממנו 6 תמונות והשמע יתומלל. תקבלו תמלול והסבר של מה שרואים. הסרטון נמחק מהשרת מיד.', 'העלאה');
  if (!ok) return;
  const run = ++st.runId; setBusy(true);
  const note = addMsg('assistant', '', { cls: 'thinking status-msg' });
  setText(note, `מעלה את הסרטון (${(file.size / 1048576).toFixed(1)}MB)…`);
  let prep, transcript = '', tnote = '', failed = 0;
  try {
    prep = await videoPrepare(file, onlyAudio);
    if (run !== st.runId) return;
    if (!prep.has_audio || !prep.audio) tnote = 'בסרטון אין פס קול.';
    else {
      const ab = b64ToBlob(prep.audio, prep.audio_mime || 'audio/ogg'), an = prep.audio_name || 'audio.ogg';
      try {
        const r = await transcribe(ab, an, prep.seconds || null, { onStatus: (t) => setText(note, t), isCancelled: () => run !== st.runId });
        if (!r || run !== st.runId) return; transcript = r.text; failed = r.failed;
      } catch (_) {}
      if (!transcript) {
        setText(note, 'מנסה תמלול בדרך נוספת…');
        try { const r = await transcribeMedia(ab, an); transcript = String(r.text || '').trim(); } catch (_) { tnote = 'לא נשמע בסרטון דיבור ברור.'; }
      }
    }
  } catch (e) {
    note.remove(); addMsg('assistant', e.message || 'לא ניתן לעבד את הסרטון', { cls: 'err-msg' }); setBusy(false); return;
  }
  note.remove(); setBusy(false);
  const len = prep.seconds ? ` (${fmt(prep.seconds)})` : '';
  if (failed) addMsg('assistant', `שימו לב: ${failed} קטעים לא תומללו.`);
  if (onlyAudio) {
    if (!transcript) { addMsg('assistant', tnote || 'לא התקבל תמלול.'); return; }
    const u = '🎬 תמלול וידאו' + len, a = '📝 תמלול הסרטון:\n\n' + transcript;
    addMsg('user', u); const m = addMsg('assistant', a); m._text = transcript; addActions(m, `<button data-act="dl" aria-label="הורד">${icon('download')}</button>`);
    await ensureConv(); save('user', u); save('assistant', a); st.msgs.push({ role: 'user', content: u }, { role: 'assistant', content: a });
    return;
  }
  const cut = transcript.length > 6000, Q = '"""';
  const lines = ['[וידאו מצורף' + (prep.seconds ? ' — אורך ' + fmt(prep.seconds) : '') + ']'];
  lines.push(prep.frames > 1 ? `התמונה המצורפת היא לוח של ${prep.frames} רגעים מהסרטון לפי הסדר (ממוספרים 1 עד ${prep.frames}, עם הזמן בפינה)${(prep.times || []).length ? ': ' + prep.times.join(', ') : ''}.` : 'התמונה המצורפת היא רגע מתוך הסרטון.');
  if (transcript) lines.push(cut ? 'תמלול הדיבור בסרטון (החלק הראשון בלבד — התמלול ארוך):' : 'תמלול הדיבור בסרטון (מתורגם לעברית):', Q, cut ? transcript.slice(0, 6000) + ' ...' : transcript, Q);
  else if (tnote) lines.push(tnote);
  lines.push('המשתמש כבר רואה את התמלול, אז אל תחזור עליו. הסבר מה רואים בסרטון ומה קורה בו, וקשר את זה למה שנאמר. ענה לפי התמונות והתמלול בלבד; אל תנחש מה קרה בין הרגעים שבתמונה, ואם משהו לא ברור, אמור זאת.');
  st.image = 'data:image/jpeg;base64,' + prep.image;
  st.video = { note: lines.join('\n'), transcript: transcript || tnote || 'אין תמלול.' };
  send();
}

// ── PDF ──
function openPdf() {
  let file = null, approved = null;
  const s = openSheet(`<header class="sheet-head"><h2>עריכת PDF</h2><button class="icon-btn" data-close>${icon('x')}</button></header>
    <p class="muted" style="font-size:14px;margin-bottom:14px">עד 5MB ו-10 עמודים. החלפות טקסט קצרות בלבד — ללא סריקות, טפסים או חתימות דיגיטליות. התוצאה מסומנת כטיוטה.</p>
    <div class="form-card" style="box-shadow:none;background:var(--surface2)">
      <button class="file-pick" id="p-file">${icon('doc')}<span>בחירת קובץ PDF</span></button>
      <textarea class="field" id="p-ins" maxlength="2000" placeholder="מה לשנות? לדוגמה: החלף את כל המופעים של 12345 ב-67890" style="background:var(--surface)"></textarea>
      <label class="check"><input type="checkbox" id="p-ok"><span>אני מאשר/ת שליחת טקסט המסמך ל-Google והפקת טיוטה. לא אעלה מידע שאינני רשאי/ת לשתף.</span></label>
    </div>
    <div class="err" id="p-err" style="margin:10px 2px"></div>
    <div id="p-prev"></div>
    <div class="sheet-actions"><button class="btn primary big" id="p-plan">הצגת השינויים לאישור</button></div>`, { cls: 'tall' });
  const r = s.el, err = $('#p-err', r);
  const reset = () => { approved = null; $('#p-prev', r).innerHTML = ''; $('#p-plan', r).textContent = 'הצגת השינויים לאישור'; };
  $('#p-file', r).onclick = () => pickFile('application/pdf,.pdf', (f) => {
    if (!/\.pdf$/i.test(f.name) || f.size > 5 * 1024 * 1024) { err.textContent = 'בחרו קובץ PDF עד 5MB'; return; }
    file = f; $('#p-file span', r).textContent = f.name; $('#p-file', r).classList.add('on'); err.textContent = ''; reset();
  });
  $('#p-ins', r).oninput = reset;
  $('#p-plan', r).onclick = async () => {
    const btn = $('#p-plan', r), ins = $('#p-ins', r).value.trim();
    if (!file) { err.textContent = 'בחרו קובץ PDF'; return; }
    if (!ins || !$('#p-ok', r).checked) { err.textContent = 'כתבו מה לשנות ואשרו את שליחת התוכן'; return; }
    err.textContent = ''; btn.disabled = true;
    try {
      if (!approved) {
        btn.textContent = 'קורא את המסמך…';
        const d = await pdfPlan(file, ins);
        approved = d.edits;
        $('#p-prev', r).innerHTML = `<div class="group-title" style="margin:6px 4px 8px">השינויים המוצעים</div><div class="group">${d.edits.map((e, i) => `
          <div class="row-item" style="display:block"><div class="ri-sub">עמוד ${esc(e.page)} · ${esc(d.counts?.[i] ?? '')} מופעים</div>
          <div class="diff"><del>${esc(e.old)}</del><ins>${esc(e.new)}</ins></div></div>`).join('')}</div>`;
        btn.textContent = 'אישור ויצירת PDF';
      } else {
        btn.textContent = 'יוצר עותק מתוקן…';
        const blob = await pdfApply(file, approved);
        await saveFile(blob, 'edited-draft.pdf', 'PDF מתוקן');
        haptic.success(); toast('ה-PDF מוכן', 'ok');
        btn.textContent = 'שמירה שוב';
        btn.onclick = () => saveFile(blob, 'edited-draft.pdf', 'PDF מתוקן');
      }
    } catch (e) { err.textContent = e.message || 'לא ניתן לעבד את הקובץ'; reset(); }
    finally { btn.disabled = false; }
  };
}

// המקלדת: מסתירים את סרגל הלשוניות כשהמקלדת פתוחה
export function wireKeyboard() {
  const P = window.Capacitor?.Plugins;
  const on = (v) => document.body.classList.toggle('kb-open', v);
  if (P?.Keyboard) { P.Keyboard.addListener('keyboardWillShow', () => on(true)); P.Keyboard.addListener('keyboardWillHide', () => on(false)); }
  else if (window.visualViewport) {
    const base = window.innerHeight;
    visualViewport.addEventListener('resize', () => on(visualViewport.height < base - 150));
  }
}
