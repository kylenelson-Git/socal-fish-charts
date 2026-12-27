// node tools/test_chart_store.mjs (Node 18+). Exercise sw.js with in-memory storage and invented charts.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import { test } from 'node:test';

const source = readFileSync(new URL('../web/sw.js', import.meta.url), 'utf8');
const location = new URL('https://example.test/charts/sw.js');
const url = q => new URL(q.url || q, location).href;
const path = 'data/app.json', data = 'sfc-data';
const older = { built: '2026-05-01T11:00Z', day: '2026-04-30' };
const newer = { built: '2026-05-01T06:00-07:00', day: '2026-05-01' };
const response = chart => new Response(JSON.stringify(chart));

function phone() {
  const stores = new Map();
  const caches = {
    keys: async () => [...stores.keys()],
    has: async k => stores.has(k),
    delete: async k => stores.delete(k),
    async match(q, options) {
      for (const c of stores.values()) {
        const hit = await c.match(q, options);
        if (hit) return hit;
      }
    },
    async open(k) {
      if (!stores.has(k)) {
        const files = new Map();
        const keys = (q, opts) => [...files.keys()].filter(f => !q || (opts?.ignoreSearch
          ? f.split('?')[0] === url(q).split('?')[0] : f === url(q)));
        stores.set(k, {
          keys: async (q, opts) => keys(q, opts).map(f => new Request(f)),
          matchAll: async (q, opts) => keys(q, opts).map(f => files.get(f).clone()),
          async match(q, opts) { return files.get(keys(q, opts)[0])?.clone(); },
          async delete(q, opts) { return keys(q, opts).map(f => files.delete(f)).some(Boolean); },
          async put(q, r) {
            if (caches.full) throw new Error('store full');
            if (caches.beforePut) await caches.beforePut();
            files.set(url(q), new Response(await r.arrayBuffer(), { headers: r.headers }));
          }
        });
      }
      return stores.get(k);
    }
  };

  function worker() {
    const listeners = {}, self = { addEventListener: (name, fn) => listeners[name] = fn, clients: { claim() {} } };
    const answers = new Map();
    runInNewContext(source, { self, location, caches, Request, Response, Headers, URL, TextDecoder,
      setTimeout, clearTimeout, fetch: async req => {
        const answer = answers.get(req);
        if (!answer) throw new Error('offline');
        return response(await answer);
      } });
    async function get(answer, search = '', clientId = 'a') {
      const request = new Request(url(path + search)), work = [];
      answers.set(request, answer);
      let result;
      listeners.fetch({ request, clientId, respondWith: p => result = p, waitUntil: p => work.push(p) });
      const r = await result;
      for (const p of work) await p;
      assert.equal(r.headers.get('X-SFC-Saved'), answer ? null : '1');
      return r.json();
    }
    return { get, activate: () => new Promise(resolve => listeners.activate({ waitUntil: resolve })) };
  }
  return { caches, worker, seed: async (k, file, body) => (await caches.open(k)).put(file, response(body)),
    reopen: () => worker().get(null, '?reopen') };
}

for (const first of [older, newer]) test('two tabs, network first returns ' + first.built, async () => {
  const { worker, reopen } = phone(), { get } = worker();
  let finish;
  const pending = get(new Promise(resolve => finish = resolve), '', 'a');
  await get(first, '', 'b');
  finish(first === older ? newer : older);
  await pending;
  assert.deepEqual(await reopen(), newer);
});

test('second answer arrives while first write is pending', async () => {
  const { worker, caches, reopen } = phone(), { get } = worker();
  let start, finish;
  const started = new Promise(resolve => start = resolve);
  caches.beforePut = () => {
    delete caches.beforePut;
    start();
    return new Promise(resolve => finish = resolve);
  };
  const first = get(older);
  await started;
  const second = get(newer, '', 'b');
  await new Promise(resolve => setImmediate(resolve));
  finish();
  await Promise.all([first, second]);
  assert.deepEqual(await reopen(), newer);
});

