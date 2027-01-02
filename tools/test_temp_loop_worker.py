"""Check mutable map data and dated history offline with Python and Node 18+."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


CHECK = r"""
'use strict';
const vm = require('node:vm');
const assert = require('node:assert/strict');
const location = new URL('https://history.invalid/trial/sw.js');
const root = 'data/temp-loop/';
const worker = new vm.Script(SOURCE, {filename: 'sw.js'});
const calls = [];
const stores = new Map();
function key(input, opts = {}) {
  const u = new URL(input.url || input, location);
  if (opts.ignoreSearch) u.search = '';
  return u.href;
}
function memoryCache() {
  const rows = new Map();
  return {
    async put(req, response) { rows.set(key(req), response.clone()); },
    async delete(req) { return rows.delete(key(req)); },
    async keys() { return [...rows.keys()].map(url => new Request(url)); },
    async match(req, opts) {
      for (const [url, response] of rows)
        if (key(url, opts) === key(req, opts)) return response.clone();
    },
  };
}
const caches = {
  async keys() { return [...stores.keys()]; },
  async has(name) { return stores.has(name); },
  async delete(name) { return stores.delete(name); },
  async open(name) {
    if (!stores.has(name)) stores.set(name, memoryCache());
    return stores.get(name);
  },
  async match(req, opts) {
    for (const cache of stores.values()) {
      const hit = await cache.match(req, opts);
      if (hit) return hit;
    }
  },
};

function index(region, day) {
  const date = '2026-12-' + day;
  return {v:1, region, missing:[], days:[{
    day:date, file:date + '.' + String(day).repeat(8) + '.json', bytes:123,
    sourceBuilt:date + 'T20:00:00+00:00'
  }]};
}
const json = value => Response.json(value);
const down = () => { throw new TypeError('synthetic offline'); };
const busy = () => new Response('synthetic unavailable', {status:503});
const error500 = () => new Response('synthetic error', {status:500});
const login = () => new Response('<html>Sign in</html>', {headers:{'Content-Type':'text/html'}});
const cut = () => new Response('{"v":1,"days":[', {headers:{'Content-Type':'application/json'}});

// A fresh VM for each request shares only CacheStorage. No host fetch, module
// loader, process, clients or network API is exposed to the worker.
async function request(url, reply, timers = []) {
  let handler, answer;
  const waits = [], start = calls.length;
  const scope = {
    location, caches, URL, Request, Response, Headers, TextDecoder, Uint8Array,
    setTimeout(fn, ms) { timers.push(ms); return setTimeout(fn, ms); },
    clearTimeout, AbortController,
    addEventListener(type, fn) {
      if (type === 'fetch') {
        assert.equal(handler, undefined);
        handler = fn;
      }
    },
    async fetch(input, options) {
      const method = options?.method || input.method || 'GET';
      calls.push([method, key(input)]);
      if (method !== 'GET' || key(input) !== url || calls.length !== start + 1)
        throw new Error('unexpected synthetic fetch');
      return reply();
    },
  };
  scope.self = scope;
  worker.runInNewContext(scope, {timeout:2000});
  assert.equal(typeof handler, 'function', 'missing worker fetch listener');
  handler({
    request:new Request(url, {cache:'no-cache'}),
    respondWith(value) {
      assert.equal(answer, undefined, 'respondWith called twice');
      answer = Promise.resolve(value);
    },
    waitUntil(value) { waits.push(Promise.resolve(value)); },
  });
  assert.ok(answer, 'worker did not handle the file');
  const response = await answer;
  // Record the response chosen for this request, even if a background write
  // has completed by the time the cache is inspected.
  for (let i = 0; i < waits.length; i++) await waits[i];
  assert.deepEqual(calls.slice(start), [['GET', url]], 'expected exactly one stub GET');
  assert.ok(response instanceof Response);
  return response;
}

// The moment a new version takes over.
async function activate() {
  let handler; const waits = [];
  const scope = {location, caches, URL, Request, Response, Headers, TextDecoder, Uint8Array, setTimeout, clearTimeout, AbortController,
    addEventListener(type, fn) { if (type === 'activate') handler = fn; }, clients:{async claim() {}},
    async fetch() { throw new Error('an update asked the network for saved days'); }};
  scope.self = scope;
  worker.runInNewContext(scope, {timeout:2000});
  handler({waitUntil(value) { waits.push(value); }});
  await Promise.all(waits);
}

