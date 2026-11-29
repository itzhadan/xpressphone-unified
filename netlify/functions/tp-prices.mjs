// Total Phone's live price list inside Xpressphone's AI, only for allowed signed-in users (for now: Leviydan).
// GET /api/tp-prices?q=סוללה A52   header X-Site-Token: <the user's Xpressphone sign-in>
// 1. asks the account server who the token belongs to; 2. if allowed, asks Total Phone's private feed.
// Netlify → Environment variables: TP_PARTNER_KEY (same value as in Total Phone), TP_PRICE_USERS (default "Leviydan").
const ACCOUNTS = "https://walev.pythonanywhere.com";
const FEED = "https://total-phone.com/api/partner-prices";
const ORIGINS = ["https://expresphone.com", "https://www.expresphone.com", "capacitor://localhost", "https://localhost", "http://localhost", "ionic://localhost"];

const cors = req => {
  const o = req.headers.get("origin") || "";
  return ORIGINS.includes(o) ? { "Access-Control-Allow-Origin": o, "Access-Control-Allow-Headers": "X-Site-Token", "Vary": "Origin" } : {};
};
const json = (req, o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", ...cors(req) } });

async function whoIs(token) {
  if (!token) return null;
  const r = await fetch(`${ACCOUNTS}/api/ai/site-status?ts=${Date.now()}`, {
    signal: AbortSignal.timeout(4000),
    headers: { "X-Site-Token": token, Origin: "https://www.expresphone.com", Referer: "https://www.expresphone.com/", "X-Client": "xpressphone-site" },
  });
  if (!r.ok) return null;
  const d = await r.json().catch(() => ({}));
  return typeof d.site_user === "string" ? d.site_user : null;
}

export default async (req) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers: cors(req) });
  const key = process.env.TP_PARTNER_KEY;
  if (!key) return json(req, { items: [], off: true });
  const allowed = (process.env.TP_PRICE_USERS || "Leviydan").split(",").map(s => s.trim().toLowerCase()).filter(Boolean);
  const user = await whoIs(req.headers.get("x-site-token")).catch(() => null);
  if (!user || !allowed.includes(user.toLowerCase())) return json(req, { items: [] });
  const q = (new URL(req.url).searchParams.get("q") || "").slice(0, 300);
  if (!q.trim()) return json(req, { items: [] });
  const r = await fetch(FEED + "?q=" + encodeURIComponent(q), { headers: { "X-Partner-Key": key }, signal: AbortSignal.timeout(5000) }).catch(() => null);
  if (!r || !r.ok) return json(req, { items: [], error: "feed" });
  const d = await r.json().catch(() => ({}));
  // The AI server treats "מקור"/"קישור"/"link"/"source" anywhere in the text as "send me links" and answers with web links
  // instead of the list (iPhone screens are "מקורי"). Say "Original" instead, so the answer comes from the list.
  const safe = t => String(t || "").replace(/מקור[\u0590-\u05ff]*/g, "Original").replace(/קישור[\u0590-\u05ff]*|לינק[\u0590-\u05ff]*|\b(link|url|source)\b/gi, "");
  const items = Array.isArray(d.items) ? d.items.slice(0, 14).map(x => ({ ...x, name: safe(x.name), type: safe(x.type) })) : [];
  return json(req, { items });
};
export const config = { path: "/api/tp-prices" };
