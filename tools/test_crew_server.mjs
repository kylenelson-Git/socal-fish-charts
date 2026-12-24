// Crew server test, run in Node with a stand-in for Cloudflare's Durable Objects (no account or wrangler needed):
//   node tools/test_crew_server.mjs
// v3: live location (members only, scrambled, memory only, the newest per member, 20 minutes, dropped on stop, leave or removal).
// Checks: health, making a crew (and that a second maker can't take its id), posting and reading with the access token only,
// wrong or missing tokens refused, deleting only with the post's own delete token, size and rate limits, 30-day expiry, the daily
// new-crew limit per address, CORS on every answer. v2: members with their own tokens, the maker leads, only the leader removes
// people (which replaces the invite) or hands over the lead, the leader deletes any post, leaving passes the lead on, and a group of
// the old kind reads with its invite until a member takes the lead.
import worker, { Crew, Gate, Keys } from '../server/src/index.js';
import { encryptPush, okEndpoint } from '../server/src/push.js';
import { namespace } from './do_standin.mjs';

let fails = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' ' + JSON.stringify(detail)}`); if (!ok) fails++; };

const env = {}; Object.assign(env, { CREW: namespace(Crew, env), GATE: namespace(Gate, env), KEYS: namespace(Keys, env) });
const call = async (method, path, { body, token, del, ip = '203.0.113.7' } = {}) => {
  const headers = { 'CF-Connecting-IP': ip }; if (token) headers.Authorization = 'Bearer ' + token; if (del) headers['X-Delete-Token'] = del;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const r = await worker.fetch(new Request('https://api.example' + path, { method, headers, body: body === undefined ? undefined : typeof body === 'string' ? body : JSON.stringify(body) }), env);
  let j = null; try { j = await r.clone().json(); } catch (e) { /* no body */ }
  return { status: r.status, j, cors: r.headers.get('Access-Control-Allow-Origin') };
};
const sha = async s => [...new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)))].map(b => b.toString(16).padStart(2, '0')).join('');
const b64u = n => Buffer.from(crypto.getRandomValues(new Uint8Array(n))).toString('base64url');

const realNow = Date.now; let clock = realNow(); Date.now = () => clock;

let r = await call('GET', '/v1/health'); check('health', r.status === 200 && r.j.ok && r.cors === '*', r);
r = await call('OPTIONS', '/v1/crews/x/posts'); check('preflight', r.status === 204 && r.cors === '*', r);

const id = b64u(16).slice(0, 22), token = b64u(32), auth = await sha(token);
r = await call('POST', '/v1/crews', { body: { id, auth } }); check('make crew', r.status === 201, r);
r = await call('POST', '/v1/crews', { body: { id, auth } }); check('make again, same token: fine', r.status === 200, r);
r = await call('POST', '/v1/crews', { body: { id, auth: await sha('someone else') } }); check('someone else can’t take the id', r.status === 409, r);
r = await call('POST', '/v1/crews', { body: { id: 'short', auth } }); check('bad id refused', r.status === 400, r);

const post = { ct: b64u(300), iv: b64u(12), del: await sha('del-1') };
r = await call('POST', `/v1/crews/${id}/posts`, { body: post }); check('post needs the token', r.status === 401, r);
r = await call('POST', `/v1/crews/${id}/posts`, { body: post, token: b64u(32) }); check('wrong token refused', r.status === 401, r);
r = await call('POST', `/v1/crews/${id}/posts`, { body: post, token }); check('post', r.status === 201 && r.j.id && r.cors === '*', r);
const pid = r.j.id, t1 = r.j.ts;
r = await call('GET', `/v1/crews/${id}/posts?since=0`, { token }); check('read', r.status === 200 && r.j.posts.length === 1 && r.j.posts[0].ct === post.ct && !('del' in r.j.posts[0]), r);
r = await call('GET', `/v1/crews/${id}/posts?since=${t1}`, { token }); check('read since: nothing new', r.status === 200 && r.j.posts.length === 0, r);
r = await call('GET', `/v1/crews/${id}/posts?since=0`); check('read needs the token', r.status === 401, r);
r = await call('GET', `/v1/crews/${b64u(16).slice(0, 22)}/posts?since=0`, { token }); check('unknown crew: not allowed', r.status === 401, r);
r = await call('POST', `/v1/crews/${id}/posts`, { body: { ...post, ct: 'x'.repeat(9000) }, token }); check('too big refused', r.status === 400 || r.status === 413, r);
r = await call('POST', `/v1/crews/${id}/posts`, { body: { ...post, ct: 'not base64!' }, token }); check('junk refused', r.status === 400, r);

r = await call('DELETE', `/v1/crews/${id}/posts/${pid}`, { token, del: 'wrong' }); check('delete needs the post’s own token', r.status === 403, r);
r = await call('DELETE', `/v1/crews/${id}/posts/${pid}`, { token, del: 'del-1' }); check('delete', r.status === 200, r);
r = await call('GET', `/v1/crews/${id}/posts?since=0`, { token }); check('deleted is gone', r.j.posts.length === 0, r);

let limited = null;   // 120 posts an hour per crew
for (let i = 0; i < 125; i++) { clock += 1000; const x = await call('POST', `/v1/crews/${id}/posts`, { body: { ct: b64u(40), iv: b64u(12) }, token }); if (x.status === 429) { limited = i; break; } }
check('hourly limit (119 more: the one posted and deleted above counts too, Dec 24)', limited === 119, limited);

clock += 31 * 864e5;   // a month later: old posts expire with the next post
r = await call('POST', `/v1/crews/${id}/posts`, { body: { ct: b64u(40), iv: b64u(12) }, token });
const left = [...env.CREW.objs.get(id).st.m.keys()].filter(k => k.startsWith('p:')).length;
check('30-day expiry', r.status === 201 && left === 1, { status: r.status, left });
r = await call('GET', `/v1/crews/${id}/posts?since=0`, { token }); check('read after expiry', r.j.posts.length === 1, r.j.posts.length);
// v0.18.4: a group that goes quiet loses its posts after 30 days too, by its daily alarm, with no new post
{ const o = env.CREW.objs.get(id), al = o.st.alarm; check('sweep is scheduled', al != null, al);
  clock += 31 * 864e5; await env.CREW.get(id).alarm();
  const n = [...o.st.m.keys()].filter(k => k.startsWith('p:')).length, m2 = o.st.m.get('meta');
  check('quiet group swept after 30 days', n === 0 && m2.n === 0 && o.st.m.has('meta'), { n, meta: m2 });
  check('the sweep keeps going while the group is there (Dec 15: an idle group is deleted after 180 days)', o.st.alarm != null && o.st.alarm > clock, o.st.alarm);
  r = await call('POST', `/v1/crews/${id}/posts`, { body: { ct: b64u(40), iv: b64u(12) }, token }); check('posting after a sweep', r.status === 201, r); }
const meta = env.CREW.objs.get(id).st.m.get('meta');
check('server keeps no key or text', meta && Object.keys(meta).sort().join() === 'auth,created,last,n,seen' && meta.n === 1, meta);

// ---- v2: members, a leader who can remove people, the invite replaced on removal; old groups until someone takes the lead ----
clock += 1000;
const box = () => ({ ct: b64u(40), iv: b64u(12) });
const id2 = b64u(16).slice(0, 22), inv1 = b64u(32), m1 = b64u(32), m2 = b64u(32), m3 = b64u(32);
r = await call('POST', '/v1/crews', { body: { id: id2, auth: await sha(inv1), mtok: await sha(m1), name: box() } });
const mid1 = r.j && r.j.mid; check('v2: make a group, the maker leads', r.status === 201 && /^[\w-]{16}$/.test(mid1 || ''), r);
r = await call('POST', '/v1/crews', { body: { id: id2, auth: await sha(inv1), mtok: await sha(m1), name: box() } }); check('v2: make again (a retry) returns the same member', r.status === 200 && r.j.mid === mid1, r);
r = await call('GET', `/v1/crews/${id2}/posts?since=0`, { token: inv1 }); check('v2: the invite alone can’t read', r.status === 401, r);
r = await call('GET', `/v1/crews/${id2}/posts?since=0`, { token: m1 }); check('v2: the maker reads, and leads', r.status === 200 && r.j.lead === mid1 && r.j.me === mid1, r);
r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(m2), name: box() }, token: b64u(32) }); check('v2: join needs the invite', r.status === 401, r);
clock += 1000; r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(m2), name: box() }, token: inv1 }); const mid2 = r.j && r.j.mid;
check('v2: join with the invite', r.status === 201 && mid2 && mid2 !== mid1 && r.j.lead === false, r);
r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(m2), name: box() }, token: inv1 }); check('v2: join again (a retry): same member', r.status === 200 && r.j.mid === mid2, r);
r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: 'x', name: box() }, token: inv1 }); check('v2: bad join refused', r.status === 400, r);
r = await call('GET', `/v1/crews/${id2}/members`, { token: m2 });
check('v2: members list (names scrambled), oldest first', r.status === 200 && r.j.members.length === 2 && r.j.members[0].mid === mid1 && r.j.lead === mid1 && r.j.me === mid2 && r.j.members[0].name.ct, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid1}/remove`, { body: { auth: await sha(b64u(32)), inv: box() }, token: m2 }); check('v2: only the leader removes', r.status === 403, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid1}/lead`, { token: m2, body: {} }); check('v2: only the leader hands over the lead', r.status === 403, r);
r = await call('POST', `/v1/crews/${id2}/posts`, { body: { ct: b64u(60), iv: b64u(12), del: await sha('d2') }, token: m2 }); const p2 = r.j && r.j.id;
check('v2: a member posts', r.status === 201, r);
r = await call('POST', `/v1/crews/${id2}/posts`, { body: { ct: b64u(60), iv: b64u(12), del: await sha('d1') }, token: m1 }); const p1 = r.j && r.j.id;
r = await call('DELETE', `/v1/crews/${id2}/posts/${p1}`, { token: m2 }); check('v2: a member can’t delete someone else’s post', r.status === 403, r);
r = await call('DELETE', `/v1/crews/${id2}/posts/${p2}`, { token: m1 }); check('v2: the leader deletes any post', r.status === 200, r);
clock += 1000; r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(m3), name: box() }, token: inv1 }); const mid3 = r.j && r.j.mid;
r = await call('POST', `/v1/crews/${id2}/members/${mid3}/remove`, { body: {}, token: m1 }); check('v2: removing needs a new invite', r.status === 400, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid3}/remove`, { body: { auth: await sha(inv1), inv: box() }, token: m1 }); check('v2: the same invite won’t do', r.status === 400, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid1}/remove`, { body: { auth: await sha(b64u(32)), inv: box() }, token: m1 }); check('v2: the leader can’t remove themself', r.status === 404, r);
const inv2 = b64u(32), invBox = box();
r = await call('POST', `/v1/crews/${id2}/members/${mid3}/remove`, { body: { auth: await sha(inv2), inv: invBox }, token: m1 }); check('v2: the leader removes a member', r.status === 200, r);
r = await call('GET', `/v1/crews/${id2}/posts?since=0`, { token: m3 }); check('v2: the removed phone can’t read', r.status === 401, r);
r = await call('POST', `/v1/crews/${id2}/posts`, { body: { ct: b64u(60), iv: b64u(12) }, token: m3 }); check('v2: or post', r.status === 401, r);
r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(b64u(32)), name: box() }, token: inv1 }); check('v2: the old link no longer joins', r.status === 401, r);
r = await call('GET', `/v1/crews/${id2}/posts?since=0`, { token: m2 }); check('v2: members get the new invite (scrambled)', r.status === 200 && r.j.inv && r.j.inv.ct === invBox.ct, r);
const m4 = b64u(32); clock += 1000; r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(m4), name: box() }, token: inv2 }); const mid4 = r.j && r.j.mid;
check('v2: the new link joins', r.status === 201, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid2}/lead`, { token: m1, body: {} }); check('v2: the leader hands over the lead', r.status === 200 && r.j.lead === mid2, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid4}/remove`, { body: { auth: await sha(b64u(32)), inv: box() }, token: m1 }); check('v2: the old leader can’t remove any more', r.status === 403, r);
r = await call('DELETE', `/v1/crews/${id2}/members/me`, { token: m2 }); check('v2: the leader leaves; the longest-standing member takes over', r.status === 200 && r.j.lead === mid1, r);
r = await call('GET', `/v1/crews/${id2}/posts?since=0`, { token: m2 }); check('v2: gone after leaving', r.status === 401, r);
r = await call('POST', `/v1/crews/${id2}/claim`, { token: m4, body: {} }); check('v2: no claiming a group that has a leader', r.status === 409, r);
r = await call('GET', `/v1/crews/${id2}/members`, { token: m4 }); check('v2: leader not away', r.j.leadAway === false, r.j);
clock += 13 * 864e5; r = await call('POST', `/v1/crews/${id2}/claim`, { token: m4, body: {} }); check('v2: 13 days without the leader: still theirs', r.status === 409, r);
clock += 2 * 864e5; r = await call('GET', `/v1/crews/${id2}/members`, { token: m4 }); check('v2: 15 days: the leader shows as away', r.j.leadAway === true, r.j);
r = await call('POST', `/v1/crews/${id2}/claim`, { token: m4, body: {} }); check('v2: a member takes over from a leader who is gone', r.status === 200 && r.j.lead === mid4, r);
r = await call('POST', `/v1/crews/${id2}/members/${mid4}/remove`, { body: { auth: await sha(b64u(32)), inv: box() }, token: m1 }); check('v2: the old leader is a plain member when they come back', r.status === 403, r);
// requests that overlap (posts and joins landing while the leader removes someone) must not undo each other
{
  const m6 = b64u(32); clock += 1000; r = await call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(m6), name: box() }, token: inv2 }); const mid6 = r.j.mid;
  const inv9 = b64u(32), auth9 = await sha(inv9), joiners = [b64u(32), b64u(32), b64u(32)];
  const before = env.CREW.objs.get(id2).st.m.get('meta');
  const all = await Promise.all([
    ...Array.from({ length: 12 }, () => call('POST', `/v1/crews/${id2}/posts`, { body: { ct: b64u(60), iv: b64u(12) }, token: m1 })),
    call('POST', `/v1/crews/${id2}/members/${mid6}/remove`, { body: { auth: auth9, inv: box() }, token: m4 }),
    ...await Promise.all(joiners.map(async j => call('POST', `/v1/crews/${id2}/join`, { body: { mtok: await sha(j), name: box() }, token: inv2 }))),
    ...Array.from({ length: 12 }, () => call('POST', `/v1/crews/${id2}/posts`, { body: { ct: b64u(60), iv: b64u(12) }, token: m4 })),
  ]);
  const st = env.CREW.objs.get(id2).st.m, meta = st.get('meta'), members = [...st.keys()].filter(k => k.startsWith('m:')).length, posts = [...st.keys()].filter(k => k.startsWith('p:')).length;
  const posted = all.filter(x => x.status === 201 && x.j.id).length;
  check('overlapping requests: the new invite sticks', meta.auth === auth9, { auth: meta.auth === before.auth ? 'old' : 'other' });
  check('overlapping requests: member count is right', meta.mn === members, { mn: meta.mn, members });
  check('overlapping requests: post count is right', meta.n === posts && posts >= posted, { n: meta.n, posts, posted });
}
const dump2 = JSON.stringify([...env.CREW.objs.get(id2).st.m.entries()]);
check('v2: the server keeps no token, key or name it could use', ![m1, m2, m3, m4, inv1, inv2].some(x => dump2.includes(x)), '');
// an old group (made before members): its invite reads until someone takes the lead
const id3 = b64u(16).slice(0, 22), inv3 = b64u(32), m5 = b64u(32);
r = await call('POST', '/v1/crews', { body: { id: id3, auth: await sha(inv3) } }); check('old kind: make', r.status === 201 && !r.j.mid, r);
r = await call('GET', `/v1/crews/${id3}/posts?since=0`, { token: inv3 }); check('old kind: the invite reads', r.status === 200 && r.j.lead === null, r);
r = await call('POST', `/v1/crews/${id3}/join`, { body: { mtok: await sha(m5), name: box() }, token: inv3 }); const mid5 = r.j && r.j.mid; check('old kind: a phone joins', r.status === 201, r);
r = await call('POST', `/v1/crews/${id3}/claim`, { token: inv3, body: {} }); check('old kind: the invite alone can’t take the lead', r.status === 401, r);
r = await call('POST', `/v1/crews/${id3}/claim`, { token: m5, body: {} }); check('old kind: a member takes the lead', r.status === 200 && r.j.lead === mid5, r);
r = await call('GET', `/v1/crews/${id3}/posts?since=0`, { token: inv3 }); check('old kind: once led, the invite alone can’t read', r.status === 401, r);
// a member changes the name the group sees
{ const nb = box(), before = (await call('GET', `/v1/crews/${id3}/members`, { token: m5 })).j;
  r = await call('POST', `/v1/crews/${id3}/members/me/name`, { body: { name: nb }, token: m5 }); check('rename: a member changes their own name', r.status === 200 && r.j.ok, r);
  r = await call('GET', `/v1/crews/${id3}/members`, { token: m5 });
  check('rename: the group sees the new name, and knows the list changed', r.j.members.length === 1 && r.j.members[0].name.ct === nb.ct && r.j.rev === before.rev + 1 && r.j.lead === mid5, r);
  r = await call('POST', `/v1/crews/${id3}/members/me/name`, { body: { name: nb }, token: inv3 }); check('rename: the invite alone can’t', r.status === 401, r);
  r = await call('POST', `/v1/crews/${id3}/members/me/name`, { body: { name: { ct: 'x'.repeat(500), iv: 'y' } }, token: m5 }); check('rename: a name too long to be a name is refused', r.status === 400, r);
  r = await call('POST', `/v1/crews/${id3}/members/me/name`, { body: { name: 'Kyle' }, token: m5 }); check('rename: a readable name is refused (only scrambled ones)', r.status === 400, r); }

// v3: live location. Members only; scrambled positions kept in memory (never in storage), the newest per member, for 20 minutes
{ const id4 = b64u(16).slice(0, 22), inv4 = b64u(32), ma = b64u(32), mb = b64u(32), mc = b64u(32);
  r = await call('POST', '/v1/crews', { body: { id: id4, auth: await sha(inv4), mtok: await sha(ma), name: box() } }); const midA = r.j.mid;
  r = await call('POST', `/v1/crews/${id4}/join`, { body: { mtok: await sha(mb), name: box() }, token: inv4 }); const midB = r.j.mid;
  r = await call('POST', `/v1/crews/${id4}/join`, { body: { mtok: await sha(mc), name: box() }, token: inv4 }); const midC = r.j.mid;
  r = await call('GET', '/v1/health'); check('live: health says v3 or later', r.j.v >= 3, r);
  r = await call('GET', `/v1/crews/${id4}/live`, { token: mb }); check('live: nobody sharing yet', r.status === 200 && r.j.live.length === 0, r);
  const pa = box(); clock += 1000;
  r = await call('POST', `/v1/crews/${id4}/live`, { body: pa, token: ma }); check('live: a member shares a scrambled position', r.status === 200 && r.j.ok, r);
  r = await call('POST', `/v1/crews/${id4}/live`, { body: box(), token: inv4 }); check('live: the invite alone can’t share', r.status === 401, r);
  r = await call('GET', `/v1/crews/${id4}/live`, { token: inv4 }); check('live: the invite alone can’t see', r.status === 401, r);
  r = await call('GET', `/v1/crews/${id4}/live`, { token: b64u(32) }); check('live: a stranger can’t see', r.status === 401, r);
  r = await call('POST', `/v1/crews/${id4}/live`, { body: { la: 32.7, lo: -117.2 }, token: mb }); check('live: a readable position is refused', r.status === 400, r);
  r = await call('POST', `/v1/crews/${id4}/live`, { body: { ct: 'x'.repeat(500), iv: 'y' }, token: mb }); check('live: too big is refused', r.status === 400, r);
  r = await call('GET', `/v1/crews/${id4}/live`, { token: mb }); check('live: a member sees it, as sent', r.status === 200 && r.j.live.length === 1 && r.j.live[0].mid === midA && r.j.live[0].ct === pa.ct && r.j.live[0].iv === pa.iv, r);
  r = await call('GET', `/v1/crews/${id4}/posts?since=0`, { token: mc }); check('live: the posts check says how many share', r.status === 200 && r.j.live === 1, r);
  clock += 3000; r = await call('POST', `/v1/crews/${id4}/live`, { body: box(), token: ma }); check('live: at most one every 10 s', r.status === 429, r);
  const pa2 = box(); clock += 8000; r = await call('POST', `/v1/crews/${id4}/live`, { body: pa2, token: ma }); check('live: the next one replaces it', r.status === 200, r);
  r = await call('POST', `/v1/crews/${id4}/live`, { body: box(), token: mb }); clock += 1000;
  r = await call('GET', `/v1/crews/${id4}/live`, { token: mc }); check('live: one per member, the newest', r.j.live.length === 2 && r.j.live.find(x => x.mid === midA).ct === pa2.ct && r.j.live.some(x => x.mid === midB), r);
  check('live: never written to storage', !JSON.stringify([...env.CREW.objs.get(id4).st.m.entries()]).includes(pa2.ct) && ![...env.CREW.objs.get(id4).st.m.keys()].some(k => /live/.test(k)), '');
  r = await call('POST', `/v1/crews/${id4}/live`, { body: { stop: true }, token: mb }); check('live: stop drops it at once', r.status === 200 && (await call('GET', `/v1/crews/${id4}/live`, { token: mc })).j.live.length === 1, r);
  r = await call('POST', `/v1/crews/${id4}/live`, { body: box(), token: mc }); clock += 1000;
  r = await call('POST', `/v1/crews/${id4}/members/${midC}/remove`, { body: { auth: await sha(b64u(32)), inv: box() }, token: ma }); check('live: removed by the leader', r.status === 200, r);
  r = await call('GET', `/v1/crews/${id4}/live`, { token: ma }); check('live: a removed member’s position goes with them', r.j.live.length === 1 && r.j.live[0].mid === midA, r);
  r = await call('GET', `/v1/crews/${id4}/live`, { token: mc }); check('live: and they can’t see the group’s', r.status === 401, r);
  clock += 21 * 60000;
  r = await call('GET', `/v1/crews/${id4}/live`, { token: mb }); check('live: forgotten 20 minutes after it was sent', r.j.live.length === 0, r);
  r = await call('GET', `/v1/crews/${id4}/posts?since=0`, { token: mb }); check('live: and the count says none', r.j.live === 0, r);
  r = await call('POST', `/v1/crews/${id4}/live`, { body: box(), token: mb }); clock += 1000;
  r = await call('DELETE', `/v1/crews/${id4}/members/me`, { token: mb }); r = await call('GET', `/v1/crews/${id4}/live`, { token: ma }); check('live: leaving drops it', r.j.live.length === 0, r); }

// ---- v4 (app v0.23): chat (members only, scrambled, apart from the posts, 14 days) and notifications (Web Push) ----
{
  const subtle = crypto.subtle, te = new TextEncoder(), td = new TextDecoder();
  const cat = (...as) => { const o = new Uint8Array(as.reduce((n, a) => n + a.length, 0)); let i = 0; for (const a of as) { o.set(a, i); i += a.length; } return o; };
  const unb = s => new Uint8Array(Buffer.from(s, 'base64url')), enc = a => Buffer.from(a).toString('base64url');
  const hk = async (salt, ikm, info, n) => new Uint8Array(await subtle.deriveBits({ name: 'HKDF', hash: 'SHA-256', salt, info }, await subtle.importKey('raw', ikm, 'HKDF', false, ['deriveBits']), n * 8));
  // the receiving phone's side of RFC 8291, written here from the standard: open a push with the phone's own private key
  async function openPush(body, priv, pub, auth) {
    const salt = body.slice(0, 16), idlen = body[20], asPub = body.slice(21, 21 + idlen), ct = body.slice(21 + idlen);
    const ecdh = new Uint8Array(await subtle.deriveBits({ name: 'ECDH', public: await subtle.importKey('raw', asPub, { name: 'ECDH', namedCurve: 'P-256' }, false, []) }, priv, 256));
    const ikm = await hk(auth, ecdh, cat(te.encode('WebPush: info\0'), pub, asPub), 32);
    const cek = await hk(salt, ikm, te.encode('Content-Encoding: aes128gcm\0'), 16), nonce = await hk(salt, ikm, te.encode('Content-Encoding: nonce\0'), 12);
    const pt = new Uint8Array(await subtle.decrypt({ name: 'AES-GCM', iv: nonce }, await subtle.importKey('raw', cek, 'AES-GCM', false, ['decrypt']), ct));
    let i = pt.length - 1; while (i >= 0 && pt[i] === 0) i--; if (pt[i] !== 2) throw new Error('bad padding'); return { rs: new DataView(body.buffer, body.byteOffset + 16, 4).getUint32(0), pt: pt.slice(0, i) };
  }
  const ecJwk = (d, pubRaw) => ({ kty: 'EC', crv: 'P-256', ...(d ? { d } : {}), x: enc(pubRaw.slice(1, 33)), y: enc(pubRaw.slice(33)) });
  // RFC 8291's own worked example (section 5, appendix A): the server's encryption has to give exactly the standard's bytes
  { const asPub = unb('BP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8');
    const uaPub = unb('BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4'), auth = 'BTBZMqHH6r4Tts7J_aSIgg';
    const as = { privateKey: await subtle.importKey('jwk', ecJwk('yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw', asPub), { name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']),
      publicKey: await subtle.importKey('raw', asPub, { name: 'ECDH', namedCurve: 'P-256' }, true, []) };
    const got = await encryptPush({ p: enc(uaPub), a: auth }, unb('V2hlbiBJIGdyb3cgdXAsIEkgd2FudCB0byBiZSBhIHdhdGVybWVsb24'), { salt: unb('DGv6ra1nlYgDCS1FRnbzlw'), as });
    const want = cat(unb('DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A8'), unb('8pfeW0KbunFT06SuDKoJH9Ql87S1QUrdirN6GcG7sFz1y1sqLgVi1VhjVkHsUoEsbI_0LpXMuGvnzQ'));
    check('push: encryption gives RFC 8291’s worked example, byte for byte', Buffer.compare(Buffer.from(got), Buffer.from(want)) === 0, enc(got));
    const uaPriv = await subtle.importKey('jwk', ecJwk('q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94', uaPub), { name: 'ECDH', namedCurve: 'P-256' }, false, ['deriveBits']);
    const o = await openPush(want, uaPriv, uaPub, unb(auth));
    check('push: the test’s phone side opens the RFC’s example', td.decode(o.pt) === 'When I grow up, I want to be a watermelon' && o.rs === 4096, td.decode(o.pt)); }
  // where a push address may point
  check('push: addresses only at the push services', okEndpoint('https://fcm.googleapis.com/fcm/send/abc') && okEndpoint('https://web.push.apple.com/QX') && okEndpoint('https://updates.push.services.mozilla.com/wpush/v2/x')
    && okEndpoint('https://wns2-par02p.notify.windows.com/w/?token=x') && !okEndpoint('http://fcm.googleapis.com/x') && !okEndpoint('https://evil.example/x') && !okEndpoint('https://169.254.169.254/latest')
    && !okEndpoint('https://fcm.googleapis.com:8443/x') && !okEndpoint('https://fcm.googleapis.com.evil.example/x') && !okEndpoint('https://u:p@fcm.googleapis.com/x') && !okEndpoint('http://127.0.0.1:9/x')
    && okEndpoint('http://127.0.0.1:9/x', { PUSH_DEV_HOSTS: '127.0.0.1:9' }) && !okEndpoint('x'.repeat(2000)), '');

  // the stand-in push services: every push the server sends lands here
  let sent = [], answer = () => 201; const realFetch = globalThis.fetch;
  globalThis.fetch = async (u, init = {}) => { sent.push({ url: String(u), h: Object.fromEntries(new Headers(init.headers)), body: new Uint8Array(init.body), redirect: init.redirect, signal: !!init.signal }); return new Response(null, { status: answer(String(u)) }); };
  async function newPhone(host = 'fcm.googleapis.com') {
    const kp = await subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']), pub = new Uint8Array(await subtle.exportKey('raw', kp.publicKey)), auth = crypto.getRandomValues(new Uint8Array(16));
    return { kp, pub, auth, sub: { endpoint: `https://${host}/${host.includes('apple') ? '3/device' : 'fcm/send'}/${b64u(12)}`, p: enc(pub), a: enc(auth) } };
  }
  const opened = async (s, ph) => JSON.parse(td.decode((await openPush(s.body, ph.kp.privateKey, ph.pub, ph.auth)).pt));
  const st = gid => env.CREW.objs.get(gid).st;
  const keysOf = (gid, pre) => [...st(gid).m.keys()].filter(k => k.startsWith(pre));

  r = await call('GET', '/v1/health'); check('v4: health says v4 or later', r.j.v >= 4, r);
  r = await call('GET', '/v1/push/key'); const vkey = r.j && r.j.key;
  check('push: the server has a public key for phones to subscribe with', r.status === 200 && r.cors === '*' && /^B[\w-]{86}$/.test(vkey || ''), r);
  r = await call('GET', '/v1/push/key'); check('push: the same key every time', r.j.key === vkey, r);
  r = await call('POST', '/v1/push/key', { body: {} }); check('push: only GET', r.status === 404, r);
  check('push: the private half stays in the Keys object', !!env.KEYS.objs.get('vapid').st.m.get('vapid').jwk.d, '');
  r = await env.KEYS.get('vapid').fetch(new Request('https://keys/private')); check('push: and it never hands it out (signs tokens instead)', r.status === 404, r.status);

  const id5 = b64u(16).slice(0, 22), inv5 = b64u(32), ma = b64u(32), mb = b64u(32), mc = b64u(32); clock += 1000;
  r = await call('POST', '/v1/crews', { body: { id: id5, auth: await sha(inv5), mtok: await sha(ma), name: box() } }); const midA = r.j.mid;
  r = await call('POST', `/v1/crews/${id5}/join`, { body: { mtok: await sha(mb), name: box() }, token: inv5 }); const midB = r.j.mid;
  r = await call('POST', `/v1/crews/${id5}/join`, { body: { mtok: await sha(mc), name: box() }, token: inv5 }); const midC = r.j.mid;
  // chat
  const c1 = { ct: b64u(90), iv: b64u(12), del: await sha('cd1') }; clock += 1000;
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: c1, token: ma }); const cid1 = r.j && r.j.id, ct1 = r.j && r.j.ts;
  check('chat: a member sends a scrambled message', r.status === 201 && cid1 && r.cors === '*', r);
  r = await call('GET', `/v1/crews/${id5}/chat?since=0`, { token: mb }); check('chat: another member reads it as sent', r.status === 200 && r.j.chat.length === 1 && r.j.chat[0].ct === c1.ct && r.j.chat[0].iv === c1.iv && !('del' in r.j.chat[0]), r);
  r = await call('GET', `/v1/crews/${id5}/chat?since=${ct1}`, { token: mb }); check('chat: read since: nothing new', r.j.chat.length === 0, r);
  r = await call('GET', `/v1/crews/${id5}/chat?since=0`, { token: inv5 }); check('chat: the invite alone can’t read', r.status === 401, r);
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: inv5 }); check('chat: or send', r.status === 401, r);
  r = await call('GET', `/v1/crews/${id5}/chat?since=0`, { token: b64u(32) }); check('chat: a stranger can’t read', r.status === 401, r);
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: { ct: b64u(2300), iv: b64u(12) }, token: ma }); check('chat: too big refused', r.status === 400, r);
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: { ct: 'not base64!', iv: b64u(12) }, token: ma }); check('chat: junk refused', r.status === 400, r);
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: { text: 'hi' }, token: ma }); check('chat: readable text refused', r.status === 400, r);
  r = await call('GET', `/v1/crews/${id5}/posts?since=0`, { token: mc }); check('chat: the posts check says when the newest came', r.j.cl === ct1 && r.j.posts.length === 0, r);
  check('chat: kept apart from the posts', keysOf(id5, 'c:').length === 1 && keysOf(id5, 'p:').length === 0 && st(id5).m.get('meta').n === 0, '');
  r = await call('DELETE', `/v1/crews/${id5}/chat/${cid1}`, { token: mb }); check('chat: a member can’t delete someone else’s message', r.status === 403, r);
  clock += 1000; r = await call('POST', `/v1/crews/${id5}/chat`, { body: { ct: b64u(60), iv: b64u(12), del: await sha('cdb') }, token: mb }); const cidB = r.j.id;
  r = await call('DELETE', `/v1/crews/${id5}/chat/${cidB}`, { token: mb, del: 'wrong' }); check('chat: delete needs the message’s own token', r.status === 403, r);
  r = await call('DELETE', `/v1/crews/${id5}/chat/${cidB}`, { token: mb, del: 'cdb' }); check('chat: the sender deletes it', r.status === 200, r);
  clock += 1000; r = await call('POST', `/v1/crews/${id5}/chat`, { body: { ct: b64u(60), iv: b64u(12), del: await sha('cdc') }, token: mc }); const cidC = r.j.id;
  r = await call('DELETE', `/v1/crews/${id5}/chat/${cidC}`, { token: ma }); check('chat: the leader deletes anyone’s message', r.status === 200, r);
  r = await call('DELETE', `/v1/crews/${id5}/chat/${cid1}`, { token: ma, del: 'cd1' }); check('chat: and their own, with its token', r.status === 200, r);
  r = await call('GET', `/v1/crews/${id5}/chat?since=0`, { token: mb }); check('chat: deleted is gone', r.j.chat.length === 0 && st(id5).m.get('meta').cn === 0, r);
  check('push: nothing queued while nobody has notifications on', keysOf(id5, 'q:').length === 0 && sent.length === 0, keysOf(id5, 'q:'));

  // notifications: B on Android (Google's push service), C on an iPhone (Apple's)
  const B = await newPhone(), C = await newPhone('web.push.apple.com'), A = await newPhone();
  r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub: B.sub }, token: mb }); check('push: a phone turns notifications on for a group', r.status === 200 && keysOf(id5, 'w:' + midB).length === 1 && st(id5).m.get(keysOf(id5, 'w:' + midB)[0]).e === B.sub.endpoint && keysOf(id5, 'w:' + midB)[0] === `w:${midB}:${r.j.h}`, r);
  r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub: C.sub }, token: mc });
  for (const [why, sub] of [['plain http', { ...B.sub, endpoint: 'http://fcm.googleapis.com/fcm/send/x' }], ['any other host', { ...B.sub, endpoint: 'https://example.com/push' }],
    ['a key the wrong size', { ...B.sub, p: b64u(40) }], ['no auth secret', { ...B.sub, a: '' }]]) {
    r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub }, token: mb }); check(`push: refused: ${why}`, r.status === 400, r); }
  r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub: B.sub }, token: inv5 }); check('push: the invite alone can’t subscribe', r.status === 401, r);
  const c2 = { ct: b64u(120), iv: b64u(12) }; clock += 1000;
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: c2, token: ma }); const cid2 = r.j.id, ct2 = r.j.ts;
  check('push: a message waits for the alarm, which is set to go now', keysOf(id5, 'q:').length === 1 && st(id5).alarm <= clock && sent.length === 0, { q: keysOf(id5, 'q:'), alarm: st(id5).alarm, clock });
  await env.CREW.get(id5).alarm();
  check('push: one to each other phone with notifications on', sent.length === 2 && sent.some(s => s.url === B.sub.endpoint) && sent.some(s => s.url === C.sub.endpoint), sent.map(s => s.url));
  const topics = [];
  for (const [who, ph] of [['Android', B], ['iPhone', C]]) {
    const s = sent.find(x => x.url === ph.sub.endpoint); if (!s) continue;
    const m = /^vapid t=([\w-]+)\.([\w-]+)\.([\w-]+), k=([\w-]+)$/.exec(s.h.authorization || '');
    const jh = m && JSON.parse(td.decode(unb(m[1]))), jp = m && JSON.parse(td.decode(unb(m[2])));
    const ok = m && await subtle.verify({ name: 'ECDSA', hash: 'SHA-256' }, await subtle.importKey('raw', unb(vkey), { name: 'ECDSA', namedCurve: 'P-256' }, false, ['verify']), unb(m[3]), te.encode(`${m[1]}.${m[2]}`));
    check(`push (${who}): signed with the server’s key for that push service`, ok && m[4] === vkey && jh.alg === 'ES256' && jp.aud === new URL(ph.sub.endpoint).origin && jp.exp * 1000 > clock && jp.exp * 1000 <= clock + 24 * 3600e3 && /^https:\/\//.test(jp.sub), { h: s.h.authorization && s.h.authorization.slice(0, 40), jh, jp });
    check(`push (${who}): encrypted for that phone, kept 12 hours, sent high, one topic per group's chat`, s.h['content-encoding'] === 'aes128gcm' && s.h.ttl === '43200' && s.h.urgency === 'high' && s.h['content-type'] === 'application/octet-stream' && /^[A-Za-z0-9_-]{1,32}$/.test(s.h.topic || ''), s.h);
    // Kyle, Dec 14 (privacy audit): the topic never shows the push service the group's number, and differs per phone, so it can't tell which phones share a group
    check(`push (${who}): the topic hides the group`, s.h.topic && !s.h.topic.includes(id5) && !s.h.topic.includes(id5.slice(0, 8)), s.h.topic); topics.push(s.h.topic);
    check(`push (${who}): padded to one of the fixed sizes`, [614, 1126, 2150, 3174, 4092].includes(s.body.length), s.body.length);
    const o = await opened(s, ph);
    check(`push (${who}): opens to the group’s scrambled message, nothing readable`, o.v === 1 && o.g === id5 && o.k === 'chat' && o.id === cid2 && o.ts === ct2 && o.ct === c2.ct && o.iv === c2.iv && o.m === midA && Object.keys(o).sort().join() === 'ct,g,id,iv,k,m,ts,v', o);
  }
  check('push: two phones in one group get different topics', topics.length === 2 && topics[0] !== topics[1], topics);
  check('push: nothing left waiting, and the daily sweep is next', keysOf(id5, 'q:').length === 0 && st(id5).alarm > clock + 23 * 3600e3, { alarm: st(id5).alarm - clock });
  r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub: A.sub }, token: ma }); sent = []; clock += 1000;
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma }); await env.CREW.get(id5).alarm();
  check('push: never to the sender’s own phone', sent.length === 2 && !sent.some(s => s.url === A.sub.endpoint), sent.map(s => s.url));
  // hot bites buzz; spots and plain posts don't
  sent = []; const bite = { ct: b64u(150), iv: b64u(12), notify: true }; clock += 1000;
  r = await call('POST', `/v1/crews/${id5}/posts`, { body: bite, token: mb }); const pid5 = r.j.id; await env.CREW.get(id5).alarm();
  const sb = sent.find(s => s.url === A.sub.endpoint), ob = sb && await opened(sb, A);
  check('push: a hot bite buzzes the others, kept 6 hours', r.status === 201 && sent.length === 2 && !sent.some(s => s.url === B.sub.endpoint) && ob && ob.k === 'bite' && ob.id === pid5 && ob.ct === bite.ct && sb.h.ttl === '21600', { n: sent.length, ob });
  sent = []; clock += 1000; r = await call('POST', `/v1/crews/${id5}/posts`, { body: box(), token: mb }); await env.CREW.get(id5).alarm();
  check('push: a post not marked as a hot bite doesn’t', r.status === 201 && sent.length === 0 && keysOf(id5, 'q:').length === 0, sent.length);
  // the push service says a phone's address is gone: it's dropped; a phone turns them off; leaving and removal drop it too
  sent = []; answer = u => (u === C.sub.endpoint ? 410 : 201); clock += 1000;
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma }); await env.CREW.get(id5).alarm();
  check('push: an address the push service says is gone is dropped', !keysOf(id5, 'w:' + midC).length && keysOf(id5, 'w:' + midB).length === 1, keysOf(id5, 'w:'));
  answer = () => 201; sent = []; clock += 1000;
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma }); await env.CREW.get(id5).alarm(); check('push: and gets nothing more', sent.length === 1 && sent[0].url === B.sub.endpoint, sent.map(s => s.url));
  r = await call('DELETE', `/v1/crews/${id5}/push`, { token: mb }); check('push: a phone turns them off for the group', r.status === 200 && !keysOf(id5, 'w:' + midB).length, r);
  sent = []; clock += 1000; r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: mc }); await env.CREW.get(id5).alarm();
  check('push: off means off', !sent.some(s => s.url === B.sub.endpoint) && sent.length === 1 && sent[0].url === A.sub.endpoint, sent.map(s => s.url));
  r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub: B.sub }, token: mb }); r = await call('POST', `/v1/crews/${id5}/push`, { body: { sub: C.sub }, token: mc });
  const inv5b = b64u(32);   // removal replaces the invite
  r = await call('POST', `/v1/crews/${id5}/members/${midB}/remove`, { body: { auth: await sha(inv5b), inv: box() }, token: ma }); check('push: removal drops the phone’s address', r.status === 200 && !keysOf(id5, 'w:' + midB).length, keysOf(id5, 'w:'));
  r = await call('DELETE', `/v1/crews/${id5}/members/me`, { token: mc }); check('push: so does leaving', r.status === 200 && !keysOf(id5, 'w:' + midC).length, keysOf(id5, 'w:'));
  // a message still waiting hours later (the alarm couldn't run) is no longer news: dropped, not sent
  const ma6 = b64u(32); r = await call('POST', `/v1/crews/${id5}/join`, { body: { mtok: await sha(ma6), name: box() }, token: inv5b }); check('push: a new member joins with the new invite', r.status === 201, r);
  sent = []; clock += 1000; r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma6 }); const queued = keysOf(id5, 'q:').length; clock += 7 * 3600e3; await env.CREW.get(id5).alarm();
  check('push: a message stuck for hours is dropped, not sent late', r.status === 201 && queued === 1 && sent.length === 0 && keysOf(id5, 'q:').length === 0, { st: r.status, queued, sent: sent.length });
  // a big group: 6 pushes a run (the free plan's 10 ms of CPU), the next run a second later, until all have gone
  { const id6 = b64u(16).slice(0, 22), inv6 = b64u(32), lead6 = b64u(32); clock += 1000;
    await call('POST', '/v1/crews', { body: { id: id6, auth: await sha(inv6), mtok: await sha(lead6), name: box() } });
    for (let i = 0; i < 30; i++) { const m = b64u(32); clock += 7 * 60000; await call('POST', `/v1/crews/${id6}/join`, { body: { mtok: await sha(m), name: box() }, token: inv6 }); await call('POST', `/v1/crews/${id6}/push`, { body: { sub: (await newPhone()).sub }, token: m }); }
    sent = []; clock += 1000; r = await call('POST', `/v1/crews/${id6}/chat`, { body: box(), token: lead6 });
    await env.CREW.get(id6).alarm(); const first = sent.length, again = st(id6).alarm; let runs = 1;
    while (keysOf(id6, 'q:').length && runs < 20) { clock += 1000; await env.CREW.get(id6).alarm(); runs++; }
    check('push: 6 a run, a second apart, until every phone has it', first === 6 && again != null && again <= clock && runs === 5 && sent.length === 30 && new Set(sent.map(s => s.url)).size === 30 && keysOf(id6, 'q:').length === 0, { first, runs, total: sent.length }); }
  // 14 days: the chat goes, the posts (30 days) stay
  clock += 1000; r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma }); const before = keysOf(id5, 'c:').length, posts = keysOf(id5, 'p:').length;
  clock += 15 * 864e5; await env.CREW.get(id5).alarm();
  check('chat: gone after 14 days, the posts kept', before > 0 && keysOf(id5, 'c:').length === 0 && keysOf(id5, 'cx:').length === 0 && st(id5).m.get('meta').cn === 0 && keysOf(id5, 'p:').length === posts && posts > 0, { before, after: keysOf(id5, 'c:').length, posts, cn: st(id5).m.get('meta').cn });
  r = await call('GET', `/v1/crews/${id5}/chat?since=0`, { token: ma }); check('chat: and not served', r.j.chat.length === 0, r);
  let lim = null; for (let i = 0; i < 35; i++) { clock += 1000; const x = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma }); if (x.status === 429) { lim = [i, x.j && x.j.you]; break; } }
  check('chat: 30 messages an hour per member', lim && lim[0] === 30 && lim[1] === true, lim);
  r = await call('POST', `/v1/crews/${id5}/chat`, { body: box(), token: ma6 }); check('chat: the others can still write', r.status === 201, r);
  check('push: the server keeps no message it could read', !JSON.stringify([...st(id5).m.entries()]).includes('"text"'), '');
  // ---- v5 (app v0.23.1): fixes from two independent reviews of v0.23 (Dec 10) ----
  const drain = async gid => { for (let i = 0; i < 12; i++) { await env.CREW.get(gid).alarm(); if (!keysOf(gid, 'q:').length) break; clock += 1000; } };
  { // the group's 120 an hour holds whoever writes: four members at their 30 each, then the leader, who has sent nothing, still has their first 5 (Dec 24), and waits after those
    const id7 = b64u(16).slice(0, 22), inv7 = b64u(32), L7 = b64u(32), m7 = [b64u(32), b64u(32), b64u(32), b64u(32)]; clock += 1000;
    await call('POST', '/v1/crews', { body: { id: id7, auth: await sha(inv7), mtok: await sha(L7), name: box() } });
    for (const m of m7) await call('POST', `/v1/crews/${id7}/join`, { body: { mtok: await sha(m), name: box() }, token: inv7 });
    let n = 0; for (const m of m7) for (let i = 0; i < 30; i++) { clock += 500; const x = await call('POST', `/v1/crews/${id7}/chat`, { body: box(), token: m }); if (x.status === 201) n++; }
    let few = 0; for (let i = 0; i < 6; i++) { clock += 100; r = await call('POST', `/v1/crews/${id7}/chat`, { body: box(), token: L7 }); if (r.status === 201) few++; }
    check('chat: 120 an hour per group, whoever writes (but the first 5 of each)', n === 120 && few === 5 && r.status === 429 && !(r.j && r.j.you), { n, st: r.status }); }
  { const id8 = b64u(16).slice(0, 22), inv8 = b64u(32), L8 = b64u(32), P = b64u(32), Q = b64u(32); clock += 1000;
    const midL8 = (await call('POST', '/v1/crews', { body: { id: id8, auth: await sha(inv8), mtok: await sha(L8), name: box() } })).j.mid;
    const midP = (await call('POST', `/v1/crews/${id8}/join`, { body: { mtok: await sha(P), name: box() }, token: inv8 })).j.mid;
    const midQ = (await call('POST', `/v1/crews/${id8}/join`, { body: { mtok: await sha(Q), name: box() }, token: inv8 })).j.mid;
    const P1 = await newPhone(), P2 = await newPhone('web.push.apple.com'), Q1 = await newPhone();
    clock += 1000; const h1 = (await call('POST', `/v1/crews/${id8}/push`, { body: { sub: P1.sub }, token: P })).j.h;
    clock += 1000; const h2 = (await call('POST', `/v1/crews/${id8}/push`, { body: { sub: P2.sub }, token: P })).j.h;   // the same member on a second device (a restored backup)
    clock += 1000; await call('POST', `/v1/crews/${id8}/push`, { body: { sub: Q1.sub }, token: Q });
    sent = []; answer = () => 201; clock += 1000; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    check('push: one member, two devices: both buzz', sent.length === 3 && [P1, P2, Q1].every(ph => sent.some(x => x.url === ph.sub.endpoint)), sent.map(x => x.url));
    check('push: a 10-second limit and no redirects on every push', sent.every(x => x.redirect === 'manual' && x.signal), sent.map(x => [x.redirect, x.signal]));
    r = await call('DELETE', `/v1/crews/${id8}/push?h=${h1}`, { token: P });
    sent = []; clock += 1000; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    check('push: turning off on one device leaves the other on', r.status === 200 && sent.length === 2 && sent.some(x => x.url === P2.sub.endpoint) && !sent.some(x => x.url === P1.sub.endpoint), sent.map(x => x.url));
    for (let i = 0; i < 3; i++) { clock += 1000; await call('POST', `/v1/crews/${id8}/push`, { body: { sub: (await newPhone()).sub }, token: P }); }
    check('push: 3 devices per member at most; the longest-unseen goes', keysOf(id8, 'w:' + midP).length === 3 && !keysOf(id8, `w:${midP}:${h2}`).length, keysOf(id8, 'w:' + midP));
    // a phone still on 0.23.0 kept one address per member: still reached, and moved over when it signs up again
    for (const k of keysOf(id8, 'w:' + midQ)) st(id8).m.delete(k); st(id8).m.set('w:' + midQ, { e: Q1.sub.endpoint, p: Q1.sub.p, a: Q1.sub.a, ts: clock });
    sent = []; clock += 1000; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    const gotOld = sent.some(x => x.url === Q1.sub.endpoint);
    await call('POST', `/v1/crews/${id8}/push`, { body: { sub: Q1.sub }, token: Q });
    check('push: a 0.23.0 phone’s address still works, and is moved over', gotOld && keysOf(id8, 'w:' + midQ).length === 1 && keysOf(id8, 'w:' + midQ)[0].startsWith(`w:${midQ}:`), keysOf(id8, 'w:' + midQ));
    // a deleted message: never pushed if it hadn't gone yet; listed with every check so phones drop it
    sent = []; clock += 1000; const cm = await call('POST', `/v1/crews/${id8}/chat`, { body: { ...box(), del: await sha('d8') }, token: Q });
    await call('DELETE', `/v1/crews/${id8}/chat/${cm.j.id}`, { token: Q, del: 'd8' }); await drain(id8);
    check('chat: a message deleted before its push went is never pushed', sent.length === 0 && !keysOf(id8, 'q:').length, sent.length);
    r = await call('GET', `/v1/crews/${id8}/chat?since=${clock}`, { token: P }); check('chat: every check lists the deleted messages, so phones drop them', r.j.chat.length === 0 && r.j.gone.includes(cm.j.id), r.j);
    r = await call('GET', `/v1/crews/${id8}/chat?since=0`, { token: P }); check('chat: each message says which member sent it', r.j.chat.length >= 3 && r.j.chat.every(x => x.m === midL8), r.j.chat.map(x => x.m));
    clock += 1000; const pq = await call('POST', `/v1/crews/${id8}/posts`, { body: box(), token: Q }); r = await call('GET', `/v1/crews/${id8}/posts?since=0`, { token: P });
    check('posts: and so does each new post', r.j.posts.find(x => x.id === pq.j.id).m === midQ, r.j.posts);
    // hot bites: 10 buzzes an hour per member (P's 3 devices get each); more are posted, quietly
    sent = []; for (let i = 0; i < 12; i++) { clock += 1000; await call('POST', `/v1/crews/${id8}/posts`, { body: { ...box(), notify: true }, token: Q }); await drain(id8); }
    check('push: 10 hot-bite buzzes an hour per member; more are posted without one', sent.length === 30 && keysOf(id8, 'p:').length >= 13, { sent: sent.length, posts: keysOf(id8, 'p:').length });
    // one token per push service, kept by Keys: reused across runs and across a fresh start of the group's object
    const tok = x => x.h.authorization.split(',')[0], toks = new Set(sent.filter(x => x.url.includes('fcm.')).map(tok));
    env.CREW.objs.get(id8).o.jwt.clear(); sent = []; clock += 1000; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    const t2 = new Set(sent.filter(x => x.url.includes('fcm.')).map(tok));
    check('push: one token per push service, reused, even after the group’s object restarts', toks.size === 1 && t2.size === 1 && [...t2][0] === [...toks][0], { a: toks.size, b: t2.size });
    clock += 11.5 * 3600e3; sent = []; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    const t3 = new Set(sent.filter(x => x.url.includes('fcm.')).map(tok));
    check('push: a new token only once the old one has under an hour left', t3.size === 1 && !toks.has([...t3][0]), t3.size);
    // trouble at a push service: a 503 or no answer is tried once more, never more
    const E1 = st(id8).m.get(keysOf(id8, 'w:' + midP)[0]).e; let once = true;
    answer = u => (u === E1 && once ? (once = false, 503) : 201); sent = []; clock += 1000; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    const n1 = sent.filter(x => x.url === E1).length, others = sent.filter(x => x.url !== E1).length;
    answer = u => (u === E1 ? 503 : 201); sent = []; clock += 1000; await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    check('push: a 503 is tried once more, then left', n1 === 2 && others === 3 && sent.filter(x => x.url === E1).length === 2, { n1, others, again: sent.filter(x => x.url === E1).length });
    answer = () => 201;
    r = await call('GET', '/v1/health'); const today = new Date(clock).toISOString().slice(0, 10), g = r.j.push && r.j.push[today] && r.j.push[today].google;
    check('v5: health says v5 (or later) and counts push answers by service and status, nothing else', r.j.v >= 5 && g && g['201'] > 0 && g['503'] >= 3 && Object.values(r.j.push).some(d => d.apple) &&   /* (apple: any day; the 11.5 h step above can cross a UTC midnight, so it may be yesterday's count) */ !/fcm\.|push\.apple|w:|"m"/.test(JSON.stringify(r.j.push)), r.j);
    // a group's 3,000 pushes a day: past that, messages are posted without a buzz
    st(id8).m.set('meta', { ...st(id8).m.get('meta'), pd: { d: new Date(clock).toISOString().slice(0, 10), n: 2998 } });
    sent = []; clock += 1000; r = await call('POST', `/v1/crews/${id8}/chat`, { body: box(), token: L8 }); await drain(id8);
    check('push: 3,000 a day per group, then no more buzzes that day', r.status === 201 && sent.length === 0 && !keysOf(id8, 'q:').length, sent.length);
    // deleted-message notes go after 14 days, with the chat
    clock += 15 * 864e5; await env.CREW.get(id8).alarm();
    check('chat: the deleted-message notes go after 14 days too', !keysOf(id8, 'cg:').length, keysOf(id8, 'cg:')); }

  // ---- pairs: a group that only ever holds two (a friendship). One link, one friend; unanswered after 14 days it's gone; either side ends it for both ----
  { const stP = gid => env.CREW.objs.get(gid).st.m, DAYS = 864e5; let ipn = 0;
    const mkPair = async (extra = {}) => {   // each one from its own address, so the daily limit of the other tests isn't touched
      const g = { id: b64u(16).slice(0, 22), inv: b64u(32), m1: b64u(32), m2: b64u(32), m3: b64u(32) }; clock += 1000;
      const x = await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(g.m1), name: box(), max: 2, ...extra }, ip: '192.0.2.' + (++ipn) });
      return { ...g, mid1: x.j && x.j.mid, r: x };
    };
    const joinP = async (g, m, tok = g.inv) => call('POST', `/v1/crews/${g.id}/join`, { body: { mtok: await sha(m), name: box() }, token: tok });
    const gone = { status: 401, j: { error: 'not allowed' } };   // what a group that never existed (or an unknown member token) answers today
    const isGone = x => x.status === gone.status && x.j && x.j.error === gone.j.error && Object.keys(x.j).length === 1;
    const isEnded = x => x.status === 410 && x.j && x.j.error === 'ended' && Object.keys(x.j).length === 1;   // an ended pair, to its own two phones
    const tomb = id => { const st = stP(id), m = st.get('meta'); return st.size === 1 && m && Object.keys(m).sort().join() === 'ended,hs' && Array.isArray(m.hs) && m.hs.every(h => /^[0-9a-f]{64}$/.test(h)) ? m : null; };   // only when and whose
    r = await call('GET', '/v1/health'); check('pairs: health says v6, so a phone can tell the server knows pairs', r.j.v === 6, r.j);

    // 1. create
    let g = await mkPair(); r = g.r;
    check('pairs: make a pair with max 2', r.status === 201 && /^[\w-]{16}$/.test(g.mid1 || '') && stP(g.id).get('meta').max === 2, r);
    r = await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(g.m1), name: box(), max: 2 }, ip: '192.0.2.200' }); check('pairs: make again (a retry): same member', r.status === 200 && r.j.mid === g.mid1, r);
    for (const bad of [3, '2', 1, 0, null, true, [2], 2.5, {}]) { const x = await mkPair({ max: bad }); check(`pairs: max ${JSON.stringify(bad)} is refused`, x.r.status === 400 && !env.CREW.objs.has(x.id), x.r); }
    { const x = await mkPair({ mtok: undefined, name: undefined }); check('pairs: a pair needs its first member', x.r.status === 400 && !env.CREW.objs.has(x.id), x.r); }
    { const x = await mkPair({ max: undefined }); check('pairs: no max: an ordinary group, nothing stored about it', x.r.status === 201 && !('max' in stP(x.id).get('meta')), x.r); }
    { let n = 0, ok = true; const ip = '192.0.2.250';   // a pair counts toward the address's 20 a day, like any group
      for (let i = 0; i < 25; i++) { const x = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth: await sha(b64u(8)), mtok: await sha(b64u(8)), name: box(), max: i % 2 ? 2 : undefined }, ip }); if (x.status === 201) n++; else { ok = x.status === 429; break; } }
      check('pairs: making one counts toward the daily limit per address', n === 20 && ok, n); }

    // 2. one link, one friend
    clock += 1000; r = await joinP(g, g.m2); const mid2 = r.j && r.j.mid;
    check('pairs: the friend joins', r.status === 201 && mid2 && r.j.lead === false && stP(g.id).get('meta').mn === 2, r);
    const before = JSON.stringify([...stP(g.id)]);
    r = await joinP(g, b64u(32)); check('pairs: a third phone with the same link: 409 used', r.status === 409 && r.j.error === 'used' && Object.keys(r.j).length === 1, r);
    check('pairs: and nothing changed', JSON.stringify([...stP(g.id)]) === before, '');
    r = await joinP(g, g.m2); check('pairs: the friend repeating the join (invite): same member, as in a group', r.status === 200 && r.j.mid === mid2 && r.j.lead === false, r);
    r = await joinP(g, g.m2, g.m2); check('pairs: or with the member token', r.status === 200 && r.j.mid === mid2, r);
    r = await joinP(g, g.m1, g.m1); check('pairs: the maker repeating it', r.status === 200 && r.j.mid === g.mid1 && r.j.lead === true, r);
    r = await joinP(g, b64u(32), b64u(32)); check('pairs: a wrong link is still not allowed', r.status === 401, r);
    r = await call('GET', `/v1/crews/${g.id}/members`, { token: g.m1 }); check('pairs: two members', r.j.members.length === 2, r);

    // 5. a phone can tell it's a pair
    r = await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.m2 }); check('pairs: GET posts says max 2', r.status === 200 && r.j.max === 2, r);
    r = await call('GET', `/v1/crews/${g.id}/members`, { token: g.m2 }); check('pairs: GET members says max 2', r.status === 200 && r.j.max === 2, r);
    { const o = await mkPair({ max: undefined }); await joinP(o, o.m2);
      r = await call('GET', `/v1/crews/${o.id}/posts?since=0`, { token: o.m1 }); const r2 = await call('GET', `/v1/crews/${o.id}/members`, { token: o.m1 });
      check('pairs: an ordinary group says nothing of max', r.status === 200 && !('max' in r.j) && r2.status === 200 && !('max' in r2.j), { r, r2 }); }

    // 6. the rest works as in a group
    r = await call('POST', `/v1/crews/${g.id}/posts`, { body: { ...box(), del: await sha('pd1') }, token: g.m2 }); check('pairs: posts work', r.status === 201, r);
    r = await call('POST', `/v1/crews/${g.id}/chat`, { body: box(), token: g.m1 }); check('pairs: chat works', r.status === 201, r);
    r = await call('POST', `/v1/crews/${g.id}/live`, { body: box(), token: g.m1 }); check('pairs: live location works', r.status === 200, r);
    r = await call('GET', `/v1/crews/${g.id}/live`, { token: g.m2 }); check('pairs: and the friend sees it', r.j.live.length === 1, r);

    // 3. unanswered: gone after 14 days (not 13)
    const a = await mkPair(); clock += 13 * DAYS + 23 * 3600e3; r = await joinP(a, a.m2); check('pairs: still open at 13 days', r.status === 201, r);
    const b = await mkPair(); await call('POST', `/v1/crews/${b.id}/posts`, { body: box(), token: b.m1 }); await call('POST', `/v1/crews/${b.id}/chat`, { body: box(), token: b.m1 });
    clock += 14 * DAYS; r = await joinP(b, b.m2);
    check('pairs: at 14 days a join answers 410 expired', r.status === 410 && r.j.error === 'expired' && Object.keys(r.j).length === 1, r);
    check('pairs: and its stored data is deleted but a tombstone (the maker\'s token hash and when)', !!tomb(b.id) && tomb(b.id).hs.length === 1, [...stP(b.id).entries()]);
    r = await call('GET', `/v1/crews/${b.id}/posts?since=0`, { token: b.m1 }); check('pairs: after expiry the maker hears 410 ended', isEnded(r), r);
    r = await joinP(b, b.m2); check('pairs: a later join too (not 410 again)', isGone(r), r);
    const c = await mkPair(); await call('POST', `/v1/crews/${c.id}/chat`, { body: box(), token: c.m1 });   // the daily alarm sweeps it too
    clock += 5 * DAYS; await env.CREW.get(c.id).alarm(); check('pairs: the sweep leaves an unanswered pair before 14 days', stP(c.id).has('meta') && stP(c.id).size > 1, '');
    check('pairs: and is set to look again', env.CREW.objs.get(c.id).st.alarm != null, env.CREW.objs.get(c.id).st.alarm);
    clock += 9 * DAYS; await env.CREW.get(c.id).alarm(); check('pairs: the sweep ends it at 14 days (a tombstone left)', !!tomb(c.id), [...stP(c.id).keys()]);
    const d = await mkPair(); await joinP(d, d.m2); clock += 40 * DAYS; await env.CREW.get(d.id).alarm(); r = await call('GET', `/v1/crews/${d.id}/members`, { token: d.m1 });
    check('pairs: a pair of two never expires', r.status === 200 && r.j.members.length === 2, r);

    // 4. either side ends it, for both
    const ends = async (how) => {
      const p = await mkPair(); clock += 1000; const j2 = await joinP(p, p.m2), mid = j2.j.mid; const P = await newPhone(), Q = await newPhone('web.push.apple.com');
      await call('POST', `/v1/crews/${p.id}/push`, { body: { sub: P.sub }, token: p.m1 }); await call('POST', `/v1/crews/${p.id}/push`, { body: { sub: Q.sub }, token: p.m2 });
      clock += 1000; await call('POST', `/v1/crews/${p.id}/posts`, { body: { ...box(), notify: true }, token: p.m1 });
      clock += 1000; await call('POST', `/v1/crews/${p.id}/posts`, { body: box(), token: p.m2 });
      clock += 1000; await call('POST', `/v1/crews/${p.id}/chat`, { body: box(), token: p.m2 });
      await call('POST', `/v1/crews/${p.id}/live`, { body: box(), token: p.m1 }); await call('POST', `/v1/crews/${p.id}/live`, { body: box(), token: p.m2 });
      const had = stP(p.id).size;
      clock += 1000;
      const end = how === 'leave' ? await call('DELETE', `/v1/crews/${p.id}/members/me`, { token: p.m2 })
        : how === 'leave-lead' ? await call('DELETE', `/v1/crews/${p.id}/members/me`, { token: p.m1 })
        : await call('POST', `/v1/crews/${p.id}/members/${mid}/remove`, { body: { auth: await sha(b64u(32)), inv: box() }, token: p.m1 });
      const other = how === 'leave' ? p.m1 : p.m2;
      check(`pairs: ${how}: answers ok`, end.status === 200 && end.j.ok === true && had > 8, { end, had });
      check(`pairs: ${how}: nothing is left in storage but the tombstone (members, posts, chat, pushes, names: gone)`, !!tomb(p.id) && tomb(p.id).hs.length === 2, [...stP(p.id).entries()]);
      for (const tk of [p.m1, p.m2]) { const x = await call('GET', `/v1/crews/${p.id}/posts?since=0`, { token: tk }); check(`pairs: ${how}: each of its two phones hears 410 ended`, isEnded(x), x); }
      for (const [name, x] of [['GET posts', await call('GET', `/v1/crews/${p.id}/posts?since=0`, { token: other })], ['GET members', await call('GET', `/v1/crews/${p.id}/members`, { token: other })],
        ['GET chat', await call('GET', `/v1/crews/${p.id}/chat?since=0`, { token: other })], ['GET live', await call('GET', `/v1/crews/${p.id}/live`, { token: other })],
        ['POST chat', await call('POST', `/v1/crews/${p.id}/chat`, { body: box(), token: other })], ['POST posts', await call('POST', `/v1/crews/${p.id}/posts`, { body: box(), token: other })],
        ['POST push', await call('POST', `/v1/crews/${p.id}/push`, { body: { sub: P.sub }, token: other })], ['POST claim', await call('POST', `/v1/crews/${p.id}/claim`, { token: other })],
        ['join', await joinP(p, p.m3)]])
        check(`pairs: ${how}: ${name} answers ${name === 'join' ? 'a new phone as an unknown group' : 'ended'}`, name === 'join' ? isGone(x) : isEnded(x), x);
      const stranger = await call('GET', `/v1/crews/${p.id}/posts?since=0`, { token: b64u(32) });
      const never = await call('GET', `/v1/crews/${b64u(16).slice(0, 22)}/posts?since=0`, { token: b64u(32) }); check(`pairs: ${how}: anyone else gets the same answer as for a group that never existed`, isGone(stranger) && never.status === stranger.status && JSON.stringify(never.j) === JSON.stringify(stranger.j), { stranger, never });
      clock += 5 * DAYS; await env.CREW.get(p.id).alarm(); check(`pairs: ${how}: the sweep keeps the tombstone before 30 days`, !!tomb(p.id), '');
      clock += 26 * DAYS; await env.CREW.get(p.id).alarm(); check(`pairs: ${how}: and deletes it at 30 days`, stP(p.id).size === 0, [...stP(p.id).keys()]);
      const late = await call('GET', `/v1/crews/${p.id}/posts?since=0`, { token: other }); check(`pairs: ${how}: then it answers as an unknown group`, isGone(late), late);
    };
    await ends('leave'); await ends('leave-lead'); await ends('remove');
    for (const how of ['leave', 'remove']) {   // a pair that ends while the alarm is out sending its pushes (outside the lock): nothing is written back beside the tombstone
      const p = await mkPair(); clock += 1000; const mid = (await joinP(p, p.m2)).j.mid; const P = await newPhone(), Q = await newPhone('web.push.apple.com');
      await call('POST', `/v1/crews/${p.id}/push`, { body: { sub: P.sub }, token: p.m1 }); await call('POST', `/v1/crews/${p.id}/push`, { body: { sub: Q.sub }, token: p.m2 });
      clock += 1000; await call('POST', `/v1/crews/${p.id}/chat`, { body: box(), token: p.m1 }); await call('POST', `/v1/crews/${p.id}/chat`, { body: box(), token: p.m2 });
      const had = [...stP(p.id).keys()].filter(k => k.startsWith('q:')).length;
      let ended = null; const prev = globalThis.fetch, rauth = await sha(b64u(32));
      globalThis.fetch = async () => {   // the push service is slow: while it answers, the pair ends; then it answers 503 (which would queue a retry)
        ended = ended || (how === 'leave' ? call('DELETE', `/v1/crews/${p.id}/members/me`, { token: p.m2 }) : call('POST', `/v1/crews/${p.id}/members/${mid}/remove`, { body: { auth: rauth, inv: box() }, token: p.m1 })); await ended;   // both pushes wait on the one end
        return new Response(null, { status: 503 });
      };
      try { await env.CREW.get(p.id).alarm(); ended = await ended; } finally { globalThis.fetch = prev; }
      check(`pairs: ${how} while a push is in flight: the end went through and nothing but the tombstone is left (no q: written back)`, had > 0 && ended && ended.status === 200 && !!tomb(p.id), { had, ended, keys: [...stP(p.id).keys()] });
      clock += 1000; await env.CREW.get(p.id).alarm(); check(`pairs: ${how} while a push is in flight: the next sweep leaves the tombstone alone`, !!tomb(p.id), [...stP(p.id).keys()]);
    }
    { const p = await mkPair(); r = await call('DELETE', `/v1/crews/${p.id}/members/me`, { token: p.m1 }); check('pairs: the maker leaving before anyone joined ends it (a tombstone of one)', r.status === 200 && !!tomb(p.id) && tomb(p.id).hs.length === 1, r); }
    { const p = await mkPair(); await joinP(p, p.m2); r = await call('POST', `/v1/crews/${p.id}/members/${(await call('GET', `/v1/crews/${p.id}/members`, { token: p.m1 })).j.members[1].mid}/remove`, { token: p.m2, body: { auth: await sha(b64u(32)), inv: box() } });
      check('pairs: only the leader can remove (the friend can’t)', r.status === 403 && stP(p.id).has('meta'), r); }

    // ordinary groups: unaffected
    { const o = await mkPair({ max: undefined }); await joinP(o, o.m2); r = await joinP(o, o.m3); check('pairs: an ordinary group still takes a third member', r.status === 201, r);
      await call('POST', `/v1/crews/${o.id}/posts`, { body: box(), token: o.m1 });
      r = await call('DELETE', `/v1/crews/${o.id}/members/me`, { token: o.m3 }); check('pairs: leaving an ordinary group deletes only the leaver', r.status === 200 && stP(o.id).has('meta'), r);
      r = await call('GET', `/v1/crews/${o.id}/posts?since=0`, { token: o.m1 }); check('pairs: the rest of an ordinary group is still there', r.status === 200 && r.j.posts.length === 1, r);
      const w = await mkPair({ max: undefined }); clock += 20 * DAYS; await env.CREW.get(w.id).alarm(); r = await joinP(w, w.m2);
      check('pairs: an ordinary group never expires unanswered', r.status === 201, r); }
  }
  globalThis.fetch = realFetch;
}

