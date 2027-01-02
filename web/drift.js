/* Drift planner (spec: "Drift planner for halibut and rockfish"; Kyle approved it Dec 25, 2026). First the math (tools/test_drift_math.mjs), then the card and the lines
   (tools/test_drift_planner.py), which app.js starts with attach(). All of it runs on the phone from what's already there; a drift is never sent anywhere.
   Speeds are m/s toward east (u) and north (v), with kn and to (degrees true) worked out beside them. Fan widths and drops are in feet. */
(() => {
'use strict';
const KN = .514444, FT = 3.28084, R = Math.PI / 180, M = 111195, ok = Number.isFinite;
const PUSH = .05;                       // a small boat's drift from the wind, as a share of its speed: search-and-rescue tables give 3 to 7%
const MIN_KN = { guess: .35, boat: .13 }; // under this the way it drifts can't be called: slower than its own doubt
const NEED = 180, KEEP = 600, OLD = 60, ENGINE = 2.5, SLACK = .3, ROUGH = 50;   // seconds to watch, seconds kept, a position's age; knots, and how far over them an engine shows; meters
// Kyle, Dec 25: never a drift inside Dana Point Harbor. The same outline as DANA_WALLS in app.js (tools/test_drift_math.mjs keeps them equal)
const DANA = [[33.466, -117.7085], [33.4604, -117.7074], [33.4602, -117.7071], [33.4590, -117.7060], [33.4578, -117.7045], [33.4575, -117.7029], [33.4569, -117.7006], [33.4564, -117.6985], [33.4558, -117.6959], [33.4554, -117.6945], [33.4542, -117.6914], [33.4567, -117.6921], [33.4572, -117.6912], [33.4579, -117.6898], [33.4593, -117.6897], [33.4614, -117.6895], [33.466, -117.6895]];
const vec = (u, v) => ({ u, v, kn: Math.hypot(u, v) / KN, to: (Math.atan2(u, v) / R + 360) % 360 });
const move = (ll, v, s) => ({ lat: ll.lat + v.v * s / M, lon: ll.lon + v.u * s / (M * Math.cos(ll.lat * R)) });
const xy = (o, p) => [(p.lon - o.lon) * M * Math.cos(o.lat * R), (p.lat - o.lat) * M];
const inside = (r, p) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [ya, xa] = r[i], [yb, xb] = r[j]; if ((ya > p.lat) !== (yb > p.lat) && p.lon < (xb - xa) * (p.lat - ya) / (yb - ya) + xa) c = !c; } return c; };
const barred = p => inside(DANA, p);
const inBox = (b, p) => p.lat >= b[0] && p.lat <= b[2] && p.lon >= b[1] && p.lon <= b[3];

function guess(cur, wind) {   // cur { u, v }, wind { kt, dir it blows from }; null when either is missing
  if (!cur || !wind || ![cur.u, cur.v, wind.kt, wind.dir].every(ok)) return null;
  const w = PUSH * wind.kt * KN, a = wind.dir * R; return vec(cur.u - w * Math.sin(a), cur.v - w * Math.cos(a));
}
const sure = (g, kind = 'guess') => !!g && g.kn >= MIN_KN[kind];
function start(target, g, lead) { const s = move(target, g, -lead * 60); return barred(s) ? null : s; }
const side = (kind, m) => 30 + (kind === 'boat' ? 9 * m + .125 * m * m : 33 * m);   // the fan's half width after m minutes
function fan(from, v, min, kind) {
  const h = Math.hypot(v.u, v.v) || 1, n = { u: -v.v / h, v: v.u / h }, left = [], right = [];
  for (let i = 0; i <= 20; i++) { const m = min * i / 20, p = move(from, v, m * 60), w = side(kind, m) / FT; left.push(move(p, n, w)); right.push(move(p, n, -w)); }
  return { left, right };
}

const ripe = p => p.length > 5 && p[p.length - 1].t - p[0].t >= NEED * 1000;
// Watches the boat's positions. Straight-line fit over the last 10 minutes; the engine (over 2.5 knots) ends a pass; a gap starts the watch over, and what follows
// is the same pass when the boat came out of the gap where that drift would have taken it.
class Watch {
  constructor() { this.now = []; this.passes = []; this.late = []; this.run = false; this.seen = 0; this.roughAt = 0; this.more = false; }
  end() { const p = this.now, l = this.passes.length; this.now = []; if (p.length > 1 && p[p.length - 1].t - p[0].t >= NEED * 1000) { if (this.more && l) this.passes[l - 1] = [...this.passes[l - 1], ...p]; else this.passes.push(p); } this.more = false; }
  carries(f) {   // after a gap: is this still the last pass?
    const p = this.passes[this.passes.length - 1], o = p && p[p.length - 1]; if (!o || o.t !== this.seen) return false; const s = (f.t - o.t) / 1000, [x, y] = xy(o, f), w = way(p); return s <= 600 && Math.hypot(x / s - w.u, y / s - w.v) / KN < .6;
  }
  fix(f) {
    if (!f || ![f.lat, f.lon, f.t].every(ok) || f.t <= this.seen) return;
    if (!(f.acc <= ROUGH)) { this.roughAt = Math.max(this.roughAt, f.t); return; }
    if (this.seen && f.t - this.seen > OLD * 1000) { this.end(); this.run = false; this.late = []; this.more = this.carries(f); }
    this.seen = f.t; this.now.push({ lat: f.lat, lon: f.lon, t: f.t }); this.late = this.late.filter((p, i, a) => f.t - p.t <= 30000 || i >= a.length - 3); this.late.push(f);   // the last half minute, or the last four when they come slowly
    const l = this.late, kn = l.length > 3 && f.t - l[0].t >= 20000 ? pace(l) : null; if (kn == null) return;
    // an engine starts only when it shows without any one of the positions
    if (kn > ENGINE + (this.run ? 0 : SLACK) && (this.run || l.every(q => pace(l.filter(p => p !== q)) > ENGINE + SLACK))) { if (!this.run) { const t = l[0].t; this.now = this.now.filter(p => p.t <= t); this.end(); this.run = true; } this.now = [f]; }
    else if (this.run) { this.run = false; this.now = [f]; }
  }
  behind(f, t) { return !!this.seen && t < this.seen - 5000 && f.t <= this.seen; }   // t: the phone's clock now. It was set back while the boat drifted on
  again() { this.end(); this.late = []; this.run = false; this.seen = this.roughAt = 0; }   // the times before and after don't go together: what was seen is a pass of its own
  join(k, before) {   // k: another watch of this same drift (a second tab's). Its positions that this one missed are taken in, each into the pass it belongs to. before: its times are from before the phone's clock was set back, so they say nothing about the pass now
    const mine = [...this.passes, ...(before ? [] : [this.now])].filter(p => p.length), inside = (p, t) => p[0].t <= t && t <= p[p.length - 1].t;
    for (const p of [...k.passes, k.now]) { if (!p.length) continue; const meet = mine.filter(q => q[0].t <= p[p.length - 1].t && q[q.length - 1].t >= p[0].t);
      if (!meet.length) { if (ripe(p)) { const i = this.passes.findIndex(q => q[0].t > p[0].t); if (i < 0) { this.passes.push(p); this.more = false; } else this.passes.splice(i, 0, p); } continue; }
      for (const f of p) { const q = meet.find(m => inside(m, f.t)) || (meet.length === 1 && meet[0]); if (q && !q.some(g => g.t === f.t)) { q.push(f); q.sort((a, b) => a.t - b.t); } } }
  }
  copy() {   // Keep the six positions a measured pass needs, even at uneven intervals.
    const now = thin(this.now);
    return { now: now.length < 6 && ripe(this.now) ? this.now.slice() : now, passes: this.passes.map(thin), seen: this.seen, run: this.run, more: this.more };
  }
  static from(k) {   // null unless every part of it is what copy() wrote
    const good = a => Array.isArray(a) && a.every(p => p && [p.lat, p.lon, p.t].every(ok)); if (!k || !ok(k.seen) || !good(k.now) || !Array.isArray(k.passes) || !k.passes.every(p => good(p) && p.length > 1) || (k.seen && !k.now.length)) return null;
    const w = new Watch(); w.now = k.now; w.passes = k.passes; w.seen = k.seen; w.run = !!k.run; w.more = !!k.more; w.restoreAge(k); return w;
  }
  // Reuse the reserved digit even at full quota. 1 is a known clock change,
  // 2 is ordinary expiry. Both apply only to this particular measurement.
  ageFlag() { return this.ahead === this.seen ? 1 : this.expired === this.seen ? 2 : 0; }
  restoreAge(k) {
    if (k.seen !== this.seen) return;
    if (k.ahead === 1) this.ahead = this.seen;
    if (k.ahead === 2) this.expired = this.seen;
  }
  state(t) {
    if (!this.seen) return { st: this.roughAt ? 'rough' : 'wait', min: 0, passes: this.passes };
    if (t < this.seen || this.ahead === this.seen) return { st: 'lost', min: 0, future: true };
    if (t - this.seen > OLD * 1000) {
      this.expired = this.seen;
      return { st: this.roughAt > this.seen && t - this.roughAt <= OLD * 1000 ? 'rough' : 'lost', min: 0 };
    }
    // A clock correction cannot make a fix that already expired live again.
    if (this.expired === this.seen) return { st: 'lost', min: 0, future: true };
    return this.upTo();
  }
  upTo() {   // what the positions so far say, however old the last one is
    const p = this.now; if (!p.length) return { st: 'wait', min: 0 }; const min = (p[p.length - 1].t - p[0].t) / 6e4; if (this.run) return { st: 'engine', min: 0 };
    if (min * 60 < NEED || p.length < 6) return { st: 'wait', min };
    return { st: 'drift', min, v: fit(p.filter(q => this.seen - q.t <= KEEP * 1000)), at: p[p.length - 1] };
  }
}
const thin = p => { const o = []; for (const q of p) if (!o.length || q.t - o[o.length - 1].t >= 10000) o.push(q); if (p.length && o[o.length - 1] !== p[p.length - 1]) o.push(p[p.length - 1]); return o; };
const median = a => { const s = [...a].sort((x, y) => x - y); return s[s.length >> 1]; };
function pace(p) {   // knots over the last half minute: the middle speed east and north among pairs of positions, so one bad position isn't an engine
  const u = [], v = [], half = (p[p.length - 1].t - p[0].t) / 2;
  for (let i = 0; i < p.length; i++) for (let j = i + 1; j < p.length; j++) { const s = p[j].t - p[i].t; if (s < half) continue; const [x, y] = xy(p[i], p[j]); u.push(x / s * 1000); v.push(y / s * 1000); }
  return Math.hypot(median(u), median(v)) / KN;
}
function fit(p) {   // straight line through the positions; those far off it are left out once
  const line = q => { const n = q.length, o = q[0]; let st = 0, sx = 0, sy = 0; const a = q.map(f => { const [x, y] = xy(o, f), t = (f.t - o.t) / 1000; st += t; sx += x; sy += y; return [t, x, y]; });
    let tt = 0, tx = 0, ty = 0; for (const [t, x, y] of a) { const d = t - st / n; tt += d * d; tx += d * (x - sx / n); ty += d * (y - sy / n); } const u = tx / tt, v = ty / tt;
    return { u, v, off: a.map(([t, x, y]) => Math.hypot(x - sx / n - u * (t - st / n), y - sy / n - v * (t - st / n))) }; };
  const a = line(p), lim = Math.max(15, 4 * median(a.off)), good = p.filter((_, i) => a.off[i] <= lim), b = good.length > 5 ? line(good) : a; return vec(b.u, b.v);
}

function next(pass, v, right) {   // where the next pass starts: the last one's start, moved over by feet (left is minus); null inside Dana Point Harbor
  const h = Math.hypot(v.u, v.v) || 1, s = move(pass[0], { u: v.v / h, v: -v.u / h }, right / FT); return barred(s) ? null : { lat: s.lat, lon: s.lon };
}
function runs(a) {   // stretches of one bottom, in minutes; anything under a minute joins the one before it
  const o = []; for (const p of a) { const k = p.r == null ? 'unmapped' : p.r ? 'rock' : 'soft', l = o[o.length - 1]; if (l && l.k === k) l.b = p.t; else { if (l) l.b = p.t; o.push({ k, a: p.t, b: p.t }); } }
  const out = []; for (const r of o) { const l = out[out.length - 1]; if (l && (l.k === r.k || r.b - r.a < 1)) l.b = r.b; else out.push({ ...r }); } return out;
}

