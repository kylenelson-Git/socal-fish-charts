/* SCB API: private code groups (called crews in the code and the routes).

   A group's posts (spots and hot-bite reports) and its members' names are encrypted on the phone with a key that lives only in
   the group's invite link, in the part after "#", which browsers never send to any server. So this server stores scrambled data
   it cannot read. What it does know: a group's random id; a hash of the group's invite token and of each member's own access
   token (both made on phones from random values, useless for decrypting); which member leads the group; the day each member's
   phone last checked the group (so a leader who's gone can be replaced); when each post was made and how big it is. Posts expire
   after 30 days. Nothing here logs who connects; the only use of an address is a daily, hashed
   counter that limits how many new groups one address can make.

   Live location (v3): a member who switches on sharing sends where they are every minute or so, scrambled with the group key
   like a post. Only each member's newest one is kept, in the group object's memory (never written to storage), for 20 minutes;
   stopping, leaving or being removed drops it at once. So while someone shares, the server knows that they're sharing and when
   they last sent, nothing more.

   Each phone that joins gets its own member token, so the leader (whoever made the group) can remove one phone: its token stops
   working, and the invite is replaced so the old link can't get it back in. The new invite secret is kept here scrambled with the
   group key, so the members' phones can pick up the new link. Groups made before members existed keep working with the invite
   token alone until someone takes the lead.

   GET    /v1/health
   POST   /v1/crews                           { id, auth, mtok?, name? }   auth: SHA-256 hex of the invite token; mtok: of the
                                              maker's member token (the maker leads the group); name: { ct, iv }, scrambled
   POST   /v1/crews/:id/join                  { mtok, name }   Authorization: Bearer <invite token>     -> { mid, lead }
   GET    /v1/crews/:id/posts?since=ms        Authorization: Bearer <member token> (or the invite token, in an old group nobody
                                              leads)   -> { posts, lead, me, rev, inv }
   POST   /v1/crews/:id/posts                 { ct, iv, del }   del: SHA-256 hex of the post's own delete token (optional)
   DELETE /v1/crews/:id/posts/:pid            X-Delete-Token: <the post's own>, or the leader's member token alone
   GET    /v1/crews/:id/members               -> { me, lead, rev, members: [{ mid, ts, name }] }
   POST   /v1/crews/:id/members/me/name       { name }   a member changes the name the group sees (scrambled, like the rest)
   POST   /v1/crews/:id/members/:mid/remove   { auth, inv }   the leader only: their token stops working, and the invite is
                                              replaced (auth: the new invite token's hash; inv: the new invite secret, scrambled)
   POST   /v1/crews/:id/members/:mid/lead     the leader only: hands the lead to another member
   POST   /v1/crews/:id/claim                 a member takes the lead of a group nobody leads (groups made before leaders), or
                                              whose leader's phone hasn't checked it in 14 days (a lost or reset phone)
   DELETE /v1/crews/:id/members/me            leave; when the leader leaves, the longest-standing member takes over
   POST   /v1/crews/:id/live                  { ct, iv } a member's position, scrambled (at most every 10 s), or { stop: true }
   GET    /v1/crews/:id/live                  -> { now, live: [{ mid, ts, ct, iv }] }   the members sharing, sent in the last 20 min
                                              (GET .../posts also says how many: { live })
*/
const POST_DAYS = 30, MAX_CT = 8192, MAX_POSTS = 2000, POSTS_PER_HOUR = 120, CREWS_PER_DAY = 20, MAX_MEMBERS = 200, MAX_BOX = 400;
const DAY = 864e5, LEAD_AWAY_DAYS = 14;   // a leader whose phone hasn't checked the group in this long can be replaced by a member
const LIVE_MS = 20 * 60000, LIVE_EVERY_MS = 10000;   // a shared position is forgotten 20 minutes after it was sent; one per member per 10 s at most
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
  'Access-Control-Allow-Headers': 'Authorization, Content-Type, X-Delete-Token', 'Access-Control-Max-Age': '86400' };
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...CORS } });
const ID = /^[A-Za-z0-9_-]{22}$/, MID = /^[A-Za-z0-9_-]{16}$/, HEX64 = /^[0-9a-f]{64}$/, B64U = /^[A-Za-z0-9_-]+$/;
const ROUTES = new Set(['posts', 'join', 'members', 'claim', 'live']);
const now = () => Date.now();
const key = ts => 'p:' + String(Math.floor(ts)).padStart(14, '0');
const rid = () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(12)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const box = x => !!x && typeof x === 'object' && typeof x.ct === 'string' && typeof x.iv === 'string' && B64U.test(x.ct) && B64U.test(x.iv) && x.ct.length <= MAX_BOX && x.iv.length <= 32;
async function sha256hex(s) { const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join(''); }

