/* SoCal Fish Charts v0.1 — Leaflet app. Data: data/app.json (rebuilt daily) and data/spots.json. */
(() => {
'use strict';
const CFG = {
  paywall: false,                 // turn on when subscriptions go live
  showPrivateSpots: false,        // friends' private marks never ship in the public app
  start: { lat: 33.22, lon: -117.78, z: 9 },
  bounds: [[31.9, -120.3], [34.1, -116.7]],
  chart: 'https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/MapServer/exts/MaritimeChartService/MapServer/export',
  relief: 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic_hillshade/ImageServer/exportImage',
  dem: 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer',
};
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const store = {
  get(k, d) { try { const v = localStorage.getItem('sfc.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('sfc.' + k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
};
const toast = (msg, ms = 2600) => { const t = $('#toast'); t.textContent = msg; t.hidden = false; clearTimeout(toast.h); if (ms) toast.h = setTimeout(() => { t.hidden = true; }, ms); };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const lab = s => `${MON[+s.slice(5, 7) - 1]} ${+s.slice(8, 10)}`;
const dmStr = (v, pos, neg) => { const a = Math.abs(v), d = Math.floor(a), m = (a - d) * 60; return `${d}° ${m.toFixed(3).padStart(6, '0')}′ ${v >= 0 ? pos : neg}`; };
const gps = ll => `${dmStr(ll.lat, 'N', 'S')} · ${dmStr(ll.lng, 'E', 'W')}`;
const nmBetween = (a, b) => map.distance(a, b) / 1852;
const bearing = (a, b) => { const r = Math.PI / 180, y = Math.sin((b.lng - a.lng) * r) * Math.cos(b.lat * r), x = Math.cos(a.lat * r) * Math.sin(b.lat * r) - Math.sin(a.lat * r) * Math.cos(b.lat * r) * Math.cos((b.lng - a.lng) * r); return (Math.atan2(y, x) / r + 360) % 360; };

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
map.attributionControl.setPrefix(false);
for (const [n, z] of [['relief', 200], ['chart', 250], ['water', 350], ['lines', 420], ['marks', 610]]) map.createPane(n).style.zIndex = z;
map.getPane('water').style.pointerEvents = 'none';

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
const relief = new ExportLayer('', { base: CFG.relief, extra: '&renderingRule=' + RR, pane: 'relief', tileSize: 256, maxZoom: 17, maxNativeZoom: 16, attribution: 'Relief: NOAA NCEI' });
const chart = new ExportLayer('', { base: CFG.chart, dpi: true, pane: 'chart', tileSize: 512, maxZoom: 17, maxNativeZoom: 17, attribution: 'Chart: NOAA Office of Coast Survey · not for navigation' });
relief.addTo(map); chart.addTo(map);

// ---------- state ----------
const S = Object.assign({ mode: 'gray', tone: 'gray', contrast: 1.5, chartOp: .7, ov: 'temp', ovOp: .8, stretch: true,
  breaks: true, iso: false, fm: true, spots: true, buoys: true, marks: true, port: 0, preset: null }, store.get('state', {}));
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
    m.on('click', e => { L.DomEvent.stopPropagation(e); showReadout(L.latLng(s.lat, s.lon), s); });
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
  const el = $('#legend');
  if (!D || S.ov === 'none' || S.mode !== 'temps') { el.hidden = true; return; }
  if (S.ov === 'chl') { const [a, b] = D.chl.range; el.innerHTML = `<div>Water color, mg/m³ chlorophyll</div><div class="bar" style="background:${cssRamp(CHL)}"></div><div class="ends"><span>${(10 ** a).toFixed(2)} clear</span><span>${(10 ** b).toFixed(1)} green</span></div>`; }
  else el.innerHTML = `<div>Water temperature, °F</div><div class="bar" style="background:${cssRamp(SST)}"></div><div class="ends"><span>${range[0].toFixed(1)}</span><span>${range[1].toFixed(1)}</span></div>`;
  el.hidden = false;
}
let rt = null;
map.on('moveend', () => { if (!D || !S.stretch || S.ov !== 'temp') return; clearTimeout(rt); rt = setTimeout(() => { const o = range.join(); computeRange(); if (range.join() !== o) { water.redraw(); legend(); } }, 250); });
map.on('zoomend', () => { if (D && S.spots) buildMarkers(); });

// ---------- apply settings ----------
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
  for (const [layer, on] of [[breaks, S.breaks && S.mode === 'temps'], [iso, S.iso && S.mode === 'temps'], [fm, S.fm && S.mode !== 'chart'], [spotsL, S.spots], [buoysL, S.buoys], [marksL, S.marks]]) {
    if (on && !map.hasLayer(layer)) layer.addTo(map); if (!on && map.hasLayer(layer)) map.removeLayer(layer);
  }
  $$('#modes button').forEach(b => b.classList.toggle('on', b.dataset.mode === S.mode));
  $$('#tones button').forEach(b => b.classList.toggle('on', b.dataset.tone === S.tone));
  $$('#overlays button').forEach(b => b.classList.toggle('on', b.dataset.ov === S.ov));
  $$('#presets button').forEach(b => b.classList.toggle('on', b.dataset.preset === S.preset));
  $('#contrast').value = S.contrast; $('#contrastOut').textContent = `${(+S.contrast).toFixed(1)}×`;
  $('#chartOp').value = S.chartOp; $('#chartOpOut').textContent = `${Math.round(S.chartOp * 100)}%`;
  $('#ovOp').value = S.ovOp; $('#ovOpOut').textContent = `${Math.round(S.ovOp * 100)}%`;
  $('#stretch').checked = S.stretch;
  for (const [id, k] of [['lBreaks', 'breaks'], ['lIso', 'iso'], ['lFm', 'fm'], ['lSpots', 'spots'], ['lBuoys', 'buoys'], ['lMarks', 'marks']]) $('#' + id).checked = S[k];
  $('#tip').textContent = TIPS[S.preset] ? TIPS[S.preset]() : '';
  legend(); save();
}
const rockRule = () => new Date() <= new Date('2026-12-31T23:59:59-08:00')
  ? 'Through Dec 31, rockfish are legal only seaward of the 50 fm boundary line (CDFW). The yellow 50 fm line here is a depth contour, not the legal line, which is a set of waypoints.'
  : 'Groundfish rules changed Jan 1. Check CDFW’s current season and depth limits before keeping rockfish.';
const TIPS = {
  offshore: () => 'Pink lines are temperature breaks that showed up in the newest satellite maps. Tap anywhere for the temperature, depth and distance.',
  halibut: () => 'Gray relief shows bottom texture: smooth gray reads as sand or mud, grainy or blotchy as rock and reef. Turn up “Chart on top” to see soundings and the 30/60/120 ft lines over it.',
  rockfish: () => 'Reefs, ridges and high spots stand out as rough texture with hard light and shadow edges. ' + rockRule(),
  chart: () => 'NOAA’s nautical chart with soundings, depth contours, hazards and kelp. Not for navigation.',
};
const PRESETS = {
  offshore: { mode: 'temps', tone: 'gray', contrast: 1.2, chartOp: .15, ov: 'temp', ovOp: .82, breaks: true, fm: true },
  halibut: { mode: 'gray', tone: 'gray', contrast: 1.8, chartOp: .75, fm: false },
  rockfish: { mode: 'gray', tone: 'gray', contrast: 2.0, chartOp: .6, fm: true },
  chart: { mode: 'chart' },
};
function setPreset(p) {
  Object.assign(S, PRESETS[p], { preset: p });
  if (D) buildLines();
  if (p === 'halibut' && map.getZoom() < 12) toast('Zoom in close (zoom 12+) to read the bottom.');
  if (p === 'rockfish' && map.getZoom() < 11) toast('Zoom in on a bank or reef to read the high spots.');
  apply(); if (D) { computeRange(); water.redraw(); legend(); }
}

// ---------- tap readout ----------
let tapMarker = null;
async function preciseDepth(ll) {
  const geom = encodeURIComponent(JSON.stringify({ x: ll.lng, y: ll.lat, spatialReference: { wkid: 4326 } }));
  const url = `${CFG.dem}/identify?geometry=${geom}&geometryType=esriGeometryPoint&returnGeometry=false&returnCatalogItems=false&f=json`;
  const ctl = new AbortController(); const tm = setTimeout(() => ctl.abort(), 6000);
  try { const r = await fetch(url, { signal: ctl.signal }); const j = await r.json(); const v = parseFloat(j.value); return Number.isFinite(v) ? v : null; }
  catch (e) { return null; } finally { clearTimeout(tm); }
}
function depthText(m, approx) { if (m == null) return '—'; if (m >= 0) return 'land or dry'; const ft = -m * 3.28084; return `${approx ? '≈' : ''}${Math.round(ft)} ft · ${(ft / 6).toFixed(ft < 60 ? 1 : 0)} fm`; }
function showReadout(ll, spot = null, buoy = null) {
  const r = $('#readout');
  if (tapMarker) map.removeLayer(tapMarker);
  tapMarker = L.circleMarker(ll, { pane: 'marks', radius: 7, color: '#fff', weight: 3, fillColor: '#ff3d9a', fillOpacity: 1, interactive: false }).addTo(map);
  const t = temp ? temp(ll.lat, ll.lng) : null, c = chlNow ? chlNow(ll.lat, ll.lng) : null;
  const dCoarse = depth ? depth(ll.lat, ll.lng) : null, port = SP.ports[S.port];
  const pp = port ? L.latLng(port.lat, port.lon) : null;
  const cls = v => v < .12 ? 'clear blue' : v < .25 ? 'blue-green' : v < .6 ? 'green' : 'dirty green';
  const ageI = c != null && chlAge ? chlAge[Math.round((ll.lat - G.lat0) / G.res) * G.nx + Math.round((ll.lng - G.lon0) / G.res)] : -1;
  r.innerHTML = `
    <div class="pos"><span>${esc(gps(ll))}</span><button class="x" type="button" aria-label="Close">×</button></div>
    ${spot ? `<div><strong>${esc(spot.n)}</strong>${spot.dep ? ` · ${esc(spot.dep)}` : ''}${spot.note ? `<br><span class="fine">${esc(spot.note)}</span>` : ''}</div>` : ''}
    ${buoy ? `<div><strong>Buoy ${esc(buoy.id)}</strong> · ${esc(buoy.name)}<br><span class="fine">Latest ${buoy.f != null ? buoy.f.toFixed(1) + '°F' : '—'}, 24-hour average ${buoy.f24 != null ? buoy.f24.toFixed(1) + '°F' : '—'}</span></div>` : ''}
    <dl>
      <dt>Water</dt><dd><span class="big">${t != null ? t.toFixed(1) + '°F' : '—'}</span> <span class="fine">best guess, buoys through ${esc(D ? D.headline.buoyEnd : '')}</span></dd>
      <dt>Color</dt><dd>${c != null ? `${(10 ** c).toFixed(2)} mg/m³ · ${cls(10 ** c)}${ageI >= 0 && D.chl ? ` · seen ${esc(D.chl.days[ageI])}` : ''}` : 'cloud or no reading'}</dd>
      <dt>Depth</dt><dd id="rdDepth">${depthText(dCoarse == null ? null : -dCoarse, true)} <span class="fine">coarse grid, checking NOAA…</span></dd>
      ${pp ? `<dt>From</dt><dd>${nmBetween(pp, ll).toFixed(1)} nm at ${Math.round(bearing(pp, ll)).toString().padStart(3, '0')}°T from ${esc(port.n)}</dd>` : ''}
    </dl>
    <div class="row"><button class="btn" type="button" id="markIt">Mark it</button><button class="btn ghost" type="button" id="copyIt">Copy GPS</button></div>`;
  r.hidden = false;
  r.querySelector('.x').onclick = () => { r.hidden = true; if (tapMarker) { map.removeLayer(tapMarker); tapMarker = null; } };
  r.querySelector('#markIt').onclick = () => addMark(ll, spot ? spot.s : '');
  r.querySelector('#copyIt').onclick = () => copy(`${ll.lat.toFixed(5)}, ${ll.lng.toFixed(5)}  (${gps(ll)})`);
  preciseDepth(ll).then(m => { const el = $('#rdDepth'); if (!el) return; if (m != null) el.innerHTML = `<strong>${depthText(m, false)}</strong> <span class="fine">NOAA depth mosaic</span>`; else el.querySelector('.fine').textContent = 'coarse grid (NOAA lookup unavailable offline)'; });
}
map.on('click', e => showReadout(e.latlng));
map.on('contextmenu', e => { addMark(e.latlng, ''); });
async function copy(text) { try { await navigator.clipboard.writeText(text); toast('Copied'); } catch (e) { toast(text, 6000); } }

// ---------- my marks ----------
let marks = store.get('marks', []);
function drawMarks() {
  marksL.clearLayers();
  marks.forEach((m, i) => {
    const mk = L.circleMarker([m.lat, m.lon], { pane: 'marks', radius: 6, color: '#fff', weight: 2, fillColor: '#1d6fe0', fillOpacity: 1 });
    mk.bindTooltip(esc(m.name), { className: 'lbl', direction: 'right', offset: [8, 0], permanent: true });
    mk.on('click', e => { L.DomEvent.stopPropagation(e); showReadout(L.latLng(m.lat, m.lon)); });
    marksL.addLayer(mk);
  });
  $('#markList').innerHTML = marks.length ? marks.map((m, i) => `<li><span class="t">${esc(m.name)}<small>${esc(gps(L.latLng(m.lat, m.lon)))}</small></span>
    <button type="button" data-go="${i}">Go</button><button type="button" data-ren="${i}">Rename</button><button type="button" data-del="${i}" aria-label="Delete">✕</button></li>`).join('')
    : '<li><span class="t">No marks yet.</span></li>';
}
function addMark(ll, name) {
  marks.push({ name: name || `Mark ${marks.length + 1}`, lat: +ll.lat.toFixed(6), lon: +ll.lng.toFixed(6), t: new Date().toISOString() });
  store.set('marks', marks); drawMarks(); toast(`Saved ${marks[marks.length - 1].name}`);
}
$('#markList').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.go) { const m = marks[+b.dataset.go]; map.setView([m.lat, m.lon], Math.max(map.getZoom(), 13)); showReadout(L.latLng(m.lat, m.lon)); sheet(false); }
  if (b.dataset.del) { const i = +b.dataset.del; const gone = marks.splice(i, 1)[0]; store.set('marks', marks); drawMarks(); toast(`Deleted ${gone.name}`); }
  if (b.dataset.ren) { const i = +b.dataset.ren, li = b.closest('li');
    li.innerHTML = `<input type="text" value="${esc(marks[i].name)}" style="flex:1;min-height:40px;font-size:16px;padding:0 8px;border-radius:8px;border:1px solid var(--line)"><button type="button" data-ok="${i}">Save</button>`;
    li.querySelector('input').focus(); }
  if (b.dataset.ok) { const i = +b.dataset.ok, v = b.closest('li').querySelector('input').value.trim(); if (v) { marks[i].name = v; store.set('marks', marks); } drawMarks(); }
});
$('#gpxBtn').onclick = () => {
  if (!marks.length) { toast('No marks to export yet.'); return; }
  const gpx = `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="SoCal Fish Charts" xmlns="http://www.topografix.com/GPX/1/1">\n${marks.map(m => `  <wpt lat="${m.lat}" lon="${m.lon}"><name>${esc(m.name)}</name><time>${m.t}</time></wpt>`).join('\n')}\n</gpx>\n`;
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([gpx], { type: 'application/gpx+xml' })); a.download = 'socal-fish-marks.gpx'; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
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
  const z0 = map.getZoom(), z1 = Math.min(z0 + 2, 16), b = map.getBounds(), urls = [];
  const layers = S.mode === 'chart' ? [chart] : S.chartOp > 0 ? [relief, chart] : [relief];
  for (let z = z0; z <= z1; z++) for (const L1 of layers) {
    const ts = L1.getTileSize().x, p1 = map.project(b.getNorthWest(), z).divideBy(ts).floor(), p2 = map.project(b.getSouthEast(), z).divideBy(ts).floor();
    for (let x = p1.x; x <= p2.x; x++) for (let y = p1.y; y <= p2.y; y++) urls.push(L1.getTileUrl({ x, y, z }));
  }
  if (urls.length > 1500) { toast(`That’s ${urls.length} map tiles. Zoom in a little and save in pieces (1,500 max).`, 4500); return; }
  let done = 0, failed = 0;
  toast(`Saving ${urls.length} map tiles…`, 0);
  const queue = urls.slice(), worker = async () => { while (queue.length) { const u = queue.shift(); try { await fetch(u, { mode: 'no-cors' }); } catch (e) { failed++; } done++; if (done % 20 === 0) toast(`Saving map tiles… ${done}/${urls.length}`, 0); } };
  await Promise.all([worker(), worker(), worker(), worker()]);
  toast(failed ? `Saved ${done - failed} tiles; ${failed} failed (no signal?)` : `Saved ${done} tiles for offline use`, 4000);
};
if ('serviceWorker' in navigator && location.protocol === 'https:') navigator.serviceWorker.register('sw.js').catch(() => {});