// ---- relay hardening (Dec 15): limits on joins, failed requests, one member's posts, new groups per IPv6 /64, and body size ----
{ const mk = async (ip) => { const g = { id: b64u(16).slice(0, 22), inv: b64u(32), L: b64u(32) }; clock += 1000;
    g.r = await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(g.L), name: box() }, ip }); return g; };
  let from = 0; const join = async (g, m, ip = `198.18.9.${from++ % 200}`) => call('POST', `/v1/crews/${g.id}/join`, { body: { mtok: await sha(m), name: box() }, token: g.inv, ip });
  // 1. joins: 25 new members an hour and 60 a day per group (a club's morning fits; Dec 15 pre-mortem); a member repeating their join is never held back
  { const g = await mk('192.0.2.101'), ms = []; let ok = 0, first = null;
    for (let i = 0; i < 26; i++) { const m = b64u(32); const x = await join(g, m); if (x.status === 201) { ok++; ms.push(m); } else { first = x; break; } }
    check('joins: 25 an hour per group, then 429', ok === 25 && first && first.status === 429, { ok, first });
    r = await join(g, ms[0]); check('joins: a member repeating the join still gets in (a retry)', r.status === 200, r);
    let day = 25; for (let h = 0; h < 3; h++) { clock += 61 * 60000; for (let i = 0; i < 25; i++) { const x = await join(g, b64u(32)); if (x.status === 201) day++; else break; } }
    check('joins: 60 a day per group', day === 60, day);
    clock += 23 * 3600e3; r = await join(g, b64u(32)); check('joins: the next day, joins again', r.status === 201, r); }
  // 3. posts: 30 an hour per member (the group's 120 still holds); the others still post
  { const g = await mk('192.0.2.102'), P = b64u(32); await join(g, P); let n = 0, last = null;
    for (let i = 0; i < 31; i++) { clock += 1000; const x = await call('POST', `/v1/crews/${g.id}/posts`, { body: box(), token: P }); if (x.status === 201) n++; else { last = x; break; } }
    check('posts: 30 an hour per member, then 429 (you)', n === 30 && last && last.status === 429 && last.j.you === true, { n, last });
    r = await call('POST', `/v1/crews/${g.id}/posts`, { body: box(), token: g.L }); check('posts: the others still post', r.status === 201, r);
    clock += 3601e3; r = await call('POST', `/v1/crews/${g.id}/posts`, { body: box(), token: P }); check('posts: an hour later, the member posts again', r.status === 201, r); }
  // 2. failed requests: an address that gets 120 refusals (401/403) in a minute is answered 429 without waking any group, for the rest of that minute
  { const ip = '198.51.100.77'; let fails401 = 0;
    for (let i = 0; i < 120; i++) { const x = await call('GET', `/v1/crews/${b64u(16).slice(0, 22)}/posts?since=0`, { token: b64u(32), ip }); if (x.status === 401) fails401++; }
    const nid = b64u(16).slice(0, 22); r = await call('GET', `/v1/crews/${nid}/posts?since=0`, { token: b64u(32), ip });
    check('fails: 120 refusals a minute per address, then 429 (never 401, which phones read as removed)', fails401 === 120 && r.status === 429, { fails401, r });
    check('fails: and the group’s object isn’t woken', !env.CREW.objs.has(nid), '');
    r = await call('GET', `/v1/crews/${b64u(16).slice(0, 22)}/posts?since=0`, { token: b64u(32), ip: '198.51.100.78' }); check('fails: another address is answered as before', r.status === 401, r);
    clock += 61000; r = await call('GET', `/v1/crews/${b64u(16).slice(0, 22)}/posts?since=0`, { token: b64u(32), ip }); check('fails: a minute later, as before', r.status === 401, r);
    const g = await mk('192.0.2.103'); let ok = 0; for (let i = 0; i < 40; i++) { const x = await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.L, ip: '198.51.100.79' }); if (x.status === 200) ok++; }
    check('fails: a member’s own requests aren’t counted', ok === 40, ok);
    for (let i = 0; i < 120; i++) await call('DELETE', `/v1/crews/${g.id}/posts/${b64u(12)}x`, { token: b64u(32), ip: '2001:db8:77:1::5' });
    r = await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: b64u(32), ip: '2001:db8:77:1:abcd::9' }); check('fails: an IPv6 address counts by its /64', r.status === 429, r);
    // with Cloudflare's rate-limit binding (AUTH_FAILS): its answer, shared by the location's isolates, blocks too
    let asked = 0; const env2 = { ...env, AUTH_FAILS: { limit: async ({ key }) => ({ success: ++asked <= 5 && typeof key === 'string' }) } };
    const call2 = (path, ip2) => worker.fetch(new Request('https://api.example' + path, { headers: { 'CF-Connecting-IP': ip2, Authorization: 'Bearer ' + b64u(32) } }), env2);
    let s = []; for (let i = 0; i < 7; i++) s.push((await call2(`/v1/crews/${b64u(16).slice(0, 22)}/posts`, '198.51.100.80')).status);
    check('fails: the binding’s limit blocks when it says so', asked === 6 && s.slice(0, 6).every(x => x === 401) && s[6] === 429, { asked, s });
    const env3 = { ...env, AUTH_FAILS: { limit: async () => { throw new Error('down'); } } };
    r = await worker.fetch(new Request(`https://api.example/v1/crews/${b64u(16).slice(0, 22)}/posts`, { headers: { 'CF-Connecting-IP': '198.51.100.81', Authorization: 'Bearer ' + b64u(32) } }), env3);
    check('fails: a binding that errors changes nothing', r.status === 401, r.status); }
  // 5. new groups: counted only when the request is valid; an IPv6 address by its /64
  { let n = 0; const ip = '192.0.2.150';
    for (let i = 0; i < 25; i++) await call('POST', '/v1/crews', { body: { id: 'bad' }, ip });
    for (let i = 0; i < 20; i++) { const x = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth: await sha(b64u(8)) }, ip }); if (x.status === 201) n++; }
    check('new groups: bad requests don’t use up the address’s 20 a day', n === 20, n);
    let v6 = 0; for (let i = 0; i < 20; i++) { const x = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth: await sha(b64u(8)) }, ip: `2001:db8:5:6:${(i + 1).toString(16)}::${i + 7}` }); if (x.status === 201) v6++; }
    r = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth: await sha(b64u(8)) }, ip: '2001:0db8:0005:0006:ffff:ffff:ffff:fffe' });
    check('new groups: IPv6 counts by /64 (20 a day across it)', v6 === 20 && r.status === 429, { v6, r });
    r = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth: await sha(b64u(8)) }, ip: '2001:db8:5:7::1' }); check('new groups: the next /64 can still make one', r.status === 201, r); }
  // 6. bodies: refused on a Content-Length over 16 KB before reading, and read no further than 16 KB when there's no length
  { const g = await mk('192.0.2.104');
    const raw = (path, init) => worker.fetch(new Request('https://api.example' + path, init), env);
    r = await raw(`/v1/crews/${g.id}/posts`, { method: 'POST', headers: { 'CF-Connecting-IP': '192.0.2.104', Authorization: 'Bearer ' + g.L, 'Content-Length': '999999' }, body: JSON.stringify(box()) });
    check('bodies: a Content-Length over 16 KB is refused (413)', r.status === 413, r.status);
    r = await raw('/v1/crews', { method: 'POST', headers: { 'CF-Connecting-IP': '192.0.2.105', 'Content-Length': '999999' }, body: JSON.stringify({ id: b64u(16).slice(0, 22), auth: await sha('x') }) });
    check('bodies: the same for a new group', r.status === 413, r.status);
    const stream = () => { const s = { pulled: 0 }; s.body = new ReadableStream({ pull(c) { if (s.pulled++ >= 64) c.close(); else c.enqueue(new Uint8Array(16384).fill(97)); } }); return s; };
    let s = stream(); r = await raw(`/v1/crews/${g.id}/posts`, { method: 'POST', duplex: 'half', headers: { 'CF-Connecting-IP': '192.0.2.104', Authorization: 'Bearer ' + g.L }, body: s.body });
    check('bodies: no length: read no further than 16 KB, then 413', r.status === 413 && s.pulled <= 4, { st: r.status, pulled: s.pulled });
    s = stream(); r = await raw('/v1/crews', { method: 'POST', duplex: 'half', headers: { 'CF-Connecting-IP': '192.0.2.106' }, body: s.body });
    check('bodies: the same for a new group', r.status === 413 && s.pulled <= 4, { st: r.status, pulled: s.pulled });
    r = await raw(`/v1/crews/${g.id}/posts`, { method: 'POST', headers: { 'CF-Connecting-IP': '192.0.2.104', Authorization: 'Bearer ' + g.L, 'Content-Type': 'application/json' }, body: JSON.stringify(box()) });
    check('bodies: an ordinary post still goes', r.status === 201, r.status); }
}

