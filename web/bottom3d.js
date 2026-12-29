/* Standalone bottom terrain. Samples are east and south from the first sample, with
   horizontal spacing in meters and depths in feet (down positive). No data is NaN. */
(() => {
'use strict';

const FT = 3.28084, R = 6378137, RAD = Math.PI / 180, TILE = 256, PADDED = 258;
const AUTO_TILES = 16, TILE_BATCH = 12, GATHER_EDGE = 2048;
const MAX_QUADS = 65000, MAX_VERTICES = 65535, NODATA = -32768;
const STRIPED = 160;
const MESH_QUADS = 400000;   // with 32-bit indices: about one for each point a phone can show
const DEFAULT_STRETCH = 4, BACK = [17 / 255, 29 / 255, 34 / 255];
const ATTRS = { alpha: false, antialias: false };
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const wrap = (v, n) => ((v % n) + n) % n;
const MIDDLE = .5;   // how far down the picture the place it turns around lies

function can() {
  let release;
  try {
    const gl = document.createElement('canvas').getContext('webgl', ATTRS);
    if (!gl) return false;
    release = gl.getExtension('WEBGL_lose_context');
    return !!release && gl.getParameter(gl.MAX_TEXTURE_SIZE) >= GATHER_EDGE;
  } catch (_) {
    return false;
  } finally {
    if (release) release.loseContext();
  }
}

// Tile coordinates are for native sample centers. lon0/lon1 stay on the same
// unwrapped longitude axis at the date line, while get() takes wrapped tiles.
function depthPlan({ get, lat, lon, nm, z }) {
  if (typeof get !== 'function' || !Number.isFinite(lat) || !Number.isFinite(lon) ||
      !Number.isFinite(nm) || nm <= 0 || Math.abs(lat) >= 85.05112878 ||
      (z != null && (!Number.isInteger(z) || z < 0 || z > 22))) {
    throw new RangeError('Invalid depth extent');
  }
  const circumference = 2 * Math.PI * R * Math.cos(lat * RAD);
  const cy = (1 - Math.asinh(Math.tan(lat * RAD)) / Math.PI) / 2;
  const cx = (lon + 180) / 360, half = nm * 1852 / (2 * circumference);
  if (cy - half < 0 || cy + half > 1 || half >= .5) throw new RangeError('Extent exceeds the Mercator grid');

  function axis(center, radius, max) {
    let lo = Math.ceil(center - radius - .5), hi = Math.floor(center + radius - .5);
    // Keep a drawable quad even when the requested region is subpixel.
    if (hi <= lo) {
      lo = clamp(Math.floor(center - .5), 0, max - 2);
      hi = lo + 1;
    }
    return [lo, hi, Math.floor(lo / TILE), Math.floor(hi / TILE)];
  }

  let tx, ty, n, world;
  const explicit = z != null, minZoom = z ?? 9;
  for (let zoom = z ?? 13; zoom >= minZoom; zoom--) {
    z = zoom;
    world = 2 ** z;
    n = world * TILE;
    tx = axis(cx * n, half * n, Infinity);
    ty = axis(cy * n, half * n, n);
    const count = Math.min(world, tx[3] - tx[2] + 1) * (ty[3] - ty[2] + 1);
    if (explicit || count <= AUTO_TILES) break;
    if (z === minZoom) throw new RangeError('Extent requires more than 16 depth tiles');
  }
  const [x0, x1, left, right] = tx, [y0, y1, top, bottom] = ty;
  const w = x1 - x0 + 1, h = y1 - y0 + 1;
  // A gathered grid fits any supported texture and uses at most 16 MiB for depths.
  if (!Number.isSafeInteger(x0) || !Number.isSafeInteger(x1) || w > GATHER_EDGE || h > GATHER_EDGE) {
    throw new RangeError('Depth extent exceeds a 2048 × 2048 sample grid');
  }
  const tiles = new Map();
  for (let y = top; y <= bottom; y++) for (let x = left; x <= right; x++) {
    const east = wrap(x, world), key = east + ',' + y;
    if (!tiles.has(key)) tiles.set(key, { east, y, cols: [] });
    tiles.get(key).cols.push(x);
  }
  function copy({ y, cols }, tile, d, smooth, stored) {
    for (const x of cols) {
      const gx = x * TILE, gy = y * TILE;
      const xa = Math.max(gx, x0), xb = Math.min(gx + TILE - 1, x1);
      const ya = Math.max(gy, y0), yb = Math.min(gy + TILE - 1, y1);
      for (let j = ya; j <= yb; j++) {
        const src = (j - gy + 1) * PADDED - gx + 1, dst = (j - y0) * w - x0;
        for (let i = xa; i <= xb; i++) {
          const k = src + i, q = tile[k];
          if (q === NODATA) continue;
          const v = smooth ? smooth[k] : q;
          if (stored) {
            // Half a stored step is 0.125 m. Gaps stay gaps and land stays land.
            if (!(Math.abs(v - q) <= (q < 0 ? .5 : 0))) throw new Error('Invalid relief sample');
            stored[dst + i] = -q * FT / 4;
          }
          d[dst + i] = -v * FT / 4;
        }
      }
    }
  }
  const latAt = j => Math.atan(Math.sinh(Math.PI * (1 - 2 * (j + .5) / n))) / RAD;
  const lonAt = i => (i + .5) / n * 360 - 180;
  const grid = { w, h, lat0: latAt(y1), lat1: latAt(y0), lon0: lonAt(x0), lon1: lonAt(x1),
    mx: circumference / n, my: circumference / n, missing: 0 };
  return { grid, z, jobs: Array.from(tiles.values()), copy,
    centerX: wrap(Math.floor(cx * world), world), centerY: Math.floor(cy * world) };
}

const validTile = tile => tile instanceof Int16Array && tile.length === PADDED * PADDED;

async function gather(options) {
  const { grid, z, jobs, copy } = depthPlan(options);
  const { get } = options;
  grid.d = new Float32Array(grid.w * grid.h).fill(NaN);
  async function load(job) {
    let tile;
    try {
      tile = await get(z, job.east, job.y);
      if (!validTile(tile)) throw new TypeError('Invalid depth tile');
    } catch (_) {
      grid.missing++;
      return;
    }
    copy(job, tile, grid.d);
  }
  // An explicit zoom can span more tiles. Limit simultaneous loads separately
  // from the automatic zoom's limit on the total number of tiles.
  for (let i = 0; i < jobs.length; i += TILE_BATCH) {
    await Promise.all(jobs.slice(i, i + TILE_BATCH).map(load));
  }
  grid.tiles = jobs.length;
  if (grid.missing === jobs.length) throw new Error('No depth tiles available');
  if (options.round) {
    grid.stored = grid.d;
    grid.d = rounded(grid);
  }
  return grid;
}

// Depths are kept to a quarter meter, which draws a flat bottom as terraces. Round
// the steps off for the surface alone: no sample moves more than half a step, and
// land, gaps and the samples beside them stay as they are. Readings use the stored depths.
function rounded({ d, w, h }) {
  const half = FT / 8;
  let from = Float32Array.from(d), to = Float32Array.from(d);
  for (let pass = 0; pass < 4; pass++) {
    for (let y = 1; y < h - 1; y++) for (let x = 1, i = y * w + 1; x < w - 1; x++, i++) {
      if (!(d[i] > half)) continue;
      const mean = (from[i] * 4 + 2 * (from[i - 1] + from[i + 1] + from[i - w] + from[i + w]) +
        from[i - w - 1] + from[i - w + 1] + from[i + w - 1] + from[i + w + 1]) / 16;
      if (Number.isFinite(mean)) to[i] = clamp(mean, d[i] - half, d[i] + half);
    }
    [from, to] = [to, from];
  }
  return from;
}

// A closer look is all or nothing. Keep the original samples for readings and
// use only the six-pass relief result for the surface, including ordinary tiles.
// surveyAt(lat, lon) says which close survey a point has, if any: our own tiles
// also hold NOAA's coarser depths around the sonar, which must not pass for one.
async function gatherDetail({ lat, lon, get, usgsOf, isUsgs, surveyAt, dequant, signal }) {
  const unavailable = () => Object.assign(new Error('No close survey here'), { code: 'NO_SURVEY' });
  const failed = () => Object.assign(new Error('Close survey load failed'), { code: 'DETAIL_LOAD' });
  if (signal?.aborted) throw failed();
  let plan;
  try {
    plan = depthPlan({ lat, lon, get, z: 15, nm: 1.5 });
  } catch (_) {
    throw unavailable();
  }
  const { grid, z, jobs, copy, centerX, centerY } = plan;
  if (jobs.length > 25) throw unavailable();
  let covered = 0, center = false;
  for (const job of jobs) {
    job.own = !!usgsOf(z, job.east, job.y);
    if (job.own) {
      covered++;
      if (job.east === centerX && job.y === centerY) center = true;
    }
  }
  if (!center || covered * 3 < jobs.length * 2) throw unavailable();
  if (surveyAt) {
    const kinds = new Set(), steps = 10;
    let found = 0;
    for (let j = 0; j <= steps; j++) for (let i = 0; i <= steps; i++) {
      const kind = surveyAt(grid.lat0 + (grid.lat1 - grid.lat0) * j / steps, grid.lon0 + (grid.lon1 - grid.lon0) * i / steps);
      if (kind) { found++; kinds.add(kind); }
    }
    if (!surveyAt(lat, lon) || found * 3 < (steps + 1) ** 2 * 2) throw unavailable();
    grid.surveys = kinds;
  }

  grid.detail = true;
  grid.d = new Float32Array(grid.w * grid.h).fill(NaN);
  grid.stored = new Float32Array(grid.d.length).fill(NaN);
  async function load({ east, y, own }) {
    const tile = await get(z, east, y);
    // The ordinary depth reader can silently substitute NOAA. Check the
    // cached source as soon as get resolves, before waiting for other tiles.
    if (signal?.aborted || !validTile(tile) || (own && !isUsgs(z, east, y)) ||
        !tile.some(q => q !== NODATA)) throw failed();
    return tile;
  }

  for (let i = 0; i < jobs.length; i += 4) {
    const batch = jobs.slice(i, i + 4);
    // Reads are shared with the map. Drain all four even on failure so a
    // replacement look never adds its own requests to a canceled batch.
    const results = await Promise.allSettled(batch.map(load));
    if (signal?.aborted || results.some(r => r.status === 'rejected')) throw failed();
    for (let j = 0; j < batch.length; j++) {
      // Cached tiles can all resolve in one turn. Allow input between blurs.
      if (i || j) await new Promise(resolve => setTimeout(resolve, 0));
      if (signal?.aborted) throw failed();
      const tile = results[j].value;
      try {
        const smooth = dequant(tile, 6);
        if (smooth.length !== tile.length) throw new Error('Invalid relief tile');
        copy(batch[j], tile, grid.d, smooth, grid.stored);
      } catch (_) {
        throw failed();
      }
      if (signal?.aborted) throw failed();
    }
  }
  return grid;
}

function checkGrid({ d, w, h, mx, my, stretch = DEFAULT_STRETCH }) {
  if (!Number.isInteger(w) || !Number.isInteger(h) || w < 2 || h < 2 || !d ||
      d.length !== w * h || !Number.isFinite(mx) || mx <= 0 || !Number.isFinite(my) || my <= 0 ||
      !Number.isFinite(stretch) || stretch < 0) throw new RangeError('Invalid terrain grid');
}

// Judge each sample against the original, trusted depths. A near neighbor or
// one on each side rules out a needle without scanning the rest of the window.
function withoutNeedles(d, w, h, limit, striped) {
  let clean = d;
  for (let y = 0; y < h; y++) {
    const top = Math.max(0, y - 1), bottom = Math.min(h - 1, y + 1);
    sample: for (let x = 0, i = y * w; x < w; x++, i++) {
      const z = d[i];
      if (!Number.isFinite(z) || striped?.[i] === 2) continue;
      const left = Math.max(0, x - 1), right = Math.min(w - 1, x + 1);
      let lo = Infinity, hi = -Infinity, count = 0;
      for (let j = top; j <= bottom; j++) for (let k = j * w + left; k <= j * w + right; k++) {
        const v = d[k];
        if (k === i || !Number.isFinite(v) || striped?.[k] === 2) continue;
        lo = Math.min(lo, v);
        hi = Math.max(hi, v);
        if (lo - z <= limit && z - hi <= limit) continue sample;
        count++;
      }
      if (count < 3) continue;
      if (clean === d) clean = d.slice();
      clean[i] = z < lo ? lo : hi;
    }
  }
  return clean;
}

// Inclusive boxes [west, north, east, south] in sample coordinates. Blend the
// opposing spans with weights that retain all measured edges. A span with
// an absent end can carry its remaining end across. Missing samples stay missing,
// and interior readings never become edge controls.
// The picture and then the shape are made from the same ground: it's kept from one to the other.
let kept = null;
function ground(o) {
  const same = kept && kept.d === o.d && kept.doubt === o.doubt && kept.w === o.w && kept.mx === o.mx ? kept.made : null;
  kept = null;
  return same || makeGround(o);
}
function makeGround({ d: raw, w, h, mx, doubt }) {
  if (!doubt || !doubt.length) return { d: withoutNeedles(raw, w, h, mx * FT), striped: null };
  const striped = new Uint8Array(raw.length);
  const boxes = doubt.map(([x0, y0, x1, y1]) =>
    [Math.floor(x0), Math.floor(y0), Math.ceil(x1), Math.ceil(y1)])
    .filter(([a, b, c, e]) => Number.isFinite(a + b + c + e) && a < c && b < e);
  for (const [a, b, c, e] of boxes) {
    for (let y = Math.max(0, b); y <= Math.min(h - 1, e); y++) {
      for (let x = Math.max(0, a); x <= Math.min(w - 1, c); x++) {
        const i = y * w + x;
        if (x !== a && x !== c && y !== b && y !== e) striped[i] = 2;
        else if (!striped[i]) striped[i] = 1;
      }
    }
  }
  const d = withoutNeedles(raw, w, h, mx * FT, striped), depths = Float32Array.from(d);
  for (let i = 0; i < depths.length; i++) if (striped[i] === 2) depths[i] = NaN;
  const edge = (x, y) => {
    if (x < 0 || x >= w || y < 0 || y >= h) return null;
    const i = y * w + x;
    // An end inside another box cannot support a span in either direction.
    if (striped[i] === 2) return NaN;
    return Number.isFinite(d[i]) ? d[i] : null;
  };
  const span = (a, b, t) => a === null ? b : b === null ? a : a * (1 - t) + b * t;
  for (const [a, b, c, e] of boxes) {
    for (let y = Math.max(0, b); y <= Math.min(h - 1, e); y++) {
      const ty = (y - b) / (e - b), horizontal = ty * (1 - ty);
      const left = edge(a, y), right = edge(c, y);
      for (let x = Math.max(0, a); x <= Math.min(w - 1, c); x++) {
        const i = y * w + x;
        if (!Number.isFinite(d[i]) || Number.isFinite(depths[i]) ||
            x === a || x === c || y === b || y === e) continue;
        const tx = (x - a) / (c - a), vertical = tx * (1 - tx);
        const top = edge(x, b), bottom = edge(x, e);
        const across = span(left, right, tx);
        const down = span(top, bottom, ty);
        if (Number.isFinite(across) && Number.isFinite(down)) {
          depths[i] = (horizontal * across + vertical * down) / (horizontal + vertical);
        } else if (Number.isFinite(across) || Number.isFinite(down)) {
          depths[i] = Number.isFinite(across) ? across : down;
        }
      }
    }
  }
  // Where boxes adjoin, a square can lie in line with no trusted edge at all.
  // Fill it from the squares beside it, a ring at a time, so no hole is left.
  let ring = [];
  for (let i = 0; i < depths.length; i++) if (striped[i] === 2 && Number.isFinite(d[i]) && !Number.isFinite(depths[i])) ring.push(i);
  while (ring.length) {
    const next = [], filled = [];
    for (const i of ring) {
      const x = i % w;
      let sum = 0, count = 0;
      for (const v of [x > 0 ? depths[i - 1] : NaN, x + 1 < w ? depths[i + 1] : NaN, depths[i - w], depths[i + w]]) if (Number.isFinite(v)) { sum += v; count++; }
      if (count) filled.push([i, sum / count]); else next.push(i);
    }
    if (!filled.length) break;
    for (const [i, v] of filled) depths[i] = v;
    ring = next;
  }
  return { d: depths, striped };
}

function gradient(a, b, mid) {
  if (Number.isFinite(a)) return Number.isFinite(b) ? (b - a) * .5 : mid - a;
  return Number.isFinite(b) ? b - mid : 0;
}

// How much of the sky each sample sees over the ground around it: eight ways, out to 32
// samples. Wide and soft, so every fourth sample is enough, blended between.
const SKY_STEPS = [2, 4, 8, 16, 32], SKY_REACH = 32, SKY_EVERY = 4;
function skylight(d, w, h, mx, my, up) {
  const cols = Math.ceil((w - 1) / SKY_EVERY) + 1, rows = Math.ceil((h - 1) / SKY_EVERY) + 1, sky = new Float32Array(cols * rows);
  const ways = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]], n = SKY_STEPS.length;
  const skip = new Int32Array(8 * n), scale = new Float64Array(8 * n);
  ways.forEach(([dx, dy], j) => SKY_STEPS.forEach((step, k) => {
    skip[j * n + k] = step * (dy * w + dx);
    scale[j * n + k] = up / (step * Math.hypot(dx * mx, dy * my));
  }));
  for (let j = 0, i = 0; j < rows; j++) for (let k = 0; k < cols; k++, i++) {
    const x = Math.min(w - 1, SKY_EVERY * k), y = Math.min(h - 1, SKY_EVERY * j), at = y * w + x, feet = d[at];
    const inside = x >= SKY_REACH && y >= SKY_REACH && x < w - SKY_REACH && y < h - SKY_REACH;
    let sum = 0;
    // Away from the rim every place looked at is in the square, so the steps are written out.
    if (inside) for (let o = 0; o < 40; o += 5) {
      const a = (feet - d[at + skip[o]]) * scale[o], b = (feet - d[at + skip[o + 1]]) * scale[o + 1], c = (feet - d[at + skip[o + 2]]) * scale[o + 2],
        e = (feet - d[at + skip[o + 3]]) * scale[o + 3], f = (feet - d[at + skip[o + 4]]) * scale[o + 4];
      let high = a > 0 ? a : 0;   // (never true beside a gap)
      if (b > high) high = b;
      if (c > high) high = c;
      if (e > high) high = e;
      if (f > high) high = f;
      sum += high ? 1 / Math.sqrt(1 + high * high) : 1;
    } else for (let way = 0; way < 8; way++) {
      let high = 0;
      for (let q = 0; q < n; q++) {
        const px = x + SKY_STEPS[q] * ways[way][0], py = y + SKY_STEPS[q] * ways[way][1];
        if (px < 0 || py < 0 || px >= w || py >= h) break;
        const rise = (feet - d[at + skip[way * n + q]]) * scale[way * n + q];
        if (rise > high) high = rise;
      }
      sum += 1 / Math.sqrt(1 + high * high);
    }
    sky[i] = sum / 8;
  }
  return { sky, cols };
}

