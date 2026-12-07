// The group server (server/src/index.js) on this computer, for the app's tests: in-memory stand-ins for Cloudflare's objects.
//   node tools/crew_dev_server.mjs [port]        (default 8788)
// GET /__dump shows everything it stores, so tests can check it holds nothing readable; GET /__clock?days=N moves its clock ahead.
import http from 'node:http';
import worker, { Crew, Gate } from '../server/src/index.js';
import { namespace } from './do_standin.mjs';
const env = { CREW: namespace(Crew), GATE: namespace(Gate) };
const port = +process.argv[2] || 8788, PASS = ['authorization', 'content-type', 'x-delete-token'];
const realNow = Date.now; let skew = 0; Date.now = () => realNow() + skew;   // GET /__clock?days=15 moves the server's clock ahead, for tests of things that take weeks
http.createServer(async (req, res) => {
  try {
    if (req.url.startsWith('/__clock')) { skew += (+new URL(req.url, 'http://x').searchParams.get('days') || 0) * 864e5; res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ skewDays: skew / 864e5 })); return; }
    if (req.url === '/__dump') {
      const out = {}; for (const [id, { st }] of env.CREW.objs) out[id] = Object.fromEntries(st.m);
      res.writeHead(200, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(out)); return;
    }
    const chunks = []; for await (const c of req) chunks.push(c);
    const headers = { 'CF-Connecting-IP': '203.0.113.' + (1 + (port % 200)) };
    for (const h of PASS) if (req.headers[h]) headers[h] = req.headers[h];
    const r = await worker.fetch(new Request('https://api.local' + req.url, { method: req.method, headers, body: ['GET', 'HEAD', 'OPTIONS', 'DELETE'].includes(req.method) ? undefined : Buffer.concat(chunks) }), env);
    res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer()));
  } catch (e) { res.writeHead(500); res.end(String(e)); }
}).listen(port, '127.0.0.1', () => console.log(`group server on http://127.0.0.1:${port}`));
