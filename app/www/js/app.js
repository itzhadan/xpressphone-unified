// נקודת הכניסה של האפליקציה
import { initNative, hideSplash, storage } from './native.js';
import { loadAll, refreshLive } from './data.js';
import { registerTab, showTab, back, depth, hasSheet, closeSheet, getTab, $, $$ } from './ui.js';
import { homeScreen, repairsScreen, shopScreen, moreScreen } from './views.js';
import { aiScreen, wireKeyboard } from './ai.js';
import { checkStatus } from './api.js';
import { refreshBadges } from './cart.js';
import { initTheme } from './theme.js';
import { playIntro } from './intro.js';

async function boot() {
  await storage.restore(['xp_theme', 'xp_cart', 'xp_site_token', 'xp_site_user', 'xp_visitor_id', 'xp_bookings', 'xp_contact', 'xp_ai_model']);
  initTheme();
  await initNative({
    onBack() {
      if (window.__lbClose) { window.__lbClose(); return true; }
      if (hasSheet()) return closeSheet();
      if (depth()) return back();
      if (getTab() !== 'home') { showTab('home'); return true; }
      return false;
    },
    onResume() { refreshLive(); checkStatus(); },
  });
  try {
    await loadAll();
  } catch (e) {
    document.body.innerHTML = '<p style="padding:40px;text-align:center">שגיאה בטעינת האפליקציה</p>';
    return;
  }
  registerTab('home', homeScreen);
  registerTab('repairs', repairsScreen);
  registerTab('ai', aiScreen);
  registerTab('shop', shopScreen);
  registerTab('more', moreScreen);
  $$('#tabbar .tab').forEach((b) => b.addEventListener('click', () => showTab(b.dataset.tab)));
  wireKeyboard();
  showTab('home');
  refreshBadges();
  requestAnimationFrame(() => {
    playIntro();
    hideSplash();
    $('#boot').classList.add('gone');
    setTimeout(() => $('#boot')?.remove(), 500);
  });
  refreshLive();
  checkStatus();
}
boot();