export default {
  async fetch(req, env) {
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
    const url = new URL(req.url), parts = url.pathname.split('/').filter(Boolean);
    try {
      if (parts[0] !== 'v1') return json({ error: 'not found' }, 404);
      if (parts[1] === 'health' && parts.length === 2) return json({ ok: true, v: 3 });
      if (parts[1] !== 'crews') return json({ error: 'not found' }, 404);
      if (parts.length === 2) {   // make a group
        if (req.method !== 'POST') return json({ error: 'not found' }, 404);
        const ip = req.headers.get('CF-Connecting-IP') || 'unknown', day = new Date(now()).toISOString().slice(0, 10);
        const gate = env.GATE.get(env.GATE.idFromName(await sha256hex(`${ip}|${day}|${env.SALT || 'sfc-gate'}`)));
        if (!(await (await gate.fetch('https://gate/hit', { method: 'POST' })).json()).ok) return json({ error: 'too many new crews today' }, 429);
        const b = await req.json().catch(() => null);
        if (!b || !ID.test(b.id || '') || !HEX64.test(b.auth || '') || (b.mtok != null && (!HEX64.test(b.mtok) || !box(b.name)))) return json({ error: 'bad crew' }, 400);
        return env.CREW.get(env.CREW.idFromName(b.id)).fetch('https://crew/create', { method: 'POST', body: JSON.stringify({ auth: b.auth, mtok: b.mtok || null, name: b.mtok ? b.name : null }) });
      }
      const id = parts[2], tok = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
      if (!ID.test(id || '') || !ROUTES.has(parts[3]) || parts.length > 6) return json({ error: 'not found' }, 404);
      if (!B64U.test(tok) || tok.length > 100) return json({ error: 'not allowed' }, 401);
      const sub = new URL('https://crew/' + parts.slice(3).join('/')); sub.search = url.search;
      // the group's own object trusts X-Auth, so it's always made here from the bearer token, never passed through
      const init = { method: req.method, headers: { 'X-Auth': await sha256hex(tok), 'X-Delete-Token': req.headers.get('X-Delete-Token') || '' } };
      if (req.method === 'POST') { const t = await req.text(); if (t.length > MAX_CT * 2) return json({ error: 'too big' }, 413); init.body = t; }
      return env.CREW.get(env.CREW.idFromName(id)).fetch(sub, init);
    } catch (e) { return json({ error: 'server error' }, 500); }
  },
};

