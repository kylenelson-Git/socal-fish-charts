/* SCB · SoCal Bight: the depth layer's picture for one map tile (v0.9.12): Relief (smoothed depths, hillshade, depth colors),
   Depth colors, the shallow-water warning, the depth band, rock texture and steep edges. Pure arithmetic on the 258×258
   depth grid, no page or map: the page runs it in a background worker (depthwork.js) so zooming doesn't freeze the screen, and
   runs this same code itself where there's no worker, so both give the same pixels. Below it, how the temperature and water color maps are painted
   and where the break lines run (SFCWater).
   Needs depth.js (SFCDepth: sample, roughness, slope and the grid's constants) loaded first. */
(() => {
'use strict';
const DL = self.SFCDepth;
// The depths arrive in quarter-meter steps, and on a flat sand bottom those steps light up like stairs in a hillshade. Before
// shading, the grid is smoothed (a 5×5 binomial blur over water only, a few rounds) with every value held to within at
// most half a step (±0.125 m) from its stored value, so anything with real height, a rock pile or a ledge, keeps its shape.
const DQ_K = [1, 4, 6, 4, 1];
function dequant(g, iters) {
  const n = DL.M, len = n * n, v0 = new Float32Array(len), wm = new Float32Array(len), cur = new Float32Array(len);
  for (let i = 0; i < len; i++) { const q = g[i]; cur[i] = q === DL.NODATA ? NaN : q; if (q < 0 && q !== DL.NODATA) { v0[i] = q; wm[i] = 1; } }
  const tmp = new Float32Array(len), blur = (src, dst) => {   // separable 5-tap binomial, ignoring what's off the grid
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { let a = 0; for (let k = -2; k <= 2; k++) { const xx = x + k; if (xx >= 0 && xx < n) a += src[y * n + xx] * DQ_K[k + 2]; } tmp[y * n + x] = a; }
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { let a = 0; for (let k = -2; k <= 2; k++) { const yy = y + k; if (yy >= 0 && yy < n) a += tmp[yy * n + x] * DQ_K[k + 2]; } dst[y * n + x] = a; }
  };
  const den = new Float32Array(len), num = new Float32Array(len), cw = new Float32Array(len); blur(wm, den);   // water only: land doesn't pull the bottom up
  for (let it = 0; it < iters; it++) {
    for (let i = 0; i < len; i++) cw[i] = wm[i] ? cur[i] : 0;
    blur(cw, num);
    for (let i = 0; i < len; i++) if (wm[i]) { const r = num[i] / den[i], q = v0[i]; cur[i] = r < q - .5 ? q - .5 : r > q + .5 ? q + .5 : r; }
  }
  return cur;   // quarter meters like g (land as stored, no data NaN)
}
function sampleF(G, px, py) {   // DL.sample on a smoothed grid
  const M = DL.M, gx = px + DL.PAD - .5, gy = py + DL.PAD - .5, i = Math.max(0, Math.min(M - 2, Math.floor(gx))), j = Math.max(0, Math.min(M - 2, Math.floor(gy)));
  const fx = Math.min(1, Math.max(0, gx - i)), fy = Math.min(1, Math.max(0, gy - j)), k = j * M + i;
  const v = (G[k] * (1 - fx) + G[k + 1] * fx) * (1 - fy) + (G[k + M] * (1 - fx) + G[k + M + 1] * fx) * fy;
  return v === v ? -v / DL.SCALE * DL.FT : null;
}
function shadeF(G, pxM, zf) {   // DL.shade (Horn's method, light from the northwest) on a smoothed grid
  const M = DL.M, N = DL.N, out = new Float32Array(N * N), k = zf / (8 * pxM * DL.SCALE), zen = Math.PI / 4, az = (360 - 315 + 90) * Math.PI / 180, cz = Math.cos(zen), sz = Math.sin(zen);
  for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
    const c = (y + DL.PAD) * M + x + DL.PAD, a = G[c - M - 1], b = G[c - M], cc = G[c - M + 1], d = G[c - 1], f = G[c + 1], gg = G[c + M - 1], h = G[c + M], i = G[c + M + 1];
    if (!(G[c] < 0) || (a + b + cc + d + f + gg + h + i) !== (a + b + cc + d + f + gg + h + i)) { out[y * N + x] = NaN; continue; }
    const dx = ((cc + 2 * f + i) - (a + 2 * d + gg)) * k, dy = ((gg + 2 * h + i) - (a + 2 * b + cc)) * k;
    const sl = Math.atan(Math.sqrt(dx * dx + dy * dy)), asp = Math.atan2(dy, -dx);
    out[y * N + x] = Math.max(0, cz * Math.cos(sl) + sz * Math.sin(sl) * Math.cos(az - asp));
  }
  return out;
}
// o: { g (the grid), z, W (canvas width), gx0, gy0 (the tile's place, for patterns that run on across tiles),
//      relief, shade, band, shallow, hard, steep (what to draw), lo, hi (the band), sh (the shallow depth, ft),
//      pxM (meters per tile pixel at the tile's middle), pxM33 (the same at 33°N, for the slope), zf (relief exaggeration),
//      lut (Relief colors: 6,001 entries of r, g, b, one per foot), dshade (Depth colors: [up to ft, r, g, b]),
//      shallowCol, bandCol (r, g, b, a out of 255), cv (Uint8Array 256×256: no rock texture here, or null) }
// returns the RGBA pixels (W×W×4), or null when nothing is drawn
function paint(o) {
  const { g, z, W, relief, shade, band, shallow, hard, steep, lo, hi, sh, lut: FLUT, dshade, shallowCol: SHALLOW, bandCol: BAND, cv: CV } = o;
  if (!band && !shallow && !hard && !steep && !shade && !relief) return null;
  const dShade = d => { for (const b of dshade) if (d < b[0]) return [b[1], b[2], b[3], 140]; return null; };
  let HS = null, SG = null;
  if (relief) { SG = dequant(g, z >= 15 ? 6 : z >= 14 ? 4 : z >= 12 ? 2 : 1); HS = shadeF(SG, o.pxM, o.zf); }
  const lightAt = (sx, sy) => {   // the hillshade between grid cells; the shore (no shade) counts as flat
    // (unrolled: this runs for every screen pixel)
    const fx = Math.min(254.999, Math.max(0, sx - .5)), fy = Math.min(254.999, Math.max(0, sy - .5)), x0 = fx | 0, y0 = fy | 0, tx = fx - x0, ty = fy - y0, k = y0 * 256 + x0;
    let s = 0, w = 0, v = HS[k], ww = (1 - tx) * (1 - ty); if (v === v) { s += v * ww; w += ww; }
    v = HS[k + 1]; ww = tx * (1 - ty); if (v === v) { s += v * ww; w += ww; }
    v = HS[k + 256]; ww = (1 - tx) * ty; if (v === v) { s += v * ww; w += ww; }
    v = HS[k + 257]; ww = tx * ty; if (v === v) { s += v * ww; w += ww; }
    return w > 0 ? s / w : .707; };
  let Rs = null;
  if (hard) {   // rough bottom (likely rock, reef, boulders or ledges): survey texture, box-blurred so patches read as areas
    const R = DL.roughness(g, z >= 17 ? 4 : z >= 16 ? 2 : 1); Rs = new Float32Array(65536);
    for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) { let a = 0;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) a += R[Math.min(255, Math.max(0, y + dy)) * 256 + Math.min(255, Math.max(0, x + dx))];
      Rs[y * 256 + x] = a / 9; }
  }
  const SL = steep ? DL.slope(g, o.pxM33) : null;   // steep edges and drop-offs: slope in degrees
  const px = new Uint8ClampedArray(W * W * 4), k = 256 / W; let any = false;
  const gx0 = o.gx0, gy0 = o.gy0, HSP = Math.round(9 * W / 256), HW = 1.7 * W / 256;   // the hash runs on across tiles
  const LA = z >= 14 ? .3 : .42, LB = z >= 14 ? .98 : .8;   // close in, more light and shadow
  for (let y = 0; y < W; y++) for (let x = 0; x < W; x++) {
    const sx = (x + .5) * k, sy = (y + .5) * k; let r = 0, gr = 0, b = 0, a = 0;
    if (band || shallow || shade || relief) { const d = DL.sample(g, sx, sy);
      if (d != null && d > 0) {
        if (relief) { const ds = sampleF(SG, sx, sy), k = Math.min(6000, Math.max(0, Math.round(ds != null && ds > 0 ? ds : d))) * 3, li = Math.max(LA, Math.min(1.25, LA + LB * lightAt(sx, sy)));   // flat bottom (0.707) comes out at its own color
          r = Math.min(255, FLUT[k] * li); gr = Math.min(255, FLUT[k + 1] * li); b = Math.min(255, FLUT[k + 2] * li); a = 1;
          if (shallow && d < sh && (gx0 + x + gy0 + y) % HSP < HW) { r = 168; gr = 8; b = 18; } }   // shallow water: red hash lines, like a plotter's danger shading
        const col = shallow && d < sh && !relief ? SHALLOW : band && d >= lo && d <= hi ? BAND : shade ? dShade(d) : null;
        if (col) { const ca = col[3] / 255; if (relief) { r = r * (1 - ca) + col[0] * ca; gr = gr * (1 - ca) + col[1] * ca; b = b * (1 - ca) + col[2] * ca; } else { r = col[0]; gr = col[1]; b = col[2]; a = ca; } } } }
    if (Rs && !(CV && CV[(sy | 0) * 256 + (sx | 0)])) { const v = Rs[(sy | 0) * 256 + (sx | 0)], dft = -g[((sy | 0) + 1) * 258 + (sx | 0) + 1] / DL.SCALE * DL.FT;
      // texture threshold grows with depth past ~110 ft: deep survey noise is larger and would otherwise read as rock
      const thr = Math.max(.45, dft * .004);
      if (v >= thr && dft <= 700) { const ah = (80 + 120 * Math.min(1, (v - thr) / .9)) / 255, ao = ah + a * (1 - ah);   // orange over whatever is there
        r = (255 * ah + r * a * (1 - ah)) / ao; gr = (106 * ah + gr * a * (1 - ah)) / ao; b = (b * a * (1 - ah)) / ao; a = ao; } }
    if (SL) { const v = SL[(sy | 0) * 256 + (sx | 0)], dft = -g[((sy | 0) + 1) * 258 + (sx | 0) + 1] / DL.SCALE * DL.FT;
      // purple, stronger the steeper; only where bottom fish are fished (deep slopes and canyon walls would paint everything)
      if (v >= 10 && dft > 0 && dft <= 700) { const ah = (60 + 110 * Math.min(1, (v - 10) / 20)) / 255, ao = ah + a * (1 - ah);
        r = (176 * ah + r * a * (1 - ah)) / ao; gr = (48 * ah + gr * a * (1 - ah)) / ao; b = (255 * ah + b * a * (1 - ah)) / ao; a = ao; } }
    if (a > 0) { const p = (y * W + x) * 4; px[p] = r; px[p + 1] = gr; px[p + 2] = b; px[p + 3] = Math.round(a * 255); any = true; }
  }
  return any ? px : null;
}
// ---------- the Bottom type pictures (v0.10.1): rock dots, kelp mats, photos on land ----------
// Each starts from a picture's pixels (src: RGBA, W×W) that the caller drew: the page on a canvas, or a worker on an
// OffscreenCanvas. Same arithmetic either way, so the same pixels.
function rockDots(src, W, gx0, gy0, dpr) {   // the state's rock: a dark rim and staggered dots (hash lines mean shallow water on a plotter)
  const m = new Uint8Array(W * W); for (let i = 0; i < W * W; i++) m[i] = src[i * 4 + 3] >= 100 ? 1 : 0;
  const o = new Uint8ClampedArray(W * W * 4), sp = 11 * dpr, ds = 1.5 * dpr;
  for (let y = 0; y < W; y++) for (let x = 0; x < W; x++) {
    const i = y * W + x; if (!m[i]) continue;
    const edge = x > 0 && y > 0 && x < W - 1 && y < W - 1 && (!m[i - 1] || !m[i + 1] || !m[i - W] || !m[i + W]);   // no lines along tile seams
    const gy = gy0 + y, gx = gx0 + x + (Math.floor(gy / sp) & 1 ? sp / 2 : 0), dot = gx % sp < ds && gy % sp < ds;
    const j = i * 4; o[j] = 26; o[j + 1] = 20; o[j + 2] = 14; o[j + 3] = edge ? 160 : dot ? 125 : 12;
  }
  return o;
}
function kelpMat(src, W, gx0, gy0, P, PN) {   // this season's kelp: a dark olive mat with fronds (P: the frond picture, PN×PN), a dark edge, a white rim
  const m = new Uint8Array(W * W); for (let i = 0; i < W * W; i++) m[i] = src[i * 4 + 3] >= 110 ? 1 : 0;   // alpha marks the kelp
  const o = new Uint8ClampedArray(W * W * 4);
  for (let y = 0; y < W; y++) for (let x = 0; x < W; x++) {
    const i = y * W + x, j = i * 4, inner = x > 0 && y > 0 && x < W - 1 && y < W - 1;
    if (!m[i]) { if (inner && (m[i - 1] || m[i + 1] || m[i - W] || m[i + W])) { o[j] = o[j + 1] = o[j + 2] = 255; o[j + 3] = 175; } continue; }   // a white rim outside
    if (inner && (!m[i - 1] || !m[i + 1] || !m[i - W] || !m[i + W])) { o[j] = 13; o[j + 1] = 60; o[j + 2] = 25; o[j + 3] = 235; continue; }   // a dark edge inside
    const q = (((gy0 + y) % PN) * PN + ((gx0 + x) % PN)) * 4;   // the frond picture, running on across tiles
    if (P[q + 3] > 20) { o[j] = P[q]; o[j + 1] = P[q + 1]; o[j + 2] = P[q + 2]; o[j + 3] = P[q + 3]; } else { o[j] = 38; o[j + 1] = 46; o[j + 2] = 16; o[j + 3] = 112; }
  }
  return o;
}
function landMask(p, land) {   // the aerial photo, only on land (land: 258×258 from the depth grid; a soft 3×3 shoreline); p: 256×256 RGBA, changed in place
  const M = 258;
  for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) {
    const i = (y * 256 + x) * 4;
    if (p[i] > 247 && p[i + 1] > 247 && p[i + 2] > 247) { p[i + 3] = 0; continue; }   // no photo here
    let a = 0; for (let dy = 0; dy <= 2; dy++) for (let dx = 0; dx <= 2; dx++) a += land[(y + dy) * M + x + dx];
    p[i + 3] = a >= 9 ? 255 : Math.round(a * 255 / 9);
  }
  return p;
}
self.SFCRelief = { paint, dequant, sampleF, shadeF, rockDots, kelpMat, landMask };
})();
/* How the temperature and water color maps are painted, and the break lines (spec: "Better maps than the rivals", parts 1 to 3). Pure arithmetic, no page or
   map. Drawing only: the numbers a tap, the crosshair and the Trip plan read are never taken from here. */
