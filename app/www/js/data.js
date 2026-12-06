// טעינת נתונים: מגיעים ארוזים בתוך האפליקציה (עובד גם בלי אינטרנט)
// ומלאי יד 2 מתעדכן מהאתר החי בכל פתיחה
import { CONFIG } from './config.js';
import { storage } from './native.js';

export const DB = { repairs: null, gadgets: null, shop: null, stories: null, gallery: null, privacy: null };
const subs = [];
export const onData = (fn) => subs.push(fn);

const load = (f) => fetch(`data/${f}.json`).then((r) => r.json());

export async function loadAll() {
  const [repairs, gadgets, shop, stories, gallery, privacy] = await Promise.all(
    ['repairs', 'gadgets', 'shop', 'stories', 'gallery', 'privacy'].map(load));
  Object.assign(DB, { repairs, gadgets, shop, stories, gallery, privacy });
  const cached = storage.get('xp_live_used', null);
  if (Array.isArray(cached) && cached.length) DB.shop.used = cached;
  // מספור חיפוש מחירון
  DB.repairRows = [];
  repairs.brands.forEach((b) => b.rows.forEach((r) => DB.repairRows.push({ ...r, brand: b.id, brandName: b.name, brandEmoji: b.emoji })));
}

function mapUsed(list) {
  return list
    .filter((it) => it && it.status !== 'sold' && it.name && Number(it.price) > 0)
    .map((it) => ({
      id: 'u' + it.id,
      name: String(it.name).trim().replace(/\s+/g, ' '),
      price: Number(it.price),
      condition: it.condition || '',
      notes: it.notes || '',
      status: it.status,
      image: it.image || null,
      images: Array.isArray(it.images) && it.images.length ? it.images : (it.image ? [it.image] : []),
      added: it.added || '',
      emoji: it.emoji || '📱',
    }));
}

export async function refreshLive() {
  try {
    const ctrl = new AbortController();
    const t = setTimeout(() => ctrl.abort(), 12000);
    const r = await fetch(CONFIG.siteUrl + CONFIG.liveShopData + '?ts=' + Date.now(), { cache: 'no-store', signal: ctrl.signal });
    clearTimeout(t);
    if (!r.ok) return false;
    const data = await r.json();
    if (!Array.isArray(data)) return false;
    const used = mapUsed(data);
    DB.shop.used = used;
    storage.set('xp_live_used', used);
    subs.forEach((fn) => fn('used'));
    return true;
  } catch (e) { return false; }
}

// חיפוש חכם במחירון — כולל כינויים בעברית
const ALIASES = [
  [/אייפון|איפון|אפל/g, 'iphone'], [/סמסונג/g, 'samsung'], [/גלקסי/g, 'galaxy'],
  [/שיאומי|שאומי/g, 'xiaomi'], [/רדמי/g, 'redmi'], [/פוקו/g, 'poco'], [/פיקסל|גוגל/g, 'pixel'],
  [/וואווי|הואווי/g, 'huawei'], [/אונור|הונור/g, 'honor'], [/נוקיה/g, 'nokia'], [/פרו/g, 'pro'],
  [/מקס/g, 'max'], [/פלוס/g, 'plus'], [/אולטרה/g, 'ultra'], [/מיני/g, 'mini'], [/אייפד/g, 'ipad'],
];
export function norm(s) {
  s = String(s || '').toLowerCase();
  ALIASES.forEach(([re, v]) => (s = s.replace(re, ' ' + v + ' ')));
  return s.replace(/\+/g, ' plus ').replace(/[\/(),·–-]/g, ' ').replace(/\s+/g, ' ').trim();
}
export function searchRepairs(q, brand) {
  const toks = norm(q).split(' ').filter(Boolean);
  return DB.repairRows.filter((r) => {
    if (brand && brand !== 'all' && r.brand !== brand) return false;
    if (!toks.length) return true;
    const hay = norm([r.model, r.q, r.type, r.series, r.brandName, r.brand === 'samsung' ? 'samsung galaxy' : '', r.brand === 'apple' ? 'iphone apple' : '', r.brand === 'battery' ? 'סוללה battery' : 'מסך screen'].join(' '));
    return toks.every((t) => (/^\d+$/.test(t) ? new RegExp('(^|\\D)' + t).test(hay) : hay.includes(t)));
  });
}