// One per group: its invite-token hash, its members (each a member-token hash and a scrambled name; "h:<hash>" finds the member),
// who leads it, and its posts, keyed by time. SQLite-backed (the free plan's kind), used through the key-value calls.
export class Crew {
  // live: member id -> { ts, ct, iv }, the newest scrambled position of each member sharing theirs. Memory only, on purpose: it's
  // never written to storage, and if the object sleeps the positions are simply gone until the next one comes in (a minute or so).
  constructor(ctx, env) { this.ctx = ctx; this.s = ctx.storage; this.q = Promise.resolve(); this.live = new Map(); }
  liveNow(t) { for (const [k, v] of this.live) if (t - v.ts > LIVE_MS) this.live.delete(k); return this.live; }
  // One request at a time per group. A request reads the group's record, may wait on its body or a hash, then writes the record
  // back; two overlapping requests could otherwise undo each other (a post landing mid-removal would bring the old invite back).
  fetch(req) { const run = this.q.then(() => this.handle(req)); this.q = run.catch(() => {}); return run; }
  async handle(req) {
    const url = new URL(req.url), path = url.pathname.split('/').filter(Boolean), M = req.method, t = now();
    const meta = await this.s.get('meta');
    if (path[0] === 'create') {
      const b = await req.json();
      if (meta) {   // making it again (a retry) is fine with the same invite; nobody else can take the id
        if (meta.auth !== b.auth) return json({ error: 'crew exists' }, 409);
        const mid = b.mtok ? await this.s.get('h:' + b.mtok) : null; return json({ ok: true, ...(mid ? { mid } : {}) });
      }
      if (!b.mtok) { await this.s.put('meta', { auth: b.auth, created: t, n: 0 }); return json({ ok: true }, 201); }   // the old kind
      const mid = rid();
      await this.s.setAlarm(t + DAY);
      await this.s.put({ meta: { auth: b.auth, created: t, n: 0, v: 2, lead: mid, mn: 1, rev: 1 }, ['m:' + mid]: { mid, h: b.mtok, ts: t, name: b.name }, ['h:' + b.mtok]: mid });
      return json({ ok: true, mid }, 201);
    }
    if (!meta) return json({ error: 'not allowed' }, 401);
    if (!(await this.s.getAlarm())) await this.s.setAlarm(t + DAY);   // v0.18.4: the daily sweep (alarm, below), for groups made before it
    const auth = req.headers.get('X-Auth') || '', me = HEX64.test(auth) ? (await this.s.get('h:' + auth)) || null : null;
    const invite = !!auth && auth === meta.auth, lead = !!me && meta.lead === me, rev = meta.rev || 0;
    if (me) { const rec = await this.s.get('m:' + me); if (rec && t - (rec.seen || rec.ts) >= DAY) await this.s.put('m:' + me, { ...rec, seen: t }); }   // to the day, no finer
    const open = !meta.lead && meta.v !== 2;   // an old group nobody leads: its invite token still reads and posts
    const body = () => req.json().catch(() => null);
    if (path[0] === 'join' && path.length === 1 && M === 'POST') {
      if (me) return json({ mid: me, lead });
      if (!invite) return json({ error: 'not allowed' }, 401);
      const b = await body(); if (!b || !HEX64.test(b.mtok || '') || !box(b.name)) return json({ error: 'bad member' }, 400);
      const had = await this.s.get('h:' + b.mtok); if (had) return json({ mid: had, lead: meta.lead === had });   // a retry
      if ((meta.mn || 0) >= MAX_MEMBERS) return json({ error: 'the group is full' }, 409);
      const mid = rid();
      await this.s.put({ ['m:' + mid]: { mid, h: b.mtok, ts: t, name: b.name }, ['h:' + b.mtok]: mid, meta: { ...meta, mn: (meta.mn || 0) + 1, rev: rev + 1 } });
      return json({ mid, lead: false }, 201);
    }
    if (!me && !(invite && open && path[0] === 'posts')) return json({ error: 'not allowed' }, 401);
    if (path[0] === 'posts') {
      if (path.length === 1 && M === 'GET') {
        const since = Math.max(0, +url.searchParams.get('since') || 0, t - POST_DAYS * 864e5);
        const m = await this.s.list({ prefix: 'p:', start: key(since + 1), limit: 200 });
        return json({ now: t, posts: [...m.values()].map(({ id, ts, ct, iv }) => ({ id, ts, ct, iv })), lead: meta.lead || null, me, rev, inv: meta.inv || null, live: this.liveNow(t).size });
      }
      if (path.length === 1 && M === 'POST') {
        const b = await body();
        if (!b || typeof b.ct !== 'string' || typeof b.iv !== 'string' || !B64U.test(b.ct) || !B64U.test(b.iv) || b.ct.length > MAX_CT || b.iv.length > 32 || (b.del != null && !HEX64.test(b.del)))
          return json({ error: 'bad post' }, 400);
        const recent = await this.s.list({ prefix: 'p:', start: key(t - 3600e3) });
        if (recent.size >= POSTS_PER_HOUR) return json({ error: 'slow down' }, 429);
        await this.trim(t, meta);
        const id = rid(), k = `${key(t)}:${id}`;
        await this.s.put({ [k]: { id, ts: t, ct: b.ct, iv: b.iv, del: b.del || null }, ['ix:' + id]: k, meta: { ...meta, n: (meta.n || 0) + 1, last: t } });
        return json({ id, ts: t }, 201);
      }
      if (path.length === 2 && M === 'DELETE') {   // its poster (with the post's own delete token) or the leader
        const k = await this.s.get('ix:' + path[1]); if (!k) return json({ ok: true });
        const rec = await this.s.get(k), dt = req.headers.get('X-Delete-Token') || '';
        if (!rec || (!lead && (!rec.del || !dt || rec.del !== await sha256hex(dt)))) return json({ error: 'not allowed' }, 403);
        await this.s.delete([k, 'ix:' + path[1]]); await this.s.put('meta', { ...meta, n: Math.max(0, (meta.n || 1) - 1) });
        return json({ ok: true });
      }
    }
    if (path[0] === 'members') {
      if (path.length === 1 && M === 'GET') {
        const m = [...(await this.s.list({ prefix: 'm:' })).values()].sort((a, b) => a.ts - b.ts), L = m.find(x => x.mid === meta.lead);
        return json({ me, lead: meta.lead || null, rev, leadAway: !!meta.lead && (!L || t - (L.seen || L.ts) >= LEAD_AWAY_DAYS * DAY), members: m.map(({ mid, ts, name }) => ({ mid, ts, name })) });
      }
      if (path.length === 2 && path[1] === 'me' && M === 'DELETE') {   // leave
        await this.s.delete(['m:' + me, 'h:' + auth]); this.live.delete(me);
        const m = { ...meta, mn: Math.max(0, (meta.mn || 1) - 1), rev: rev + 1 };
        if (lead) { const rest = [...(await this.s.list({ prefix: 'm:' })).values()].sort((a, b) => a.ts - b.ts); m.lead = rest.length ? rest[0].mid : null; if (!m.lead) m.v = 2; }
        await this.s.put('meta', m); return json({ ok: true, lead: m.lead || null });
      }
      if (path.length === 3 && path[1] === 'me' && path[2] === 'name' && M === 'POST') {   // a member changes the name the group sees
        const b = await body(), rec = await this.s.get('m:' + me); if (!b || !box(b.name) || !rec) return json({ error: 'bad name' }, 400);
        await this.s.put({ ['m:' + me]: { ...rec, name: b.name }, meta: { ...meta, rev: rev + 1 } }); return json({ ok: true });
      }
      if (path.length === 3 && MID.test(path[1]) && M === 'POST' && (path[2] === 'remove' || path[2] === 'lead')) {
        if (!lead) return json({ error: 'only the leader can' }, 403);
        const them = await this.s.get('m:' + path[1]); if (!them || them.mid === me) return json({ error: 'no such member' }, 404);
        if (path[2] === 'lead') { await this.s.put('meta', { ...meta, lead: them.mid, rev: rev + 1 }); return json({ ok: true, lead: them.mid }); }
        const b = await body(); if (!b || !HEX64.test(b.auth || '') || b.auth === meta.auth || !box(b.inv)) return json({ error: 'a new invite is needed' }, 400);
        await this.s.delete(['m:' + them.mid, 'h:' + them.h]); this.live.delete(them.mid);
        await this.s.put('meta', { ...meta, auth: b.auth, inv: b.inv, mn: Math.max(0, (meta.mn || 1) - 1), rev: rev + 1 });
        return json({ ok: true });
      }
    }
    if (path[0] === 'live' && path.length === 1) {   // live location: members only (never the invite token of an old group)
      if (!me) return json({ error: 'not allowed' }, 401);
      const live = this.liveNow(t);
      if (M === 'GET') return json({ now: t, live: [...live].map(([mid, v]) => ({ mid, ts: v.ts, ct: v.ct, iv: v.iv })) });
      if (M === 'POST') {
        const b = await body(); if (!b) return json({ error: 'bad position' }, 400);
        if (b.stop === true) { live.delete(me); return json({ ok: true }); }
        if (!box(b)) return json({ error: 'bad position' }, 400);
        const was = live.get(me); if (was && t - was.ts < LIVE_EVERY_MS) return json({ error: 'slow down' }, 429);
        live.set(me, { ts: t, ct: b.ct, iv: b.iv }); return json({ ok: true, ts: t });
      }
    }
    if (path[0] === 'claim' && path.length === 1 && M === 'POST') {
      if (meta.lead && meta.lead !== me) {   // only when its leader is gone: their phone hasn't checked the group in two weeks
        const L = await this.s.get('m:' + meta.lead);
        if (L && t - (L.seen || L.ts) < LEAD_AWAY_DAYS * DAY) return json({ error: 'the group has a leader', lead: meta.lead }, 409);
      }
      await this.s.put('meta', { ...meta, lead: me, v: 2, rev: rev + 1 }); return json({ ok: true, lead: me });
    }
    return json({ error: 'not found' }, 404);
  }
  // v0.18.4: once a day, posts past 30 days go even when nobody posts again (they used to go only with the next post). It runs in
  // the same line as requests, and keeps running only while the group has posts; the next request starts it again.
  alarm() {
    const run = this.q.then(async () => {
      const t = now(), meta = await this.s.get('meta'); if (!meta) return;
      await this.trim(t, meta, true); await this.s.put('meta', meta);
      if ((await this.s.list({ prefix: 'p:', limit: 1 })).size) await this.s.setAlarm(t + DAY);
    });
    this.q = run.catch(() => {}); return run;
  }
  async trim(t, meta, sweep) {   // posts older than 30 days go, and the oldest go past 2,000
    const old = [...(await this.s.list({ prefix: 'p:', end: key(t - POST_DAYS * 864e5) })).entries()];
    let n = meta.n || 0;
    const over = Math.max(0, n - old.length - MAX_POSTS + (sweep ? 0 : 1));   // + 1: room for the post on its way in
    if (over) old.push(...(await this.s.list({ prefix: 'p:', start: key(t - POST_DAYS * 864e5), limit: over })).entries());
    for (let i = 0; i < old.length; i += 64) {
      const batch = old.slice(i, i + 64); await this.s.delete(batch.flatMap(([k, v]) => [k, 'ix:' + v.id])); n -= batch.length;
    }
    if (old.length) meta.n = Math.max(0, n);
  }
}

// One per address per day (named by a salted hash): counts new groups, then clears itself.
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
