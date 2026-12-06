// Photos of shop items, saved by /api/shop (Netlify Blobs "xp-shop", key img/<id>).
// GET /api/shop-img/<id>?v=<version>  — the URL changes when the photo changes, so it can be cached for long.
import { getStore } from "@netlify/blobs";

export default async (req, context) => {
  const id = String(context.params.id || "").replace(/[^\w-]/g, "");
  const r = id ? await getStore({ name: "xp-shop", consistency: "strong" }).getWithMetadata(`img/${id}`, { type: "arrayBuffer" }).catch(() => null) : null;
  if (!r || !r.data) return new Response("not found", { status: 404, headers: { "Access-Control-Allow-Origin": "*" } });
  return new Response(r.data, {
    headers: {
      "Content-Type": (r.metadata && r.metadata.type) || "image/jpeg",
      "Cache-Control": "public, max-age=31536000, immutable",
      "Access-Control-Allow-Origin": "*",
    },
  });
};
export const config = { path: "/api/shop-img/:id" };
