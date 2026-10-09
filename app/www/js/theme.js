// מצב יום / לילה — נשמר בטלפון. ברירת מחדל: לפי הגדרות הטלפון
import { storage, haptic } from './native.js';
import { icon, $$ } from './ui.js';

const mq = matchMedia('(prefers-color-scheme: dark)');
let mode = 'auto'; // 'auto' | 'light' | 'dark'

export const isDark = () => document.documentElement.classList.contains('dark');

function apply(animate) {
  const dark = mode === 'dark' || (mode === 'auto' && mq.matches);
  const root = document.documentElement;
  if (animate) { root.classList.add('theme-anim'); setTimeout(() => root.classList.remove('theme-anim'), 450); }
  root.classList.toggle('dark', dark);
  try { window.Capacitor?.Plugins?.StatusBar?.setStyle({ style: dark ? 'DARK' : 'LIGHT' }); } catch (e) {}
  $$('.theme-btn').forEach((b) => { b.innerHTML = icon(dark ? 'sun' : 'moon'); b.setAttribute('aria-label', dark ? 'מצב יום' : 'מצב לילה'); });
}

export function toggleTheme() {
  mode = isDark() ? 'light' : 'dark';
  storage.set('xp_theme', mode);
  haptic.select();
  apply(true);
}

export const themeButton = () => `<button class="icon-btn theme-btn" data-theme-toggle aria-label="${isDark() ? 'מצב יום' : 'מצב לילה'}">${icon(isDark() ? 'sun' : 'moon')}</button>`;

export function initTheme() {
  mode = storage.get('xp_theme', 'auto');
  apply(false);
  mq.addEventListener?.('change', () => { if (mode === 'auto') apply(true); });
  document.addEventListener('click', (e) => { if (e.target.closest('[data-theme-toggle]')) toggleTheme(); });
}