// ---- Dec 15 (owner's decision): push addresses go for a member not seen in 60 days; a group with no posts, chat, joins or
// member check-ins for 180 days is deleted whole (nothing kept, no alarm); the daily sweep keeps going while a group has members ----
{ const D = 864e5, S = gid => env.CREW.objs.get(gid).st, ks = (gid, pre) => [...S(gid).m.keys()].filter(k => k.startsWith(pre));
  const sub = () => ({ endpoint: `https://fcm.googleapis.com/fcm/send/${b64u(12)}`, p: b64u(65), a: b64u(16) });
  const mkIdle = async () => { const g = { id: b64u(16).slice(0, 22), inv: b64u(32), L: b64u(32), P: b64u(32), Q: b64u(32) }; clock += 1000;
    g.lid = (await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(g.L), name: box() }, ip: '192.0.2.160' })).j.mid;
    clock += 1000; g.pid = (await call('POST', `/v1/crews/${g.id}/join`, { body: { mtok: await sha(g.P), name: box() }, token: g.inv })).j.mid;
    clock += 1000; g.qid = (await call('POST', `/v1/crews/${g.id}/join`, { body: { mtok: await sha(g.Q), name: box() }, token: g.inv })).j.mid;
    return g; };
  const sweep = async (gid, days) => { for (let i = 0; i < days; i++) { clock += D; if (S(gid).alarm != null) await env.CREW.get(gid).alarm(); } };   // the daily alarm, a day at a time
  // 1. push addresses: P's phone goes quiet; L and Q keep checking in
  { const g = await mkIdle();
    for (const t of [g.L, g.P, g.Q]) { clock += 1000; r = await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: t }); }
    check('idle: three phones gave push addresses', ks(g.id, 'w:').length === 3, ks(g.id, 'w:'));
    for (let i = 0; i < 6; i++) { await sweep(g.id, 10); await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.L }); await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.Q }); }
    check('idle: the sweep keeps going in a group with members and no posts or chat', S(g.id).alarm != null && S(g.id).alarm > clock, S(g.id).alarm);
    await sweep(g.id, 2);
    const w = ks(g.id, 'w:');
    check('idle: a member not seen in 60 days loses their push addresses', !w.some(k => k.startsWith('w:' + g.pid)), w);
    check('idle: members seen lately keep theirs', w.some(k => k.startsWith('w:' + g.lid)) && w.some(k => k.startsWith('w:' + g.qid)), w);
    check('idle: the quiet member is still in the group', S(g.id).m.has('m:' + g.pid), [...S(g.id).m.keys()]);
    r = await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.P }); check('idle: and can still read it', r.status === 200, r); }
  // 2. a whole group, 180 days with nothing at all: deleted
  { const g = await mkIdle(); clock += 1000; await call('POST', `/v1/crews/${g.id}/posts`, { body: box(), token: g.L });
    clock += 1000; await call('POST', `/v1/crews/${g.id}/chat`, { body: box(), token: g.P }); clock += 1000; await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.Q });
    await sweep(g.id, 179);
    check('idle: 179 days quiet: the group is still there', S(g.id).m.has('meta') && S(g.id).alarm != null, { meta: S(g.id).m.has('meta'), alarm: S(g.id).alarm });
    await sweep(g.id, 2);
    check('idle: 180 days with no posts, chat, joins or check-ins: everything is deleted', S(g.id).m.size === 0, [...S(g.id).m.keys()]);
    check('idle: and no alarm is left', S(g.id).alarm == null, S(g.id).alarm);
    r = await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.L }); check('idle: a deleted group answers like one that never existed', r.status === 401 && r.j.error === 'not allowed', r);
    check('idle: that answer stores nothing', S(g.id).m.size === 0 && S(g.id).alarm == null, [...S(g.id).m.keys()]); }
  // 3. each kind of activity keeps it: a check-in, a post, a chat message, a join
  for (const how of ['check-in', 'post', 'chat', 'join']) {
    const g = await mkIdle(); await sweep(g.id, 170);
    if (how === 'check-in') await call('GET', `/v1/crews/${g.id}/members`, { token: g.Q });
    if (how === 'post') await call('POST', `/v1/crews/${g.id}/posts`, { body: box(), token: g.P });
    if (how === 'chat') await call('POST', `/v1/crews/${g.id}/chat`, { body: box(), token: g.P });
    if (how === 'join') await call('POST', `/v1/crews/${g.id}/join`, { body: { mtok: await sha(b64u(32)), name: box() }, token: g.inv });
    await sweep(g.id, 20);
    check(`idle: a ${how} at day 170 keeps the group at day 190`, S(g.id).m.has('meta') && S(g.id).alarm != null, { keys: S(g.id).m.size, alarm: S(g.id).alarm }); }
  // 4. an old group (made before members) with no posts for 180 days goes too
  { const gid = b64u(16).slice(0, 22), gi = b64u(32); await call('POST', '/v1/crews', { body: { id: gid, auth: await sha(gi) }, ip: '192.0.2.161' });
    await call('GET', `/v1/crews/${gid}/posts?since=0`, { token: gi });   // its first request starts the sweep
    await sweep(gid, 181);
    check('idle: an old group with nothing for 180 days is deleted too', S(gid).m.size === 0 && S(gid).alarm == null, [...S(gid).m.keys()]); }
  // 5. groups whose daily alarm had already stopped (made before Dec 15, no posts or chat) and that nobody has touched since: the
  //    first contact of any kind (a request, or an alarm) applies the retention at once, and a legacy create schedules its sweep itself
  { const g = await mkIdle(); await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.P });
    S(g.id).alarm = null; clock += 181 * D;   // a stopped alarm, no traffic for 181 days
    check('idle migration: premise: the alarm is stopped and the push address is kept', S(g.id).alarm == null && ks(g.id, 'w:').length === 1, S(g.id).alarm);
    r = await call('GET', `/v1/crews/${g.id}/posts?since=0`, { token: g.L });
    check('idle migration (a): a dormant group with a stopped alarm, first touched after 181 days, is deleted (answers like one that never existed)', r.status === 401 && S(g.id).m.size === 0 && S(g.id).alarm == null, { status: r.status, keys: [...S(g.id).m.keys()], alarm: S(g.id).alarm }); }
  { const g = await mkIdle(); await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.P }); await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.L });
    S(g.id).alarm = null; clock += 181 * D; await env.CREW.get(g.id).alarm();
    check('idle migration (a): a stray alarm on a dormant group with a stopped alarm deletes it and leaves no alarm', S(g.id).m.size === 0 && S(g.id).alarm == null, [...S(g.id).m.keys()]); }
  { const g = await mkIdle(); await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.P }); clock += 1000; await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.L });
    S(g.id).alarm = null; clock += 70 * D;
    r = await call('GET', `/v1/crews/${g.id}/members`, { token: g.L });   // L checks in; P has been quiet 70 days
    check('idle migration (a): after 70 quiet days a stopped alarm is restarted by the first request', r.status === 200 && S(g.id).alarm != null && S(g.id).alarm > clock, { status: r.status, alarm: S(g.id).alarm });
    check('idle migration (a): ... and that request removes the push address of the member who returns after 70 days (unseen 60+ days), theirs too, before their check-in is counted',
      ks(g.id, 'w:').length === 0, ks(g.id, 'w:'));
    r = await call('POST', `/v1/crews/${g.id}/push`, { body: { sub: sub() }, token: g.L });
    check('idle migration (a): ... and they can subscribe again', r.status < 300 && ks(g.id, 'w:').some(k => k.startsWith('w:' + g.lid)), { status: r.status, w: ks(g.id, 'w:') }); }
  { const gid = b64u(16).slice(0, 22), gi = b64u(32); r = await call('POST', '/v1/crews', { body: { id: gid, auth: await sha(gi) }, ip: '192.0.2.162' });   // a legacy create, no first GET
    check('idle migration (b): a legacy create (no member token) schedules its own daily sweep', r.status === 201 && S(gid).alarm != null && S(gid).alarm > clock, { status: r.status, alarm: S(gid).alarm });
    await sweep(gid, 181);
    check('idle migration (b): ... and with no request ever, it is deleted at 180 days', S(gid).m.size === 0 && S(gid).alarm == null, [...S(gid).m.keys()]); }
  { const gid = b64u(16).slice(0, 22), gi = b64u(32); await call('POST', '/v1/crews', { body: { id: gid, auth: await sha(gi) }, ip: '192.0.2.163' });
    S(gid).alarm = null; clock += 181 * D; r = await call('GET', `/v1/crews/${gid}/posts?since=0`, { token: gi });
    check('idle migration (b): a legacy group with a stopped alarm, touched after 181 days, is deleted', r.status === 401 && S(gid).m.size === 0 && S(gid).alarm == null, { status: r.status, keys: [...S(gid).m.keys()] }); }
}