// Light for every sample: the sky it sees, a soft sun from the northwest, and small shapes
// lifted a little. No slope comes out black. A gap neither blocks light nor bends it.
function lighting({ d, w, h, mx, my, detail, stretch }) {
  const out = new Float32Array(w * h), up = .8 * stretch / FT;
  const { sky, cols } = skylight(d, w, h, mx, my, up);
  const sx = up / mx, sy = up / my, lift = .05 * Math.min(1, 8 / mx);
  const row = new Float32Array(cols + 1);
  for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i++) {
    if (x === 0) for (let k = 0, at = (y >> 2) * cols, next = Math.min(at + cols, sky.length - cols), t = (y & 3) / 4; k <= cols; k++) {
      const q = Math.min(k, cols - 1);
      row[k] = sky[at + q] + (sky[next + q] - sky[at + q]) * t;
    }
    const feet = d[i];
    if (!(feet === feet)) continue;
    let dx, dy;
    if (x > 0 && y > 0 && x + 1 < w && y + 1 < h) {
      dx = (d[i + 1] - d[i - 1]) * .5;
      dy = (d[i + w] - d[i - w]) * .5;
    }
    if (!(dx + dy === dx + dy)) {
      dx = gradient(x > 0 ? d[i - 1] : NaN, x + 1 < w ? d[i + 1] : NaN, feet);
      dy = gradient(y > 0 ? d[i - w] : NaN, y + 1 < h ? d[i + w] : NaN, feet);
    }
    // In the closer look a single rounded quarter-meter step still leaves a faint
    // line. Fade in its slope light from 7.5 cm to 25 cm per sample.
    let gx = dx * sx, gy = dy * sy;
    if (detail && feet > 0) {
      const strength = clamp((Math.sqrt(dx * dx + dy * dy) / FT - .075) / (.25 - .075), 0, 1);
      gx *= strength;
      gy *= strength;
    }
    const flat = 1 / Math.sqrt(1 + gx * gx + gy * gy);
    const facing = .62 - .55 * (gx + gy), sun = facing > 0 ? facing * flat : 0;
    const k = x >> 2, t = (x & 3) / 4, seen = row[k] + (row[k + 1] - row[k]) * t;
    let shape = 0;
    if (x >= 5 && x < w - 5 && y >= 5 && y < h - 5) {
      const rise = (d[i + 5] + d[i - 5] + d[i + 5 * w] + d[i - 5 * w]) / 4 - feet;
      // Only more than one stored step counts, so sand and mud stay even.
      shape = rise > FT / 4 ? rise - FT / 4 : rise < -FT / 4 ? rise + FT / 4 : 0;
    }
    shape *= lift;
    const light = (.72 + .69 * sun + .38 * (flat - 1)) * (.35 + .65 * seen) * (1 + (shape > .35 ? .35 : shape < -.3 ? -.3 : shape));
    out[i] = light < .5 ? .35 + .3 * (light > 0 ? light : 0) : light;   // (the floor of a narrow canyon keeps its color)
  }
  return out;
}

