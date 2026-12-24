/* SCB API: private code groups (called crews in the code and the routes).

   A group's posts (spots and hot-bite reports) and its members' names are encrypted on the phone with a key that lives only in
   the group's invite link, in the part after "#", which browsers never send to any server. So this server stores scrambled data
   it cannot read. What it does know: a group's random id; a hash of the group's invite token and of each member's own access
   token (both made on phones from random values, useless for decrypting); which member leads the group; whether it's a pair (a group that only ever holds two, for a friendship: only that, no names
   or words); the day each member's
   phone last checked the group (so a leader who's gone can be replaced); when each post was made and how big it is. Posts expire
   after 30 days, and everything in a group goes when its last member leaves (only when it ended is kept, for 30 days, so nobody
   with an old link can make it again; a group from before members existed, whose link still works, stays for whoever hasn't joined yet). A member's push addresses go when their phone hasn't checked the group in 60 days, and a group with no posts,
   chat, joins or check-ins for 180 days is deleted whole (it then answers as a group that never existed). Nothing here logs who connects; the only uses of an address are a daily, hashed
   counter that limits how many new groups one address can make, and counts of its requests and refused requests a minute, and of
   who joined a group from it in the last hour, kept in memory under a hash (the first two also in Cloudflare's rate limiter, when
   bound), never stored (busy, failCount and joins, below). Every such
   hash is made with a random value this server made for itself (Keys, below), so nobody else can work out an address from one.

   Live location (v3): a member who switches on sharing sends where they are every minute or so, scrambled with the group key
   like a post. Only each member's newest one is kept, in the group object's memory (never written to storage), for 20 minutes;
   stopping, leaving or being removed drops it at once. So while someone shares, the server knows that they're sharing and when
   they last sent, nothing more.

   A pair is a group made with max: 2 that never holds more than two members (a friendship between two phones). Its link takes one
   friend: a third phone's join answers 409 { error: "used" }, and a member repeating their own join is fine, as in any group.
   If nobody joins in 14 days the pair is deleted (a join then answers 410 { error: "expired" }; the daily sweep does it too).
   When either member leaves, or the leader removes the other, the whole pair is deleted at once: members, posts, chat, positions
   and push addresses. What's left is a tombstone: the time it ended and the hashes of the two phones' member tokens, nothing else
   (no names, words or addresses), so those two phones get 410 { error: "ended" } and can tell an ended friendship from a server
   fault; anyone else gets 401 { error: "not allowed" }, as for a group that never existed. A pair that lapses unanswered leaves the
   same tombstone for its maker. The sweep deletes a tombstone 30 days after the end. GET .../posts
   and GET .../members say { max: 2 } for a pair, and nothing for other groups. Everything else works as in any group.

   Each phone that joins gets its own member token, so the leader (whoever made the group) can remove one phone: its token stops
   working, and the invite is replaced so the old link can't get it back in. The new invite secret is kept here scrambled with the
   group key, so the members' phones can pick up the new link. Groups made before members existed keep working with the invite
   token alone until someone takes the lead.

   GET    /v1/health
   POST   /v1/crews                           { id, auth, mtok?, name?, max? }   max: only 2, a pair (below); auth: SHA-256 hex of the invite token; mtok: of the
                                              maker's member token (the maker leads the group); name: { ct, iv }, scrambled
   POST   /v1/crews/:id/join                  { mtok, name }   Authorization: Bearer <invite token>     -> { mid, lead }
   GET    /v1/crews/:id/posts?since=ms        Authorization: Bearer <member token> (or the invite token, in an old group nobody
                                              leads)   -> { posts, lead, me, rev, inv }
   POST   /v1/crews/:id/posts                 { ct, iv, del }   del: SHA-256 hex of the post's own delete token (optional)
                                              the same del again within the hour (an answer that got lost): the same post, 200
   DELETE /v1/crews/:id/posts/:pid            X-Delete-Token: <the post's own> (also after leaving), or the leader's member token alone
   GET    /v1/crews/:id/members               -> { me, lead, rev, members: [{ mid, ts, name }] }
   POST   /v1/crews/:id/members/me/name       { name }   a member changes the name the group sees (scrambled, like the rest)
   POST   /v1/crews/:id/members/:mid/remove   { auth, inv }   the leader only: their token stops working, and the invite is
                                              replaced (auth: the new invite token's hash; inv: the new invite secret, scrambled)
   POST   /v1/crews/:id/members/remove        { mids, auth, inv }   the leader only: several at once, with one new invite -> { removed, rev }
                                              both: with { rev } of the list the leader was looking at, 409 'changed' when someone has
                                              joined since (they would be handed the new invite)
   POST   /v1/crews/:id/members/:mid/lead     the leader only: hands the lead to another member
   POST   /v1/crews/:id/claim                 a member takes the lead of a group nobody leads (groups made before leaders), or
                                              whose leader's phone hasn't checked it in 14 days (a lost or reset phone)
   DELETE /v1/crews/:id/members/me            leave; when the leader leaves, the longest-standing member takes over; when the last
                                              member leaves, the group is deleted (see mk there for the exception)
   POST   /v1/crews/:id/live                  { ct, iv } a member's position, scrambled (at most every 10 s), or { stop: true }
   GET    /v1/crews/:id/live                  -> { now, live: [{ mid, ts, ct, iv }] }   the members sharing, sent in the last 20 min
                                              (GET .../posts also says how many: { live })

   Chat and notifications (v4, app v0.23): a group's chat messages are scrambled on the phone like posts, kept apart from the posts
   (so a busy chat never pushes out a shared spot) and deleted after 14 days. A phone that turns notifications on gives the server
   its push address for each group (at Apple, Google, Mozilla or Microsoft; nowhere else is accepted); a new chat message, or a
   post its sender marks as a hot bite, is pushed to the other members' phones, each push encrypted for that one phone (push.js)
   and carrying only the scrambled message. The address is dropped when the phone turns notifications off for the group, leaves
   or is removed, or when the push service says it's gone. The server's key for pushes is made by the server, once (Keys, below).
   POST   /v1/crews/:id/chat                  { ct, iv, del }   members only                              -> { id, ts }
   GET    /v1/crews/:id/chat?since=ms         -> { now, chat: [{ id, ts, ct, iv }] }   (GET .../posts says when the newest came: { cl })
   DELETE /v1/crews/:id/chat/:cid             X-Delete-Token: the message's own (also after leaving), or the leader's member token alone
   POST   /v1/crews/:id/posts                 { ..., notify: true }   a hot bite: the other members' phones get a notification
   POST   /v1/crews/:id/push                  { sub: { endpoint, p, a } }   this phone's push address for this group (replaces it)
   DELETE /v1/crews/:id/push                  this phone's notifications for this group off
   GET    /v1/push/key                        -> { key }   the server's public key for Web Push, which phones subscribe with
*/
import { okEndpoint, newVapid, vapidKey, vapidAuth, encryptPush, pushService, padTo, b64u } from './push.js';
// Kyle, Dec 14 (privacy audit): a chat push's Topic is a hash of the group and that phone's push address, so the push service never sees the group's
// number and can't tell which phones share a group; it stays the same for one phone and group, so a waiting message is still replaced by the next
const pushTopic = async (g, e) => b64u(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`sfc-topic|${g}|${e}`)))).slice(0, 32);
const POST_DAYS = 30, MAX_CT = 8192, MAX_POSTS = 2000, POSTS_PER_HOUR = 120, CREWS_PER_DAY = 20, MAX_MEMBERS = 200, MAX_BOX = 400;
const CHAT_DAYS = 14, MAX_CHAT_CT = 3000, MAX_CHAT = 2000, CHAT_PER_HOUR = 120;   // a message is at most 500 characters on the phone
// v0.23.1 (independent reviews, Dec 10): one member can't use up a group: 30 messages and 10 hot-bite notifications an hour each;
// a group sends at most 3,000 pushes a day; a phone may have 3 devices' push addresses per group
const CHAT_PER_MEMBER = 30, BITES_PER_MEMBER = 10, PUSH_DAY_MAX = 3000, SUBS_PER_MEMBER = 3;
// Dec 15 (relay hardening): a group takes 25 new members an hour and 60 a day (a phone held back keeps the group and joins on its
// next check); one member posts 30 an hour (the group's 120 still holds); a request body is 16 KB at most; an address refused
// (401/403) 120 times in a minute is answered 429 for the rest of that minute
const JOINS_PER_HOUR = 25, JOINS_PER_DAY = 60, POSTS_PER_MEMBER = 30, MAX_BODY = MAX_CT * 2, FAILS_PER_MIN = 120;
// Dec 24: the hourly limits count what was sent (kept under 'rl'), also when it's deleted again; one member changes things (name, push
// address, lead, removals) about 20 times a minute (counted in memory, so it starts over when the group's object sleeps); a full group makes room MAKE_ROOM at a time, from whoever has the most in it
const JOINS_PER_ADDR = 20, FIRST_FEW = 5, KEYS_MS = 1000, KEYS_WAIT = 60e3;   // (after the review of the same day: see joins, sentLately and askKeys)
const CHANGES_PER_MIN = 20, MAKE_ROOM = 50, GONE_MAX = 500, HEALTH_MS = 60e3;
// notifications: sent from the group's alarm, 6 per run, a second apart. Each push costs about half a millisecond of CPU (a fresh
// key exchange and encryption per phone), and a free-plan run gets 10 ms; on the paid plan this can go up to 40 or so (50
// requests a run). A push the phone can't get within its TTL is dropped by the push service; one still waiting here after 6 hours too
const PUSH_BATCH = 6, PUSH_CT_MAX = 3000, PUSH_STALE_MS = 6 * 3600e3, PUSH_TTL = { chat: 12 * 3600, bite: 6 * 3600 };
const VAPID_SUB = 'https://kylenelson-git.github.io/socal-fish-charts/';   // who the push services can contact about these pushes
const PAIR_DAYS = 14, ENDED_DAYS = 30;   // a pair (a group of two) nobody joined in this long is deleted; an ended pair's tombstone is kept this long
const DAY = 864e5, LEAD_AWAY_DAYS = 14;   // a leader whose phone hasn't checked the group in this long can be replaced by a member
// Dec 15 (owner's decision): a member whose phone hasn't checked the group in 60 days loses its push addresses (the member stays);
// a group with no posts, chat, joins or member check-ins for 180 days is deleted whole, nothing kept
const SUB_IDLE_DAYS = 60, GROUP_IDLE_DAYS = 180;
const LIVE_MS = 20 * 60000, LIVE_EVERY_MS = 10000;   // a shared position is forgotten 20 minutes after it was sent; one per member per 10 s at most
const CORS = { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Methods': 'GET, POST, DELETE, OPTIONS',
  'Access-Control-Allow-Headers': 'Authorization, Content-Type, X-Delete-Token', 'Access-Control-Max-Age': '86400' };