// ---------- panel ----------
const sheet = open => $('#sheet').classList.toggle('open', open ?? !$('#sheet').classList.contains('open'));
$('#grab').onclick = () => sheet(); $('#btnSheet').onclick = () => sheet();
$('#stamp').onclick = () => { tab('today'); sheet(true); };
const tab = name => { $$('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name)); $$('.panel').forEach(p => { p.hidden = p.id !== 'p-' + name; }); };
$$('.tabs button').forEach(b => b.onclick = () => { tab(b.dataset.tab); sheet(true); });
$('#modes').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.mode = b.dataset.mode; S.preset = null;
  if (S.mode === 'temps' && S.ov === 'none') S.ov = 'temp'; apply(); if (D) { water.redraw(); } };
$('#presets').onclick = e => { const b = e.target.closest('button'); if (b) setPreset(b.dataset.preset); };
$('#tones').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.tone = b.dataset.tone; apply(); };
$('#overlays').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.ov = b.dataset.ov; S.preset = null; if (S.ov === 'chl' && !(D && D.chl)) { S.ov = 'temp'; toast('No water-color data in today’s build.'); }
  if (S.ov !== 'none') S.mode = 'temps'; else if (S.mode === 'temps') S.mode = 'gray'; apply(); if (D) { computeRange(); water.redraw(); legend(); } };