// ---- Dec 24 (security check of the groups): what an ordinary group needs to stay the group its leader thinks it is ----
{ const D = 864e5, S = gid => env.CREW.objs.get(gid).st, ks = (gid, pre) => [...S(gid).m.keys()].filter(k => k.startsWith(pre)); let gn = 0;
  const mk = async (joins = 1, max) => { const g = { id: b64u(16).slice(0, 22), inv: b64u(32), L: b64u(32), m: [] }; clock += 1000;
    g.lid = (await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(g.L), name: box(), ...(max ? { max } : {}) }, ip: `192.0.2.${200 + (gn++ / 15 | 0)}` })).j.mid;
    for (let i = 0; i < joins; i++) g.m.push(await jn(g)); return g; };
  const jn = async (g, inv = g.inv, t = b64u(32)) => { clock += 1000; const x = await call('POST', `/v1/crews/${g.id}/join`, { body: { mtok: await sha(t), name: box() }, token: inv }); return { t, mid: x.j && x.j.mid, status: x.status, j: x.j }; };
  const at = (g, p) => `/v1/crews/${g.id}/${p}`, many = async (g, mids, inv = b64u(32), token = g.L) => { clock += 1000; const x = await call('POST', at(g, 'members/remove'), { body: { mids, auth: await sha(inv), inv: box() }, token }); return { ...x, inv }; };
  const sub = async g => { const kp = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']); return { endpoint: `https://fcm.googleapis.com/fcm/send/${b64u(12)}`, p: Buffer.from(await crypto.subtle.exportKey('raw', kp.publicKey)).toString('base64url'), a: b64u(16) }; };

  const bare = gid => { const m = S(gid).m.get('meta'); return S(gid).m.size === 1 && Object.keys(m).sort().join() === 'ended,hs' && m.hs.length === 0 && S(gid).alarm === m.ended + 30 * D; };   // nothing left but when it ended

  // 1. the leader removes several members in one step, with one new invite: none of them is there to pick it up
  { const g = await mk(6), out = g.m.slice(0, 4), stay = g.m.slice(4);
    for (const m of out) { await call('POST', at(g, 'push'), { body: { sub: await sub() }, token: m.t }); await call('POST', at(g, 'live'), { body: box(), token: m.t }); }
    r = await many(g, [out[0].mid], undefined, stay[0].t); check('several: only the leader can', r.status === 403, r);
    r = await call('POST', at(g, 'members/remove'), { body: { mids: out.map(m => m.mid) }, token: g.L }); check('several: a new invite is needed', r.status === 400 && ks(g.id, 'm:').length === 7, r);
    r = await many(g, [out[0].mid, g.lid]); check('several: never the leader themselves', r.status === 400 && ks(g.id, 'm:').length === 7, r);
    for (const bad of [[], 'x', [5], ['x'], Array(201).fill(out[0].mid)]) { r = await many(g, bad); check(`several: a bad list is refused (${JSON.stringify(bad).slice(0, 12)})`, r.status === 400, r); }
    
    r = await many(g, [...out.map(m => m.mid), out[0].mid, b64u(12)]); check('several: removed together (one listed twice, one already gone)', r.status === 200 && r.j.removed === 4, r);
    const inv = r.inv, st = await Promise.all(out.map(m => call('GET', at(g, 'posts?since=0'), { token: m.t })));
    check('several: none of them reads any more, or is handed the new invite', st.every(x => x.status === 401 && !x.j.inv), st.map(x => x.status));
    check('several: their push addresses and positions are gone', ks(g.id, 'w:').length === 0 && (await call('GET', at(g, 'live'), { token: g.L })).j.live.length === 0, ks(g.id, 'w:'));
    check('several: the member count is right', S(g.id).m.get('meta').mn === 3 && ks(g.id, 'm:').length === 3 && ks(g.id, 'h:').length === 3, S(g.id).m.get('meta'));
    r = await jn(g); check('several: the old invite is dead', r.status === 401, r); r = await jn(g, inv); check('several: the new one works', r.status === 201, r);
    r = await call('GET', at(g, 'posts?since=0'), { token: stay[0].t }); check('several: the others stay, with the new invite', r.status === 200 && !!r.j.inv, r);
    const o = await jn(g, inv); await call('DELETE', at(g, 'members/me'), { token: o.t }); r = await many(g, [o.mid], b64u(32)); check('several: one who left a moment before can’t come back with the old link', r.status === 200 && r.j.removed === 0 && (await jn(g, inv)).status === 401 && (await jn(g, r.inv)).status === 201, r);
    const p = await mk(1, 2); r = await many(p, [p.m[0].mid]); check('several: a pair ends for both, as with a single remove', r.status === 200 && (await call('GET', at(p, 'posts'), { token: p.L })).status === 410, r); }

  // 2. the invite is only ever an invite
  { const g = await mk(0); r = await call('POST', at(g, 'join'), { body: { mtok: await sha(g.inv), name: box() }, token: g.inv });
    check('invite: it can’t be registered as a member’s own token', r.status === 400 && ks(g.id, 'm:').length === 1, r);
    const a = await jn(g), b = await jn(g); check('invite: everyone who joins gets a place of their own', a.status === 201 && b.status === 201 && a.mid !== b.mid && (await call('GET', at(g, 'posts'), { token: a.t })).status === 200, [a.status, b.status]);
    const gid = b64u(16).slice(0, 22), i = b64u(32); r = await call('POST', '/v1/crews', { body: { id: gid, auth: await sha(i), mtok: await sha(i), name: box() }, ip: '192.0.2.222' }); check('invite: nor by the maker', r.status === 400, r);
    // one registered that way before this version: it opens nothing, new members still join, and removing it works
    const w = b64u(12); S(g.id).m.set('m:' + w, { mid: w, h: await sha(g.inv), ts: clock, name: box() }); S(g.id).m.set('h:' + await sha(g.inv), w); { const M = S(g.id).m.get('meta'); S(g.id).m.set('meta', { ...M, mn: M.mn + 1 }); }
    r = await call('GET', at(g, 'posts'), { token: g.inv }); check('invite: one registered before reads nothing', r.status === 401, r);
    const c = await jn(g); check('invite: and doesn’t stand in for the next to join', c.status === 201 && c.mid !== w, c);
    const inv2 = b64u(32); r = await call('POST', at(g, `members/${a.mid}/remove`), { body: { auth: await sha(inv2), inv: box() }, token: g.L }); r = await call('GET', at(g, 'posts'), { token: g.inv });
    check('invite: a replaced one stays dead, also when it had been registered', r.status === 401 && !S(g.id).m.has('h:' + await sha(g.inv)), r);
    r = await call('POST', at(g, `members/${b.mid}/remove`), { body: { auth: await sha(g.L), inv: box() }, token: g.L }); check('invite: a new invite can’t be a member’s token either', r.status === 400, r); }

  // 3. the last one out: the group goes with them
  { const g = await mk(1); await call('POST', at(g, 'posts'), { body: box(), token: g.L }); await call('POST', at(g, 'chat'), { body: box(), token: g.L });
    await call('DELETE', at(g, 'members/me'), { token: g.L }); check('empty: one leaves, the group is still there', ks(g.id, 'p:').length === 1, ks(g.id, ''));
    r = await call('DELETE', at(g, 'members/me'), { token: g.m[0].t }); check('empty: the last one leaves: everything is deleted but a note that it ended', bare(g.id), [...S(g.id).m.entries()]);
    r = await jn(g); check('empty: the old link opens nothing', r.status === 401 && r.j.error === 'not allowed', r);
    r = await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(b64u(32)), name: box() }, ip: '192.0.2.224' }); check('empty: nor can someone with the old link make it again under them', r.status === 409 && bare(g.id), r);
    clock += 30 * D; await env.CREW.get(g.id).alarm(); check('empty: the note goes after 30 days, and no alarm is left', S(g.id).m.size === 0 && S(g.id).alarm == null, [...S(g.id).m.keys()]);
    // a group that everyone had left before this version
    const h = await mk(0); await call('POST', at(h, 'posts'), { body: box(), token: h.L }); const k = structuredClone(S(h.id).m); await call('DELETE', at(h, 'members/me'), { token: h.L });
    const old = () => { S(h.id).m = structuredClone(k); for (const x of [...S(h.id).m.keys()]) if (/^[mh]:/.test(x)) S(h.id).m.delete(x); S(h.id).m.set('meta', { ...k.get('meta'), lead: null, mn: 0, v: 2 }); S(h.id).alarm = clock + D; };
    old(); r = await jn(h); check('empty: a group everyone had already left opens for nobody', r.status === 401 && bare(h.id), r);
    old(); clock += D; await env.CREW.get(h.id).alarm(); check('empty: and its daily sweep deletes it', bare(h.id), [...S(h.id).m.keys()]);
    // an old group nobody ever led is read with its invite: a member leaving it doesn't empty it for the others
    const gid = b64u(16).slice(0, 22), gi = b64u(32); await call('POST', '/v1/crews', { body: { id: gid, auth: await sha(gi) }, ip: '192.0.2.223' }); const o = { id: gid, inv: gi }, m = await jn(o); await call('POST', at(o, 'posts'), { body: box(), token: gi });
    await call('DELETE', at(o, 'members/me'), { token: m.t }); r = await call('GET', at(o, 'posts?since=0'), { token: gi }); check('empty: an old group without a leader keeps going', r.status === 200 && r.j.posts.length === 1, r); }

  // 4. the hourly limits count what was sent, also when it's deleted again; a phone always hears of the newest deletions
  { const g = await mk(1), M = g.m[0].t; let ok = 0;
    for (let i = 0; i < 40; i++) { clock += 2000; const x = await call('POST', at(g, 'chat'), { body: { ...box(), del: await sha('d' + i) }, token: M }); if (x.status !== 201) { r = x; break; } ok++; await call('DELETE', at(g, `chat/${x.j.id}`), { token: M, del: 'd' + i }); }
    check('sent and deleted: chat still stops at 30 an hour', ok === 30 && r.status === 429 && r.j.you === true, { ok, r }); ok = 0;
    for (let i = 0; i < 40; i++) { clock += 2000; const x = await call('POST', at(g, 'posts'), { body: { ...box(), del: await sha('e' + i) }, token: M }); if (x.status !== 201) { r = x; break; } ok++; await call('DELETE', at(g, `posts/${x.j.id}`), { token: M, del: 'e' + i }); }
    check('sent and deleted: posts too', ok === 30 && r.status === 429, { ok, r });
    r = await call('POST', at(g, 'chat'), { body: box(), token: g.L }); check('sent and deleted: the others can still send', r.status === 201, r);
    clock += 3600e3; r = await call('POST', at(g, 'chat'), { body: box(), token: M }); check('sent and deleted: an hour later, so can they', r.status === 201, r);
    for (let i = 0; i < 600; i++) S(g.id).m.set(`cg:${String(clock - 7200e3 + i * 1000).padStart(14, '0')}:x${i}`, { id: 'x' + i, ts: clock - 7200e3 + i * 1000 });
    const x = await call('POST', at(g, 'chat'), { body: { ...box(), del: await sha('z') }, token: M }); clock += 1000; await call('DELETE', at(g, `chat/${x.j.id}`), { token: M, del: 'z' });
    r = await call('GET', at(g, 'chat?since=0'), { token: g.L }); check('deleted: the newest deletion is always among those a phone is told of', r.j.gone.length === 500 && r.j.gone.includes(x.j.id), [r.j.gone.length, r.j.gone.includes(x.j.id)]); }

  // 5. a full group makes room from whoever has the most in it, not from whoever wrote first
  for (const kind of ['posts', 'chat']) { const g = await mk(2), pre = kind === 'posts' ? 'p:' : 'c:', ix = kind === 'posts' ? 'ix:' : 'cx:';
    const first = []; for (let i = 0; i < 3; i++) { clock += 1000; first.push((await call('POST', at(g, kind), { body: box(), token: g.L })).j.id); } const M = S(g.id).m;
    for (let i = 0; i < 1997; i++) { const ts = clock + i, id = `f${i}`, k = `${pre}${String(ts).padStart(14, '0')}:${id}`; M.set(k, { id, ts, ...box(), del: null, from: g.m[0].mid }); M.set(ix + id, k); }
    M.set('meta', { ...M.get('meta'), [kind === 'posts' ? 'n' : 'cn']: 2000 }); clock += 2 * 3600e3;
    for (let i = 0; i < 5; i++) { clock += 1000; r = await call('POST', at(g, kind), { body: box(), token: g.m[i % 2].t }); }
    const ids = [...M.entries()].filter(([k]) => k.startsWith(pre)).map(([, v]) => v.id), n = M.get('meta')[kind === 'posts' ? 'n' : 'cn'];
    check(`full (${kind}): the first member’s are still there, at most 2,000 in all, and the count is right`, r.status === 201 && first.every(x => ids.includes(x)) && ids.length <= 2000 && n === ids.length && ks(g.id, ix).length === ids.length && !ids.includes('f0'), { n, len: ids.length, first: first.map(x => ids.includes(x)) }); }

  // 6. your own post or message can be deleted with its own token after you've left, and by nobody else
  { const g = await mk(2), [a, b] = g.m, p = await call('POST', at(g, 'posts'), { body: { ...box(), del: await sha('mine') }, token: a.t }), c = await call('POST', at(g, 'chat'), { body: { ...box(), del: await sha('mine2') }, token: a.t });
    await call('DELETE', at(g, 'members/me'), { token: a.t });
    r = await call('DELETE', at(g, `posts/${p.j.id}`), { token: a.t, del: 'guess' }); check('left: a wrong token deletes nothing', r.status === 401 && ks(g.id, 'p:').length === 1, r);
    r = await call('DELETE', at(g, `posts/${b64u(12)}`), { token: a.t, del: 'mine' }); check('left: nor says what is there', r.status === 401, r);
    r = await call('DELETE', at(g, `posts/${p.j.id}`), { token: a.t, del: 'mine' }); check('left: your own post, with its own token', r.status === 200 && ks(g.id, 'p:').length === 0 && ks(g.id, 'ix:').length === 0, r);
    r = await call('DELETE', at(g, `chat/${c.j.id}`), { token: a.t, del: 'mine2' }); check('left: your own message, and the others hear of it', r.status === 200 && (await call('GET', at(g, 'chat?since=0'), { token: b.t })).j.gone.includes(c.j.id), r);
    r = await call('GET', at(g, 'posts?since=0'), { token: a.t }); check('left: and still reads nothing', r.status === 401, r); }

  // 7. sent again after a lost answer (the same delete token): the same post, not a second one, and no second buzz
  { const g = await mk(1), b1 = { ...box(), del: await sha('once'), notify: true }; await call('POST', at(g, 'push'), { body: { sub: await sub() }, token: g.L });
    const a = await call('POST', at(g, 'posts'), { body: b1, token: g.m[0].t }); clock += 5000; r = await call('POST', at(g, 'posts'), { body: { ...box(), del: b1.del, notify: true }, token: g.m[0].t });
    check('again: a post sent twice is there once', r.status === 200 && r.j.id === a.j.id && r.j.ts === a.j.ts && ks(g.id, 'p:').length === 1 && ks(g.id, 'q:').length === 1, r);
    const c = await call('POST', at(g, 'chat'), { body: { ...box(), del: b1.del }, token: g.m[0].t }); clock += 5000; r = await call('POST', at(g, 'chat'), { body: { ...box(), del: b1.del }, token: g.m[0].t });
    check('again: a message too', c.status === 201 && r.status === 200 && r.j.id === c.j.id && ks(g.id, 'c:').length === 1, r);
    r = await call('POST', at(g, 'posts'), { body: { ...box(), del: b1.del }, token: g.L }); check('again: someone else’s is their own', r.status === 201 && ks(g.id, 'p:').length === 2, r); }

  // 8. deleted while its notifications are going out: the ones not sent yet aren't
  { const g = await mk(9), real = globalThis.fetch; let sent = 0, id = null, hit = false;
    for (const m of g.m) await call('POST', at(g, 'push'), { body: { sub: await sub() }, token: m.t });
    globalThis.fetch = async () => { sent++; if (!hit) { hit = true; await call('DELETE', at(g, `posts/${id}`), { token: g.L }); } return new Response(null, { status: sent < 3 ? 500 : 201 }); };
    try { id = (await call('POST', at(g, 'posts'), { body: { ...box(), notify: true }, token: g.L })).j.id;
      for (let i = 0; i < 6; i++) { clock += 1100; if (S(g.id).alarm != null && S(g.id).alarm <= clock) await env.CREW.get(g.id).alarm(); } } finally { globalThis.fetch = real; }
    check('deleted during its notifications: no more go out, and none is tried again', sent === 6 && ks(g.id, 'q:').length === 0, { sent, q: ks(g.id, 'q:') }); }

  // 9. limits by address for every request, before a group is woken; a member's changes
  { const g = await mk(1); let asked = [], woke = 0; const CREW2 = { idFromName: n => n, get: i => { woke++; return env.CREW.get(i); } };
    const e2 = { ...env, CREW: CREW2, REQS: { limit: async ({ key }) => { asked.push(key); return { success: asked.length <= 3 }; } } };
    const c2 = (path, h = {}) => worker.fetch(new Request('https://api.example' + path, { headers: { 'CF-Connecting-IP': '203.0.113.44', ...h } }), e2), A = { Authorization: 'Bearer ' + g.L };
    const st = []; for (let i = 0; i < 5; i++) st.push((await c2(at(g, 'posts?since=0'), A)).status);
    check('requests: past the limit an address gets 429, and no group is woken', st.join() === '200,200,200,429,429' && woke === 3, { st, woke });
    check('requests: health and the push key count too', (await c2('/v1/health')).status === 429 && (await c2('/v1/push/key')).status === 429, asked.length);
    check('requests: the limiter never sees the address itself', asked.every(k => typeof k === 'string' && !k.includes('203.0.113')) && new Set(asked).size === 1, asked[0]);
    const e3 = { ...e2, REQS: { limit: async () => { throw new Error('down'); } } }; r = await worker.fetch(new Request('https://api.example' + at(g, 'posts?since=0'), { headers: A }), e3); check('requests: the limiter’s own trouble stops nobody', r.status === 200, r.status);
    let n = 0; for (let i = 0; i < 60; i++) { const x = await call('POST', at(g, 'members/me/name'), { body: { name: box() }, token: g.m[0].t }); if (x.status === 200) n++; else { r = x; break; } }
    check('changes: one member can change things 20 times a minute', n === 20 && r.status === 429, { n, r }); r = await call('POST', at(g, 'members/me/name'), { body: { name: box() }, token: g.L }); check('changes: the others aren’t held up', r.status === 200, r);
    clock += 61e3; r = await call('POST', at(g, 'members/me/name'), { body: { name: box() }, token: g.m[0].t }); check('changes: a minute later it goes again', r.status === 200, r); }

  // 10. health doesn't wake the key's object every time; addresses are hashed with a value only the server has
  { let woke = 0; const K = { idFromName: n => n, get: i => { const o = env.KEYS.get(i); return { fetch: (...a) => { woke++; return o.fetch(...a); } }; } }, e2 = { ...env, KEYS: K }; clock += 10 * 60e3;
    for (let i = 0; i < 20; i++) { await worker.fetch(new Request('https://api.example/v1/health'), e2); await worker.fetch(new Request('https://api.example/v1/push/key'), e2); }
    check('health and push key: asked for once, then from memory', woke <= 3, woke); r = await call('GET', '/v1/push/key'); check('push key: still right', r.status === 200 && r.j.key.length === 87 && r.cors === '*', r);
    clock += 1000; await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth: await sha(b64u(8)) }, ip: '192.0.2.250' }); const day = new Date(clock).toISOString().slice(0, 10);
    check('addresses: a stored counter isn’t named by a hash anyone can work out', !env.GATE.objs.has(await sha(`192.0.2.250|${day}|sfc-gate`)), ''); } }