test('old query entries, then refresh with a different query', async () => {
  const { worker, seed, reopen } = phone();
  await seed(data, path + '?first', older);
  await seed(data, path + '?second', newer);
  assert.deepEqual(await reopen(), newer);
  await worker().get(older, '?third');
  assert.deepEqual(await reopen(), newer);
  const next = { ...newer, built: '2026-05-01T15:00Z' };
  await worker().get(next, '?fourth');
  assert.deepEqual(await reopen(), next);
});

test('a shell chart stays available after an older network answer', async () => {
  const { worker, seed, reopen } = phone();
  await seed('sfc-shell-v1', path, newer);
  await worker().get(older);
  assert.deepEqual(await reopen(), newer);
});

for (const full of [false, true]) test('activation carries forward the previous app chart, store full ' + full, async () => {
  const { worker, seed, caches, reopen } = phone();
  await seed('sfc-shell-v1', path, newer);
  await seed(data, path, older);
  caches.full = full;
  await worker().activate();
  assert.deepEqual(await reopen(), newer);
});

test('full store keeps the previous chart and still answers online', async () => {
  const { worker, caches, seed, reopen } = phone();
  await seed(data, path, older);
  caches.full = true;
  assert.deepEqual(await worker().get(newer), newer);
  assert.deepEqual(await reopen(), older);
  caches.full = false;
  await worker().get(newer);
  assert.deepEqual(await reopen(), newer);
});

test('no build time or a tie still uses the last good answer', async () => {
  const { worker, reopen } = phone(), { get } = worker();
  for (const chart of [newer, { ...newer, day: '2026-04-29' }, { day: '2026-04-28' }, older]) {
    await get(chart);
    assert.deepEqual(await reopen(), chart);
  }
});

test('rollback republishes earlier readings with a new build time', async () => {
  const { worker, reopen } = phone(), { get } = worker();
  await get(newer);
  const rollback = { ...older, built: '2026-05-01T14:00Z' };
  await get(rollback);
  assert.deepEqual(await reopen(), rollback);
  await get(newer);
  assert.deepEqual(await reopen(), rollback);
});

test('an undated legacy entry cannot hide a later dated query', async () => {
  const { worker, seed, reopen } = phone();
  await seed(data, path, { day: '2026-04-25' });
  await seed(data, path + '?later', newer);
  await worker().get(older);
  assert.deepEqual(await reopen(), newer);
});

test('a read in one tab survives consolidation of a legacy query by another tab', async () => {
  const { worker, seed, caches, reopen } = phone(), { get } = worker();
  await seed(data, path + '?old', older);
  const store = await caches.open(data), match = store.match.bind(store);
  let start, finish;
  const started = new Promise(resolve => start = resolve);
  const resume = new Promise(resolve => finish = resolve);
  store.match = async (...args) => {
    const r = await match(...args);
    if (r && url(args[0]).endsWith('?old')) {
      store.match = match;
      start();
      await resume;
    }
    return r;
  };
  const offline = get(null, '', 'a');
  await started;
  await get(newer, '', 'b');
  finish();
  assert.ok([older.built, newer.built].includes((await offline).built));
  assert.deepEqual(await reopen(), newer);
});

test('the canonical copy wins while other old keys are still being removed', async () => {
  const { worker, seed, caches, reopen } = phone(), { get } = worker();
  await seed(data, path + '?first', older);
  await seed(data, path + '?second', { ...older, built: '2026-04-01T11:00Z' });
  const store = await caches.open(data), match = store.match.bind(store), remove = store.delete.bind(store);
  let start, finish, deleted, release;
  const started = new Promise(resolve => start = resolve);
  const resume = new Promise(resolve => finish = resolve);
  const removed = new Promise(resolve => deleted = resolve);
  const cleanup = new Promise(resolve => release = resolve);
  store.match = async (...args) => {
    const r = await match(...args);
    if (r && url(args[0]).endsWith('?first')) {
      store.match = match;
      start();
      await resume;
    }
    return r;
  };
  store.delete = async q => {
    const result = await remove(q);
    deleted();
    await cleanup;
    return result;
  };
  const offline = get(null, '', 'a');
  await started;
  const other = get(newer, '', 'b');
  await removed;
  finish();
  let shown;
  try { shown = await offline; } finally { release(); }
  await other;
  assert.deepEqual(shown, newer);
  assert.deepEqual(await reopen(), newer);
});
