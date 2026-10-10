// עגלת קניות + קופונים + תשלום
import { CONFIG } from './config.js';
import { storage, haptic, openExternal } from './native.js';
import { esc, money, icon, el, toast, openSheet, $, $$ } from './ui.js';

const KEY = 'xp_cart';
let items = storage.get(KEY, []).filter((i) => i && i.name && Number(i.price) > 0);
let coupon = null; // {code, amount}
let delivery = false;
let address = storage.get('xp_addr', '');
const subs = [];

export const cart = {
  get items() { return items; },
  count: () => items.reduce((s, i) => s + i.q, 0),
  subtotal: () => items.reduce((s, i) => s + i.price * i.q, 0),
  total() { return Math.max(0, this.subtotal() + (delivery ? CONFIG.deliveryFee : 0) - (coupon ? coupon.amount : 0)); },
  onChange: (fn) => subs.push(fn),
  add({ id, name, price, emoji }) {
    const sid = String(id || name + price);
    const ex = items.find((i) => i.id === sid);
    if (ex) ex.q += 1; else items.push({ id: sid, name, price: Number(price), emoji: emoji || '📦', q: 1 });
    save(); haptic.success();
    toast('נוסף לעגלה · ' + name, 'ok');
    bump();
  },
  qty(id, d) {
    const it = items.find((i) => i.id === id); if (!it) return;
    it.q += d; if (it.q <= 0) items = items.filter((i) => i !== it);
    haptic.select(); save();
  },
  clear() { items = []; coupon = null; save(); },
};

function save() {
  storage.set(KEY, items);
  if (coupon && cart.subtotal() < CONFIG.minCouponTotal) coupon = null;
  subs.forEach((fn) => fn());
}
function bump() {
  $$('.cart-btn').forEach((b) => { b.classList.remove('bump'); void b.offsetWidth; b.classList.add('bump'); });
}

async function applyCoupon(code) {
  code = (code || '').trim().toUpperCase();
  if (!code) return { ok: false, msg: 'הכנס קוד קופון' };
  const check = (amount, min) => {
    min = Number(min || CONFIG.minCouponTotal);
    if (cart.subtotal() < min) return { ok: false, msg: 'הקופון פעיל בקנייה מעל ' + money(min) };
    coupon = { code, amount: Number(amount || 50) };
    return { ok: true, msg: 'הקופון הוחל — ' + money(coupon.amount) + ' הנחה' };
  };
  if (CONFIG.knownCoupons[code]) return check(CONFIG.knownCoupons[code]);
  try {
    const r = await fetch(CONFIG.couponApi, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ code, token: CONFIG.couponToken }),
    });
    const d = await r.json();
    if (d.valid) return check(d.discount, d.min_purchase);
    coupon = null; return { ok: false, msg: d.error || 'קוד לא תקין' };
  } catch (e) {
    if (/^XP\d{2}-[A-Z0-9]{4}-[A-Z0-9]{6}$/.test(code)) return check(50);
    return { ok: false, msg: 'לא ניתן לבדוק את הקופון כרגע' };
  }
}

function orderText() {
  const lines = items.map((i) => `${i.emoji} ${i.name} ×${i.q} = ${money(i.price * i.q)}`).join('\n');
  const c = coupon ? `\nקופון: ${coupon.code} (−${money(coupon.amount)})` : '';
  const d = delivery ? `\nמשלוח: ${address || 'לא הוזנה כתובת'} (+${money(CONFIG.deliveryFee)})` : '\nאיסוף עצמי / תיאום';
  return `שלום, הזמנה חדשה מהאפליקציה:\n\n${lines}${c}${d}\n\nסה"כ: ${money(cart.total())}`;
}
const wa = (text) => `https://wa.me/${CONFIG.whatsapp}?text=${encodeURIComponent(text)}`;

async function checkout(method) {
  if (!items.length) { toast('העגלה ריקה'); return; }
  if (delivery && !address.trim()) { toast('נא להזין כתובת למשלוח', 'warn'); haptic.warn(); $('#c-addr')?.focus(); return; }
  haptic.medium();
  if (method === 'robin') {
    const url = `${CONFIG.robinPay}?amount=${encodeURIComponent(cart.total())}&order_id=xpa${Date.now().toString(36).slice(-8)}`;
    await openExternal(url, { inApp: true });
    return;
  }
  if (method === 'grow') {
    await openExternal(CONFIG.growPay, { inApp: true });
    setTimeout(() => openExternal(wa('שילמתי ב-Grow\n' + orderText())), 600);
    return;
  }
  openExternal(wa(orderText()));
}

