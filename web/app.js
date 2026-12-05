/* SoCal Fish Charts v0.2 — Leaflet app.
   Data: data/app.json (rebuilt daily), data/spots.json; live NOAA chart, relief, depth (depth.js) and tide services. */
(() => {
'use strict';
const VERSION = '0.2';
const CFG = {
  paywall: false,                 // turn on when subscriptions go live
  showPrivateSpots: false,        // private marks never ship in the public app
  start: { lat: 33.22, lon: -117.78, z: 9 },
  bounds: [[31.9, -120.3], [34.1, -116.7]],
  chart: 'https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/MapServer/exts/MaritimeChartService/MapServer/export',
  relief: 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic_hillshade/ImageServer/exportImage',
  dem: 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer',
  tideApi: 'https://api.tidesandcurrents.noaa.gov/api/prod/datagetter',
  // nearest NOAA tide-prediction station to each harbor
  tides: { 'Dana Point Harbor': ['TWC0419', 'San Clemente'], 'Oceanside Harbor': ['TWC0419', 'San Clemente'],
    'Mission Bay': ['TWC0413', 'Quivira Basin, Mission Bay'], 'Point Loma': ['TWC0405', 'Point Loma'] },
};
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const store = {
  get(k, d) { try { const v = localStorage.getItem('sfc.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { if (v == null) localStorage.removeItem('sfc.' + k); else localStorage.setItem('sfc.' + k, JSON.stringify(v)); return true; } catch (e) { return false; } },
};
const toast = (msg, ms = 2600) => { const t = $('#toast'); t.textContent = msg; t.hidden = false; clearTimeout(toast.h); if (ms) toast.h = setTimeout(() => { t.hidden = true; }, ms); };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const lab = s => `${MON[+s.slice(5, 7) - 1]} ${+s.slice(8, 10)}`;
const dmStr = (v, pos, neg, sp = ' ') => { const a = Math.abs(v), d = Math.floor(a), m = (a - d) * 60; return `${d}°${sp}${m.toFixed(3).padStart(6, '0')}′${sp}${v >= 0 ? pos : neg}`; };
const gps = ll => `${dmStr(ll.lat, 'N', 'S')} · ${dmStr(ll.lng, 'E', 'W')}`;
const gpsC = ll => `${dmStr(ll.lat, 'N', 'S', '')} ${dmStr(ll.lng, 'E', 'W', '')}`;
const nmBetween = (a, b) => map.distance(a, b) / 1852;
const bearing = (a, b) => { const r = Math.PI / 180, y = Math.sin((b.lng - a.lng) * r) * Math.cos(b.lat * r), x = Math.cos(a.lat * r) * Math.sin(b.lat * r) - Math.sin(a.lat * r) * Math.cos(b.lat * r) * Math.cos((b.lng - a.lng) * r); return (Math.atan2(y, x) / r + 360) % 360; };
const brg3 = v => String((Math.round(v) % 360 + 360) % 360).padStart(3, '0');
const fmtDur = sec => { const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = Math.floor(sec % 60); return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`; };
const fmtHM = hours => { if (!Number.isFinite(hours)) return '—'; const m = Math.round(hours * 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`; };
function download(name, text, type) { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000); }
const gpxWrap = body => `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="SoCal Fish Charts" xmlns="http://www.topografix.com/GPX/1/1">\n${body}\n</gpx>\n`;
const fileSafe = s => String(s).replace(/[^\w.-]+/g, '-').replace(/^-+|-+$/g, '').toLowerCase() || 'export';

// ---------- Pacific time helpers ----------
const TZ = 'America/Los_Angeles';
const fmtClock = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit', timeZone: TZ });
const fmtStamp = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: TZ });
const partsFmt = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
const laParts = d => { const o = {}; for (const p of partsFmt.formatToParts(d)) o[p.type] = p.value; return o; };
const laDay = d => { const p = laParts(d); return `${p.year}-${p.month}-${p.day}`; };
const laMin = d => { const p = laParts(d); return (+p.hour % 24) * 60 + +p.minute; };
const clock12 = hhmm => { const [h, m] = hhmm.split(':').map(Number); return `${(h % 12) || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`; };
const WEEKDAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

// ---------- packed grids (same encoding as the pipeline) ----------
function unpack(s) {
  const i = s.indexOf(':'), t = s.slice(0, i), b = atob(s.slice(i + 1)), u = new Uint8Array(b.length);
  for (let k = 0; k < b.length; k++) u[k] = b.charCodeAt(k);
  if (t === 'i16') return new Int16Array(u.buffer); if (t === 'i8') return new Int8Array(u.buffer); if (t === 'u8') return u;
  const o = new Int16Array(u.length);
  for (let k = 0; k < u.length; k++) { const v = u[k]; o[k] = t === 'g8' ? v * 10 : v === 255 ? -9999 : t === 't8' ? 5500 + 10 * v : Math.round((v / 60 - 2) * 1000); }
  return o;
}
let G = null;
function sampler(arr, scale, floor = -9000) {
  return (lat, lon) => {
    const x = (lon - G.lon0) / G.res, y = (lat - G.lat0) / G.res;
    if (!(x >= 0 && y >= 0 && x <= G.nx - 1 && y <= G.ny - 1)) return null;
    const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, i1 = Math.min(i + 1, G.nx - 1), j1 = Math.min(j + 1, G.ny - 1);
    let s = 0, w = 0;
    const add = (ii, jj, ww) => { const v = arr[jj * G.nx + ii]; if (v > floor && ww > 0) { s += v * ww; w += ww; } };
    add(i, j, (1 - fx) * (1 - fy)); add(i1, j, fx * (1 - fy)); add(i, j1, (1 - fx) * fy); add(i1, j1, fx * fy);
    return w > 0.35 ? s / w / scale : null;
  };
}

// ---------- color ramps ----------
const ramp = stops => { const lut = new Uint8ClampedArray(256 * 3);
  for (let k = 0; k < 256; k++) { const t = k / 255; let a = stops[0], b = stops[stops.length - 1];
    for (let q = 0; q < stops.length - 1; q++) if (t >= stops[q][0] && t <= stops[q + 1][0]) { a = stops[q]; b = stops[q + 1]; break; }
    const f = b[0] === a[0] ? 0 : (t - a[0]) / (b[0] - a[0]);
    for (let c = 0; c < 3; c++) lut[k * 3 + c] = a[1][c] + (b[1][c] - a[1][c]) * f; }
  return lut; };
const hex = h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
const SST = ramp([[0, hex('#2a0b6e')], [.14, hex('#1d3fb8')], [.3, hex('#1e9be0')], [.44, hex('#2cd2b4')], [.58, hex('#8fe04d')], [.7, hex('#f3e04a')], [.83, hex('#f59a38')], [1, hex('#d4233d')]]);
const CHL = ramp([[0, hex('#1b3a9b')], [.25, hex('#1a9cc6')], [.45, hex('#20b089')], [.65, hex('#9fcb3a')], [.82, hex('#d9b03a')], [1, hex('#93531f')]]);
const cssRamp = lut => `linear-gradient(90deg, ${[0, 32, 64, 96, 128, 160, 192, 224, 255].map(k => `rgb(${lut[k * 3]},${lut[k * 3 + 1]},${lut[k * 3 + 2]})`).join(',')})`;

// ---------- map ----------
const map = L.map('map', { zoomControl: false, minZoom: 7, maxZoom: 17, maxBounds: CFG.bounds, maxBoundsViscosity: .7, worldCopyJump: false })
  .setView([CFG.start.lat, CFG.start.lon], CFG.start.z);
L.control.zoom({ position: 'topright' }).addTo(map);
L.control.scale({ position: 'bottomleft', metric: false, imperial: true, maxWidth: 110 }).addTo(map);
map.attributionControl.setPrefix(false);
for (const [n, z] of [['relief', 200], ['chart', 250], ['water', 350], ['depth', 380], ['cur', 400], ['lines', 420], ['trk', 600], ['marks', 610]]) map.createPane(n).style.zIndex = z;
for (const n of ['water', 'depth', 'cur']) map.getPane(n).style.pointerEvents = 'none';

// NOAA's services render each tile on request: we ask for the tile's exact Web Mercator box, at the screen's pixel density.
const DPR = Math.min(2, Math.max(1, Math.round(window.devicePixelRatio || 1)));
const RR = encodeURIComponent(JSON.stringify({ rasterFunction: 'ColorHillshade' }));
const ExportLayer = L.TileLayer.extend({
  getTileUrl(c) {
    const s = this.getTileSize(), nw = L.point(c.x * s.x, c.y * s.y), se = nw.add(s), o = this.options;
    const a = L.CRS.EPSG3857.project(map.unproject(nw, c.z)), b = L.CRS.EPSG3857.project(map.unproject(se, c.z));
    return `${o.base}?bbox=${a.x.toFixed(1)},${b.y.toFixed(1)},${b.x.toFixed(1)},${a.y.toFixed(1)}&bboxSR=3857&imageSR=3857`
      + `&size=${s.x * DPR},${s.y * DPR}${o.dpi ? `&dpi=${96 * DPR}` : ''}&format=png${o.extra || ''}&f=image`;
  },
});
// crossOrigin: NOAA allows CORS, and CORS responses (unlike opaque ones) cost the offline cache only their real size
const relief = new ExportLayer('', { base: CFG.relief, extra: '&renderingRule=' + RR, pane: 'relief', tileSize: 256, maxZoom: 17, maxNativeZoom: 16, crossOrigin: true, attribution: 'Relief and depths: NOAA NCEI' });
const chart = new ExportLayer('', { base: CFG.chart, dpi: true, pane: 'chart', tileSize: 512, maxZoom: 17, maxNativeZoom: 17, crossOrigin: true, attribution: 'Chart: NOAA Office of Coast Survey · not for navigation' });
relief.addTo(map); chart.addTo(map);

// ---------- state ----------
const S = Object.assign({ mode: 'gray', tone: 'gray', contrast: 1.5, chartOp: .7, ov: 'temp', ovOp: .8, stretch: true,
  breaks: true, iso: false, fm: true, spots: true, buoys: true, marks: true, port: 0, preset: null,
  dBand: false, dMin: 20, dMax: 80, dShallow: false, dShallowFt: 10, dCont: 'auto', cross: false, speed: 20, cur: 'off' }, store.get('state', {}));
const save = () => store.set('state', S);
let D = null, temp = null, chlNow = null, chlAge = null, depth = null, SP = { spots: [], ports: [] };
let range = [60, 75];

// ---------- water overlay (drawn per tile in Web Mercator, so it lines up with the chart at every zoom) ----------
const Water = L.GridLayer.extend({
  createTile(c) {
    const t = document.createElement('canvas'), s = this.getTileSize(); t.width = s.x; t.height = s.y;
    if (!D || S.ov === 'none') return t;
    const ctx = t.getContext('2d'), img = ctx.createImageData(s.x, s.y), px = img.data, n = 256 * Math.pow(2, c.z);
    const lons = new Float64Array(s.x), lats = new Float64Array(s.y);
    for (let x = 0; x < s.x; x++) lons[x] = (c.x * s.x + x + .5) / n * 360 - 180;
    for (let y = 0; y < s.y; y++) { const m = Math.PI * (1 - 2 * (c.y * s.y + y + .5) / n); lats[y] = Math.atan(Math.sinh(m)) * 180 / Math.PI; }
    const f = S.ov === 'chl' ? chlNow : temp, lut = S.ov === 'chl' ? CHL : SST;
    const [lo, hi] = S.ov === 'chl' ? D.chl.range : range, span = hi - lo || 1;
    for (let y = 0; y < s.y; y++) for (let x = 0; x < s.x; x++) {
      const v = f(lats[y], lons[x]); if (v == null) continue;
      const k = Math.max(0, Math.min(255, Math.round((v - lo) / span * 255))), p = (y * s.x + x) * 4;
      px[p] = lut[k * 3]; px[p + 1] = lut[k * 3 + 1]; px[p + 2] = lut[k * 3 + 2]; px[p + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    // cut the land out with the coastline (even-odd, so bays stay open)
    const ox = c.x * s.x, oy = c.y * s.y, pt = q => map.project([q[1], q[0]], c.z);
    ctx.globalCompositeOperation = 'destination-out'; ctx.beginPath();
    for (const ring of [D.land, ...D.rings]) { ring.forEach((q, k) => { const p = pt(q); k ? ctx.lineTo(p.x - ox, p.y - oy) : ctx.moveTo(p.x - ox, p.y - oy); }); ctx.closePath(); }
    ctx.fill('evenodd'); ctx.globalCompositeOperation = 'source-over';
    return t;
  },
});
const water = new Water({ pane: 'water', opacity: S.ovOp, maxZoom: 17, attribution: 'Water: NOAA CoastWatch, NASA JPL, NDBC/CDIP · Copernicus Sentinel-3' });

// ---------- depth highlight, shallow water and fine contours (from NOAA's depth survey, per tile) ----------
const DL = window.SFCDepth;
const BAND = [196, 255, 24, 118], SHALLOW = [255, 64, 40, 128];   // RGBA (alpha out of 255)
const shadeCv = document.createElement('canvas'); shadeCv.width = shadeCv.height = 256;
const shadeCtx = shadeCv.getContext('2d');
function contourStep(z) {
  if (S.dCont === 'off') return 0;
  if (S.dCont === 'auto') return S.mode !== 'gray' ? 0 : z >= 15 ? 5 : z === 14 ? 10 : z === 13 ? 20 : z === 12 ? 30 : z === 11 ? 60 : z === 10 ? 120 : 0;
  const minStep = z <= 9 ? 120 : z === 10 ? 60 : z === 11 ? 30 : z === 12 ? 10 : 5;     // keep zoomed-out views readable
  return Math.max(+S.dCont, minStep);
}
const FINE = 600;   // fine contours down to 600 ft; deeper water gets every 5th line
function levels(step) {
  const out = []; if (!step) return out;
  for (let f = step; f <= FINE; f += step) out.push(f);
  for (let f = Math.ceil((FINE + 1) / (5 * step)) * 5 * step; f <= 14000; f += 5 * step) out.push(f);
  return out;
}
const depthWanted = () => S.dBand || S.dShallow || (S.dCont !== 'off' && !(S.dCont === 'auto' && S.mode !== 'gray'));
function drawDepth(t, g, z) {
  const ctx = t.getContext('2d'); ctx.setTransform(DPR, 0, 0, DPR, 0, 0); ctx.clearRect(0, 0, 256, 256);
  const temps = S.mode === 'temps', dark = S.tone === 'dark' && S.mode !== 'chart';
  const lo = Math.min(S.dMin, S.dMax), hi = Math.max(S.dMin, S.dMax);
  if (!temps && (S.dBand || S.dShallow)) {
    const img = shadeCtx.createImageData(256, 256), px = img.data, sh = S.dShallowFt;
    let any = false;
    for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) {
      const d = DL.sample(g, x + .5, y + .5); if (d == null || d <= 0) continue;
      const col = S.dShallow && d < sh ? SHALLOW : S.dBand && d >= lo && d <= hi ? BAND : null; if (!col) continue;
      const p = (y * 256 + x) * 4; px[p] = col[0]; px[p + 1] = col[1]; px[p + 2] = col[2]; px[p + 3] = col[3]; any = true;
    }
    if (any) { shadeCtx.putImageData(img, 0, 0); ctx.imageSmoothingEnabled = true; ctx.drawImage(shadeCv, 0, 0, 256, 256); }
  }
  const step = contourStep(z), lv = levels(step), edges = S.dBand ? [lo, hi].filter(v => v > 0) : [];
  const want = [...new Set(lv.concat(edges))].sort((a, b) => a - b);
  if (!want.length) return;
  const cs = DL.contours(g, want), isIdx = ft => step > 0 && ft <= FINE && ft % (5 * step) === 0;
  const stroke = (list, width, color) => { if (!list.length) return; ctx.beginPath();
    for (const l of list) { ctx.moveTo(l[0][0], l[0][1]); for (let i = 1; i < l.length; i++) ctx.lineTo(l[i][0], l[i][1]); }
    ctx.lineWidth = width; ctx.strokeStyle = color; ctx.stroke(); };
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  const norm = [], idx = [], band = [];
  for (const c of cs) {
    if (lv.includes(c.ft)) (isIdx(c.ft) ? idx : norm).push(...c.lines);
    if (edges.includes(c.ft)) band.push(...c.lines);
  }
  const ink = temps ? 'rgba(255,255,255,' : dark ? 'rgba(226,238,250,' : 'rgba(8,28,48,';
  stroke(norm, .75, ink + (temps ? '.7)' : '.55)')); stroke(idx, 1.4, ink + '.9)');
  if (band.length) { if (temps) { stroke(band, 4.2, 'rgba(11,34,57,.75)'); stroke(band, 2.2, '#c8ff00'); } else stroke(band, 1.1, dark ? '#d8ff4a' : 'rgba(70,98,0,.95)'); }
  // depth labels along the lines (index lines first; others when lines are sparse)
  if (!step || z < 11) return;
  ctx.font = '600 10.5px system-ui, -apple-system, "Segoe UI", sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  const halo = temps || dark ? 'rgba(10,22,36,.85)' : 'rgba(255,255,255,.92)', txt = temps || dark ? '#fff' : '#0b2239';
  const placed = [], labelAll = step >= 20 || z >= 15;
  const order = cs.filter(c => lv.includes(c.ft) && ((labelAll && c.ft <= FINE) || isIdx(c.ft) || (c.ft > FINE && c.ft % (10 * step) === 0))).sort((a, b) => isIdx(b.ft) - isIdx(a.ft));
  for (const c of order) for (const l of c.lines) {
    let total = 0; const cum = [0];
    for (let i = 1; i < l.length; i++) { total += Math.hypot(l[i][0] - l[i - 1][0], l[i][1] - l[i - 1][1]); cum.push(total); }
    if (total < 60) continue;
    const s = String(c.ft), r = ctx.measureText(s).width / 2 + 5;
    for (const f of [.5, .3, .7]) {
      const target = total * f; let i = 1; while (i < cum.length - 1 && cum[i] < target) i++;
      const a = l[i - 1], b = l[i], u = (target - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1);
      const x = a[0] + (b[0] - a[0]) * u, y = a[1] + (b[1] - a[1]) * u;
      if (x < r + 2 || x > 254 - r || y < 9 || y > 247) continue;
      if (placed.some(p => Math.hypot(p[0] - x, p[1] - y) < p[2] + r)) continue;
      const p0 = l[Math.max(0, i - 4)], p1 = l[Math.min(l.length - 1, i + 3)];
      let ang = Math.atan2(p1[1] - p0[1], p1[0] - p0[0]); if (ang > Math.PI / 2) ang -= Math.PI; if (ang < -Math.PI / 2) ang += Math.PI;
      ctx.save(); ctx.translate(x, y); ctx.rotate(ang);
      ctx.lineWidth = 3.2; ctx.strokeStyle = halo; ctx.strokeText(s, 0, 0); ctx.fillStyle = txt; ctx.fillText(s, 0, 0); ctx.restore();
      placed.push([x, y, r]); break;
    }
  }
}
const DepthLayer = L.GridLayer.extend({
  createTile(c, done) {
    const t = document.createElement('canvas'); t.width = t.height = 256 * DPR;
    DL.get(c.z, c.x, c.y).then(g => { try { drawDepth(t, g, c.z); } catch (e) { console.error(e); } done(null, t); }, () => done(null, t));
    return t;
  },
});
const depthL = new DepthLayer({ pane: 'depth', minZoom: 9, maxZoom: 17, maxNativeZoom: 16, tileSize: 256, keepBuffer: 1 });
// depth in feet at a point (positive down, negative on land); null = no data; undefined = that tile isn't loaded yet
function depthAt(ll) {
  const z0 = Math.max(9, Math.min(16, Math.round(map.getZoom())));
  for (let z = z0; z >= 9; z--) {
    const p = map.project(ll, z), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256), g = DL.peek(z, tx, ty);
    if (g) return DL.sample(g, p.x - tx * 256, p.y - ty * 256);
  }
  return undefined;
}
function fetchDepth(ll) {
  const z = Math.max(9, Math.min(16, Math.round(map.getZoom()))), p = map.project(ll, z), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256);
  return DL.get(z, tx, ty).then(g => DL.sample(g, p.x - tx * 256, p.y - ty * 256));
}
const ftText = ft => ft == null ? '—' : ft <= 0 ? 'land or dry' : `${Math.round(ft)} ft · ${(ft / 6).toFixed(ft < 60 ? 1 : 0)} fm`;

// ---------- surface current from NOAA/Scripps HF radar (data/currents.json, refreshed every 3 hours) ----------
// "now" = newest 3 hours; "day" = 25-hour average. Uphill = up the coast toward LA (about 330°T), downhill = toward Mexico.
let C = null;
function setCurrents(c) { C = c; C.G = c.grids.map(g => ({ ...g, NU: unpack(g.nu), NV: unpack(g.nv), DU: unpack(g.du), DV: unpack(g.dv) })); }
function gridSample(g, which, lat, lon) {   // bilinear, skipping empty cells
  const U = which === 'now' ? g.NU : g.DU, V = which === 'now' ? g.NV : g.DV;
  const x = (lon - g.lon0) / g.dlon, y = (lat - g.lat0) / g.dlat;
  const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j; let su = 0, sv = 0, w = 0;
  for (const [ii, jj, ww] of [[i, j, (1 - fx) * (1 - fy)], [i + 1, j, fx * (1 - fy)], [i, j + 1, (1 - fx) * fy], [i + 1, j + 1, fx * fy]]) {
    if (ii < 0 || jj < 0 || ii >= g.nx || jj >= g.ny || ww <= 0) continue;
    const k = jj * g.nx + ii; if (U[k] === -128) continue; su += U[k] * ww; sv += V[k] * ww; w += ww;
  }
  return w >= .3 ? { u: su / w / 100, v: sv / w / 100, g: g.name } : null;
}
function curAt(lat, lon, which = 'now', reach = 2) {
  if (!C) return null;
  for (const g of C.G) {
    const U = which === 'now' ? g.NU : g.DU, V = which === 'now' ? g.NV : g.DV;
    const x = (lon - g.lon0) / g.dlon, y = (lat - g.lat0) / g.dlat;
    if (x < -reach || y < -reach || x > g.nx - 1 + reach || y > g.ny - 1 + reach) continue;
    const s = gridSample(g, which, lat, lon); if (s) return s;
    let best = null;   // radar gaps right at the coast: use the nearest cell with data
    for (let dj = -reach; dj <= reach; dj++) for (let di = -reach; di <= reach; di++) {
      const ii = Math.round(x) + di, jj = Math.round(y) + dj; if (ii < 0 || jj < 0 || ii >= g.nx || jj >= g.ny) continue;
      const k = jj * g.nx + ii; if (U[k] === -128) continue; const d2 = di * di + dj * dj; if (!best || d2 < best.d2) best = { d2, u: U[k] / 100, v: V[k] / 100 };
    }
    if (best) return { u: best.u, v: best.v, g: g.name, near: true };
  }
  return null;
}
const COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
function curDesc(c) {
  if (!c) return null;
  const kn = Math.hypot(c.u, c.v) * 1.94384, dir = (Math.atan2(c.u, c.v) * 180 / Math.PI + 360) % 360;
  const a = (C.uphill || 330) * Math.PI / 180, along = (c.u * Math.sin(a) + c.v * Math.cos(a)) * 1.94384;
  let word = kn < .1 ? 'Slack' : Math.abs(along) < .1 ? 'Cross-current' : `${Math.abs(along) < .35 * kn ? 'Slight ' : ''}${along > 0 ? 'uphill' : 'downhill'}`;
  word = word[0].toUpperCase() + word.slice(1);
  return { kn, dir, along, word, comp: COMPASS[Math.round(dir / 22.5) % 16] };
}
const curLine = d => !d ? 'no radar reading here' : d.word === 'Slack' ? 'Slack (under 0.1 kn)' : `${d.word} · ${d.kn.toFixed(1)} kn toward ${d.comp} (${brg3(d.dir)}°T)`;
const curShort = d => !d ? '' : d.word === 'Slack' ? 'slack' : `${d.word.toLowerCase()} ${d.kn.toFixed(1)} kn`;
const curWhen = () => { if (!C || !C.G.length) return ''; const e = new Date(C.G[0].nowEnd.replace('Z', ':00Z')); return fmtClock.format(e); };
const curColor = kn => kn < .25 ? '#c4e9ff' : kn < .5 ? '#4cc3ff' : kn < .8 ? '#ffd23f' : '#ff7a3d';
function arrow(ctx, x, y, u, v) {
  const kn = Math.hypot(u, v) * 1.94384, col = curColor(kn);
  if (kn < .06) { ctx.beginPath(); ctx.arc(x, y, 2.2, 0, 7); ctx.fillStyle = 'rgba(11,34,57,.8)'; ctx.fill(); return; }
  const len = Math.min(34, 10 + kn * 26), ang = Math.atan2(-v, u), dx = Math.cos(ang) * len / 2, dy = Math.sin(ang) * len / 2;
  const tx = x + dx, ty = y + dy, hx = Math.cos(ang), hy = Math.sin(ang), h = 6.5;
  const path = () => { ctx.beginPath(); ctx.moveTo(x - dx, y - dy); ctx.lineTo(tx - hx * h * .6, ty - hy * h * .6); };
  const head = () => { ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(tx - hx * h - hy * h * .62, ty - hy * h + hx * h * .62); ctx.lineTo(tx - hx * h + hy * h * .62, ty - hy * h - hx * h * .62); ctx.closePath(); };
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  path(); ctx.lineWidth = 4.4; ctx.strokeStyle = 'rgba(11,34,57,.82)'; ctx.stroke();
  head(); ctx.lineWidth = 2.6; ctx.stroke(); ctx.fillStyle = col; ctx.fill();
  path(); ctx.lineWidth = 2.2; ctx.strokeStyle = col; ctx.stroke();
}
const CurLayer = L.GridLayer.extend({
  createTile(c) {
    const t = document.createElement('canvas'); t.width = t.height = 256 * DPR;
    if (!C || S.cur === 'off') return t;
    const ctx = t.getContext('2d'); ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    const z = c.z, ox = c.x * 256, oy = c.y * 256, nw = map.unproject([ox - 24, oy - 24], z), se = map.unproject([ox + 280, oy + 280], z);
    const g2 = C.G.find(g => g.name === '2 km'), g6 = C.G.find(g => g.name === '6 km');
    // gap: where a fine cell has no reading, fill from the coarser grid (if it has one there)
    const draw = (g, stride, skip, gap) => {
      const U = S.cur === 'now' ? g.NU : g.DU, V = S.cur === 'now' ? g.NV : g.DV;
      const i0 = Math.max(0, Math.floor((nw.lng - g.lon0) / g.dlon)), i1 = Math.min(g.nx - 1, Math.ceil((se.lng - g.lon0) / g.dlon));
      const j0 = Math.max(0, Math.floor((se.lat - g.lat0) / g.dlat)), j1 = Math.min(g.ny - 1, Math.ceil((nw.lat - g.lat0) / g.dlat));
      for (let j = Math.ceil(j0 / stride) * stride; j <= j1; j += stride) for (let i = Math.ceil(i0 / stride) * stride; i <= i1; i += stride) {
        const k = j * g.nx + i, lat = g.lat0 + j * g.dlat, lon = g.lon0 + i * g.dlon;
        if (skip && skip(lat, lon)) continue;
        let u, v;
        if (U[k] !== -128) { u = U[k] / 100; v = V[k] / 100; }
        else if (gap) {
          const dm = depth ? depth(lat, lon) : null; if (dm == null || dm < 3) continue;   // only over water
          const s = gridSample(gap, S.cur, lat, lon); if (!s) continue; u = s.u; v = s.v; }
        else continue;
        const p = map.project([lat, lon], z); arrow(ctx, p.x - ox, p.y - oy, u, v);
      }
    };
    const inside2 = (lat, lon) => g2 && lat >= g2.lat0 && lat <= g2.lat0 + (g2.ny - 1) * g2.dlat && lon >= g2.lon0 && lon <= g2.lon0 + (g2.nx - 1) * g2.dlon;
    if (z >= 11 && g2) { draw(g2, z >= 12 ? 1 : 2, null, g6); if (g6) draw(g6, 1, inside2); }
    else if (g6) draw(g6, z <= 8 ? 3 : z === 9 ? 2 : 1);
    return t;
  },
});
const curL = new CurLayer({ pane: 'cur', maxZoom: 17, tileSize: 256, attribution: 'Current: NOAA/Scripps HF radar' });
async function loadCurrents() {
  try { const c = await fetch('data/currents.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); setCurrents(c); }
  catch (e) { return; }
  $('#curBox').hidden = false; $('#curLayers').hidden = false;
  $('#curNote').textContent = `Measured by NOAA/Scripps HF radar, newest reading ${curWhen()}. The app refreshes it every 3 hours. Uphill means flowing up the coast toward LA (about ${C.uphill}°T); downhill means toward Mexico.`;
  const had = map.hasLayer(curL); apply(); if (had) curL.redraw();
  renderCurrent(); renderSpots();
}
setInterval(() => { if (document.visibilityState === 'visible') loadCurrents(); }, 30 * 60000);
function renderCurrent() {
  const port = SP.ports[S.port]; if (!C || !port) return;
  const r = 1.5 / 60, a = 240 * Math.PI / 180;   // a mile and a half outside the harbor
  const lat = port.lat + r * Math.cos(a), lon = port.lon + r * Math.sin(a) / Math.cos(port.lat * Math.PI / 180);
  const now = curDesc(curAt(lat, lon, 'now', 3)), day = curDesc(curAt(lat, lon, 'day', 3));
  $('#curHead').textContent = `Current off ${port.n}`;
  const cls = !now || now.word === 'Slack' || now.word === 'Cross-current' ? '' : now.along > 0 ? 'up' : 'down';
  $('#curNow').innerHTML = now ? `<span class="cw ${cls}">${esc(curLine(now))}</span><br><span class="fine">last 3 hours, to ${esc(curWhen())} · 24-hour average: ${esc(day ? curLine(day) : '—')}</span>` : 'No radar reading near this harbor right now.';
}

const breaks = L.layerGroup(), iso = L.layerGroup(), fm = L.layerGroup(), spotsL = L.layerGroup(), buoysL = L.layerGroup(), marksL = L.layerGroup();
const canvasR = L.canvas({ pane: 'lines', padding: .3 });

function buildLines() {
  breaks.clearLayers(); iso.clearLayers(); fm.clearLayers();
  const ll = line => line.map(p => [p[1], p[0]]);
  for (const line of D.brk) { breaks.addLayer(L.polyline(ll(line), { renderer: canvasR, color: '#ffffff', weight: 4.5, opacity: .7, interactive: false }));
    breaks.addLayer(L.polyline(ll(line), { renderer: canvasR, color: '#ff3d9a', weight: 2.4, opacity: 1, interactive: false })); }
  for (const g of D.iso || []) for (const line of g.lines) iso.addLayer(L.polyline(ll(line), { renderer: canvasR, color: '#fff', weight: Number.isInteger(g.f) ? 1.4 : .8, opacity: .75, interactive: false }));
  for (const g of D.contFm) for (const line of g.lines) {
    const fifty = g.label === 50;
    fm.addLayer(L.polyline(ll(line), { renderer: canvasR, color: fifty && S.preset === 'rockfish' ? '#ffb020' : '#13283f', weight: fifty && S.preset === 'rockfish' ? 2.6 : 1, opacity: fifty && S.preset === 'rockfish' ? .95 : .55, dashArray: g.label >= 500 ? '4 4' : null, interactive: false }));
  }
}

function buildMarkers() {
  spotsL.clearLayers(); buoysL.clearLayers();
  for (const s of visibleSpots()) {
    const m = L.circleMarker([s.lat, s.lon], { pane: 'marks', radius: 6, color: '#0b2239', weight: 2, fillColor: '#ffb020', fillOpacity: 1 });
    m.bindTooltip(esc(s.s), { className: 'lbl', direction: 'right', offset: [8, 0], permanent: map.getZoom() >= 11 });
    m.on('click', e => { L.DomEvent.stopPropagation(e); if (measuring) { addRoutePt(L.latLng(s.lat, s.lon)); return; } showReadout(L.latLng(s.lat, s.lon), s); });
    spotsL.addLayer(m);
  }
  for (const b of D.buoys.filter(b => b.f24 != null)) {
    const m = L.marker([b.lat, b.lon], { pane: 'marks', icon: L.divIcon({ className: '', html: `<div class="buoytag">${b.f24.toFixed(1)}°</div>`, iconSize: [42, 20], iconAnchor: [21, 10] }) });
    m.on('click', e => { L.DomEvent.stopPropagation(e); showReadout(L.latLng(b.lat, b.lon), null, b); });
    buoysL.addLayer(m);
  }
}
const visibleSpots = () => SP.spots.filter(s => CFG.showPrivateSpots || !s.private);

// ---------- stretch the color scale to what's on screen ----------
function computeRange() {
  if (!D) return;
  const [lo0, hi0] = D.range;
  if (!S.stretch) { range = [Math.floor(lo0), Math.ceil(hi0)]; return; }
  const b = map.getBounds(), vals = [];
  for (let lat = Math.max(b.getSouth(), G.lat0); lat <= Math.min(b.getNorth(), G.lat0 + G.res * (G.ny - 1)); lat += G.res) {
    for (let lon = Math.max(b.getWest(), G.lon0); lon <= Math.min(b.getEast(), G.lon0 + G.res * (G.nx - 1)); lon += G.res) { const v = temp(lat, lon); if (v != null) vals.push(v); }
  }
  if (vals.length < 12) { range = [Math.floor(lo0), Math.ceil(hi0)]; return; }
  vals.sort((a, b) => a - b);
  let lo = vals[Math.floor(vals.length * .02)], hi = vals[Math.ceil(vals.length * .98) - 1];
  lo = Math.floor(lo * 2) / 2; hi = Math.ceil(hi * 2) / 2; if (hi - lo < 2) { const m = (hi + lo) / 2; lo = m - 1; hi = m + 1; }
  range = [lo, hi];
}
function legend() {
  const el = $('#legend'), parts = [];
  if (D && S.mode === 'temps' && S.ov === 'chl') { const [a, b] = D.chl.range; parts.push(`<div>Water color, mg/m³ chlorophyll</div><div class="bar" style="background:${cssRamp(CHL)}"></div><div class="ends"><span>${(10 ** a).toFixed(2)} clear</span><span>${(10 ** b).toFixed(1)} green</span></div>`); }
  else if (D && S.mode === 'temps' && S.ov === 'temp') parts.push(`<div>Water temperature, °F</div><div class="bar" style="background:${cssRamp(SST)}"></div><div class="ends"><span>${range[0].toFixed(1)}</span><span>${range[1].toFixed(1)}</span></div>`);
  const lo = Math.min(S.dMin, S.dMax), hi = Math.max(S.dMin, S.dMax);
  if (S.dBand) parts.push(`<div class="lg"><i style="background:${S.mode === 'temps' ? '#c8ff00' : 'rgba(196,255,24,.75)'}"></i>${lo}–${hi} ft${S.mode === 'temps' ? ' (edges)' : ''}</div>`);
  if (S.dShallow && S.mode !== 'temps') parts.push(`<div class="lg"><i style="background:rgba(255,64,40,.75)"></i>under ${S.dShallowFt} ft</div>`);
  if (C && S.cur !== 'off') parts.push(`<div class="lg cur">Current ${S.cur === 'now' ? 'now' : '24 h avg'}: <b style="color:#4cc3ff">▲</b>&lt;.5 <b style="color:#ffd23f">▲</b>.5–.8 <b style="color:#ff7a3d">▲</b>.8+ kn</div>`);
  el.innerHTML = parts.join(''); el.hidden = !parts.length;
}
let rt = null;
map.on('moveend', () => { if (!D || !S.stretch || S.ov !== 'temp') return; clearTimeout(rt); rt = setTimeout(() => { const o = range.join(); computeRange(); if (range.join() !== o) { water.redraw(); legend(); } }, 250); });
map.on('zoomend', () => { if (D && S.spots) buildMarkers(); });

// ---------- apply settings ----------
let depthSig = '', curSig = '';
function apply() {
  const rp = map.getPane('relief');
  rp.classList.toggle('gray', S.tone === 'gray'); rp.classList.toggle('dark', S.tone === 'dark');
  rp.style.setProperty('--c', S.contrast);
  const cp = map.getPane('chart'), over = S.mode !== 'chart';
  cp.classList.toggle('blend', over && S.tone !== 'dark'); cp.classList.toggle('blend-dark', over && S.tone === 'dark');
  const showRelief = S.mode !== 'chart';
  if (showRelief && !map.hasLayer(relief)) relief.addTo(map); if (!showRelief && map.hasLayer(relief)) map.removeLayer(relief);
  chart.setOpacity(S.mode === 'chart' ? 1 : S.chartOp);
  const wantWater = S.mode === 'temps' && S.ov !== 'none';
  if (wantWater && !map.hasLayer(water)) water.addTo(map); if (!wantWater && map.hasLayer(water)) map.removeLayer(water);
  water.setOpacity(S.ovOp);
  const wantDepth = depthWanted(), sig = [S.mode, S.tone, S.dBand, S.dMin, S.dMax, S.dShallow, S.dShallowFt, S.dCont].join();
  if (wantDepth && !map.hasLayer(depthL)) { depthL.addTo(map); depthSig = sig; }
  if (!wantDepth && map.hasLayer(depthL)) map.removeLayer(depthL);
  if (wantDepth && sig !== depthSig) { depthSig = sig; depthL.redraw(); }
  const wantCur = !!C && S.cur !== 'off';
  if (wantCur && !map.hasLayer(curL)) { curL.addTo(map); curSig = S.cur; }
  if (!wantCur && map.hasLayer(curL)) map.removeLayer(curL);
  if (wantCur && S.cur !== curSig) { curSig = S.cur; curL.redraw(); }
  $$('#curMode button').forEach(b => b.classList.toggle('on', b.dataset.cur === S.cur));
  for (const [layer, on] of [[breaks, S.breaks && S.mode === 'temps'], [iso, S.iso && S.mode === 'temps'], [fm, S.fm && S.mode !== 'chart'], [spotsL, S.spots], [buoysL, S.buoys], [marksL, S.marks], [savedL, S.marks]]) {
    if (on && !map.hasLayer(layer)) layer.addTo(map); if (!on && map.hasLayer(layer)) map.removeLayer(layer);
  }
  $$('#modes button').forEach(b => b.classList.toggle('on', b.dataset.mode === S.mode));
  $$('#tones button').forEach(b => b.classList.toggle('on', b.dataset.tone === S.tone));
  $$('#overlays button').forEach(b => b.classList.toggle('on', b.dataset.ov === S.ov));
  $$('#presets button').forEach(b => b.classList.toggle('on', b.dataset.preset === S.preset));
  $$('#dCont button').forEach(b => b.classList.toggle('on', b.dataset.c === String(S.dCont)));
  $$('#dQuick button').forEach(b => b.classList.toggle('on', S.dBand && b.dataset.r === `${S.dMin},${S.dMax}`));
  $('#contrast').value = S.contrast; $('#contrastOut').textContent = `${(+S.contrast).toFixed(1)}×`;
  $('#chartOp').value = S.chartOp; $('#chartOpOut').textContent = `${Math.round(S.chartOp * 100)}%`;
  $('#ovOp').value = S.ovOp; $('#ovOpOut').textContent = `${Math.round(S.ovOp * 100)}%`;
  $('#stretch').checked = S.stretch;
  for (const [id, k] of [['lBreaks', 'breaks'], ['lIso', 'iso'], ['lFm', 'fm'], ['lSpots', 'spots'], ['lBuoys', 'buoys'], ['lMarks', 'marks'], ['dBand', 'dBand'], ['dShallow', 'dShallow']]) $('#' + id).checked = S[k];
  for (const k of ['dMin', 'dMax', 'dShallowFt']) if (document.activeElement !== $('#' + k)) $('#' + k).value = S[k];
  $('#btnCross').classList.toggle('on', S.cross); crossEl.hidden = hudEl.hidden = !S.cross;
  $('#tip').textContent = TIPS[S.preset] ? TIPS[S.preset]() : '';
  legend(); save(); hud();
}
// Limits from CDFW's Southern Region summary (checked Dec 2026); the dated ones switch to a reminder when the season ends.
const inSeason2026 = () => new Date() <= new Date('2026-12-31T23:59:59-08:00');
const rockRule = () => inSeason2026()
  ? 'CDFW: through Dec 31, rockfish are legal only seaward of the 50 fm boundary line. The yellow 50 fm line here is a depth contour, not the legal line, which is a set of waypoints.'
  : 'Groundfish rules changed Jan 1. Check CDFW’s current season and depth limits before keeping rockfish.';
const sheepRule = () => inSeason2026()
  ? 'CDFW: 2 fish, 12 in minimum. Open to boat anglers through Dec 31, 2026 (shore anglers and divers year-round).'
  : 'The boat-based sheephead season closed Jan 1. Check CDFW for the reopening date (shore anglers and divers can fish year-round).';
const CHECK = 'Limits change: check CDFW before keeping fish.';
const TIPS = {
  offshore: () => 'Pink lines are temperature breaks that showed up in the newest satellite maps. Tap anywhere for the temperature, depth and distance.',
  yellowtail: () => 'Green marks 150–300 ft, where local yellowtail hold on deep structure. Look for high spots, ridges and steep edges in the relief, then yo-yo iron or drop live squid. Flip to Temps to find the warmest water and breaks nearby.\nCDFW: 10 fish; 24 in fork length minimum, except up to 5 under 24 in may be kept. ' + CHECK,
  wsb: () => 'Green marks 30–120 ft. Work kelp edges and squid beds, best at night and first light. Turn up “Chart on top” to see the chart’s kelp symbols.\nCDFW: 3 fish (only 1 from Mar 15 to Jun 15 south of Point Conception); 28 in minimum. ' + CHECK,
  calico: () => 'Green marks 20–80 ft. Look for the chart’s kelp symbols and rough, blotchy reef texture in the relief; fish the edges and the kelp line.\nCDFW: 5 bass combined (calico, barred sand and spotted bay bass), 14 in minimum. ' + CHECK,
  sandbass: () => 'Green marks 40–120 ft. Fish where smooth sand meets reef or artificial-reef texture: the edges hold bait and bass, and summer spawning schools stack on the flats.\nCDFW: no more than 4 barred sand bass within the 5-bass combined limit, 14 in minimum. ' + CHECK,
  halibut: () => 'Green marks 20–80 ft, with fine contours from NOAA’s survey. Smooth gray reads as sand or mud and grainy or blotchy texture as rock and reef: drift the sand edges next to structure.\nCDFW: 5 fish south of Point Sur, 22 in minimum. ' + CHECK,
  sheephead: () => 'Green marks 30–150 ft. Sheephead live on rocky reef: look for blotchy, rough texture with hard shadow edges in the relief.\n' + sheepRule() + ' ' + CHECK,
  rockfish: () => 'Green marks 300–600 ft (50–100 fm). Reefs, ridges and high spots stand out as rough texture with hard light and shadow edges.\n' + rockRule(),
  chart: () => 'NOAA’s nautical chart with soundings, depth contours, hazards and kelp. Not for navigation.',
};
const species = (dMin, dMax, contrast, chartOp, fmOn) => ({ mode: 'gray', tone: 'gray', contrast, chartOp, fm: fmOn, dBand: true, dMin, dMax, dShallow: false, dCont: 'auto' });
const PRESETS = {
  offshore: { mode: 'temps', tone: 'gray', contrast: 1.2, chartOp: .15, ov: 'temp', ovOp: .82, breaks: true, fm: true, dBand: false, dShallow: false, dCont: 'auto', cur: 'now' },
  yellowtail: species(150, 300, 1.9, .5, true),
  wsb: species(30, 120, 1.7, .65, false),
  calico: species(20, 80, 1.9, .7, false),
  sandbass: species(40, 120, 1.8, .55, false),
  halibut: species(20, 80, 1.8, .55, false),
  sheephead: species(30, 150, 2.1, .55, false),
  rockfish: species(300, 600, 2.0, .5, true),
  chart: { mode: 'chart', dBand: false, dShallow: false, cur: 'off' },
};
function setPreset(p) {
  Object.assign(S, PRESETS[p], { preset: p });
  if (D) buildLines();
  if (PRESETS[p].dBand && map.getZoom() < 11) toast('Zoom in on a reef, bank or kelp line to read the bottom.');
  apply(); if (D) { computeRange(); water.redraw(); legend(); }
}

// ---------- tap readout ----------
let tapMarker = null;
async function preciseDepth(ll) {
  const geom = encodeURIComponent(JSON.stringify({ x: ll.lng, y: ll.lat, spatialReference: { wkid: 4326 } }));
  const url = `${CFG.dem}/identify?geometry=${geom}&geometryType=esriGeometryPoint&returnGeometry=false&returnCatalogItems=false&f=json`;
  const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), 6000);
  try { const r = await fetch(url, { signal: ctl.signal }); const j = await r.json(); const v = parseFloat(j.value); return Number.isFinite(v) ? -v * 3.28084 : null; }
  catch (e) { return undefined; } finally { clearTimeout(tm); }
}
const TYPES = { pin: ['📍', 'Mark'], fish: ['🐟', 'Fish'], reef: ['🪨', 'Reef or rock'], wreck: ['⚓', 'Wreck'], kelp: ['🌿', 'Kelp'], bait: ['🦑', 'Bait'], hazard: ['⚠️', 'Hazard'] };
const SYM = { pin: 'Waypoint', fish: 'Fishing Area', reef: 'Reef', wreck: 'Shipwreck', kelp: 'Kelp', bait: 'Bait', hazard: 'Danger Area' };
function showReadout(ll, spot = null, buoy = null) {
  const r = $('#readout');
  if (tapMarker) map.removeLayer(tapMarker);
  tapMarker = L.circleMarker(ll, { pane: 'marks', radius: 7, color: '#fff', weight: 3, fillColor: '#ff3d9a', fillOpacity: 1, interactive: false }).addTo(map);
  const t = temp ? temp(ll.lat, ll.lng) : null, c = chlNow ? chlNow(ll.lat, ll.lng) : null;
  const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null;
  const cls = v => v < .12 ? 'clear blue' : v < .25 ? 'blue-green' : v < .6 ? 'green' : 'dirty green';
  const ageI = c != null && chlAge ? chlAge[Math.round((ll.lat - G.lat0) / G.res) * G.nx + Math.round((ll.lng - G.lon0) / G.res)] : -1;
  const ftNow = depthAt(ll), dCoarse = depth ? depth(ll.lat, ll.lng) : null;
  const depthHtml = ftNow !== undefined ? `<strong>${ftText(ftNow)}</strong> <span class="fine">NOAA depth survey</span>`
    : `${dCoarse == null ? '—' : '≈' + ftText(dCoarse * 3.28084)} <span class="fine">coarse grid, checking NOAA…</span>`;
  r.innerHTML = `
    <div class="pos"><span>${esc(gps(ll))}</span><button class="x" type="button" aria-label="Close">×</button></div>
    ${spot ? `<div><strong>${esc(spot.n)}</strong>${spot.dep ? ` · ${esc(spot.dep)}` : ''}${spot.note ? `<br><span class="fine">${esc(spot.note)}</span>` : ''}</div>` : ''}
    ${buoy ? `<div><strong>Buoy ${esc(buoy.id)}</strong> · ${esc(buoy.name)}<br><span class="fine">Latest ${buoy.f != null ? buoy.f.toFixed(1) + '°F' : '—'}, 24-hour average ${buoy.f24 != null ? buoy.f24.toFixed(1) + '°F' : '—'}</span></div>` : ''}
    <dl>
      <dt>Depth</dt><dd id="rdDepth">${depthHtml}</dd>
      <dt>Water</dt><dd><span class="big">${t != null ? t.toFixed(1) + '°F' : '—'}</span> <span class="fine">best guess, buoys through ${esc(D ? D.headline.buoyEnd : '')}</span></dd>
      ${C ? (() => { const n = curDesc(curAt(ll.lat, ll.lng, 'now')), dd = curDesc(curAt(ll.lat, ll.lng, 'day'));
        return `<dt>Current</dt><dd>${n ? `<strong>${esc(curLine(n))}</strong>` : 'no radar reading here'}${n ? `<br><span class="fine">last 3 h to ${esc(curWhen())}${dd ? ` · 24-h avg ${esc(curShort(dd))}` : ''}</span>` : ''}</dd>`; })() : ''}
      <dt>Color</dt><dd>${c != null ? `${(10 ** c).toFixed(2)} mg/m³ · ${cls(10 ** c)}${ageI >= 0 && D.chl ? ` · seen ${esc(D.chl.days[ageI])}` : ''}` : 'cloud or no reading'}</dd>
      ${pp ? `<dt>From</dt><dd>${nmBetween(pp, ll).toFixed(1)} nm at ${brg3(bearing(pp, ll))}°T from ${esc(port.n)}</dd>` : ''}
    </dl>
    <div class="row"><button class="btn" type="button" id="markIt">Mark it</button><button class="btn ghost" type="button" id="copyIt">Copy GPS</button><button class="btn ghost" type="button" id="routeIt">Route here</button></div>
    <div class="types"><span>Save as</span>${Object.entries(TYPES).filter(([k]) => k !== 'pin').map(([k, v]) => `<button type="button" data-type="${k}" aria-label="Save as ${v[1]}" title="${v[1]}">${v[0]}</button>`).join('')}</div>`;
  r.hidden = false;
  const close = () => { r.hidden = true; if (tapMarker) { map.removeLayer(tapMarker); tapMarker = null; } };
  r.querySelector('.x').onclick = close;
  r.querySelector('#markIt').onclick = () => addMark(ll, spot ? spot.s : '', 'pin');
  r.querySelector('#copyIt').onclick = () => copy(`${ll.lat.toFixed(5)}, ${ll.lng.toFixed(5)}  (${gps(ll)})`);
  r.querySelector('#routeIt').onclick = () => { close(); startMeasure(); if (pp) addRoutePt(pp); addRoutePt(ll); };
  r.querySelector('.types').onclick = e => { const b = e.target.closest('button[data-type]'); if (b) addMark(ll, spot ? spot.s : '', b.dataset.type); };
  if (ftNow === undefined) {
    const show = ft => { const el = $('#rdDepth'); if (!el) return false; if (ft === undefined) return false; el.innerHTML = `<strong>${ftText(ft)}</strong> <span class="fine">NOAA depth survey</span>`; return true; };
    fetchDepth(ll).then(show).catch(() => false).then(ok => { if (!ok) preciseDepth(ll).then(ft => { if (!show(ft)) { const el = $('#rdDepth .fine'); if (el) el.textContent = 'coarse grid (NOAA depth unavailable offline)'; } }); });
  }
}
map.on('click', e => { if (measuring) { addRoutePt(e.latlng); return; } showReadout(e.latlng); });
map.on('contextmenu', e => { addMark(e.latlng, '', 'pin'); });
async function copy(text) { try { await navigator.clipboard.writeText(text); toast('Copied'); } catch (e) { toast(text, 6000); } }

// ---------- crosshair: live depth, temperature and position under the center of the screen ----------
const crossEl = L.DomUtil.create('div', '', map.getContainer()); crossEl.id = 'cross'; crossEl.hidden = true;
crossEl.innerHTML = '<svg viewBox="-23 -23 46 46" aria-hidden="true"><path d="M0-21v12M0 9v12M-21 0h12M9 0h12" stroke="#fff" stroke-width="4.6" stroke-linecap="round"/><path d="M0-21v12M0 9v12M-21 0h12M9 0h12" stroke="#ff3d9a" stroke-width="2.2" stroke-linecap="round"/><circle r="2.4" fill="#ff3d9a" stroke="#fff" stroke-width="1.3"/></svg>';
const hudEl = L.DomUtil.create('div', '', map.getContainer()); hudEl.id = 'hud'; hudEl.hidden = true;
let hudRaf = 0, hudT = 0;
function hud() {
  if (!S.cross) return;
  cancelAnimationFrame(hudRaf);
  hudRaf = requestAnimationFrame(() => {
    const ll = map.getCenter(), ft = depthAt(ll), t = temp ? temp(ll.lat, ll.lng) : null;
    const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null;
    const dTxt = ft === undefined ? '…' : ft == null ? '—' : ft <= 0 ? 'land' : `${Math.round(ft)} ft <small>${(ft / 6).toFixed(ft < 60 ? 1 : 0)} fm</small>`;
    const cd = C ? curDesc(curAt(ll.lat, ll.lng, 'now')) : null;
    hudEl.innerHTML = `<div class="d">${dTxt}</div><div class="s">${t != null ? t.toFixed(1) + '°F' : ''}${t != null && pp ? ' · ' : ''}${pp ? `${nmBetween(pp, ll).toFixed(1)} nm ${brg3(bearing(pp, ll))}°T` : ''}</div>`
      + `${cd ? `<div class="s">Current ${esc(curShort(cd))}${cd.word !== 'Slack' ? ` toward ${cd.comp}` : ''}</div>` : ''}<div class="s">${esc(gpsC(ll))}</div>`;
    if (ft === undefined) { clearTimeout(hudT); hudT = setTimeout(() => fetchDepth(map.getCenter()).then(() => hud(), () => {}), 350); }
  });
}
map.on('move zoomend', hud);
$('#btnCross').onclick = () => { S.cross = !S.cross; apply(); if (S.cross) toast('Crosshair on: pan the chart to read depth and temperature.'); };

// ---------- saved routes and tracks on the map ----------
const savedL = L.layerGroup();
const shown = { routes: new Set(), tracks: new Set() };
function drawSaved() {
  savedL.clearLayers();
  routes.forEach(r => { if (!shown.routes.has(r.id)) return; const pts = r.pts.map(p => L.latLng(p[0], p[1]));
    savedL.addLayer(L.polyline(pts, { pane: 'trk', color: '#fff', weight: 6, opacity: .85, interactive: false }));
    savedL.addLayer(L.polyline(pts, { pane: 'trk', color: '#ff3d9a', weight: 3, dashArray: '8 6', interactive: false }));
    pts.forEach((p, i) => { savedL.addLayer(L.circleMarker(p, { pane: 'trk', radius: 5, color: '#fff', weight: 2, fillColor: '#ff3d9a', fillOpacity: 1, interactive: false }));
      if (i) savedL.addLayer(legLabel(pts[i - 1], p)); });
  });
  tracks.forEach(t => { if (!shown.tracks.has(t.id)) return; const pts = t.pts.map(p => [p[0], p[1]]);
    savedL.addLayer(L.polyline(pts, { pane: 'trk', color: '#fff', weight: 6, opacity: .8, interactive: false }));
    savedL.addLayer(L.polyline(pts, { pane: 'trk', color: '#ff7a1a', weight: 3.2, interactive: false }));
    savedL.addLayer(L.circleMarker(pts[0], { pane: 'trk', radius: 5, color: '#fff', weight: 2, fillColor: '#0f8a5f', fillOpacity: 1, interactive: false }));
    savedL.addLayer(L.circleMarker(pts[pts.length - 1], { pane: 'trk', radius: 5, color: '#fff', weight: 2, fillColor: '#d61f45', fillOpacity: 1, interactive: false }));
  });
}
const legLabel = (a, b) => L.marker(L.latLng((a.lat + b.lat) / 2, (a.lng + b.lng) / 2), { pane: 'marks', interactive: false, keyboard: false,
  icon: L.divIcon({ className: '', html: `<div class="leg">${nmBetween(a, b).toFixed(1)} nm · ${brg3(bearing(a, b))}°T</div>`, iconSize: null }) });

// ---------- route and ruler ----------
let measuring = false, rpts = [], naming = false;
const routeLines = L.layerGroup().addTo(map), routePts = L.layerGroup().addTo(map);
let routes = store.get('routes', []), tracks = store.get('tracks', []);
function routeLinesDraw() {
  routeLines.clearLayers();
  if (rpts.length > 1) { routeLines.addLayer(L.polyline(rpts, { pane: 'trk', color: '#fff', weight: 6, opacity: .9, interactive: false }));
    routeLines.addLayer(L.polyline(rpts, { pane: 'trk', color: '#ff3d9a', weight: 3, dashArray: '8 6', interactive: false })); }
  for (let i = 1; i < rpts.length; i++) routeLines.addLayer(legLabel(rpts[i - 1], rpts[i]));
  routeBar();
}
function routeDraw() {
  routePts.clearLayers();
  rpts.forEach((p, i) => {
    const m = L.marker(p, { pane: 'marks', draggable: true, autoPan: true, icon: L.divIcon({ className: '', html: '<div class="rpt"></div>', iconSize: [30, 30], iconAnchor: [15, 15] }) });
    m.on('drag', e => { rpts[i] = e.target.getLatLng(); routeLinesDraw(); });
    m.on('click', e => L.DomEvent.stopPropagation(e));
    routePts.addLayer(m);
  });
  routeLinesDraw();
}
const routeNm = pts => { let d = 0; for (let i = 1; i < pts.length; i++) d += nmBetween(pts[i - 1], pts[i]); return d; };
function routeBar() {
  if (naming) return;
  const n = rpts.length, d = routeNm(rpts);
  $('#rbTotal').textContent = n < 2 ? (n ? 'Tap the next point' : 'Tap the chart to add points') : `${d.toFixed(1)} nm · ${fmtHM(d / S.speed)} · ${n - 1} leg${n > 2 ? 's' : ''}`;
  $('#rbSave').textContent = 'Save';
}
function addRoutePt(ll) { rpts.push(L.latLng(ll.lat, ll.lng)); routeDraw(); }
function startMeasure() {
  measuring = true; naming = false; rpts = []; routeDraw();
  $('#routebar').hidden = false; $('#btnRuler').classList.add('on'); $('#readout').hidden = true; $('#rbSpeed').value = S.speed;
}
function stopMeasure() { measuring = false; naming = false; rpts = []; routeDraw(); $('#routebar').hidden = true; $('#btnRuler').classList.remove('on'); }
$('#btnRuler').onclick = () => measuring ? stopMeasure() : startMeasure();
$('#rbClose').onclick = stopMeasure;
$('#rbUndo').onclick = () => { if (naming) { naming = false; routeBar(); return; } rpts.pop(); routeDraw(); };
$('#rbHarbor').onclick = () => { const port = SP.ports[S.port]; if (!port) return; const pp = L.latLng(port.lat, port.lon);
  if (!rpts.length || nmBetween(rpts[0], pp) > .01) { rpts.unshift(pp); routeDraw(); } toast(`Route starts at ${port.n}`); };
$('#rbSpeed').onchange = e => { const v = parseFloat(e.target.value); if (v > 0 && v < 100) { S.speed = v; save(); } e.target.value = S.speed; routeBar(); };
$('#rbSave').onclick = () => {
  if (rpts.length < 2) { toast('Add at least two points first.'); return; }
  if (!naming) { naming = true; $('#rbTotal').innerHTML = `<input type="text" id="rbName" value="${esc(`Route ${routes.length + 1}`)}" aria-label="Route name" style="flex:1;min-height:36px;font-size:16px;padding:0 8px;border-radius:8px;border:1px solid var(--line)">`;
    $('#rbSave').textContent = 'Save route'; const inp = $('#rbName'); inp.focus(); inp.select(); return; }
  const name = ($('#rbName').value || '').trim() || `Route ${routes.length + 1}`, id = Date.now().toString(36);
  routes.push({ id, name, pts: rpts.map(p => [+p.lat.toFixed(6), +p.lng.toFixed(6)]), t: new Date().toISOString() });
  store.set('routes', routes); shown.routes.add(id); stopMeasure(); renderMine(); drawSaved(); toast(`Saved ${name}`);
};

// ---------- track recording ----------
let rec = null, wake = null;
async function wakeOn() { try { if ('wakeLock' in navigator && document.visibilityState === 'visible') wake = await navigator.wakeLock.request('screen'); } catch (e) { /* not allowed */ } }
function wakeOff() { try { if (wake) wake.release(); } catch (e) { /* already released */ } wake = null; }
document.addEventListener('visibilitychange', () => { if (rec && document.visibilityState === 'visible') wakeOn(); });
function trackUI() {
  const pill = $('#recPill'), btn = $('#btnTrack');
  btn.classList.toggle('rec', !!rec); pill.hidden = !rec; $('#stamp').hidden = !!rec;
  if (!rec) return;
  if (pill.classList.contains('confirm')) return;
  const sec = (Date.now() - rec.start) / 1000, kn = rec.lastKn;
  pill.textContent = `● ${fmtDur(sec)} · ${rec.dist.toFixed(2)} nm${kn != null ? ` · ${kn.toFixed(1)} kn` : ''}`;
}
function startTrack() {
  if (!('geolocation' in navigator)) { toast('This browser can’t share its position.'); return; }
  rec = { start: Date.now(), pts: [], dist: 0, lastKn: null };
  rec.casing = L.polyline([], { pane: 'trk', color: '#fff', weight: 7, opacity: .85, interactive: false }).addTo(map);
  rec.line = L.polyline([], { pane: 'trk', color: '#ff7a1a', weight: 3.6, interactive: false }).addTo(map);
  rec.watch = navigator.geolocation.watchPosition(onFix, err => {
    if (err.code === 1) { toast('Location is blocked for this site in your settings.', 4000); stopTrack(); } }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
  rec.tick = setInterval(trackUI, 1000); wakeOn(); trackUI();
  toast('Recording. Keep the app open: the screen stays on.', 4000);
}
function onFix(p) {
  if (!rec) return;
  const c = p.coords; if (c.accuracy > 60) return;
  const now = Date.now(), ll = L.latLng(c.latitude, c.longitude), last = rec.pts[rec.pts.length - 1], tsec = Math.round((now - rec.start) / 1000);
  const kn = c.speed != null && c.speed >= 0 ? c.speed * 1.94384 : null; rec.lastKn = kn;
  if (last) { const d = map.distance([last[0], last[1]], ll); if (d < 8 && tsec - last[2] < 30) return; rec.dist += d / 1852; }
  rec.pts.push([+ll.lat.toFixed(6), +ll.lng.toFixed(6), tsec, kn != null ? +kn.toFixed(1) : null]);
  rec.line.addLatLng(ll); rec.casing.addLatLng(ll);
  if (rec.pts.length % 5 === 1) store.set('trackLive', { start: rec.start, pts: rec.pts, dist: rec.dist });
  trackUI();
}
function saveTrack(t) {
  const d = new Date(t.start), id = t.start.toString(36);
  const dur = t.pts.length ? t.pts[t.pts.length - 1][2] : 0;
  const tr = { id, name: `Track ${fmtStamp.format(d)}`, start: t.start, pts: t.pts, dist: +t.dist.toFixed(3), dur };
  tracks.push(tr);
  while (!store.set('tracks', tracks) && tracks.length > 1) tracks.shift();   // storage full: drop the oldest
  return tr;
}
function stopTrack() {
  if (!rec) return;
  navigator.geolocation.clearWatch(rec.watch); clearInterval(rec.tick); wakeOff();
  map.removeLayer(rec.line); map.removeLayer(rec.casing);
  if (rec.pts.length >= 2) { const tr = saveTrack(rec); shown.tracks.add(tr.id); toast(`Saved ${tr.name}: ${tr.dist.toFixed(2)} nm`); }
  else toast('Track too short to save.');
  store.set('trackLive', null); rec = null; $('#recPill').classList.remove('confirm'); trackUI(); renderMine(); drawSaved();
}
$('#btnTrack').onclick = () => rec ? stopTrack() : startTrack();
$('#recPill').onclick = () => {
  const pill = $('#recPill');
  if (pill.classList.contains('confirm')) { stopTrack(); return; }
  pill.classList.add('confirm'); pill.textContent = 'Tap again to stop and save';
  setTimeout(() => { pill.classList.remove('confirm'); trackUI(); }, 3000);
};

// ---------- my marks, routes and tracks ----------
let marks = store.get('marks', []);
function drawMarks() {
  marksL.clearLayers();
  marks.forEach(m => {
    const ty = TYPES[m.type] ? m.type : 'pin';
    const mk = L.marker([m.lat, m.lon], { pane: 'marks', icon: L.divIcon({ className: '', html: `<div class="mk ${ty}">${TYPES[ty][0]}</div>`, iconSize: [30, 30], iconAnchor: [15, 15] }) });
    mk.bindTooltip(esc(m.name), { className: 'lbl', direction: 'right', offset: [14, 0], permanent: true });
    mk.on('click', e => { L.DomEvent.stopPropagation(e); if (measuring) { addRoutePt(L.latLng(m.lat, m.lon)); return; } showReadout(L.latLng(m.lat, m.lon)); });
    marksL.addLayer(mk);
  });
  renderMine();
}
function renderMine() {
  $('#markList').innerHTML = marks.length ? marks.map((m, i) => `<li><span class="ic">${(TYPES[m.type] || TYPES.pin)[0]}</span><span class="t">${esc(m.name)}<small>${esc(gps(L.latLng(m.lat, m.lon)))}</small></span>
    <button type="button" data-go="${i}">Go</button><button type="button" data-ed="${i}">Edit</button><button type="button" data-del="${i}" aria-label="Delete">✕</button></li>`).join('')
    : '<li><span class="t">No marks yet.</span></li>';
  $('#routeList').innerHTML = routes.length ? routes.map((r, i) => { const pts = r.pts.map(p => L.latLng(p[0], p[1])), d = routeNm(pts);
    return `<li><span class="t">${esc(r.name)}<small>${d.toFixed(1)} nm · ${fmtHM(d / S.speed)} at ${S.speed} kn · ${pts.length - 1} leg${pts.length > 2 ? 's' : ''}</small></span>
    <button type="button" data-rshow="${i}" class="${shown.routes.has(r.id) ? 'on' : ''}">Show</button><button type="button" data-rgpx="${i}">GPX</button><button type="button" data-rdel="${i}" aria-label="Delete">✕</button></li>`; }).join('')
    : '<li><span class="t">No routes yet. Tap the route button, then tap the chart.</span></li>';
  $('#trackList').innerHTML = tracks.length ? tracks.map((t, i) => `<li><span class="t">${esc(t.name)}<small>${t.dist.toFixed(2)} nm · ${fmtDur(t.dur)}${t.dur > 60 ? ` · ${(t.dist / (t.dur / 3600)).toFixed(1)} kn avg` : ''}</small></span>
    <button type="button" data-tshow="${i}" class="${shown.tracks.has(t.id) ? 'on' : ''}">Show</button><button type="button" data-tgpx="${i}">GPX</button><button type="button" data-tdel="${i}" aria-label="Delete">✕</button></li>`).join('')
    : '<li><span class="t">No tracks yet. Tap the record button to log a drift or a run.</span></li>';
}
function addMark(ll, name, type = 'pin') {
  marks.push({ name: name || `${type === 'pin' ? 'Mark' : TYPES[type][1]} ${marks.length + 1}`, lat: +ll.lat.toFixed(6), lon: +ll.lng.toFixed(6), type, t: new Date().toISOString() });
  store.set('marks', marks); drawMarks(); toast(`Saved ${marks[marks.length - 1].name}`);
}
const fitTo = pts => { if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [40, 40], maxZoom: 14 }); };
$('#p-marks').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const ds = b.dataset;
  if (ds.go) { const m = marks[+ds.go]; map.setView([m.lat, m.lon], Math.max(map.getZoom(), 13)); showReadout(L.latLng(m.lat, m.lon)); sheet(false); }
  if (ds.del) { const gone = marks.splice(+ds.del, 1)[0]; store.set('marks', marks); drawMarks(); toast(`Deleted ${gone.name}`); }
  if (ds.ed) { const i = +ds.ed, li = b.closest('li');
    li.innerHTML = `<input type="text" value="${esc(marks[i].name)}" aria-label="Name"><select aria-label="Icon">${Object.entries(TYPES).map(([k, v]) => `<option value="${k}"${(marks[i].type || 'pin') === k ? ' selected' : ''}>${v[0]} ${v[1]}</option>`).join('')}</select><button type="button" data-ok="${i}">Save</button>`;
    li.querySelector('input').focus(); }
  if (ds.ok) { const i = +ds.ok, li = b.closest('li'), v = li.querySelector('input').value.trim(); if (v) marks[i].name = v; marks[i].type = li.querySelector('select').value; store.set('marks', marks); drawMarks(); }
  if (ds.rshow) { const r = routes[+ds.rshow]; if (shown.routes.has(r.id)) shown.routes.delete(r.id); else { shown.routes.add(r.id); fitTo(r.pts); sheet(false); } drawSaved(); renderMine(); }
  if (ds.rgpx) { const r = routes[+ds.rgpx];
    download(`${fileSafe(r.name)}.gpx`, gpxWrap(`  <rte><name>${esc(r.name)}</name>\n${r.pts.map((p, k) => `    <rtept lat="${p[0]}" lon="${p[1]}"><name>${esc(r.name)} ${k + 1}</name></rtept>`).join('\n')}\n  </rte>`), 'application/gpx+xml'); }
  if (ds.rdel) { const gone = routes.splice(+ds.rdel, 1)[0]; shown.routes.delete(gone.id); store.set('routes', routes); drawSaved(); renderMine(); toast(`Deleted ${gone.name}`); }
  if (ds.tshow) { const t = tracks[+ds.tshow]; if (shown.tracks.has(t.id)) shown.tracks.delete(t.id); else { shown.tracks.add(t.id); fitTo(t.pts.map(p => [p[0], p[1]])); sheet(false); } drawSaved(); renderMine(); }
  if (ds.tgpx) { const t = tracks[+ds.tgpx];
    download(`${fileSafe(t.name)}.gpx`, gpxWrap(`  <trk><name>${esc(t.name)}</name><trkseg>\n${t.pts.map(p => `    <trkpt lat="${p[0]}" lon="${p[1]}"><time>${new Date(t.start + p[2] * 1000).toISOString()}</time></trkpt>`).join('\n')}\n  </trkseg></trk>`), 'application/gpx+xml'); }
  if (ds.tdel) { const gone = tracks.splice(+ds.tdel, 1)[0]; shown.tracks.delete(gone.id); store.set('tracks', tracks); drawSaved(); renderMine(); toast(`Deleted ${gone.name}`); }
});
$('#gpxBtn').onclick = () => {
  if (!marks.length) { toast('No marks to export yet.'); return; }
  download('socal-fish-marks.gpx', gpxWrap(marks.map(m => `  <wpt lat="${m.lat}" lon="${m.lon}"><time>${m.t}</time><name>${esc(m.name)}</name><sym>${SYM[m.type] || SYM.pin}</sym><type>${esc((TYPES[m.type] || TYPES.pin)[1])}</type></wpt>`).join('\n')), 'application/gpx+xml');
};
$('#copyMarks').onclick = () => copy(marks.map(m => `${m.name}: ${m.lat.toFixed(5)}, ${m.lon.toFixed(5)}`).join('\n') || 'No marks yet');

