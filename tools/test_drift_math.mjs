// The drift planner's math and the water it stays out of (spec: "Drift planner for halibut and rockfish"), run in Node with no browser:
//   node tools/test_drift_math.mjs [path of drift.js]
// web/drift.js puts one object, SFCDrift, on the window. Speeds in m/s east and north unless named kn; distances ft; times ms or minutes.
// Every boat here is made up. Nothing here is a measurement of how good the line is.
import fs from 'node:fs';
import vm from 'node:vm';
const at = p => new URL(p, import.meta.url), src = process.argv[2] || at('../web/drift.js');
let fails = 0;
const check = (name, ok, detail = '') => { console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${ok ? '' : ' ' + JSON.stringify(detail)}`); if (!ok) fails++; };
const box = { window: {} }; let D = null;
try { vm.runInNewContext(fs.readFileSync(src, 'utf8'), box); D = box.window.SFCDrift; } catch (e) { check('web/drift.js loads', false, String(e.message || e)); }
if (!D) { check('web/drift.js gives SFCDrift', false); process.exit(1); }

const KN = .514444, FT = 3.28084, near = (a, b, d) => Math.abs(a - b) <= d, J = x => JSON.parse(JSON.stringify(x ?? null));
const HOME = { lat: 33.60, lon: -118.05 };
const feet = (a, b) => Math.hypot((b.lat - a.lat) * 111195, (b.lon - a.lon) * 111195 * Math.cos(a.lat * Math.PI / 180)) * FT;
const turn = (a, b) => Math.abs(((a - b) % 360 + 540) % 360 - 180);
let seed = 5; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647 - .5;   // the same shake every run

// ---------- the first guess ----------
let g = D.guess({ u: 0, v: 0 }, { kt: 10, dir: 270 });
check('wind from the west alone pushes the boat east at 5% of the wind', g && near(g.kn, .5, .005) && turn(g.to, 90) < 1, g);
g = D.guess({ u: 0, v: .3 * KN }, { kt: 0, dir: 0 }); check('current alone carries the boat its own way', near(g.kn, .3, .005) && turn(g.to, 0) < 1, g);
g = D.guess({ u: -.5 * KN, v: 0 }, { kt: 10, dir: 270 }); check('wind against an equal current cancels', g.kn < .01, g);
check('a drift slower than its own doubt can’t be called', D.sure(g) === false && D.sure(D.guess({ u: 0, v: .3 * KN }, { kt: 10, dir: 180 })) === true, g);
check('no current or no wind: no first guess', D.guess(null, { kt: 8, dir: 200 }) === null && D.guess({ u: .1, v: 0 }, null) === null);
check('broken numbers: no first guess', D.guess({ u: NaN, v: 0 }, { kt: 8, dir: 200 }) === null && D.guess({ u: 0, v: 0 }, { kt: 8, dir: undefined }) === null);

// ---------- where to start ----------
g = D.guess({ u: 0, v: .1 * KN }, { kt: 9, dir: 250 });
for (const lead of [5, 10, 20]) { const s = D.start(HOME, g, lead), back = D.move(s, g, lead * 60);
  check(`starting there, the drift passes over the spot after ${lead} minutes`, feet(back, HOME) < 5, [s, back]);
  check(`the start is ${lead} minutes of drift away`, near(feet(s, HOME), g.kn * KN * lead * 60 * FT, 6), feet(s, HOME)); }

// ---------- the fan ----------
for (const kind of ['guess', 'boat']) { const w = [0, 5, 15, 30, 60].map(m => D.side(kind, m)); check(`the ${kind} fan only widens with time`, w.every((x, i) => Number.isFinite(x) && x > 0 && (!i || x > w[i - 1])), w); }
check('the boat’s own fan is under half as wide as the guess’s at 15 and 30 minutes', D.side('boat', 15) < D.side('guess', 15) / 2 && D.side('boat', 30) < D.side('guess', 30) / 2);
const fan = D.fan(HOME, g, 30, 'guess'), last = fan.left.length - 1;
check('the fan has two sides of one length, as wide as it says', last > 3 && fan.right.length === last + 1 && near(feet(fan.left[last], fan.right[last]), 2 * D.side('guess', 30), 12), last);

// ---------- watching the boat ----------
// a pretend boat: kn toward deg from t0 for min minutes, a position every 5 s, shaking by up to shake ft
const boat = (from, t0, min, kn, deg, shake = 12, every = 5) => { const a = deg * Math.PI / 180, v = { u: kn * KN * Math.sin(a), v: kn * KN * Math.cos(a) }, out = [];
  for (let s = 0; s <= min * 60; s += every) { const p = D.move(from, v, s), q = D.move(p, { u: rnd() * 2 * shake / FT, v: rnd() * 2 * shake / FT }, 1); out.push({ lat: q.lat, lon: q.lon, t: t0 + s * 1000, acc: 6 }); }
  return out; };
const T0 = 1.8e12, feed = (w, list) => { for (const f of list) w.fix(f); return list[list.length - 1]; };
let w = new D.Watch(); check('nothing seen yet: waiting', w.state(T0).st === 'wait');
let f = feed(w, boat(HOME, T0, 2, .6, 120)), s = w.state(f.t);
check('two minutes in neutral isn’t enough', s.st === 'wait' && !s.v, s);
w = new D.Watch(); f = feed(w, boat(HOME, T0, 4, .6, 120)); s = w.state(f.t);
check('after 3 minutes the line comes from the boat', s.st === 'drift' && near(s.v.kn, .6, .1) && turn(s.v.to, 120) < 12, s);
check('and it says how long it has watched', near(s.min, 4, .2), s.min);
w = new D.Watch(); let list = boat(HOME, T0, 12, .5, 90); list = list.concat(boat(list[list.length - 1], T0 + 12 * 6e4 + 5000, 11, .5, 180)); f = feed(w, list); s = w.state(f.t);
check('the drift turned: the line follows the last 10 minutes, not the first 12', s.st === 'drift' && turn(s.v.to, 180) < 15, s.v);
w = new D.Watch(); list = boat(HOME, T0, 6, .5, 90, 2); list[70] = { ...list[70], lat: list[70].lat + 300 / FT / 111195 }; f = feed(w, list); s = w.state(f.t);
check('one position 300 ft off neither ends the drift nor swings the line', s.st === 'drift' && turn(s.v.to, 90) < 2 && near(s.min, 6, .2), s);
w = new D.Watch(); f = feed(w, boat(HOME, T0, 5, 0, 0)); s = w.state(f.t);
check('a boat lying still drifts under 0.1 kn and its way can’t be called', s.st === 'drift' && s.v.kn < .1 && D.sure(s.v, 'boat') === false, s);

// the engine ends a pass
w = new D.Watch(); list = boat(HOME, T0, 8, .6, 100); f = feed(w, list); const run = boat(f, f.t + 5000, 2, 9, 280); f = feed(w, run); s = w.state(f.t);
check('running the engine ends the drift by itself', s.st === 'engine' && !s.v, s);
check('and keeps the pass, without the run', w.passes.length === 1 && near((w.passes[0].at(-1).t - w.passes[0][0].t) / 6e4, 8, .7), w.passes.map(p => p.length));
f = feed(w, boat(f, f.t + 5000, 4, .6, 100)); s = w.state(f.t);
check('back in neutral, a new watch starts on its own', s.st === 'drift' && turn(s.v.to, 100) < 15 && s.min < 4.3 && w.passes.length === 1, s);
w = new D.Watch(); f = feed(w, boat(HOME, T0, 1, .6, 100)); feed(w, boat(f, f.t + 5000, 1, 9, 280)); check('a minute between two runs isn’t a pass', w.passes.length === 0);
w = new D.Watch(); f = feed(w, boat(HOME, T0, 5, 2, 100)); check('2 knots in a stiff breeze is still a drift', w.state(f.t).st === 'drift');

// slow GPS, a position every 10 s: one bad position isn't an engine, two fast ones are
w = new D.Watch(); list = boat(HOME, T0, 6, .6, 90, 2, 10); list[25] = { ...list[25], lat: list[25].lat + 320 / FT / 111195 }; let ran = false; for (const q of list) { w.fix(q); ran = ran || w.run; } s = w.state(list.at(-1).t);
check('every 10 s, one position 320 ft off doesn’t end the drift', !ran && s.st === 'drift' && near(s.min, 6, .2) && turn(s.v.to, 90) < 3, [ran, s]);
w = new D.Watch(); list = boat(HOME, T0, 6, .6, 90, 2, 10); feed(w, list); list = boat(list.at(-1), T0 + 6 * 6e4 + 10000, 1, 7, 90, 2, 10); let n = 0; for (const q of list) { w.fix(q); n++; if (w.run) break; }
check('every 10 s, the engine still shows within 40 seconds', w.run && n <= 4, n);

// GPS trouble
w = new D.Watch(); f = feed(w, boat(HOME, T0, 5, .6, 100));
check('a position over a minute old: lost, and no line', w.state(f.t + 55e3).st === 'drift' && w.state(f.t + 61e3).st === 'lost' && !w.state(f.t + 61e3).v);
f = feed(w, boat(D.move(f, { u: .3, v: 0 }, 600), f.t + 6e5, 1, .6, 100)); check('back after 10 minutes away: it watches again from the start', w.state(f.t).st === 'wait', w.state(f.t));
f = feed(w, boat(f, f.t + 5000, 3, .6, 100)); check('and has a line again 3 minutes later', w.state(f.t).st === 'drift', w.state(f.t));
w = new D.Watch(); f = feed(w, boat(HOME, T0, 5, .6, 100)); for (let i = 1; i <= 14; i++) w.fix({ lat: HOME.lat + .01, lon: HOME.lon, t: f.t + i * 5000, acc: 900 });
check('only rough positions for over a minute: rough, and no line', w.state(f.t + 7e4).st === 'rough' && !w.state(f.t + 7e4).v, w.state(f.t + 7e4));
w = new D.Watch(); f = feed(w, boat(HOME, T0, 5, .6, 100)); const v0 = J(w.state(f.t).v); w.fix({ ...f }); w.fix({ ...f, lat: f.lat + .01, t: f.t - 6e4 }); w.fix({ lat: null, lon: HOME.lon, t: f.t + 1000, acc: 5 });
check('repeated, late and broken positions change nothing', JSON.stringify(J(w.state(f.t).v)) === JSON.stringify(v0), w.state(f.t));

// ---------- the next pass ----------
const pass = [HOME, D.move(HOME, { u: .3, v: 0 }, 600)], v = { u: .3, v: 0 };
const L = D.next(pass, v, -250), R = D.next(pass, v, 250), S = D.next(pass, v, 0);
check('same line: the last pass’s own start', feet(S, HOME) < 1);
check('drifting east, left is north and right is south, 250 ft over', near(feet(L, HOME), 250, 2) && L.lat > HOME.lat && near(feet(R, HOME), 250, 2) && R.lat < HOME.lat, [L, R]);

// ---------- what the drift crosses ----------
const row = s => [...s].map((c, i) => ({ t: i * .25, d: 90, r: c === 'R' ? true : c === 's' ? false : null }));   // a sample each 15 seconds
let q = J(D.runs(row('ssssssssRRRRRRRRssssssss')));
check('sand, rock, sand: three stretches with their minutes', q.length === 3 && q[0].k === 'soft' && q[1].k === 'rock' && near(q[1].a, 2, .3) && near(q[1].b, 4, .3), q);
q = J(D.runs(row('ssssssssRRssssssss'))); check('rock under a minute long isn’t called out, and the sand stays one stretch', q.length === 1 && q[0].k === 'soft', q);
q = J(D.runs(row('--------RRRRRRRR'))); check('unmapped bottom is said to be unmapped, never sand', q.length === 2 && q[0].k === 'unmapped', q);
check('no samples: no stretches', J(D.runs([])).length === 0);

// ---------- water it stays out of ----------
// Every protected area on the map has to be sorted by hand: may bottom fish be taken there by hook and line from a boat? A new or renamed area fails here.
const areas = JSON.parse(fs.readFileSync(at('../web/data/mpa.json'), 'utf8')).areas, limited = areas.filter(a => !a.noTake);
const OPEN = ['Kashtayit SMCA', 'Arrow Point to Lion Head Point SMCA', 'Cat Harbor SMCA', 'Crystal Cove SMCA', 'Dana Point SMCA'];   // normal rules, or fish by hook and line
const SHUT = ['San Miguel Island Special Closure', 'Painted Cave SMCA', 'Anacapa Island Special Closure', 'Anacapa Island SMCA', 'Anacapa Island FMCA', 'Blue Cavern Offshore SMCA', 'Lover\'s Cove SMCA',
  'Farnsworth Onshore SMCA', 'Farnsworth Offshore SMCA', 'Swami\'s SMCA', 'San Dieguito Lagoon SMCA', 'San Diego-Scripps Coastal SMCA', 'South La Jolla SMCA', 'Tijuana River Mouth SMCA', 'Naples SMCA',
  'Point Dume SMCA', 'Abalone Cove SMCA', 'Bolsa Bay SMCA', 'Upper Newport Bay SMCA'];
const unsorted = limited.map(a => a.name).filter(n => !OPEN.includes(n) && !SHUT.includes(n)), gone = [...OPEN, ...SHUT].filter(n => !limited.some(a => a.name === n));
check('every limited-take area is sorted here', !unsorted.length && !gone.length, { unsorted, gone });
check('no bottom drift in any no-take area', areas.filter(a => a.noTake).every(a => D.shut(a)), areas.filter(a => a.noTake && !D.shut(a)).map(a => a.name));
check('nor where only pelagics, spears or shore fishing are allowed', limited.filter(a => SHUT.includes(a.name)).every(a => D.shut(a)), limited.filter(a => SHUT.includes(a.name) && !D.shut(a)).map(a => a.name));
check('hook-and-line areas aren’t marked closed', limited.filter(a => OPEN.includes(a.name)).every(a => !D.shut(a)), limited.filter(a => OPEN.includes(a.name) && D.shut(a)).map(a => a.name));
check('an area it doesn’t know counts as closed', D.shut({ name: 'Somewhere New SMCA', noTake: false }) === true);

const square = { name: 'Test Reserve', noTake: true, rings: [[[33.59, -118.04], [33.61, -118.04], [33.61, -118.03], [33.59, -118.03]]] }, east = { u: .5, v: 0 };
const pts = m => Array.from({ length: m * 4 + 1 }, (_, i) => ({ ...D.move(HOME, east, i * 15), t: i / 4 }));
let hit = J(D.enters(pts(60), [square])); const need = feet(HOME, { lat: 33.60, lon: -118.04 }) / FT / .5 / 60;
check('a line into a closed area says which and when', hit && hit.name === 'Test Reserve' && near(hit.t, need, .4), { hit, need });
check('a line that stops short of it doesn’t', J(D.enters(pts(20), [square])) === null);
check('a line that starts inside is in at once', J(D.enters([{ lat: 33.60, lon: -118.035, t: 0 }], [square]))?.t === 0);
check('a narrow area between two samples isn’t stepped over', !!J(D.enters([{ ...HOME, t: 0 }, { lat: 33.60, lon: -118.02, t: 5 }], [square])));

// two watches of one drift (the app open twice): what the other one saw is taken in, once, each position where it belongs
const seen = (from, to, step = 10) => { const o = []; for (let t = from; t <= to; t += step) o.push({ ...D.move(HOME, { u: .3, v: 0 }, t), t: t * 1000 }); return o; }, watched = (passes, now, more) => Object.assign(new D.Watch(), { passes, now, seen: now[now.length - 1].t, more: !!more }), times = p => p.map(q => q.t / 1000);
{ const w = watched([seen(0, 300)], seen(600, 800, 20)); w.join(watched([seen(0, 300)], seen(600, 750, 10)));
  check('a second watch’s positions are taken in once, in order', w.passes.length === 1 && w.passes[0].length === 31 && times(w.now).every((t, i, a) => !i || t > a[i - 1]) && w.now.length === 19, [w.passes.map(p => p.length), times(w.now)]);
  const g = watched([seen(0, 300)], seen(1200, 1500), true); g.join(watched([seen(0, 300)], seen(500, 900))); g.end();
  check('a pass only the other one saw stays a pass of its own', g.passes.length === 3 && g.passes.map(p => p[0].t / 1000).join() === '0,500,1200', g.passes.map(times));
  const o = watched([seen(0, 300), seen(1000, 1300)], seen(1600, 1900)); o.join(watched([seen(0, 300)], seen(500, 800)));
  check('and takes its place in time among the others', o.passes.map(p => p[0].t / 1000).join() === '0,500,1000', o.passes.map(times));
  // the phone's clock was set back a minute: the other one's times are from before it, and only look as if they were these minutes
  const b = watched([], seen(45, 85)); b.join(watched([], seen(0, 100)), true);
  check('positions from before the clock was set back never join the pass after it', b.now.length === 5 && !b.passes.length, times(b.now));
  const c = watched([seen(0, 300)], seen(245, 285)); c.join(watched([], seen(0, 310)), true);
  check('but they do join the pass they belong to', c.now.length === 5 && c.passes.length === 1 && c.passes[0].length === 32, [times(c.now), c.passes.map(times)]); }

// the fan (the likely area around a line) is a closed shape: a reserve's tip can come in through one of its two short ends. 79 places on the app's real map where one does (GPT's search, Dec 28)
const edges = (lat, lon, deg, kn, min = 5, kind = 'boat') => { const v = { u: kn * KN * Math.sin(deg * Math.PI / 180), v: kn * KN * Math.cos(deg * Math.PI / 180) }, f = D.fan({ lat, lon }, v, min, kind), put = l => l.map((p, i) => ({ ...p, t: min * i / 20 })); return { left: put(f.left), right: put(f.right) }; };
const covers = (e, area) => { for (let i = 0; i <= 20; i++) for (let j = 0; j <= 400; j++) { const k = j / 400, l = e.left[i], r = e.right[i]; if (D.within(area, { lat: l.lat + k * (r.lat - l.lat), lon: l.lon + k * (r.lon - l.lon) })) return true; } return false; };   // points all over the fan, not the app's way
const cases = JSON.parse(fs.readFileSync(at('./fixtures/drift-fan-cases.json'), 'utf8')).map(([n, lat, lon, deg, kn]) => { const area = areas.find(a => a.name === n && covers(edges(lat, lon, deg, kn), a)) || areas.find(a => a.name === n), e = edges(lat, lon, deg, kn); return { n, lat, lon, real: covers(e, area), hit: J(D.fanTouch(e, [area])) }; });
check('the 79 fans do lie over a closed area', cases.length === 79 && cases.every(c => c.real), cases.filter(c => !c.real).map(c => [c.n, c.lat, c.lon]));
check('and each of them is noticed', cases.every(c => c.hit), [cases.filter(c => !c.hit).length, cases.filter(c => !c.hit).slice(0, 4).map(c => [c.n, c.lat, c.lon])]);
{ const strip = (n0, n1, e0, e1) => { const y = m => HOME.lat + m / 111195, x = m => HOME.lon + m / 111195 / Math.cos(HOME.lat * Math.PI / 180); return { name: 'Strip', noTake: true, rings: [[[y(n0), x(e0)], [y(n1), x(e0)], [y(n1), x(e1)], [y(n0), x(e1)]]] }; }, e = edges(HOME.lat, HOME.lon, 90, .6);   // a 5 minute drift east, 93 m long
  const through = J(D.fanTouch(e, [strip(3, 4, -50, 150)])), end = J(D.fanTouch(e, [strip(3, 4, 60, 150)])), whole = J(D.fanTouch(e, [strip(3, 4, 40, 50)]));
  check('a strip through both ends touches it from the start', through && through.atStart && through.t === 0, through); check('one with a corner inside and out past the far end counts, with no minute said', end && end.t === null, end); check('one lying whole inside still counts', whole && whole.t === null, whole);
  check('one just past either end doesn’t', !D.fanTouch(e, [strip(3, 4, 95, 150)]) && !D.fanTouch(e, [strip(3, 4, -50, -1)])); }

// Mexican waters: the treaty line as the app loads it, crossed exactly and not only where a line's points happen to fall
{ const b = JSON.parse(fs.readFileSync(at('../web/data/spots.json'), 'utf8')).boundary, mex = D.southOf(b), Y = la => Math.asinh(Math.tan(la * Math.PI / 180));
  const south = (la, lo) => { if (lo >= b[0][1]) return la < b[0][0]; for (let k = 0; k < b.length - 1; k++) { const [a, o] = b[k], [c, w] = b[k + 1]; if (lo <= o && lo >= w) return Y(la) < Y(a) + (lo - o) / (w - o) * (Y(c) - Y(a)); } return la < b[b.length - 1][0]; };   // inMexico in app.js, written out again
  let off = 0; for (let i = 0; i < 40000; i++) { const k = i % b.length, la = b[k][0] + rnd() * .06, lo = b[k][1] + rnd() * (i % 3 ? .06 : 1); if (D.within(mex, { lat: la, lon: lo }) !== south(la, lo) && south(la + 1e-5, lo) === south(la - 1e-5, lo)) off++; }
  check('the area south of the line is the app’s own Mexican waters, to a meter', off === 0, off);
  const tip = b.reduce((p, q) => q[0] > p[0] ? q : p), y = tip[0] - 2 / 111195, ends = [{ lat: y, lon: tip[1] - .001, t: 0 }, { lat: y, lon: tip[1] + .001, t: 15 }], hit = J(D.enters(ends, [mex], true));
  check('a line over the border’s own corner, with both its points outside, is noticed', ends.every(p => !south(p.lat, p.lon)) && hit && !hit.atStart && hit.t > 7 && hit.t < 8, [ends.map(p => south(p.lat, p.lon)), hit]);
  check('with no line loaded there is no such area', D.southOf(undefined) === null && D.southOf([]) === null); }

// Kyle, Dec 25: "Don’t recommend halibut fishing inside Dana point harbor"
const DANA = [[33.4583, -117.6907], [33.4600, -117.6950], [33.4610, -117.7000], [33.4615, -117.7050]];
const app = fs.readFileSync(at('../web/app.js'), 'utf8').match(/DANA_WALLS\s*=\s*(\[\[.*?\]\])/);
check('its harbor walls are the ones app.js draws', !!app && JSON.stringify(JSON.parse(app[1])) === JSON.stringify(D.DANA), [app && app[1], D.DANA]);
check('no drift is offered inside Dana Point Harbor', DANA.every(([lat, lon]) => D.offer({ lat, lon }) === 'none'), DANA.map(([lat, lon]) => D.offer({ lat, lon })));
check('outside its breakwater it is', D.offer({ lat: 33.445, lon: -117.70 }) === 'full' && D.offer({ lat: 33.45, lon: -117.67 }) === 'full');
const by = { lat: 33.4530, lon: -117.6950 }, south = { u: 0, v: -.4, kn: .4 / KN, to: 180 };
check('a spot just outside whose start lands in the harbor gets no start', D.start(by, south, 15) === null, D.start(by, south, 15));
check('nor does a next pass moved into it', D.next([by, D.move(by, { u: .4, v: 0 }, 600)], { u: .4, v: 0 }, -1500) === null);
// other enclosed water: the radar doesn't see in, so there's no first guess, but watching the boat works
const harbors = JSON.parse(fs.readFileSync(at('../web/data/rock.json'), 'utf8')).harbors, mid = h => ({ lat: (h[0] + h[2]) / 2, lon: (h[1] + h[3]) / 2 }), isDana = h => { const m = mid(h); return m.lat > 33.44 && m.lat < 33.48 && m.lon < -117.67 && m.lon > -117.72; };
check('Dana Point Harbor is on the app’s own list of enclosed harbors', harbors.filter(isDana).length === 1);
check('inside every other enclosed harbor or bay: no first guess, only the boat’s own drift', harbors.filter(h => !isDana(h)).every(h => D.offer(mid(h), harbors) === 'boat'), harbors.filter(h => D.offer(mid(h), harbors) !== 'boat').map(mid));

console.log(fails ? `FAILED: ${fails}` : 'All passed'); process.exit(fails ? 1 : 0);
