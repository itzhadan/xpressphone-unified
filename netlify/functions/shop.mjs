// The shop's stock (used phones, parts, accessories) — one live list for the site, the app and old app versions.
// Kept in Netlify Blobs "xp-shop", so a change shows everywhere at once, with no GitHub token and no site rebuild.
//   GET  /shop-data.json  (and /api/shop)  → the list, as before (everyone; shop.html and every app version read it)
//   POST /api/shop  (admin only, header X-Site-Token of Leviydan)
//        {action:"add",    item:{type,name,price,cost,condition,status,notes}, images:["data:image/jpeg;base64,...", ...]}
//        {action:"update", item:{id,...},  images?: [kept /api/shop-img URL or new data: URL, ...]}   (up to 6 photos; item.image = the first)     {action:"status", id, status}     {action:"delete", id}
// Photos are stored apart (Blobs "img/<id>") and served by /api/shop-img/<id>, so the list stays small.
// The first time, the list is seeded from website/shop-data.json (the file the site published until now).
import { getStore } from "@netlify/blobs";
import seed from "../../website/shop-data.json";
import { json, isAdmin, cors } from "../lib/xp.mjs";

const SITE = "https://www.expresphone.com";
const TYPES = { used: "📱", phone: "📱", tablet: "📟", part: "🔧", accessory: "🎧", service: "⚙️" };
const USED = t => t === "used" || t === "phone" || t === "tablet";
const STATUS = ["available", "reserved", "sold"];
const store = () => getStore({ name: "xp-shop", consistency: "strong" });
const pub = { "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store" };

const MAX_PHOTOS = 6;
async function saveImage(id, dataUrl, key = String(id)) {
  const m = /^data:(image\/(?:jpeg|png|webp));base64,(.+)$/s.exec(String(dataUrl || ""));
  if (!m) return null;
  const buf = Buffer.from(m[2], "base64");
  if (!buf.length || buf.length > 4 * 1024 * 1024) throw new Error("התמונה גדולה מדי");
  const v = Date.now().toString(36);
  await store().set(`img/${key}`, buf, { metadata: { type: m[1], v } });
  return `${SITE}/api/shop-img/${key}?v=${v}`;
}
const imgKey = url => { const m = /\/api\/shop-img\/([\w-]+)/.exec(String(url || "")); return m ? m[1] : null; };
// photos: list of kept URLs (ours) and new data: URLs → list of URLs, in the same order
async function savePhotos(id, list) {
  const out = [];
  for (const x of (Array.isArray(list) ? list : []).slice(0, MAX_PHOTOS)) {
    if (String(x).startsWith("data:")) { const u = await saveImage(id, x, `${id}-${Math.random().toString(36).slice(2, 8)}`); if (u) out.push(u); }
    else if (imgKey(x) && imgKey(x).split("-")[0] === String(id)) out.push(String(x));
  }
  return out;
}
async function dropPhotos(id, keep = []) {
  const keepKeys = new Set(keep.map(imgKey));
  const { blobs = [] } = await store().list({ prefix: `img/${id}` }).catch(() => ({}));
  for (const b of blobs) { const k = b.key.slice(4); if ((k === String(id) || k.startsWith(`${id}-`)) && !keepKeys.has(k)) await store().delete(b.key).catch(() => {}); }
}

async function load() {
  const saved = await store().get("items", { type: "json" }).catch(() => null);
  if (Array.isArray(saved)) return saved;
  // first run: take the published file, move its inline photos out of the list
  const items = [];
  for (const it of Array.isArray(seed) ? seed : []) {
    if (!it || typeof it !== "object") continue;
    const copy = { ...it };
    if (String(copy.image || "").startsWith("data:")) copy.image = (await saveImage(copy.id, copy.image).catch(() => null)) || "";
    items.push(copy);
  }
  await store().setJSON("items", items);
  return items;
}
const save = items => store().setJSON("items", items);

function clean(src, base = {}) {
  const it = { ...base };
  const type = TYPES[src.type] ? src.type : (base.type || "used");
  it.type = type; it.emoji = TYPES[type]; it.category = USED(type) ? "used" : "shop";
  if (src.name !== undefined) it.name = String(src.name).trim().replace(/\s+/g, " ").slice(0, 120);
  if (src.price !== undefined) it.price = Math.round(Number(src.price) * 100) / 100;
  if (src.cost !== undefined) it.cost = Number(src.cost) || 0;
  if (src.condition !== undefined) it.condition = String(src.condition).slice(0, 40);
  if (src.notes !== undefined) it.notes = String(src.notes).trim().slice(0, 600);
  if (src.status !== undefined) it.status = STATUS.includes(src.status) ? src.status : "available";
  it.status = it.status || "available";
  it.condition = it.condition || "מעולה";
  if (!it.name) throw new Error("נא להזין שם מוצר");
  if (!(it.price > 0)) throw new Error("נא להזין מחיר תקין");
  return it;
}

export default async (req) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers: { ...cors(req), "Access-Control-Allow-Headers": "X-Site-Token, Content-Type" } });
  if (req.method === "GET") {
    const items = await load().catch(() => seed);
    return new Response(JSON.stringify(items, null, 1), { headers: { "Content-Type": "application/json; charset=utf-8", ...pub } });
  }
  if (req.method !== "POST") return json(req, { ok: false, error: "method" }, 405);
  if (!(await isAdmin(req))) return json(req, { ok: false, error: "צריך להתחבר כמנהל (leviydan)" }, 403);
  const b = await req.json().catch(() => ({}));
  try {
    let items = await load();
    const find = id => items.findIndex(x => String(x.id) === String(id));
    let item = null;
    if (b.action === "add") {
      const id = Date.now();
      item = clean(b.item || {}, { id, added: new Date().toLocaleDateString("he-IL", { timeZone: "Asia/Jerusalem" }) });
      item.images = await savePhotos(id, b.images || (b.image ? [b.image] : []));
      item.image = item.images[0] || "";
      items = [item, ...items];
    } else if (b.action === "update") {
      const i = find(b.item && b.item.id);
      if (i < 0) throw new Error("הפריט לא נמצא");
      item = clean(b.item, items[i]);
      const photos = Array.isArray(b.images) ? b.images : (b.image ? [b.image] : null);
      if (photos) {
        item.images = await savePhotos(item.id, photos);
        item.image = item.images[0] || "";
        await dropPhotos(item.id, item.images);
      }
      items[i] = item;
    } else if (b.action === "status") {
      const i = find(b.id);
      if (i < 0) throw new Error("הפריט לא נמצא");
      items[i] = item = { ...items[i], status: STATUS.includes(b.status) ? b.status : "available" };
    } else if (b.action === "delete") {
      const i = find(b.id);
      if (i < 0) throw new Error("הפריט לא נמצא");
      items.splice(i, 1);
      await dropPhotos(String(b.id).replace(/[^\w]/g, ""));
    } else throw new Error("פעולה לא מוכרת");
    await save(items);
    return json(req, { ok: true, item, items });
  } catch (e) {
    return json(req, { ok: false, error: e.message || "שגיאה" }, 400);
  }
};
export const config = { path: ["/shop-data.json", "/api/shop"] };
