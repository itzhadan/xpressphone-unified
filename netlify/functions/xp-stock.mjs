// Xpressphone's own stock, by SKU. Admin only (X-Site-Token of Leviydan).
// GET  /api/xp-stock            → { counts: {sku: n}, log: [...] }
// POST /api/xp-stock {sku, set} or {sku, add: -1, note: "תיקון"}  → { sku, count }
import { json, isAdmin, myStock, changeStock, stockLog, cors, whoIs } from "../lib/xp.mjs";

export default async (req) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers: cors(req) });
  if (!(await isAdmin(req))) return json(req, { error: "admin" }, 403);
  if (req.method === "GET") return json(req, { counts: await myStock(), log: (await stockLog()).slice(0, 200) });
  if (req.method !== "POST") return json(req, { error: "method" }, 405);
  const b = await req.json().catch(() => ({}));
  const sku = String(b.sku || "").trim().slice(0, 40);
  if (!sku) return json(req, { error: "sku" }, 400);
  if (b.set === undefined && b.add === undefined) return json(req, { error: "set/add" }, 400);
  const by = (await whoIs(req.headers.get("x-site-token"))) || "";
  const count = await changeStock(sku, { set: b.set, add: b.add, note: b.note || "", by });
  return json(req, { sku, count });
};
export const config = { path: "/api/xp-stock" };
