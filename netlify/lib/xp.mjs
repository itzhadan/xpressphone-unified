// Xpressphone's one price list: Total Phone's price × 3, by Total Phone's SKU (the SKU is Xpressphone's SKU too).
// Total Phone's whole list comes from total-phone.com/api/partner-prices?all=1 (key TP_PARTNER_KEY in Netlify env),
// kept in Netlify Blobs "xp-pricelist" and refreshed when older than 10 minutes, so every page answers right away.
// Yitzhak's own stock (Blobs "xp-stock") is added on top: an item is available if Total Phone OR Xpressphone has it.
// Only the admin (TP_PRICE_USERS, default "Leviydan") ever sees Total Phone's price.
import crypto from "node:crypto";
import { getStore } from "@netlify/blobs";

export const FACTOR = 3;
const ACCOUNTS = "https://walev.pythonanywhere.com";
const FEED = "https://total-phone.com/api/partner-prices";
const ORIGINS = ["https://expresphone.com", "https://www.expresphone.com", "capacitor://localhost", "https://localhost", "http://localhost", "ionic://localhost"];
const STALE = 10 * 60 * 1000;

export const cors = req => {
  const o = req.headers.get("origin") || "";
  return ORIGINS.includes(o) ? { "Access-Control-Allow-Origin": o, "Access-Control-Allow-Headers": "X-Site-Token, X-Partner-Key, Content-Type", "Access-Control-Allow-Methods": "GET, POST, OPTIONS", "Vary": "Origin" } : {};
};
export const json = (req, o, s = 200, extra = {}) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", ...cors(req), ...extra } });

export const x3 = p => Math.round(Number(p || 0) * FACTOR * 100) / 100;

// The AI server reads "מקור"/"קישור"/"link"/"source" as "send web links" (iPhone screens are "מקורי"), so say "Original".
export const safe = t => String(t || "").replace(/מקור[֐-׿]*/g, "Original").replace(/קישור[֐-׿]*|לינק[֐-׿]*|\b(link|url|source)\b/gi, "").replace(/\s{2,}/g, " ").trim();

// Who is signed in (asks the account server). Returns the username or null.
export async function whoIs(token) {
  if (!token) return null;
  try {
    const r = await fetch(`${ACCOUNTS}/api/ai/site-status?ts=${Date.now()}`, {
      signal: AbortSignal.timeout(4000),
      headers: { "X-Site-Token": token, Origin: "https://www.expresphone.com", Referer: "https://www.expresphone.com/", "X-Client": "xpressphone-site" },
    });
    if (!r.ok) return null;
    const d = await r.json().catch(() => ({}));
    return typeof d.site_user === "string" ? d.site_user : null;
  } catch { return null; }
}
// The WhatsApp bot asks server-to-server with the same partner key; it decides itself which numbers see the admin fields.
export function trusted(req) {
  const k = process.env.TP_PARTNER_KEY || "", g = req.headers.get("x-partner-key") || "";
  const a = Buffer.from(k), b = Buffer.from(g);
  return k.length >= 24 && a.length === b.length && crypto.timingSafeEqual(a, b);
}
export async function isAdmin(req) {
  if (trusted(req)) return true;
  const user = await whoIs(req.headers.get("x-site-token"));
  const allowed = (process.env.TP_PRICE_USERS || "Leviydan").split(",").map(s => s.trim().toLowerCase()).filter(Boolean);
  return !!user && allowed.includes(user.toLowerCase());
}

// ---------- Total Phone's whole list ----------
const listStore = () => getStore({ name: "xp-pricelist" });
let mem = null, memAt = 0, refreshing = null;

async function pull() {
  const key = process.env.TP_FEED_KEY || process.env.TP_PARTNER_KEY;
  if (!key) return null;
  const r = await fetch(FEED + "?all=1", { headers: { "X-Partner-Key": key }, signal: AbortSignal.timeout(15000) }).catch(() => null);
  if (!r || !r.ok) return null;
  const d = await r.json().catch(() => null);
  const items = d && Array.isArray(d.items) ? d.items.filter(i => i && i.sku) : [];
  if (!items.length) return null;
  const at = Date.now();
  await listStore().setJSON("tp", { at, items }).catch(() => {});
  mem = items; memAt = at;
  return items;
}
function refresh() { if (!refreshing) refreshing = pull().finally(() => { refreshing = null; }); return refreshing; }

// Total Phone items [{name,type,sku,price,inStock,cat,img}], answered from the saved copy; refreshed in the background.
export async function tpList(context) {
  if (mem && Date.now() - memAt < STALE) return mem;
  const saved = await listStore().get("tp", { type: "json" }).catch(() => null);
  if (saved && Array.isArray(saved.items) && saved.items.length) {
    mem = saved.items; memAt = saved.at || 0;
    if (Date.now() - memAt >= STALE) { const job = refresh(); if (context && context.waitUntil) context.waitUntil(job); }
    return mem;
  }
  return (await refresh()) || [];
}
export const listAge = () => memAt;

// ---------- Xpressphone's own stock ----------
const stockStore = () => getStore({ name: "xp-stock", consistency: "strong" });
export async function myStock() {
  return (await stockStore().get("counts", { type: "json" }).catch(() => null)) || {};
}
export async function changeStock(sku, { set, add, note = "", by = "" }) {
  const counts = await myStock();
  const before = Number(counts[sku] || 0);
  let after = set !== undefined ? Number(set) : before + Number(add || 0);
  if (!Number.isFinite(after) || after < 0) after = 0;
  after = Math.floor(after);
  if (after) counts[sku] = after; else delete counts[sku];
  await stockStore().setJSON("counts", counts);
  const log = (await stockStore().get("log", { type: "json" }).catch(() => null)) || [];
  log.unshift({ at: Date.now(), sku, before, after, note: String(note).slice(0, 120), by });
  await stockStore().setJSON("log", log.slice(0, 1000)).catch(() => {});
  return after;
}
export async function stockLog() {
  return (await stockStore().get("log", { type: "json" }).catch(() => null)) || [];
}

// One row of Xpressphone's list. Admin rows also carry Total Phone's price and stock.
export function row(it, mine, admin) {
  const own = Number(mine[it.sku] || 0);
  const out = { sku: it.sku, name: safe(it.name), type: safe(it.type), cat: it.cat || "", img: it.img || "", price: x3(it.price), inStock: !!it.inStock || own > 0 };
  if (admin) Object.assign(out, { tpPrice: Number(it.price), tpStock: !!it.inStock, mine: own });
  return out;
}