function skin(o) {
  checkGrid(o);
  const { w, h, mx, my, land = [112, 122, 92], stretch = DEFAULT_STRETCH } = o;
  const made = ground(o), { d, striped } = made, image = new ImageData(w, h), pixels = image.data;
  const color = o.fitColor ? o.fitColor(d, striped) : o.color;
  const light = lighting({ d, w, h, mx, my, stretch, detail: o.detail === true });
  for (let y = 0, i = 0, p = 0; y < h; y++) for (let x = 0; x < w; x++, i++, p += 4) {
    const feet = d[i];
    if (!Number.isFinite(feet)) continue;
    if (striped && striped[i]) {
      pixels[p] = pixels[p + 1] = pixels[p + 2] = (x + y) % 9 < 2 ? 96 : 147;
    } else {
      const rgb = feet <= 0 ? land : color(x, y, feet);
      pixels[p] = light[i] * rgb[0];
      pixels[p + 1] = light[i] * rgb[1];
      pixels[p + 2] = light[i] * rgb[2];
    }
    pixels[p + 3] = 255;
  }
  kept = { d: o.d, doubt: o.doubt, w, mx, made };
  return image;
}

// Keep the native grid when it fits. Otherwise use evenly spaced native
// vertices including both ends of each axis.
function mesh({ w, h, stretch = DEFAULT_STRETCH }, d, useUint, striped) {
  const nx = w - 1, ny = h - 1;
  let cols = nx, rows = ny;
  if (!useUint && (cols * rows > MAX_QUADS || w * h > MAX_VERTICES)) {
    const scale = Math.sqrt(MAX_QUADS / (nx * ny));
    const maxAxis = Math.floor(MAX_VERTICES / 2) - 1;
    cols = clamp(Math.floor(nx * scale), 1, Math.min(nx, maxAxis));
    rows = clamp(Math.floor(ny * scale), 1, Math.min(ny, maxAxis));
    cols = Math.min(cols, Math.floor(MAX_VERTICES / (rows + 1)) - 1);
    rows = Math.min(rows, Math.floor(MAX_QUADS / cols), Math.floor(MAX_VERTICES / (cols + 1)) - 1);
  } else if (cols * rows > MESH_QUADS) {
    const scale = Math.sqrt(MESH_QUADS / (nx * ny));
    cols = Math.max(1, Math.floor(nx * scale));
    rows = Math.max(1, Math.floor(ny * scale));
  }
  const axis = (n, count) => Int32Array.from({ length: count + 1 }, (_, i) => Math.round(i * n / count));
  const xs = axis(nx, cols), ys = axis(ny, rows), stride = cols + 1;
  const vertices = new Float32Array(stride * (rows + 1) * 3);
  const levels = new Float64Array(stride * (rows + 1));
  const Index = useUint ? Uint32Array : Uint16Array;
  const indices = new Index(cols * rows * 6);
  const validity = new Uint8Array(w * h);   // 0: a hole. STRIPED: solid, but its depth is uncertain, so no depth line there
  for (let y = 0; y < ny; y++) for (let x = 0, i = y * w; x < nx; x++, i++) {
    validity[i] = Number.isFinite(d[i] + d[i + 1] + d[i + w] + d[i + w + 1]) ?
      striped && (striped[i] || striped[i + 1] || striped[i + w] || striped[i + w + 1]) ? STRIPED : 255 : 0;
  }
  const rx = Math.ceil(nx / cols), ry = Math.ceil(ny / rows);
  const heightAt = (x, y) => {
    let feet = d[y * w + x];
    if (!Number.isFinite(feet) && (rx > 1 || ry > 1)) {
      // A coarse vertex can fall in a hole while its cell still contains sound
      // ground. Borrow the closest finite sample only within its mesh spacing.
      let nearest = Infinity;
      for (let j = Math.max(0, y - ry); j <= Math.min(ny, y + ry); j++) {
        for (let i = Math.max(0, x - rx); i <= Math.min(nx, x + rx); i++) {
          const v = d[j * w + i], dist = (j - y) ** 2 + (i - x) ** 2;
          if (dist < nearest && Number.isFinite(v)) { feet = v; nearest = dist; }
        }
      }
    }
    return Number.isFinite(feet) ? Math.min(50, -feet / FT) * stretch : 0;
  };
  let limit = 0;
  for (let j = 0, i = 0; j <= rows; j++) for (let k = 0; k <= cols; k++, i += 3) {
    vertices[i] = xs[k];
    vertices[i + 1] = ys[j];
    // Project and pick at the same native height with full CPU precision.
    const z = levels[j * stride + k] = heightAt(xs[k], ys[j]);
    vertices[i + 2] = z;
    limit = Math.max(limit, Math.abs(z));
  }
  for (let j = 0, i = 0; j < rows; j++) for (let k = 0; k < cols; k++, i += 6) {
    const a = j * stride + k;
    indices[i] = a;
    indices[i + 1] = a + 1;
    indices[i + 2] = a + stride;
    indices[i + 3] = a + 1;
    indices[i + 4] = a + stride + 1;
    indices[i + 5] = a + stride;
  }

  const lookup = (n, samples) => {
    const map = new Int32Array(n + 1);
    for (let i = 0; i < samples.length - 1; i++) map.fill(i, samples[i], samples[i + 1]);
    map[n] = samples.length - 2;
    return v => map[clamp(Math.floor(v), 0, n)];
  };
  return { xs, ys, stride, vertices, levels, indices, validity, limit, col: lookup(nx, xs), row: lookup(ny, ys) };
}

