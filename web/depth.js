/* SoCal Fish Charts — depth tiles from the NOAA NCEI depth mosaic (no libraries).
   Each map tile asks NOAA for a 258×258 grid of 16-bit integers: depth in quarter-meters,
   with one extra sample on every side so contour lines join up across tile edges.
   NOAA sends it as LERC (about 55 KB; v0.10.0) or, as a fallback, an LZW-compressed TIFF (about 95 KB), both decoded here.
   Near shore in U.S. waters (to about 400 ft), zoom 14 and closer use the app's own tiles instead (tiles/usgs, listed in
   data/usgs.json): the USGS 1 m Southern California survey model blended with NOAA's mosaic (pipeline/usgs_depth.py),
   the same 258×258 grid, about 10 KB each. Zoom 16 is made from the zoom-15 tile. Any problem with one: NOAA's tile instead.
   At seven offshore banks the app's own tiles, from zoom 9 to 14, hold ship sonar joined with NOAA's mosaic (pipeline/ship_sonar.py; closer in, enlarged).
   Two of NOAA's models count from high water, so their depths are brought to low water here, as every tile is read; and some
   places are listed where NOAA's sources disagree, so no screen shows a number there. The evidence for both is in
   pipeline/depth_places.json (tools/test_depth_places.py keeps the two the same). */
