// שכבת חיבור לפיצ'רים של הטלפון (Capacitor) — עם גיבוי לדפדפן רגיל
const Cap = window.Capacitor;
const P = (Cap && Cap.Plugins) || {};
export const isNative = !!(Cap && Cap.isNativePlatform && Cap.isNativePlatform());
export const platform = (Cap && Cap.getPlatform && Cap.getPlatform()) || 'web';

export const haptic = {
  tap()     { try { P.Haptics?.impact({ style: 'LIGHT' }); } catch (e) {} },
  medium()  { try { P.Haptics?.impact({ style: 'MEDIUM' }); } catch (e) {} },
  success() { try { P.Haptics?.notification({ type: 'SUCCESS' }); } catch (e) {} },
  warn()    { try { P.Haptics?.notification({ type: 'WARNING' }); } catch (e) {} },
  select()  { try { P.Haptics?.selectionChanged(); } catch (e) {} },
};

// פתיחת קישור חיצוני: אפליקציות (וואטסאפ/טלפון/ווייז) נפתחות ישירות,
// דפי תשלום ואתרים — בדפדפן מובנה בתוך האפליקציה
export async function openExternal(url, { inApp = false } = {}) {
  if (inApp && P.Browser) {
    try { await P.Browser.open({ url, presentationStyle: 'popover', toolbarColor: '#05070f' }); return; } catch (e) {}
  }
  // באפליקציה: ניווט לכתובת חיצונית נפתח אוטומטית באפליקציה המתאימה (וואטסאפ / חייגן / Waze / דפדפן)
  if (isNative || /^(tel:|mailto:)/.test(url)) { location.href = url; return; }
  window.open(url, '_blank', 'noopener');
}

export async function share({ title, text, url }) {
  try {
    if (P.Share) { await P.Share.share({ title, text, url, dialogTitle: title }); return true; }
    if (navigator.share) { await navigator.share({ title, text, url }); return true; }
  } catch (e) { return false; }
  try { await navigator.clipboard.writeText([text, url].filter(Boolean).join('\n')); return 'copied'; } catch (e) {}
  return false;
}

// שמירת קובץ (PDF / MP3 / תמלול) — בטלפון: נשמר ונפתח חלון שיתוף/שמירה. בדפדפן: הורדה רגילה
export async function saveFile(blob, filename, title = filename) {
  if (isNative && P.Filesystem && P.Share) {
    const b64 = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result).split(',')[1]); r.onerror = rej; r.readAsDataURL(blob); });
    const { uri } = await P.Filesystem.writeFile({ path: filename, data: b64, directory: 'CACHE' });
    await P.Share.share({ title, files: [uri], dialogTitle: title });
    return true;
  }
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a'); a.href = url; a.download = filename; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  return true;
}

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch (e) {}
  try { const t = document.createElement('textarea'); t.value = text; document.body.appendChild(t); t.select(); document.execCommand('copy'); t.remove(); return true; } catch (e) { return false; }
}

export const storage = {
  get(k, def) {
    try { const v = localStorage.getItem(k); return v == null ? def : JSON.parse(v); } catch (e) { return def; }
  },
  set(k, v) {
    try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {}
    // גיבוי ל-Preferences של המערכת (שורד ניקוי WebView ב-iOS)
    try { P.Preferences?.set({ key: k, value: JSON.stringify(v) }); } catch (e) {}
  },
  async restore(keys) {
    if (!P.Preferences) return;
    for (const k of keys) {
      try {
        if (localStorage.getItem(k) != null) continue;
        const { value } = await P.Preferences.get({ key: k });
        if (value != null) localStorage.setItem(k, value);
      } catch (e) {}
    }
  },
};

export async function initNative({ onBack, onResume } = {}) {
  document.documentElement.dataset.platform = platform;
  if (!isNative) return;
  // צבע הטקסט בשורת הסטטוס עוקב אחרי מצב בהיר/כהה של הטלפון
  const syncBar = () => { try { P.StatusBar?.setStyle({ style: matchMedia('(prefers-color-scheme: dark)').matches ? 'DARK' : 'LIGHT' }); } catch (e) {} };
  syncBar();
  try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', syncBar); } catch (e) {}
  try { P.Keyboard?.setAccessoryBarVisible?.({ isVisible: true }); } catch (e) {}
  try {
    P.App?.addListener('backButton', () => { if (!onBack || !onBack()) P.App.minimizeApp?.(); });
    P.App?.addListener('resume', () => onResume && onResume());
  } catch (e) {}
}

export function hideSplash() {
  try { P.SplashScreen?.hide({ fadeOutDuration: 250 }); } catch (e) {}
}

// קישורים חיצוניים בתוך תוכן (למשל בתשובות ה-AI)
document.addEventListener('click', (e) => {
  const a = e.target.closest('a[href]');
  if (!a) return;
  const href = a.getAttribute('href');
  if (/^(https?:|tel:|mailto:)/.test(href)) { e.preventDefault(); openExternal(href, { inApp: /^https?:/.test(href) && !/wa\.me|t\.me|waze\.com/.test(href) }); }
});