// ---------- GPS ----------
let watch = null, me = null, meAcc = null, firstFix = true;
$('#btnLocate').onclick = () => {
  const btn = $('#btnLocate');
  if (watch != null) { navigator.geolocation.clearWatch(watch); watch = null; btn.classList.remove('on'); if (me) { map.removeLayer(me); map.removeLayer(meAcc); me = null; } return; }
  if (!('geolocation' in navigator)) { toast('This browser can’t share its position.'); return; }
  btn.classList.add('on'); firstFix = true; toast('Finding your position…');
  watch = navigator.geolocation.watchPosition(p => {
    const ll = L.latLng(p.coords.latitude, p.coords.longitude);
    if (!me) { meAcc = L.circle(ll, { pane: 'marks', radius: p.coords.accuracy, color: '#1d6fe0', weight: 1, fillOpacity: .12, interactive: false }).addTo(map);
      me = L.marker(ll, { pane: 'marks', icon: L.divIcon({ className: '', html: '<div class="me"></div>', iconSize: [18, 18], iconAnchor: [9, 9] }) }).addTo(map); }
    else { me.setLatLng(ll); meAcc.setLatLng(ll).setRadius(p.coords.accuracy); }
    if (firstFix) { map.setView(ll, Math.max(map.getZoom(), 12)); firstFix = false; const kn = p.coords.speed != null ? ` · ${(p.coords.speed * 1.94384).toFixed(1)} kn` : ''; toast(`You’re here (±${Math.round(p.coords.accuracy)} m)${kn}`); }
  }, err => { toast(err.code === 1 ? 'Location is blocked for this site in your settings.' : 'Couldn’t get a GPS fix.'); btn.classList.remove('on'); watch = null; },
  { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
};

// ---------- offline: save the tiles for this view (cached by the service worker) ----------
$('#btnOffline').onclick = async () => {
  if (!('serviceWorker' in navigator) || !navigator.serviceWorker.controller) { toast('Offline saving starts working after the app is installed or reloaded once.', 4000); return; }
  const z0 = map.getZoom(), z1 = Math.min(z0 + 2, 16), b = map.getBounds(), jobs = [];
  const layers = S.mode === 'chart' ? [chart] : S.chartOp > 0 ? [relief, chart] : [relief];
  for (let z = z0; z <= z1; z++) {
    for (const L1 of layers) {
      const ts = L1.getTileSize().x, p1 = map.project(b.getNorthWest(), z).divideBy(ts).floor(), p2 = map.project(b.getSouthEast(), z).divideBy(ts).floor();
      for (let x = p1.x; x <= p2.x; x++) for (let y = p1.y; y <= p2.y; y++) jobs.push([L1.getTileUrl({ x, y, z }), 'cors']);
    }
    if (depthWanted() && z >= 9) {   // depth tiles power the highlight, contours and depth readouts
      const p1 = map.project(b.getNorthWest(), z).divideBy(256).floor(), p2 = map.project(b.getSouthEast(), z).divideBy(256).floor();
      for (let x = p1.x; x <= p2.x; x++) for (let y = p1.y; y <= p2.y; y++) jobs.push([DL.tileUrl(z, x, y), 'cors']);
    }
  }
  if (jobs.length > 1500) { toast(`That’s ${jobs.length} map tiles. Zoom in a little and save in pieces (1,500 max).`, 4500); return; }
  let done = 0, failed = 0;
  toast(`Saving ${jobs.length} map tiles…`, 0);
  const queue = jobs.slice(), worker = async () => { while (queue.length) { const [u, mode] = queue.shift(); try { await fetch(u, { mode }); } catch (e) { failed++; } done++; if (done % 20 === 0) toast(`Saving map tiles… ${done}/${jobs.length}`, 0); } };
  await Promise.all([worker(), worker(), worker(), worker()]);
  toast(failed ? `Saved ${done - failed} tiles; ${failed} failed (no signal?)` : `Saved ${done} tiles for offline use`, 4000);
};
if ('serviceWorker' in navigator && location.protocol === 'https:') {
  const hadController = !!navigator.serviceWorker.controller, t0 = Date.now(); let reloaded = false;
  navigator.serviceWorker.register('sw.js').catch(() => {});
  navigator.serviceWorker.addEventListener('controllerchange', () => {   // a new version took over
    if (!hadController || reloaded) return;
    if (Date.now() - t0 < 10000 && !rec && !measuring) { reloaded = true; location.reload(); } else toast('App updated. Close and reopen it to load the new version.', 6000);
  });
}

// ---------- panel ----------
const sheet = open => $('#sheet').classList.toggle('open', open ?? !$('#sheet').classList.contains('open'));
$('#grab').onclick = () => sheet(); $('#btnSheet').onclick = () => sheet();
$('#stamp').onclick = () => { tab('today'); sheet(true); };
const tab = name => { $$('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name)); $$('.panel').forEach(p => { p.hidden = p.id !== 'p-' + name; }); if (name === 'today') renderTides(); };
$$('.tabs button').forEach(b => b.onclick = () => { tab(b.dataset.tab); sheet(true); });
$('#modes').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.mode = b.dataset.mode; S.preset = null;
  if (S.mode === 'temps' && S.ov === 'none') S.ov = 'temp'; apply(); if (D) { water.redraw(); } };
$('#presets').onclick = e => { const b = e.target.closest('button'); if (b) setPreset(b.dataset.preset); };
$('#tones').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.tone = b.dataset.tone; apply(); };
$('#overlays').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.ov = b.dataset.ov; S.preset = null; if (S.ov === 'chl' && !(D && D.chl)) { S.ov = 'temp'; toast('No water-color data in today’s build.'); }
  if (S.ov !== 'none') S.mode = 'temps'; else if (S.mode === 'temps') S.mode = 'gray'; apply(); if (D) { computeRange(); water.redraw(); legend(); } };
for (const [id, k] of [['contrast', 'contrast'], ['chartOp', 'chartOp'], ['ovOp', 'ovOp']]) $('#' + id).addEventListener('input', e => { S[k] = +e.target.value; apply(); });
$('#stretch').onchange = e => { S.stretch = e.target.checked; computeRange(); water.redraw(); apply(); };
for (const [id, k] of [['lBreaks', 'breaks'], ['lIso', 'iso'], ['lFm', 'fm'], ['lSpots', 'spots'], ['lBuoys', 'buoys'], ['lMarks', 'marks']]) $('#' + id).onchange = e => { S[k] = e.target.checked; apply(); };
// depth controls
$('#dBand').onchange = e => { S.dBand = e.target.checked; S.preset = null; apply(); };
$('#dShallow').onchange = e => { S.dShallow = e.target.checked; S.preset = null; apply(); };
for (const [id, lo, hi] of [['dMin', 0, 5000], ['dMax', 0, 5000], ['dShallowFt', 1, 200]]) $('#' + id).addEventListener('change', e => {
  const v = Math.round(+e.target.value); if (Number.isFinite(v)) S[id] = Math.max(lo, Math.min(hi, v));
  if (id !== 'dShallowFt') S.dBand = true; else S.dShallow = true; S.preset = null; apply(); });
$('#dQuick').onclick = e => { const b = e.target.closest('button[data-r]'); if (!b) return; const [a, c] = b.dataset.r.split(',').map(Number); Object.assign(S, { dMin: a, dMax: c, dBand: true, preset: null }); apply();
  if (map.getZoom() < 11) toast('Zoom in to see the shaded depths in detail.'); };
$('#dCont').onclick = e => { const b = e.target.closest('button[data-c]'); if (!b) return; S.dCont = b.dataset.c; S.preset = null; apply();
  if (S.dCont === 'auto' && S.mode !== 'gray') toast('Auto contours show in Gray bottom mode. Pick a spacing to see them here.', 4000); };
const setPort = v => { S.port = +v; save(); $('#port').value = $('#port2').value = S.port; renderSpots(); renderMine(); loadTides(); renderCurrent(); hud(); };
$('#curMode').onclick = e => { const b = e.target.closest('button[data-cur]'); if (!b) return; S.cur = b.dataset.cur; apply();
  if (S.cur !== 'off' && map.getZoom() > 13) toast('Zoom out a little to see the current arrows (one every 2 km).'); };
$('#port').onchange = e => setPort(e.target.value);
$('#port2').onchange = e => setPort(e.target.value);

function renderSpots() {
  const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null;
  const rows = visibleSpots().map(s => ({ s, d: pp ? nmBetween(pp, L.latLng(s.lat, s.lon)) : 0, t: temp ? temp(s.lat, s.lon) : null })).sort((a, b) => a.d - b.d);
  const cur = s => { if (!C) return ''; const cd = curDesc(curAt(s.lat, s.lon, 'now')); return cd ? ` · current ${esc(curShort(cd))}` : ''; };
  $('#spotList').innerHTML = rows.map(({ s, d, t }) => `<li><span class="t">${esc(s.n)}<small>${s.dep ? esc(s.dep) + ' · ' : ''}${d.toFixed(1)} nm at ${pp ? brg3(bearing(pp, L.latLng(s.lat, s.lon))) : '—'}°T${cur(s)}</small></span>
    <span class="v">${t != null ? t.toFixed(1) + '°' : '—'}</span><button type="button" data-spot="${esc(s.id)}">Show</button></li>`).join('');
  $('#spotsNote').textContent = port ? `${rows.length} spots, nearest first from ${port.n}. Temperatures are today’s best guess.` : '';
}
$('#spotList').addEventListener('click', e => { const b = e.target.closest('button[data-spot]'); if (!b) return; const s = SP.spots.find(x => x.id === b.dataset.spot);
  map.setView([s.lat, s.lon], Math.max(map.getZoom(), 12)); showReadout(L.latLng(s.lat, s.lon), s); sheet(false); });

// ---------- today: tides, sun and moon ----------
function sunTimes(day, lat, lon) {   // standard solar formulas; returns UTC Dates for civil dawn, sunrise, sunset, civil dusk
  const rad = Math.PI / 180, J1970 = 2440588, J2000 = 2451545, dayMs = 864e5, e = rad * 23.4397;
  const toJ = d => d.valueOf() / dayMs - .5 + J1970, fromJ = j => new Date((j + .5 - J1970) * dayMs);
  const lw = rad * -lon, phi = rad * lat, d = toJ(day) - J2000, n = Math.round(d - .0009 - lw / (2 * Math.PI)), ds = .0009 + lw / (2 * Math.PI) + n;
  const M = rad * (357.5291 + .98560028 * ds), C = rad * (1.9148 * Math.sin(M) + .02 * Math.sin(2 * M) + .0003 * Math.sin(3 * M));
  const Ls = M + C + rad * 102.9372 + Math.PI, dec = Math.asin(Math.sin(e) * Math.sin(Ls)), Jnoon = J2000 + ds + .0053 * Math.sin(M) - .0069 * Math.sin(2 * Ls);
  const out = {};
  for (const [h, a, b] of [[-.833, 'rise', 'set'], [-6, 'dawn', 'dusk']]) {
    const w = Math.acos((Math.sin(h * rad) - Math.sin(phi) * Math.sin(dec)) / (Math.cos(phi) * Math.cos(dec)));
    const Jset = J2000 + .0009 + (w + lw) / (2 * Math.PI) + n + .0053 * Math.sin(M) - .0069 * Math.sin(2 * Ls);
    out[b] = fromJ(Jset); out[a] = fromJ(Jnoon - (Jset - Jnoon));
  }
  return out;
}
function moon(date) {   // mean lunar phase: good to about half a day
  const syn = 29.530588853, p = ((((date - Date.UTC(2000, 0, 6, 18, 14)) / 864e5) / syn) % 1 + 1) % 1, lit = (1 - Math.cos(2 * Math.PI * p)) / 2;
  const name = p < .033 || p > .967 ? 'New moon' : p < .216 ? 'Waxing crescent' : p < .283 ? 'First quarter' : p < .467 ? 'Waxing gibbous' : p < .533 ? 'Full moon' : p < .716 ? 'Waning gibbous' : p < .783 ? 'Last quarter' : 'Waning crescent';
  const toFull = ((.5 - p + 1) % 1) * syn, toNew = ((1 - p) % 1) * syn;
  return { lit, name, toFull, toNew };
}
let tideData = null, tideErr = '', tideFor = '';
const tideStation = () => { const port = SP.ports[S.port]; return port ? (CFG.tides[port.n] || CFG.tides['Mission Bay']) : null; };
async function loadTides() {
  const st = tideStation(); if (!st) return;
  const y = laParts(new Date(Date.now() - 864e5)), begin = `${y.year}${y.month}${y.day}`, key = `tide.${st[0]}.${begin}`;
  tideFor = key; let data = store.get(key, null); tideErr = '';
  if (!data) {
    try {
      const url = `${CFG.tideApi}?product=predictions&application=SoCalFishCharts&begin_date=${begin}&range=96&datum=MLLW&station=${st[0]}&time_zone=lst_ldt&units=english&interval=hilo&format=json`;
      const j = await fetch(url).then(r => r.json());
      if (!j.predictions) throw new Error(j.error && j.error.message ? j.error.message : 'no predictions');
      data = j.predictions.map(q => ({ t: q.t, v: +q.v, h: q.type === 'H' }));
      for (let i = localStorage.length - 1; i >= 0; i--) { const k = localStorage.key(i); if (k && k.startsWith('sfc.tide.') && k !== 'sfc.' + key) localStorage.removeItem(k); }
      store.set(key, data);
    } catch (e) { tideErr = navigator.onLine === false ? 'offline' : String(e.message || e); }
  }
  if (tideFor !== key) return;   // harbor changed while loading
  tideData = data; renderTides();
}
function renderTides() {
  const port = SP.ports[S.port], st = tideStation(); if (!port || !st) return;
  const now = new Date(), today = laDay(now), nowMin = laMin(now);
  const noon = d => { const p = laParts(d); return new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 20)); };
  const sun = sunTimes(noon(now), port.lat, port.lon), mo = moon(now);
  const moonTxt = `${mo.name}, ${Math.round(mo.lit * 100)}% lit${mo.toFull < 7 && mo.toFull > .5 ? ` · full in ${Math.round(mo.toFull)} day${Math.round(mo.toFull) === 1 ? '' : 's'}` : mo.toNew < 7 && mo.toNew > .5 ? ` · new in ${Math.round(mo.toNew)} day${Math.round(mo.toNew) === 1 ? '' : 's'}` : ''}`;
  $('#sunFacts').innerHTML = [['First light', fmtClock.format(sun.dawn)], ['Sunrise', fmtClock.format(sun.rise)], ['Sunset', fmtClock.format(sun.set)], ['Last light', fmtClock.format(sun.dusk)], ['Moon', moonTxt]]
    .map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('');
  if (!tideData) {
    $('#tideChart').innerHTML = ''; $('#tideList').innerHTML = '';
    $('#tideNote').textContent = tideErr ? (tideErr === 'offline' ? 'Tides need a connection the first time each day.' : `Couldn’t load NOAA tides (${tideErr}).`) : 'Loading NOAA tide predictions…';
    return;
  }
  const dayIdx = s => Math.round((Date.parse(s.slice(0, 10)) - Date.parse(today)) / 864e5);
  const ev = tideData.map(q => ({ ...q, x: dayIdx(q.t) * 1440 + (+q.t.slice(11, 13)) * 60 + (+q.t.slice(14, 16)) })).sort((a, b) => a.x - b.x);
  // smooth curve between highs and lows (cosine), for today 00:00–24:00
  const hAt = m => { for (let k = 0; k < ev.length - 1; k++) if (ev[k].x <= m && m <= ev[k + 1].x) { const a = ev[k], b = ev[k + 1], f = (m - a.x) / (b.x - a.x || 1); return a.v + (b.v - a.v) * (1 - Math.cos(Math.PI * f)) / 2; } return null; };
  const pts = []; for (let m = 0; m <= 1440; m += 10) { const h = hAt(m); if (h != null) pts.push([m, h]); }
  const W = 340, H = 104, top = 16, bot = 20, vals = pts.map(p => p[1]), lo = Math.min(...vals, 0) - .3, hi = Math.max(...vals) + .3;
  const X = m => m / 1440 * W, Y = v => top + (hi - v) / (hi - lo || 1) * (H - top - bot);
  let svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tide curve for today">`;
  const dawnM = laMin(sun.dawn), duskM = laMin(sun.dusk);
  svg += `<rect class="tc-night" x="0" y="0" width="${X(dawnM).toFixed(1)}" height="${H - bot}"/><rect class="tc-night" x="${X(duskM).toFixed(1)}" y="0" width="${(W - X(duskM)).toFixed(1)}" height="${H - bot}"/>`;
  if (pts.length > 1) svg += `<path class="tc-curve" d="M${X(pts[0][0]).toFixed(1)},${Y(lo).toFixed(1)} ${pts.map(p => `L${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' ')} L${X(pts[pts.length - 1][0]).toFixed(1)},${Y(lo).toFixed(1)}Z"/>`;
  svg += `<line class="tc-axis" x1="0" x2="${W}" y1="${H - bot}" y2="${H - bot}"/>`;
  for (const [m, t] of [[360, '6 AM'], [720, 'Noon'], [1080, '6 PM']]) svg += `<text class="tc-txt" x="${X(m)}" y="${H - 6}" text-anchor="middle">${t}</text>`;
  for (const e of ev) if (e.x >= 0 && e.x <= 1440) {
    const x = Math.min(W - 26, Math.max(26, X(e.x))), y = Y(e.v);
    svg += `<circle cx="${X(e.x).toFixed(1)}" cy="${y.toFixed(1)}" r="2.6" fill="#1d6fe0"/><text class="tc-lbl" x="${x.toFixed(1)}" y="${(e.h ? y - 6 : Math.min(H - bot - 3, y + 13)).toFixed(1)}" text-anchor="middle">${e.v.toFixed(1)}′ ${clock12(e.t.slice(11, 16)).replace(':00', '').replace(' ', '')}</text>`;
  }
  svg += `<line class="tc-now" x1="${X(nowMin).toFixed(1)}" x2="${X(nowMin).toFixed(1)}" y1="2" y2="${H - bot}"/></svg>`;
  $('#tideChart').innerHTML = svg;
  const upcoming = ev.filter(e => e.x >= nowMin - 120).slice(0, 6);
  const dayName = e => { const k = dayIdx(e.t); return k === 0 ? 'today' : k === 1 ? 'tomorrow' : WEEKDAY[new Date(Date.parse(e.t.slice(0, 10)) + 43200000).getUTCDay()]; };
  $('#tideList').innerHTML = upcoming.map(e => `<li class="${e.x < nowMin ? 'past' : ''}"><b>${e.h ? 'High' : 'Low'}</b> ${e.v.toFixed(1)} ft · ${clock12(e.t.slice(11, 16))} <small>${dayName(e)}</small></li>`).join('');
  $('#tideNote').textContent = `NOAA tide predictions for ${st[1]} (station ${st[0]}), feet above mean lower low water. Shading marks first and last light. Times are Pacific.`;
}
setInterval(() => { if (!$('#p-today').hidden) renderTides(); }, 300000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && tideFor && !tideFor.endsWith(laParts(new Date(Date.now() - 864e5)).day)) loadTides(); });

