/* Drift planner (spec: "Drift planner for halibut and rockfish"; Kyle approved it Dec 25, 2026). First the math (tools/test_drift_math.mjs), then the card and the lines
   (tools/test_drift_planner.py), which app.js starts with attach(). All of it runs on the phone from what's already there; a drift is never sent anywhere.
   Speeds are m/s toward east (u) and north (v), with kn and to (degrees true) worked out beside them. Fan widths and drops are in feet. */
(() => {
'use strict';
const KN = .514444, FT = 3.28084, R = Math.PI / 180, M = 111195, ok = Number.isFinite;
const PUSH = .05;                       // a small boat's drift from the wind, as a share of its speed: search-and-rescue tables give 3 to 7%
const MIN_KN = { guess: .3, boat: .1 }; // under this the way it drifts can't be called: slower than its own doubt
const NEED = 180, KEEP = 600, OLD = 60, ENGINE = 2.5, ROUGH = 50;   // seconds to watch, seconds kept, a position's age; knots; meters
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

// Watches the boat's positions. Straight-line fit over the last 10 minutes; the engine (over 2.5 knots) ends a pass; a gap starts it over.
class Watch {
  constructor() { this.now = []; this.passes = []; this.late = []; this.run = false; this.seen = 0; this.roughAt = 0; }
  end() { const p = this.now; this.now = []; if (p.length > 1 && p[p.length - 1].t - p[0].t >= NEED * 1000) this.passes.push(p); }
  fix(f) {
    if (!f || ![f.lat, f.lon, f.t].every(ok) || f.t <= this.seen) return;
    if (!(f.acc <= ROUGH)) { this.roughAt = Math.max(this.roughAt, f.t); return; }
    if (this.seen && f.t - this.seen > OLD * 1000) { this.end(); this.run = false; this.late = []; }
    this.seen = f.t; this.now.push({ lat: f.lat, lon: f.lon, t: f.t }); this.late = this.late.filter(p => f.t - p.t <= 30000); this.late.push(f);
    const l = this.late, kn = l.length > 3 && f.t - l[0].t >= 20000 ? pace(l) : null; if (kn == null) return;
    if (kn > ENGINE) { if (!this.run) { const t = l[0].t; this.now = this.now.filter(p => p.t <= t); this.end(); this.run = true; } this.now = [f]; }
    else if (this.run) { this.run = false; this.now = [f]; }
  }
  state(t) {
    if (!this.seen) return { st: this.roughAt ? 'rough' : 'wait', min: 0, passes: this.passes };
    if (t - this.seen > OLD * 1000) return { st: this.roughAt > this.seen && t - this.roughAt <= OLD * 1000 ? 'rough' : 'lost', min: 0 };
    const p = this.now, min = (p[p.length - 1].t - p[0].t) / 6e4; if (this.run) return { st: 'engine', min: 0 };
    if (min * 60 < NEED || p.length < 6) return { st: 'wait', min };
    return { st: 'drift', min, v: fit(p.filter(q => this.seen - q.t <= KEEP * 1000)), at: p[p.length - 1] };
  }
}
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
function enters(pts, areas) {   // the first closed area the line gets into: { name, t (min), area }; looks every 60 ft or closer between samples
  for (let i = 0; i < pts.length; i++) { const p = pts[Math.max(0, i - 1)], q = pts[i], [x, y] = xy(p, q), n = Math.max(1, Math.ceil(Math.hypot(x, y) / 18));
    for (let k = 1; k <= n; k++) { const f = k / n, s = { lat: p.lat + (q.lat - p.lat) * f, lon: p.lon + (q.lon - p.lon) * f }; for (const a of areas) if (shut(a) && within(a, s)) return { name: a.name, t: p.t + (q.t - p.t) * f, area: a }; } }
  return null;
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
    const at = ll(p); let d = A.depthAt(at), r = A.rock(at), wait = false; const k = A.tile(at);
    if (d === undefined) {
      const was = asked.get(k); if (!was) { asked.set(k, { t: now(), busy: true }); A.fetchDepth(at).then(() => asked.delete(k), () => asked.set(k, { t: now() })).then(again); }
      else if (!was.busy && now() - was.t > 30000) asked.delete(k);
      wait = !was || !!was.busy; d = null;
    }
    const doubt = A.depthDoubt(at, d); if (r === undefined) { D.rockT = D.rockT || now(); if (now() - D.rockT < 8000) { wait = true; again(400); } r = null; }   // the rock map's piece didn't come: said as not mapped
    return { ...p, d: doubt ? null : d, doubt, r, wait };
  }
  function line(from, v, min) {   // every point of a straight drift, cut where it meets land or Dana Point Harbor
    const a = []; for (let i = 0; i <= 120; i++) { const t = min * i / 120, p = move(from, v, t * 60); if (barred(p)) return { a, stop: 'harbor', t }; const s = sample({ ...p, t }); if (s.d != null ? s.d <= 0 : A.land(p)) return { a, stop: 'land', t }; a.push(s); }
    return { a, stop: '', t: min };
  }
  const tidy = a => { for (let i = 1; i < a.length - 1; i++) if (a[i - 1].r === a[i + 1].r) a[i].r = a[i - 1].r; return a; };   // one odd point isn't a stretch
  // closed water and other lines the drift crosses: { red: said first, in red; note: said after }
  function crosses(a, word) {
    const red = [], note = [], areas = A.areas(), at = t => t < .5 ? `${word === 'Next pass' ? 'The next pass starts' : word === 'live' ? 'The boat is' : 'This drift starts'} inside` : `${word === 'live' ? 'The boat enters' : word === 'Next pass' ? 'The next pass enters' : 'This drift enters'}`, when = t => t < .5 ? '' : ` ${word === 'live' ? 'in' : 'at'} about ${Math.round(t)} min`;
    if (!areas) note.push('The reserve map hasn’t loaded, so this line isn’t checked against the reserves.');
    else for (const x of areas.filter(shut)) { const hit = enters(a, [x]); if (hit) red.push({ t: hit.t, txt: `${at(hit.t)} ${esc(x.full || x.name)}${when(hit.t)}: ${esc(x.rule.replace(/\.$/, ''))}.`, area: x }); }
    if (areas) for (const x of areas.filter(q => !shut(q))) { const p = a.find(q => within(x, q)); if (p) note.push(`${at(p.t)} ${esc(x.full || x.name)}${when(p.t)}: ${esc(x.rule.replace(/\.$/, ''))}.`); }
    const g = a.find(q => A.gea(ll(q))); if (g) { const txt = `${at(g.t)} a Groundfish Exclusion Area${when(g.t)}: closed to rockfish, lingcod, sculpin and other groundfish all year. No fishing there for anything else with groundfish aboard.`; if (A.groundfish()) red.push({ t: g.t, txt, gea: true }); else note.push(txt); }
    const m = a.find(q => A.mexico(ll(q))); if (m) note.push(`${m.t < .5 ? 'Mexican waters' : `Mexican waters from about ${Math.round(m.t)} min`}: ${A.MEXICO}`);
    red.sort((p, q) => p.t - q.t); return { red, note, bad: p => red.some(x => x.gea ? A.gea(ll(p)) : within(x.area, p)) };
  }
  function bottomSay(a) {   // the bottom in words
    if (!a.length || a.some(p => p.wait)) return a.length ? 'Checking the bottom…' : '';
    const say = []; if (a.every(p => p.doubt)) say.push('NOAA’s depth sources disagree here, so no depths are shown.'); else if (a.some(p => p.doubt)) say.push('Depths are uncertain in the gray part: NOAA’s sources disagree there.');
    if (a.every(p => p.d == null && !p.doubt)) say.push('Depths for this water aren’t on the phone.');
    const u = runs(a), name = { rock: 'rock', soft: 'sand or mud', unmapped: 'not mapped' };
    if (u.every(x => x.k === 'unmapped')) say.push(`Rock and sand aren’t mapped here${a.some(p => p.d != null) ? ', so this shows depth only' : ''}.`);
    else if (u.length === 1) say.push(`${cap(name[u[0].k])} the whole way, on the state’s map.`);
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
  function drawLine(from, v, min, kind, a, bad, ticks) {   // the fan, the dashed line, a dot every so many minutes, and red where it's closed
    const f = fan(from, v, min, kind), c = ink(); G.addLayer(L.polygon([...f.left, ...f.right.slice().reverse()].map(ll), shape({ color: nv() ? c : '#fff', weight: 1.2, opacity: .9, fillColor: nv() ? c : '#fff', fillOpacity: .26 })));
    const pts = a.map(ll); G.addLayer(L.polyline(pts, shape({ color: nv() ? '#000' : '#fff', weight: 8, opacity: .95 }))); G.addLayer(L.polyline(pts, shape({ color: c, weight: 4, dashArray: '10 7' })));
    let run = []; for (const p of [...a, null]) { if (p && bad(p)) { run.push(p); continue; } if (run.length) G.addLayer(L.polyline(run.map(ll), shape({ color: nv() ? '#ff2a00' : '#d3121f', weight: 7 }))); run = []; }
    for (let m = ticks; m <= min + .01; m += ticks) G.addLayer(L.circleMarker(ll(move(from, v, m * 60)), shape({ radius: 5, color: c, weight: 2.5, fillColor: nv() ? '#000' : '#fff', fillOpacity: 1 })));
  }
  const thin = p => { const o = []; for (const q of p) if (!o.length || q.t - o[o.length - 1].t >= 10000) o.push(q); if (p.length && o[o.length - 1] !== p[p.length - 1]) o.push(p[p.length - 1]); return o; };
  function drawPass(p, n) { const l = thin(p).map(ll); if (l.length < 2) return; G.addLayer(L.polyline(l, shape({ color: nv() ? '#000' : '#fff', weight: 7, opacity: .9 }))); G.addLayer(L.polyline(l, shape({ color: ink() === '#0b1a24' ? '#ff7a1a' : ink(), weight: 4 }))); if (n) { const [x, y] = beside(way(p), 24); tag(pt(l[l.length >> 1]), `Pass ${n}`, '', [-x, -y]); } }
  function drawGuess() { const g = D.first; if (!g) return; const l = [g.from, g.to].map(ll); G.addLayer(L.polyline(l, shape({ color: '#fff', weight: 5, opacity: .6 }))); G.addLayer(L.polyline(l, shape({ color: nv() ? '#ff5a4a' : '#6b7780', weight: 2.5, dashArray: '3 7' }))); }
  function tagGuess() { const g = D.first; if (!g || D.mode !== 'live') return; for (let i = 12; i > 3; i--) { const p = { lat: g.from.lat + (g.to.lat - g.from.lat) * i / 12, lon: g.from.lon + (g.to.lon - g.from.lon) * i / 12 }; if (inSight(p, 56, 18)) { tag(p, 'First guess', 'gh'); return; } } }   // at the guess's end, or as far along it as the screen shows

  // ----- the side view -----
  function side2(cv, a, { boat = null, mark = null, end = '' } = {}) {   // depth along the line by minute, colored by what the bottom is; boat, mark: minutes where the boat and the spot are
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
    if (boat == null) { chip('Start', 5, 'left'); chip(`${Math.round((T1 - T0) / 2)} min`, W / 2, 'center'); chip(`${Math.round(T1 - T0)} min`, W - 5, 'right'); }
    else { const x = X(boat); c.fillStyle = N ? 'rgba(0,0,0,.5)' : dark ? 'rgba(5,15,22,.45)' : 'rgba(255,255,255,.5)'; c.fillRect(0, 0, x, H); c.strokeStyle = N ? '#ff5a4a' : '#e8112d'; c.lineWidth = 2.5; c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); if (T1 - boat > .5) { chip('Boat now', x + 8, 'left'); chip(end || `${Math.round(T1 - boat)} min ahead`, W - 5, 'right'); } else chip('Boat now', x - 8, 'right'); }
    if (mark != null && mark <= T1) { c.strokeStyle = N ? '#ff5a4a' : '#ff00c8'; c.lineWidth = 2.5; c.beginPath(); c.moveTo(mx, 16); c.lineTo(mx, H); c.stroke(); c.fillStyle = N ? '#ff5a4a' : dark ? '#ff9be9' : '#b8008f'; font(700, 12); c.textAlign = 'center'; c.fillText('Your spot', Math.min(W - 30, Math.max(30, mx)), 12); }
  }

  // ----- what each card says: { title, seg, nums, red, warn, say, note, row, fine, a, boat, mark } -----
  const btn = (k, t, cls = '', off = false) => `<button type="button" class="btn ${cls}" data-dp="${k}"${off ? ' disabled' : ''}>${t}</button>`, num = (b, s) => `<div><b>${b}</b>${s}</div>`;
  const STOPS = { land: t => `The line reaches land ${mins(t).replace('about', 'at about')}.`, harbor: t => `The line stops at Dana Point Harbor, ${mins(t)} along.` };
  function plan() {
    const p = D.at, lead = D.min / 3, harbor = A.harbor(p), { w, c } = D.going && D.air ? D.air : D.air = { w: harbor ? null : A.wind(p), c: harbor ? null : A.current(p) }, g = guess(c, w), good = sure(g), M = { title: 'Drift plan', seg: true, a: [], red: [], notes: [] };
    const src = [w && `Wind ${w.kt < 1 ? 'calm' : `${Math.round(w.kt)} kn from ${comp(w.dir)}`} (forecast${w.made ? `, ${w.made}` : ''}).`, c && `Current ${Math.hypot(c.u, c.v) / KN < .1 ? 'under 0.1 kn' : `${(Math.hypot(c.u, c.v) / KN).toFixed(1)} kn to ${comp(Math.atan2(c.u, c.v) / R)}`} (${c.from}).`].filter(Boolean).join(' ');
    const none = t => { D.plan = null; M.warn = `${t} Drift in neutral for 3 minutes and the line comes from your boat.`; M.row = btn('go-live', 'Start drifting', 'go'); M.fine = src; const s = [sample({ ...p, t: 0 })]; M.nums = s[0].d > 0 ? num(`${Math.round(s[0].d).toLocaleString('en-US')} ft`, 'Depth at your spot') : ''; const x = crosses(s, 'plan'); M.red = x.red; M.notes = x.note; G.addLayer(spotDot(p)); return M; };
    if (harbor) return none('No first guess in here: the radar doesn’t see inside harbors and bays.');
    if (!g) return none(`No first guess: there’s no ${!w && !c ? 'wind or current' : !w ? 'wind forecast' : 'current reading'} for this spot on the phone.`);
    if (!good) return none(`The likely drift is only ${g.kn < .1 ? 'under 0.1' : g.kn.toFixed(1)} kn, too slow to call which way.`);
    const s = start(p, g, lead), run = s && line(s, g, D.min); if (!s || run.t < lead) { D.plan = null; const m = none(`The start for this spot would be ${!s || run.stop === 'harbor' ? 'inside Dana Point Harbor' : 'on land'}, so there isn’t one.`); m.nums = num(kn(g), 'Likely drift') + m.nums; return m; }
    const a = tidy(run.a), x = crosses(a, 'plan'), d = far(p, s), t = run.stop ? run.t : D.min; D.plan = { from: s, v: g, min: t, to: a[a.length - 1] };
    drawLine(s, g, t, 'guess', a, x.bad, D.min / 3); G.addLayer(spotDot(p)); G.addLayer(dot(s)); tag(s, 'Start here', 'st', beside(g)); tag(D.plan.to, `${Math.round(t)} min`, '', past(g));
    M.a = a; M.mark = lead; M.red = x.red; M.notes = x.note; if (run.stop) M.red.push({ txt: STOPS[run.stop](run.t) });
    M.nums = num(`${ft(d.ft)} ${comp(d.to)}`, 'Start from here') + num(kn(g), 'Likely drift') + num(ft(g.kn * KN * D.min * 60 * FT), `in ${D.min} min`); M.say = bottomSay(a);
    M.warn = `First guess: in ${D.min} min it can be ${ft(side('guess', D.min))} or more off. Drift in neutral for 3 minutes and the line corrects itself.`;
    M.row = D.going ? btn('go-live', 'Start drifting', 'go') + btn('go-start', 'Go to start') : btn('go-start', 'Go to start', 'go') + btn('go-live', 'Start drifting');
    M.fine = [src, 'Depths from NOAA and USGS' + (a.some(q => q.r != null) ? ', rock from the state’s seafloor map.' : '.'), A.season(a)].filter(Boolean).join(' '); return M;
  }
  const spotDot = p => L.circleMarker(ll(p), shape({ radius: 8, color: '#fff', weight: 3, fillColor: nv() ? '#ff5a4a' : '#ff00c8', fillOpacity: 1 }));
  function live(s) {
    const W = D.watch, here = W.now[W.now.length - 1], n = W.passes.length + 1, M = { title: `Drifting${n > 1 ? `, pass ${n}` : ''}`, a: [], red: [], notes: [], nums: '' }, dim = s.st === 'lost' || s.st === 'rough';
    W.passes.forEach((p, i) => drawPass(p, i + 1)); drawGuess(); if (W.now.length) drawPass(W.now); M.row = btn('go-next', 'Set up next pass', '', !(s.st === 'drift' || W.passes.length)) + btn('end', 'End drift');
    if (s.st === 'drift') D.last = { at: { lat: s.at.lat, lon: s.at.lon }, v: s.v, min: s.min, end: sure(s.v, 'boat') ? move(s.at, s.v, AHEAD * 60) : s.at };
    if (s.st === 'drift' || (dim && D.last)) {
      const { at, v, min } = D.last; M.title += ` · ${Math.floor(min)} min`; const u = here ? sample({ ...at, t: 0 }) : null, name = r => r ? 'rock' : 'sand';
      const under = num(u && u.d > 0 ? `${Math.round(u.d).toLocaleString('en-US')} ft${u.r == null ? '' : ` · ${name(u.r)}`}` : u && u.doubt ? 'Uncertain' : '—', dim ? 'At the last position' : 'Under you now');
      if (barred(at)) { M.nums = num(kn(v), 'Your real drift') + under; M.warn = 'No drift line inside Dana Point Harbor.'; return M; }
      if (!sure(v, 'boat')) { M.nums = num('Under 0.1 kn', 'Your real drift') + under; M.warn = 'The boat is barely moving, so the way it drifts can’t be called yet.'; return M; }
      const run = line(at, v, AHEAD), t = run.stop ? run.t : AHEAD, a = tidy(run.a), x = crosses(a, 'live'), rs = runs(a.length ? a : [u]); M.red = x.red; M.notes = x.note; if (run.stop) M.red.push({ txt: STOPS[run.stop](run.t) });
      if (a.length > 1) { drawLine(at, v, t, 'boat', a, x.bad, 5); tag(a[a.length - 1], `${Math.round(t)} min`, '', past(v)); }
      const back = thin(W.now).filter(q => W.seen - q.t <= 48e4).slice(0, -1).map(q => sample({ lat: q.lat, lon: q.lon, t: (q.t - W.seen) / 6e4 })); M.a = tidy([...(dim ? [] : back), ...a]); M.boat = 0;
      M.nums = num(kn(v), dim ? 'Your last drift' : 'Your real drift') + under + (dim ? '' : rs[0].k === 'unmapped' ? num('Depth only', 'rock isn’t mapped') : num(rs[1] ? `${cap(name(rs[0].k === 'rock'))} for ${Math.max(1, Math.round(rs[0].b))} min` : cap(name(rs[0].k === 'rock')), rs[1] ? `then ${rs[1].k === 'unmapped' ? 'not mapped' : name(rs[1].k === 'rock')}` : `next ${Math.round(t)} min`));
      if (!dim) M.say = `Corrected from your boat’s last ${Math.max(3, Math.min(10, Math.floor(min)))} minutes. In ${Math.round(t)} min you’re likely within about ${ft(side('boat', t))} of this line.`;
    }
    if (dim) { M.warn = D.off ? `Location is off, so the app can’t see the boat. ${A.locBtn('drift')}` : s.st === 'rough' ? `The GPS is rough${D.acc ? ` (±${Math.round(D.acc)} m)` : ''}, so the line has stopped moving. It starts watching again when the GPS is better.` : `Lost the boat: no GPS for over a minute${D.last ? ', so the line has stopped moving' : ''}. It starts watching again by itself. Keep the app open and the screen on.`; M.dim = true; }
    else if (s.st === 'engine') M.warn = 'Under way. The watch starts over when the boat is back under 2.5 knots.';
    else if (s.st === 'wait') { const left = Math.max(1, Math.ceil(NEED / 60 - s.min)); if (here) { const u = sample({ lat: here.lat, lon: here.lon, t: 0 }); if (u.d > 0) M.nums = num(`${Math.round(u.d).toLocaleString('en-US')} ft${u.r == null ? '' : u.r ? ' · rock' : ' · sand'}`, 'Under you now'); }
      M.warn = D.off ? `Location is off, so the app can’t see the boat. ${A.locBtn('drift')}` : !W.seen ? 'Waiting for GPS…' : `Watching the boat. Stay in neutral ${left} more minute${left === 1 ? '' : 's'} and the line comes from your real drift.`; }
    return M;
  }
  const AHEAD = 15, STEP = 250;
  function nextPass() {
    const W = D.watch, p = D.pass, v = way(p), len = (p[p.length - 1].t - p[0].t) / 6e4, min = Math.max(5, Math.min(60, Math.round(len))), M = { title: `Next pass`, a: [], red: [], notes: [], nums: '' }, all = [...W.passes, ...(W.passes.includes(p) ? [] : [p])], off = D.over;
    all.forEach((q, i) => drawPass(q, i + 1)); const s = sure(v, 'boat') ? next(p, v, off) : null, run = s && line(s, v, min), fine = !!s && run.a.length > 1;
    const ways = [['left', off < 0 ? 'Farther left' : 'Left'], ['same', 'Same line'], ['right', off > 0 ? 'Farther right' : 'Right']].map(([k, t]) => btn(k, t, k === (off < 0 ? 'left' : off > 0 ? 'right' : 'same') ? 'on' : '', Math.abs(off) >= 2000 && t.startsWith('Farther'))).join('');
    M.row = ways; M.row2 = btn('go-pass', 'Go to start', 'go', !fine) + btn('back', D.nextHand ? 'Back' : 'End drift'); const moved = off ? `${Math.abs(off).toLocaleString('en-US')} ft ${off < 0 ? 'left' : 'right'}` : 'Same line';
    if (!sure(v, 'boat')) { D.goal = null; M.warn = 'The last pass barely moved, so there’s no line to set up from it.'; return M; }
    if (!fine) { D.goal = null; M.nums = num(moved, off ? 'of your last pass' : 'as your last pass'); M.warn = `That start would be ${!s || run.stop === 'harbor' ? 'inside Dana Point Harbor' : 'on land'}.`; return M; }
    const a = tidy(run.a), x = crosses(a, 'Next pass'), t = run.stop ? run.t : min, here = W.now[W.now.length - 1], fresh = here && now() - here.t < OLD * 1000, d = fresh ? far(here, s) : null, rock = runs(a).filter(q => q.k === 'rock').reduce((n, q) => n + q.b - q.a, 0), mapped = a.some(q => q.r != null);
    D.goal = { from: s, v, min: t, to: a[a.length - 1], n: all.length + 1 }; drawLine(s, v, t, 'boat', a, x.bad, min > 20 ? 10 : 5); G.addLayer(dot(s)); tag(s, `Start pass ${all.length + 1}`, 'st', beside(v)); tag(D.goal.to, `${Math.round(t)} min`, '', past(v));
    M.a = a; M.red = x.red; M.notes = x.note; if (run.stop) M.red.push({ txt: STOPS[run.stop](run.t) });
    M.nums = num(d ? `${ft(d.ft)} ${comp(d.to)}` : '—', 'Start, from boat') + num(moved, off ? 'of your last pass' : 'as your last pass') + (mapped ? num(`${Math.round(rock)} of ${Math.round(t)} min`, 'over rock') : num('Depth only', 'rock isn’t mapped'));
    if (D.going && W.state(now()).st === 'wait' && here && far(here, s).ft < 600) M.warn = 'Watching the boat. After 3 minutes in neutral the line comes from this pass.';
    M.fine = `Uses the drift your boat just made, not the forecast.${off ? ' Left and right are as you face the way the boat drifts.' : ''}`; return M;
  }

  // ----- putting it on the screen: the parts stay, only their words change, so a button under a finger is still that button -----
  function set(id, html) { const e = card.querySelector(id); if (put[id] !== html) { put[id] = html; e.innerHTML = html; e.hidden = !html; } }
  function show() {
    soon = 0; if (!D) return; G.clearLayers(); const s = D.watch ? D.watch.state(now()) : null;
    if (s) { const W = D.watch, last = W.passes[W.passes.length - 1];
      if (D.mode === 'live' && s.st === 'engine' && last && last[0].t !== D.used) { D.mode = 'next'; D.pass = last; D.used = last[0].t; D.over = 0; D.nextHand = false; D.last = null; D.first = null; frameSoon(); }   // the engine ended the drift: the next pass sets itself up
      else if (D.mode === 'next' && s.st === 'drift' && W.now[0].t !== D.used) { D.mode = 'live'; if (D.goal) D.first = D.goal; frameSoon();   // drifting again: the line comes back by itself, and the trip to its start is over
        if (ours() && far(s.at, D.nav).ft < 1500) { A.stopNav(); if (card.hidden && document.body.dataset.sec === 'map' && !document.querySelector('body > :is(.card, #logForm, #fbForm):not([hidden])')) { raise(); return; } } }
      if (s.st === 'drift' && D.was !== 'drift' && !A.held()) frameSoon(); D.was = s.st;
      if (D.mode === 'next' && last && last[0].t === D.used) { D.pass = last; if (D.nextHand && s.st === 'engine') D.nextHand = false; } }
    const M = D.mode === 'plan' ? plan() : D.mode === 'live' ? live(s) : nextPass(); map.getPane('drift').style.opacity = map.getPane('driftTag').style.opacity = M.dim ? .45 : ''; D.said = M;
    tab.hidden = up(); if (!tab.hidden) { const t = D.mode === 'plan' ? (nearStart() ? 'Start' : 'Drift') : M.dim ? 'No GPS' : s.st === 'drift' && D.mode === 'live' ? `${Math.floor(s.min)} min` : 'Drift'; if (tab.lastChild.textContent !== t) tab.lastChild.textContent = t; tab.classList.toggle('bad', !!M.dim); tab.setAttribute('aria-label', `Show the drift card${M.dim ? '. No GPS' : ''}`); }
    if (!up()) { tagGuess(); return; }
    if (!card.querySelector('.dpc')) { put = {}; card.innerHTML = '<div class="dpc" aria-live="off"><div class="pos"><b id="dpT"></b><span id="dpSeg" role="group" aria-label="Minutes"></span><button class="x" type="button" data-dp="x" aria-label="Close">×</button></div><div id="dpN" class="nums"></div><div id="dpR"></div><canvas id="dpC" role="img"></canvas><p id="dpS"></p><p id="dpW" class="warn" aria-live="polite"></p><div id="dpO"></div><div id="dpA"><div class="row" id="dpB"></div><div class="row" id="dpB2"></div></div><p id="dpF" class="fine"></p></div>'; }
    set('#dpT', M.title); set('#dpSeg', M.seg ? [15, 30, 60].map(m => `<button type="button" data-dp="m${m}" aria-pressed="${D.min === m}">${m}</button>`).join('') + '<i>min</i>' : ''); set('#dpN', M.nums || '');
    set('#dpR', M.red.map(x => `<p class="stop">${x.txt}</p>`).join('')); set('#dpS', M.say || ''); set('#dpW', M.warn || ''); set('#dpO', M.notes.map(t => `<p class="also">${t}</p>`).join('')); set('#dpB', M.row || ''); set('#dpB2', M.row2 || ''); set('#dpF', M.fine || '');
    const cv = card.querySelector('#dpC'); cv.hidden = M.a.length < 2; if (!cv.hidden) { side2(cv, M.a, { boat: M.boat, mark: M.mark }); cv.setAttribute('aria-label', `Side view of the bottom along the line. ${bottomSay(M.a).replace(/<[^>]+>/g, '')}`); }
    if (D.frame) { D.frame = false; frame(); } else if (D.mode === 'live' && D.last && !A.held() && now() - D.framed > 20000 && !(inSight(D.last.at) && (M.dim || inSight(D.last.end)))) frame();
    tagGuess();
  }
  const again = (ms = 60) => { if (!soon && D) soon = setTimeout(show, ms); }, frameSoon = () => { D.frame = true; };
  const nearStart = () => { const b = A.boat(); return !!(D.plan && b && far(b, D.plan.from).ft < 600); };
  // the largest part of the map the card leaves open: above it, or to one side
  function open() { const m = map.getContainer().getBoundingClientRect(), box = q => { const e = $(q); return e && e.getClientRects().length ? e.getBoundingClientRect() : null; }, c = card.getBoundingClientRect(), t = [box('#top'), box('#views')].filter(b => b && b.top < 160).map(b => b.bottom), sh = box('#sheet');
    const top = Math.max(m.top, ...t), low = Math.min(m.bottom, (box('#low') || m).top || m.bottom), left = sh && sh.left < 60 && sh.right < c.left + 20 ? sh.right : m.left, rooms = [{ l: left, r: m.right, t: top, b: c.top }, { l: c.right, r: m.right, t: top, b: low }, { l: left, r: c.left, t: top, b: low }];
    const o = rooms.sort((p, q) => Math.min(q.r - q.l, q.b - q.t) - Math.min(p.r - p.l, p.b - p.t))[0]; return { l: o.l - m.left, r: o.r - m.left, t: o.t - m.top, b: o.b - m.top }; }
  function inSight(p, w = 12, h = 12) { const o = open(), q = map.latLngToContainerPoint(ll(p)); return q.x > o.l + w && q.x < o.r - w && q.y > o.t + h && q.y < o.b - h; }
  function frame() {   // the whole line, as close in as it fits
    D.framed = now(); const p = [], add = (l, kind) => { if (!l) return; p.push(l.from, l.to); const f = fan(l.from, l.v, l.min, kind); p.push(f.left[20], f.right[20]); }; if (D.mode === 'plan') { add(D.plan, 'guess'); p.push(D.at); } else if (D.mode === 'next') { add(D.goal, 'boat'); if (D.pass) p.push(D.pass[0], D.pass[D.pass.length - 1]); } else { if (D.last) { p.push(D.last.at); if (sure(D.last.v, 'boat')) p.push(move(D.last.at, D.last.v, AHEAD * 60)); } else if (D.first) p.push(D.first.from, D.first.to); const n = D.watch ? D.watch.now : []; if (n.length) p.push(n[0], n[n.length - 1]); }
    if (!p.length) return; const b = L.latLngBounds(p.map(ll)), o = open(), w = o.r - o.l, h = o.b - o.t, E = Math.min(46, h / (D.mode === 'next' ? 4 : 6)), F = Math.min(96, w / 3); let z = 17; for (; z > 9; z--) { const q = map.project(b.getNorthWest(), z), r = map.project(b.getSouthEast(), z); if (r.x - q.x <= w - 2 * F && r.y - q.y <= h - 2 * E) break; }
    const mid = map.project(b.getCenter(), z), size = map.getSize(); map.setView(map.unproject(mid.subtract([(o.l + o.r) / 2, (o.t + o.b) / 2]).add(size.divideBy(2)), z), z, { animate: false });
  }

  // ----- the boat -----
  function watch() {
    D.watch = new Watch(); D.off = false; A.wakeOn(); if (!('geolocation' in navigator)) { D.off = true; return; }
    gps = navigator.geolocation.watchPosition(p => { if (!D || !D.watch) return; const c = p.coords, t = A.fixTime(p), l = L.latLng(c.latitude, c.longitude); D.off = false; D.acc = c.accuracy;
      if (c.accuracy <= 300) A.boatFix('drift', l, c.accuracy, c.speed != null && c.speed >= 0 ? c.speed / KN : null, c.heading != null && !Number.isNaN(c.heading) && c.speed > .4 ? c.heading : null, false, t);
      D.watch.fix({ lat: c.latitude, lon: c.longitude, t, acc: c.accuracy }); again(900);
    }, e => { if (!D) return; if (e.code === 1) { D.off = true; A.boatTrouble('off'); A.locHelp('drift'); } else A.boatTrouble('lost'); again(); }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
  }
  const unwatch = () => { if (gps != null) navigator.geolocation.clearWatch(gps); gps = null; A.boatDone('drift'); };
  function close() { if (!D) return; const was = D; unwatch(); D = null; clearInterval(tick); clearTimeout(soon); soon = 0; G.clearLayers(); tab.hidden = true; if (card.classList.contains('dp')) { card.classList.remove('dp'); card.hidden = true; } A.wakeOff(); return was; }
  function raise() { if (!D) return; A.clear(); card.classList.remove('brief', 'me'); card.classList.add('dp'); card.hidden = false; card.scrollTop = 0; put = {}; card.innerHTML = ''; A.aside(); show(); }
  function begin(o) { close(); D = o; tick = setInterval(show, 3000); frameSoon(); raise(); }
  const go = (g, name) => { D.going = true; card.hidden = true; A.startNav(ll(g.from), name); D.nav = g.from; show(); };
  const ours = () => D.nav && A.navIs(D.nav);
  const DO = {
    x: () => { card.hidden = true; }, end: () => { const was = close(); if (was.watch && (was.watch.passes.length || was.watch.now.length > 20)) A.toastUndo('Drift ended.', () => { begin(was); const w = was.watch; watch(); D.watch = w; show(); }); },
    'go-start': () => go(D.plan, 'Drift start'), 'go-pass': () => go(D.goal, `Start pass ${D.goal.n}`),
    'go-live': () => { if (ours()) A.stopNav(); D.first = D.plan; D.mode = 'live'; D.going = false; frameSoon(); watch(); show(); },
    'go-next': () => { const W = D.watch, cur = W.state(now()).st === 'drift' ? W.now : W.passes[W.passes.length - 1]; if (!cur) return; D.pass = cur; D.used = cur[0].t; D.nextHand = cur === W.now; D.over = 0; D.mode = 'next'; frameSoon(); show(); },
    left: () => { D.over = D.over < 0 ? D.over - STEP : -STEP; frameSoon(); show(); }, right: () => { D.over = D.over > 0 ? D.over + STEP : STEP; frameSoon(); show(); }, same: () => { D.over = 0; frameSoon(); show(); },
    back: () => { if (!D.nextHand) { DO.end(); return; } D.mode = 'live'; D.used = 0; frameSoon(); show(); },
  };
  for (const m of [15, 30, 60]) DO['m' + m] = () => { D.min = m; A.keepMin(m); frameSoon(); show(); };
  card.addEventListener('click', e => { const b = e.target.closest('[data-dp]'); if (b && D && !b.disabled) DO[b.dataset.dp](); });
  tab.onclick = () => { if (ours() && (D.mode === 'next' || nearStart())) A.navHide(true); frameSoon(); raise(); };
  new MutationObserver(() => { if (!D) return; if (card.hidden || !card.classList.contains('dp')) { if (card.hidden && card.classList.contains('dp')) { card.classList.remove('dp'); return; } if (D.mode === 'plan' && !D.going) close(); else show(); } }).observe(card, { attributes: true, attributeFilter: ['hidden', 'class'] });
  new MutationObserver(() => { if (D) again(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-sd'] });
  addEventListener('resize', () => { if (D && up()) { frameSoon(); again(120); } }); document.addEventListener('visibilitychange', () => { if (D && document.visibilityState === 'visible') again(); });
  return { on: () => !!(D && D.watch), offer: (la, lo) => !barred({ lat: la, lon: lo }), plan: (l, min) => begin({ mode: 'plan', at: pt(l), min: [15, 30, 60].includes(min) ? min : 30, over: 0 }), retry: () => { if (D && D.watch) { const w = D.watch; unwatch(); watch(); D.watch = w; show(); } }, state: () => D, show };
}

window.SFCDrift = { guess, sure, start, move, side, fan, Watch, way, next, runs, shut, within, enters, offer, barred, DANA, attach };
})();
