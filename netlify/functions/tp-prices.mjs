// Xpressphone's price list for the AI (site, app): items that match a question, with Xpressphone's price (Total Phone × 3).
// GET /api/tp-prices?q=סוללה A52   header X-Site-Token (optional)
// Everyone gets Xpressphone's price; the admin (TP_PRICE_USERS, default Leviydan) also gets Total Phone's price + his own stock.
// Matching uses Total Phone's smart search (partner-prices?q=), then the result is priced ×3 here.
import { json, isAdmin, myStock, row, cors } from "../lib/xp.mjs";
import { servicesFor } from "../lib/services.mjs";
const FEED = "https://total-phone.com/api/partner-prices";

export default async (req) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers: cors(req) });
  const key = process.env.TP_PARTNER_KEY;
  const q = (new URL(req.url).searchParams.get("q") || "").slice(0, 300);
  if (!q.trim()) return json(req, { items: [] });
  // Common repairs (data transfer, corrosion...) have fixed prices and come first
  const services = servicesFor(q);
  if (!key) return json(req, { items: services, off: true });
  const [admin, mine, r] = await Promise.all([
    isAdmin(req),
    myStock(),
    fetch(FEED + "?q=" + encodeURIComponent(q), { headers: { "X-Partner-Key": key }, signal: AbortSignal.timeout(5000) }).catch(() => null),
  ]);
  if (!r || !r.ok) return json(req, { items: services, error: "feed" });
  const d = await r.json().catch(() => ({}));
  const items = [...services, ...(Array.isArray(d.items) ? d.items.slice(0, 14).map(x => row(x, mine, admin)) : [])];
  return json(req, { admin, items });
};
export const config = { path: "/api/tp-prices" };
