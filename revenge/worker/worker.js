// nekamot-api: accounts + data sync for revenge.expresphone.com
const ORIGINS = ['https://revenge.expresphone.com', 'https://singular-douhua-54cbee.netlify.app'];
const cors = req => {
  const o = req.headers.get('Origin') || '';
  return {
    'Access-Control-Allow-Origin': ORIGINS.includes(o) ? o : ORIGINS[0],
    'Access-Control-Allow-Methods': 'GET,POST,PUT,OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type,Authorization',
    'Access-Control-Max-Age': '86400',
    'Vary': 'Origin'
  };
};
const J = (req, obj, status = 200) =>
  new Response(JSON.stringify(obj), { status, headers: { 'Content-Type': 'application/json', ...cors(req) } });
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
const rnd = n => hex(crypto.getRandomValues(new Uint8Array(n)));
const norm = n => String(n || '').trim().toLowerCase();
async function hashPin(pin, salt) {
  const k = await crypto.subtle.importKey('raw', new TextEncoder().encode(pin), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', salt: new TextEncoder().encode(salt), iterations: 100000, hash: 'SHA-256' }, k, 256);
  return hex(bits);
}
async function newToken(env, key) {
  const t = rnd(32);
  await env.DB.put('s:' + t, key, { expirationTtl: 60 * 60 * 24 * 180 });
  return t;
}
async function auth(req, env) {
  const t = (req.headers.get('Authorization') || '').replace(/^Bearer /, '');
  if (!/^[0-9a-f]{64}$/.test(t)) return null;
  const key = await env.DB.get('s:' + t);
  return key ? { key, t } : null;
}

export default {
  async fetch(req, env) {
    if (req.method === 'OPTIONS') return new Response(null, { headers: cors(req) });
    const p = new URL(req.url).pathname;
    try {
      if (p === '/signup' && req.method === 'POST') {
        const b = await req.json();
        const n = String(b.name || '').trim().slice(0, 24), key = norm(n), pin = String(b.pin || '');
        if (!key || !/^\d{4}$/.test(pin)) return J(req, { error: 'bad' }, 400);
        if (await env.DB.get('u:' + key)) return J(req, { error: 'taken' }, 409);
        const salt = rnd(16);
        await env.DB.put('u:' + key, JSON.stringify({ n, salt, h: await hashPin(pin, salt) }));
        if (b.data) {
          const d = JSON.stringify(b.data);
          if (d.length < 300000) await env.DB.put('d:' + key, d);
        }
        return J(req, { token: await newToken(env, key), name: n });
      }
      if (p === '/login' && req.method === 'POST') {
        const b = await req.json();
        const key = norm(b.name), pin = String(b.pin || '');
        const fails = +(await env.DB.get('f:' + key) || 0);
        if (fails >= 5) return J(req, { error: 'locked' }, 429);
        const raw = await env.DB.get('u:' + key);
        if (!raw) return J(req, { error: 'nouser' }, 404);
        const u = JSON.parse(raw);
        if (await hashPin(pin, u.salt) !== u.h) {
          await env.DB.put('f:' + key, String(fails + 1), { expirationTtl: 900 });
          return J(req, { error: 'wrong', left: 4 - fails }, 401);
        }
        if (fails) await env.DB.delete('f:' + key);
        return J(req, { token: await newToken(env, key), name: u.n });
      }
      const a = await auth(req, env);
      if (!a) return J(req, { error: 'auth' }, 401);
      if (p === '/data' && req.method === 'GET') {
        const d = await env.DB.get('d:' + a.key);
        const u = JSON.parse(await env.DB.get('u:' + a.key) || '{}');
        return J(req, { name: u.n, data: d ? JSON.parse(d) : null });
      }
      if (p === '/data' && req.method === 'PUT') {
        const t = await req.text();
        if (t.length > 300000) return J(req, { error: 'big' }, 413);
        JSON.parse(t);
        await env.DB.put('d:' + a.key, t);
        return J(req, { ok: true });
      }
      if (p === '/pin' && req.method === 'POST') {
        const b = await req.json();
        const pin = String(b.pin || '');
        if (!/^\d{4}$/.test(pin)) return J(req, { error: 'bad' }, 400);
        const u = JSON.parse(await env.DB.get('u:' + a.key));
        u.salt = rnd(16);
        u.h = await hashPin(pin, u.salt);
        await env.DB.put('u:' + a.key, JSON.stringify(u));
        return J(req, { ok: true });
      }
      if (p === '/logout' && req.method === 'POST') {
        await env.DB.delete('s:' + a.t);
        return J(req, { ok: true });
      }
      return J(req, { error: 'notfound' }, 404);
    } catch (e) {
      return J(req, { error: 'server' }, 500);
    }
  }
};