export function openCart() {
  const s = openSheet(`<div class="cart-sheet">
      <header class="sheet-head"><h2>העגלה שלי</h2><button class="icon-btn" data-close aria-label="סגור">${icon('x')}</button></header>
      <div class="c-list"></div>
      <div class="c-foot"></div>
    </div>`, { cls: 'tall' });
  const root = s.el;
  const render = () => {
    const list = $('.c-list', root), foot = $('.c-foot', root);
    if (!items.length) {
      list.innerHTML = `<div class="empty"><div class="empty-ic">${icon('cart')}</div><b>העגלה ריקה</b><span>אפשר להוסיף מכשירים, אביזרים ותיקונים מהמחירון</span></div>`;
      foot.innerHTML = '';
      return;
    }
    list.innerHTML = items.map((i) => `
      <div class="c-item" data-id="${esc(i.id)}">
        <div class="c-emoji">${esc(i.emoji)}</div>
        <div class="c-info"><div class="c-name">${esc(i.name)}</div><div class="c-price">${money(i.price)}</div></div>
        <div class="stepper">
          <button data-q="1" aria-label="הוסף">${icon('plus')}</button>
          <span>${i.q}</span>
          <button data-q="-1" aria-label="הפחת">${i.q === 1 ? icon('trash') : icon('minus')}</button>
        </div>
      </div>`).join('');
    const sub = cart.subtotal();
    foot.innerHTML = `
      <div class="c-opt">
        <label class="switch-row"><span>${icon('truck')} משלוח עד הבית <small>+${money(CONFIG.deliveryFee)}</small></span>
          <input type="checkbox" id="c-del" ${delivery ? 'checked' : ''}><i class="switch"></i></label>
        ${delivery ? `<input class="field" id="c-addr" placeholder="כתובת מלאה למשלוח" value="${esc(address)}" autocomplete="street-address">` : ''}
      </div>
      <div class="c-coupon-title">🎟️ קוד קופון מהבוט</div>
      <div class="c-coupon">
        <input class="field" id="c-code" placeholder="קוד קופון" value="${esc(coupon?.code || '')}" autocapitalize="characters">
        <button class="btn ghost" id="c-apply">החל</button>
      </div>
      ${coupon ? '' : `<button class="coupon-get" data-getcoupon>${icon('chat')}<span>אין לך קופון? <b>שלחו "קופון" לבוט בוואטסאפ וקבלו ₪50 הנחה</b></span></button>`}
      <div class="c-msg" id="c-msg">${coupon ? 'קופון ' + esc(coupon.code) + ' פעיל' : sub < CONFIG.minCouponTotal ? 'קופונים פעילים בקנייה מעל ' + money(CONFIG.minCouponTotal) : ''}</div>
      <div class="c-sum">
        <div><span>סכום ביניים</span><span>${money(sub)}</span></div>
        ${delivery ? `<div><span>משלוח</span><span>${money(CONFIG.deliveryFee)}</span></div>` : ''}
        ${coupon ? `<div class="disc"><span>הנחת קופון</span><span>−${money(coupon.amount)}</span></div>` : ''}
        <div class="tot"><span>סה"כ לתשלום</span><span>${money(cart.total())}</span></div>
      </div>
      <button class="btn primary big" data-pay="robin">${icon('card')} תשלום מאובטח בכרטיס</button>
      <div class="pay-row">
        <button class="btn soft" data-pay="grow">Grow · ביט / אשראי</button>
        <button class="btn wa" data-pay="wa">${icon('chat')} הזמנה בוואטסאפ</button>
      </div>
      <p class="fine">${icon('lock')} התשלום מתבצע בדף סליקה מאובטח של ספק התשלומים</p>`;
  };
  render();
  root.addEventListener('click', async (e) => {
    const q = e.target.closest('[data-q]');
    if (q) { cart.qty(q.closest('.c-item').dataset.id, Number(q.dataset.q)); render(); return; }
    if (e.target.closest('[data-getcoupon]')) { openExternal(`https://wa.me/${CONFIG.whatsappBot}?text=${encodeURIComponent('קופון')}`); return; }
    const p = e.target.closest('[data-pay]');
    if (p) { checkout(p.dataset.pay); return; }
    if (e.target.closest('#c-apply')) {
      const msg = $('#c-msg', root); msg.textContent = 'בודק…'; msg.className = 'c-msg';
      const r = await applyCoupon($('#c-code', root).value);
      if (r.ok) haptic.success(); else haptic.warn();
      render();
      const m2 = $('#c-msg', root); m2.textContent = r.msg; m2.className = 'c-msg ' + (r.ok ? 'ok' : 'bad');
    }
  });
  root.addEventListener('change', (e) => {
    if (e.target.id === 'c-del') { delivery = e.target.checked; haptic.select(); render(); }
  });
  root.addEventListener('input', (e) => {
    if (e.target.id === 'c-addr') { address = e.target.value; storage.set('xp_addr', address); }
  });
}

export function cartButton() {
  return `<button class="icon-btn cart-btn" data-cart aria-label="עגלה">${icon('cart')}<b class="badge" ${cart.count() ? '' : 'hidden'}>${cart.count()}</b></button>`;
}
export function refreshBadges() {
  const n = cart.count();
  $$('.cart-btn .badge').forEach((b) => { b.textContent = n; b.hidden = !n; });
}
cart.onChange(refreshBadges);
document.addEventListener('click', (e) => { if (e.target.closest('[data-cart]')) openCart(); });
