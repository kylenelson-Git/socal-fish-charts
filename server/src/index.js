/* SoCal Fish Charts API: private crews.

   A crew's posts (spots and hot-bite reports) are encrypted on the phone with a key that lives only in the crew's invite link,
   in the part after "#", which browsers never send to any server. So this server stores scrambled data it cannot read. What it
   does know: a crew's random id, a hash of the crew's access token (derived from the key on the phone, and useless for decrypting),
   when each post was made and how big it is. Posts expire after 30 days. Nothing here logs who connects; the only use of an
   address is a daily, hashed counter that limits how many new crews one address can make.

   GET    /v1/health
   POST   /v1/crews                     { id, auth }      auth = SHA-256 hex of the crew's access token
   GET    /v1/crews/:id/posts?since=ms  Authorization: Bearer <token>
   POST   /v1/crews/:id/posts           { ct, iv, del }   del = SHA-256 hex of the post's own delete token (optional)
   DELETE /v1/crews/:id/posts/:pid      X-Delete-Token: <token>
*/
const POST_DAYS = 30, MAX_CT = 8192, MAX_POSTS = 2000, POSTS_PER_HOUR = 120, CREWS_PER_DAY = 20;
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
  'Access-Control-Allow-Headers': 'Authorization, Content-Type, X-Delete-Token', 'Access-Control-Max-Age': '86400' };
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...CORS } });
const ID = /^[A-Za-z0-9_-]{22}$/, HEX64 = /^[0-9a-f]{64}$/, B64U = /^[A-Za-z0-9_-]+$/;
const now = () => Date.now();
const key = ts => 'p:' + String(Math.floor(ts)).padStart(14, '0');
const rid = () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(12)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
async function sha256hex(s) { const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join(''); }

export default {
  async fetch(req, env) {
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
    const url = new URL(req.url), parts = url.pathname.split('/').filter(Boolean);
    try {
      if (parts[0] !== 'v1') return json({ error: 'not found' }, 404);
      if (parts[1] === 'health' && parts.length === 2) return json({ ok: true, v: 1 });
      if (parts[1] !== 'crews') return json({ error: 'not found' }, 404);
      if (parts.length === 2) {   // make a crew
        if (req.method !== 'POST') return json({ error: 'not found' }, 404);
        const ip = req.headers.get('CF-Connecting-IP') || 'unknown', day = new Date(now()).toISOString().slice(0, 10);
        const gate = env.GATE.get(env.GATE.idFromName(await sha256hex(`${ip}|${day}|${env.SALT || 'sfc-gate'}`)));
        if (!(await (await gate.fetch('https://gate/hit', { method: 'POST' })).json()).ok) return json({ error: 'too many new crews today' }, 429);
        const b = await req.json().catch(() => null);
        if (!b || !ID.test(b.id || '') || !HEX64.test(b.auth || '')) return json({ error: 'bad crew' }, 400);
        return env.CREW.get(env.CREW.idFromName(b.id)).fetch('https://crew/create', { method: 'POST', body: JSON.stringify({ auth: b.auth }) });
      }
      const id = parts[2], tok = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
      if (!ID.test(id || '') || parts[3] !== 'posts' || parts.length > 5) return json({ error: 'not found' }, 404);
      if (!B64U.test(tok) || tok.length > 100) return json({ error: 'not allowed' }, 401);
      const sub = new URL('https://crew/' + parts.slice(3).join('/')); sub.search = url.search;
      const init = { method: req.method, headers: { 'X-Auth': await sha256hex(tok), 'X-Delete-Token': req.headers.get('X-Delete-Token') || '' } };
      if (req.method === 'POST') { const t = await req.text(); if (t.length > MAX_CT * 2) return json({ error: 'too big' }, 413); init.body = t; }
      return env.CREW.get(env.CREW.idFromName(id)).fetch(sub, init);
    } catch (e) { return json({ error: 'server error' }, 500); }
  },
};