// ---- Dec 24, after the fresh review ----
{ const D = 864e5, H = 3600e3, S = gid => env.CREW.objs.get(gid).st, ks = (gid, pre) => [...S(gid).m.keys()].filter(k => k.startsWith(pre)); let gn = 0;
  const mk = async (joins = 0) => { const g = { id: b64u(16).slice(0, 22), inv: b64u(32), L: b64u(32), m: [] }; clock += 1000;
    g.lid = (await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv), mtok: await sha(g.L), name: box() }, ip: `198.18.0.${gn++}` })).j.mid;
    for (let i = 0; i < joins; i++) g.m.push(await jn(g)); return g; };
  const mkOld = async () => { const g = { id: b64u(16).slice(0, 22), inv: b64u(32) }; clock += 1000; await call('POST', '/v1/crews', { body: { id: g.id, auth: await sha(g.inv) }, ip: `198.18.0.${gn++}` }); return g; };
  const jn = async (g, { inv = g.inv, ip = `198.18.1.${gn++ % 250}`, t = b64u(32) } = {}) => { clock += 1000; const x = await call('POST', at(g, 'join'), { body: { mtok: await sha(t), name: box() }, token: inv, ip }); return { t, mid: x.j && x.j.mid, status: x.status, j: x.j }; };
  const at = (g, p) => `/v1/crews/${g.id}/${p}`, send = (g, t, kind = 'chat', x = {}) => call('POST', at(g, kind), { body: { ...box(), ...x }, token: t });
  const seed = (g, kind, n, from, ts0, x = {}) => { const M = S(g.id).m, [pre, ix, c] = kind === 'posts' ? ['p:', 'ix:', 'n'] : ['c:', 'cx:', 'cn']; for (let i = 0; i < n; i++) { const ts = ts0 + i, id = `${from}s${i}`, k = `${pre}${String(ts).padStart(14, '0')}:${id}`; M.set(k, { id, ts, ...box(), del: null, from, ...x }); M.set(ix + id, k); } const m = M.get('meta'); M.set('meta', { ...m, [c]: (m[c] || 0) + n }); };

  // removing whoever flooded the group opens it again at once: for new members, and for what the others send
  { const g = await mk(1), f = []; for (let i = 0; i < 24; i++) f.push(await jn(g)); r = await jn(g); check('flood: past 25 new members an hour, the next one waits', r.status === 429, r);
    for (const kind of ['chat', 'posts']) for (let i = 0; i < 120; i++) { clock += 100; await send(g, f[i % 24].t, kind); }
    clock += 1000; const inv = b64u(32); r = await call('POST', at(g, 'members/remove'), { body: { mids: f.map(m => m.mid), auth: await sha(inv), inv: box() }, token: g.L }); check('flood: the leader takes them out', r.j.removed === 24, r);
    await env.CREW.get(g.id).alarm(); await env.CREW.get(g.id).alarm();   // (the sweep runs at once when a message is waiting to go out)
    r = await jn(g, { inv }); check('flood: a friend with the new link gets in at once', r.status === 201, r);
    let ok = 0; for (const kind of ['chat', 'posts']) for (let i = 0; i < 12; i++) { clock += 1000; if ((await send(g, g.L, kind)).status === 201) ok++; } check('flood: and what they sent no longer counts against the others', ok === 24, ok);
    const h = await mk(4); for (let i = 0; i < 120; i++) { clock += 100; await send(h, h.m[i % 4].t); } const i2 = b64u(32); await call('POST', at(h, `members/${h.m[0].mid}/remove`), { body: { auth: await sha(i2), inv: box() }, token: h.L });
    ok = 0; for (let i = 0; i < 12; i++) { clock += 1000; if ((await send(h, h.L)).status === 201) ok++; } check('flood: the same after taking out just one', ok === 12, ok);
    const w = await mk(1), ws = []; for (let i = 0; i < 20; i++) ws.push(await jn(w, { ip: '203.0.113.62' })); const i3 = b64u(32); await call('POST', at(w, 'members/remove'), { body: { mids: ws.map(m => m.mid), auth: await sha(i3), inv: box() }, token: w.L });
    r = await jn(w, { inv: i3, ip: '203.0.113.62' }); check('flood: a friend on the same wifi gets in with the new link too', r.status === 201, r);
    const l = await mk(5); for (let i = 0; i < 120; i++) { clock += 100; await send(l, l.m[i % 4].t); } for (const m of l.m.slice(0, 4)) await call('DELETE', at(l, 'members/me'), { token: m.t }); await call('POST', at(l, `members/${l.m[4].mid}/remove`), { body: { auth: await sha(b64u(32)), inv: box() }, token: l.L });
    ok = 0; for (let i = 0; i < 12; i++) { clock += 1000; if ((await send(l, l.L)).status === 201) ok++; } check('flood: nor does what those who left by themselves sent, once the leader takes someone out', ok === 12, ok); }

  // a group whose 120 an hour are used up still takes the first few from everyone else
  for (const kind of ['chat', 'posts']) { const g = await mk(4); for (let i = 0; i < 120; i++) { clock += 100; await send(g, g.m[i % 4].t, kind); }
    let ok = 0; for (let i = 0; i < 8; i++) { clock += 1000; const x = await send(g, g.L, kind); if (x.status === 201) ok++; else { r = x; break; } } check(`used up (${kind}): someone who has sent nothing can still send 5`, ok === 5 && r.status === 429, { ok, r }); }

  // one address can't use up a group's new members; the others behind it, and everyone else, still get in
  { const g = await mk(); let ok = 0; for (let i = 0; i < 24; i++) { r = await jn(g, { ip: '203.0.113.60' }); if (r.status === 201) ok++; } check('joins: 20 an hour from one address', ok === 20 && r.status === 429, { ok, r });
    r = await jn(g, { ip: '203.0.113.61' }); check('joins: a friend somewhere else still gets in', r.status === 201, r); clock += H; r = await jn(g, { ip: '203.0.113.60' }); check('joins: an hour later so does the next from there', r.status === 201, r);
    check('joins: no address is kept, not even its hash', !JSON.stringify([...S(g.id).m]).includes('203.0.113') && Object.keys(S(g.id).m.get('meta')).sort().join() === 'auth,created,jr,jt,lead,mk,mn,n,rev,v' && S(g.id).m.get('meta').jt.every(x => typeof x === 'number') && [...S(g.id).m].every(([k, v]) => k[0] !== 'm' || k === 'meta' || Object.keys(v).sort().join() === 'h,mid,name,ts'), S(g.id).m.get('meta')); }

  // somebody else's refused requests from the same address don't stop a phone the group knows
  { const g = await mk(), ip = '203.0.113.70', ask = (t, i = ip) => call('GET', at(g, 'posts?since=0'), { token: t, ip: i }); r = await ask(g.L); check('shared address: a phone reads its group', r.status === 200, r.status);
    let n = 0; for (let i = 0; i < 130; i++) if ((await ask(b64u(32))).status === 429) n++; check('shared address: junk from there is stopped after 120', n === 10, n);
    r = await ask(g.L); check('shared address: the phone still reads its group', r.status === 200, r.status); r = await call('POST', at(g, 'live'), { body: box(), token: g.L, ip }); check('shared address: and shares its position', r.status === 200, r.status);
    const x = await mk(1); await ask(g.L, '203.0.113.71'); const m = x.m[0]; await call('GET', at(x, 'posts'), { token: m.t, ip: '203.0.113.71' }); await call('POST', at(x, `members/${m.mid}/remove`), { body: { auth: await sha(b64u(32)), inv: box() }, token: x.L });
    const st = []; for (let i = 0; i < 3; i++) st.push((await call('GET', at(x, 'posts'), { token: m.t, ip })).status); check('shared address: one that was taken out isn’t known any more', st.join() === '401,429,429', st);
    clock += H + 1000; for (let i = 0; i < 121; i++) await ask(b64u(32)); r = await ask(g.L); check('shared address: a phone is known for an hour after its last visit', r.status === 429, r.status); }

  // removed by the list the leader was looking at: when it has changed since, the leader hears so and nothing happens
  { const g = await mk(2); const rev = (await call('GET', at(g, 'members'), { token: g.L })).j.rev, late = await jn(g), inv = b64u(32), b = { mids: [g.m[0].mid], auth: await sha(inv), inv: box() };
    r = await call('POST', at(g, 'members/remove'), { body: { ...b, rev }, token: g.L }); check('the list changed: nobody is removed, and nobody gets the new invite', r.status === 409 && r.j.error === 'changed' && ks(g.id, 'm:').length === 4 && !S(g.id).m.get('meta').inv, r);
    r = await call('POST', at(g, `members/${g.m[0].mid}/remove`), { body: { auth: b.auth, inv: b.inv, rev }, token: g.L }); check('the list changed: the same for a single one', r.status === 409 && ks(g.id, 'm:').length === 4, r);
    r = await call('POST', at(g, 'members/remove'), { body: { ...b, mids: [...b.mids, late.mid], rev: rev + 1 }, token: g.L }); check('the list is the current one: removed', r.status === 200 && r.j.removed === 2 && r.j.rev === rev + 2, r);
    const h = await mk(2), v = (await call('GET', at(h, 'members'), { token: h.L })).j.rev; for (let i = 0; i < 3; i++) await call('POST', at(h, 'members/me/name'), { body: { name: box() }, token: h.m[0].t }); await call('DELETE', at(h, 'members/me'), { token: h.m[1].t });
    r = await call('POST', at(h, 'members/remove'), { body: { mids: [h.m[0].mid], auth: await sha(b64u(32)), inv: box(), rev: v }, token: h.L }); check('the list changed only by a new name or someone leaving: still removed, so nobody can dodge it by renaming', r.status === 200 && r.j.removed === 1, r); }

  // who sent when: for the hour the limits need it, and no longer than the next daily sweep
  { const g = await mk(1); for (let i = 0; i < 3; i++) { const p = await send(g, g.m[0].t, 'posts', { del: await sha('q' + i) }); clock += 1000; await call('DELETE', at(g, `posts/${p.j.id}`), { token: g.m[0].t, del: 'q' + i }); }
    check('who sent when: kept for the limits', S(g.id).m.get('rl').p.length === 3, S(g.id).m.get('rl')); clock += D; await env.CREW.get(g.id).alarm(); check('who sent when: gone with the daily sweep', !S(g.id).m.has('rl'), S(g.id).m.get('rl')); }

  // an old group (no members, read with its invite) isn't idle while it's read, and doesn't go when the one phone that took its lead leaves
  { const g = await mkOld(); for (let i = 0; i < 19; i++) { clock += 10 * D; await env.CREW.get(g.id).alarm(); r = await call('GET', at(g, 'posts?since=0'), { token: g.inv }); } check('old group: read every 10 days, it is there after 190', r.status === 200, r.status);
    const a = await jn(g); await call('POST', at(g, 'claim'), { token: a.t }); await send(g, a.t, 'posts'); await call('DELETE', at(g, 'members/me'), { token: a.t });
    const b = await jn(g); r = await call('GET', at(g, 'posts?since=0'), { token: b.t }); check('old group: its only member led it and left: the others still get in', b.status === 201 && r.status === 200 && r.j.posts.length === 1, [b.status, r.status]);
    // the same for a group the version before this one let someone take the lead of (nothing in it says so): not when its maker is or was a member
    for (const [was, want] of [['old', 201], ['made', 401]]) { const o = was === 'old' ? await mkOld() : await mk(), x = was === 'old' ? await jn(o) : { t: o.L }; if (was === 'old') await call('POST', at(o, 'claim'), { token: x.t });
      { const M = { ...S(o.id).m.get('meta') }; delete M.old; delete M.mk; delete M.seen; S(o.id).m.set('meta', M); } await call('DELETE', at(o, 'members/me'), { token: x.t }); r = await jn(o); check(`before this version (${was}): after the last member left, the link ${want === 201 ? 'still lets the others in' : 'opens nothing'}`, r.status === want, r); }
    { const o = await mkOld(), x = await jn(o), y = await jn(o); await call('POST', at(o, 'claim'), { token: x.t }); await call('POST', at(o, `members/${y.mid}/remove`), { body: { auth: await sha(b64u(32)), inv: box() }, token: x.t }); await call('DELETE', at(o, 'members/me'), { token: x.t });
      check('old group: once its link was replaced, the last one leaving empties it like any other', S(o.id).m.size === 1 && !!S(o.id).m.get('meta').ended, [...S(o.id).m.keys()]); }
    // its last member checked in for 200 days, posted nothing and left: the 180 days count from then
    { const o = await mkOld(), x = await jn(o); await call('POST', at(o, 'claim'), { token: x.t }); for (let i = 0; i < 20; i++) { clock += 10 * D; await env.CREW.get(o.id).alarm(); await call('GET', at(o, 'posts?since=0'), { token: x.t }); }
      await call('DELETE', at(o, 'members/me'), { token: x.t }); clock += D; await env.CREW.get(o.id).alarm(); r = await jn(o); check('old group: 180 quiet days count from when the last member left', r.status === 201, r);
      const q = await mkOld(), y = await jn(q), z = await jn(q); await call('POST', at(q, 'claim'), { token: y.t }); await call('POST', at(q, `members/${z.mid}/remove`), { body: { auth: await sha(b64u(32)), inv: box() }, token: y.t });
      { const M = { ...S(q.id).m.get('meta') }; delete M.old; delete M.mk; S(q.id).m.set('meta', M); } await call('DELETE', at(q, 'members/me'), { token: y.t }); check('before this version (link replaced): the last one leaving empties it', !!S(q.id).m.get('meta').ended, S(q.id).m.get('meta')); }
    const n = await mkOld(); clock += 100 * D; S(n.id).alarm = null; r = await call('GET', at(n, 'posts?since=0'), { token: n.inv }); check('old group: made 100 days ago and never posted in, it isn’t idle yet', r.status === 200 && S(n.id).m.has('meta'), r); }

  // the first hour of this version counts what was sent just before it
  { const g = await mk(1), m = g.m[0]; seed(g, 'chat', 30, m.mid, clock - 1000); seed(g, 'posts', 30, m.mid, clock - 1000); S(g.id).m.delete('rl'); clock += 1000; const a = await send(g, m.t), b = await send(g, m.t, 'posts'); check('limits: what was sent before this version counts too', a.status === 429 && b.status === 429, [a.status, b.status]); }

  // the same delete token is the same message for an hour, not for ever
  { const g = await mk(1), del = await sha('again'), a = await send(g, g.m[0].t, 'chat', { del }); clock += H + 1000; r = await send(g, g.m[0].t, 'chat', { del }); check('again: more than an hour later it is a new one', r.status === 201 && r.j.id !== a.j.id, r); }

  // a full group: what someone no longer in it left goes first; room is made 50 at a time
  { const g = await mk(2), [a, b] = g.m; seed(g, 'posts', 1500, a.mid, clock); seed(g, 'posts', 500, b.mid, clock + 5000); await call('DELETE', at(g, 'members/me'), { token: b.t }); clock += 2 * H; r = await send(g, g.L, 'posts');
    const left = who => [...S(g.id).m.entries()].filter(([k, v]) => k.startsWith('p:') && v.from === who).length; check('full: what someone who left had sent goes first, 50 at a time', r.status === 201 && left(a.mid) === 1500 && left(b.mid) === 449, [left(a.mid), left(b.mid)]); }

  // the key's object not answering, or failing: groups go on, it isn't asked again for a minute, and no counter gets a guessable name
  { const g = await mk(); let asks = 0, mode = 'hang'; const K = { idFromName: n => n, get: () => ({ fetch: () => { asks++; return mode === 'hang' ? new Promise(() => {}) : Promise.reject(new Error('down')); } }) };
    const G = { objs: [], idFromName: n => { G.objs.push(n); return n; }, get: i => env.GATE.get(i) };
    for (mode of ['hang', 'throw']) { const e2 = { ...env, GATE: G, KEYS: { ...K } }, go = () => worker.fetch(new Request('https://api.example' + at(g, 'posts?since=0'), { headers: { Authorization: 'Bearer ' + g.L, 'CF-Connecting-IP': '203.0.113.80' } }), e2); asks = 0; const t0 = performance.now();
      const st = []; for (let i = 0; i < 20; i++) { clock += 1000; st.push(await Promise.race([go().then(x => x.status), new Promise(z => setTimeout(() => z('no answer'), 2500))])); } const ms = performance.now() - t0;
      check(`key object (${mode}): groups go on`, st.every(x => x === 200) && ms < 2400, [st.slice(0, 3), ms]); check(`key object (${mode}): asked once, not with every request`, asks === 1, asks);
      await worker.fetch(new Request('https://api.example/v1/crews', { method: 'POST', body: JSON.stringify({ id: b64u(16).slice(0, 22), auth: await sha(b64u(8)) }), headers: { 'CF-Connecting-IP': '203.0.113.80' } }), e2); }
    { let n = 0, real = null; const late = [], e2 = { ...env, KEYS: { idFromName: x => x, get: i => ({ fetch: async (...a) => { n++; const x = await env.KEYS.get(i).fetch(...a); await new Promise(z => setTimeout(z, 1150)); return x; } }) } }, go = () => worker.fetch(new Request('https://api.example' + at(g, 'posts?since=0'), { headers: { Authorization: 'Bearer ' + g.L } }), e2, { waitUntil: p => late.push(p) });
      await go(); await Promise.all(late); const t0 = performance.now(); clock += 61e3; await go(); await go(); check('key object (slow): its late answer still counts, so it isn’t waited for again', n === 1 && late.length === 1 && performance.now() - t0 < 500, [n, performance.now() - t0]); }
    const day = new Date(clock).toISOString().slice(0, 10), guess = await sha(`203.0.113.80|${day}|sfc-gate`); check('key object: the counter’s name still can’t be worked out', G.objs.length === 2 && !G.objs.includes(guess), G.objs); }
}

let made = 0;   // 20 new crews a day per address
for (let i = 0; i < 25; i++) { const x = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth }, ip: '198.51.100.9' }); if (x.status === 201) made++; else break; }
check('daily new-crew limit per address', made === 20, made);
r = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth }, ip: '198.51.100.10' }); check('another address can still make one', r.status === 201, r);

Date.now = realNow;
console.log(fails ? `FAILED: ${fails}` : 'ALL PASS');
process.exit(fails ? 1 : 0);
