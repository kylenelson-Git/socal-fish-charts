// Crew server test, run in Node with a stand-in for Cloudflare's Durable Objects (no account or wrangler needed):
//   node tools/test_crew_server.mjs
// v3: live location (members only, scrambled, memory only, the newest per member, 20 minutes, dropped on stop, leave or removal).
// Checks: health, making a crew (and that a second maker can't take its id), posting and reading with the access token only,
// wrong or missing tokens refused, deleting only with the post's own delete token, size and rate limits, 30-day expiry, the daily
// new-crew limit per address, CORS on every answer. v2: members with their own tokens, the maker leads, only the leader removes
// people (which replaces the invite) or hands over the lead, the leader deletes any post, leaving passes the lead on, and a group of
// the old kind reads with its invite until a member takes the lead.
import worker, { Crew, Gate } from '../server/src/index.js';
import { namespace } from './do_standin.mjs';

let fails = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' ' + JSON.stringify(detail)}`); if (!ok) fails++; };

const env = { CREW: namespace(Crew), GATE: namespace(Gate) };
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
check('hourly limit', limited === 120, limited);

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
  check('sweep stops when nothing is left', o.st.alarm == null, o.st.alarm);
  r = await call('POST', `/v1/crews/${id}/posts`, { body: { ct: b64u(40), iv: b64u(12) }, token }); check('posting after a sweep', r.status === 201, r); }
const meta = env.CREW.objs.get(id).st.m.get('meta');
check('server keeps no key or text', meta && Object.keys(meta).sort().join() === 'auth,created,last,n' && meta.n === 1, meta);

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
  r = await call('GET', '/v1/health'); check('live: health says v3', r.j.v === 3, r);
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

let made = 0;   // 20 new crews a day per address
for (let i = 0; i < 25; i++) { const x = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth }, ip: '198.51.100.9' }); if (x.status === 201) made++; else break; }
check('daily new-crew limit per address', made === 20, made);
r = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth }, ip: '198.51.100.10' }); check('another address can still make one', r.status === 201, r);

Date.now = realNow;
console.log(fails ? `FAILED: ${fails}` : 'ALL PASS');
process.exit(fails ? 1 : 0);
