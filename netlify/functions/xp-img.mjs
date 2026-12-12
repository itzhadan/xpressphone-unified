// Product photos for the price list, fetched server-side from Total Phone's image hosts
// (browsers often get nothing when loading them directly: hotlink / referrer checks).
// GET /api/xp-img?u=<image url>  — only the hosts below; cached at the CDN for a day.
const HOSTS = new Set(["api.rivhit.co.il", "total-phone.com", "www.total-phone.com"]);

export default async (req) => {
  let u;
  try { u = new URL(new URL(req.url).searchParams.get("u") || ""); } catch { u = null; }
  if (!u || u.protocol !== "https:" || !HOSTS.has(u.hostname)) return new Response("bad url", { status: 400 });
  const r = await fetch(u, {
    headers: { "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15", Accept: "image/*,*/*;q=0.8" },
    redirect: "follow", signal: AbortSignal.timeout(10000),
  }).catch(() => null);
  const type = (r && r.headers.get("content-type")) || "";
  if (!r || !r.ok || !/^image\//.test(type)) return new Response("no image", { status: 404, headers: { "Cache-Control": "public, max-age=3600", "Access-Control-Allow-Origin": "*" } });
  return new Response(await r.arrayBuffer(), {
    headers: {
      "Content-Type": type,
      "Cache-Control": "public, max-age=86400",
      "Netlify-CDN-Cache-Control": "public, max-age=604800, stale-while-revalidate=86400",
      "Access-Control-Allow-Origin": "*",
    },
  });
};
export const config = { path: "/api/xp-img" };