(() => {
'use strict';
const SCALE = 4;                 // NOAA multiplies meters by 4 before rounding to 16-bit integers (quarter-meter steps)
const N = 256, PAD = 1, M = N + 2 * PAD;
const NODATA = -32768;
const FT = 3.28084;
const BASE = 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer/exportImage';
const RR = encodeURIComponent(JSON.stringify({ rasterFunction: 'Arithmetic', rasterFunctionArguments: { Raster: '$$', Raster2: SCALE, Operation: 3 }, outputPixelType: 'S16' }));

// ---------- where NOAA's depths need help (pipeline/depth_places.json has the evidence) ----------
// Boxes are [south, west, north, east]. HIGH_IN counts from high water, except HIGH_NOT, where the Orange County and San Diego
// models lie on top. HIGH_Q: the tide between high and low water there, in quarter-meters (1.5 m, 4.9 ft).
const HIGH_IN = [[33.77, -120.51, 34.62, -119.14], [33.20, -119.14, 34.20, -117.80]];
const HIGH_NOT = [[32.62, -118.90, 33.85, -117.45], [32.45, -117.83, 33.60, -117.00]];
const HIGH_Q = 6;
// (the last 22: Mexican water, false pits and spikes from the Coronados to Punta Banda)
const UNSURE = [[32.383, -117.33, 32.452, -117.25], [33.189, -119.524, 33.205, -119.476], [33.236, -119.649, 33.251, -119.625],
  [33.2, -119.29, 33.221, -119.274], [33.245, -119.322, 33.259, -119.299], [33.942, -120.398, 33.969, -120.378],
  [33.982, -118.816, 33.996, -118.794], [34.114, -120.452, 34.127, -120.431], [32.7101, -117.7251, 32.7122, -117.7238],
  [32.062, -118.2921, 32.1001, -118.2801], [32.0982, -118.2813, 32.1001, -118.2786], [32.0976, -118.2584, 32.1001, -118.2552],
  [32.0803, -118.2543, 32.1001, -118.2359], [32.0833, -118.2635, 32.0951, -118.2542], [32.0793, -118.2549, 32.0812, -118.2531],
  [32.0725, -118.2521, 32.0804, -118.2336], [32.0717, -118.2802, 32.0801, -118.2747], [32.0738, -118.2609, 32.0754, -118.2587],
  [32.068, -118.2519, 32.0726, -118.2406], [32.0589, -118.2442, 32.0719, -118.2359], [32.062, -118.2802, 32.0718, -118.2706],
  [32.0682, -118.2328, 32.0708, -118.2302], [32.0449, -118.2921, 32.0621, -118.2652], [32.0473, -118.2653, 32.0553, -118.2588],
  [32.0498, -118.2347, 32.0528, -118.2321], [32.0449, -118.2613, 32.0474, -118.2551], [32.04, -118.251, 32.043, -118.2488],
  [32.009, -118.2193, 32.022, -118.2099], [33.4199, -119.1716, 33.4215, -119.1697], [33.4197, -119.1465, 33.421, -119.145],
  [33.4037, -119.061, 33.4091, -119.0457], [33.4059, -119.0282, 33.4091, -119.0149], [33.4001, -119.0597, 33.4016, -119.0476],
  [33.3954, -119.0464, 33.3991, -119.038], [33.3893, -119.0417, 33.3927, -119.0335], [33.38, -119.073, 33.3823, -119.0678],
  [33.3761, -119.1203, 33.3804, -119.1106], [33.3693, -119.0696, 33.3773, -119.0665], [33.3725, -119.0555, 33.3758, -119.0481],
  [33.3714, -119.0773, 33.3737, -119.0708], [33.366, -119.0327, 33.3708, -119.0253], [33.3668, -119.0645, 33.3704, -119.0575],
  [33.356, -119.0353, 33.3636, -119.024], [33.3589, -119.043, 33.3618, -119.039], [33.3531, -119.0211, 33.3608, -119.0099],
  [33.3585, -119.058, 33.3597, -119.0545], [33.3524, -119.0319, 33.3536, -119.0305], [33.3419, -118.987, 33.3428, -118.9845],
  [32.452, -117.312, 32.474, -117.28], [32.328, -117.326, 32.383, -117.208], [32.383, -117.265, 32.41, -117.25], [32.25, -117.275, 32.328, -117.155],
  [32.178, -117.075, 32.28, -116.985], [32.416, -117.216, 32.452, -117.2], [32.356, -117.199, 32.408, -117.181], [32.335, -117.136, 32.354, -117.12],
  [32.28, -117.12, 32.322, -117.098], [32.206, -117.147, 32.24, -117.121], [32.16, -117.125, 32.192, -117.117], [32.095, -117.116, 32.148, -117.078],
  [32.16, -117.05, 32.178, -117.03], [32.095, -117.078, 32.12, -117.063], [32.055, -117.061, 32.071, -117.043], [32.02, -116.955, 32.2, -116.905],
  [32.019, -116.969, 32.031, -116.956], [31.915, -116.93, 31.985, -116.835], [31.845, -116.862, 31.915, -116.81], [31.784, -116.882, 31.81, -116.853],
  [31.614, -116.846, 31.65, -116.82], [31.573, -116.821, 31.592, -116.796]];   // no depth there, ever
const NOAA_WRONG = [[32.045, -118.292, 32.1, -118.236], [32.008, -118.226, 32.022, -118.21], [33.34, -119.083, 33.386, -118.995],
  [33.373, -119.119, 33.395, -119.083], [33.323, -118.983, 33.339, -118.963], [33.386, -119.061, 33.409, -119.015],
  [33.398, -119.199, 33.41, -119.168], [32.918, -117.8953, 32.9209, -117.8918], [32.9152, -117.889, 32.9165, -117.8873],
  [32.9023, -117.8871, 32.9029, -117.8865], [32.6723, -117.9914, 32.674, -117.9895], [32.647, -117.976, 32.6672, -117.9744],
  [32.6629, -117.9594, 32.6639, -117.9584], [32.0498, -118.2351, 32.0503, -118.2346], [32.0366, -118.2515, 32.045, -118.2451],
  [32.0144, -118.228, 32.0181, -118.226], [32.0073, -118.2131, 32.0081, -118.2123], [33.4122, -119.1726, 33.4169, -119.1709],
  [33.4105, -119.1637, 33.4152, -119.1518], [33.404, -119.14, 33.4047, -119.1389], [33.3944, -119.1195, 33.3958, -119.1069],
  [33.3869, -118.989, 33.3881, -118.987], [33.385, -119.145, 33.3857, -119.1439], [33.3794, -119.1202, 33.3806, -119.119],
  [33.3468, -118.995, 33.3471, -118.9948], [33.3406, -118.9913, 33.3449, -118.9846], [33.3366, -118.9837, 33.3403, -118.9756]];   // no depth of NOAA's: the app's own tiles hold ship sonar there
const inAny = (boxes, la, lo) => boxes.some(b => la >= b[0] && la <= b[2] && lo >= b[1] && lo <= b[3]);
const highWater = (la, lo) => inAny(HIGH_IN, la, lo) && !inAny(HIGH_NOT, la, lo);
// The places no screen gives a depth for now, a list that changes in place: UNSURE, and each of NOAA_WRONG until the list of the app's own tiles is in,
// and again while a tile there had to come from NOAA (no signal, a missing file, an older phone) or from an old saved copy. 'sfc-doubt' says it changed.
const DOUBT = [], noSonar = new Map();   // noSonar: tiles that should hold ship sonar and don't, and when that was
const within = (a, b, e = .0002) => a[0] >= b[0] - e && a[1] >= b[1] - e && a[2] <= b[2] + e && a[3] <= b[3] + e;
function doubtNow() {
  const back = NOAA_WRONG.filter(b => !SONAR || [...noSonar.keys()].some(k => { const [z, x, y] = k.split('/').map(Number), n = 2 ** z, lat = v => Math.atan(Math.sinh(Math.PI * (1 - 2 * v / n))) * 180 / Math.PI;
    return lat(y + 1) < b[2] && lat(y) > b[0] && x / n * 360 - 180 < b[3] && (x + 1) / n * 360 - 180 > b[1]; }));
  const now = [...UNSURE.filter(b => !back.some(w => within(b, w))), ...back]; if (now.length === DOUBT.length && now.every((b, i) => b === DOUBT[i])) return;
  DOUBT.splice(0, DOUBT.length, ...now); if (typeof window !== 'undefined' && window.dispatchEvent) window.dispatchEvent(new Event('sfc-doubt'));
}
const doubt = (la, lo) => inAny(DOUBT, la, lo);
const NOAA_DOUBT = [...UNSURE, ...NOAA_WRONG], noaaDoubt = (la, lo) => inAny(NOAA_DOUBT, la, lo);   // for a depth that was read from NOAA's survey itself, not from these tiles
// Where the app's own close-ups hold NOAA's depths, because the USGS model is wrong there (The 43, just west of it, and west of Farnsworth).
const NOAA_ONLY = [[32.65, -117.981, 32.659, -117.958], [32.653, -117.994, 32.6595, -117.981], [33.328, -118.564, 33.344, -118.544]];
const noaaOnly = (la, lo) => inAny(NOAA_ONLY, la, lo);
const toLow = q => (q < 0 ? Math.min(-1, q + HIGH_Q) : q);   // quarter-meters, up from the sea: water stays water (never under 1 ft), land stays put
const lowWaterFt = (ft, la, lo) => (ft > 0 && highWater(la, lo) ? Math.max(FT / SCALE, ft - HIGH_Q * FT / SCALE) : ft);   // the same, for a depth in feet
function lowWater(g, z, x, y) {   // a whole NOAA tile, in place
  const n = N * 2 ** z, lon = i => (x * N + i - PAD + .5) / n * 360 - 180, lat = j => Math.atan(Math.sinh(Math.PI * (1 - 2 * (y * N + j - PAD + .5) / n))) * 180 / Math.PI;
  const boxes = HIGH_IN.concat(HIGH_NOT), IN = (1 << HIGH_IN.length) - 1, row = [], col = []; let any = 0, all = 0;   // one bit a box: which hold this row, and this column
  for (let k = 0; k < M; k++) { const la = lat(k), lo = lon(k); let r = 0, c = 0; boxes.forEach((b, i) => { if (la >= b[0] && la <= b[2]) r |= 1 << i; if (lo >= b[1] && lo <= b[3]) c |= 1 << i; }); row.push(r); col.push(c); any |= r; all |= c; }
  if (!(any & all & IN)) return g;   // nowhere near
  for (let j = 0, k = 0; j < M; j++) for (let i = 0; i < M; i++, k++) { const v = g[k], in_ = row[j] & col[i]; if (v < 0 && v !== NODATA && in_ & IN && in_ <= IN) g[k] = toLow(v); }
  return g;
}

// A close-up saved before its square was built again never reads too deep: the whole high-water shift (up to 5 ft too shallow where USGS's own
// depths were used), and nothing at all in and just around the places its USGS model was wrong.
function fromBefore(g, z, x, y, high) {   // high: from before Dec 24, 2026, so still counted from high water
  const n = N * 2 ** z, px = o => (o + 180) / 360 * n - x * N + PAD - .5, py = a => (1 - Math.asinh(Math.tan(a * Math.PI / 180)) / Math.PI) / 2 * n - y * N + PAD - .5, m = .0015;   // about 160 m
  for (const [s, w, t, e] of NOAA_ONLY) for (let j = Math.max(0, Math.floor(py(t + m))); j <= Math.min(M - 1, py(s - m)); j++) for (let i = Math.max(0, Math.floor(px(w - m))); i <= Math.min(M - 1, px(e + m)); i++) g[j * M + i] = NODATA;
  return high ? lowWater(g, z, x, y) : g;
}

// ---------- TIFF LZW (MSB-first codes, 9–12 bits, "early change") ----------
function lzw(src, outLen) {
  const out = new Uint8Array(outLen), start = new Int32Array(4096), len = new Int32Array(4096);
  const nbits = src.length * 8;
  let bit = 0, width = 9, next = 258, pos = 0, prevPos = -1, prevLen = 0;
  while (true) {
    if (bit + width > nbits) break;
    // read `width` bits, most significant first
    let code = 0, need = width;
    while (need > 0) {
      const off = bit & 7, take = Math.min(8 - off, need);
      code = (code << take) | ((src[bit >> 3] >> (8 - off - take)) & ((1 << take) - 1));
      need -= take; bit += take;
    }
    if (code === 257) break;                                   // end of information
    if (code === 256) { width = 9; next = 258; prevPos = -1; continue; }   // clear table
    let s = pos, l;
    if (code < 256) { if (pos >= outLen) break; out[pos] = code; l = 1; }
    else if (code < next) {
      l = len[code]; if (pos + l > outLen) l = outLen - pos;
      out.copyWithin(pos, start[code], start[code] + l);
    } else {                                                   // code being defined right now: previous string + its first byte
      if (prevPos < 0) break;
      l = prevLen + 1; if (pos + l > outLen) break;
      out.copyWithin(pos, prevPos, prevPos + prevLen); out[pos + prevLen] = out[prevPos];
    }
    if (prevPos >= 0 && next < 4096) { start[next] = prevPos; len[next] = prevLen + 1; next++; }
    prevPos = s; prevLen = l; pos += l;
    if (next + 1 >= (1 << width) && width < 12) width++;
    if (pos >= outLen) break;
  }
  return out;
}

// ---------- minimal TIFF reader: one band, 16-bit signed, tiled or stripped, LZW or uncompressed ----------
function readTiff(buf) {
  const dv = new DataView(buf), le = dv.getUint16(0) === 0x4949;
  const u16 = o => dv.getUint16(o, le), u32 = o => dv.getUint32(o, le);
  if (u16(2) !== 42) throw new Error('not a TIFF');
  const ifd = u32(4), n = u16(ifd), tags = {};
  for (let i = 0; i < n; i++) {
    const e = ifd + 2 + i * 12, tag = u16(e), type = u16(e + 2), cnt = u32(e + 4);
    const size = type === 3 ? 2 : type === 4 ? 4 : type === 16 ? 8 : 1;
    const at = cnt * size <= 4 ? e + 8 : u32(e + 8), vals = [];
    if (type === 3 || type === 4) for (let k = 0; k < cnt; k++) vals.push(type === 3 ? u16(at + 2 * k) : u32(at + 4 * k));
    tags[tag] = vals;
  }
  const W = tags[256][0], H = tags[257][0], bits = (tags[258] || [16])[0], comp = (tags[259] || [1])[0], pred = (tags[317] || [1])[0];
  if (bits !== 16) throw new Error('expected 16-bit samples');
  if (comp !== 1 && comp !== 5) throw new Error('unsupported TIFF compression ' + comp);
  const tiled = !!tags[322], TW = tiled ? tags[322][0] : W, TL = tiled ? tags[323][0] : (tags[278] || [H])[0];
  const offs = tiled ? tags[324] : tags[273], cnts = tiled ? tags[325] : tags[279];
  const across = Math.ceil(W / TW), out = new Int16Array(W * H);
  for (let t = 0; t < offs.length; t++) {
    const raw = new Uint8Array(buf, offs[t], cnts[t]);
    const rowsHere = tiled ? TL : Math.min(TL, H - t * TL), bytes = TW * rowsHere * 2;
    const b = comp === 5 ? lzw(raw, bytes) : raw;
    const bdv = new DataView(b.buffer, b.byteOffset, b.byteLength);
    const ox = tiled ? (t % across) * TW : 0, oy = tiled ? Math.floor(t / across) * TL : t * TL;
    for (let y = 0; y < rowsHere; y++) {
      const gy = oy + y; if (gy >= H) break;
      let acc = 0;
      for (let x = 0; x < TW; x++) {
        const o = (y * TW + x) * 2; if (o + 1 >= b.length) break;
        let v = bdv.getInt16(o, le);
        if (pred === 2) { acc = (acc + v) << 16 >> 16; v = acc; }
        const gx = ox + x; if (gx < W) out[gy * W + gx] = v;
      }
    }
  }
  return { w: W, h: H, data: out };
}

// ---------- the app's own tiles (USGS + NOAA blend): "SFD1", then a zlib stream of 16-bit differences ----------
// Each sample minus the one to its left; a row's first sample minus the first of the row above; 16-bit wrap-around.
let U14 = null, U15 = null, SONAR = null, SV = 0, BANKS = [], WHERE = [], whereIn = [], REV = new Map(), gen = 0; const SRC = new Set();   // tiles built (zoom 14 and 15, "x/y"); grids in the cache that came from them
function setUsgs(ix) {
  if (!ix || !Array.isArray(ix.tiles) || typeof DecompressionStream === 'undefined') return false;   // older phones: NOAA's tiles
  const a = new Set(), b = new Set(), rev = new Map();
  for (const [x, y, kids, has14, v] of ix.tiles) { if (v) rev.set(x + '/' + y, v); if (has14) a.add(x + '/' + y); for (let k = 0; k < 4; k++) if (kids >> k & 1) b.add((2 * x + (k & 1)) + '/' + (2 * y + (k >> 1))); }
  U14 = a; U15 = b; REV = rev; gen++;
  const so = ix.sonar; SONAR = so && so.tiles && so.tiles[14] ? new Set(Object.entries(so.tiles).flatMap(([z, l]) => l.map(([x, y]) => `${z}/${x}/${y}`))) : null; SV = SONAR && so.v || 0; BANKS = SONAR && so.banks || []; whereIn = SONAR && so.where || []; WHERE = [];
  for (const k of [...cache.keys()]) { const [z, x, y] = k.split('/').map(Number); if (usgsOf(z, x, y)) cache.delete(k); }   // NOAA copies loaded before the list came
  for (const k of [...pending.keys()]) { const [z, x, y] = k.split('/').map(Number); if (usgsOf(z, x, y)) pending.delete(k); }   // and ones still on the way (v0.9.8: on a slow
  doubtNow(); return true;                                                                         // connection they used to land after the list and stick)
}
const sonarOf = (z, x, y) => { const d = Math.max(0, z - 14), k = `${z - d}/${x >> d}/${y >> d}`; return SONAR && SONAR.has(k) ? k : null; };   // the tile with ship sonar that this one is, or lies in
// the app tile that holds this map tile's grid: [z, x, y], or null where NOAA's is used
function usgsOf(z, x, y) {
  if (!U15) return null;
  if (z === 16 && U15.has((x >> 1) + '/' + (y >> 1))) return [15, x >> 1, y >> 1];
  if (z === 15 && U15.has(x + '/' + y) || z === 14 && U14.has(x + '/' + y)) return [z, x, y];
  const s = sonarOf(z, x, y); return s && s.split('/').map(Number);
}
// Absolute, like NOAA's: the offline caches compare full addresses. A square built again (the list's fifth number) has a new address, so
// a phone that keeps the old one asks for the new; v: an earlier one, 0 the first, which is what an older offline save holds.
const revOf = (z, x, y) => (z >= 14 && REV.get((x >> z - 14) + '/' + (y >> z - 14))) || (sonarOf(z, x, y) ? SV : 0);
const usgsUrl = (z, x, y, v = revOf(z, x, y)) => new URL(`tiles/usgs/${z}/${x}/${y}.bin${v ? '?v=' + v : ''}`, document.baseURI).href;
async function readSfd(buf) {
  const b = new Uint8Array(buf);
  if (b.length < 8 || b[0] !== 83 || b[1] !== 70 || b[2] !== 68 || b[3] !== 49) throw new Error('not a depth tile');
  const raw = new Uint8Array(await new Response(new Blob([b.subarray(4)]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer());
  if (raw.length !== M * M * 2) throw new Error('unexpected size');
  const dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength), out = new Int16Array(M * M);
  let first = 0;
  for (let j = 0; j < M; j++) {
    first = (first + dv.getInt16(j * M * 2, true)) << 16 >> 16; let acc = first; out[j * M] = acc;
    for (let i = 1; i < M; i++) { acc = (acc + dv.getInt16((j * M + i) * 2, true)) << 16 >> 16; out[j * M + i] = acc; }
  }
  return out;
}
// a zoom-16 grid from the quarter (qx, qy) of its zoom-15 parent, bilinear; next to missing data, the nearest sample
function upsample(p, qx, qy) {
  const out = new Int16Array(M * M);
  for (let j = 0; j < M; j++) {
    const fy = qy * 128 + (j - PAD + .5) / 2 + PAD - .5, j0 = Math.max(0, Math.min(M - 2, Math.floor(fy))), ty = Math.min(1, Math.max(0, fy - j0));
    for (let i = 0; i < M; i++) {
      const fx = qx * 128 + (i - PAD + .5) / 2 + PAD - .5, i0 = Math.max(0, Math.min(M - 2, Math.floor(fx))), tx = Math.min(1, Math.max(0, fx - i0));
      const k = j0 * M + i0, a = p[k], b = p[k + 1], c = p[k + M], d = p[k + M + 1];
      out[j * M + i] = a === NODATA || b === NODATA || c === NODATA || d === NODATA ? (ty < .5 ? (tx < .5 ? a : b) : (tx < .5 ? c : d))
        : Math.round((a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + d * tx) * ty);
    }
  }
  return out;
}
let usgsErrs = 0;

// ---------- tiles ----------
function tileUrl(z, x, y) { const u = usgsOf(z, x, y); return u ? usgsUrl(u[0], u[1], u[2]) : noaaUrl(z, x, y); }
function noaaUrl(z, x, y, tiff = false) {   // LERC (smaller); the TIFF for older saved maps and if LERC ever fails
  const W = 2 * Math.PI * 6378137, ts = W / 2 ** z, px = ts / N;
  const xmin = -W / 2 + x * ts - PAD * px, ymax = W / 2 - y * ts + PAD * px;
  return `${BASE}?bbox=${xmin.toFixed(2)},${(ymax - ts - 2 * PAD * px).toFixed(2)},${(xmin + ts + 2 * PAD * px).toFixed(2)},${ymax.toFixed(2)}`
    + `&bboxSR=3857&imageSR=3857&size=${M},${M}&${tiff ? 'format=tiff&pixelType=S16&compression=LZ77' : 'format=lerc&pixelType=S16&compressionTolerance=0.5&lercVersion=2'}&interpolation=RSP_BilinearInterpolation`
    + `&noData=${NODATA}&renderingRule=${RR}&f=image`;
}
// ---------- LERC (v0.10.0) ----------
// NOAA's server also sends the grid as LERC 2 (Esri's Limited Error Raster Compression; with a 0.5 tolerance on whole numbers
// it's lossless): about 40% smaller than its LZW TIFF, which has no predictor. Checked against the TIFF on 32 tiles from zoom
// 9 to 16 (harbors, land, the border): every value the same, every kind of block used. Masked pixels (no data) -> NODATA.
function readLerc(buf) {
  const u8 = new Uint8Array(buf), dv = new DataView(buf);
  if (String.fromCharCode(...u8.subarray(0, 6)) !== 'Lerc2 ') throw new Error('not LERC');
  let p = 6; const ver = dv.getInt32(p, true); p += 4;
  if (ver < 2 || ver > 3) throw new Error('LERC version ' + ver);
  let check = 0; if (ver >= 3) { check = dv.getUint32(p, true); p += 4; }
  const H = dv.getUint32(p, true), W = dv.getUint32(p + 4, true); p += 8;
  const nValid = dv.getUint32(p, true), mb = dv.getInt32(p + 4, true), blobSize = dv.getInt32(p + 8, true), type = dv.getInt32(p + 12, true);
  const maxZErr = dv.getFloat64(p + 16, true), zMin = dv.getFloat64(p + 24, true), zMax = dv.getFloat64(p + 32, true); p += 40;
  if (type !== 2) throw new Error('LERC type ' + type);   // 2: 16-bit signed
  if (blobSize > u8.length) throw new Error('LERC cut short');
  if (ver >= 3) {   // Fletcher-32 over everything after the checksum
    let s1 = 0xffff, s2 = 0xffff, i = 14; const end = blobSize; let words = (end - 14) >> 1;
    while (words) { let t = words >= 359 ? 359 : words; words -= t; do { s1 += u8[i++] << 8; s2 += s1 += u8[i++]; } while (--t); s1 = (s1 & 0xffff) + (s1 >>> 16); s2 = (s2 & 0xffff) + (s2 >>> 16); }
    if ((end - 14) & 1) s2 += s1 += u8[i] << 8;
    s1 = (s1 & 0xffff) + (s1 >>> 16); s2 = (s2 & 0xffff) + (s2 >>> 16);
    if (((s2 << 16 | s1) >>> 0) !== check) throw new Error('LERC checksum');
  }
  const n = W * H, out = new Int16Array(n);
  // the mask: run-length coded bits, 1 = has data
  const mBytes = dv.getUint32(p, true); p += 4; let mask = null;
  if (nValid === 0) mask = new Uint8Array(n);
  else if (mBytes > 0) {
    const bits = new Uint8Array(Math.ceil(n / 8)); let ip = p, op = 0, cnt = dv.getInt16(ip, true); ip += 2;
    for (;;) {
      if (cnt === -32768) break;
      if (cnt > 0) { while (cnt--) bits[op++] = u8[ip++]; } else { const v = u8[ip++]; cnt = -cnt; while (cnt--) bits[op++] = v; }
      cnt = dv.getInt16(ip, true); ip += 2;
    }
    if (op < bits.length) throw new Error('LERC mask');
    mask = new Uint8Array(n); for (let k = 0; k < n; k++) mask[k] = (bits[k >> 3] << (k & 7)) & 128 ? 1 : 0;
    p += mBytes;
  }
  if (nValid === 0) { out.fill(NODATA); return { w: W, h: H, data: out }; }
  if (zMin === zMax) { for (let k = 0; k < n; k++) out[k] = !mask || mask[k] ? zMin : NODATA; return { w: W, h: H, data: out }; }
  const sweep = u8[p++];
  if (sweep) {   // every valid value, raw
    for (let k = 0; k < n; k++) { if (!mask || mask[k]) { out[k] = dv.getInt16(p, true); p += 2; } else out[k] = NODATA; }
    return { w: W, h: H, data: out };
  }
  const scale = 2 * maxZErr, nbx = Math.ceil(W / mb), nby = Math.ceil(H / mb), lastH = H % mb || mb, lastW = W % mb || mb;
  const buf2 = new Float64Array(mb * mb);
  const unstuff = (nBits, count, off, dst, lut) => {   // LSB-first bit stuffing (LERC2 v3); lut: index into a value table
    const nWords = Math.ceil(count * nBits / 32), w32 = new Uint32Array(nWords), nB = Math.ceil(count * nBits / 8);
    new Uint8Array(w32.buffer).set(u8.subarray(p, p + nB)); p += nB;
    const msk = nBits >= 32 ? 0xffffffff : (1 << nBits) - 1, nmax = lut ? 0 : Math.ceil((zMax - off) / scale);
    let i = 0, bitPos = 0, word = 0;
    for (let o = 0; o < count; o++) {
      let v;
      if (bitPos === 0) { word = w32[i++]; bitPos = 32; }
      if (bitPos >= nBits) { v = (word >>> (32 - bitPos)) & msk; bitPos -= nBits; }
      else { const miss = nBits - bitPos; v = (word >>> (32 - bitPos)) & msk; word = w32[i++]; bitPos = 32 - miss; v |= (word & ((1 << miss) - 1)) << (nBits - miss); }
      dst[o] = lut ? lut[v] : v < nmax ? off + v * scale : zMax;
    }
  };
  const offType = b67 => 2 - b67;   // 16-bit signed: the offset is stored as int16 (b67 0), int8 (1) or uint8 (2)
  for (let by = 0; by < nby; by++) {
    const bh = by < nby - 1 ? mb : lastH;
    for (let bx = 0; bx < nbx; bx++) {
      const bw = bx < nbx - 1 ? mb : lastW, o0 = by * W * mb + bx * mb, stride = W - bw;
      const hb = u8[p++], b67 = hb >> 6, test = (hb >> 2) & 15, enc = hb & 3;
      if (test !== (((bx * mb) >> 3) & 15)) throw new Error('LERC block');
      let k = o0;
      if (enc === 2) { for (let r = 0; r < bh; r++, k += stride) for (let c = 0; c < bw; c++, k++) out[k] = !mask || mask[k] ? 0 : NODATA; continue; }   // all zero
      if (enc === 0) {   // raw
        for (let r = 0; r < bh; r++, k += stride) for (let c = 0; c < bw; c++, k++) { if (!mask || mask[k]) { out[k] = dv.getInt16(p, true); p += 2; } else out[k] = NODATA; }
        continue;
      }
      const ot = offType(b67); let off;
      if (ot === 2) { off = dv.getInt16(p, true); p += 2; } else if (ot === 1) { off = u8[p]; p += 1; } else if (ot === 0) { off = dv.getInt8(p); p += 1; } else throw new Error('LERC offset');
      if (enc === 3) { for (let r = 0; r < bh; r++, k += stride) for (let c = 0; c < bw; c++, k++) out[k] = !mask || mask[k] ? off : NODATA; continue; }   // all the same
      // enc 1: bit-stuffed differences from the offset (maybe through a table of values)
      const h2 = u8[p++], cb = h2 >> 6, nCount = cb === 0 ? 4 : 3 - cb, useLut = (h2 & 32) !== 0, nBits = h2 & 31;
      let count; if (nCount === 1) { count = u8[p]; p += 1; } else if (nCount === 2) { count = dv.getUint16(p, true); p += 2; } else if (nCount === 4) { count = dv.getUint32(p, true); p += 4; } else throw new Error('LERC count');
      if (useLut) {
        const lutN = u8[p++] - 1, lut = new Float64Array(lutN + 1); lut[0] = off;
        const tmp = new Float64Array(lutN); unstuff(nBits, lutN, off, tmp, null); lut.set(tmp, 1);
        let bpp = 0; while ((lutN) >>> bpp) bpp++;
        unstuff(bpp, count, off, buf2, lut);
      } else if (nBits > 0) unstuff(nBits, count, off, buf2, null);
      else buf2.fill(off, 0, count);
      let q = 0;
      for (let r = 0; r < bh; r++, k += stride) for (let c = 0; c < bw; c++, k++) out[k] = !mask || mask[k] ? buf2[q++] : NODATA;
    }
  }
  return { w: W, h: H, data: out };
}

const cache = new Map(), pending = new Map(), MAXC = 90, OLD = new Set();   // OLD: close-ups from before their square was built again
let lercErrs = 0;
function noaa(z, x, y) {
  const grid = (url, read) => fetch(url).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.arrayBuffer(); })
    .then(buf => { const t = read(buf); if (t.w !== M || t.h !== M) throw new Error('unexpected size'); return t.data; });
  // offline, a map saved before v0.10.0 has the TIFF: that's what the fallback finds there
  return grid(noaaUrl(z, x, y), readLerc).catch(e => { if (lercErrs++ < 3) console.warn('depth tile ' + z + '/' + x + '/' + y + ' (LERC): ' + e.message + ', trying the TIFF'); return grid(noaaUrl(z, x, y, true), readTiff); })
    .then(g => lowWater(g, z, x, y));
}
const own = url => fetch(url).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.arrayBuffer(); }).then(readSfd);
// A square built again, asked for under its new address. A phone that kept the old copy shows that one when the new one fails, or after 3 seconds
// (a weak signal can hang for minutes), and swaps the new one in when it comes: it asks again every 30 seconds and when the signal is back.
const asked = new Map();   // new copies on the way, by address: [the answer to come, when it was asked for]
function ask(url, old = 25000) {   // one request at a time, unless the last has hung that long (ms)
  const a = asked.get(url); if (a && Date.now() - a[1] < old) return a[0];
  const p = own(url).finally(() => { if ((asked.get(url) || [])[0] === p) asked.delete(url); }); asked.set(url, [p, Date.now()]); return p;
}
const kept = url => typeof caches === 'undefined' ? Promise.reject(new Error('no saved tiles')) : caches.match(url).then(r => { if (!r) throw new Error('not saved'); return r.arrayBuffer(); }).then(readSfd);   // only what the phone has
// A private Trip Plan preview must not trigger any download, even on a cache miss.
async function savedGrid(z, x, y) {
  const known = peek(z,x,y);
  if (known && !isOld(z,x,y)) return known;
  if (typeof caches === 'undefined') return null;
  const u = usgsOf(z,x,y);
  if (u && u[0] === z) {
    try { return await kept(usgsUrl(...u)); } catch { /* try the saved NOAA chart */ }
  }
  for (const tiff of [false,true]) {
    try {
      const r = await caches.match(noaaUrl(z,x,y,tiff));
      if (!r?.ok) continue;
      const tile = (tiff ? readTiff : readLerc)(await r.arrayBuffer());
      if (tile.w === M && tile.h === M) return lowWater(tile.data,z,x,y);
    } catch { /* missing or damaged */ }
  }
  return null;
}
function ownTile(z, x, y) {
  const url = usgsUrl(z, x, y), rev = revOf(z, x, y); if (!rev) return own(url).then(g => ({ g }));
  const fresh = ask(url), last = v => kept(usgsUrl(z, x, y, v)).then(g => ({ g: fromBefore(g, z, x, y, !v), fresh }), e => { if (v) return last(v - 1); throw e; }), older = () => last(rev - 1);   // the newest one it has
  return new Promise((ok, no) => {
    const t = setTimeout(() => older().then(ok, () => {}), 3000);
    fresh.then(g => { clearTimeout(t); ok({ g }); }, e => { clearTimeout(t); older().then(ok, () => no(e)); });
  });
}
function swap(z, x, y, g) {   // the new copy is here: in place of the old one, and of the closer pieces cut from it
  let n = 0;
  const put = (z1, x1, y1, g1) => { const k = z1 + '/' + x1 + '/' + y1; if (OLD.has(k)) { cache.set(k, g1); OLD.delete(k); noSonar.delete(k); n++; }
    if (z1 < 16) for (const [i, j] of [[0, 0], [1, 0], [0, 1], [1, 1]]) { const x2 = 2 * x1 + i, y2 = 2 * y1 + j, u = usgsOf(z1 + 1, x2, y2); if (u && u[0] === z && [...OLD].some(o => { const [a, b, c] = o.split('/').map(Number); return a > z1 && b >> a - z1 - 1 === x2 && c >> a - z1 - 1 === y2; })) put(z1 + 1, x2, y2, upsample(g1, i, j)); } };
  put(z, x, y, g); doubtNow();
  if (n) window.dispatchEvent(new Event('sfc-depth-new'));
}
const oldOnes = () => { const want = new Map(); for (const k of OLD) { const u = usgsOf(...k.split('/').map(Number)); if (u) want.set(u.join('/'), u); else OLD.delete(k); } return [...want.values()].reverse(); };   // the newest first
let turn = 0;
function renew(old) {   // one of them first, and the others only once it has come: a dead signal costs one request each time (the next one in line, so one bad file never holds up the rest)
  if (!OLD.size) { clearInterval(renewT); renewT = 0; return Promise.resolve(true); }
  if (navigator.onLine === false) return Promise.resolve(false);
  const one = u => ask(usgsUrl(...u), old).then(g => swap(...u, g)), list = oldOnes(); if (!list.length) return Promise.resolve(true);
  return one(list[turn % list.length]).then(() => { for (const u of oldOnes()) one(u).catch(() => {}); return true; }, () => { turn++; return false; });
}
let renewT = 0; if (typeof window !== 'undefined') window.addEventListener('online', () => renew(0).then(ok => { if (ok) sonarAgain(); }));
let turnS = 0;
function sonarAgain() {   // the ship sonar that wasn't there: one first (the next in line each time, so one bad file never holds up the rest), and the others once it has come
  const list = [...noSonar.keys()].filter(k => !OLD.has(k)), again = k => { noSonar.set(k, 0); return get(...k.split('/').map(Number)); }; if (!list.length) return;
  const one = list[turnS++ % list.length];
  again(one).then(() => { if (!noSonar.has(one)) Promise.all(list.filter(k => k !== one).map(k => again(k).catch(() => {}))).then(() => window.dispatchEvent(new Event('sfc-depth-new'))); }, () => {});
}
function get(z, x, y) {
  const k = z + '/' + x + '/' + y;
  if (cache.has(k)) { const v = cache.get(k); cache.delete(k); if (OLD.has(k) || !noSonar.has(k) || Date.now() - noSonar.get(k) < 60000 || (typeof navigator !== 'undefined' && navigator.onLine === false)) { cache.set(k, v); return Promise.resolve(v); } }   // NOAA's in place of our ship sonar: after a minute, asked for again
  if (pending.has(k)) return pending.get(k);
  const u = usgsOf(z, x, y), g0 = gen;
  let from = !!u, old = false;
  const mine = !u ? null : u[0] < z ? get(z - 1, x >> 1, y >> 1).then(g => { const up = (z - 1) + '/' + (x >> 1) + '/' + (y >> 1); if (!SRC.has(up)) throw new Error('parent from NOAA'); old = OLD.has(up); return upsample(g, x & 1, y & 1); })
    : ownTile(...u).then(r => { if (r.fresh) { old = true; r.fresh.then(g => p.then(() => swap(...u, g)), () => {}); } return r.g; });
  const p = (mine ? mine.catch(e => { from = false; if (usgsErrs++ < 3) console.warn('depth tile ' + k + ': ' + e.message + ', using NOAA'); return noaa(z, x, y); }) : noaa(z, x, y))
    .then(g => { if (!from && gen !== g0 && usgsOf(z, x, y)) { if (pending.get(k) === p) pending.delete(k); return get(z, x, y); }   // NOAA's, on the way since before the list came: ours instead, or a tap would show NOAA's number as our tile's
      // An empty raster is a valid encoding, but cannot fill the map. Let later views try again.
      if (!old && !g.some(v => v !== NODATA)) throw new Error('empty depth tile');
      cache.set(k, g); if (from) SRC.add(k); else SRC.delete(k); if (sonarOf(z, x, y) && (!from || old)) noSonar.set(k, Date.now()); else noSonar.delete(k); if (from && old) { OLD.add(k); if (!renewT) renewT = setInterval(() => renew(), 30000); } else OLD.delete(k);
      while (cache.size > MAXC) { const o = cache.keys().next().value; cache.delete(o); SRC.delete(o); OLD.delete(o); noSonar.delete(o); }
      doubtNow();
      window.dispatchEvent(new Event('sfc-depth-in')); return g; })
    .catch(e => { if (!cache.has(k) && noSonar.delete(k)) doubtNow(); throw e; })
    .finally(() => { if (pending.get(k) === p) pending.delete(k); });
  pending.set(k, p); return p;
}
const usgsHere = (z, x, y) => z >= 14 && isUsgs(z, x, y) && U14.has((x >> z - 14) + '/' + (y >> z - 14));   // ... and holds the USGS survey (our other tiles are NOAA's depths, with ship sonar at the banks)
// Only the app's own tile, never NOAA's in its place: for where the boat is (NOAA is asked about that with a wide tile only)
function ownOnly(z, x, y) {
  const k = z + '/' + x + '/' + y, u = z > 15 ? null : usgsOf(z, x, y); if (cache.has(k) && SRC.has(k)) return Promise.resolve(cache.get(k)); if (!u) return Promise.reject(new Error('not one of ours'));
  return ownTile(...u).then(r => { if (!r.fresh && !r.g.some(v => v !== NODATA)) throw new Error('empty depth tile'); if (SRC.has(k)) return cache.get(k); cache.set(k, r.g); SRC.add(k); if (r.fresh && sonarOf(z, x, y)) noSonar.set(k, Date.now()); else noSonar.delete(k); if (r.fresh) { OLD.add(k); if (!renewT) renewT = setInterval(() => renew(), 30000); r.fresh.then(g => swap(...u, g), () => {}); } else OLD.delete(k); doubtNow(); return r.g; });
}
const isUsgs = (z, x, y) => SRC.has(z + '/' + x + '/' + y);   // this cached grid came from the app's own tiles
// What the depth of this grid rests on here, at a bank with ship sonar: { bank: [name, south, west, north, east, first year, last year], real: the sonar itself, or
// else depths between the sonar and NOAA's }; null: NOAA's alone, or no sonar tile. (usgs.json, sonar.where: squares of about 130 m, pipeline/ship_sonar.py coverage)
function sonarAt(z, x, y, la, lo) {
  return isUsgs(z, x, y) && sonarOf(z, x, y) ? sonarHere(la, lo) : null;
}
const isSonar = (z, x, y) => isUsgs(z, x, y) && !isOld(z, x, y) && !!sonarOf(z, x, y);   // this cached grid is one of our tiles with ship sonar, and really came in
const sonarTile = (z, x, y) => !!sonarOf(z, x, y);   // one of our tiles made with ship sonar belongs here
function sonarHere(la, lo) {
  const i = BANKS.findIndex(b => la >= b[1] && la <= b[3] && lo >= b[2] && lo <= b[4]); if (i < 0) return null;
  const W = sonarWhere(i), n = N * 1024, c = Math.floor((lo + 180) / 360 * n), r = Math.floor((1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * n), k = W && c >= W.c && r >= W.r && c < W.c + W.cols && r < W.r + W.rows ? W.of[(r - W.r) * W.cols + c - W.c] : 'b';
  return k === 'n' ? null : { bank: BANKS[i], real: k === 's' };
}
// The close survey at a point, before its tile is loaded: 'sonar' (a ship's, at our banks), 'usgs' (their 1 m model), or null: NOAA's mosaic, or depths between it and the sonar.
function surveyAt(la, lo) {
  const w = 2 ** 15, x = Math.floor((lo + 180) / 360 * w), y = Math.floor((1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * w); if (!sonarOf(15, x, y)) return U15 && U15.has(x + '/' + y) && !noaaOnly(la, lo) ? 'usgs' : null;
  const s = sonarHere(la, lo); return s && s.real ? 'sonar' : null;
}
function sonarWhere(i) {   // read once, when first asked for
  if (WHERE[i] === undefined) { const w = whereIn[i]; WHERE[i] = w ? { c: w[0], r: w[1], cols: w[2], rows: w[3], of: w[4].replace(/([0-9a-z]+)\.([sbn])/g, (_, n, k) => k.repeat(parseInt(n, 36))) } : null; }
  return WHERE[i];
}
const isOld = (z, x, y) => OLD.has(z + '/' + x + '/' + y);   // ... from before that square was built again
const peek = (z, x, y) => cache.get(z + '/' + x + '/' + y) || null;

// depth in feet (positive down; negative = land) at fractional pixel (px, py) inside tile, 0..256
function sample(g, px, py) {
  const gx = px + PAD - .5, gy = py + PAD - .5, i = Math.max(0, Math.min(M - 2, Math.floor(gx))), j = Math.max(0, Math.min(M - 2, Math.floor(gy)));
  const fx = Math.min(1, Math.max(0, gx - i)), fy = Math.min(1, Math.max(0, gy - j)), k = j * M + i;
  const a = g[k], b = g[k + 1], c = g[k + M], d = g[k + M + 1];
  if (a === NODATA || b === NODATA || c === NODATA || d === NODATA) return null;
  const v = (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy;
  return -v / SCALE * FT;
}

// ---------- contours (marching squares on the 258×258 grid) ----------
// Segment ends sit on grid edges, numbered: horizontal edge (i,j)→(i+1,j) = 2·(j·M+i); vertical edge (i,j)→(i,j+1) = 2·(j·M+i)+1.
// Neighboring cells share edge numbers, so segments chain into polylines by integer lookups.
const EDGES = 2 * M * M, slot1 = new Int32Array(EDGES), slot2 = new Int32Array(EDGES);
// Returns [{ft, lines: [[[x, y], …], …]}] in tile pixel units (0..256), for each level in feet (positive down).
function contours(g, levelsFt) {
  const out = [], e1 = [], e2 = [];
  let lo = Infinity, hi = -Infinity;
  for (let k = 0; k < g.length; k++) { const v = g[k]; if (v !== NODATA) { if (v < lo) lo = v; if (v > hi) hi = v; } }
  for (const L of levelsFt) {
    const thr = -L / FT * SCALE; e1.length = 0; e2.length = 0;
    if (thr < lo || thr >= hi) continue;                       // level not in this tile
    for (let j = 0; j < M - 1; j++) for (let i = 0; i < M - 1; i++) {
      const k = j * M + i, a = g[k], b = g[k + 1], c = g[k + M + 1], d = g[k + M];   // corners: tl, tr, br, bl
      const idx = (a > thr ? 8 : 0) | (b > thr ? 4 : 0) | (c > thr ? 2 : 0) | (d > thr ? 1 : 0);
      if (idx === 0 || idx === 15) continue;
      if (a === NODATA || b === NODATA || c === NODATA || d === NODATA) continue;
      const T = 2 * k, B = 2 * (k + M), Lf = 2 * k + 1, R = 2 * (k + 1) + 1;
      switch (idx) {
        case 1: case 14: e1.push(Lf); e2.push(B); break;
        case 2: case 13: e1.push(B); e2.push(R); break;
        case 3: case 12: e1.push(Lf); e2.push(R); break;
        case 4: case 11: e1.push(T); e2.push(R); break;
        case 6: case 9: e1.push(T); e2.push(B); break;
        case 7: case 8: e1.push(Lf); e2.push(T); break;
        case 5: if ((a + b + c + d) / 4 > thr) { e1.push(Lf, B); e2.push(T, R); } else { e1.push(Lf, T); e2.push(B, R); } break;
        case 10: if ((a + b + c + d) / 4 > thr) { e1.push(T, Lf); e2.push(R, B); } else { e1.push(Lf, B); e2.push(T, R); } break;
      }
    }
    if (!e1.length) continue;
    // where an edge's level crossing lies, in tile pixels
    const at = e => { const k = e >> 1, i = k % M, j = (k - i) / M, X = i - PAD + .5, Y = j - PAD + .5, v0 = g[k];
      if (e & 1) { const v1 = g[k + M]; return [X, Y + (thr - v0) / (v1 - v0)]; }
      const v1 = g[k + 1]; return [X + (thr - v0) / (v1 - v0), Y]; };
    const n = e1.length, used = new Uint8Array(n);
    for (let s = 0; s < n; s++) { for (const e of [e1[s], e2[s]]) { if (slot1[e] === 0) slot1[e] = s + 1; else slot2[e] = s + 1; } }
    const other = (e, s) => { const a = slot1[e] - 1, b = slot2[e] - 1; return a === s ? b : a; };
    const lines = [];
    for (let s0 = 0; s0 < n; s0++) {
      if (used[s0]) continue; used[s0] = 1;
      const fwd = [e1[s0], e2[s0]], back = [];
      for (const [arr, startE] of [[fwd, e2[s0]], [back, e1[s0]]]) {   // walk both ways from the first segment
        let e = startE, s = s0;
        while (true) { const t = other(e, s); if (t < 0 || used[t]) break; used[t] = 1; const ne = e1[t] === e ? e2[t] : e1[t]; arr.push(ne); e = ne; s = t; }
      }
      const edges = back.reverse().concat(fwd);
      lines.push(edges.map(at));
    }
    for (let s = 0; s < n; s++) { slot1[e1[s]] = 0; slot1[e2[s]] = 0; slot2[e1[s]] = 0; slot2[e2[s]] = 0; }
    out.push({ ft: L, lines });
  }
  return out;
}

// ---------- bottom roughness ----------
// RMS of the residual from a least-squares plane through each pixel's 3×3 neighbors (s = neighbor spacing in pixels), in feet.
// Rock, reef, boulders and jetties are rough; sand and mud are smooth. Land and missing data read 0.
const R9 = new Float64Array(9);
function roughness(g, s = 1) {
  const out = new Float32Array(N * N);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const ci = x + PAD, cj = y + PAD; let n = 0, bad = false;
    for (let dy = -1; dy <= 1 && !bad; dy++) for (let dx = -1; dx <= 1; dx++) {
      let ii = ci + dx * s, jj = cj + dy * s; ii = ii < 0 ? 0 : ii > M - 1 ? M - 1 : ii; jj = jj < 0 ? 0 : jj > M - 1 ? M - 1 : jj;
      const z = g[jj * M + ii]; if (z === NODATA || z >= 0) { bad = true; break; }
      R9[n++] = z;
    }
    if (bad) continue;
    let m = 0; for (let k = 0; k < 9; k++) m += R9[k]; m /= 9;
    const gx = (R9[2] + R9[5] + R9[8] - R9[0] - R9[3] - R9[6]) / 6, gy = (R9[6] + R9[7] + R9[8] - R9[0] - R9[1] - R9[2]) / 6;
    let ss = 0; for (let k = 0; k < 9; k++) { const r = R9[k] - m - gx * (k % 3 - 1) - gy * ((k / 3 | 0) - 1); ss += r * r; }
    out[y * N + x] = Math.sqrt(ss / 9) / SCALE * FT;
  }
  return out;
}

// ---------- slope: steep edges and drop-offs ----------
// Slope in degrees at each of the 256×256 pixels, from the depth difference across its neighbors (pxM = meters per pixel).
// Land and missing data read 0.
function slope(g, pxM) {
  const out = new Float32Array(N * N), k2 = 2 * pxM * SCALE;
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const c = (y + PAD) * M + x + PAD, l = g[c - 1], r = g[c + 1], u = g[c - M], d = g[c + M];
    if (l === NODATA || r === NODATA || u === NODATA || d === NODATA || g[c] >= 0) continue;
    const gx = (r - l) / k2, gy = (d - u) / k2;
    out[y * N + x] = Math.atan(Math.sqrt(gx * gx + gy * gy)) * 57.29578;
  }
  return out;
}

// ---------- high spots: rock piles, pinnacles, humps and banks ----------
// E: elevation in feet on a W×H mosaic of tiles (negative under water; NaN = land or missing). A high spot is the highest point
// within half a ring radius whose top stands above the median of two rings of points around it (radius R and 0.65 R, in pixels)
// by at least o.minRise(depth), and above nearly all of them (so a ridge or the lip of a slope doesn't count). R is fixed in
// pixels, so zoomed in it finds rock piles and zoomed out humps and banks. Returns the strongest, spaced at least R apart.
function highSpots(E, W, H, o) {
  const R = o.ringPx || 20, r = Math.max(2, Math.round(R / 2)), n = W * H, S = new Float32Array(n).fill(NaN);
  for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {   // light 3×3 smoothing
    const k = y * W + x; if (!(E[k] === E[k])) continue; let s = 0, c = 0;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const v = E[k + dy * W + dx]; if (v === v) { s += v; c++; } }
    if (c >= 7) S[k] = s / c;
  }
  const T = new Float32Array(n), MX = new Float32Array(n);           // max over a (2r+1)² square, rows then columns
  for (let y = 0; y < H; y++) { const row = y * W;
    for (let x = 0; x < W; x++) { let m = -Infinity; for (let i = Math.max(0, x - r), e = Math.min(W - 1, x + r); i <= e; i++) { const v = S[row + i]; if (v > m) m = v; } T[row + x] = m; } }
  for (let x = 0; x < W; x++) for (let y = 0; y < H; y++) { let m = -Infinity;
    for (let j = Math.max(0, y - r), e = Math.min(H - 1, y + r); j <= e; j++) { const v = T[j * W + x]; if (v > m) m = v; } MX[y * W + x] = m; }
  const A = 32, ca = [], sa = []; for (let a = 0; a < A; a++) { ca.push(Math.cos(2 * Math.PI * a / A)); sa.push(Math.sin(2 * Math.PI * a / A)); }
  const ring = new Float32Array(2 * A), found = [];
  for (let y = R; y < H - R; y++) for (let x = R; x < W - R; x++) {
    const k = y * W + x, v = S[k]; if (v !== MX[k]) continue;        // not the top of its neighborhood (NaN fails here too)
    const depth = -v; if (depth < o.minDepth || depth > o.maxDepth) continue;
    let m = 0;
    for (const f of [1, .65]) for (let a = 0; a < A; a++) { const w = S[Math.round(y + f * R * sa[a]) * W + Math.round(x + f * R * ca[a])]; if (w === w) ring[m++] = w; }
    if (m < 2 * A * .8) continue;                                      // too close to land or missing data to judge
    const s = Array.from(ring.subarray(0, m)).sort((p, q) => p - q), rise = v - s[m >> 1], p90 = s[Math.floor(m * .9)];
    if (rise < o.minRise(depth) || v - p90 < rise * .35) continue;
    found.push({ x, y, depthFt: depth, riseFt: rise });
  }
  found.sort((a, b) => b.riseFt - a.riseFt);
  const kept = [];
  for (const p of found) { if (kept.length >= (o.max || 30)) break; if (!kept.some(q => (q.x - p.x) ** 2 + (q.y - p.y) ** 2 < R * R)) kept.push(p); }
  return kept;
}