async function check(region) {
  const url = new URL(root + region + '/index.json', location).href;
  for (const fail of [down, busy]) {
    const r = await request(url, fail);
    assert.equal(r.ok, false, 'cold failure must not invent history');
    assert.equal(r.headers.has('X-SFC-Saved'), false, 'cold failure claimed a saved copy');
    assert.equal(await caches.match(url), undefined, 'failure polluted the cache');
  }
  console.log('PASS', region, 'cold offline and 503');

  // A preexisting entry makes a cache-first reply observably wrong even if
  // the background download would eventually replace it.
  await (await caches.open('sfc-data')).put(url, json(index(region, 10)));
  for (const day of [11, 12]) {
    const current = index(region, day);
    const online = await request(url, () => json(current));
    assert.equal(online.status, 200);
    assert.equal(online.headers.has('X-SFC-Saved'), false, 'fresh index marked saved');
    assert.deepEqual(await online.json(), current, 'online returned a stale index');
    const kept = await caches.match(url);
    assert.ok(kept, 'current index not stored');
    assert.deepEqual(await kept.json(), current, 'wrong saved index');
    console.log('PASS', region, 'online day', day);
    for (const fail of [down, busy, cut, down]) {
      const fallback = await request(url, fail);
      assert.equal(fallback.status, 200, 'lost last good index');
      assert.equal(fallback.headers.get('X-SFC-Saved'), '1', 'unmarked fallback');
      assert.deepEqual(await fallback.json(), current, 'fallback changed history');
      assert.deepEqual(await (await caches.match(url)).json(), current, 'failed reply replaced good index');
    }
    console.log('PASS', region, 'last good day', day, 'after offline, 503, truncated JSON, offline');
  }
}

