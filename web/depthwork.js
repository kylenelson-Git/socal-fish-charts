/* SCB · SoCal Bight: depth tiles drawn in the background (v0.9.12), so the map keeps moving while they're worked out.
   The page sends a tile's depth grid and what to draw; relief.js draws it and depth.js finds its contour lines (the same code
   the page runs when it has no worker), and the pixels and lines go back; the page strokes the lines and places the labels. The Relief colors come once and again only when they change (Fit colors, color-blind safe colors). */
self.window = self; self.document = { baseURI: self.location.href };   // depth.js is written for the page
importScripts('depth.js', 'relief.js');
let LUT = null, LV = -1;
// pictures (v0.10.1): the rock, kelp and land-photo tiles, fetched, decoded and read here instead of on the page
const PICS = typeof OffscreenCanvas === 'function' && typeof createImageBitmap === 'function';
const pic = url => fetch(url, { mode: 'cors' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); }).then(b => createImageBitmap(b));
const board = W => { const oc = new OffscreenCanvas(W, W), x = oc.getContext('2d', { willReadFrequently: true }); if (!x || !x.getImageData) throw new Error('no 2D'); return x; };
// what is on a board, once; the board is handed back at once (left to the phone's own cleaning they pile up, a megabyte or more each, until the page is closed for using too much)
const read = (x, W) => { const d = x.getImageData(0, 0, W, W).data; x.canvas.width = x.canvas.height = 0; return d; };
async function picJob(j) {
  if (!PICS) throw new Error('no OffscreenCanvas');
  const R = self.SFCRelief;
  if (j.kind === 'rock') {
    const im = await pic(j.url), x = board(j.W); x.imageSmoothingEnabled = true; x.filter = j.blur;
    x.drawImage(im, j.ox, j.oy, j.part, j.part, 0, 0, j.W, j.W); if (im.close) im.close();
    return R.rockDots(read(x, j.W), j.W, j.gx0, j.gy0, j.dpr);
  }
  if (j.kind === 'kelp') {
    const ims = await Promise.all(j.parts.map(p => pic(p.url).catch(() => null))), x = board(j.W); x.imageSmoothingEnabled = true; if (j.blur) x.filter = j.blur;
    j.parts.forEach((p, i) => { if (ims[i]) { x.drawImage(ims[i], p.sx, p.sy, p.sw, p.sw, p.dx, p.dy, p.dw, p.dw); if (ims[i].close) ims[i].close(); } });
    return R.kelpMat(read(x, j.W), j.W, j.gx0, j.gy0, j.P, j.PN);
  }
  if (j.kind === 'water') {   // a tile of temperature or water color with the bottom's light in it: the page sends the picture it already has
    const x = board(j.W); x.drawImage(j.im, 0, 0, j.W, j.W); if (j.im.close) j.im.close();
    const r = self.SFCWater.reading(read(x, j.W), j.W, j.gray, j.wrong); if (!r) return null; return { px: self.SFCWater.paint({ ...j, light: r.light, sea: j.shore ? r.sea : null, out: new Uint8ClampedArray(j.W * j.W * 4) }), cs: j.W > 256 ? self.SFCWater.halved(r, j.W) : r };
  }
  if (j.kind === 'land') {
    const im = await pic(j.url), x = board(256); x.drawImage(im, 0, 0, 256, 256); if (im.close) im.close();
    return R.landMask(read(x, 256), j.land);
  }
  throw new Error('kind ' + j.kind);
}
onmessage = async e => {
  const m = e.data;
  if (m.lut) { LUT = m.lut; LV = m.lv; }
  if (!m.job) return;
  if (m.job.kind === 'breaks') {   // the break lines (relief.js): plain numbers back, no picture
    let cs = null, err = null; try { cs = self.SFCWater.breakLines(m.job); } catch (x) { err = String((x && x.message) || x); }
    postMessage({ id: m.id, px: null, cs, err }); return;
  }
  if (m.job.kind) {   // a picture: one at a time per worker (the page doesn't send another until this one is back)
    let px = null, cs = null, err = null; try { px = await picJob(m.job); if (px && px.px) ({ px, cs } = px); } catch (x) { err = String((x && x.message) || x); }
    postMessage({ id: m.id, px, cs, err }, px ? [px.buffer] : []); return;
  }
  let px = null, cs = null, err = null;
  try {
    if (m.job.relief && m.job.lv !== LV) throw new Error('Relief colors out of step');
    px = self.SFCRelief.paint({ ...m.job, lut: LUT });   // null: nothing to fill (contour lines only)
    if (m.job.want && m.job.want.length) cs = self.SFCDepth.contours(m.job.g, m.job.want);   // the lines; the page draws them and their labels
  } catch (x) { err = String((x && x.message) || x); }
  postMessage({ id: m.id, px, cs, err }, px ? [px.buffer] : []);
};