// ---------- shaded relief from a grid (for the app's own tiles; the same light as NOAA's Sharp relief) ----------
// Horn's method, sun from the northwest 45° up, heights exaggerated zf times; 0 = full shadow, 1 = facing the sun.
// NaN on land and where data are missing. pxM = meters per pixel.
function shade(g, pxM, zf = 10) {
  const out = new Float32Array(N * N), k = zf / (8 * pxM * SCALE), zen = Math.PI / 4, az = (360 - 315 + 90) * Math.PI / 180, cz = Math.cos(zen), sz = Math.sin(zen);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const c = (y + PAD) * M + x + PAD;
    const a = g[c - M - 1], b = g[c - M], cc = g[c - M + 1], d = g[c - 1], f = g[c + 1], gg = g[c + M - 1], h = g[c + M], i = g[c + M + 1];
    if (g[c] >= 0 || a === NODATA || b === NODATA || cc === NODATA || d === NODATA || f === NODATA || gg === NODATA || h === NODATA || i === NODATA || g[c] === NODATA) { out[y * N + x] = NaN; continue; }
    const dx = ((cc + 2 * f + i) - (a + 2 * d + gg)) * k, dy = ((gg + 2 * h + i) - (a + 2 * b + cc)) * k;
    const sl = Math.atan(Math.sqrt(dx * dx + dy * dy)), asp = Math.atan2(dy, -dx);
    out[y * N + x] = Math.max(0, cz * Math.cos(sl) + sz * Math.sin(sl) * Math.cos(az - asp));
  }
  return out;
}
doubtNow();
window.SFCDepth = { readSfd, get, ownOnly, peek, savedGrid, sample, contours, roughness, slope, highSpots, shade, tileUrl, noaaUrl, readTiff, readLerc, lzw, setUsgs, usgsOf, isUsgs, isSonar, sonarTile, usgsHere, isOld, noaaOnly, sonarAt, surveyAt, banks: () => BANKS, doubt, DOUBT, noaaDoubt, NOAA_DOUBT, NOAA_WRONG, lowWaterFt, SCALE, FT, NODATA, N, PAD, M };
})();