// One per crew: its access-token hash and its posts, keyed by time. SQLite-backed (the free plan's kind), used through the
// key-value calls.
export class Crew {
  constructor(ctx, env) { this.ctx = ctx; this.s = ctx.storage; }
  async fetch(req) {
    const url = new URL(req.url), path = url.pathname.split('/').filter(Boolean), meta = await this.s.get('meta'), t = now();
    if (path[0] === 'create') {
      const { auth } = await req.json();
      if (meta) return meta.auth === auth ? json({ ok: true }) : json({ error: 'crew exists' }, 409);
      await this.s.put('meta', { auth, created: t, n: 0 }); return json({ ok: true }, 201);
    }
    if (!meta || req.headers.get('X-Auth') !== meta.auth) return json({ error: 'not allowed' }, 401);
    if (path[0] !== 'posts') return json({ error: 'not found' }, 404);
    if (path.length === 1 && req.method === 'GET') {
      const since = Math.max(0, +url.searchParams.get('since') || 0, t - POST_DAYS * 864e5);
      const m = await this.s.list({ prefix: 'p:', start: key(since + 1), limit: 200 });
      return json({ now: t, posts: [...m.values()].map(({ id, ts, ct, iv }) => ({ id, ts, ct, iv })) });
    }
    if (path.length === 1 && req.method === 'POST') {
      const b = await req.json().catch(() => null);
      if (!b || typeof b.ct !== 'string' || typeof b.iv !== 'string' || !B64U.test(b.ct) || !B64U.test(b.iv) || b.ct.length > MAX_CT || b.iv.length > 32 || (b.del != null && !HEX64.test(b.del)))
        return json({ error: 'bad post' }, 400);
      const recent = await this.s.list({ prefix: 'p:', start: key(t - 3600e3) });
      if (recent.size >= POSTS_PER_HOUR) return json({ error: 'slow down' }, 429);
      await this.trim(t, meta);
      const id = rid(), k = `${key(t)}:${id}`;
      await this.s.put({ [k]: { id, ts: t, ct: b.ct, iv: b.iv, del: b.del || null }, ['ix:' + id]: k, meta: { ...meta, n: (meta.n || 0) + 1, last: t } });
      return json({ id, ts: t }, 201);
    }
    if (path.length === 2 && req.method === 'DELETE') {
      const k = await this.s.get('ix:' + path[1]); if (!k) return json({ ok: true });
      const rec = await this.s.get(k), dt = req.headers.get('X-Delete-Token') || '';
      if (!rec || !rec.del || !dt || rec.del !== await sha256hex(dt)) return json({ error: 'not allowed' }, 403);
      await this.s.delete([k, 'ix:' + path[1]]); await this.s.put('meta', { ...meta, n: Math.max(0, (meta.n || 1) - 1) });
      return json({ ok: true });
    }
    return json({ error: 'not found' }, 404);
  }
  async trim(t, meta) {   // posts older than 30 days go, and the oldest go past 2,000
    const old = [...(await this.s.list({ prefix: 'p:', end: key(t - POST_DAYS * 864e5) })).entries()];
    let n = meta.n || 0;
    const over = Math.max(0, n - old.length - MAX_POSTS + 1);
    if (over) old.push(...(await this.s.list({ prefix: 'p:', start: key(t - POST_DAYS * 864e5), limit: over })).entries());
    for (let i = 0; i < old.length; i += 64) {
      const batch = old.slice(i, i + 64); await this.s.delete(batch.flatMap(([k, v]) => [k, 'ix:' + v.id])); n -= batch.length;
    }
    if (old.length) meta.n = Math.max(0, n);
  }
}

// One per address per day (named by a salted hash): counts new crews, then clears itself.
export class Gate {
  constructor(ctx) { this.ctx = ctx; this.s = ctx.storage; }
  async fetch() {
    const n = (await this.s.get('n')) || 0;
    if (n >= CREWS_PER_DAY) return json({ ok: false });
    await this.s.put('n', n + 1);
    if (!n) await this.s.setAlarm(now() + 2 * 864e5);
    return json({ ok: true });
  }
  async alarm() { await this.s.deleteAll(); }
}