(() => {
'use strict';
// ---------- smoother color ----------
// The file rounds each reading (temperatures to 0.1°F or so), which shows as stairs of color. fine() evens those steps out and holds every reading to within
// the file's own rounding. o: { v (rows of numbers, south first), nx, ny, floor (at or under it: no reading), half (half a rounding step) }.
// Returns { v (every cell has a number; water with no reading takes its nearest one's), far (cells to that reading, 0 on one) }.
function fine(o, rounds = 24) {
  const { nx, ny, floor, half } = o, n = nx * ny, src = o.v, v = new Float32Array(n), from = new Int32Array(n), far = new Float32Array(n), D2 = Math.SQRT2;
  for (let i = 0; i < n; i++) { if (src[i] > floor) { from[i] = i; far[i] = 0; } else { from[i] = -1; far[i] = 1e9; } }
  const pull = (i, j, d) => { if (from[j] >= 0 && far[j] + d < far[i]) { far[i] = far[j] + d; from[i] = from[j]; } };
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const i = y * nx + x; if (x) pull(i, i - 1, 1); if (y) { pull(i, i - nx, 1); if (x) pull(i, i - nx - 1, D2); if (x < nx - 1) pull(i, i - nx + 1, D2); } }
  for (let y = ny - 1; y >= 0; y--) for (let x = nx - 1; x >= 0; x--) { const i = y * nx + x; if (x < nx - 1) pull(i, i + 1, 1); if (y < ny - 1) { pull(i, i + nx, 1); if (x < nx - 1) pull(i, i + nx + 1, D2); if (x) pull(i, i + nx - 1, D2); } }
  const raw = new Float32Array(n); for (let i = 0; i < n; i++) raw[i] = v[i] = from[i] >= 0 ? src[from[i]] : 0;
  const t = new Float32Array(n);
  for (let k = 0; k < rounds; k++) {
    for (let y = 0; y < ny; y++) { const r = y * nx; for (let x = 0; x < nx; x++) { const i = r + x; t[i] = (v[x ? i - 1 : i] + 2 * v[i] + v[x < nx - 1 ? i + 1 : i]) * .25; } }
    for (let y = 0; y < ny; y++) { const r = y * nx, a = y ? r - nx : r, b = y < ny - 1 ? r + nx : r; for (let x = 0; x < nx; x++) { const i = r + x, s = (t[a + x] + 2 * t[i] + t[b + x]) * .25, q = raw[i]; v[i] = s < q - half ? q - half : s > q + half ? q + half : s; } }
  }
  return { v, far, raw };
}
// ---------- painting a tile ----------
// The readings under each pixel of a tile, on a smooth curve between them. F: fine()'s answer, o: what it was asked, g: { lat0, lon0, res }; la, lo: the
// latitude of each row and longitude of each column. A pixel has a number exactly where the app's own map has one (over a third of the weight of the readings
// around it). coast (inland()'s answer) and reach (nm), for the strip along the shore: the color goes that far onto the chart's land, past the last reading too,
// and no farther, even where the file has numbers there; a gap in the water itself stays empty. No pixel is ever more than the file's own rounding away from
// the plain straight-line reading. out is filled in place: NaN where there's nothing.
function sheet(F, o, g, la, lo, out, reach = 0, coast = null) {
  const { nx, ny, floor, half, scale } = o, W = lo.length, H = la.length, { v, raw, far } = F, src = o.v, I = new Int32Array(W), T = new Float64Array(W), C = new Float32Array(nx), R = new Float32Array(nx), w = new Float64Array(4), K = new Float64Array(W * 4);
  const cub = (t, a, k) => { a[k] = ((2 - t) * t - 1) * t / 2; a[k + 1] = ((3 * t - 5) * t * t + 2) / 2; a[k + 2] = ((4 - 3 * t) * t + 1) * t / 2; a[k + 3] = (t - 1) * t * t / 2; };
  let i0 = nx, i1 = -1; for (let x = 0; x < W; x++) { const q = (lo[x] - g.lon0) / g.res; if (!(q >= 0 && q <= nx - 1)) { I[x] = -1; continue; } const i = Math.min(nx - 2, Math.floor(q)); I[x] = i; T[x] = q - i; cub(q - i, K, x * 4); if (i < i0) i0 = i; if (i > i1) i1 = i; }
  for (let y = 0; y < H; y++) { const r = y * W, q = (la[y] - g.lat0) / g.res; if (!(q >= 0 && q <= ny - 1) || i1 < 0) { out.fill(NaN, r, r + W); continue; }
    const j = Math.min(ny - 2, Math.floor(q)), ty = q - j, a = Math.max(0, j - 1) * nx, b = j * nx, c = b + nx, d = Math.min(ny - 1, j + 2) * nx; cub(ty, w, 0);
    for (let i = Math.max(0, i0 - 1), e = Math.min(nx - 1, i1 + 2); i <= e; i++) { C[i] = w[0] * v[a + i] + w[1] * v[b + i] + w[2] * v[c + i] + w[3] * v[d + i]; R[i] = raw[b + i] * (1 - ty) + raw[c + i] * ty; }
    const cos = Math.cos(la[y] * Math.PI / 180) * 60 * g.res, mid = 60 * g.res;
    for (let x = 0; x < W; x++) { const i = I[x]; if (i < 0) { out[r + x] = NaN; continue; }
      const tx = T[x], wa = (1 - tx) * (1 - ty), wb = tx * (1 - ty), wc = (1 - tx) * ty, wd = tx * ty, A = b + i, B = c + i;
      if (o.strictPass) {
        // The original pass owns the mask. fine() gives even its missing cells a value.
        const nearest = (ty < .5 ? A : B) + (tx < .5 ? 0 : 1);
        if (!(src[nearest] > floor)) { out[r + x] = NaN; continue; }
        // Beside a hole use only measured corners, even when the nearest one stands alone.
        const p = src[A], q = src[A + 1], m = src[B], n = src[B + 1];
        if (!(p > floor && q > floor && m > floor && n > floor)) {
          const u = p > floor ? wa : 0, v0 = q > floor ? wb : 0, u1 = m > floor ? wc : 0, v1 = n > floor ? wd : 0;
          out[r + x] = (p * u + q * v0 + m * u1 + n * v1) / (u + v0 + u1 + v1) / scale;
          continue;
        }
      }
      if ((src[A] > floor ? wa : 0) + (src[A + 1] > floor ? wb : 0) + (src[B] > floor ? wc : 0) + (src[B + 1] > floor ? wd : 0) <= .35) {
        const n = ty < .5 ? (tx < .5 ? A : A + 1) : (tx < .5 ? B : B + 1); if (!reach || !coast || !coast[n] || far[n] * (cos + mid) / 2 > reach) { out[r + x] = NaN; continue; } }
      if (coast && coast[ty < .5 ? (tx < .5 ? A : A + 1) : (tx < .5 ? B : B + 1)] * (cos + mid) / 2 > reach) { out[r + x] = NaN; continue; }
      const k = x * 4, s = K[k] * C[i ? i - 1 : 0] + K[k + 1] * C[i] + K[k + 2] * C[i + 1] + K[k + 3] * C[i + 2 < nx ? i + 2 : nx - 1], gw = (src[A] > floor ? wa : 0) + (src[A + 1] > floor ? wb : 0) + (src[B] > floor ? wc : 0) + (src[B + 1] > floor ? wd : 0),
        p = gw > .35 && gw < .9999 ? ((src[A] > floor ? raw[A] * wa : 0) + (src[A + 1] > floor ? raw[A + 1] * wb : 0) + (src[B] > floor ? raw[B] * wc : 0) + (src[B + 1] > floor ? raw[B + 1] * wd : 0)) / gw : R[i] * (1 - tx) + R[i + 1] * tx;   // beside a gap: the real readings alone, as the app's own reading does
      out[r + x] = (s < p - half ? p - half : s > p + half ? p + half : s) / scale; } }
  return out;
}
// How far each cell on land is from the water, in cells (0 on the water), by the chart's own coastline. rings: [lon, lat] outlines, even-odd, so a bay is water.
function inland(rings, g) {
  const { nx, ny, lat0, lon0, res } = g, far = new Float32Array(nx * ny), D2 = Math.SQRT2;
  for (let y = 0; y < ny; y++) { const la = lat0 + y * res + 1e-7, X = []; for (const r of rings) for (let i = 0, j = r.length - 1; i < r.length; j = i++) if ((r[i][1] > la) !== (r[j][1] > la)) X.push(((r[j][0] - r[i][0]) * (la - r[i][1]) / (r[j][1] - r[i][1]) + r[i][0] - lon0) / res);
    X.sort((a, b) => a - b); for (let k = 0; k + 1 < X.length; k += 2) for (let x = Math.max(0, Math.ceil(X[k])), e = Math.min(nx - 1, Math.floor(X[k + 1])); x <= e; x++) far[y * nx + x] = 1e6; }
  const pull = (i, j, d) => { if (far[j] + d < far[i]) far[i] = far[j] + d; };
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { const i = y * nx + x; if (!far[i]) continue; if (x) pull(i, i - 1, 1); if (y) { pull(i, i - nx, 1); if (x) pull(i, i - nx - 1, D2); if (x < nx - 1) pull(i, i - nx + 1, D2); } }
  for (let y = ny - 1; y >= 0; y--) for (let x = nx - 1; x >= 0; x--) { const i = y * nx + x; if (!far[i]) continue; if (x < nx - 1) pull(i, i + 1, 1); if (y < ny - 1) { pull(i, i + nx, 1); if (x < nx - 1) pull(i, i + nx + 1, D2); if (x) pull(i, i + nx - 1, D2); } }
  return far;
}
// ---------- the bottom under the colors, and the real shoreline, from the picture the map already has ----------
// NOAA's relief picture is one color for each depth, lit from the northwest. The color says how deep, so how bright that color is on flat bottom is known,
// and what is left over is the light: brighter than flat on a slope that faces it, darker on one that faces away. Land is drawn in greens and browns.
// SEA: red to green, blue to green, and the green itself on flat bottom, from the waterline down, and how dark the bottom usually is at that depth, in hundredths
// (measured on NOAA's pictures from here, Dec 23 and 25, 2026: the deep bottom is steep nearly everywhere, and NOAA draws all of it dark).
const SEA = [[.883, .907, 224, 0], [.753, .968, 197, 0], [.702, .989, 187, 0], [.665, 1.036, 175, 0], [.661, 1.07, 171, 0], [.652, 1.088, 167, 0], [.64, 1.144, 158, 0], [.638, 1.196, 152, 0], [.618, 1.238, 145, 2], [.606, 1.31, 137, 3], [.597, 1.372, 126.5, 4],
  [.621, 1.369, 119, 8], [.635, 1.368, 114, 15], [.652, 1.357, 108, 24], [.679, 1.363, 100.5, 24], [.706, 1.286, 93, 26], [.722, 1.27, 91, 22], [.784, 1.17, 88, 16], [.776, 1.1, 84, 18]];
// NOAA's shadow doesn't only darken a color, it raises it to a power, each of red, green and blue for itself: a deep slope in the shade has another red to green than
// the same depth on the flat. What stays the same is how the three stand to each other as logarithms, so a dark color's depth is looked up by those (SHADE).
// Part of what is usual at a depth is taken out (USUAL), or the deep water as a whole would be darker than the shallow, with an edge along the drop-off.
const FN = 64, USUAL = .7, curve = (at, x0, dx, y0, dy) => { const t = new Float32Array(FN * FN), P = SEA.map(at), F = SEA.map(s => s[2] * (1 - s[3] / 100 * USUAL));
  for (let j = 0; j < FN; j++) for (let i = 0; i < FN; i++) { const x = x0 + dx * i / (FN - 1), y = y0 + dy * j / (FN - 1); let best = 1e9, g = 150;
    for (let k = 1; k < SEA.length; k++) { const [ax, ay] = P[k - 1], [bx, by] = P[k], u = Math.max(0, Math.min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2))), d = Math.hypot(ax + u * (bx - ax) - x, ay + u * (by - ay) - y); if (d < best) { best = d; g = F[k - 1] + u * (F[k] - F[k - 1]); } }
    t[j * FN + i] = g; }
  return (x, y) => t[Math.round(Math.max(0, Math.min(1, (y - y0) / dy)) * (FN - 1)) * FN + Math.round(Math.max(0, Math.min(1, (x - x0) / dx)) * (FN - 1))]; };