const json = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...CORS } });
const ID = /^[A-Za-z0-9_-]{22}$/, MID = /^[A-Za-z0-9_-]{16}$/, HEX64 = /^[0-9a-f]{64}$/, B64U = /^[A-Za-z0-9_-]+$/;
const ROUTES = new Set(['posts', 'join', 'members', 'claim', 'live', 'chat', 'push']);
const now = () => Date.now();
const key = ts => 'p:' + String(Math.floor(ts)).padStart(14, '0');
const ckey = ts => 'c:' + String(Math.floor(ts)).padStart(14, '0');   // chat, by time ('cx:' finds one by its id)
const qkey = ts => 'q:' + String(Math.floor(ts)).padStart(14, '0');   // notifications waiting to go out
const gkey = ts => 'cg:' + String(Math.floor(ts)).padStart(14, '0');   // a chat message deleted then: phones drop it on their next check (14 days)
// 'w:' + member + ':' + the first 16 hex of the address's SHA-256: one device's push address (v0.23.0 kept one per member, as 'w:' + member)
const subKey = (mid, h) => `w:${mid}:${h}`, subMid = k => k.slice(2).split(':')[0];
const rid = () => btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(12)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const box = x => !!x && typeof x === 'object' && typeof x.ct === 'string' && typeof x.iv === 'string' && B64U.test(x.ct) && B64U.test(x.iv) && x.ct.length <= MAX_BOX && x.iv.length <= 32;
async function sha256hex(s) { const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join(''); }
// what a limit counts by: an IPv4 address as it is; an IPv6 address by its first 64 bits (a home or phone gets a whole /64 and can
// pick any address in it at will)
function addrKey(ip) {
  ip = String(ip || '').trim().toLowerCase();
  if (!ip.includes(':')) return ip || 'unknown';
  if (ip.includes('.')) return ip.slice(ip.lastIndexOf(':') + 1);   // an IPv4 address written as IPv6 (::ffff:1.2.3.4)
  const [a, b = null] = ip.split('%')[0].split('::'), h = a ? a.split(':') : [], t = b == null ? [] : b ? b.split(':') : [];
  const all = b == null ? h : [...h, ...Array(Math.max(0, 8 - h.length - t.length)).fill('0'), ...t];
  return all.slice(0, 4).map(x => (x.replace(/^0+/, '') || '0')).join(':') + '::/64';
}
// a request's body as text, or null when it's over max bytes: refused on its Content-Length before reading, and never read past max
async function bodyText(req, max) {
  const n = req.headers.get('Content-Length'); if (n != null && n !== '' && !(+n <= max)) return null;
  if (!req.body) return '';
  const rd = req.body.getReader(), parts = []; let size = 0;
  for (;;) {
    const { done, value } = await rd.read(); if (done) break;
    size += value.byteLength; if (size > max) { rd.cancel().catch(() => {}); return null; }
    parts.push(value);
  }
  const all = new Uint8Array(size); let i = 0; for (const p of parts) { all.set(p, i); i += p.byteLength; }
  return new TextDecoder().decode(all);
}
// Refused requests (401/403) per address, per minute, kept in this copy of the Worker's memory only (Cloudflare runs several,
// so it's a best effort) under a salted hash of the address, never stored. With Cloudflare's rate-limit binding (AUTH_FAILS, in
// wrangler.toml) the count is also kept across the copies in one Cloudflare location; when it says over, this copy blocks too. An
// address over the limit is answered 429 before any group's object is woken, until the minute is out. 429, never 401: a phone
// reads 401 as "removed from the group".
const FAILS = new Map();   // hashed address -> { w: the minute's start, n, block }
function failBlocked(k, t) { const f = FAILS.get(k); return !!f && t - f.w < 60e3 && (f.block || f.n >= FAILS_PER_MIN); }
async function failCount(k, t, env) {
  if (FAILS.size > 5000) { for (const [x, f] of FAILS) if (t - f.w >= 60e3) FAILS.delete(x); if (FAILS.size > 5000) FAILS.clear(); }
  let f = FAILS.get(k); if (!f || t - f.w >= 60e3) { f = { w: t, n: 0 }; FAILS.set(k, f); }
  f.n++;
  if (env.AUTH_FAILS && typeof env.AUTH_FAILS.limit === 'function') try { const x = await env.AUTH_FAILS.limit({ key: k }); if (x && x.success === false) f.block = true; } catch (e) { /* the binding's trouble: this copy's count alone */ }
}
// The phones this copy of the Worker has seen a group answer (group and token hash), for an hour after the last time: somebody else's
// refused requests from the same address (a harbor's wifi) don't stop them. One refused itself isn't known any more
const KNOWN = new Map(), KNOWN_MS = 3600e3;
function isKnown(k, t) { const x = KNOWN.get(k); return x != null && t - x < KNOWN_MS; }
function knownNow(k, t, ok) { KNOWN.delete(k); if (!ok) return; if (KNOWN.size >= 5000) KNOWN.delete(KNOWN.keys().next().value); KNOWN.set(k, t); }   // (the longest unseen goes first)