function renderToday() {
  const h = D.headline, st = D.stats;
  $('#h1').textContent = h.h1;
  $('#lede').innerHTML = esc(h.lede).replace(/&lt;(\/?)strong&gt;/g, '<$1strong>');
  $('#facts').innerHTML = [
    ['Buoys through', h.buoyEnd],
    ['Sharp satellite', `${lab(D.sdays[0])}–${lab(D.sdays[D.sdays.length - 1])}`],
    ['Satellite blend', `${lab(D.days[0])}–${lab(D.days[D.days.length - 1])}`],
    ['Accuracy check', `${st.loo.toFixed(2)}°F typical miss at buoys it never saw (${st.nbuoy} buoys)`],
    ['Water color', D.chl ? `newest clear view per spot: ${D.chl.days.join(', ')}` : 'not in today’s build'],
  ].map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('');
  $('#buoyTable tbody').innerHTML = D.buoys.map(b => `<tr><td>${esc(b.name.split(/[-,(]/)[0].trim())}<br><span class="fine">${esc(b.id)}${b.used ? '' : ' · not used'}</span></td><td class="n">${b.f != null ? b.f.toFixed(1) + '°' : '—'}</td><td class="n">${b.f24 != null ? b.f24.toFixed(1) + '°' : '—'}</td></tr>`).join('');
  const m = h.buoyEnd.match(/^(\w+) \w+ \d+, (.+?) PST$/);
  $('#stamp').textContent = `Temps ${lab(st.fromSharp)} · buoys ${m ? m[1] + ' ' + m[2] : h.buoyEnd}`;
}

