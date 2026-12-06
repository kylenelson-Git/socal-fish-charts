// Crew server test, run in Node with a stand-in for Cloudflare's Durable Objects (no account or wrangler needed):
//   node tools/test_crew_server.mjs
// Checks: health, making a crew (and that a second maker can't take its id), posting and reading with the access token only,
// wrong or missing tokens refused, deleting only with the post's own delete token, size and rate limits, 30-day expiry, the daily
// new-crew limit per address, CORS on every answer.
import worker, { Crew, Gate } from '../server/src/index.js';

let fails = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' ' + JSON.stringify(detail)}`); if (!ok) fails++; };

class Storage {   // the key-value calls the code uses, kept in sorted order like the real thing
  constructor() { this.m = new Map(); this.alarm = null; }
  async get(k) { return Array.isArray(k) ? new Map(k.filter(x => this.m.has(x)).map(x => [x, structuredClone(this.m.get(x))])) : structuredClone(this.m.get(k)); }
  async put(k, v) { if (typeof k === 'object') { for (const [a, b] of Object.entries(k)) this.m.set(a, structuredClone(b)); } else this.m.set(k, structuredClone(v)); }
  async delete(k) { let n = 0; for (const x of [].concat(k)) n += this.m.delete(x) ? 1 : 0; return Array.isArray(k) ? n : n > 0; }
  async deleteAll() { this.m.clear(); }
  async list({ prefix = '', start, end, limit } = {}) {
    const ks = [...this.m.keys()].filter(k => k.startsWith(prefix) && (start == null || k >= start) && (end == null || k < end)).sort();
    return new Map(ks.slice(0, limit ?? ks.length).map(k => [k, structuredClone(this.m.get(k))]));
  }
  async setAlarm(t) { this.alarm = t; }
}
function namespace(Cls) {
  const objs = new Map();
  return {
    objs, idFromName: n => n,
    get: id => { if (!objs.has(id)) { const st = new Storage(); objs.set(id, { o: new Cls({ storage: st }, {}), st }); } const { o } = objs.get(id);
      return { fetch: (u, init) => o.fetch(new Request(u, init)) }; },
  };
}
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
const meta = env.CREW.objs.get(id).st.m.get('meta');
check('server keeps no key or text', meta && Object.keys(meta).sort().join() === 'auth,created,last,n' && meta.n === 1, meta);

let made = 0;   // 20 new crews a day per address
for (let i = 0; i < 25; i++) { const x = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth }, ip: '198.51.100.9' }); if (x.status === 201) made++; else break; }
check('daily new-crew limit per address', made === 20, made);
r = await call('POST', '/v1/crews', { body: { id: b64u(16).slice(0, 22), auth }, ip: '198.51.100.10' }); check('another address can still make one', r.status === 201, r);

Date.now = realNow;
console.log(fails ? `FAILED: ${fails}` : 'ALL PASS');
process.exit(fails ? 1 : 0);