// What this copy of the Worker remembers of the Keys object: { salt, pub, stats, at, bad, own }. The salt is a random value the server made for
// itself (or the SALT secret, when set); addresses are only ever counted under a hash made with it
const KEPT = new WeakMap(), kept = env => { if (!env.KEYS) return {}; let k = KEPT.get(env.KEYS); if (!k) KEPT.set(env.KEYS, k = {}); return k; };
// It's never waited for longer than `ms`, so its trouble isn't the groups' trouble
async function askKeys(env, path, ms, came = null, ctx = null) {
  const ask = (async () => { const r = await env.KEYS.get(env.KEYS.idFromName('vapid')).fetch('https://keys/' + path); if (!r.ok) throw new Error('keys'); return r.json(); })();
  if (came) { const p = ask.then(came, () => {}); if (ctx && ctx.waitUntil) ctx.waitUntil(p); }
  let w; const late = new Promise((_, no) => { w = setTimeout(() => no(new Error('keys: no answer')), ms); });
  try { return await Promise.race([late, ask]); } finally { clearTimeout(w); }
}
async function saltOf(env, ctx) {
  if (env.SALT || !env.KEYS) return env.SALT || 'sfc-gate';
  const k = kept(env), t = now(); if (k.salt) return k.salt;
  if (!(k.bad != null && t - k.bad < KEYS_WAIT && t >= k.bad)) try { return k.salt = (await askKeys(env, 'salt', KEYS_MS, x => { k.salt = x.salt; }, ctx)).salt; } catch (e) { k.bad = t; }   // (an answer that comes later than that still counts)
  return k.own || (k.own = b64u(crypto.getRandomValues(new Uint8Array(32))));   // its trouble: this copy counts under a random value of its own, and asks again in a minute
}
// Every request counts for its address (Cloudflare's rate limiter, REQS in wrangler.toml, per address and Cloudflare location): past the
// limit it's 429 before any object is woken. The limiter's own trouble, or none bound (tests), stops nobody
async function busy(env, ak) { if (env.REQS && typeof env.REQS.limit === 'function') try { const x = await env.REQS.limit({ key: ak }); return !!x && x.success === false; } catch (e) { /* on */ } return false; }

export default {
  async fetch(req, env, ctx) {
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
    const url = new URL(req.url), parts = url.pathname.split('/').filter(Boolean);
    try {
      if (parts[0] !== 'v1') return json({ error: 'not found' }, 404);
      const addr = addrKey(req.headers.get('CF-Connecting-IP') || 'unknown'), salt = await saltOf(env, ctx), fk = await sha256hex(`fail|${addr}|${salt}`);
      if (await busy(env, fk)) return json({ error: 'slow down' }, 429);
      if (parts[1] === 'health' && parts.length === 2) {   // v6 (pairs, below; a phone checks this before it makes or accepts a friend link); v5: with the last two days' push answers by service and status (counts only), so a failing push service shows
        let push = null; const k = kept(env), t = now();   // (at most a minute old: asking doesn't wake the key's object every time)
        if (env.KEYS) { if (k.stats && t - k.at < HEALTH_MS && t >= k.at) push = k.stats; else try { push = k.stats = await askKeys(env, 'stats', KEYS_MS); k.at = t; } catch (e) { push = null; } }
        return json({ ok: true, v: 6, push });   // v6: pairs (max: 2) and their 'ended' answer
      }
      if (parts[1] === 'push' && parts[2] === 'key' && parts.length === 3) {   // the public half of the server's push key
        if (req.method !== 'GET' || !env.KEYS) return json({ error: 'not found' }, 404);
        const k = kept(env); if (!k.pub) k.pub = (await askKeys(env, 'public', 8000)).key;
        return json({ key: k.pub });
      }
      if (parts[1] !== 'crews') return json({ error: 'not found' }, 404);
      if (parts.length === 2) {   // make a group
        if (req.method !== 'POST') return json({ error: 'not found' }, 404);
        const text = await bodyText(req, MAX_BODY); if (text == null) return json({ error: 'too big' }, 413);
        let b = null; try { b = JSON.parse(text); } catch (e) { b = null; }
        if (!b || typeof b !== 'object' || !ID.test(b.id || '') || !HEX64.test(b.auth || '') || (b.mtok != null && (!HEX64.test(b.mtok) || !box(b.name)))
          || b.mtok === b.auth || ('max' in b && (b.max !== 2 || !b.mtok))) return json({ error: 'bad crew' }, 400);   // max: only 2 (a pair), and a pair has its maker from the start. An invite is never a member's token
        // counted only once the request is a valid one; an IPv6 address by its /64
        const day = new Date(now()).toISOString().slice(0, 10), gate = env.GATE.get(env.GATE.idFromName(await sha256hex(`${addr}|${day}|${salt}`)));
        if (!(await (await gate.fetch('https://gate/hit', { method: 'POST' })).json()).ok) return json({ error: 'too many new crews today' }, 429);
        return env.CREW.get(env.CREW.idFromName(b.id)).fetch('https://crew/create', { method: 'POST', body: JSON.stringify({ auth: b.auth, mtok: b.mtok || null, name: b.mtok ? b.name : null, ...(b.max === 2 ? { max: 2 } : {}) }) });
      }
      const id = parts[2], tok = (req.headers.get('Authorization') || '').replace(/^Bearer\s+/i, '');
      if (!ID.test(id || '') || !ROUTES.has(parts[3]) || parts.length > 6) return json({ error: 'not found' }, 404);
      const t = now(), ah = await sha256hex(tok), who = `${id}|${ah}`;
      if (failBlocked(fk, t) && !isKnown(who, t)) return json({ error: 'slow down' }, 429);   // too many refusals from this address this minute: no group is woken
      if (!B64U.test(tok) || tok.length > 100) return json({ error: 'not allowed' }, 401);
      const sub = new URL('https://crew/' + parts.slice(3).join('/')); sub.search = url.search;
      // the group's own object trusts X-Auth, so it's always made here from the bearer token, never passed through
      // X-Crew: the group's id, which its object can't see for itself; a push names the group it's from
      const init = { method: req.method, headers: { 'X-Auth': ah, 'X-Delete-Token': req.headers.get('X-Delete-Token') || '', 'X-Crew': id, ...(parts[3] === 'join' ? { 'X-From': fk } : {}) } };   // X-From: the address, hashed: for a join's limit only
      if (req.method === 'POST') { const text = await bodyText(req, MAX_BODY); if (text == null) return json({ error: 'too big' }, 413); init.body = text; }
      const res = await env.CREW.get(env.CREW.idFromName(id)).fetch(sub, init);
      if (res.status === 401 || res.status === 403) await failCount(fk, t, env);
      if (res.ok || res.status === 401) knownNow(who, t, res.ok);
      return res;
    } catch (e) { return json({ error: 'server error' }, 500); }
  },
};

