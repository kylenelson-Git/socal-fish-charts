// The group server (server/src/index.js) on this computer, for the app's tests: in-memory stand-ins for Cloudflare's objects.
//   node tools/crew_dev_server.mjs [port]        (default 8788)
// GET /__dump shows everything it stores, so tests can check it holds nothing readable; GET /__clock?days=N moves its clock ahead.
// v0.23: alarms go off by themselves (every 200 ms it fires the ones that are due, as Cloudflare would), and a stand-in push
// service lives here too: phones in the tests subscribe with http://127.0.0.1:<port>/__push/<name>, the server's pushes land
// there, and GET /__pushes hands them over (and forgets them), each { path, headers, body: base64 }.
import http from 'node:http';
import worker, { Crew, Gate, Keys } from '../server/src/index.js';
import { namespace } from './do_standin.mjs';
const port = +process.argv[2] || 8788, PASS = ['authorization', 'content-type', 'x-delete-token'];
const env = { PUSH_DEV_HOSTS: `127.0.0.1:${port}` }; Object.assign(env, { CREW: namespace(Crew, env), GATE: namespace(Gate, env), KEYS: namespace(Keys, env) });
const realNow = Date.now; let skew = 0; Date.now = () => realNow() + skew;   // GET /__clock?days=15 moves the server's clock ahead, for tests of things that take weeks
let pushes = [], busy = false;
setInterval(async () => {   // alarms that are due
  if (busy) return; busy = true;
  try { for (const [id, { st }] of env.CREW.objs) if (st.alarm != null && st.alarm <= Date.now()) await env.CREW.get(id).alarm().catch(() => {}); } finally { busy = false; }
}, 200);
const send = (res, code, body) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(body)); };
const server = http.createServer(async (req, res) => {
  try {
    if (req.url.startsWith('/__clock')) { skew += (+new URL(req.url, 'http://x').searchParams.get('days') || 0) * 864e5; send(res, 200, { skewDays: skew / 864e5 }); return; }
    if (req.url === '/__dump') {
      const out = {}; for (const [id, { st }] of env.CREW.objs) out[id] = Object.fromEntries(st.m);
      send(res, 200, out); return;
    }
    const chunks = []; for await (const c of req) chunks.push(c);
    if (req.url.startsWith('/__push/')) { pushes.push({ path: req.url, headers: req.headers, body: Buffer.concat(chunks).toString('base64') }); res.writeHead(201); res.end(); return; }
    if (req.url === '/__pushes') { const p = pushes; pushes = []; send(res, 200, p); return; }
    const headers = { 'CF-Connecting-IP': '203.0.113.' + (1 + (port % 200)) };
    for (const h of PASS) if (req.headers[h]) headers[h] = req.headers[h];
    const r = await worker.fetch(new Request('https://api.local' + req.url, { method: req.method, headers, body: ['GET', 'HEAD', 'OPTIONS', 'DELETE'].includes(req.method) ? undefined : Buffer.concat(chunks) }), env);
    res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer()));
  } catch (e) { res.writeHead(500); res.end(String(e)); }
});
// Node closes a connection that was idle for 5 seconds. A test's next call could go out on it at that very moment: ECONNRESET, no answer for the page, and the
// test waited until its time ran out (test_v230_chat.py, Dec 26, 2026). Here connections stay open until the server stops.
server.keepAliveTimeout = 0;
server.listen(port, '127.0.0.1', () => console.log(`group server on http://127.0.0.1:${port}`));
