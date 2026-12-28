"""Offline, invented depth tiles. Run with python tools/test_bottom_detail_tiles.py."""
import argparse
from pathlib import Path
import subprocess

TESTS = r"""
'use strict';
const test = require('node:test'), assert = require('node:assert/strict');
global.window = global.self = { addEventListener() {} };
require('./depth.js');
require('./relief.js');
require('./bottom3d.js');
const {SFCBottom3D:B, SFCDepth:D, SFCRelief:R} = window;
const world = 32768, M = 258, FT = 3.28084;
const center = (x, y) => ({
  lon:x / world * 360 - 180,
  lat:Math.atan(Math.sinh(Math.PI * (1 - 2*y/world))) * 180 / Math.PI
});
// At this synthetic center the square spans three rows and three columns.
const here = center(10200.5, 13198.5);
const own = (z,x,y) => [z,x,y];
const tile = () => new Int16Array(M*M).fill(-124);
const turn = () => new Promise(resolve => setTimeout(resolve, 0));
const look = overrides => B.gatherDetail({
  ...here, usgsOf:own, isUsgs:() => true, get:async () => tile(),
  dequant:t => Float32Array.from(t), ...overrides
});
const unavailable = {code:'NO_SURVEY'}, failed = {code:'DETAIL_LOAD'};

test('our own tiles with no close survey in them do not count as one', async () => {
  for (const surveyAt of [() => null, (la, lo) => Math.abs(la - here.lat) < 1e-5 && Math.abs(lo - here.lon) < 1e-5 ? 'sonar' : null, (la, lo) => lo < here.lon + .002 && Math.hypot(la - here.lat, lo - here.lon) > 1e-6 ? 'usgs' : null])
    await assert.rejects(look({surveyAt}), unavailable);
  const g = await look({surveyAt:(la, lo) => lo < here.lon ? 'usgs' : 'sonar'});
  assert.deepEqual([...g.surveys].sort(), ['sonar', 'usgs']);
});
test('the center must be covered even if every other tile qualifies', async () => {
  let fetched = 0;
  const get = async () => { fetched++; return tile(); };
  // Just left of the boundary, even though the middle grid sample is on the right.
  const usgsOf = (z,x,y) => x === 10200 && y === 13198 ? null : own(z,x,y);
  await assert.rejects(look({...center(10200.99999, 13198.5), usgsOf, get}), unavailable);
  assert.equal(fetched, 0);
});

test('five of nine refused before reads, six accepted with ordinary depth tiles for the rest', async () => {
  const id = (x,y) => (y - 13197) * 3 + x - 10199;
  let n = 5;
  const usgsOf = (z,x,y) => id(x,y) < n ? own(z,x,y) : null;
  const seen = new Set(), verified = new Set();
  const get = async (z,x,y) => {
    assert.equal(z, 15);
    const i = id(x,y);
    assert.ok(i >= 0 && i < 9 && !seen.has(i));
    seen.add(i);
    return tile().fill(-100-i);
  };
  const isUsgs = (z,x,y) => {
    const i = id(x,y);
    assert.ok(seen.has(i), 'source checked after get');
    if (i < n) verified.add(i);
    return i < n;
  };
  await assert.rejects(look({usgsOf, get, isUsgs}), unavailable);
  assert.equal(seen.size, 0);
  n = 6;
  const g = await look({usgsOf, get, isUsgs});
  assert.equal(seen.size, 9);
  assert.equal(verified.size, 6);
  assert.equal(g.stored.at(-1), Math.fround(108 * FT/4));
});

test('the source is verified as each read completes, before other reads evict it', async () => {
  // An unrelated map may fill the cache while the slowest tile is pending.
  const cache = new Set();
  let checked = 0;
  const get = async (z,x,y) => {
    await turn();
    cache.clear();
    cache.add(x + '/' + y);
    return tile();
  };
  const isUsgs = (z,x,y) => { checked++; return cache.has(x + '/' + y); };
  await look({get, isUsgs});
  assert.equal(checked, 9);
});

test('a single first-party tile falling back fails the entire look', async () => {
  const isUsgs = (z,x,y) => !(x === 10201 && y === 13199);
  await assert.rejects(look({isUsgs}), failed);
});

test('missing, empty or malformed tiles, even outside the survey, fail the look', async () => {
  const usgsOf = (z,x,y) => x === 10199 && y === 13197 ? null : own(z,x,y);
  for (const bad of [null, new Int16Array(256*256), new Uint16Array(M*M), tile().fill(D.NODATA)]) {
    await assert.rejects(look({usgsOf, get:async (z,x,y) => usgsOf(z,x,y) ? tile() : bad}), failed);
  }
});

test('zoom 15 and 1.5 nm use the same sample centers and padded tile edges as gather', async () => {
  const get = async (z,x,y) => {
    const g = new Int16Array(M*M).fill(31000);
    for (let j=1; j<=256; j++) for (let i=1; i<=256; i++)
      g[j*M+i] = -100 - ((x*256+i)*3+(y*256+j)*5)%309;
    return g;
  };
  const plain = await B.gather({...here, get, z:15, nm:1.5});
  const g = await look({get});
  assert.equal(g.detail, true);
  assert.equal(g.missing, 0);
  for (const k of ['w','h','mx','my','lat0','lat1','lon0','lon1']) assert.equal(g[k], plain[k]);
  assert.ok(Math.abs((g.w-1)*g.mx - 1.5*1852) < 2*g.mx);
  assert.ok(g.mx > 3.9 && g.mx < 4.1);
  assert.deepEqual(g.d, plain.d);
  assert.deepEqual(g.stored, plain.d);
  assert.notEqual(g.d.buffer, g.stored.buffer);
});

test('six real relief passes keep the raw two-cell rock for taps, preserve land and gaps', async () => {
  const t = tile(), k = 129*M+129;
  t[k] = t[k+1] = -112;   // 3 m higher than the bottom
  t[k+5] = 30;
  t[k+6] = D.NODATA;
  const original = t.slice();
  let passes = 0;
  const g = await look({
    get:async () => t,
    dequant:(a,n) => { assert.equal(a, t); assert.equal(n, 6); passes++; return R.dequant(a,n); }
  });
  assert.deepEqual(t, original);
  assert.equal(passes, 9);
  const i = g.w*(g.h/2)+g.w/2;
  for (const j of [i,i+1]) {
    assert.equal(g.stored[j], Math.fround(112*FT/4));
    assert.ok(g.d[j] > g.stored[j] && (g.d[j-4] - g.d[j])/FT > 2.7);
  }
  assert.equal(g.d[i+5], Math.fround(-30*FT/4));
  assert.ok(Number.isNaN(g.stored[i+6]) && Number.isNaN(g.d[i+6]));
  for (let j=0; j<g.d.length; j++)
    if (Number.isFinite(g.stored[j])) assert.ok(Math.abs(g.d[j]-g.stored[j])/FT <= .12501);
});

test('at most four ordinary get calls at once, never more than 25 in a look', async () => {
  let pending = 0, peak = 0, reads = 0;
  const get = async (z,x,y) => {
    reads++;
    peak = Math.max(peak, ++pending);
    await turn();
    pending--;
    return tile();
  };
  await assert.rejects(look({...center(10200.5,8308.5), get}), unavailable);
  await assert.rejects(look({lat:80, get}), unavailable);
  assert.equal(reads, 0);
  await look({...center(10200.5,11113.5), get});
  assert.equal(peak, 4);
  assert.equal(reads, 25);
  assert.equal(pending, 0);
});

test('an aborted or failed look drains outstanding reads and never starts a second batch', async () => {
  for (const failure of ['cancel','offline']) {
    let reads = 0, smoothed = 0, release, settled = false;
    const controller = new AbortController();
    const wait = new Promise(resolve => { release = resolve; });
    const get = async () => {
      if (++reads === 1 && failure === 'offline') throw Error('invented failure');
      await wait;
      return tile();
    };
    const load = look({signal:controller.signal, get, dequant:t => { smoothed++; return t; }});
    const check = assert.rejects(load.finally(() => { settled = true; }), failed);
    if (failure === 'cancel') controller.abort();
    await turn();
    assert.equal(reads, 4);
    assert.equal(settled, false);
    release();
    await check;
    assert.equal(reads, 4);
    assert.equal(smoothed, 0);
  }
});

test('no load after cancellation, no late result even when canceled on the last tile', async () => {
  let reads = 0, smoothed = 0;
  const get = async () => { reads++; return tile(); };
  const ac = new AbortController();
  const dequant = t => {
    if (++smoothed === 9) ac.abort();
    return t;
  };
  await assert.rejects(look({signal:ac.signal, get, dequant}), failed);
  assert.equal(reads, 9);
  await assert.rejects(look({signal:ac.signal, get, dequant}), failed);
  assert.equal(reads, 9);
});

test('failed smoothing cannot substitute missing or invented depths', async () => {
  for (const dequant of [() => null, () => new Float32Array(3),
    () => { throw Error('invented failure'); }, () => new Float32Array(M*M).fill(-120)]) {
    await assert.rejects(look({dequant}), failed);
  }
});

test('cached reads yield to user input before smoothing the whole square', async () => {
  const controller = new AbortController();
  let smoothed = 0;
  const dequant = t => {
    if (++smoothed === 1) setTimeout(() => controller.abort(), 0);
    return t;
  };
  await assert.rejects(look({signal:controller.signal, dequant}), failed);
  assert.ok(smoothed > 0 && smoothed < 9);
});
"""

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web-dir", type=Path, default=Path(__file__).resolve().parents[1] / "web")
    args = parser.parse_args()
    result = subprocess.run(["node", "--input-type=commonjs"], input=TESTS, text=True,
                            timeout=60, cwd=args.web_dir)
    raise SystemExit(result.returncode)