// One per group: its invite-token hash, its members (each a member-token hash and a scrambled name; "h:<hash>" finds the member),
// who leads it, and its posts, keyed by time. SQLite-backed (the free plan's kind), used through the key-value calls.
export class Crew {
  // live: member id -> { ts, ct, iv }, the newest scrambled position of each member sharing theirs. Memory only, on purpose: it's
  // never written to storage, and if the object sleeps the positions are simply gone until the next one comes in (a minute or so).
  // jwt: the signed token per push service, as Keys last handed it out
  constructor(ctx, env) { this.ctx = ctx; this.env = env || {}; this.s = ctx.storage; this.q = Promise.resolve(); this.live = new Map(); this.jwt = new Map(); this.chg = new Map(); this.from = []; }
  // new members in the last hour by address (hashed; memory only): one address can't use up what a group takes
  joins(t, a) { this.from = this.from.filter(x => t - x[0] < 3600e3); return this.from.filter(x => x[1] === a).length; }
  liveNow(t) { for (const [k, v] of this.live) if (t - v.ts > LIVE_MS) this.live.delete(k); return this.live; }
  // One request at a time per group. A request reads the group's record, may wait on its body or a hash, then writes the record
  // back; two overlapping requests could otherwise undo each other (a post landing mid-removal would bring the old invite back).
  locked(fn) { const run = this.q.then(fn); this.q = run.catch(() => {}); return run; }
  fetch(req) { return this.locked(() => this.handle(req)); }
  async handle(req) {
    const url = new URL(req.url), path = url.pathname.split('/').filter(Boolean), M = req.method, t = now(), gid = req.headers.get('X-Crew') || '';
    const meta = await this.s.get('meta');
    if (path[0] === 'create') {
      const b = await req.json();
      if (meta) {   // making it again (a retry) is fine with the same invite; nobody else can take the id
        if (meta.auth !== b.auth) return json({ error: 'crew exists' }, 409);
        const mid = b.mtok ? await this.s.get('h:' + b.mtok) : null; return json({ ok: true, ...(mid ? { mid } : {}) });
      }
      if (!b.mtok) { await this.s.setAlarm(t + DAY); await this.s.put('meta', { auth: b.auth, created: t, n: 0 }); return json({ ok: true }, 201); }   // the old kind (Dec 15: with its own daily sweep, no first request needed)
      const mid = rid();
      await this.s.setAlarm(t + DAY);
      await this.s.put({ meta: { auth: b.auth, created: t, n: 0, v: 2, mk: 1, lead: mid, mn: 1, rev: 1, ...(b.max === 2 ? { max: 2 } : {}) }, ['m:' + mid]: { mid, h: b.mtok, ts: t, name: b.name }, ['h:' + b.mtok]: mid });
      return json({ ok: true, mid }, 201);
    }
    if (!meta) return json({ error: 'not allowed' }, 401);
    if (meta.ended) {   // an ended pair: its two phones hear "ended" for 30 days; anyone else, as for a group that never existed
      if (t - meta.ended >= ENDED_DAYS * DAY) { await this.s.deleteAll(); return json({ error: 'not allowed' }, 401); }
      const a = req.headers.get('X-Auth') || '';
      return HEX64.test(a) && (meta.hs || []).includes(a) ? json({ error: 'ended' }, 410) : json({ error: 'not allowed' }, 401);
    }
    if (this.deserted(meta)) { await this.gone(t); return json({ error: 'not allowed' }, 401); }   // everyone had left it before Dec 24, when its posts still stayed
    // me: the member this token belongs to. The invite is never a member's token, whatever is stored under it
    const auth = req.headers.get('X-Auth') || '', me = HEX64.test(auth) && auth !== meta.auth ? (await this.s.get('h:' + auth)) || null : null;
    if (!(await this.s.getAlarm())) {   // v0.18.4: the daily sweep (alarm, below), for groups made before it. Dec 15: a group whose alarm had stopped (no posts or chat)
      if (await this.retire(t, meta)) return json({ error: 'not allowed' }, 401);   // gets the 60/180-day retention on its first contact (before this request's own check-in is counted, so a member returning after 60 days starts without their old push address) of any kind, before it is served
      await this.s.setAlarm(t + DAY);
    }
    const invite = !!auth && auth === meta.auth, lead = !!me && meta.lead === me, rev = meta.rev || 0;
    if (me) { const rec = await this.s.get('m:' + me); if (rec && t - (rec.seen || rec.ts) >= DAY) await this.s.put('m:' + me, { ...rec, seen: t }); }   // to the day, no finer
    const open = !meta.lead && meta.v !== 2;   // an old group nobody leads: its invite token still reads and posts
    if (invite && open && !(t - (meta.seen || 0) < DAY)) { meta.seen = t; await this.s.put('meta', meta); }   // (and that it's used, to the day: it has no members whose check-ins say so)
    const body = () => req.json().catch(() => null);
    if (path[0] === 'join' && path.length === 1 && M === 'POST') {
      if (this.lapsed(t, meta)) { await this.end(t); return json({ error: 'expired' }, 410); }   // a pair nobody joined in 14 days
      if (me) return json({ mid: me, lead });
      if (!invite) return json({ error: 'not allowed' }, 401);
      const b = await body(); if (!b || !HEX64.test(b.mtok || '') || b.mtok === meta.auth || !box(b.name)) return json({ error: 'bad member' }, 400);
      const had = await this.s.get('h:' + b.mtok); if (had) return json({ mid: had, lead: meta.lead === had });   // a retry
      if (meta.max && (meta.mn || 0) >= meta.max) return json({ error: 'used' }, 409);   // a pair has its two
      if ((meta.mn || 0) >= MAX_MEMBERS) return json({ error: 'the group is full' }, 409);
      const jt = (meta.jt || []).filter(x => t - x < DAY);   // when the last day's new members joined (at most 60 times)
      if (jt.length >= JOINS_PER_DAY || jt.filter(x => t - x < 3600e3).length >= JOINS_PER_HOUR) return json({ error: 'slow down' }, 429);
      const a = req.headers.get('X-From') || ''; if (this.joins(t, a) >= JOINS_PER_ADDR) return json({ error: 'slow down' }, 429);
      this.from.push([t, a]);
      const mid = rid();
      await this.s.put({ ['m:' + mid]: { mid, h: b.mtok, ts: t, name: b.name }, ['h:' + b.mtok]: mid, meta: { ...meta, mn: (meta.mn || 0) + 1, rev: rev + 1, jr: rev + 1, jt: [...jt, t] } });
      return json({ mid, lead: false }, 201);
    }
    if (!me && !(invite && open && path[0] === 'posts')) {
      // someone who left (or was removed) can still delete what they sent, with its own delete token; anything else is one and the same answer
      const dt = M === 'DELETE' && path.length === 2 && (path[0] === 'posts' || path[0] === 'chat') ? req.headers.get('X-Delete-Token') || '' : '';
      const k = dt ? await this.s.get((path[0] === 'chat' ? 'cx:' : 'ix:') + path[1]) : null, rec = k ? await this.s.get(k) : null;
      if (!rec || !rec.del || rec.del !== await sha256hex(dt)) return json({ error: 'not allowed' }, 401);
      await (path[0] === 'chat' ? this.dropChat(t, meta, k, path[1]) : this.dropPost(meta, k, path[1])); return json({ ok: true });
    }
    // changes that write (a post, message or position has its own limit; so has a join): so many a minute per member, counted in memory
    if (me && M === 'POST' && (path[0] === 'members' || path[0] === 'push' || path[0] === 'claim')) {
      const c = this.chg.get(me); if (!c || t - c.w >= 60e3 || t < c.w) this.chg.set(me, { w: t, n: 1 }); else if (++c.n > CHANGES_PER_MIN) return json({ error: 'slow down', you: true }, 429);
    }
    if (path[0] === 'posts') {
      if (path.length === 1 && M === 'GET') {
        const since = Math.max(0, +url.searchParams.get('since') || 0, t - POST_DAYS * 864e5);
        const m = await this.s.list({ prefix: 'p:', start: key(since + 1), limit: 200 });
        return json({ now: t, posts: [...m.values()].map(({ id, ts, ct, iv, from }) => ({ id, ts, ct, iv, ...(from ? { m: from } : {}) })), lead: meta.lead || null, me, rev, inv: meta.inv || null, live: this.liveNow(t).size, cl: meta.cl || null, ...(meta.max ? { max: meta.max } : {}) });
      }
      if (path.length === 1 && M === 'POST') {
        const b = await body();
        if (!b || typeof b.ct !== 'string' || typeof b.iv !== 'string' || !B64U.test(b.ct) || !B64U.test(b.iv) || b.ct.length > MAX_CT || b.iv.length > 32 || (b.del != null && !HEX64.test(b.del)))
          return json({ error: 'bad post' }, 400);
        const recent = await this.s.list({ prefix: 'p:', start: key(t - 3600e3) }), twin = this.twin(recent, me, b.del); if (twin) return json({ id: twin.id, ts: twin.ts });
        const rl = await this.sentLately(t), mine = me ? rl.p.filter(x => x[1] === me) : [];
        if (rl.p.length >= POSTS_PER_HOUR && (me ? mine.length : rl.p.filter(x => !x[1]).length) >= FIRST_FEW) return json({ error: 'slow down' }, 429);
        if (mine.length >= POSTS_PER_MEMBER) return json({ error: 'slow down', you: true }, 429);
        await this.trim(t, meta);
        const id = rid(), k = `${key(t)}:${id}`;
        const nt = b.notify === true && !!me && mine.filter(x => x[2]).length < BITES_PER_MEMBER;   // past 10 an hour: posted, but no buzz
        rl.p.push([t, me || '', nt ? 1 : 0]);
        await this.s.put({ rl, [k]: { id, ts: t, ct: b.ct, iv: b.iv, del: b.del || null, ...(me ? { from: me } : {}), ...(nt ? { nt: 1 } : {}) }, ['ix:' + id]: k, meta: { ...meta, n: (meta.n || 0) + 1, last: t } });
        if (nt || (b.notify === true && !me)) await this.queuePush(t, { k: 'bite', g: gid, id, ts: t, ct: b.ct, iv: b.iv }, me);   // a hot bite: the others' phones buzz
        return json({ id, ts: t }, 201);
      }
      if (path.length === 2 && M === 'DELETE') {   // its poster (with the post's own delete token) or the leader
        const k = await this.s.get('ix:' + path[1]); if (!k) return json({ ok: true });
        const rec = await this.s.get(k), dt = req.headers.get('X-Delete-Token') || '';
        if (!rec || (!lead && (!rec.del || !dt || rec.del !== await sha256hex(dt)))) return json({ error: 'not allowed' }, 403);
        await this.dropPost(meta, k, path[1]); return json({ ok: true });
      }
    }
    if (path[0] === 'chat') {   // members only (never the invite token of an old group, which can't get this far: see above)
      if (path.length === 1 && M === 'GET') {
        const since = Math.max(0, +url.searchParams.get('since') || 0, t - CHAT_DAYS * DAY);
        const m = await this.s.list({ prefix: 'c:', start: ckey(since + 1), limit: 200 });
        const gone = [...(await this.s.list({ prefix: 'cg:', start: gkey(t - CHAT_DAYS * DAY), limit: GONE_MAX, reverse: true })).values()].map(g => g.id);   // deleted, the newest first: phones drop them
        return json({ now: t, chat: [...m.values()].map(({ id, ts, ct, iv, from }) => ({ id, ts, ct, iv, m: from || null })), gone });
      }
      if (path.length === 1 && M === 'POST') {
        const b = await body();
        if (!b || typeof b.ct !== 'string' || typeof b.iv !== 'string' || !B64U.test(b.ct) || !B64U.test(b.iv) || b.ct.length > MAX_CHAT_CT || b.iv.length > 32 || (b.del != null && !HEX64.test(b.del)))
          return json({ error: 'bad message' }, 400);
        const recent = await this.s.list({ prefix: 'c:', start: ckey(t - 3600e3) }), twin = this.twin(recent, me, b.del); if (twin) return json({ id: twin.id, ts: twin.ts });
        const rl = await this.sentLately(t);
        const mine = rl.c.filter(x => x[1] === me).length;
        if (rl.c.length >= CHAT_PER_HOUR && mine >= FIRST_FEW) return json({ error: 'slow down' }, 429);   // (used up: the first few from everyone still go)
        if (mine >= CHAT_PER_MEMBER) return json({ error: 'slow down', you: true }, 429);
        await this.trimChat(t, meta);
        const id = rid(), k = `${ckey(t)}:${id}`; rl.c.push([t, me]);
        await this.s.put({ rl, [k]: { id, ts: t, ct: b.ct, iv: b.iv, del: b.del || null, from: me }, ['cx:' + id]: k, meta: { ...meta, cn: (meta.cn || 0) + 1, cl: t } });
        await this.queuePush(t, { k: 'chat', g: gid, id, ts: t, ct: b.ct, iv: b.iv }, me);
        return json({ id, ts: t }, 201);
      }
      if (path.length === 2 && M === 'DELETE') {   // its sender (with the message's own delete token) or the leader
        const k = await this.s.get('cx:' + path[1]); if (!k) return json({ ok: true });
        const rec = await this.s.get(k), dt = req.headers.get('X-Delete-Token') || '';
        if (!rec || (!lead && (!rec.del || !dt || rec.del !== await sha256hex(dt)))) return json({ error: 'not allowed' }, 403);
        await this.dropChat(t, meta, k, path[1]); return json({ ok: true });
      }
    }
    if (path[0] === 'push' && path.length === 1) {   // this device's notifications for this group (a member may have 3 devices)
      if (M === 'DELETE') {   // ?h=<this device's address hash>: just this device; without it (app 0.23.0): all of this member's
        const h = url.searchParams.get('h') || '';
        if (h && !/^[0-9a-f]{16}$/.test(h)) return json({ error: 'bad device' }, 400);
        if (h) await this.s.delete([subKey(me, h), ...(await this.mySubs(me)).filter(([k, w]) => k === 'w:' + me).map(([k]) => k)]);   // (and a 0.23.0 copy)
        else await this.dropSubs(me);
        return json({ ok: true });
      }
      if (M === 'POST') {
        const b = await body(), s = b && b.sub;
        if (!s || !okEndpoint(s.endpoint, this.env) || !B64U.test(s.p || '') || s.p.length !== 87 || !B64U.test(s.a || '') || s.a.length !== 22) return json({ error: 'bad subscription' }, 400);
        const h = (await sha256hex(s.endpoint)).slice(0, 16), k = subKey(me, h);
        const mine = (await this.mySubs(me)).filter(([x]) => x !== k), drop = mine.filter(([x, w]) => x === 'w:' + me && w.e === s.endpoint).map(([x]) => x);   // 0.23.0's copy of this same address
        const rest = mine.filter(([x]) => !drop.includes(x)).sort((a, b) => a[1].ts - b[1].ts);
        while (rest.length >= SUBS_PER_MEMBER) drop.push(rest.shift()[0]);   // a fourth device: the longest-unseen one goes
        if (drop.length) await this.s.delete(drop);
        await this.s.put(k, { e: s.endpoint, p: s.p, a: s.a, ts: t }); return json({ ok: true, h });
      }
    }
    if (path[0] === 'members') {
      if (path.length === 1 && M === 'GET') {
        const m = [...(await this.s.list({ prefix: 'm:' })).values()].sort((a, b) => a.ts - b.ts), L = m.find(x => x.mid === meta.lead);
        return json({ me, lead: meta.lead || null, rev, leadAway: !!meta.lead && (!L || t - (L.seen || L.ts) >= LEAD_AWAY_DAYS * DAY), members: m.map(({ mid, ts, name }) => ({ mid, ts, name })), ...(meta.max ? { max: meta.max } : {}) });
      }
      if (path.length === 2 && path[1] === 'me' && M === 'DELETE') {   // leave
        if (meta.max) { await this.end(t); return json({ ok: true, lead: null }); }   // a pair ends for both
        const rec = await this.s.get('m:' + me); await this.s.delete(['m:' + me, 'h:' + auth]); await this.dropSubs(me); this.live.delete(me);
        const m = { ...meta, mn: Math.max(0, (meta.mn || 1) - 1), rev: rev + 1 };
        if (lead) { const rest = [...(await this.s.list({ prefix: 'm:' })).values()].sort((a, b) => a.ts - b.ts); m.lead = rest.length ? rest[0].mid : null; if (!m.lead) m.v = 2; }
        // mk: made with its maker as a member (or its invite replaced since), so nobody uses it with the invite alone. Groups from before Dec 24
        // don't say; one whose maker has just left, or with a replaced invite, does. Any other might be from before members, and is left for whoever hasn't joined yet
        if (!m.mk) { if (meta.inv || (rec && rec.ts === meta.created)) m.mk = 1; else if (this.deserted(m)) m.old = 1; }
        if (m.old) m.seen = t;   // (its 180 quiet days count from here: the check-ins went with the members)
        if (this.deserted(m)) { await this.gone(t); return json({ ok: true, lead: null }); }   // the last one out: nothing stays for whoever still has the link
        await this.s.put('meta', m); return json({ ok: true, lead: m.lead || null });
      }
      if (path.length === 3 && path[1] === 'me' && path[2] === 'name' && M === 'POST') {   // a member changes the name the group sees
        const b = await body(), rec = await this.s.get('m:' + me); if (!b || !box(b.name) || !rec) return json({ error: 'bad name' }, 400);
        await this.s.put({ ['m:' + me]: { ...rec, name: b.name }, meta: { ...meta, rev: rev + 1 } }); return json({ ok: true });
      }
      if (path.length === 2 && path[1] === 'remove' && M === 'POST') {   // several at once: they're all out before the new invite is there for anyone to read (with none of them left here, the invite is still replaced: they had the old one)
        if (!lead) return json({ error: 'only the leader can' }, 403);
        const b = await body(), ids = b && Array.isArray(b.mids) && b.mids.length && b.mids.length <= MAX_MEMBERS && b.mids.every(x => typeof x === 'string' && MID.test(x)) ? [...new Set(b.mids)] : null;
        if (!ids || ids.includes(me)) return json({ error: 'bad members' }, 400);
        const them = (await Promise.all(ids.map(x => this.s.get('m:' + x)))).filter(Boolean);
        if (!meta.max && !(await this.newInvite(b, meta))) return json({ error: 'a new invite is needed' }, 400);
        if (meta.max) { if (!them.length) return json({ error: 'no such member' }, 404); await this.end(t); return json({ ok: true, removed: 1 }); }
        if (this.changed(b, meta)) return json({ error: 'changed', rev }, 409);
        await this.takeOut(them, meta, b, rev); return json({ ok: true, removed: them.length, rev: rev + 1 });
      }
      if (path.length === 3 && MID.test(path[1]) && M === 'POST' && (path[2] === 'remove' || path[2] === 'lead')) {
        if (!lead) return json({ error: 'only the leader can' }, 403);
        const them = await this.s.get('m:' + path[1]); if (!them || them.mid === me) return json({ error: 'no such member' }, 404);
        if (path[2] === 'lead') { await this.s.put('meta', { ...meta, lead: them.mid, rev: rev + 1 }); return json({ ok: true, lead: them.mid }); }
        if (meta.max) { await this.end(t); return json({ ok: true }); }   // a pair ends for both (no new invite: there's no one to send it to)
        const b = await body(); if (!(await this.newInvite(b, meta))) return json({ error: 'a new invite is needed' }, 400);
        if (this.changed(b, meta)) return json({ error: 'changed', rev }, 409);
        await this.takeOut([them], meta, b, rev); return json({ ok: true, rev: rev + 1 });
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
      await this.s.put('meta', { ...meta, lead: me, v: 2, rev: rev + 1, ...(meta.v !== 2 ? { old: 1 } : {}) }); return json({ ok: true, lead: me });
    }
    return json({ error: 'not found' }, 404);
  }
  // v0.18.4: once a day, posts past 30 days go even when nobody posts again (they used to go only with the next post). It runs in
  // the same line as requests. Dec 15: it keeps running every day while the group exists (before, only while it had posts or chat),
  // drops the push addresses of members unseen for 60 days, and deletes a group with nothing at all for 180 days (no alarm left).
  // v0.23: the alarm also sends notifications. A new message sets it to go off at once; each run sweeps, sends the next few
  // (outside the line, so the group keeps answering while the push services do), and goes again a second later while more wait.
  async alarm() {
    const t = now();
    const job = await this.locked(async () => {
      const meta = await this.s.get('meta'); if (!meta) return null;
      if (meta.ended) { if (t - meta.ended >= ENDED_DAYS * DAY) await this.s.deleteAll(); else await this.s.setAlarm(meta.ended + ENDED_DAYS * DAY); return null; }   // a tombstone's own sweep
      if (this.lapsed(t, meta)) { await this.end(t); return null; }
      if (this.deserted(meta)) { await this.gone(t); return null; }
      if (meta.max && (meta.mn || 0) < meta.max) await this.s.setAlarm(t + DAY);   // an unanswered pair looks again tomorrow, whether or not it has posts
      if (await this.retire(t, meta)) return null;
      await this.trim(t, meta, true); await this.trimChat(t, meta, true); await this.s.put('meta', meta);
      if (await this.s.get('rl')) { const rl = await this.sentLately(t); if (rl.p.length || rl.c.length) await this.s.put('rl', rl); else await this.s.delete('rl'); }   // who sent when: needed for an hour, gone within a day
      return this.pushJob(t);
    });
    if (job && job.length) {
      let res = null; try { res = await this.pushSend(job, t); } catch (e) { res = null; }   // no key to sign with: these few are dropped, not retried forever
      await this.locked(() => this.pushDone(job, res || [], now()));
    }
    await this.locked(async () => {
      const m2 = await this.s.get('meta'); if (!m2 || m2.ended) return;
      if ((await this.s.list({ prefix: 'q:', limit: 1 })).size) { await this.s.setAlarm(now() + 1000); return; }
      await this.s.setAlarm(t + DAY);   // Dec 15: every day while the group is there (it used to stop with no posts or chat), so an idle group is still swept
    });
  }
  async retire(t, meta) {   // Dec 15 retention (the alarm's every run, and the first request of a group whose alarm had stopped): true when the group was deleted
    const ms = [...(await this.s.list({ prefix: 'm:' })).values()], seen = m => m.seen || m.ts || 0;
    const act = Math.max(meta.created || 0, meta.last || 0, meta.cl || 0, meta.seen || 0, ...(meta.jt || []), ...ms.map(seen));   // the newest post, chat message, join or check-in
    if (t - act >= GROUP_IDLE_DAYS * DAY) { await this.wipe(); await this.s.deleteAlarm(); return true; }   // 180 days of nothing: the whole group goes
    for (const m of ms) if (t - seen(m) >= SUB_IDLE_DAYS * DAY) await this.dropSubs(m.mid);   // a phone gone quiet for 60 days: its push addresses go
    return false;
  }
  lapsed(t, meta) { return !!meta.max && (meta.mn || 0) < meta.max && t - meta.created >= PAIR_DAYS * DAY; }   // a pair still waiting for its second member
  deserted(meta) { return meta.v === 2 && !meta.old && !meta.lead && !(meta.mn > 0); }   // had members from the start, and the last one left (old: maybe from before members, so there may be phones that haven't joined yet)
  async wipe() { await this.s.deleteAll(); this.live.clear(); this.chg.clear(); }
  async gone(t) { await this.wipe(); await this.s.put('meta', { ended: t, hs: [] }); await this.s.setAlarm(t + ENDED_DAYS * DAY); }   // nothing kept but when it ended: its id can't be taken again by someone with an old link
  async newInvite(b, meta) { return !!b && HEX64.test(b.auth || '') && b.auth !== meta.auth && box(b.inv) && !(await this.s.get('h:' + b.auth)); }
  changed(b, meta) { return b.rev != null && !(b.rev >= (meta.jr || 0)); }   // someone joined after the list the leader was looking at (jr: the rev of the newest join). A new name or a leave doesn't count: renaming can't dodge a removal
  async takeOut(them, meta, b, rev) {   // members out, their push addresses and positions with them, and the new invite in
    const ks = them.flatMap(m => ['m:' + m.mid, 'h:' + m.h]).concat('h:' + meta.auth);   // ('h:' + the old invite: stored by a join from before Dec 24, which it no longer opens anything for)
    for (let i = 0; i < ks.length; i += 128) await this.s.delete(ks.slice(i, i + 128));
    for (const m of them) { await this.dropSubs(m.mid); this.live.delete(m.mid); }
    // what they, and anyone else who's gone, sent no longer counts against the others; the new invite starts with its own count of new
    // members; and the old one opens nothing any more, so there's nobody to keep the group for once it empties (old: see deserted)
    const rl = await this.sentLately(now()), here = await this.here(), rest = l => l.filter(x => !x[1] || here.has(x[1])); this.from = [];
    const { old, ...kept } = meta; void old;
    await this.s.put({ rl: { p: rest(rl.p), c: rest(rl.c) }, meta: { ...kept, mk: 1, auth: b.auth, inv: b.inv, mn: Math.max(1, (meta.mn || 1) - them.length), rev: rev + 1, jt: [] } });
  }
  twin(recent, me, del) { return me && del ? [...recent.values()].find(v => v.from === me && v.del === del) : null; }   // the same delete token from the same member: sent again because the answer got lost
  async here() { return new Set([...(await this.s.list({ prefix: 'm:' })).keys()].map(k => k.slice(2))); }   // the ids of the members there are
  async sentLately(t) {   // what was sent in the last hour, also when it's been deleted since: { p: [[time, member, 1 when it buzzed]], c: [[time, member]] }
    let rl = await this.s.get('rl');
    if (!rl) {   // the first time, or after a quiet hour: from what's there, sent by whoever still is
      const here = await this.here(), l = async (pre, k) => [...(await this.s.list({ prefix: pre, start: k(t - 3600e3) })).values()].filter(v => !v.from || here.has(v.from)).map(v => [v.ts, v.from || '', v.nt ? 1 : 0]);
      rl = { p: await l('p:', key), c: await l('c:', ckey) };
    }
    return { p: rl.p.filter(x => t - x[0] < 3600e3), c: rl.c.filter(x => t - x[0] < 3600e3) };
  }
  async dropPost(meta, k, id) { await this.s.delete([k, 'ix:' + id]); await this.s.put('meta', { ...meta, n: Math.max(0, (meta.n || 1) - 1) }); await this.unqueue(id); }
  async dropChat(t, meta, k, id) { await this.s.delete([k, 'cx:' + id]); await this.s.put({ meta: { ...meta, cn: Math.max(0, (meta.cn || 1) - 1) }, [`${gkey(t)}:${id}`]: { id, ts: t } }); await this.unqueue(id); }
  async makeRoom(pre, from, over) {   // a full group: what members who are gone had sent, then the oldest of whoever has the most in it, one after another -> [[key, item]]
    const by = new Map(); for (const e of await this.s.list({ prefix: pre, start: from })) { const w = e[1].from || ''; if (!by.has(w)) by.set(w, []); by.get(w).push(e); }
    const here = await this.here(), left = [...by].filter(([w]) => w && !here.has(w)).map(([, l]) => l);
    const out = []; for (let i = 0; i < over + MAKE_ROOM; i++) { const l = (left.some(x => x.length) ? left : [...by.values()]).reduce((a, b) => (b.length > a.length || (b.length === a.length && b.length && b[0][0] < a[0][0]) ? b : a), []); if (!l.length) break; out.push(l.shift()); }
    return out;
  }
  async end(t) {   // a pair that ends: everything goes but a tombstone (when it ended, and its phones' token hashes), deleted 30 days on
    const hs = [...(await this.s.list({ prefix: 'h:' })).keys()].map(k => k.slice(2)).filter(h => HEX64.test(h)).slice(0, 2);
    await this.wipe(); await this.s.put('meta', { ended: t, hs }); await this.s.setAlarm(t + ENDED_DAYS * DAY);
  }
  async trimChat(t, meta, sweep) {   // chat past 14 days goes, and the oldest past 2,000
    const old = [...(await this.s.list({ prefix: 'c:', end: ckey(t - CHAT_DAYS * DAY) })).entries()];
    let n = meta.cn || 0;
    const over = Math.max(0, n - old.length - MAX_CHAT + (sweep ? 0 : 1));
    if (over) old.push(...(await this.makeRoom('c:', ckey(t - CHAT_DAYS * DAY), over)));
    for (let i = 0; i < old.length; i += 64) {
      const batch = old.slice(i, i + 64); await this.s.delete(batch.flatMap(([k, v]) => [k, 'cx:' + v.id])); n -= batch.length;
    }
    if (old.length) meta.cn = Math.max(0, n);
    const gone = [...(await this.s.list({ prefix: 'cg:', end: gkey(t - CHAT_DAYS * DAY) })).keys()];
    for (let i = 0; i < gone.length; i += 128) await this.s.delete(gone.slice(i, i + 128));
  }
  // ----- notifications -----
  async mySubs(mid) { return [...(await this.s.list({ prefix: 'w:' + mid })).entries()].filter(([k]) => subMid(k) === mid); }   // [[key, { e, p, a, ts }]]
  async dropSubs(mid) { const ks = (await this.mySubs(mid)).map(([k]) => k); if (ks.length) await this.s.delete(ks); }
  async unqueue(id) { const ks = [...(await this.s.list({ prefix: 'q:' })).entries()].filter(([k, q]) => q.id === id).map(([k]) => k); if (ks.length) await this.s.delete(ks); }   // deleted before its push went
  async queuePush(t, msg, from) {   // the message, scrambled as the group sent it, for every phone here with notifications on but the sender's
    const subs = [...(await this.s.list({ prefix: 'w:' })).keys()].filter(k => subMid(k) !== from).length; if (!subs) return;
    const meta = await this.s.get('meta'), day = new Date(t).toISOString().slice(0, 10), pd = meta.pd && meta.pd.d === day ? meta.pd : { d: day, n: 0 };
    if (pd.n + subs > PUSH_DAY_MAX) return;   // a group's 3,000 a day is used up: the message is in the chat, without a buzz
    await this.s.put('meta', { ...meta, pd: { d: day, n: pd.n + subs } });
    const q = { ...msg, from: from || null, after: '' };
    if (q.ct && q.ct.length > PUSH_CT_MAX) { delete q.ct; delete q.iv; }   // too big for a push: the phone shows a plain "new message"
    await this.s.put(`${qkey(t)}:${msg.id}`, q);
    await this.s.setAlarm(t);
  }
  async pushJob(t) {   // the next pushes to send: [{ qk, q, take: [[member id, push address]], done }], PUSH_BATCH at most
    const qs = await this.s.list({ prefix: 'q:', limit: 20 }); if (!qs.size) return [];
    const subs = [...(await this.s.list({ prefix: 'w:' })).entries()].sort((a, b) => (a[0] < b[0] ? -1 : 1));   // [[device key, address]]
    const job = []; let left = PUSH_BATCH;
    for (const [qk, q] of qs) {
      if (t - q.ts > PUSH_STALE_MS) { job.push({ qk, q, take: [], done: true }); continue; }   // stuck for hours: no longer news
      const to = subs.filter(([k]) => k > (q.after || '') && subMid(k) !== q.from && (!q.only || q.only.includes(k))), take = to.slice(0, left);
      job.push({ qk, q, take, done: take.length === to.length }); left -= take.length;
      if (left <= 0) break;
    }
    return job;
  }
  async pushSend(job, t) {   // -> [[device key, status, address]]; 0: no answer within 10 s
    const out = [];
    await Promise.all(job.flatMap(j => j.take.map(async ([k, w]) => {
      const q = j.q, body = new TextEncoder().encode(JSON.stringify({ v: 1, g: q.g, k: q.k, id: q.id, ts: q.ts, ...(q.from ? { m: q.from } : {}), ...(q.ct ? { ct: q.ct, iv: q.iv } : {}) }));   // m: the sender, so the phone shows the member list's name
      let status = 0;
      try {
        const r = await fetch(w.e, { method: 'POST', redirect: 'manual', signal: AbortSignal.timeout(10000),
          body: await encryptPush({ p: w.p, a: w.a }, body, { pad: padTo(body.length) }),   // every push one of a few sizes, so its size gives little away
          headers: { Authorization: await this.tokenFor(new URL(w.e).origin, t), 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream',
            TTL: String(PUSH_TTL[q.k] || 3600), Urgency: 'high', ...(q.k === 'chat' ? { Topic: await pushTopic(q.g, w.e) } : {}) } });   // Topic: a message not yet delivered is replaced by the next
        status = r.status;
      } catch (e) { status = 0; }
      out.push([k, status, w.e]);
    })));
    return out;
  }
  async pushDone(job, res, t) {
    const meta = await this.s.get('meta'); if (!meta || meta.ended) return;   // the pair ended (or the group went) while these were out: write nothing back beside the tombstone
    const again = new Map(), stat = {}, there = new Set((await Promise.all(job.map(async j => ((await this.s.get(j.qk)) ? j : null)))).filter(Boolean));   // one deleted while these were out stays deleted: no more of it goes
    for (const [k, st, e] of res) {
      const svc = pushService(e); stat[svc] = stat[svc] || {}; stat[svc][st] = (stat[svc][st] || 0) + 1;
      if (st === 404 || st === 410) { const w = await this.s.get(k); if (w && w.e === e) await this.s.delete(k); }   // the address is gone (turned off in the phone's settings, or it expired)
      else if (st === 0 || st === 429 || st >= 500) {   // no answer, too many, or the service's own trouble: once more, a second later
        const j = job.find(x => x.take.some(([kk]) => kk === k)); if (j && there.has(j) && !j.q.retry) again.set(j.q.id, { q: j.q, ks: [...((again.get(j.q.id) || {}).ks || []), k] });
      }
    }
    for (const j of there) { if (j.done) await this.s.delete(j.qk); else await this.s.put(j.qk, { ...j.q, after: j.take[j.take.length - 1][0] }); }
    for (const [id, { q, ks }] of again) await this.s.put(`${qkey(t)}:${id}:r`, { ...q, after: '', only: ks, retry: 1 });
    if (res.length && this.env.KEYS) try { await this.env.KEYS.get(this.env.KEYS.idFromName('vapid')).fetch('https://keys/stat', { method: 'POST', body: JSON.stringify(stat) }); } catch (e) { /* counts only */ }
  }
  async tokenFor(aud, t) {   // the signed token for one push service: made and kept by Keys, reused for 11 hours (Apple: at most one new one an hour)
    const hit = this.jwt.get(aud); if (hit && hit.exp - t > 3600e3) return hit.auth;
    const x = await (await this.env.KEYS.get(this.env.KEYS.idFromName('vapid')).fetch('https://keys/token?aud=' + encodeURIComponent(aud))).json();
    this.jwt.set(aud, x); return x.auth;
  }
  async trim(t, meta, sweep) {   // posts older than 30 days go, and the oldest go past 2,000
    const old = [...(await this.s.list({ prefix: 'p:', end: key(t - POST_DAYS * 864e5) })).entries()];
    let n = meta.n || 0;
    const over = Math.max(0, n - old.length - MAX_POSTS + (sweep ? 0 : 1));   // + 1: room for the post on its way in
    if (over) old.push(...(await this.makeRoom('p:', key(t - POST_DAYS * 864e5), over)));
    for (let i = 0; i < old.length; i += 64) {
      const batch = old.slice(i, i + 64); await this.s.delete(batch.flatMap(([k, v]) => [k, 'ix:' + v.id])); n -= batch.length;
    }
    if (old.length) meta.n = Math.max(0, n);
  }
}

// One, named "vapid": the server's own key pair for Web Push, made the first time it's asked for and kept here; it never leaves.
// Phones get the public half (GET /v1/push/key). The groups' objects get signed tokens: one per push service, reused until an hour
// before it runs out (12 hours), so no service sees a new one more than about twice a day (Apple asks for at most one an hour).
// It also counts push answers by service and status (no addresses, no ids), kept two days and shown by GET /v1/health.
export class Keys {
  constructor(ctx) { this.s = ctx.storage; this.q = Promise.resolve(); this.key = null; }
  fetch(req) { const run = this.q.then(() => this.handle(req)); this.q = run.catch(() => {}); return run; }   // one at a time, so it's made once
  async handle(req) {
    let v = await this.s.get('vapid');
    if (!v) { v = await newVapid(); await this.s.put('vapid', v); }
    const u = new URL(req.url), p = u.pathname, t = now(), day = d => new Date(t - d * DAY).toISOString().slice(0, 10);
    if (p === '/public') return json({ key: v.pub });
    if (p === '/salt') { let salt = await this.s.get('salt'); if (!salt) await this.s.put('salt', salt = b64u(crypto.getRandomValues(new Uint8Array(32)))); return json({ salt }); }   // for hashing addresses (saltOf, above); only the Worker asks
    if (p === '/token') {
      const aud = u.searchParams.get('aud') || ''; if (!/^https?:\/\/[\w.:-]+$/.test(aud)) return json({ error: 'bad audience' }, 400);
      const hit = await this.s.get('tok:' + aud); if (hit && hit.exp - t > 3600e3) return json(hit);
      if (!this.key) this.key = await vapidKey(v);
      const x = await vapidAuth(this.key, aud, VAPID_SUB, t); await this.s.put('tok:' + aud, x); return json(x);
    }
    if (p === '/stat' && req.method === 'POST') {
      let b = null; try { b = await req.json(); } catch (e) { b = null; } if (!b || typeof b !== 'object') return json({ error: 'bad' }, 400);
      const k = 'stat:' + day(0), st = (await this.s.get(k)) || {};
      for (const [svc, by] of Object.entries(b)) if (/^\w{1,12}$/.test(svc) && by && typeof by === 'object') for (const [code, n] of Object.entries(by)) if (/^\d{1,3}$/.test(code) && Number.isFinite(+n)) { st[svc] = st[svc] || {}; st[svc][code] = (st[svc][code] || 0) + Math.max(0, Math.round(+n)); }
      await this.s.put(k, st);
      const old = [...(await this.s.list({ prefix: 'stat:' })).keys()].filter(x => x < 'stat:' + day(1)); if (old.length) await this.s.delete(old);
      return json({ ok: true });
    }
    if (p === '/stats') return json({ [day(0)]: (await this.s.get('stat:' + day(0))) || {}, [day(1)]: (await this.s.get('stat:' + day(1))) || {} });
    return json({ error: 'not found' }, 404);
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
