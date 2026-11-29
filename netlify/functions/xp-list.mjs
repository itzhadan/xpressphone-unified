// Xpressphone's whole price list (parts for labs, lab equipment, devices): Total Phone × 3, by SKU.
// GET /api/xp-list            everyone: sku, name, type, cat, img, price (×3), inStock (Total Phone or own stock)
// GET /api/xp-list + X-Site-Token of the admin: also tpPrice, tpStock, mine (own stock count)
import { json, isAdmin, myStock, row, tpList, listAge, cors } from "../lib/xp.mjs";

export default async (req, context) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers: cors(req) });
  const admin = (req.headers.get("x-site-token") || req.headers.get("x-partner-key")) ? await isAdmin(req) : false;
  const [list, mine] = await Promise.all([tpList(context), myStock()]);
  const items = list.map(it => row(it, mine, admin));
  const cache = admin ? {} : { "Cache-Control": "public, max-age=60", "Netlify-CDN-Cache-Control": "public, max-age=300, stale-while-revalidate=600", "Netlify-Vary": "header=X-Site-Token|X-Partner-Key" };
  return json(req, { at: listAge(), factor: 3, admin, items }, 200, cache);
};
export const config = { path: "/api/xp-list" };