// ---------- load ----------
async function load() {
  try {
    const [a, b] = await Promise.all([fetch('data/app.json', { cache: 'no-cache' }).then(r => r.json()), fetch('data/spots.json').then(r => r.json())]);
    D = a; SP = b; G = D.grid;
    temp = sampler(unpack(D.temp), 100); depth = sampler(unpack(D.depth), 1, -1);
    if (D.chl) { chlNow = sampler(unpack(D.chl.now), 1000); chlAge = unpack(D.chl.age); }
    if (S.port >= SP.ports.length) S.port = 0;
    const opts = SP.ports.map((p, i) => `<option value="${i}">${esc(p.n)}</option>`).join('');
    $('#port').innerHTML = opts; $('#port2').innerHTML = opts; $('#port').value = $('#port2').value = S.port;
    buildLines(); buildMarkers(); drawMarks(); drawSaved(); renderSpots(); renderToday(); computeRange(); apply(); water.redraw();
    loadTides(); loadCurrents();
    document.body.dataset.ready = '1';
  } catch (e) {
    console.error(e); $('#stamp').textContent = 'Couldn’t load today’s data';
    toast('Couldn’t load today’s data. The chart and bottom relief still work.', 5000); apply(); drawMarks();
  }
}
// a track that was recording when the app closed is saved, not lost
const live = store.get('trackLive', null);
if (live && live.pts && live.pts.length >= 2) { saveTrack({ start: live.start, pts: live.pts, dist: live.dist || 0 }); store.set('trackLive', null); setTimeout(() => toast('Saved an unfinished track to Mine.', 4000), 1500); }
$('#ver').textContent = VERSION;
window.addEventListener('sfc-test-view', e => map.setView([e.detail.lat, e.detail.lon], e.detail.z, { animate: false }));
apply(); load();
})();