for (const [id, k, fmt] of [['contrast', 'contrast'], ['chartOp', 'chartOp'], ['ovOp', 'ovOp']]) $('#' + id).addEventListener('input', e => { S[k] = +e.target.value; apply(); });
$('#stretch').onchange = e => { S.stretch = e.target.checked; computeRange(); water.redraw(); apply(); };
for (const [id, k] of [['lBreaks', 'breaks'], ['lIso', 'iso'], ['lFm', 'fm'], ['lSpots', 'spots'], ['lBuoys', 'buoys'], ['lMarks', 'marks']]) $('#' + id).onchange = e => { S[k] = e.target.checked; apply(); };
$('#port').onchange = e => { S.port = +e.target.value; save(); renderSpots(); };

function renderSpots() {
  const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null;
  const rows = visibleSpots().map(s => ({ s, d: pp ? nmBetween(pp, L.latLng(s.lat, s.lon)) : 0, t: temp ? temp(s.lat, s.lon) : null })).sort((a, b) => a.d - b.d);
  $('#spotList').innerHTML = rows.map(({ s, d, t }) => `<li><span class="t">${esc(s.n)}<small>${s.dep ? esc(s.dep) + ' · ' : ''}${d.toFixed(1)} nm at ${Math.round(bearing(pp, L.latLng(s.lat, s.lon))).toString().padStart(3, '0')}°T</small></span>
    <span class="v">${t != null ? t.toFixed(1) + '°' : '—'}</span><button type="button" data-spot="${esc(s.id)}">Show</button></li>`).join('');
  $('#spotsNote').textContent = port ? `${rows.length} spots, nearest first from ${port.n}. Temperatures are today’s best guess.` : '';
}
$('#spotList').addEventListener('click', e => { const b = e.target.closest('button[data-spot]'); if (!b) return; const s = SP.spots.find(x => x.id === b.dataset.spot);
  map.setView([s.lat, s.lon], Math.max(map.getZoom(), 12)); showReadout(L.latLng(s.lat, s.lon), s); sheet(false); });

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
    $('#port').innerHTML = SP.ports.map((p, i) => `<option value="${i}">${esc(p.n)}</option>`).join(''); $('#port').value = S.port;
    buildLines(); buildMarkers(); drawMarks(); renderSpots(); renderToday(); computeRange(); apply(); water.redraw();
    document.body.dataset.ready = '1';
  } catch (e) {
    console.error(e); $('#stamp').textContent = 'Couldn’t load today’s data';
    toast('Couldn’t load today’s data. The chart and bottom relief still work.', 5000); apply(); drawMarks();
  }
}
window.addEventListener('sfc-test-view', e => map.setView([e.detail.lat, e.detail.lon], e.detail.z, { animate: false }));
apply(); load();
})();