function graphics(gl, terrain, w, h, image, stretch, step, mx) {
  const precision = gl.getShaderPrecisionFormat(gl.FRAGMENT_SHADER, gl.HIGH_FLOAT);
  const high = !!(precision && precision.precision);
  const lines = step > 0 && high && !!gl.getExtension('OES_standard_derivatives');
  const varying = 'varying ' + (high ? 'highp' : 'mediump') + ' vec2 sampleXY;' + (lines ? ' varying highp float feet;' : '');
  const vertex = [
    'attribute vec3 point;',
    'uniform vec2 center, right, along, sineCosine, scale, depth;',
    'uniform float distance, datum;',
    varying,
    'void main() {',
    '  vec2 q = point.xy - center;',
    '  float dir = dot(along, q);',
    '  float z = distance + dir * sineCosine.y - (point.z - datum) * sineCosine.x;',
    '  float y = dir * sineCosine.x + (point.z - datum) * sineCosine.y;',
    '  gl_Position = vec4(dot(right, q) * scale.x, y * scale.y + ' + (1 - 2 * MIDDLE).toFixed(3) + ' * z, depth.x * z + depth.y, z);',
    '  sampleXY = point.xy;',
    lines ? '  feet = -point.z * ' + (FT / stretch).toFixed(6) + ';' : '',
    '}',
  ].join('\n');
  const fragment = [
    lines ? '#extension GL_OES_standard_derivatives : enable' : '',
    'precision ' + (high ? 'highp' : 'mediump') + ' float;',
    'uniform sampler2D paint, valid;',
    'uniform vec2 grid;',
    varying,
    'void main() {',
    '  vec2 cell = clamp(floor(sampleXY), vec2(0.), grid - 2.);',
    '  float sound = texture2D(valid, (cell + .5) / grid).r;',
    '  if (sound < .5) discard;',
    '  gl_FragColor = texture2D(paint, (sampleXY + .5) / grid);',
    // Depth lines a hair wide on the screen, each fifth one heavier. They fade out
    // where they would run together, and where flat ground lies at a line's own depth and
    // would all be line. fwidth is taken everywhere, not inside a branch.
    ...(lines ? [
      '  float a = feet / ' + step.toFixed(1) + ', b = a / 5., wa = max(fwidth(a), 1e-5), wb = max(fwidth(b), 1e-5);',
      '  vec2 over = fwidth(sampleXY); float incline = fwidth(feet) / max((over.x + over.y) * ' + (mx * FT).toFixed(4) + ', 1e-6);',
      '  float thin = (1. - smoothstep(.6, 1.5, abs(fract(a - .5) - .5) / wa)) * (1. - smoothstep(.12, .3, wa));',
      '  float bold = (1. - smoothstep(1.1, 2.2, abs(fract(b - .5) - .5) / wb)) * (1. - smoothstep(.12, .3, wb));',
      '  if (sound > .8 && feet > 1.) gl_FragColor.rgb = mix(gl_FragColor.rgb, vec3(.03, .07, .11), max(thin * .38, bold * .72) * smoothstep(.0003, .001, incline));',
    ] : []),
    '}',
  ].join('\n');

  const program = gl.createProgram();
  const shaders = [], buffers = [], textures = [];
  function dispose() {
    for (const s of shaders) gl.deleteShader(s);
    for (const b of buffers) gl.deleteBuffer(b);
    for (const t of textures) gl.deleteTexture(t);
    gl.deleteProgram(program);
  }

  function shader(type, source) {
    const s = gl.createShader(type);
    shaders.push(s);
    gl.shaderSource(s, source);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(program, s);
  }

  function buffer(target, data) {
    const b = gl.createBuffer();
    buffers.push(b);
    gl.bindBuffer(target, b);
    gl.bufferData(target, data, gl.STATIC_DRAW);
  }

  function texture(unit, filter) {
    const tex = gl.createTexture();
    textures.push(tex);
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, filter);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  const uniforms = {};
  function upload(color) {
    gl.activeTexture(gl.TEXTURE0);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, color.data);
  }

  try {
    shader(gl.VERTEX_SHADER, vertex);
    shader(gl.FRAGMENT_SHADER, fragment);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
    for (const s of shaders.splice(0)) {
      gl.detachShader(program, s);
      gl.deleteShader(s);
    }
    gl.useProgram(program);
    for (const name of ['center', 'right', 'along', 'sineCosine', 'scale', 'depth', 'distance', 'datum', 'grid', 'paint', 'valid']) {
      uniforms[name] = gl.getUniformLocation(program, name);
    }
    buffer(gl.ARRAY_BUFFER, terrain.vertices);
    const attr = gl.getAttribLocation(program, 'point');
    gl.enableVertexAttribArray(attr);
    gl.vertexAttribPointer(attr, 3, gl.FLOAT, false, 0, 0);
    buffer(gl.ELEMENT_ARRAY_BUFFER, terrain.indices);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    texture(0, gl.LINEAR);
    upload(image);
    texture(1, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.LUMINANCE, w, h, 0, gl.LUMINANCE, gl.UNSIGNED_BYTE, terrain.validity);
    gl.uniform1i(uniforms.paint, 0);
    gl.uniform1i(uniforms.valid, 1);
    gl.uniform2f(uniforms.grid, w, h);
    gl.enable(gl.DEPTH_TEST);
    gl.clearColor(BACK[0], BACK[1], BACK[2], 1);
    const type = terrain.indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT;
    return { uniforms, upload, dispose, lines, count: terrain.indices.length, type };
  } catch (error) {
    dispose();
    throw error;
  }
}