// Limited-take areas where bottom fish may be taken by hook and line from a boat. Any other area counts as closed to a bottom drift.
const HOOK = new Set(['Kashtayit SMCA', 'Arrow Point to Lion Head Point SMCA', 'Cat Harbor SMCA', 'Crystal Cove SMCA', 'Dana Point SMCA']);
const shut = a => !!a.noTake || !HOOK.has(a.name);
const within = (a, p) => a.rings.reduce((c, r) => inside(r, p) ? !c : c, false);   // (as app.js: a hole stays open)
const boxes = new WeakMap(), boxOf = a => { let b = boxes.get(a); if (!b) { const y = a.rings.flat().map(q => q[0]), x = a.rings.flat().map(q => q[1]); boxes.set(a, b = [Math.min(...y), Math.min(...x), Math.max(...y), Math.max(...x)]); } return b; };
// Signed area of two vectors. Treat cancellation at floating-point precision as a touch.
function cross(ax, ay, bx, by) {
  const l = ax * by, r = ay * bx;
  return Math.abs(l - r) <= 4 * Number.EPSILON * (Math.abs(l) + Math.abs(r)) ? 0 : l - r;
}

// Earliest fraction of p -> q touching any rim, including a hole's rim. No sampling.
// For collinear overlap, project onto the longer axis. Rings need not repeat the first vertex.
function contact(p, q, area) {
  const x = p.lon, y = p.lat, dx = q.lon - x, dy = q.lat - y;
  const west = Math.min(x, q.lon), east = Math.max(x, q.lon), south = Math.min(y, q.lat), north = Math.max(y, q.lat);
  const box = boxOf(area);
  if (east < box[1] || west > box[3] || north < box[0] || south > box[2]) return Infinity;
  let first = Infinity;
  for (const ring of area.rings) for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const a = ring[j], b = ring[i];
    if (Math.max(a[1], b[1]) < west || Math.min(a[1], b[1]) > east ||
        Math.max(a[0], b[0]) < south || Math.min(a[0], b[0]) > north) continue;
    const ex = b[1] - a[1], ey = b[0] - a[0];
    const start = cross(ex, ey, x - a[1], y - a[0]), end = cross(ex, ey, q.lon - a[1], q.lat - a[0]);
    if (start * end > 0) continue;
    const u = cross(dx, dy, a[1] - x, a[0] - y), v = cross(dx, dy, b[1] - x, b[0] - y);
    if (u * v > 0) continue;
    if (start !== end) first = Math.min(first, start / (start - end));
    else if (!dx && !dy) return 0;   // point on the edge
    else {
      const along = Math.abs(dx) >= Math.abs(dy) ? r => (r[1] - x) / dx : r => (r[0] - y) / dy;
      first = Math.min(first, Math.max(0, Math.min(along(a), along(b))));
    }
  }
  return first;
}

function enters(pts, areas, any = false) {   // any: areas open to a bottom drift too
  if (!pts.length) return null;
  const la = pts.map(p => p.lat), lo = pts.map(p => p.lon), b = [Math.min(...la), Math.min(...lo), Math.max(...la), Math.max(...lo)]; areas = areas.filter(a => { const c = (any || shut(a)) && boxOf(a); return c && c[0] <= b[2] && c[2] >= b[0] && c[1] <= b[3] && c[3] >= b[1]; });
  if (!areas.length) return null;
  const start = pts[0];
  for (const area of areas) {
    if (!inBox(boxOf(area), start)) continue;
    const boundary = contact(start, start, area) === 0;
    if (boundary || within(area, start)) return { name: area.name, t: start.t, area, boundary, atStart: true };
  }
  for (let i = 1; i < pts.length; i++) {
    const p = pts[i - 1], q = pts[i];
    let first = Infinity, hit = null;
    for (const area of areas) {
      const f = contact(p, q, area);
      if (f < first) { first = f; hit = area; }
    }
    if (hit) return { name: hit.name, t: p.t + first * (q.t - p.t), area: hit, atStart: false };
  }
  return null;
}
// Does the fan touch one of these areas, and from what minute? The fan is a closed shape: two long edges ({ left, right }, points with t) and the two short ends that join them.
// t: 0 when it touches from the start, null when an area only has a corner inside. An area that covers the whole fan has its line inside too, which is asked first.
function fanTouch(edges, areas) {
  const { left, right } = edges, n = left.length - 1, first = enters([left[0], right[0]], areas, true); if (first) return { ...first, t: 0, atStart: true };
  const l = enters(left, areas, true), r = enters(right, areas, true); if (l || r) return l && r ? (r.t < l.t ? r : l) : l || r;
  const rim = [...left, ...right.slice().reverse()].map(p => [p.lat, p.lon]);
  return areas.some(x => x.rings.flat().some(q => inside(rim, { lat: q[0], lon: q[1] }))) ? { t: null } : enters([left[n], right[n]], areas, true);
}
// Mexican waters as one area, south of the treaty line b ([lat, lon], east to west). The line is straight on the map, so it is taken in short pieces; past its ends it goes on due east and west, as inMexico in app.js has it
function southOf(b) {
  if (!b || !b.length) return null; const Y = d => Math.asinh(Math.tan(d * R)), ring = [[b[0][0], -100], b[0]];
  for (let k = 1; k < b.length; k++) { const [a, o] = b[k - 1], [c, w] = b[k], n = Math.max(1, Math.ceil(Math.hypot(c - a, w - o) / .01)); for (let i = 1; i < n; i++) ring.push([Math.atan(Math.sinh(Y(a) + (Y(c) - Y(a)) * i / n)) / R, o + (w - o) * i / n]); ring.push(b[k]); }
  const z = b[b.length - 1]; ring.push([z[0], -140], [10, -140], [10, -100]); return { name: 'Mexican waters', rings: [ring] };
}
const offer = (p, harbors = []) => barred(p) ? 'none' : harbors.some(h => inBox(h, p)) ? 'boat' : 'full';   // boat: no radar in there, so only the boat's own drift

