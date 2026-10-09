// מסך כניסה / הרשמה (לא חובה — פותח את העוזר החכם)
import { account, login, logout, deleteAccount } from './api.js';
import { CONFIG } from './config.js';
import { openExternal } from './native.js';
import { haptic } from './native.js';
import { el, esc, icon, openSheet, toast, $ } from './ui.js';

export function openAuth({ register = false, reason = '' } = {}) {
  let mode = register;
  const s = openSheet(`<div class="auth">
      <header class="sheet-head"><span></span><button class="icon-btn" data-close aria-label="סגור">${icon('x')}</button></header>
      <div class="auth-hero">
        <div class="auth-badge">${icon('spark')}</div>
        <h2 id="a-title"></h2>
        <p id="a-sub"></p>
      </div>
      <form id="a-form" class="auth-form" autocomplete="on" novalidate>
        <input class="field" id="a-user" name="username" placeholder="שם משתמש" autocomplete="username" autocapitalize="none" autocorrect="off" spellcheck="false" maxlength="40">
        <div class="pin-wrap">
          <input class="field pin" id="a-pin" name="pin" placeholder="סיסמה · 4 ספרות" inputmode="numeric" pattern="[0-9]*" maxlength="4" type="password">
          <button type="button" class="pin-eye" id="a-eye" aria-label="הצג סיסמה">👁</button>
        </div>
        <div class="err" id="a-err" role="alert"></div>
        <button class="btn primary big" id="a-go" type="submit"></button>
      </form>
      <button class="auth-switch" id="a-switch" type="button"></button>
      <ul class="perks">
        <li>${icon('spark')}<span><b>עוזר AI חכם</b> — שאלות על תקלות, מכשירים ומחירים</span></li>
        <li>${icon('chat')}<span><b>תמונה, קול ווידאו</b> — מצלמים תקלה ומקבלים הסבר</span></li>
        <li>${icon('clock')}<span><b>השיחות נשמרות</b> — ממשיכים מכל מכשיר</span></li>
      </ul>
      <p class="fine">ההרשמה חינמית ולא חובה · כל שאר האפליקציה פתוחה לכולם</p>
    </div>`, { cls: 'auth-sheet' });
  const r = s.el;
  const paint = () => {
    $('#a-title', r).textContent = mode ? 'הרשמה מהירה' : 'כניסה לחשבון';
    $('#a-sub', r).textContent = reason || (mode ? 'בוחרים שם משתמש וסיסמה של 4 ספרות — וזהו.' : 'היכנסו כדי להשתמש בעוזר החכם.');
    $('#a-go', r).textContent = mode ? 'יצירת חשבון' : 'כניסה';
    $('#a-switch', r).innerHTML = mode ? 'כבר יש לי חשבון · <b>כניסה</b>' : 'אין לי חשבון · <b>הרשמה</b>';
    $('#a-pin', r).autocomplete = mode ? 'new-password' : 'current-password';
    $('#a-err', r).textContent = '';
  };
  paint();
  $('#a-switch', r).onclick = () => { mode = !mode; haptic.select(); paint(); };
  $('#a-eye', r).onclick = () => { const p = $('#a-pin', r); p.type = p.type === 'password' ? 'text' : 'password'; };
  $('#a-pin', r).addEventListener('input', (e) => { e.target.value = e.target.value.replace(/\D/g, '').slice(0, 4); });
  $('#a-form', r).onsubmit = async (e) => {
    e.preventDefault();
    const u = $('#a-user', r).value.trim(), p = $('#a-pin', r).value.trim(), err = $('#a-err', r), go = $('#a-go', r);
    if (!u || !p) { err.textContent = 'נא למלא שם משתמש וסיסמה'; haptic.warn(); return; }
    if (!/^\d{4}$/.test(p)) { err.textContent = 'הסיסמה היא 4 ספרות'; haptic.warn(); return; }
    go.disabled = true; go.textContent = mode ? 'נרשם…' : 'בודק…'; err.textContent = '';
    try {
      await login(u, p, mode);
      haptic.success(); s.close();
      toast(`שלום ${account.user} 👋`, 'ok');
    } catch (ex) {
      haptic.warn(); err.textContent = /fetch|network|Failed/i.test(ex.message) ? 'אין חיבור לשרת. נסו שוב.' : ex.message;
      go.disabled = false; paint();
    }
  };
  setTimeout(() => $('#a-user', r)?.focus(), 380);
}

export function confirmLogout() {
  const s = openSheet(`<div style="text-align:center;padding:8px 0 4px">
      <h2 class="detail-title">להתנתק מ-${esc(account.user)}?</h2>
      <p class="muted" style="margin:8px 0 18px">אפשר להיכנס שוב בכל רגע. השיחות שמורות בחשבון.</p>
      <div class="sheet-actions two"><button class="btn soft" data-close>ביטול</button><button class="btn primary" id="lo-go" style="background:var(--bad);color:#fff">התנתקות</button></div>
    </div>`);
  $('#lo-go', s.el).onclick = () => { logout(); haptic.medium(); s.close(); toast('התנתקת'); };
}

// מחיקת חשבון (דרישה של Apple ו-Google לאפליקציות עם הרשמה)
export function confirmDelete() {
  const s = openSheet(`<div style="padding:4px 2px 0">
      <h2 class="detail-title">מחיקת החשבון</h2>
      <p class="muted" style="margin:8px 0 18px;font-size:15px">החשבון <b>${esc(account.user)}</b> וכל השיחות השמורות יימחקו לצמיתות. לא ניתן לשחזר.</p>
      <div class="sheet-actions two"><button class="btn soft" data-close>ביטול</button><button class="btn primary" id="del-go" style="background:var(--bad);color:#fff">מחיקה לצמיתות</button></div>
    </div>`);
  $('#del-go', s.el).onclick = async () => {
    const user = account.user;
    const ok = await deleteAccount();
    if (!ok) openExternal(`https://wa.me/${CONFIG.whatsapp}?text=${encodeURIComponent('בקשה למחיקת חשבון באפליקציה\nשם משתמש: ' + user)}`);
    logout(); haptic.medium(); s.close();
    toast(ok ? 'החשבון נמחק' : 'בקשת המחיקה נשלחה');
  };
}