// After free() this canvas's context is lost. Reopening needs a fresh canvas.
function view(canvas, o) {
  checkGrid(o);
  const { w, h, mx, my } = o, maxX = w - 1, maxY = h - 1;
  let image = o.skin, onmove = o.onmove;
  function checkSkin(paint) {
    if (!paint || paint.width !== w || paint.height !== h || !(paint.data instanceof Uint8ClampedArray)) {
      throw new RangeError('Skin must be ImageData matching the depth grid');
    }
  }
  checkSkin(image);
  let gl = canvas.getContext('webgl', ATTRS);
  if (!gl) throw new Error('WebGL 1 is unavailable');
  let release = gl.getExtension('WEBGL_lose_context');
  if (!release) throw new Error('WebGL context release is unavailable');
  let gpu, terrain;
  function uploadTerrain() {
    // Extensions must be enabled again after a context loss. Rebuild a
    // large mesh on restore, falling back if capability changed.
    if (!terrain?.vertices) {
      const { d, striped } = ground(o);
      terrain = mesh(o, d, gl.getExtension('OES_element_index_uint'), striped);
    }
    const large = terrain.indices instanceof Uint32Array;
    gpu = graphics(gl, terrain, w, h, image, o.stretch ?? DEFAULT_STRETCH, o.lines, o.mx);
    // Picking uses levels. No need to retain the large upload arrays.
    if (large) terrain.vertices = terrain.indices = null;
  }
  try {
    if (Math.max(w, h, GATHER_EDGE) > gl.getParameter(gl.MAX_TEXTURE_SIZE)) {
      throw new RangeError('Depth grid exceeds the texture limit');
    }
    uploadTerrain();
  } catch (error) {
    release.loseContext();
    throw error;
  }

  // The close grid can open below 1x to keep the same ground scale as the wide view.
  const minZoom = Number.isFinite(o.minZoom) && o.minZoom > 0 && o.minZoom <= 1 ? o.minZoom : 1;
  const state = { turn: 30, tilt: 34, zoom: 1, x: maxX / 2, y: maxY / 2 };
  const points = new Map(), listeners = [];
  let width = 0, height = 0, frame = 0, disposed = false, dirtySkin = false;
  let drag = null, pinch = null;
  const span = Math.max(maxX * mx, maxY * my);
  const near = Math.max(span * .0005, .001);
  let c, s, sinT, cosT, distance, far, f, datum = 0;
  if (o.centerDepth && !valid(state.x, state.y)) {
    // On first opening above a gap, aim at the closest drawable cell.
    // This only sets the camera height. The gap remains empty and unpickable.
    let best = Infinity;
    for (let y = 0; y < maxY; y++) for (let x = 0; x < maxX; x++) {
      if (!terrain.validity[y * w + x]) continue;
      const d2 = ((x + .5 - state.x) * mx) ** 2 + ((y + .5 - state.y) * my) ** 2;
      if (d2 < best) { best = d2; datum = elevation(x + .5, y + .5); }
    }
  }
  function camera() {
    c = Math.cos(state.turn * RAD); s = Math.sin(state.turn * RAD);
    sinT = Math.sin(state.tilt * RAD); cosT = Math.cos(state.tilt * RAD);
    distance = .61 * span / state.zoom;
    // Move the camera's vertical origin with the terrain. A gap has no
    // sounding, so retain the last valid origin until back over solid ground.
    if (o.centerDepth && valid(state.x, state.y)) datum = elevation(state.x, state.y);
    far = near + distance + 2 * span + terrain.limit + Math.abs(datum);
    f = height * 1850 / 1900;
  }

  function draw() {
    frame = 0;
    if (!gpu || !width || !height || gl.isContextLost()) return;
    if (dirtySkin) {
      gpu.upload(image);
      dirtySkin = false;
    }
    const u = gpu.uniforms;
    gl.uniform2f(u.center, state.x, state.y);
    gl.uniform2f(u.right, c * mx, s * my);
    gl.uniform2f(u.along, s * mx, -c * my);
    gl.uniform2f(u.sineCosine, sinT, cosT);
    gl.uniform2f(u.scale, 2 * f / width, 2 * f / height);
    gl.uniform2f(u.depth, (far + near) / (far - near), -2 * far * near / (far - near));
    gl.uniform1f(u.distance, distance);
    gl.uniform1f(u.datum, datum);
    gl.viewport(0, 0, gl.drawingBufferWidth, gl.drawingBufferHeight);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.drawElements(gl.TRIANGLES, gpu.count, gpu.type, 0);
    if (onmove) onmove();
  }

  function redraw() {
    if (!disposed && gpu && !frame && width && height) frame = requestAnimationFrame(draw);
  }

  function look(next = {}) {
    if (disposed) return { ...state };
    const turn = Number.isFinite(next.turn) ? wrap(next.turn, 360) : state.turn;
    const tilt = Number.isFinite(next.tilt) ? clamp(next.tilt, 12, 85) : state.tilt;
    const zoom = Number.isFinite(next.zoom) ? clamp(next.zoom, minZoom, 8) : state.zoom;
    const x = Number.isFinite(next.x) ? clamp(next.x, 0, maxX) : state.x;
    const y = Number.isFinite(next.y) ? clamp(next.y, 0, maxY) : state.y;
    if (turn !== state.turn || tilt !== state.tilt || zoom !== state.zoom || x !== state.x || y !== state.y) {
      Object.assign(state, { turn, tilt, zoom, x, y });
      camera();
      redraw();
    }
    return { ...state };
  }

  function size() {
    if (disposed) return;
    const { width: cssWidth, height: cssHeight } = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    const pw = Math.max(1, Math.round(cssWidth * dpr)), ph = Math.max(1, Math.round(cssHeight * dpr));
    if (width === cssWidth && height === cssHeight && canvas.width === pw && canvas.height === ph) return;
    width = cssWidth;
    height = cssHeight;
    if (canvas.width !== pw) canvas.width = pw;
    if (canvas.height !== ph) canvas.height = ph;
    camera();
    redraw();
  }

  // A hole occupies exactly the native quads touching its absent samples.
  // A point on a shared edge is also supported by a sound quad on either side.
  function valid(x, y) {
    const i = clamp(Math.floor(x), 0, maxX - 1), j = clamp(Math.floor(y), 0, maxY - 1);
    const left = i > 0 && Math.abs(x - i) < 1e-7, up = j > 0 && Math.abs(y - j) < 1e-7;
    const k = j * w + i, v = terrain.validity;
    return v[k] || (left && v[k - 1]) || (up && v[k - w]) || (left && up && v[k - w - 1]);
  }

  function heights(i, j) {
    const { stride, levels } = terrain, k = j * stride + i;
    return [levels[k], levels[k + 1], levels[k + stride], levels[k + stride + 1]];
  }

  function elevation(x, y) {
    const i = terrain.col(x), j = terrain.row(y), { xs, ys } = terrain;
    const tx = (x - xs[i]) / (xs[i + 1] - xs[i]), ty = (y - ys[j]) / (ys[j + 1] - ys[j]);
    const [a, b, c, d] = heights(i, j);
    return tx + ty <= 1 ? a + (b - a) * tx + (c - a) * ty :
      d + (c - d) * (1 - tx) + (b - d) * (1 - ty);
  }

  // Walk just the grid cells intersected by this screen ray, nearest first.
  // Intersect their two planes, then apply the same native mask as the shader.
  function trace(px, py) {
    const u = (px - width * .5) / f, v = (height * MIDDLE - py) / f;
    const pitch = cosT + v * sinT;
    const ox = state.x - s * cosT * distance / mx, dx = (s * pitch + c * u) / mx;
    const oy = state.y + c * cosT * distance / my, dy = (s * u - c * pitch) / my;
    const oz = datum + distance * sinT, dz = v * cosT - sinT;
    const { xs, ys } = terrain, eps = 1e-7;
    // Ignore sub-epsilon drift along an edge when stepping between cells.
    const stepX = Math.abs(dx * far) > eps ? Math.sign(dx) : 0;
    const stepY = Math.abs(dy * far) > eps ? Math.sign(dy) : 0;
    let start = near, end = far;
    if (stepX) {
      start = Math.max(start, ((stepX > 0 ? 0 : maxX) - ox) / dx);
      end = Math.min(end, ((stepX > 0 ? maxX : 0) - ox) / dx);
    } else if (ox < -eps || ox > maxX + eps) return null;
    if (stepY) {
      start = Math.max(start, ((stepY > 0 ? 0 : maxY) - oy) / dy);
      end = Math.min(end, ((stepY > 0 ? maxY : 0) - oy) / dy);
    } else if (oy < -eps || oy > maxY + eps) return null;
    let i = terrain.col(ox + dx * start), j = terrain.row(oy + dy * start);
    while (start <= end + eps && i >= 0 && j >= 0 && i + 1 < xs.length && j + 1 < ys.length) {
      const ax = xs[i], ay = ys[j], wx = xs[i + 1] - ax, wy = ys[j + 1] - ay;
      const ex = stepX ? (xs[i + (stepX > 0 ? 1 : 0)] - ox) / dx : Infinity;
      const ey = stepY ? (ys[j + (stepY > 0 ? 1 : 0)] - oy) / dy : Infinity;
      const stop = Math.min(ex, ey, end), [z0, z1, z2, z3] = heights(i, j);
      let hit = null;
      for (let tri = 0; tri < 2; tri++) {
        const zx = (tri ? z3 - z2 : z1 - z0) / wx, zy = (tri ? z3 - z1 : z2 - z0) / wy;
        const hx = tri ? ax + wx : ax, hy = tri ? ay + wy : ay, hz = tri ? z3 : z0;
        const t = (hz + zx * (ox - hx) + zy * (oy - hy) - oz) / (dz - zx * dx - zy * dy);
        if (!Number.isFinite(t) || t < start - eps || t > stop + eps || (hit && t >= hit.t)) continue;
        const x = clamp(ox + dx * t, 0, maxX), y = clamp(oy + dy * t, 0, maxY);
        const diag = (x - ax) / wx + (y - ay) / wy;
        if ((tri ? diag >= 1 - eps : diag <= 1 + eps) && valid(x, y)) hit = { x, y, t };
      }
      if (hit) return hit;
      if (ex <= ey) i += stepX;
      if (ey <= ex) j += stepY;
      if (stop === end) break;
      start = stop;
    }
    return null;
  }

  function pick(x, y) {
    if (disposed || !f || !(x >= 0 && x < width && y >= 0 && y < height)) return null;
    const hit = trace(x, y);
    return hit ? { x: hit.x, y: hit.y } : null;
  }

  // feet: the place on the screen of a point hung at that depth over (x, y), hidden by nothing.
  function at(x, y, feet) {
    if (disposed || !f || !(x >= 0 && x <= maxX && y >= 0 && y <= maxY) || !valid(x, y)) {
      return { x: NaN, y: NaN, hidden: false, out: true };
    }
    const east = (x - state.x) * mx, south = (y - state.y) * my, up = (feet == null ? elevation(x, y) : -feet / FT * (o.stretch ?? DEFAULT_STRETCH)) - datum;
    const forward = east * s - south * c;
    const depth = distance + forward * cosT - up * sinT;
    const px = width * .5 + f * (east * c + south * s) / depth;
    const py = height * MIDDLE - f * (forward * sinT + up * cosT) / depth;
    const out = depth < near || depth > far || px < 0 || px >= width || py < 0 || py >= height;
    const hit = out || feet != null ? null : trace(px, py);
    return { x: px, y: py, hidden: !!hit && hit.t < depth - Math.max(1e-6, depth * 1e-7), out };
  }

  function snapshot() {
    const [a, b] = points.values();
    if (!a) return null;
    return b ? { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, span: Math.hypot(a.x - b.x, a.y - b.y) } :
      { x: a.x, y: a.y, span: 0 };
  }

  function pan(dx, dy, origin = state, zoom = state.zoom) {
    const meters = .61 * span / (origin.zoom * Math.max(1, f));
    const side = -dx * meters, along = dy * meters / sinT;
    look({ zoom, x: origin.x + (c * side + s * along) / mx, y: origin.y + (s * side - c * along) / my });
  }

  function rebase() {
    drag = snapshot();
    pinch = points.size === 2 ? { start: drag, origin: { ...state } } : null;
  }

  function down(e) {
    if (points.size >= 2 || (e.pointerType !== 'touch' && (e.button !== 0 || points.size))) return;
    points.set(e.pointerId, { x: e.clientX, y: e.clientY });
    canvas.setPointerCapture(e.pointerId);
    rebase();
  }

  function move(e) {
    if (!points.has(e.pointerId)) return;
    points.set(e.pointerId, { x: e.clientX, y: e.clientY });
    const next = snapshot(), dx = next.x - drag.x, dy = next.y - drag.y;
    if (pinch) {
      const { start, origin } = pinch;
      if (start.span > 0) {
        pan(next.x - start.x, next.y - start.y, origin, origin.zoom * next.span / start.span);
      } else if (next.span > 0) {
        pinch = { start: next, origin: { ...state } };
      }
    } else if (e.pointerType === 'mouse' && e.shiftKey) {
      pan(dx, dy);
    } else {
      look({ turn: state.turn - dx * .33, tilt: state.tilt + dy * .28 });
    }
    drag = next;
  }

  function up(e) {
    if (points.delete(e.pointerId)) rebase();
  }

  function wheel(e) {
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? height : 1;
    look({ zoom: state.zoom * Math.exp(clamp(-e.deltaY * unit * .002, -4, 4)) });
  }

  function key(e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    switch (e.key) {
      case 'ArrowLeft': if (e.shiftKey) pan(-24, 0); else look({ turn: state.turn - 8 }); break;
      case 'ArrowRight': if (e.shiftKey) pan(24, 0); else look({ turn: state.turn + 8 }); break;
      case 'ArrowUp': if (e.shiftKey) pan(0, -24); else look({ tilt: state.tilt + 4 }); break;
      case 'ArrowDown': if (e.shiftKey) pan(0, 24); else look({ tilt: state.tilt - 4 }); break;
      case '+': case '=': look({ zoom: state.zoom * 1.2 }); break;
      case '-': look({ zoom: state.zoom / 1.2 }); break;
      default: return;
    }
    e.preventDefault();
  }

  function lost(e) {
    e.preventDefault();
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    gpu = null;
  }

  function restored() {
    release = gl.getExtension('WEBGL_lose_context');
    uploadTerrain();
    dirtySkin = false;
    redraw();
  }

  function listen(type, fn, options) {
    canvas.addEventListener(type, fn, options);
    listeners.push([type, fn, options]);
  }

  const touchAction = canvas.style.touchAction, addedTab = !canvas.hasAttribute('tabindex');
  canvas.style.touchAction = 'none';
  if (addedTab) canvas.tabIndex = 0;
  listen('pointerdown', down);
  listen('pointermove', move);
  listen('pointerup', up);
  listen('pointercancel', up);
  listen('lostpointercapture', up);
  listen('wheel', wheel, { passive: false });
  listen('keydown', key);
  listen('webglcontextlost', lost);
  listen('webglcontextrestored', restored);

  function free() {
    kept = null;
    if (disposed) return;
    disposed = true;
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    for (const [type, fn, options] of listeners) canvas.removeEventListener(type, fn, options);
    listeners.length = 0;
    for (const id of points.keys()) if (canvas.hasPointerCapture(id)) canvas.releasePointerCapture(id);
    points.clear();
    drag = pinch = null;
    canvas.style.touchAction = touchAction;
    if (addedTab) canvas.removeAttribute('tabindex');
    if (!gl.isContextLost()) {
      if (gpu) gpu.dispose();
      release.loseContext();
    }
    gpu = image = release = gl = terrain = onmove = canvas = null;
  }

  size();
  return { look, at, pick, size, free, lines: gpu.lines, skin(next) {
    if (disposed) return;
    checkSkin(next);
    image = next;
    dirtySkin = true;
    redraw();
  } };
}

window.SFCBottom3D = { can, gather, gatherDetail, skin, view };
})();
