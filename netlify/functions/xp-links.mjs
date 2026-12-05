// The locked "all Xpressphone addresses" page (website/links.html).
// POST /api/xp-links {code} → { links: [...] } only for the right code, so the list is never in the page itself.
// The code: XP_LINKS_CODE in Netlify env if set; otherwise the same 4-digit code as telegram.html (checked by its hash).
// After 8 wrong codes from one IP, that IP waits 15 minutes.
import crypto from "node:crypto";
import { getStore } from "@netlify/blobs";
import { json, cors } from "../lib/xp.mjs";

const TG_HASH = "3acb8bdf1151c0829d374bbc9e824b4e83852271822f51fc1a45ae424ded90f2"; // sha256("xp-tg:" + code), as in telegram.html
const MAX_FAILS = 8, WINDOW = 15 * 60 * 1000;

const LINKS = [
  { name: "האתר של Xpressphone", url: "https://www.expresphone.com" },
  { name: "ניהול האתר", url: "https://www.expresphone.com/admin.html" },
  { name: "Cozycrafts", url: "https://cozycrafts.expresphone.com" },
  { name: "לוח הבקרה של ה-AI", url: "https://control.expresphone.com" },
  { name: "שרת ה-AI", url: "https://ai.expresphone.com/health" },
  { name: "בוט הוואטסאפ", url: "https://bot.expresphone.com" },
  { name: "האפליקציה של הרב יוסף דנון", url: "https://rabbiyosefdanon.expresphone.com" },
  { name: "Love Days", url: "https://love.expresphone.com" },
  { name: "Stream", url: "https://stream.expresphone.com" },
];

const same = (a, b) => { const x = Buffer.from(a), y = Buffer.from(b); return x.length === y.length && crypto.timingSafeEqual(x, y); };
function good(code) {
  if (!/^\d{4,8}$/.test(code)) return false;
  const env = (process.env.XP_LINKS_CODE || "").trim();
  if (env) return same(code, env);
  return same(crypto.createHash("sha256").update("xp-tg:" + code).digest("hex"), TG_HASH);
}

export default async (req, context) => {
  if (req.method === "OPTIONS") return new Response("", { status: 204, headers: cors(req) });
  if (req.method !== "POST") return json(req, { error: "method" }, 405);
  const ip = (context?.ip || req.headers.get("x-nf-client-connection-ip") || "unknown").slice(0, 64);
  const store = getStore({ name: "xp-links-guard" });
  const rec = (await store.get(ip, { type: "json" }).catch(() => null)) || { n: 0, at: 0 };
  if (Date.now() - rec.at > WINDOW) { rec.n = 0; }
  if (rec.n >= MAX_FAILS) return json(req, { error: "wait" }, 429);
  const b = await req.json().catch(() => ({}));
  const code = String(b.code || "").trim();
  if (!good(code)) {
    await store.setJSON(ip, { n: rec.n + 1, at: Date.now() }).catch(() => {});
    await new Promise(r => setTimeout(r, 600));
    return json(req, { error: "code", left: Math.max(0, MAX_FAILS - rec.n - 1) }, 401);
  }
  if (rec.n) await store.delete(ip).catch(() => {});
  return json(req, { links: LINKS });
};
export const config = { path: "/api/xp-links" };
