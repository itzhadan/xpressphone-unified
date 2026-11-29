// כלי ממשק: יצירת אלמנטים, אייקונים, טוסט, גיליונות תחתונים וניווט
import { haptic } from './native.js';

export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
export const money = (n) => '₪' + Number(n || 0).toLocaleString('he-IL');
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

export function el(html) {
  const t = document.createElement('template');
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}

// ── אייקונים (קו, 24×24) ──
const P = {
  home: '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  wrench: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  bag: '<path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z"/><path d="M3 6h18"/><path d="M16 10a4 4 0 0 1-8 0"/>',
  book: '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
  more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
  cart: '<circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/><path d="M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12"/>',
  search: '<circle cx="11" cy="11" r="7.5"/><path d="m21 21-4.3-4.3"/>',
  phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
  chat: '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22z"/><path d="M8.5 9.5c0 3 3 6 6 6l1.5-1.5-2-1-1 1c-1 0-2.5-1.5-2.5-2.5l1-1-1-2z" fill="currentColor" stroke="none"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  mail: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 6-10 7L2 6"/>',
  pin: '<path d="M12 22s8-4.5 8-11.5A8 8 0 0 0 4 10.5C4 17.5 12 22 12 22z"/><circle cx="12" cy="10.5" r="3"/>',
  back: '<path d="m9 18 6-6-6-6"/>',
  chev: '<path d="m15 18-6-6 6-6"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  share: '<path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/><path d="m16 6-4-4-4 4"/><path d="M12 2v13"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  tag: '<path d="M12.6 2.6A2 2 0 0 0 11.2 2H4a2 2 0 0 0-2 2v7.2a2 2 0 0 0 .6 1.4l8.7 8.7a2.4 2.4 0 0 0 3.4 0l6.6-6.6a2.4 2.4 0 0 0 0-3.4z"/><circle cx="7.5" cy="7.5" r="1.2"/>',
  truck: '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.62l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/>',
  cap: '<path d="M22 10 12 5 2 10l10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/>',
  bot: '<path d="M12 8V4H8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2M20 14h2M15 13v2M9 13v2"/>',
  lock: '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  info: '<circle cx="12" cy="12" r="10"/><path d="M12 16v-4M12 8h.01"/>',
  star: '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z"/>',
  globe: '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  spark: '<path d="M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/><path d="M19 17l.7 2.1L22 20l-2.3.9L19 23l-.7-2.1L16 20l2.3-.9z"/>',
  card: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20"/>',
  house: '<path d="M3 9.5 12 3l9 6.5"/><path d="M5 10v10h14V10"/><path d="M10 20v-5h4v5"/>',
  sun: '<circle cx="12" cy="12" r="4.5"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  mic: '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M19 10v1a7 7 0 0 1-14 0v-1"/><path d="M12 18v4"/>',
  up: '<path d="M12 19V5"/><path d="m5 12 7-7 7 7"/>',
  copy: '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
  download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
  doc: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M9 13h6M9 17h6"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  pay: '<rect x="2" y="5" width="20" height="14" rx="2"/><path d="M2 10h20M6 15h4"/>',
  cpu: '<rect x="4" y="4" width="16" height="16" rx="2"/><rect x="9" y="9" width="6" height="6"/><path d="M9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3"/>',
};
export const icon = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${P[name] || ''}</svg>`;

// ── טוסט ──
let toastTimer;
export function toast(msg, kind = '') {
  const t = $('#toast');
  t.textContent = msg;
  t.className = 'show ' + kind;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = ''), 2200);
}

// ── גיליון תחתון (Bottom Sheet) ──
const sheets = [];
export function openSheet(contentHtml, { onMount, cls = '' } = {}) {
  const root = $('#sheets');
  const wrap = el(`<div class="sheet-wrap">
    <div class="sheet-scrim"></div>
    <section class="sheet ${cls}" role="dialog" aria-modal="true">
      <div class="sheet-grab"></div>
      <div class="sheet-body">${contentHtml}</div>
    </section></div>`);
  root.appendChild(wrap);
  const sheet = $('.sheet', wrap);
  const close = () => closeSheet(wrap);
  $('.sheet-scrim', wrap).addEventListener('click', close);
  wrap.addEventListener('click', (e) => { if (e.target.closest('[data-close]')) close(); });
  // גרירה למטה לסגירה
  let y0 = null, dy = 0;
  const grabZone = (e) => e.target.closest('.sheet-grab') || ($('.sheet-body', wrap).scrollTop <= 0 && !e.target.closest('input,textarea,.hscroll'));
  sheet.addEventListener('touchstart', (e) => { if (grabZone(e)) { y0 = e.touches[0].clientY; dy = 0; sheet.style.transition = 'none'; } }, { passive: true });
  sheet.addEventListener('touchmove', (e) => { if (y0 == null) return; dy = Math.max(0, e.touches[0].clientY - y0); sheet.style.transform = `translateY(${dy}px)`; }, { passive: true });
  sheet.addEventListener('touchend', () => { if (y0 == null) return; sheet.style.transition = ''; sheet.style.transform = ''; if (dy > 110) close(); y0 = null; });
  sheets.push(wrap);
  requestAnimationFrame(() => requestAnimationFrame(() => wrap.classList.add('open')));
  haptic.tap();
  onMount && onMount(sheet, close);
  return { el: sheet, close };
}
export function closeSheet(wrap) {
  wrap = wrap || sheets[sheets.length - 1];
  if (!wrap) return false;
  const i = sheets.indexOf(wrap);
  if (i >= 0) sheets.splice(i, 1);
  wrap.classList.remove('open');
  setTimeout(() => wrap.remove(), 320);
  return true;
}
export const hasSheet = () => sheets.length > 0;

// ── ניווט: לשוניות + מחסנית מסכים ──
const tabs = {};
const stack = [];
let currentTab = null;
const listeners = [];
export const onTabChange = (fn) => listeners.push(fn);

export function registerTab(name, factory) { tabs[name] = { factory, el: null }; }

export function showTab(name, { reset = true } = {}) {
  const host = $('#screens');
  if (reset) while (stack.length) stack.pop().remove();
  if (currentTab === name) {
    const t = tabs[name].el; t && t.querySelector('.scroll')?.scrollTo({ top: 0, behavior: 'smooth' });
  }
  Object.entries(tabs).forEach(([n, t]) => {
    if (n === name) {
      if (!t.el) { t.el = t.factory(); t.el.classList.add('screen', 'root'); host.appendChild(t.el); wireCollapse(t.el); }
      t.el.hidden = false;
      t.el.dispatchEvent(new CustomEvent('screen:show'));
    } else if (t.el) t.el.hidden = true;
  });
  currentTab = name;
  $$('#tabbar .tab').forEach((b) => b.classList.toggle('on', b.dataset.tab === name));
  listeners.forEach((fn) => fn(name));
}
export const getTab = () => currentTab;
export function tabEl(name) { if (!tabs[name].el) { const cur = currentTab; showTab(name); if (cur) showTab(cur); } return tabs[name].el; }

export function push(screen) {
  screen.classList.add('screen', 'pushed');
  $('#screens').appendChild(screen);
  stack.push(screen);
  wireCollapse(screen);
  wireSwipeBack(screen);
  requestAnimationFrame(() => requestAnimationFrame(() => screen.classList.add('in')));
  haptic.tap();
  screen.addEventListener('click', (e) => { if (e.target.closest('[data-back]')) back(); });
}
export function back() {
  const s = stack.pop();
  if (!s) return false;
  s.classList.remove('in');
  setTimeout(() => s.remove(), 340);
  return true;
}
export const depth = () => stack.length;

// כותרת מתכווצת בגלילה
function wireCollapse(screen) {
  const sc = screen.querySelector('.scroll');
  const bar = screen.querySelector('.appbar');
  if (!sc || !bar) return;
  const on = () => bar.classList.toggle('scrolled', sc.scrollTop > 28);
  sc.addEventListener('scroll', on, { passive: true });
}

// החלקה מהקצה לחזרה (כמו ב-iOS) — ב-RTL מחליקים מהקצה הימני
function wireSwipeBack(screen) {
  let x0 = null, y0 = 0, dx = 0, w = 0, active = false;
  screen.addEventListener('touchstart', (e) => {
    const t = e.touches[0]; w = screen.offsetWidth;
    if (t.clientX > w - 28) { x0 = t.clientX; y0 = t.clientY; dx = 0; active = false; }
  }, { passive: true });
  screen.addEventListener('touchmove', (e) => {
    if (x0 == null) return;
    const t = e.touches[0];
    const d = x0 - t.clientX; // RTL: גרירה שמאלה
    if (!active && Math.abs(t.clientY - y0) > 14) { x0 = null; return; }
    if (d > 8) active = true;
    if (active) { dx = Math.max(0, d); screen.style.transition = 'none'; screen.style.transform = `translateX(${-dx}px)`; }
  }, { passive: true });
  screen.addEventListener('touchend', () => {
    if (x0 == null) return;
    screen.style.transition = ''; screen.style.transform = '';
    if (active && dx > w * 0.33) back();
    x0 = null; active = false;
  });
}

// גלילה אופקית עם עכבר (לבדיקה בדסקטופ) — לא משפיע על מגע
export function debounce(fn, ms = 160) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
