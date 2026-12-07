/* SCB · SoCal Bight: the depth layer's picture for one map tile (v0.9.12): Relief (smoothed depths, hillshade, depth colors),
   Depth colors, the shallow-water warning, the depth band, rock texture and steep edges. Pure arithmetic on the 258×258
   depth grid, no page or map: the page runs it in a background worker (depthwork.js) so zooming doesn't freeze the screen, and
   runs this same code itself where there's no worker, so both give the same pixels.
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