(async () => {
  for (const region of ['main', 'baja']) {
    try { await check(region); }
    catch (error) { console.error('FAIL', region, error); process.exitCode = 1; }
  }
  // Prior workers could leave an older answer in the installed shell.
  // A background update is too late for the first connected opening.
  const paths = [root + 'color/index.json', root + 'color-baja/index.json', 'data/sea-height.json', 'data/daypass-baja.json',
    'data/fine/main.json', ...['0-0','0-1','1-0','1-1'].map(id => 'data/fine/baja-' + id + '.json')];
  const shell = await caches.open(SOURCE.match(/sfc-shell-v\d+/)[0]);
  await shell.put(new URL('sfc-set.json', location), json({n:1, at:1, ok:1}));
  const data = await caches.open('sfc-data');
  for (const path of paths) {
    try {
      const url = new URL(path, location).href;
      await shell.put(url, json({day:10}));
      const timers = [];
      const fresh = await request(url, () => json({day:11}), timers);
      assert.deepEqual(await fresh.json(), {day:11}, 'first online opening used yesterday');
      assert.equal(fresh.headers.has('X-SFC-Saved'), false);
      assert.equal(timers[0], 9000, 'wrong first wait');
      for (const fail of [down, error500, cut, login, down]) {
        const r = await request(url, fail);
        assert.equal(r.status, 200, fail.name);
        assert.equal(r.headers.get('X-SFC-Saved'), '1', fail.name);
        assert.deepEqual(await r.json(), {day:11}, fail.name);
        assert.deepEqual(await (await data.match(url)).json(), {day:11}, fail.name);
      }
      console.log('PASS', path, 'online, saved after offline, 500, cut, login, offline');
    } catch (error) { console.error('FAIL', path, error); process.exitCode = 1; }
  }
  // A dated file still answers immediately from the cache.
  for (const region of ['main', 'baja', 'color', 'color-baja']) {
    const url = new URL(root + region + '/' + index(region, 10).days[0].file, location).href;
    await shell.put(url, json({from:'cache'}));
    const dated = await request(url, () => json({from:'network'}));
    assert.deepEqual(await dated.json(), {from:'cache'}, 'changed dated file routing: ' + region);
    console.log('PASS', region, 'dated file stays cache-first');
  }
  // A private chart may stay on this phone. A no-store reply may never replace a saved list or day.
  const policy = (value, control) => () => Response.json(value, {headers:{'Cache-Control':control}});
  for (const region of ['main', 'baja', 'color', 'color-baja']) {
    const dir = new URL(root + region + '/', location);
    const list = new URL('index.json', dir).href;
    const file = day => new URL(index(region, day).days[0].file, dir).href;
    try {
      await request(list, policy(index(region, 14), 'private'));
      assert.deepEqual(await (await request(list, policy(index(region, 15), 'private, No-Store'))).json(), index(region, 15));
      assert.deepEqual(await (await request(list, down)).json(), index(region, 14), 'no-store list replaced the saved one');
      await request(file(14), policy({day:14}, 'private'));
      assert.deepEqual(await (await request(file(14), down)).json(), {day:14}, 'lost private day');
      await request(file(15), policy({day:15}, 'private, no-store'));
      assert.equal(await caches.match(file(15)), undefined, 'stored a no-store day');
      assert.equal((await request(file(15), down)).ok, false);
      console.log('PASS', region, 'private and no-store');
    } catch (error) { console.error('FAIL', region, error); process.exitCode = 1; }
  }
  for (const path of ['data/other.json', root + 'main/other.json', root + 'other/' + index('main', 14).days[0].file]) {
    const url = new URL(path, location).href;
    await request(url, policy({day:14}, 'private'));
    assert.equal(await caches.match(url), undefined, 'saved an unrelated private reply');
  }
  // Without a shell the current file must still survive loss of signal.
  stores.clear();
  for (const path of paths) {
    const url = new URL(path, location).href;
    await request(url, () => json({day:12}));
    const offline = await request(url, down);
    assert.equal(offline.headers.get('X-SFC-Saved'), '1', path);
    assert.deepEqual(await offline.json(), {day:12}, path);
  }
  console.log('PASS', paths.length, 'files without an installed shell');
  console.log('Synthetic fetch calls:', calls.length);
  // An update must not take away the saved days: last night's were opened at home, and the new version arrives at the dock.
  for (const how of ['as usual', 'on a full phone', 'cut short']) try {
    stores.clear();
    const now = await caches.open(SOURCE.match(/sfc-shell-v\d+/)[0]), was = await caches.open('sfc-shell-v1'), kept = await caches.open('sfc-data');
    await now.put(new URL('sfc-set.json', location), json({n:1, at:1, ok:1}));
    await was.put(new URL('app.js', location), json({old:true}));
    const list = {}, name = (region, day) => new URL(root + region + '/' + index(region, day).days[0].file, location).href;
    for (const region of ['main', 'baja', 'color', 'color-baja']) {
      list[region] = index(region, 11); list[region].days.push(...index(region, 12).days);
      await kept.put(new URL(root + region + '/index.json', location), json(list[region]));
      for (const day of [10, 11, 12]) await was.put(name(region, day), json({region, day}));
    }
    await now.put(name('main', 12), json({newer:true}));
    if (how === 'on a full phone') for (const cache of stores.values()) cache.put = async () => { throw new Error('QuotaExceededError'); };
    if (how === 'cut short') { const gone = was.delete; let n = 0; was.delete = async req => { if (++n > 2) throw new Error('the phone closed the app'); return gone(req); }; }
    await activate();
    if (how !== 'cut short') assert.equal(await was.match(new URL('app.js', location)), undefined, 'the old version stayed on the phone');
    assert.equal(await now.match(new URL('app.js', location)), undefined, 'an old file of the app came along');
    for (const region of Object.keys(list)) {
      const r = await request(name(region, 11), down);
      assert.deepEqual(r.ok && await r.json(), {region, day:11}, region + ': a saved day was lost in the update');
      if (how !== 'cut short') assert.equal(await caches.match(name(region, 10)), undefined, region + ': a day the list no longer has stayed');
    }
    assert.deepEqual(await (await now.match(name('main', 12))).json(), {newer:true}, 'a saved day replaced one of the version in use');
    if (how === 'as usual') {   // the next update: days the list has dropped go, and the empty cache with them
      for (const region of Object.keys(list)) await kept.put(new URL(root + region + '/index.json', location), json(index(region, 13)));
      await activate(); assert.equal(await caches.has('sfc-shell-v1'), false, 'an old version without any saved day stayed');
    }
    console.log('PASS the saved days outlive an update,', how);
  } catch (error) { console.error('FAIL saved days and an update,', how, error); process.exitCode = 1; }
})().catch(error => { console.error(error); process.exitCode = 1; });
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default = Path(os.path.abspath(__file__)).parents[1] / "web" / "sw.js"
    # The gate supplies its fixture server URL. This simulation uses no server.
    parser.add_argument("fixture_url", nargs="?", help=argparse.SUPPRESS)
    parser.add_argument("--worker", type=Path, default=default)
    args = parser.parse_args()
    if args.worker.name not in {"sw.js", "baseSW.js"} or not args.worker.is_file():
        parser.error("Expected a local sw.js or baseSW.js")
    node = shutil.which("node")
    if not node:
        parser.error("Requires an installed Node 18+ with Web Response support")
    source = args.worker.read_text(encoding="utf-8-sig")
    program = "const SOURCE = " + json.dumps(source) + ";\n" + CHECK
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    try:
        return subprocess.run([node, "-"], input=program, encoding="utf-8",
                              env=env, timeout=25, check=False).returncode
    except subprocess.TimeoutExpired:
        print("INCOMPLETE: worker did not settle within 25 seconds", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