const lg = v => Math.log(Math.max(1, Math.min(254, v)) / 255), FLAT = curve(s => [s[0], s[1]], .55, .45, .84, .6), SHADE = curve(([a, b, g]) => [lg(a * g) / lg(g), lg(b * g) / lg(g)], 1.1, 1.1, .5, 1.3);
// the green this color would have on ordinary bottom at its depth
const flatOf = (r, g, b) => { const f = FLAT(r / g, b / g), w = Math.max(0, Math.min(1, (.94 - g / f) * 10)); return w ? f * (1 - w) + SHADE(lg(r) / lg(g), lg(b) / lg(g)) * w : f; };
const isSea = (r, g, b) => b > .84 * g && (b > .95 * g || g > 130);
// px: the picture's RGBA, W×W. Returns { sea (1 on water), light (Int8: hundredths brighter or darker than flat) }; gray: the plain side-lit picture, no land in it; wrong: { boxes, soft }, where to leave the light out
// (null for a picture that is white, gray or black all through: an empty one, sent in place of the real one, with no bottom to read)
const blank = px => { if (Math.max(px[0], px[1], px[2]) - Math.min(px[0], px[1], px[2]) > 8) return false; for (let k = 4096; k < px.length; k += 4 * 97) if (Math.abs(px[k] - px[0]) + Math.abs(px[k + 1] - px[1]) + Math.abs(px[k + 2] - px[2]) > 6) return false; return true; };
function reading(px, W, gray, wrong) { if (blank(px)) return null; const r = readLight(px, W, gray); if (wrong) for (const b of wrong.boxes) hush(r.light, W, b, wrong.soft); return r; }
// No light in a box ([left, top, right, bottom] in pixels) where the picture's bottom is known to be wrong, coming back softly over the pixels around it
function hush(light, W, [x0, y0, x1, y1], soft) {
  const lo = v => Math.max(0, Math.floor(v - soft)), hi = v => Math.min(W - 1, Math.ceil(v + soft));
  for (let y = lo(y0), ye = hi(y1); y <= ye; y++) for (let x = lo(x0), xe = hi(x1); x <= xe; x++) { const dx = Math.max(x0 - x, 0, x - x1), dy = Math.max(y0 - y, 0, y - y1), d = Math.hypot(dx, dy) / soft; if (d < 1) light[y * W + x] *= d; }
}
function readLight(px, W, gray) {
  const n = W * W, light = new Int8Array(n), sea = gray ? null : new Uint8Array(n); if (gray) { for (let i = 0; i < n; i++) light[i] = Math.max(-100, Math.min(60, (px[i * 4 + 1] / 180 - 1) * 100)); return { sea, light }; }
  for (let i = 0, k = 0; i < n; i++, k += 4) if (isSea(px[k], px[k + 1], px[k + 2])) sea[i] = 1;
  const B = 8, m = W / B, flat = new Float32Array(m * m);   // the depth's color changes slowly, so it is read over blocks (the picture is a JPEG, and single pixels are off a little)
  for (let y = 0; y < m; y++) for (let x = 0; x < m; x++) { let r = 0, g = 0, b = 0, c = 0; for (let v = 0; v < B; v++) for (let u = 0; u < B; u++) { const i = (y * B + v) * W + x * B + u; if (sea[i]) { r += px[i * 4]; g += px[i * 4 + 1]; b += px[i * 4 + 2]; c++; } }
    flat[y * m + x] = c > 3 && g ? flatOf(r / c, g / c, b / c) : 0; }
  for (let y = 0; y < W; y++) { const fy = Math.max(0, Math.min(m - 1.001, (y + .5) / B - .5)), j = fy | 0, ty = fy - j; for (let x = 0; x < W; x++) { const i = y * W + x; if (!sea[i]) continue;
    const fx = Math.max(0, Math.min(m - 1.001, (x + .5) / B - .5)), q = fx | 0, tx = fx - q, k = j * m + q, a = flat[k], b = flat[k + 1], c = flat[k + m], d = flat[k + m + 1], wa = a ? (1 - tx) * (1 - ty) : 0, wb = b ? tx * (1 - ty) : 0, wc = c ? (1 - tx) * ty : 0, wd = d ? tx * ty : 0, s = wa + wb + wc + wd; if (!(s > .01)) continue;
    const e = px[i * 4 + 1] * s / (a * wa + b * wb + c * wc + d * wd) - 1; light[i] = e < -1 ? -100 : e > .6 ? 60 : e * 100; } }
  return { sea, light };
}
// The same at half the size, for the quick repaint on the page
function halved(r, W) {
  const w = W >> 1, light = new Int8Array(w * w), sea = r.sea ? new Uint8Array(w * w) : null;
  for (let y = 0, i = 0; y < w; y++) for (let x = 0; x < w; x++, i++) { const k = y * 2 * W + x * 2; light[i] = (r.light[k] + r.light[k + 1] + r.light[k + W] + r.light[k + W + 1]) / 4; if (sea) sea[i] = r.sea[k] + r.sea[k + 1] + r.sea[k + W] + r.sea[k + W + 1] > 1 ? 1 : 0; }
  return { light, sea };
}
// Lighter or darker, never another color. Differences too small to be a slope leave the color alone, so flat bottom matches the key.
const DEEP = 1.5, QUIET = 4, LIT = (() => { const t = new Uint8Array(256 * 161); for (let l = -100; l <= 60; l++) { const q = Math.max(-1, Math.min(1, (Math.abs(l) <= QUIET ? 0 : (l - Math.sign(l) * QUIET) / 100) * DEEP)); for (let c = 0; c < 256; c++) { const x = c / 255; t[(l + 100) * 256 + c] = Math.round(255 * (q < 0 ? x + q * x * (1 - x * .45) * .75 : x + q * (Math.sqrt(x) - x) * 1.1)); } } return t; })();
const level = (l, dim) => Math.round(dim * Math.tanh(l / dim)), SOFT = {};   // light and dark both level off toward the most they may be, so a steep slope keeps its shape and the bright side can't pass for warmer water
// o: { v (sheet's numbers, for every pixel, or one for each 2×2 of them), W, lo, hi, lut (256 colors), gap (or null: { x0, x1, y0, y1 } where water with no number is striped gray, in units of which a tile has `by`; at: where the stripes start), band ([from, to] or null: the rest is dimmed), light, dim (the darkest and the brightest it may get), sea (or null), out }: the tile's RGBA
function paint(o) {
  const { v, W, lo, hi, lut, band, light, sea, match, gap } = o, by = gap ? gap.by / W : 1, n = W * W, px = o.out, sp = hi - lo || 1, two = v.length < n, w = W >> 1, dim = o.dim || 100, soft = SOFT[dim] || (SOFT[dim] = Int8Array.from({ length: 161 }, (_, i) => level(i - 100, dim)));
  for (let i = 0, p = 0; i < n; i++, p += 4) { const e = two ? ((i / W | 0) >> 1) * w + (i % W >> 1) : i, t = v[e];
    if (t !== t) {
      if (gap) { const x = (i % W + .5) * by, y = ((i / W | 0) + .5) * by; if (x >= gap.x0 && x <= gap.x1 && y >= gap.y0 && y <= gap.y1 && !(sea && !sea[i])) { const g = (gap.at + Math.floor(x) + Math.floor(y)) % 16 < 8 ? 170 : 205; px[p] = g; px[p + 1] = g + 4; px[p + 2] = g + 9; px[p + 3] = 255; continue; } }
      // Same 256-sample stripe phase for flat and lit tiles, including each 2x2 block at double resolution.
      const g = o.cloud && o.cloud[e];
      if (!g || (sea && !sea[i])) { px[p + 3] = 0; continue; }
      px[p] = g; px[p + 1] = g + 4; px[p + 2] = g + 9; px[p + 3] = 255; continue;
    }
    let a = 255; if (sea) { const x = i % W; if (x && x < W - 1 && i >= W && i < n - W) { a = sea[i - W - 1] + sea[i - W] + sea[i - W + 1] + sea[i - 1] + sea[i] + sea[i + 1] + sea[i + W - 1] + sea[i + W] + sea[i + W + 1]; a = a === 9 ? 255 : a * 255 / 9 | 0; } else a = sea[i] ? 255 : 0; if (!a) { px[p + 3] = 0; continue; } }
    let k = Math.round((t - lo) / sp * 255); k = (k < 0 ? 0 : k > 255 ? 255 : k) * 3; const L = light ? (soft[light[i] + 100] + 100) * 256 : 25600;
    px[p] = LIT[L + lut[k]]; px[p + 1] = LIT[L + lut[k + 1]]; px[p + 2] = LIT[L + lut[k + 2]]; px[p + 3] = !band || (t >= band[0] && t <= band[1]) ? a : a * 52 / 255 | 0;
    if (match && !match[e]) { const y = px[p] * .3 + px[p + 1] * .59 + px[p + 2] * .11; for (let c = 0; c < 3; c++) px[p + c] = 50 + y * .08 + (px[p + c] - y) * .02; } }   // water that doesn't match: a dark gray that every eye tells from every color of the keys (a light one is some turquoise to a color-blind eye)
  return px;
}
// ---------- water that matches (spec: "Water that matches") ----------
// nm from each point of a grid (half the chart's cells) to the nearest stretch of these lines at least `min` strong; nothing beyond `far` is worked out (Infinity).
function nearField(o) {
  const { lines, min, far, lat0, lon0, nx, ny, res } = o, c = res / 2, W = (nx - 1) * 2 + 1, H = (ny - 1) * 2 + 1, d = new Float32Array(W * H).fill(Infinity), ky = c * 60;
  for (const l of lines) for (let i = 1; i < l.p.length; i++) { if (Math.max(l.g[i - 1], l.g[i]) < min) continue;
    const [a0, o0] = l.p[i - 1], [a1, o1] = l.p[i], kx = ky * Math.cos((a0 + a1) / 2 * Math.PI / 180), x0 = (o0 - lon0) / c, y0 = (a0 - lat0) / c, x1 = (o1 - lon0) / c, y1 = (a1 - lat0) / c, rx = far / kx, ry = far / ky, ux = (x1 - x0) * kx, uy = (y1 - y0) * ky, uu = ux * ux + uy * uy;
    for (let y = Math.max(0, Math.ceil(Math.min(y0, y1) - ry)), ye = Math.min(H - 1, Math.floor(Math.max(y0, y1) + ry)); y <= ye; y++) for (let x = Math.max(0, Math.ceil(Math.min(x0, x1) - rx)), xe = Math.min(W - 1, Math.floor(Math.max(x0, x1) + rx)); x <= xe; x++) {
      const px = (x - x0) * kx, py = (y - y0) * ky, t = uu ? Math.max(0, Math.min(1, (px * ux + py * uy) / uu)) : 0, ex = px - t * ux, ey = py - t * uy, e = ex * ex + ey * ey, k = y * W + x; if (e < d[k]) d[k] = e; } }   // (squared, until the end)
  for (let k = 0; k < d.length; k++) if (d[k] < Infinity) d[k] = Math.sqrt(d[k]);
  return { d, W, H, lat0, lon0, c };
}
// 1 where every pick fits. Each pick: [numbers for every pixel, from, to]; a number that isn't there (NaN) never fits.
// none (when given): 1 where a pick has no number to go by.
function matching(n, picks, none) { const m = new Uint8Array(n).fill(1); for (const [v, a, b, own = v] of picks) for (let i = 0; i < n; i++) { if (!(v[i] >= a && v[i] <= b)) m[i] = 0; if (none && own[i] !== own[i]) none[i] = 1; } return m; }
// ---------- one line for each break ----------
// The file draws a break as the outline around water that changes fast enough to count. breakLines() runs one line down the steepest part of each outline,
// end to end, with a branch where the outline forks or closes on itself. It never leaves an outline and never finds a break of its own.
// o: { rings ([lon, lat] outlines), v (the readings, every cell filled), nx, ny, lat0, lon0, res, per (v's units in a °F) }.
// Returns [{ p: [[lat, lon], …], g: °F a nm at each point, max, nm (its length) }], the sharpest first.
const CALM = .11;   // °F a nm, half of what the file's outlines start at (.22): the real lines never read under .18 (Dec 7 and 25, 2026)
const FORK = 3;   // nm: a side arm shorter than this is part of the break's width, not a line of its own
function steepness(o) {   // °F a nm in every cell, on the readings smoothed the way the Trip plan smooths them (two cells each side)
  const { v, nx, ny, lat0, res, per } = o, n = nx * ny, a = new Float32Array(n), b = new Float32Array(n), g = new Float32Array(n), K = [1, 4, 6, 4, 1], cl = (i, m) => (i < 0 ? 0 : i > m ? m : i);
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { let s = 0; for (let k = -2; k <= 2; k++) s += v[y * nx + cl(x + k, nx - 1)] * K[k + 2]; a[y * nx + x] = s / 16; }
  for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) { let s = 0; for (let k = -2; k <= 2; k++) s += a[cl(y + k, ny - 1) * nx + x] * K[k + 2]; b[y * nx + x] = s / 16; }
  for (let y = 0; y < ny; y++) { const kx = Math.cos((lat0 + y * res) * Math.PI / 180), y0 = cl(y - 1, ny - 1), y1 = cl(y + 1, ny - 1);
    for (let x = 0; x < nx; x++) { const x0 = cl(x - 1, nx - 1), x1 = cl(x + 1, nx - 1);
      g[y * nx + x] = Math.hypot((b[y * nx + x1] - b[y * nx + x0]) / ((x1 - x0) * res * 60 * kx), (b[y1 * nx + x] - b[y0 * nx + x]) / ((y1 - y0) * res * 60)) / per; } }
  return g;
}
function breakLines(o) {
  const { nx, ny, lat0, lon0, res } = o, F = 2, W = (nx - 1) * F + 1, H = (ny - 1) * F + 1, N = W * H, cell = res / F, g0 = steepness(o), out = [];
  const gAt = (x, y) => { x = Math.max(0, Math.min(nx - 1, x)); y = Math.max(0, Math.min(ny - 1, y)); const i = Math.min(nx - 2, x | 0), j = Math.min(ny - 2, y | 0), fx = x - i, fy = y - j, k = j * nx + i; return (g0[k] * (1 - fx) + g0[k + 1] * fx) * (1 - fy) + (g0[k + nx] * (1 - fx) + g0[k + nx + 1] * fx) * fy; };
  // The water inside the outlines, on cells half the size of a reading. An outline cut off by the chart's edge has no inside of its own, so the outlines are walls
  // between cells: what they part is one area each, and two areas on either side of a wall are never both inside.
  // (the outlines are moved a hair, so none runs exactly through a cell's middle and leaves a gap in a wall)
  const px = r => r.map(q => [(q[0] - lon0) / cell + .0071, (q[1] - lat0) / cell + .0113]), rings = o.rings.filter(r => Array.isArray(r) && r.length > 1 && r.every(q => q && isFinite(q[0]) && isFinite(q[1]))).map(px).map(r => {   // an end on the chart's edge runs on past it
    const past = ([x, y]) => [x < .1 ? -1 : x > W - 1.1 ? W : x, y < .1 ? -1 : y > H - 1.1 ? H : y], a = r[0], b = r[r.length - 1], p = past(a), q = past(b); return [...(p[0] !== a[0] || p[1] !== a[1] ? [p] : []), ...r, ...(q[0] !== b[0] || q[1] !== b[1] ? [q] : [])]; });
  const wall = new Uint8Array(N), area = new Int32Array(N).fill(-1), size = [], quick = [], m = new Uint8Array(N);   // wall: 1 to the cell on the right, 2 to the one above
  for (const r of rings) for (let i = 1; i < r.length; i++) { const [ax, ay] = r[i - 1], [bx, by] = r[i];
    if (ay !== by) for (let y = Math.max(0, Math.ceil(Math.min(ay, by))), e = Math.min(H - 1, Math.ceil(Math.max(ay, by)) - 1); y <= e; y++) { const x = Math.floor(ax + (y - ay) / (by - ay) * (bx - ax)); if (x >= 0 && x < W - 1) wall[y * W + x] ^= 1; }
    if (ax !== bx) for (let x = Math.max(0, Math.ceil(Math.min(ax, bx))), e = Math.min(W - 1, Math.ceil(Math.max(ax, bx)) - 1); x <= e; x++) { const y = Math.floor(ay + (x - ax) / (bx - ax) * (by - ay)); if (y >= 0 && y < H - 1) wall[y * W + x] ^= 2; } }
  const Q = new Int32Array(N), kin = [];
  for (let s = 0; s < N; s++) { if (area[s] >= 0) continue; const a = size.length; let n = 0, g = 0, c = 0; Q[n++] = s; area[s] = a;
    for (let i = 0; i < n; i++) { const k = Q[i], x = k % W; if (!(x & 1) && !((k - x) / W & 1)) { g += g0[((k - x) / W >> 1) * nx + (x >> 1)]; c++; }
      if (x < W - 1 && !(wall[k] & 1) && area[k + 1] < 0) { area[k + 1] = a; Q[n++] = k + 1; } if (x && !(wall[k - 1] & 1) && area[k - 1] < 0) { area[k - 1] = a; Q[n++] = k - 1; }
      if (k < N - W && !(wall[k] & 2) && area[k + W] < 0) { area[k + W] = a; Q[n++] = k + W; } if (k >= W && !(wall[k - W] & 2) && area[k - W] < 0) { area[k - W] = a; Q[n++] = k - W; } }
    if (n < 200) { g = 0; c = n; for (let i = 0; i < n; i++) g += gAt(Q[i] % W / F, Math.floor(Q[i] / W) / F); } size.push(n); quick.push(g / c); kin.push(new Set()); }
  for (let k = 0; k < N; k++) { if (wall[k] & 1 && area[k] !== area[k + 1]) { kin[area[k]].add(area[k + 1]); kin[area[k + 1]].add(area[k]); } if (wall[k] & 2 && area[k] !== area[k + W]) { kin[area[k]].add(area[k + W]); kin[area[k + W]].add(area[k]); } }
  // biggest first: an area is on the other side of the biggest one it touches, and one with no bigger neighbor goes by its own water
  const side = new Int8Array(size.length).fill(-1); for (const a of size.map((n, i) => i).sort((p, q) => size[q] - size[p])) { let big = -1; for (const b of kin[a]) if (side[b] >= 0 && (big < 0 || size[b] > size[big])) big = b; side[a] = big >= 0 ? 1 - side[big] : quick[a] >= .22 ? 1 : 0; }
  for (let k = 0; k < N; k++) if (side[area[k]] === 1) m[k] = 1;
  const kx = Math.cos((lat0 + res * ny / 2) * Math.PI / 180), sx = cell * 60 * kx, sy = cell * 60, sd = Math.hypot(sx, sy), BX = [-1, 1, 0, 0, -1, 1, -1, 1], BY = [0, 0, -1, 1, -1, -1, 1, 1], BL = [sx, sx, sy, sy, sd, sd, sd, sd];
  // the way through the steepest water: a step costs its length, and far more where the water changes slowly
  const cost = new Float32Array(N), D = new Float64Array(N).fill(Infinity), prev = new Int32Array(N).fill(-1), len = new Float32Array(N), root = new Int32Array(N);
  let hd = new Float64Array(4096), hk = new Int32Array(4096), hn = 0;   // a binary heap in two plain arrays
  const push = (d, k) => { if (hn === hd.length) { const a = new Float64Array(hn * 2), b = new Int32Array(hn * 2); a.set(hd); b.set(hk); hd = a; hk = b; } let i = hn++; while (i) { const p = (i - 1) >> 1; if (hd[p] <= d) break; hd[i] = hd[p]; hk[i] = hk[p]; i = p; } hd[i] = d; hk[i] = k; };
  const drop = () => { const d = hd[--hn], k = hk[hn]; let i = 0; for (;;) { let c = 2 * i + 1; if (c >= hn) break; if (c + 1 < hn && hd[c + 1] < hd[c]) c++; if (hd[c] >= d) break; hd[i] = hd[c]; hk[i] = hk[c]; i = c; } hd[i] = d; hk[i] = k; };
  const run = () => { while (hn) { const d = hd[0], k = hk[0]; drop(); if (d > D[k]) continue; const x = k % W, y = (k - x) / W; for (let b = 0; b < 8; b++) { const X = x + BX[b], Y = y + BY[b]; if (X < 0 || Y < 0 || X >= W || Y >= H) continue; const q = Y * W + X; if (!m[q]) continue; const e = d + BL[b] * (cost[k] + cost[q]) / 2; if (e < D[q] - 1e-9) { D[q] = e; prev[q] = k; len[q] = len[k] + BL[b]; root[q] = root[k]; push(e, q); } } } };
  const nmOf = p => { let s = 0; for (let i = 1; i < p.length; i++) s += Math.hypot((p[i][0] - p[i - 1][0]) * sx, (p[i][1] - p[i - 1][1]) * sy); return s; };
  const add = p => {   // cells to a smooth line in degrees, its ends kept
    let q = p; for (let r = 0; r < 6; r++) q = q.map((c, i) => (i && i < q.length - 1 ? [(q[i - 1][0] + 2 * c[0] + q[i + 1][0]) / 4, (q[i - 1][1] + 2 * c[1] + q[i + 1][1]) / 4] : c));
    if (q.length > 8) q = q.filter((c, i) => i % 2 === 0 || i === q.length - 1);
    const g = q.map(c => gAt(c[0] / F, c[1] / F)); let a = 0;   // only where this map's own water changes: an outline that doesn't fit the map draws nothing on flat water
    for (let i = 0; i <= q.length; i++) { if (i < q.length && g[i] >= CALM) continue; if (i - a > 1) { const r = q.slice(a, i), h = g.slice(a, i); out.push({ p: r.map(c => [lat0 + c[1] * cell, lon0 + c[0] * cell]), g: h, max: Math.max(...h), nm: nmOf(r) }); } a = i + 1; } };
  // how far each cell is from its outline, nm: an arm no longer than the break is wide isn't an arm
  const half = new Float32Array(N); for (let i = 0; i < N; i++) half[i] = m[i] ? 1e6 : 0;
  for (let y = 1; y < H - 1; y++) for (let x = 1, i = y * W + 1; x < W - 1; x++, i++) if (m[i]) half[i] = Math.min(half[i - 1] + sx, half[i - W] + sy, half[i - W - 1] + sd, half[i - W + 1] + sd);
  for (let y = H - 2; y > 0; y--) for (let x = W - 2, i = y * W + x; x > 0; x--, i--) if (m[i]) half[i] = Math.min(half[i], half[i + 1] + sx, half[i + W] + sy, half[i + W + 1] + sd, half[i + W - 1] + sd);
  const seen = new Uint8Array(N);
  for (let s = 0; s < N; s++) { if (!m[s] || seen[s]) continue; const C = [s]; seen[s] = 1;
    for (let i = 0; i < C.length; i++) { const k = C[i], x = k % W, y = (k - x) / W; cost[k] = Math.pow(.22 / Math.max(.05, gAt(x / F, y / F)), 4) + .02; for (let b = 0; b < 8; b++) { const X = x + BX[b], Y = y + BY[b], q = Y * W + X; if (X >= 0 && Y >= 0 && X < W && Y < H && m[q] && !seen[q]) { seen[q] = 1; C.push(q); } } }
    const from = k => { for (const c of C) { D[c] = Infinity; prev[c] = -1; } D[k] = 0; len[k] = 0; root[k] = k; push(0, k); run(); let b = k; for (const c of C) if (len[c] > len[b]) b = c; return b; }, back = k => { const p = []; for (; k >= 0; k = prev[k]) p.push([k % W, (k - k % W) / W]); return p; };
    if (C.length < 3) { for (const c of C) m[c] = 0; continue; }   // too small to follow: the last part below
    // from end to end first, then the arms it left out, longest first (by their length: by what they cost, one patch of slow water would outweigh the break)
    const a = from(from(from(s))); let p = back(a); add(p); let left = 60;
    while (left--) { for (const c of p) { const k = c[1] * W + c[0]; D[k] = 0; len[k] = 0; root[k] = k; prev[k] = -1; push(0, k); } run(); const arm = c => len[c] - Math.min(20, half[root[c]]) * 1.5; let b = -1; for (const c of C) if (D[c] > 0 && (b < 0 || arm(c) > arm(b))) b = c; if (b < 0) break; p = back(b); const e = p[p.length - 1]; if (nmOf(p) - Math.min(20, half[e[1] * W + e[0]]) * 1.5 < FORK) break; add(p); } }
  // an outline too thin to hold a cell still gets its line: from one end to the other
  for (const r of rings) {
    let A = 0, P = 0; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { A += r[j][0] * r[i][1] - r[i][0] * r[j][1]; P += Math.hypot(r[i][0] - r[j][0], r[i][1] - r[j][1]); } if (Math.abs(A) > P) continue;   // (wider than a cell: it held one, or it goes around water)
    if (r.some((q, i) => { const c = r[(i + (r.length >> 1)) % r.length], X = Math.round((q[0] + c[0]) / 2), Y = Math.round((q[1] + c[1]) / 2); for (let y = Y - 1; y <= Y + 1; y++) for (let x = X - 1; x <= X + 1; x++) if (x >= 0 && y >= 0 && x < W && y < H && m[y * W + x]) return true; return false; })) continue;
    const far = c => r.reduce((z, q) => (Math.hypot(q[0] - c[0], q[1] - c[1]) > Math.hypot(z[0] - c[0], z[1] - c[1]) ? q : z), c), a = far(far(r[0])), b = far(a); if (a !== b) add([a, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], b]); }
  return out.sort((x, y) => y.max - x.max);
}
self.SFCWater = { fine, sheet, inland, reading, halved, paint, level, steepness, breakLines, nearField, matching };
})();