const way = p => fit(p.filter(q => p[p.length - 1].t - q.t <= KEEP * 1000));   // how a finished pass was moving over its last 10 minutes
// ---------- the card and the lines ----------
// The card takes the spot panel's place (#readout.dp). D: what's open, null when nothing is. D.mode: 'plan' before the boat is watched, 'live' while it is, 'next' setting up another pass
function attach(A) {
  const { map, esc } = A, $ = s => document.querySelector(s), card = $('#readout'), tab = $('#driftBack'), G = L.layerGroup().addTo(map);
  for (const [n, z] of [['drift', 604], ['driftTag', 640]]) map.createPane(n).style.zIndex = z;
  let D = null, gps = null, tick = null, soon = 0, put = {}, prof = null; const asked = new Map();
  const ll = p => L.latLng(p.lat, p.lon), pt = q => ({ lat: q.lat, lon: q.lng }), look = () => document.documentElement.dataset.sd || 'day', now = () => Date.now();
  const comp = d => A.COMPASS[Math.round(((d % 360) + 360) % 360 / 22.5) % 16], ft = x => x >= 950 ? `${(Math.round(x / 100) * 100).toLocaleString('en-US')} ft` : `${Math.max(50, Math.round(x / 50) * 50)} ft`;
  const kn = v => v.kn < .1 ? 'Under 0.1 kn' : `${v.kn.toFixed(1)} kn to ${comp(v.to)}`, far = (a, b) => { const [x, y] = xy(a, b); return { ft: Math.hypot(x, y) * FT, to: Math.atan2(x, y) / R }; };
  const up = () => !!D && !card.hidden && card.classList.contains('dp'), same = (a, b) => !!a && !!b && Math.abs(a.lat - b.lat) < 2e-6 && Math.abs(a.lon - b.lon) < 2e-6;
  const cap = s => s.charAt(0).toUpperCase() + s.slice(1), mins = m => { const n = Math.round(m); return n < 1 ? 'less than a minute' : `about ${n} min`; };

  // ----- the bottom along a line -----
  function sample(p) {   // depth in feet (null: none), whether it's in doubt, and rock (true, false, null: not mapped); wait: still loading
    const at = ll(p), got = A.depth(at, D.mode !== 'plan'); let d = got.ft, r = A.rock(at), wait = false;
    if (got.k) {
      const k = got.k, was = asked.get(k); if (!was) { asked.set(k, { t: now(), busy: true }); got.get().then(() => asked.delete(k), () => asked.set(k, { t: now() })).then(() => again()); }
      else if (!was.busy && now() - was.t > 30000) asked.delete(k);
      wait = !was || !!was.busy; d = null;
    }
    const doubt = A.depthDoubt(at, d); if (r === undefined) { D.rockT = D.rockT || now(); if (now() - D.rockT < 8000) { wait = true; again(400); } r = null; }   // the rock map's piece didn't come: said as not mapped
    return { ...p, d: doubt ? null : d, doubt, r, wait };
  }
  const DANA_AREA = { rings: [DANA] };
  function line(from, v, min, basin = false, preview = false) {   // every point of a straight drift, cut where it meets land, Dana Point Harbor's outline or, for a first guess, any other harbor. t: the last point's minute
    const a = [], done = stop => ({ a, stop, t: a.length ? a[a.length - 1].t : 0 }); for (let i = 0, was = from; i <= 120; i++) { const t = min * i / 120, p = move(from, v, t * 60);
      if (barred(p) || contact(was, p, DANA_AREA) <= 1) return done('harbor'); was = p; if (basin && A.harbor(p)) return done('basin'); const s = preview ? { ...p, t } : sample({ ...p, t }); if (s.d != null ? s.d <= 0 : A.land(p)) return done('land'); a.push(s); }
    return done('');
  }
  const tidy = a => { for (let i = 1; i < a.length - 1; i++) if (a[i - 1].r === a[i + 1].r) a[i].r = a[i - 1].r; return a; };   // one odd point isn't a stretch
  let mx = {}; const mexico = () => { const b = A.border() || null; if (mx.b !== b) mx = { b, area: southOf(b) }; return mx.area; };   // made once for the line that's loaded
  // closed water and other lines the drift crosses: { red: said first, in red; note: said after }
  function crosses(a, word, edges) {   // word: 'plan', 'live', 'Next pass', 'last' for a boat the GPS has lost, or the line's own name, for the first guess. also: what of note the line itself meets, by name
    const red = [], note = [], also = [], areas = A.areas(), last = word === 'last', boat = word === 'live' || last;
    const subject = last ? 'The boat’s last line' : boat ? 'The boat' : word === 'Next pass' ? 'The next pass' : word === 'plan' ? 'This drift' : word;
    const timing = t => t < 1 ? 'in less than a minute' : `${word === 'live' ? 'in' : 'at'} about ${Math.round(t)} min`;
    const warning = (name, t, atStart, boundary = false) => atStart
      ? `${boat ? 'The boat' : subject} ${last ? 'was' : boat ? 'is' : 'starts'} ${boundary ? 'on the boundary of' : 'inside'} ${name}${last ? ' at its last position' : ''}`
      : `${subject} enters ${name} ${timing(t)}`;
    const fanHit = l => edges ? fanTouch(edges, l) : null;
    const could = (hit, name, rule) => hit.atStart ? `The fan already touches ${name}: ${rule}` : `It could also drift into ${name}${hit.t == null ? '' : ` ${timing(hit.t)}`}: ${rule}`;
    if (!areas) red.push({ t: -1, txt: 'The reserve map hasn’t loaded, so this line isn’t checked against the reserves.' });
    else for (const x of areas) {
      const name = esc(x.full || x.name), rule = `${esc(x.rule.replace(/\.$/, ''))}.`, hit = enters(a, [x], true);
      if (hit) { const txt = `${warning(name, hit.t, hit.atStart, hit.boundary)}: ${rule}`; if (shut(x)) red.push({ ...hit, txt }); else { note.push(txt); also.push({ name, txt }); } continue; }
      const edge = shut(x) && fanHit([x]); if (edge) note.push(could(edge, name, rule));
    }
    const G = 'a Groundfish Exclusion Area', rule = 'closed to rockfish, lingcod, sculpin and other groundfish all year. No fishing there for anything else with groundfish aboard.', g = enters(a, A.geas, true), edge = !g && fanHit(A.geas);
    if (g) { const txt = `${warning(G, g.t, g.atStart, g.boundary)}: ${rule}`; if (A.groundfish()) red.push({ ...g, txt, gea: true }); else { note.push(txt); also.push({ name: G, txt }); } } else if (edge) note.push(could(edge, G, rule));
    const mex = mexico(), m = mex && enters(a, [mex], true), e = !m && mex && fanHit([mex]);
    if (m) { note.push(`${m.t < .5 ? 'Mexican waters' : `Mexican waters from about ${Math.round(m.t)} min`}: ${A.MEXICO}`); also.push({ name: 'Mexican waters', txt: `${m.t >= .5 ? `${subject} reaches Mexican waters ${timing(m.t)}` : last ? 'The boat was in Mexican waters at its last position' : boat ? 'The boat is in Mexican waters' : `${subject} starts in Mexican waters`}: ${A.MEXICO}` }); } else if (e) note.push(could(e, 'Mexican waters', A.MEXICO));
    red.sort((p, q) => p.t - q.t); return { red, note, also, shut: red.some(x => x.area && x.atStart), bad: p => red.some(x => x.gea ? A.gea(ll(p)) : x.area && within(x.area, p)) };
  }
  const edgesOf = (from, v, t, kind) => { const f = fan(from, v, t, kind), put = l => l.map((p, i) => ({ ...p, t: t * i / 20 })); return { left: put(f.left), right: put(f.right) }; };
  const doubtSay = a => !a.length || a.some(p => p.wait) || !a.some(p => p.doubt) ? '' : a.every(p => p.doubt) ? 'NOAA’s depth sources disagree here, so no depths are shown.' : 'Depths are uncertain in the gray part: NOAA’s sources disagree there.';
  const seasonSay = (M, a) => { const s = A.season(a); if (!s) return ''; if (s.closed) M.notes.push(`<b>${s.name}:</b> ${s.closed.charAt(0).toLowerCase() + s.closed.slice(1)}.`); return `<details><summary>${s.name}: ${s.closed ? 'season rules' : 'depth and season rules'}</summary>${s.txt}</details>`; };
  function bottomSay(a) {   // the bottom in words
    if (!a.length || a.some(p => p.wait)) return a.length ? 'Checking the bottom…' : '';
    const say = [doubtSay(a)].filter(Boolean);
    if (a.every(p => p.d == null && !p.doubt)) say.push('Depths for this water aren’t on the phone.');
    const u = runs(a), name = { rock: 'rock', soft: 'sand or mud', unmapped: 'not mapped' };
    if (u.every(x => x.k === 'unmapped')) say.push(`Rock and sand aren’t mapped here${a.some(p => p.d != null) ? ', so this shows depth only' : ''}.`);
    else if (u.length === 1) { const k = u[0].k, odd = p => (p.r == null ? 'unmapped' : p.r ? 'rock' : 'soft') !== k, off = a.filter(odd), m = off.length / a.length * (a[a.length - 1].t - a[0].t), what = off.length && off.every(p => p.r == null) ? 'parts not mapped' : k === 'rock' ? 'sand or mud' : '<b>rock</b>';
      say.push(off.length ? `Mostly ${name[k]}, with ${what} in short stretches, ${mins(m)} in all.` : `${cap(name[k])} the whole way, on the state’s map.`); }
    else if (u.length > 7) { const m = k => Math.round(u.filter(x => x.k === k).reduce((t, x) => t + x.b - x.a, 0)); say.push(`Patchy: <b>rock</b> for ${m('rock')} of ${Math.round(a[a.length - 1].t)} min, in ${u.filter(x => x.k === 'rock').length} places.`); }
    else say.push(cap(u.map((x, i) => `${x.k === 'rock' ? '<b>rock</b>' : name[x.k]} ${i === 0 ? `to ${Math.round(x.b)} min` : i === u.length - 1 ? 'after that' : `${Math.round(x.a)} to ${Math.round(x.b)}`}`).join(', ')).replace(/^<b>rock/, '<b>Rock') + '.');
    return say.join(' ');
  }

  // ----- the map -----
  const nv = () => look() === 'nv', ink = () => nv() ? '#ff5a4a' : '#0b1a24', shape = o => ({ pane: 'drift', interactive: false, ...o });
  const tag = (p, t, k = '', side = [0, 0]) => G.addLayer(L.marker(ll(p), { pane: 'driftTag', interactive: false, keyboard: false, icon: L.divIcon({ className: '', iconSize: [0, 0], html: `<div class="dtag ${k}" style="margin:${side[1]}px 0 0 ${side[0]}px">${t}</div>` }) }));
  const dot = p => L.circleMarker(ll(p), shape({ radius: 6, color: nv() ? '#ff5a4a' : '#ff00c8', weight: 3, fillColor: nv() ? '#000' : '#fff', fillOpacity: 1 }));
  const beside = (v, px = 28) => { const h = Math.hypot(v.u, v.v) || 1; return [Math.round(-v.v / h * px * 1.4), Math.round(-v.u / h * px)]; };   // a tag set off to the left of the line
  const past = v => { const h = Math.hypot(v.u, v.v) || 1; return [Math.round(v.u / h * 40), Math.round(-v.v / h * 24)]; };   // and one just past its end
  function drawLine(from, v, min, kind, a, x, ticks) {   // the fan, the dashed line, a dot every so many minutes, and red where it's closed
    const f = fan(from, v, min, kind), c = ink(); G.addLayer(L.polygon([...f.left, ...f.right.slice().reverse()].map(ll), shape({ color: nv() ? c : '#fff', weight: 1.2, opacity: .9, fillColor: nv() ? c : '#fff', fillOpacity: .26 })));
    const pts = a.map(ll); G.addLayer(L.polyline(pts, shape({ color: nv() ? '#000' : '#fff', weight: 8, opacity: .95 }))); G.addLayer(L.polyline(pts, shape({ color: c, weight: 4, dashArray: '10 7' })));
    let run = []; for (const p of [...a, null]) { if (p && x.bad(p)) { run.push(p); continue; } if (run.length) G.addLayer(L.polyline(run.map(ll), shape({ color: nv() ? '#ff2a00' : '#d3121f', weight: 7 }))); run = []; }
    for (const q of x.red) if (q.area && !q.atStart) G.addLayer(L.circleMarker(ll(move(from, v, q.t * 60)), shape({ radius: 4, color: nv() ? '#ff2a00' : '#d3121f', weight: 2, fillColor: nv() ? '#ff2a00' : '#d3121f', fillOpacity: 1 })));   // where it enters: a corner can fall between two of the line's points
    for (let m = ticks; m <= min + .01; m += ticks) G.addLayer(L.circleMarker(ll(move(from, v, m * 60)), shape({ radius: 5, color: c, weight: 2.5, fillColor: nv() ? '#000' : '#fff', fillOpacity: 1 })));
  }
  function drawPass(p, n, full = true) {   // where the boat was seen; dots across a stretch with no GPS
    const l = thin(p).map(ll); if (l.length < 2) return; const c = ink() === '#0b1a24' ? '#ff7a1a' : ink(), parts = [[]]; thin(p).forEach((q, i, a) => { if (i && q.t - a[i - 1].t > OLD * 1000) parts.push([]); parts[parts.length - 1].push(ll(q)); });
    parts.slice(1).forEach((q, i) => G.addLayer(L.polyline([parts[i][parts[i].length - 1], q[0]], shape({ color: c, weight: 4, dashArray: '1 9' })))); for (const q of parts) if (q.length > 1) { G.addLayer(L.polyline(q, shape({ color: nv() ? '#000' : '#fff', weight: 7, opacity: .9 }))); G.addLayer(L.polyline(q, shape({ color: c, weight: 4 }))); }
    if (n) { const [x, y] = beside(way(p), 24); tag(pt(l[l.length >> 1]), full ? `Pass ${n}` : `${n}`, '', [-x, -y]); } }   // the last one in words, the older ones by number
  function drawGuess() { const g = D.first; if (!g) return; const l = [g.from, g.to].map(ll); G.addLayer(L.polyline(l, shape({ color: nv() ? '#000' : '#fff', weight: 5, opacity: .6 }))); G.addLayer(L.polyline(l, shape({ color: nv() ? '#ff5a4a' : '#6b7780', weight: 2.5, dashArray: '3 7' }))); }
  function tagGuess() { const g = D.first; if (!g || D.mode !== 'live') return; for (let i = 12; i > 3; i--) { const p = { lat: g.from.lat + (g.to.lat - g.from.lat) * i / 12, lon: g.from.lon + (g.to.lon - g.from.lon) * i / 12 }; if (!inSight(p, 56, 18)) continue; if (D.endAt) { const q = map.latLngToContainerPoint(ll(p)), e = map.latLngToContainerPoint(ll(D.endAt.p)); if (Math.abs(q.x - e.x - D.endAt.at[0]) < 80 && Math.abs(q.y - e.y - D.endAt.at[1]) < 30) continue; } { tag(p, 'First guess', 'gh'); return; } } }   // at the guess's end, or as far along it as the screen shows, clear of the other tag

  // ----- the side view -----
  function side2(cv, a, { boat = null, mark = null, end = '', here = 'Boat now' } = {}) {   // depth along the line by minute, colored by what the bottom is; boat, mark: minutes where the boat and the spot are
    const W = cv.clientWidth, H = cv.clientHeight; if (!W || !H) return; const k = Math.min(3, devicePixelRatio || 1), c = cv.getContext('2d'), N = nv(), dark = look() === 'night'; cv.width = W * k; cv.height = H * k; c.scale(k, k);
    const inkc = N ? '#ff5a4a' : dark ? '#fff' : '#0b1a24', ds = a.map(p => p.d).filter(d => d != null), font = (w, s) => { c.font = `${w} ${s}px Barlow, Inter, system-ui, sans-serif`; }; c.fillStyle = N ? '#000' : dark ? '#0c2433' : '#d7eaf3'; c.fillRect(0, 0, W, H);
    if (a.length < 2 || !ds.length) { c.fillStyle = inkc; c.textAlign = 'center'; font(700, 14); c.fillText(a.some(p => p.wait) ? 'Loading depths…' : a.some(p => p.doubt) ? 'Depths uncertain here' : 'No depths here', W / 2, H / 2 + 5); return; }
    const lo = Math.min(...ds), hi = Math.max(...ds), pad = Math.max(6, (hi - lo) * .25), T0 = a[0].t, T1 = a[a.length - 1].t, X = t => (t - T0) / (T1 - T0) * W, Y = d => 20 + (d - lo + pad * .4) / (hi - lo + pad * 1.6) * (H - 38);
    const fill = r => r === null ? (N ? '#3a0f0b' : dark ? '#51606b' : '#9aa7b0') : r ? (N ? '#ff5a4a' : '#e2711d') : N ? '#4a130e' : dark ? '#8a7850' : '#d9c48f';
    for (let i = 0; i < a.length - 1; i++) { const p = a[i], q = a[i + 1], x = X(p.t), w = X(q.t) - x + .6; if (p.d == null || q.d == null) { c.fillStyle = N ? '#1c0502' : dark ? '#33424d' : '#c3ccd2'; c.fillRect(x, 0, w, H); continue; } c.fillStyle = fill(p.r); c.beginPath(); c.moveTo(x, Y(p.d)); c.lineTo(x + w, Y(q.d)); c.lineTo(x + w, H); c.lineTo(x, H); c.fill(); }
    c.strokeStyle = inkc; c.lineWidth = 2; c.beginPath(); let pen = false; for (const p of a) { if (p.d == null) { pen = false; continue; } c[pen ? 'lineTo' : 'moveTo'](X(p.t), Y(p.d)); pen = true; } c.stroke();
    c.fillStyle = inkc; font(700, 13); const at = t => a.reduce((b, p) => Math.abs(p.t - t) < Math.abs(b.t - t) ? p : b), mx = mark == null ? -99 : X(mark);
    for (const [t, al] of [[T0, 'left'], [(T0 + T1) / 2, 'center'], [T1, 'right']]) { const p = at(t); if (p.d == null) continue; const x = X(t) + (al === 'left' ? 6 : al === 'right' ? -6 : 0), x0 = al === 'left' ? 0 : al === 'right' ? W - 56 : x - 28; if (Math.abs(x0 + 28 - mx) < 60 && al !== 'left') continue; if (al === 'left' && mx < 90 && mx > -1) continue;
      c.textAlign = al; c.fillText(`${Math.round(p.d).toLocaleString('en-US')} ft`, x, Math.max(12, Math.min(...a.filter(q => q.d != null && X(q.t) >= x0 && X(q.t) <= x0 + 56).map(q => Y(q.d)), H) - 6)); }
    font(600, 12); const chip = (s, x, al) => { c.textAlign = al; const w = c.measureText(s).width + 8; c.fillStyle = N ? '#000' : 'rgba(255,255,255,.88)'; c.fillRect(al === 'left' ? x - 3 : al === 'right' ? x - w + 3 : x - w / 2, H - 17, w, 15); c.fillStyle = N ? '#ff5a4a' : '#0b1a24'; c.fillText(s, x + (al === 'left' ? 1 : al === 'right' ? -1 : 0), H - 5); };
    if (boat == null) { chip('Start', 5, 'left'); chip(`${+((T1 - T0) / 2).toFixed(T1 - T0 < 20 ? 1 : 0)} min`, W / 2, 'center'); chip(`${Math.round(T1 - T0)} min`, W - 5, 'right'); }
    else { const x = X(boat); c.fillStyle = N ? 'rgba(0,0,0,.5)' : dark ? 'rgba(5,15,22,.45)' : 'rgba(255,255,255,.5)'; c.fillRect(0, 0, x, H); c.strokeStyle = N ? '#ff5a4a' : '#e8112d'; c.lineWidth = 2.5; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); if (T1 - boat > .5) { chip(here, x + 8, 'left'); chip(end || `${Math.round(T1 - boat)} min ahead`, W - 5, 'right'); } else chip(here, x - 8, 'right'); }
    if (mark != null && mark <= T1) { c.strokeStyle = N ? '#ff5a4a' : '#ff00c8'; c.lineWidth = 2.5; c.beginPath(); c.moveTo(mx, 16); c.lineTo(mx, H); c.stroke(); c.fillStyle = N ? '#ff5a4a' : dark ? '#ff9be9' : '#b8008f'; font(700, 12); c.textAlign = 'center'; c.fillText('Your spot', Math.min(W - 30, Math.max(30, mx)), 12); }
  }

  // ----- what each card says: { title, seg, nums, red, warn, say, note, row, fine, a, boat, mark } -----
  const btn = (k, t, cls = '', off = false) => `<button type="button" class="btn ${cls}" data-dp="${k}"${off ? ' disabled' : ''}>${t}</button>`, num = (b, s) => `<div><b>${b}</b>${s}</div>`;
  const STOPS = { land: t => `The line reaches land ${t < .5 ? 'in less than a minute' : mins(t).replace('about', 'at about')}.`, harbor: t => `The line stops at Dana Point Harbor, ${mins(t)} along.`, basin: t => `The line stops at a harbor, ${mins(t)} along: the radar doesn’t see inside.` };
  // Display the two components of the same line, including any stop before the selected time.
  function planParts(g, c, w, minutes, wind, current) {
    const row = (source, label, detail, u, v) => {
      const distance = Math.hypot(u, v) * minutes * 60 * FT;
      const where = distance ? `${distance < 50 ? 'under 50 ft' : '≈ ' + ft(distance)} ${comp(Math.atan2(u, v) / R)}` : '0 ft';
      return `<div class="dpPart" data-source="${source}"><div><strong>${label}</strong>${detail}</div><div>Estimated push<strong>${where}</strong></div></div>`;
    };
    const cut = minutes < D.min ? `<div>For the shortened line (${mins(minutes)})</div>` : '';
    const from = c.from || '';
    const kind = /radar/i.test(from) ? (/worked out/.test(from) ? 'From radar' : 'Radar sample') : from;
    return cut + row('wind', wind, w.made ? 'Older forecast' : 'Forecast', g.u - c.u, g.v - c.v)
      + row('current', current, kind, c.u, c.v);
  }
  function plan() {
    const p = D.at, lead = D.min / 3, harbor = A.harbor(p), air = D.going && D.air ? D.air : D.air = { t: now(), w: harbor ? null : A.wind(p), c: harbor ? null : A.current(p) };
    const w = air.w && [air.w.kt, air.w.dir].every(ok) ? air.w : null;
    const c = air.c && [air.c.u, air.c.v].every(ok) ? air.c : null;
    const g = guess(c, w), good = sure(g), M = { title: 'Drift plan', seg: true, a: [], red: [], notes: [] };
    const wind = w && `Wind ${w.kt < 1 ? 'calm' : `${Math.round(w.kt)} kn from ${comp(w.dir)}`}`;
    const current = c && `Current ${Math.hypot(c.u, c.v) / KN < .1 ? 'under 0.1 kn' : `${(Math.hypot(c.u, c.v) / KN).toFixed(1)} kn to ${comp(Math.atan2(c.u, c.v) / R)}`}`;
    const src = [w && `${wind} (forecast${w.made ? `, ${w.made}` : ''}).`, c && `${current} (${c.from}).`].filter(Boolean).join(' ');
    const old = s => ours() && (!s || far(D.nav, s).ft > 50) ? `<span class="stale">Go To still heads for the start of the ${D.navMin ? `${D.navMin} min` : 'earlier'} drift${s ? `, ${ft(far(s, D.nav).ft)} ${comp(far(s, D.nav).to)} of this one. Tap Go to start to steer for this one.` : '.'}</span>` : '';
    const none = t => { D.plan = null; M.warn = `${t} Drift in neutral for 3 minutes and the line comes from your boat.`; M.row = btn('go-live', 'Start drifting', 'go'); M.fine = src; const s = [sample({ ...p, t: 0 })]; M.nums = s[0].d > 0 ? num(`${Math.round(s[0].d).toLocaleString('en-US')} ft`, 'Depth at your spot') : ''; const x = crosses(s, 'plan'); M.red = x.red; M.notes = [old(), ...x.note].filter(Boolean); G.addLayer(spotDot(p)); return M; };
    if (harbor) return none('No first guess in here: the radar doesn’t see inside harbors and bays.');
    if (!g) return none(`No first guess: there’s no ${!w && !c ? 'wind or current' : !w ? 'wind forecast' : 'current reading'} for this spot on the phone.`);
    if (!good) return none(`The likely drift is only ${g.kn < .1 ? 'under 0.1' : g.kn.toFixed(1)} kn, too slow to call which way.`);
    const s = start(p, g, lead), run = s && line(s, g, D.min, true); if (!s || run.t < lead) { D.plan = null; const m = none(`The start for this spot would be ${!s || run.stop === 'harbor' ? 'inside Dana Point Harbor' : run.stop === 'basin' ? 'inside a harbor, where the radar doesn’t see' : 'on land'}, so there isn’t one.`); m.nums = num(kn(g), 'Likely drift') + m.nums; return m; }
    const say = bottomSay(run.a), t = run.stop ? run.t : D.min, a = tidy(run.a), x = crosses(a, 'plan', edgesOf(s, g, t, 'guess')), d = far(p, s); D.plan = { from: s, v: g, min: t, to: a[a.length - 1] }; const stale = old(s);
    drawLine(s, g, t, 'guess', a, x, D.min / 3); G.addLayer(spotDot(p)); G.addLayer(dot(s)); if (!x.shut) tag(s, 'Start here', 'st', beside(g)); tag(D.plan.to, `${Math.round(t)} min`, '', past(g));
    M.a = a; M.mark = lead; M.red = x.red; M.notes = [stale, ...x.note].filter(Boolean); if (run.stop) M.red.push({ txt: STOPS[run.stop](run.t) });
    M.nums = num(`${ft(d.ft)} ${comp(d.to)}`, 'Start, from spot') + num(kn(g), 'Likely drift') + num(ft(g.kn * KN * t * 60 * FT), `in ${Math.round(t)} min`); M.say = say; M.keep = a.some(q => q.doubt || q.r == null);
    M.warn = `First guess: in ${Math.round(t)} min it can be ${ft(side('guess', t))} or more off.<span class="x2"> Drift in neutral for 3 minutes and the line corrects itself.</span>${D.going && now() - D.air.t > 36e5 ? ` Worked out ${A.clock(D.air.t)}.` : ''}`;
    M.row = btn('go-start', 'Go to start', (D.going && !stale) || x.shut ? '' : 'go', x.shut) + btn('go-live', 'Start drifting', D.going && !stale ? 'go' : '');   // no way to a start inside closed water
    M.parts = planParts(g, c, w, t, wind, current);
    M.fine = [src, 'Depths from NOAA and USGS' + (a.some(q => q.r != null) ? ', rock from the state’s seafloor map.' : '.'), seasonSay(M, a)].filter(Boolean).join(' '); return M;
  }
  const spotDot = p => L.circleMarker(ll(p), shape({ radius: 8, color: nv() ? '#000' : '#fff', weight: 3, fillColor: nv() ? '#ff5a4a' : '#ff00c8', fillOpacity: 1 }));
  function live(s) {
    const W = D.watch, here = W.now[W.now.length - 1], n = W.passes.length + (W.more ? 0 : 1), M = { title: `Drifting${n > 1 ? `, pass ${n}` : ''}`, a: [], red: [], notes: [], nums: '' }, dim = s.st === 'lost' || s.st === 'rough', word = dim ? 'last' : 'live';
    W.passes.forEach((p, i) => drawPass(p, i + 1, i === W.passes.length - 1)); drawGuess(); D.endAt = null; if (W.now.length) drawPass(W.now); M.row = btn('go-next', 'Set up next pass', '', !(s.st === 'drift' || (dim && ripe(W.now)) || W.passes.length)) + btn('end', 'End drift');
    if (s.st === 'drift' || (dim && D.last)) {
      const { at, v, min } = D.last; M.v = v; M.min = min; M.title += ` · ${Math.floor(min)} min`; const u = here ? sample({ ...at, t: 0 }) : null, name = r => r ? 'rock' : 'sand';
      const under = num(u && u.d > 0 ? `${Math.round(u.d).toLocaleString('en-US')} ft${u.r == null ? '' : ` · ${name(u.r)}`}` : u && u.doubt ? 'Uncertain' : '—', dim ? 'At the last position' : 'Under you now');
      const mine = num(v.kn < .1 ? 'Under 0.1 kn' : sure(v, 'boat') ? kn(v) : `${v.kn.toFixed(1)} kn`, dim ? 'Your last drift' : 'Your real drift') + under;
      if (barred(at) || !sure(v, 'boat')) { M.nums = mine; const x = crosses(u ? [u] : [], word); M.red = x.red; M.notes = x.note; M.also = x.also; M.warn = barred(at) ? 'No drift line inside Dana Point Harbor.' : 'The boat is barely moving, so the way it drifts can’t be called yet.'; }
      else {
      const run = line(at, v, AHEAD), t = run.stop ? run.t : AHEAD, a = tidy(run.a), x = crosses(a.length || !u ? a : [u], word, a.length > 1 && edgesOf(at, v, t, 'boat')), rs = runs(a.length ? a : [u]); M.red = x.red; M.notes = x.note; M.also = x.also; if (run.stop) M.red.push({ txt: STOPS[run.stop](run.t) });
      if (a.length > 1) { M.run = { at, v, t, a: a.map(p => ({ lat: p.lat, lng: p.lon, t: p.t, bad: x.bad(p) })) }; drawLine(at, v, t, 'boat', a, x, 5); D.endAt = { p: a[a.length - 1], at: past(v) }; tag(D.endAt.p, `${Math.round(t)} min`, '', D.endAt.at); }
      const back = thin(W.now).filter(q => W.seen - q.t <= 48e4).slice(0, -1).map(q => sample({ lat: q.lat, lon: q.lon, t: (q.t - W.seen) / 6e4 })); M.a = tidy([...(dim ? [] : back), ...a]); M.boat = 0;
      M.nums = mine + (dim ? '' : rs[0].k === 'unmapped' ? num('Depth only', 'rock isn’t mapped') : num(rs[1] ? `${cap(name(rs[0].k === 'rock'))} for ${Math.max(1, Math.round(rs[0].b))} min` : cap(name(rs[0].k === 'rock')), rs[1] ? `then ${rs[1].k === 'unmapped' ? 'not mapped' : name(rs[1].k === 'rock')}` : `next ${Math.round(t)} min`));
      if (!dim && t >= 1) M.say = `Corrected from your boat’s last ${Math.max(3, Math.min(10, Math.floor(min)))} minutes. In ${Math.round(t)} min you’re likely within about ${ft(side('boat', t))} of this line.`;
      const no = doubtSay(M.a); if (no) M.notes.push(no); M.fine = seasonSay(M, a);
      if (!dim && M.run) {
        const changed = D.first && kn(D.first.v) !== kn(v);
        M.parts = [changed ? 'The GPS drift differs from the first guess.' : '',
          'GPS measures total drift. It can’t separate wind and current.'].filter(Boolean).join(' ');
      }
      }
    }
    if ((dim && !D.last) || s.st === 'wait' || s.st === 'engine') { const x = here ? crosses([sample({ lat: here.lat, lon: here.lon, t: 0 })], word) : null; if (x) { M.red = x.red; M.notes = x.note; M.also = x.also; }   // no line of its own yet: where the boat is, and what the first guess enters
    }
    M.inside = M.red.some(q => q.area && q.atStart); guessSay(M); M.see3d = !!here && !!A.has3d?.();
    if (dim) { M.warn = s.future ? 'The phone’s clock changed. Waiting for a new GPS position.' : D.off ? `Location is off, so the app can’t see the boat. ${A.locBtn('drift')}` : s.st === 'rough' ? `The GPS is rough${D.acc ? ` (±${Math.round(D.acc)} m)` : ''}, so the line has stopped moving. It starts watching again when the GPS is better.` : `Lost the boat: no GPS for over a minute${D.last ? ', so the line has stopped moving' : ''}. It starts watching again by itself. Keep the app open and the screen on.`; M.dim = true; }
    else if (s.st === 'engine') M.warn = 'Under way. The watch starts over when the boat is back under 2.5 knots.';
    else if (s.st === 'wait') { const left = Math.max(1, Math.ceil(NEED / 60 - s.min)); if (here) { const u = sample({ lat: here.lat, lon: here.lon, t: 0 }); if (u.d > 0) M.nums = num(`${Math.round(u.d).toLocaleString('en-US')} ft${u.r == null ? '' : u.r ? ' · rock' : ' · sand'}`, 'Under you now'); }
      M.warn = D.off ? `Location is off, so the app can’t see the boat. ${A.locBtn('drift')}` : !W.seen ? 'Waiting for GPS…' : `Watching the boat. Stay in neutral ${left} more minute${left === 1 ? '' : 's'} and the line comes from your real drift.`; }
    return M;
  }
  function guessSay(M) {   // The first guess is on the map as long as this card is. It's a straight line, checked each time against the areas loaded by then. Once the boat has a line of its own the guess comes after it, not in red
    const g = D.first; if (!g) return; const own = !!D.endAt, at = i => ({ lat: g.from.lat + (g.to.lat - g.from.lat) * i / 120, lon: g.from.lon + (g.to.lon - g.from.lon) * i / 120, t: g.min * i / 120 }), x = crosses(Array.from({ length: 121 }, (_, i) => at(i)), own ? 'The first guess, the thin line,' : 'The first guess');
    for (const q of x.red) {
      if (q.area ? M.red.some(y => y.area === q.area) : M.red.some(y => y.txt === q.txt)) continue;
      if (own && q.area) M.notes.push(q.txt); else M.red.push({ ...q, atStart: false });
    }
    for (const q of x.also) if (!(M.also || []).some(y => y.name === q.name)) M.notes.push(q.txt);
  }
  const AHEAD = 15, STEP = 250;
  function nextPass() {
    const W = D.watch, p = D.pass, v = way(p), len = (p[p.length - 1].t - p[0].t) / 6e4, min = Math.max(5, Math.min(60, Math.round(len))), M = { title: `Next pass`, a: [], red: [], notes: [], nums: '' }, all = [...W.passes, ...(W.passes.includes(p) ? [] : [p])], off = D.over, hereNow = W.now[W.now.length - 1], st = W.state(now()).st, own = hereNow ? crosses([sample({ lat: hereNow.lat, lon: hereNow.lon, t: 0 })], st === 'lost' || st === 'rough' ? 'last' : 'live') : { red: [], also: [] }, mine = own.red.filter(q => q.area); M.red = own.red; M.inside = mine.length > 0; M.notes = own.also.map(q => q.txt); M.own = { red: own.red, notes: M.notes }; M.lost = st === 'lost' || st === 'rough'; M.lastClosed = mine.length > 0 && M.lost;   // the boat's own place stays said while another line is looked at
    all.forEach((q, i) => drawPass(q, i + 1, i === all.length - 1)); const s = !sure(v, 'boat') ? null : D.routeOver === off && ours() ? D.nav : next(p, v, off), run = s && line(s, v, min), fine = !!s && run.a.length > 1;
    const ways = [['left', off < 0 ? 'Farther left' : 'Left'], ['same', 'Same line'], ['right', off > 0 ? 'Farther right' : 'Right']].map(([k, t]) => btn(k, t, k === (off < 0 ? 'left' : off > 0 ? 'right' : 'same') ? 'on' : '', Math.abs(off) >= 2000 && t.startsWith('Farther'))).join('');
    M.row = ways; M.row2 = btn('go-pass', 'Go to start', 'go', !fine) + btn('back', D.nextHand ? 'Back' : 'End drift'); const moved = off ? `${Math.abs(off).toLocaleString('en-US')} ft ${off < 0 ? 'left' : 'right'}` : 'Same line';
    if (!sure(v, 'boat')) { D.goal = null; M.warn = 'The last pass barely moved, so there’s no line to set up from it.'; return M; }
    if (!fine) { D.goal = null; M.nums = num(moved, off ? 'of your last pass' : 'as your last pass'); M.warn = `That start would be ${!s || run.stop === 'harbor' ? 'inside Dana Point Harbor' : 'on land'}.`; return M; }
    const t = run.stop ? run.t : min, a = tidy(run.a), x = crosses(a, 'Next pass', edgesOf(s, v, t, 'boat')), here = W.now[W.now.length - 1], fresh = here && st !== 'lost' && now() - here.t < OLD * 1000, d = fresh ? far(here, s) : null, rock = runs(a).filter(q => q.k === 'rock').reduce((n, q) => n + q.b - q.a, 0), mapped = a.some(q => q.r != null);
    D.goal = { from: s, v, min: t, to: a[a.length - 1], n: all.length + 1 }; drawLine(s, v, t, 'boat', a, x, min > 20 ? 10 : 5); G.addLayer(dot(s)); if (!x.shut) tag(s, `Start pass ${all.length + 1}`, 'st', beside(v)); else M.row2 = btn('go-pass', 'Go to start', '', true) + btn('back', D.nextHand ? 'Back' : 'End drift'); tag(D.goal.to, `${Math.round(t)} min`, '', past(v));
    M.a = a; M.red = [...mine, ...x.red]; M.notes = [...own.also.map(q => q.txt), ...x.note]; M.also = x.also; if (run.stop) M.red.push({ txt: STOPS[run.stop](run.t) });
    M.nums = num(d ? `${ft(d.ft)} ${comp(d.to)}` : '—', 'Start, from boat') + num(moved, off ? 'of your last pass' : 'as your last pass') + (mapped ? num(`${Math.round(rock)} of ${Math.round(t)} min`, 'over rock') : num('Depth only', 'rock isn’t mapped'));
    if (D.going && W.state(now()).st === 'wait' && here && far(here, s).ft < 600) M.warn = 'Watching the boat. After 3 minutes in neutral the line comes from this pass.';
    else if (M.lost) M.warn = 'No GPS, so how far off the start is can’t be said.';
    M.fine = `Uses the drift your boat just made, not the forecast.${off ? ' Left and right are as you face the way the boat drifts.' : ''}${seasonSay(M, a)}`; const no = doubtSay(a); if (no) M.notes.push(no); return M;
  }

  // ----- putting it on the screen: the parts stay, only their words change, so a button under a finger is still that button -----
  function set(id, html) { const e = card.querySelector(id); if (put[id] !== html) { put[id] = html; e.innerHTML = html; e.hidden = !html; } }
  function show() {
    soon = 0; if (!D) return;
    if (D.watch && !D.claim && ended(A.owner(), D.owner)) { close(); return; } if (D.mode === 'plan' && D.going && up() && !ours()) D.going = false;   // the trip to the start is over: its card closes like any other
    const expired = D.watch?.seen && D.watch.expired === D.watch.seen;
    if ((D.watch?.seen > now() || (expired && now() - D.watch.seen <= OLD * 1000)) && D.watch.ahead !== D.watch.seen) {
      D.watch.ahead = D.watch.seen; D.kept = 0;
    }
    G.clearLayers(); const s = D.watch ? D.watch.state(now()) : null;
    if (s) { const W = D.watch, last = W.passes[W.passes.length - 1], n = W.now[W.now.length - 1], q = s.st === 'drift' || (D.last && D.last.t !== n?.t) ? W.upTo() : null;   // whichever card is up: the line is the newest one, or over. A position can come in just before the GPS goes, with no redraw between
      if (s.st === 'wait' || s.st === 'engine' || (q && q.st !== 'drift')) D.last = null;
      else if (q) D.last = { at: { lat: q.at.lat, lon: q.at.lon }, v: q.v, min: q.min, t: n.t, end: sure(q.v, 'boat') ? move(q.at, q.v, AHEAD * 60) : q.at };
      if (D.mode === 'live' && s.st === 'engine' && last && last[0].t !== D.used) { D.mode = 'next'; D.pass = last; D.used = last[0].t; D.over = 0; D.nextHand = false; D.last = null; D.first = null; frameSoon(); }   // the engine ended the drift: the next pass sets itself up
      else if (D.mode === 'next' && s.st === 'drift' && W.now[0].t !== D.used) { D.mode = 'live'; D.routeOver = null; if (D.goal) D.first = D.goal; frameSoon();   // drifting again: the line comes back by itself, and the trip to its start is over
        if (ours() && far(s.at, D.nav).ft < 1500) { A.stopNav(); if (card.hidden && document.body.dataset.sec === 'map' && !document.querySelector('body > :is(.card, #logForm, #fbForm):not([hidden])')) { raise(); return; } } }
      if (s.st === 'drift' && D.was !== 'drift' && !A.held()) frameSoon(); D.was = s.st;
      if (D.mode === 'next' && last && last[0].t === D.used) { D.pass = last; if (D.nextHand && s.st === 'engine') D.nextHand = false; } }
    // Save the first visible expiry before a close and clock change can erase it.
    if (D.watch?.expired && D.watch.expired === D.watch.seen && D.lastExpired !== D.watch.seen) {
      D.lastExpired = D.watch.seen; D.kept = 0;
    }
    if (D.watch && now() - (D.kept || 0) > 9000) checkpoint();
    const M = D.mode === 'plan' ? plan() : D.mode === 'live' ? live(s) : nextPass(); map.getPane('drift').style.opacity = map.getPane('driftTag').style.opacity = M.dim ? .45 : ''; D.said = M; M.st = s?.st;
    if (D.unsaved) M.warn = 'Drift not saved on this device. Reloading may lose progress.' + (M.warn ? ' ' + M.warn : '');
    tab.hidden = up();
    if (!tab.hidden) {
      const lost = M.dim || M.lost, last = M.lastClosed || (M.dim && M.red.some(x => x.area && x.atStart));
      const shut = last || M.red.some(x => x.area || x.gea);
      const t = last ? 'Last fix\nClosed\nNo GPS' : shut ? (lost ? 'Closed\nNo GPS' : 'Closed') : lost ? 'No GPS' : D.unsaved ? 'Not\nsaved'
        : D.mode === 'plan' ? (nearStart() ? 'Start' : 'Drift') : s.st === 'drift' && D.mode === 'live' ? `${Math.floor(s.min)} min` : 'Drift';
      if (tab.lastChild.textContent !== t) {
        tab.lastChild.textContent = t;
        tab.firstElementChild.style.display = t.includes('\n') ? 'none' : '';
        tab.lastChild.style.whiteSpace = 'pre-line';
        tab.lastChild.style.lineHeight = last ? '12px' : '';
      }
      tab.classList.toggle('bad', !shut && !!(lost || D.unsaved)); tab.classList.toggle('shut', !!shut);
      const cue = last ? '. No GPS. Last position in closed water' : (lost ? '. No GPS' : '') + (!shut ? '' : M.inside ? '. The boat is in closed water' : '. A line meets closed water');
      tab.setAttribute('aria-label', `Show the drift card${cue}${D.unsaved ? '. Drift not saved' : ''}`);
    }
    if (!up()) { tagGuess(); return; }
    if (!card.querySelector('.dpc')) { put = {}; card.innerHTML = '<div class="dpc" aria-live="off"><div class="pos"><b id="dpT"></b><span id="dpSeg" role="group" aria-label="Minutes"></span><button class="x" type="button" data-dp="x" aria-label="Close">×</button></div><div id="dpN" class="nums"></div><div id="dpR"></div><div id="dpParts" class="dpParts" hidden></div><canvas id="dpC" role="img"></canvas><p id="dpS"></p><p id="dpW" class="warn" aria-live="polite"></p><div id="dpO"></div><div id="dpA"><div class="row" id="dpB"></div><div class="row" id="dpB2"></div></div><p id="dpF" class="fine"></p></div>'; }
    set('#dpT', M.title); set('#dpSeg', M.seg ? [15, 30, 60].map(m => `<button type="button" data-dp="m${m}" aria-label="${m} minutes" aria-pressed="${D.min === m}">${m}${D.min === m ? '<i>min</i>' : ''}</button>`).join('') : M.see3d ? '<button type="button" class="see3d" id="b3dDrift" data-dp="see-3d" aria-label="See the boat over the bottom in 3-D">3-D</button>' : ''); set('#dpN', M.nums || '');
    set('#dpR', M.red.map(x => `<p class="stop">${x.txt}</p>`).join('')); set('#dpS', M.say || ''); card.querySelector('#dpS').classList.toggle('keep', !!M.keep); set('#dpW', M.warn || ''); set('#dpO', M.notes.map(t => `<p class="also">${t}</p>`).join('')); set('#dpB', M.row || ''); set('#dpB2', M.row2 || ''); set('#dpParts', M.parts || ''); set('#dpF', M.fine || '');
    const cv = card.querySelector('#dpC'); cv.hidden = M.a.length < 2; if (!cv.hidden) { side2(cv, M.a, { boat: M.boat, mark: M.mark, here: M.dim ? 'Last seen' : 'Boat now' }); cv.setAttribute('aria-label', `Side view of the bottom along the line. ${bottomSay(M.a).replace(/<[^>]+>/g, '')}`); }
    const h = card.offsetHeight; if (D.h && Math.abs(h - D.h) > 24 && !D.moved && !held()) frameSoon(); D.h = h;   // the card grew or shrank as its words came: the line stays clear of it
    if (D.frame && !A.busy()) { D.frame = false; frame(); }
    else if (D.mode === 'live' && D.last && !held() && now() - D.framed > 20000) { if (D.moved ? !inSight(D.last.at) : !(inSight(D.last.at) && (M.dim || inSight(D.last.end)))) (D.moved ? center : frame)(); }
    tagGuess(); if (A.covered(card)) A.navHide(true);   // never under Go To's panel
  }
  const again = (ms = 60) => { if (!soon && D) soon = setTimeout(show, ms); }, frameSoon = () => { D.frame = true; D.moved = 0; };
  let ownMove = false; const held = () => A.held() || A.busy() || now() - (D.moved || 0) < 20000, view = (c, z) => { ownMove = true; map.setView(c, z, { animate: false }); ownMove = false; };
  map.on('dragstart zoomstart', () => { if (D && !ownMove) D.moved = now(); });   // their own zoom and place on the map are kept, as long as the boat is on the screen
  const nearStart = () => { const b = A.boat(); return !!(D.plan && b && far(b, D.plan.from).ft < 600); };
  // the largest part of the map the card leaves open: above it, or to one side
  function open() { const m = map.getContainer().getBoundingClientRect(), box = q => { const e = $(q); return e && e.getClientRects().length ? e.getBoundingClientRect() : null; }, c = card.getBoundingClientRect(), t = [box('#top'), box('#views')].filter(b => b && b.top < 160).map(b => b.bottom), sh = box('#sheet');
    const top = Math.max(m.top, ...t), low = Math.min(m.bottom, (box('#low') || m).top || m.bottom), left = sh && sh.left < 60 && sh.right < c.left + 20 ? sh.right : m.left, rooms = [{ l: left, r: m.right, t: top, b: c.top }, { l: c.right, r: m.right, t: top, b: low }, { l: left, r: c.left, t: top, b: low }];
    const o = rooms.sort((p, q) => Math.min(q.r - q.l, q.b - q.t) - Math.min(p.r - p.l, p.b - p.t))[0]; return { l: o.l - m.left, r: o.r - m.left, t: o.t - m.top, b: o.b - m.top }; }
  function inSight(p, w = 12, h = 12) { const o = open(), q = map.latLngToContainerPoint(ll(p)); return q.x > o.l + w && q.x < o.r - w && q.y > o.t + h && q.y < o.b - h; }
  const midOf = o => [(o.l + o.r) / 2, (o.t + o.b) / 2], centerOn = (q, z, o) => view(map.unproject(L.point(q).subtract(midOf(o)).add(map.getSize().divideBy(2)), z), z);
  function center() { D.framed = now(); const z = map.getZoom(); centerOn(map.project(ll(D.last.at), z), z, open()); }
  function frame() {   // the whole line and its tags, as close in as they fit
    D.framed = now(); const p = [], put = (q, x = 0, y = 0, w = 12, h = 12) => p.push([ll(q), x - w, x + w, y - h, y + h]), ends = v => [beside(v), past(v)];
    const add = (l, kind) => { if (!l) return; const f = fan(l.from, l.v, l.min, kind), [a, b] = ends(l.v); [l.from, l.to, f.left[20], f.right[20]].forEach(q => put(q)); put(l.from, ...a, 56, 14); put(l.to, ...b, 34, 14); };
    if (D.mode === 'plan') { add(D.plan, 'guess'); put(D.at); } else if (D.mode === 'next') { add(D.goal, 'boat'); if (D.pass) { put(D.pass[0]); put(D.pass[D.pass.length - 1]); } }
    else { if (D.last) { put(D.last.at); if (sure(D.last.v, 'boat')) { const e = move(D.last.at, D.last.v, AHEAD * 60); put(e); put(e, ...past(D.last.v), 34, 14); } } else if (D.first) { put(D.first.from); put(D.first.to); } const n = D.watch ? D.watch.now : []; if (n.length) { put(n[0]); put(n[n.length - 1]); } }
    if (!p.length) return; const o = open(), w = o.r - o.l - 8, h = o.b - o.t - 8;
    const box = (z, tags) => { let l = 1e12, r = -1e12, t = 1e12, b = -1e12; for (const [q, x0, x1, y0, y1] of p) { const c = map.project(q, z); l = Math.min(l, c.x + (tags ? x0 : -12)); r = Math.max(r, c.x + (tags ? x1 : 12)); t = Math.min(t, c.y + (tags ? y0 : -12)); b = Math.max(b, c.y + (tags ? y1 : 12)); } return { l, r, t, b, ok: r - l <= w && b - t <= h }; };
    let z = 17; while (z > 9 && !box(z, false).ok) z--; if (!box(z, true).ok && z > 9 && box(z - 1, true).ok) z--;
    const b = box(z, true); centerOn(midOf(b), z, o);
  }

  // ----- the boat -----
  function watch(w = new Watch()) {
    D.watch = w; D.off = false; A.wakeOn(); if (!('geolocation' in navigator)) { D.off = true; return; }
    gps = navigator.geolocation.watchPosition(p => { if (!D || !D.watch) return; const c = p.coords, t = A.fixTime(p), l = L.latLng(c.latitude, c.longitude); D.off = false; D.acc = c.accuracy;
      // The clock was set back, and this position is from before that, handed over again: not where the boat is now. New ones follow each other, even when their stamps run ahead of the phone's clock.
      const old = D.watch.seen > now() + 5000 && p.timestamp > now() + 1000 && p.timestamp <= D.watch.seen + 5000 && !(p.timestamp > D.stamp && p.timestamp - D.stamp < now() - D.heard + 2000); D.stamp = p.timestamp; D.heard = now(); if (old) { again(); return; }
      if (c.accuracy < 100) A.seen(l, t);
      if (c.accuracy <= 300) A.boatFix('drift', l, c.accuracy, c.speed != null && c.speed >= 0 ? c.speed / KN : null, c.heading != null && !Number.isNaN(c.heading) && c.speed > .4 ? c.heading : null, false, t, true, p.timestamp);
      const f = { lat: c.latitude, lon: c.longitude, t, acc: c.accuracy };
      if (c.accuracy <= ROUGH && D.watch.behind(f, now())) { D.watch.again(); D.kept = 0; }
      D.watch.fix(f); if (up()) again(900);   // (put away, it looks every 3 seconds)
    }, e => { if (!D) return; if (e.code === 1) { D.off = true; A.boatTrouble('off'); A.locHelp('drift'); } else A.boatTrouble('lost'); again(); }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
  }
  const unwatch = () => { if (gps != null) navigator.geolocation.clearWatch(gps); gps = null; A.boatDone('drift'); };
  // The owner survives expiry of the checkpoint. Only an explicit End marks that owner ended.
  // One fixed-length marker per origin, with no positions. Undo starts a fresh owner for the restored watch.
  const ownerId = () => Array.from(crypto.getRandomValues(new Uint32Array(2)), n => n.toString(16).padStart(8, '0')).join('');
  const endMarker = owner => owner === null ? '-legacy' : '-' + owner.slice(1);
  const ended = (id, owner) => id === endMarker(owner);
  const belongs = (k, owner) => k && (k.owner ?? null) === owner;
  function claim(d) {
    if (!A.keepOwner(d.claim)) return false;
    d.owner = d.claim; d.claim = null; d.saved = null;
    return true;
  }
  function newOwner(d) {
    d.owner = A.owner(); d.claim = '+' + ownerId(); d.kept = 0;
    d.unsaved = !claim(d);
  }
  // A time still to come is from before the clock was set back: any copy made since then is newer.
  const before = (k, w) => k.seen > now() && w.seen <= now();
  const newer = (k, w) => k.seen > w.seen ? !before(k, w) : apart(w, k) && !knowsLastFix(w, k);
  // Its times then belong to a pass before this one, unless both hold a position of the same pass.
  const apart = (k, w) => before(k, w) && !!w.now.length && !k.now.some(p => w.now.some(q => p.t === q.t && p.lat === q.lat && p.lon === q.lon));
  function knowsLastFix(w, k) {
    const last = k.now?.[k.now.length - 1];
    if (!last) return true;
    const has = pass => pass.some(p => p.t === last.t && p.lat === last.lat && p.lon === last.lon);
    return has(w.now) || w.passes.some(has);
  }
  function checkpoint() {
    const w = D.watch;
    if (!w.seen) return;
    D.kept = now();
    if (D.owner && D.claim === D.owner && A.owner() !== null) D.claim = null;
    if (D.owner && !D.claim && A.owner() === null) D.claim = D.owner;   // the phone's store was emptied
    if ((A.owner() !== D.owner && D.claim !== D.owner) || (D.claim && !claim(D))) { D.unsaved = true; return; }
    const k = A.kept(), sameRun = belongs(k, D.owner);
    const changed = sameRun && JSON.stringify(k) !== D.saved;
    if (sameRun) w.restoreAge(k);
    const ahead = w.ageFlag();
    if (sameRun && k.seen === w.seen && ahead && k.ahead !== ahead) {
      // Change just the age flag, preserving the other tab's position history.
      const marked = { ...k, ahead };
      D.unsaved = !A.keep(marked);
      if (D.unsaved && k.ahead === undefined && (k.run === false || k.more === false)) {
        // Old checkpoints wrote both booleans. Missing fields already read as false.
        // The omitted default leaves room for the clock flag even at quota.
        if (k.run === false) delete marked.run;
        if (k.more === false) delete marked.more;
        D.unsaved = !A.keep(marked);
      }
      if (!changed && !D.unsaved) D.saved = JSON.stringify(marked);
      return;
    }
    if (changed) {
      if (newer(k, w)) return;
      if (k.seen === w.seen) return;
      if (!knowsLastFix(w, k)) { const other = Watch.from(k); if (other) w.join(other, apart(k, w)); }   // this watch goes on from there, with what it missed
    }
    if (!sameRun && Math.abs(now() - w.seen) >= KEEP * 1000) return;
    const copy = { ...w.copy(), first: D.first, nav: D.nav, min: D.min,
      owner: D.owner ?? undefined, ahead };
    D.unsaved = !A.keep(copy);
    if (!D.unsaved) D.saved = JSON.stringify(copy);
  }
  function close() {
    if (!D) return;
    unwatch(); D = null; clearInterval(tick); clearTimeout(soon); soon = 0; G.clearLayers(); tab.hidden = true;
    if (card.classList.contains('dp')) { card.classList.remove('dp'); card.hidden = true; }
    A.wakeOff();
  }
  addEventListener('storage', e => {
    if (!D?.watch || D.claim || e.key !== 'sfc.driftOwner' || e.storageArea !== localStorage || e.newValue === null) return;
    if (e.newValue === JSON.stringify(endMarker(D.owner))) close();
  });
  function raise() { if (!D) return; A.clear(); card.classList.remove('brief', 'me'); card.classList.add('dp'); card.hidden = false; card.scrollTop = 0; put = {}; card.innerHTML = ''; A.aside(); show(); }
  function begin(o, w) { close(); D = o; if (w) watch(w); tick = setInterval(show, 3000); frameSoon(); raise(); }
  let turned = 0;   // when the buttons last changed under the finger: a double tap must not end the drift
  const go = (g, name) => { D.going = true; card.hidden = true; tab.hidden = false; A.startNav(ll(g.from), name); D.nav = g.from; if (D.mode === 'next') { D.routeOver = D.over; D.kept = 0; } D.navMin = D.mode === 'plan' ? D.min : 0; show(); };
  const ours = () => D.nav && A.navIs(D.nav);
  function end(said) {
    let was = D;
    if (!was?.watch || (A.owner() !== was.owner && A.owner() !== null)) { close(); return; }
    const k = A.kept(), own = !was.claim && belongs(k, was.owner);
    let marker = was.owner;
    if (!was.claim) {
      marker = endMarker(was.owner);
      // A tab ending a shared watch can still be behind the saved history.
      if (own && (newer(k, was.watch) || !knowsLastFix(was.watch, k))) {
        const savedWatch = Watch.from(k);
        if (savedWatch && !newer(k, was.watch) && k.seen !== was.watch.seen) was.watch.join(savedWatch, apart(k, was.watch));
        else if (savedWatch) was = { ...restoredCard(k, savedWatch), watch: savedWatch };
      } else if (own && k.seen === was.watch.seen && k.now?.[k.now.length - 1]?.t === k.seen) {
        // The same position stays historical even when this tab never saw the rollback.
        was.watch.restoreAge(k);
      }
      // A legacy record has no marker slot. Ending it can free that slot in a full store.
      // Nothing can be written at all: the drift and its GPS still end here.
      if (!A.keepOwner(marker) && !(own && A.keep(null) && A.keepOwner(marker))) {
        marker = A.owner(); if (A.kept()) said += ' This phone couldn’t clear its saved copy, so it may come back if the app opens again within 10 minutes.';
      }
      if (own && A.owner() === marker && belongs(A.kept(), D.owner)) A.keep(null);
    }
    close();
    A.toastUndo(said, () => {
      if (A.owner() !== marker || D?.watch) { A.say('A newer drift is already on this device.'); return; }
      newOwner(was);
      begin(was, was.watch);
    });
  }
  const DO = {
    x: () => { card.hidden = true; }, end: () => end('Drift ended.'),
    'go-start': () => go(D.plan, 'Drift start'), 'go-pass': () => go(D.goal, `Start pass ${D.goal.n}`),
    'go-live': () => { if (ours()) A.stopNav(); D.first = D.plan; D.mode = 'live'; D.going = false; turned = performance.now(); frameSoon(); newOwner(D); watch(); show(); },
    'see-3d': () => A.bottom3d?.(),
    'go-next': () => { const W = D.watch, at = W.state(now()).st, cur = at === 'drift' || ((at === 'lost' || at === 'rough') && ripe(W.now)) ? W.now : W.passes[W.passes.length - 1]; if (!cur) return; turned = performance.now(); D.pass = cur; D.used = cur[0].t; D.nextHand = cur === W.now; D.over = 0; D.mode = 'next'; frameSoon(); show(); },
    left: () => { D.over = D.over < 0 ? D.over - STEP : -STEP; frameSoon(); show(); }, right: () => { D.over = D.over > 0 ? D.over + STEP : STEP; frameSoon(); show(); }, same: () => { D.over = 0; frameSoon(); show(); },
    back: () => { if (!D.nextHand) { DO.end(); return; } D.mode = 'live'; D.used = 0; D.nav = null; D.kept = 0; frameSoon(); show(); },
  };
  for (const m of [15, 30, 60]) DO['m' + m] = () => { D.min = m; A.keepMin(m); frameSoon(); show(); };
  card.addEventListener('click', e => { const b = e.target.closest('[data-dp]'); if (b && D && !b.disabled && !((b.dataset.dp === 'end' || b.dataset.dp === 'back') && performance.now() - turned < 700)) DO[b.dataset.dp](); });
  tab.onclick = () => { if (ours() && (D.mode === 'next' || nearStart())) A.navHide(true); frameSoon(); raise(); };
  new MutationObserver(() => { if (!D) return; if (card.hidden || !card.classList.contains('dp')) { if (card.hidden && card.classList.contains('dp')) { card.classList.remove('dp'); return; } if (D.mode === 'plan' && !D.going) close(); else show(); } }).observe(card, { attributes: true, attributeFilter: ['hidden', 'class'] });
  new MutationObserver(() => { if (D) again(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-sd'] });
  addEventListener('resize', () => { if (D && up()) { frameSoon(); again(120); } }); document.addEventListener('visibilitychange', () => { if (D && document.visibilityState === 'visible') again(); });
  function resume(k) {   // the app was loaded again mid-drift: go on, unless the last position is over 10 minutes old
    const owner = A.owner(), expired = k && Math.abs(now() - k.seen) >= KEEP * 1000;
    const w = !expired && Watch.from(k);
    if (!w) { if (k && JSON.stringify(A.kept()) === JSON.stringify(k)) A.keep(null); return; }
    if (!belongs(k, owner) || owner?.[0] === '-') return;
    D = { ...restoredCard(k, w), owner, saved: JSON.stringify(k), kept: now() };
    tick = setInterval(show, 3000); watch(w); show();
  }
  function restoredCard(k, w) {
    const line = g => g && [g.from, g.to].every(p => p && [p.lat, p.lon].every(ok)) && g.v && [g.v.u, g.v.v].every(ok) && ok(g.min) ? { from: g.from, to: g.to, v: vec(g.v.u, g.v.v), min: g.min } : null, nav = k.nav && [k.nav.lat, k.nav.lon].every(ok) ? k.nav : null;
    const d = { mode: 'live', at: w.now[w.now.length - 1], min: [15, 30, 60].includes(k.min) ? k.min : 30, over: 0, first: line(k.first), nav };
    // Go To already keeps the exact start. Recover the side and whole steps from that pass, even if thinning shifted its heading.
    const pass = ripe(w.now) ? w.now : w.passes[w.passes.length - 1], hand = pass === w.now;
    if (pass && nav && A.navIs(nav, `Start pass ${w.passes.length + (hand ? 2 : 1)}`)) {
      const [x, y] = xy(pass[0], nav), v = way(pass), feet = Math.hypot(x, y) * FT;
      const over = Math.round(feet / STEP) * STEP * (x * v.v - y * v.u < 0 ? -1 : 1);
      if (Math.abs(over) <= 2000 && Math.abs(Math.abs(over) - feet) < 1)
        Object.assign(d, { mode: 'next', pass, used: pass[0].t, nextHand: hand, over, routeOver: over, going: true });
    }
    return d;
  }
  // The drift as the 3-D view shows it: the card's own line and words, never worked out twice. null without a watched drift.
  const plain = html => { const e = document.createElement('div'); e.innerHTML = html; for (const b of e.querySelectorAll('button')) b.remove(); return e.textContent.trim(); };
  function seen() {
    if (!D?.watch || D.mode === 'plan') return null;
    if (D.said?.st !== D.watch.state(now()).st) { show(); if (!D?.watch) return null; }   // the GPS went or came back since the card was drawn: its old line isn't this moment's
    const s = D.watch.state(now()), M = D.said || {}, W = D.watch, dim = s.st === 'lost' || s.st === 'rough', put = p => ({ lat: p.lat, lng: p.lon });
    // While a next pass is looked at, what it crosses is the card's: here stays what's said of the boat's own place.
    if (D.mode !== 'live') return { st: s.st, dim, past: [], line: [], red: (M.own?.red || []).map(x => plain(x.txt)), notes: (M.own?.notes || []).map(plain), words: s.future ? 'The phone’s clock changed. Waiting for a new GPS position.' : '' };
    const run = M.run;
    const f = run && fan(run.at, run.v, run.t, 'boat');
    return { st: s.st, dim, kn: M.v ? M.v.kn : null, way: M.v && sure(M.v, 'boat') ? comp(M.v.to) : '', to: M.v && sure(M.v, 'boat') ? M.v.to : null, min: M.min || 0,
      past: thin(W.now).filter(p => W.seen - p.t <= 6e5).map(p => ({ ...put(p), t: (p.t - W.seen) / 6e4 })), line: run ? run.a : [], end: run ? run.t : 0,
      fan: f && { left: f.left.map(put), right: f.right.map(put) }, red: (M.red || []).map(x => plain(x.txt)), notes: (M.notes || []).map(plain), words: plain(M.warn || '') };
  }
  // Where the planner itself last saw the boat. stale: it no longer takes the GPS's word for it (lost, or rough), or the app was opened again and has none yet.
  const place = () => { const W = D?.watch, p = W && W.now[W.now.length - 1], st = p && W.state(now()).st; return p ? { lat: p.lat, lng: p.lon, t: W.seen, stale: st === 'lost' || st === 'rough' } : null; };
  // Trip Plan uses the same vector, limits, protected waters and boat watch as the map.
  // Use the same projection and depth grids as Map. Read device storage only.
  // Never request a tile for a private stop or substitute invented depth lines.
  async function planDepth(layer, status, left, top, scale) {
    const dl = window.SFCDepth;
    if (!dl) return;
    const { M, N, PAD, SCALE, NODATA } = dl;
    const grid = new Float32Array(M*M).fill(NODATA);
    let missing = N*N, low = Infinity, high = -Infinity;
    for (let z = 15; z >= 9 && missing && layer.isConnected; z--) {
      const ratio = 2 ** (15-z), x0 = left/ratio, y0 = top/ratio;
      const dx = 340/(scale*ratio*N), dy = 222/(scale*ratio*N);
      if (dx > 2 || dy > 2) continue;
      const tiles = [];
      for (let y = Math.floor(y0/N); y <= Math.floor(y0/N+dy); y++)
        for (let x = Math.floor(x0/N); x <= Math.floor(x0/N+dx); x++)
          tiles.push([z,x,y]);
      await Promise.all(tiles.map(async key => {
        const g = await dl.savedGrid(...key);
        if (!g || !layer.isConnected) return;
        const ox = x0 - key[1]*N, oy = y0 - key[2]*N;
        for (let j = 0; j < N; j++) {
          const y = oy + (j+.5)*dy;
          if (y < 0 || y >= N) continue;
          for (let i = 0; i < N; i++) {
            const x = ox + (i+.5)*dx, k = (j+PAD)*M+i+PAD;
            if (x < 0 || x >= N || grid[k] !== NODATA) continue;
            const ft = dl.sample(g,x,y);
            if (!ok(ft)) continue;
            grid[k] = -ft*SCALE/dl.FT;
            low = Math.min(low,ft); high = Math.max(high,ft); missing--;
          }
        }
      }));
    }
    if (!layer.isConnected || high <= low) return;
    const unit = 10 ** Math.floor(Math.log10(Math.max(1,(high-low)/9)));
    const step = unit * [1,2,5,10].find(k => k*unit*10 >= high-low);
    const levels = Array.from({length:10}, (_,i) => (Math.floor(low/step)+1+i)*step).filter(f => f>0 && f<high);
    const paths = [], labels = [];
    for (const {ft,lines} of dl.contours(grid, levels)) {
      let marked = false;
      for (const line of lines) {
        const pts = line.map(([x,y]) => [+(x*340/N).toFixed(1),+(y*222/N).toFixed(1)]);
        paths.push(`<polyline points="${pts.join(' ')}"/>`);
        if (marked || pts.length < 30) continue;
        const pos = pts.find(([x,y]) => x>25 && x<299 && y>13 && y<194 &&
          !labels.some(l => Math.abs(x-l.x)<55 && Math.abs(y-l.y)<24));
        if (pos) { labels.push({x:pos[0],y:pos[1],ft}); marked = true; }
      }
    }
    if (!paths.length) return;
    layer.innerHTML = `<g fill="none" stroke="currentColor" opacity=".5" stroke-width=".8">${paths.join('')}</g>` +
      labels.map(({x,y,ft}) => `<text x="${x}" y="${y}" class="drpFt">${ft} ft</text>`).join('');
    status.textContent = missing ? 'Some depth lines aren’t on this phone.' : '';
    status.hidden = !missing;
  }

  function planChart(p, path) {
    const { from, end, outline, v } = path || {};
    const project = q => map.project(ll(q),15);
    const at = project(from || p);
    const bounds = L.bounds(path ? outline.map(project) : [at]);
    const size = bounds.getSize();
    const scale = Math.min(228/Math.max(1,size.x),137/Math.max(1,size.y), 3);
    const left = bounds.getCenter().x-170/scale, top = bounds.getCenter().y-111/scale;
    const point = q => { const a = project(q); return [Math.round((a.x-left)*scale), Math.round((a.y-top)*scale)]; };
    const marks = path ? [[from,p ? 'Start here' : 'Boat now','start'],[end,'In 15 min','end']] : [];
    if (p) marks.push([p,'Your spot','spot']);
    const pins = marks.map(([q]) => point(q)), boxes = [];
    const tags = marks.map(([,name,kind],i) => {
      const [x,y] = pins[i];
      // Prefer the spot below and the endpoints above, then fit steep drifts.
      const choices = [];
      for (const [u,w] of [[0,-34],[0,34],[-59,0],[59,0],[-53,-32],[53,-32],[-53,32],[53,32]]) {
        const a = Math.max(46,Math.min(294,x+u)), b = Math.max(18,Math.min(184,y+(kind==='spot'?-w:w)));
        if (boxes.some(([px,py]) => Math.abs(a-px)<92 && Math.abs(b-py)<31)) continue;
        if (pins.some(([px,py]) => Math.abs(a-px)<54 && Math.abs(b-py)<22)) continue;
        choices.push([a,b]);
      }
      const [a,b] = choices[0] || [50+i*110,17];
      boxes.push([a,b]);
      return `<g class="drpPin ${kind}"><path d="M${x} ${y}L${a} ${b}" stroke="currentColor" stroke-width="1.5"/>
        <rect x="${a-43}" y="${b-13}" width="86" height="26" rx="6" fill="currentColor" stroke="var(--paper)"/>
        <text x="${a}" y="${b+5}" fill="var(--paper)">${name}</text>
        <circle cx="${x}" cy="${y}" r="8" stroke-width="2.5" stroke="var(--paper)" fill="currentColor"/>
        <circle cx="${x}" cy="${y}" r="${kind==='end'?5:2.5}" fill="var(--paper)"/></g>`;
    });
    const route = path ? `<polygon points="${outline.map(point).join(' ')}" fill="currentColor" fill-opacity=".18" stroke="currentColor" stroke-dasharray="4 3"/>
      <path d="M${pins[0]}L${pins[1]}" stroke="var(--paper)" stroke-width="6"/>
      <path d="M${pins[0]}L${pins[1]}" stroke="currentColor" stroke-width="3"/>
      <path transform="translate(${point(move(from,v,610))}) rotate(${v.to})" d="M0 -7L6 6L0 4L-6 6Z" fill="currentColor"/>` : '';
    const feetPerPixel = 40075017*Math.cos((from || p).lat*R)*FT/(256*32768*scale);
    const bar = [10,20,50,100,200,300,500,1000,2000,5000].filter(f => f/feetPerPixel<65).pop();
    const html = `<svg viewBox="0 0 340 222" role="img" aria-label="${path?esc(marks.map(m=>m[1]).join(', '))+'. Drift toward '+comp(v.to)+'. Shading shows uncertainty.' : 'Your spot only.'} North up.">
      <g data-depth></g>${route}${tags.join('')}
      <text x="324" y="16" fill="currentColor">N</text><path d="M324 20l-6 13 6-3 6 3z" fill="currentColor"/>
      ${bar?`<path d="M12 196v4h${bar/feetPerPixel}v-4" fill="none" stroke="currentColor" stroke-width="2"/><text x="37" y="215" class="drpFt">${bar} ft</text>`:''}
      <text x="273" y="215" class="drpFt">Planning only</text></svg>
      <p data-depth-note>Depth lines aren’t on this phone.</p>`;
    return { html, draw: root => planDepth(root.querySelector('[data-depth]'),root.querySelector('[data-depth-note]'),left,top,scale) };
  }

  // Only the preview is local. Never replace a running watch, write a spot, or start navigation.
  function planner(host, opt) {
    const { spots, hours, stamp } = opt, $p = s => host.querySelector(s);
    const pacific = new Intl.DateTimeFormat('en-US', {
      timeZone: 'America/Los_Angeles', weekday: 'short', hour: 'numeric', minute: '2-digit'
    });
    const dayTime = t => pacific.format(t).replace(',', '').replace(':00', '');
    const choices = rows => rows.map((s, i) => `<option value="${i}">${esc(s)}</option>`).join('');
    let measured = !!D?.watch, index = 0, slot = hours.findIndex(h => h.time >= now()), timer;
    if (slot < 0) slot = 1;
    // Warning refreshes rebuild the DOM. Restore the original stop, never its old index.
    const same = (a, b) => a?.lat === b?.lat && a?.lon === b?.lon && a?.name === b?.name;
    if (opt.keep) {
      measured = opt.keep.measured;
      index = spots.findIndex(p => same(p, opt.keep.spot));
      slot = hours.findIndex(h => h.time === opt.keep.time);
    }
    host.driftChoice = () => ({ measured, spot: spots[index], time: hours[slot]?.time });
    host.insertAdjacentHTML('beforeend', `<div class="drp">
      <div class="drpHead"><b>Drift plan</b><span>${esc(opt.day)} · Pacific</span></div>
      <div data-answer aria-live="polite"></div>
      <div data-day class="drpTabs" role="group" aria-label="Forecast time">${hours.map((h,i) =>
        `<button type="button" data-hour="${i}">${esc(h.label)}</button>`).join('')}</div>
      <div data-chart></div>
      <div data-range></div>
      <button type="button" data-show hidden>Show start on map <span aria-hidden="true">→</span></button>
      <button type="button" data-choose hidden>Choose another time</button>
      <button type="button" data-trial><small></small>Try a 3-minute drift <span aria-hidden="true">›</span></button>
      <details class="drpHow"><summary>How this was worked out</summary>
        <div data-source></div>
        <div class="drpTabs"><button type="button" data-measured>Measured drift</button><button type="button" data-forecast>Forecast drift</button></div>
        <div class="drpFields"><label>Spot<select data-spot>${choices(spots.map(p => p.name))}</select></label>
          <button type="button" data-fish>Fish · ${esc(opt.fish)}</button></div>
        <p>Depth lines use the saved chart on this phone. For planning only. Check your chart and surroundings.</p>
      </details></div>`);

    function prediction(p, h) {
      if (!ok(h.time) || h.time < now()) return { reason: 'That time has passed. Choose a later time.' };
      if (barred(p) || A.harbor(p)) return { reason: 'No first guess inside a harbor.' };
      let input;
      try { input = opt.at(p, h.time); }
      catch { return { reason: 'Wind or current forecast unavailable.' }; }
      const { wind, current, issued, origin } = input || {};
      const problems = [];
      if (!wind || !ok(wind.kt) || wind.kt < 0 || !ok(wind.dir) || wind.dir < 0 || wind.dir > 360 || !ok(issued)) problems.push('Wind forecast unavailable.');
      else if (!ok(opt.windAge) || issued > now() || now() - issued > opt.windAge) problems.push('Wind forecast too old or time unverified.');
      if (!current || !ok(current.u) || !ok(current.v) || !ok(origin)) problems.push('Current forecast unavailable.');
      else if (!ok(opt.currentAge) || origin > now() || now() - origin > opt.currentAge) problems.push('Current forecast too old or time unverified.');
      if (problems.length) return { reason: problems.join(' ') };
      const v = guess(current, wind);
      if (!sure(v) || !ok(v.kn)) return { reason: 'Too slow to estimate a direction.' };
      const from = start(p, v, 5);
      if (!from) return { reason: 'No start outside the harbor.' };
      const c = vec(current.u, current.v);
      return { v, from, source: `Wind ${Math.round(wind.kt)} kn${wind.kt ? ' from ' + comp(wind.dir) : ''} · Current ${kn(c)}.
        Wind forecast issued ${stamp(issued)} Pacific.
        Current forecast for ${dayTime(h.time)} · Based on ${dayTime(origin)} radar.` };
    }

    function measurement() {
      const s = D?.watch?.state(now());
      if (s?.st !== 'drift') return { reason: s?.st === 'lost' || s?.st === 'rough' ? 'GPS signal too old or uncertain.'
        : 'Drift in neutral for 3 minutes with a steady GPS signal to measure your boat’s drift.' };
      if (!sure(s.v, 'boat')) return { reason: 'Measured drift too slow to call a direction.' };
      return { v: s.v, from: s.at, source: 'Measured by this boat’s GPS at ' + stamp(s.at.t) + ' Pacific.' };
    }

    const bearing = d => ['north','north-northeast','northeast','east-northeast','east','east-southeast','southeast','south-southeast',
      'south','south-southwest','southwest','west-southwest','west','west-northwest','northwest','north-northwest'][Math.round((d+360)/22.5)%16];
    function result({ reason, from, v, source }, p) {
      const warn = text => `<p class="drpNote">${text}</p>`;
      const unavailable = alerts => ({
        lead: `<p class="drpLead">No drift estimate${!measured && hours[slot] ? ' for '+esc(hours[slot].label) : ''}.</p>${alerts}`
      });
      if (reason) return unavailable(warn(reason));
      const kind = measured ? 'boat' : 'guess', mins = 15;
      const run = line(from, v, mins, true, true);
      if (!run.a.length) return unavailable(warn('The line would reach land or a harbor. No estimate shown.'));
      const edges = run.stop ? null : edgesOf(from, v, mins, kind), x = crosses(run.a, 'plan', edges);
      const alerts = [...x.red.map(r => r.txt), ...x.note].map(warn).join('');
      if (run.stop) return unavailable(alerts+warn('The line would reach land or a harbor. No estimate shown.'));
      if (x.red.length) return unavailable(alerts);
      const end = run.a[run.a.length-1], dist = far(from, end);
      const feet = n => `${Math.round(n).toLocaleString('en-US')} ft`;
      const outline = [...edges.left, ...edges.right.slice().reverse()];
      let sentence = `Your boat is drifting ${bearing(v.to)} at ${v.kn.toFixed(1)} kn.`;
      if (!measured) {
        const offset = far(p, from);
        sentence = `<strong>Start ${feet(Math.round(offset.ft/10)*10)} ${bearing(offset.to)} of ${esc(p.name)}.</strong> You’ll likely drift ${bearing(v.to)} over your spot in about 5 minutes.`;
      }
      return {
        lead: `<p class="drpLead">${sentence}</p>${alerts}`,
        path: { from, end, outline, v },
        range: `<p>The shaded area shows where you could drift. <b>You could be ${feet(side(kind,mins))} or more off in 15 minutes.</b></p>`,
        source: `<p>${measured ? 'Measured drift' : 'First guess'} · ${v.kn.toFixed(1)} kn ${comp(v.to)} · ${feet(dist.ft)} in 15 minutes.</p><p>${esc(source)}</p>`
      };
    }

    const putHtml = (selector, html) => {
      const el = $p(selector);
      if (el.last === html) return;
      el.innerHTML = html;
      el.last = html;
    };
    function render() {
      if (!host.open || !host.isConnected) { clearInterval(timer); return; }
      putHtml('.drpHead span', measured ? 'Boat GPS' : esc(opt.day)+' · Pacific');
      $p('[data-measured]').setAttribute('aria-pressed', measured);
      $p('[data-forecast]').setAttribute('aria-pressed', !measured);
      $p('.drpFields').hidden = $p('[data-day]').hidden = measured;
      $p('[data-spot]').selectedIndex = index;
      const p = measured ? null : spots[index], h = hours[slot];
      host.querySelectorAll('[data-hour]').forEach((b,i) => b.setAttribute('aria-pressed', i === slot));
      let r;
      try {
        const input = measured ? measurement() : !p ? { reason: 'Stop unavailable. Choose a spot.' }
          : !h ? { reason: 'Time unavailable. Choose a time.' } : prediction(p,h);
        r = result(input,p);
      } catch { r = {lead:'Drift unavailable.'}; }
      putHtml('[data-answer]',r.lead);
      putHtml('[data-range]',r.range || '');
      putHtml('[data-source]',r.source || '');
      const chart = $p('[data-chart]'), key = JSON.stringify([p,r.path?.from,r.path?.end]);
      if (chart.last !== key) {
        chart.last = key;
        chart.innerHTML = '';
        if (p || r.path) {
          try {
            const view = planChart(p, r.path);
            chart.innerHTML = view.html;
            view.draw(chart).catch(() => {}); // Leave the visible missing-depth notice.
          } catch { chart.textContent = 'Chart unavailable.'; }
        }
      }
      const startPoint = !measured && r.path?.from;
      $p('[data-show]').hidden = !startPoint;
      $p('[data-choose]').hidden = measured || !!r.path || !p;
      $p('[data-trial]').hidden = !!D?.watch;
      putHtml('[data-trial] small',startPoint ? 'Once you’re at the start' : 'At your spot, with a steady GPS signal');
      return startPoint;
    }
    $p('[data-spot]').onchange = e => { index = +e.target.value; render(); };
    $p('[data-show]').onclick = () => {
      // Recheck the exact start and all warnings if the tap beats the next refresh.
      const last = $p('[data-answer]').last, chart = $p('[data-chart]').last;
      const from = render();
      if (from && last === $p('[data-answer]').last && chart === $p('[data-chart]').last) opt.showStart(from);
    };
    $p('[data-choose]').onclick = () => {
      const button = $p('[data-hour][aria-pressed="true"]') || $p('[data-hour]');
      button.focus();
      button.scrollIntoView({block:'center'});
    };
    $p('[data-fish]').onclick = opt.changeFish;
    $p('[data-measured]').onclick = () => { measured = true; render(); };
    $p('[data-forecast]').onclick = () => { measured = false; render(); };
    host.querySelectorAll('[data-hour]').forEach(b => b.onclick = () => { slot = +b.dataset.hour; render(); });
    $p('[data-trial]').onclick = () => {
      if (D?.watch || !host.open || !host.isConnected) return;
      opt.leave();
      const trial = { mode:'live', min:15, over:0 };
      newOwner(trial);
      begin(trial, new Watch());
      measured = true; render();
    };
    function update() { clearInterval(timer); if (host.open) { render(); timer = setInterval(render, 3000); } }
    host.ontoggle = update;
    update();
  }

  resume(A.kept());
  return { planner, place, close, on: () => !!(D && D.watch), offer: (la, lo) => !barred({ lat: la, lon: lo }), plan: (l, min) => { end('That ended the drift you were on.'); begin({ mode: 'plan', at: pt(l), min: [15, 30, 60].includes(min) ? min : 30, over: 0 }); }, retry: () => { if (D && D.watch) { const w = D.watch; unwatch(); watch(w); show(); } }, state: () => D, show, seen };
}

window.SFCDrift = { guess, sure, start, move, side, fan, Watch, way, next, runs, shut, within, enters, fanTouch, southOf, offer, barred, DANA, attach };
})();
