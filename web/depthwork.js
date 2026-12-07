/* SCB · SoCal Bight: depth tiles drawn in the background (v0.9.12), so the map keeps moving while they're worked out.
   The page sends a tile's depth grid and what to draw; relief.js draws it and depth.js finds its contour lines (the same code
   the page runs when it has no worker), and the pixels and lines go back; the page strokes the lines and places the labels. The Relief colors come once and again only when they change (Fit colors, color-blind safe colors). */
self.window = self; self.document = { baseURI: self.location.href };   // depth.js is written for the page
importScripts('depth.js', 'relief.js');
let LUT = null, LV = -1;
onmessage = e => {
  const m = e.data;
  if (m.lut) { LUT = m.lut; LV = m.lv; }
  if (!m.job) return;
  let px = null, cs = null, err = null;
  try {
    if (m.job.relief && m.job.lv !== LV) throw new Error('Relief colors out of step');
    px = self.SFCRelief.paint({ ...m.job, lut: LUT });   // null: nothing to fill (contour lines only)
    if (m.job.want && m.job.want.length) cs = self.SFCDepth.contours(m.job.g, m.job.want);   // the lines; the page draws them and their labels
  } catch (x) { err = String((x && x.message) || x); }
  postMessage({ id: m.id, px, cs, err }, px ? [px.buffer] : []);
};
