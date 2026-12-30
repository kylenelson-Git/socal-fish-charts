/* Bottom in 3-D screen and layer interfaces. */
(() => {
'use strict';

// App entrances: #b3dReadout follows #markIt in #readout .row and uses .xb
// below 360 px. #b3dMenu is the tile after Relief in #botBar, which moves between
// the Bottom tray and #optPanel (Layers). Use the same button in both hosts.
// Entrance messages and retry buttons: #b3dReadoutStatus, #b3dReadoutRetry,
// #b3dMenuStatus, #b3dMenuRetry. Loading or capability errors leave the
// originating panel open. Close the menu only once the screen opens.
//
// #b3dScreen is the modal dialog, named by #b3dTitle. Header: #b3dBack,
// #b3dTitle, #b3dPlace and #b3dGoTo. Controls: #b3dDepth, #b3dTemp,
// #b3dRock (the state's rock map, when the app has it), #b3dCurrent,
// #b3dNorth and its #b3dNeedle. #b3dTempReason explains a disabled mode.
// #b3dStage holds #b3dCanvas, #b3dOverlay (pointer-transparent SVG in CSS pixels),
// #b3dLabels (repeated .b3dLabel elements and .b3dLeader lines), and #b3dPin.
// Key: #b3dKey, #b3dKeyTitle, #b3dKeyRamp, #b3dKeyLow, #b3dKeyHigh, #b3dKinds (rock).
// Lines: #b3dStatus (loading and depth availability), #b3dRetry (button),
// #b3dUncertain, #b3dAreaHint, #b3dAreaStatus, #b3dWarning, #b3dScale,
// #b3dSource and #b3dTempCredit. #b3dPick shows #b3dPickTitle and #b3dPickText.
// #b3dCredits opens the shared #credCard dialog, whose close button is
// #b3dCreditsClose while opened from the screen.

// window.SFCBottomScreen.open({latlng, name, returnFocus, host, data, atBoat})
// starts one screen session after the files load and can() succeeds.
// latlng is {lat, lng} in degrees, name is optional (host.formatPosition
// formats the fallback), and returnFocus is the readout button or Bottom.
// host.openCredits(button), host.showGoTo(), and host.formatPosition(latlng)
// use the app's existing UI. Optional host.positionStatus() returns the
// current {short, aloud} caution or null. The screen owns history, focus, inert state,
// warning and Go To placement, and one active renderer. Back, Escape and
// phone Back close it, as do app transitions via close('app'). Remove the
// screen's history entry, restore the map and return focus on normal Back.
// close(reason) is idempotent. 'back' consumes the entry, 'popstate' has
// already consumed it, and 'app' closes before the next app action.

// data uses the app's already selected map sources, with coordinates in degrees:
// getDepth(z, x, y) is SFCDepth.get. doubt is [south, west, north, east][]
// from SFCDepth.DOUBT plus the next two FALSE_BOTTOM boxes, normalized.
// depth = {color(feet), range: [low, high], ramp} uses the active FLUT and
// Relief key. temp is null or {sample(latlng), color(fahrenheit), range:
// [low, high], ramp, day, credit}. Use tempBy's value path without its readout
// side effect, the active SST LUT and fit, and the selected day's display label.
// Both color functions return [r, g, b] (0–255), and ramp is CSS background.
// names is {latlng, name, note?}[] from the public place lists and shipped
// spots. border is [lat, lng][] from the map boundary. inMexico(latlng)
// and mexicoNote carry the map's test and wording. areas is null when
// unavailable, else {name, rule, noTake, rings}[], with rings of [lat, lng].
// mpaAt(latlng) returns the preferred area or null using the map's areasAt.
// depthText(feet, uncertain) uses the map readout wording for the grid depth.
// loadAreas() uses the app's reserve loader and resolves to the same areas
// shape or null. The screen requests it once if absent and uses the result
// only for a current session. [] is a loaded list with no areas.

// window.SFCBottomLayer.create({terrain, data, signal, toSample, toLatLng})
// runs once per screen, before preparing the first gathered grid. terrain
// is SFCBottom3D, and signal aborts on close. toSample(grid, latlng) gives
// fractional {x, y} east and south from the first sample. toLatLng(grid, x, y)
// reverses it. Both use linear longitude and Mercator rows from the gather
// bounds (lat1 north, lat0 south) and keep longitude on the grid's axis.
// The layer returns {prepare, paint, mount, setAreas, free}:
//   prepare(grid) -> {doubt, allUncertain}. Grid is gather()'s
//     {d,w,h,lat0,lat1,lon0,lon1,mx,my,missing}. d is feet down positive,
//     NaN for gaps. mx/my are meters. doubt is [x0,y0,x1,y1][] in samples.
//   paint(grid, prepared, mode) -> {image, key: {title, low, high, ramp}}.
//     mode is 'depth' or 'temp'. key labels are display strings. The layer
//     returns terrain.skin() ImageData using stretch 4, doubt and the map
//     colors. Water without a temp reading uses [150,150,150] before lighting.
//   mount({canvas, view, grid, prepared, overlay, labels}) -> {render, pick, free}.
//     The screen calls it for each new view after paint and view creation.
//   setAreas(areas) updates reserve geometry for the next render.
//   free() releases the session's layer state after its mounted view is freed.
//
// On each terrain onmove (no arguments), call mounted.render({width, height,
// avoid}) in canvas-local CSS pixels. avoid is [{left, top, right, bottom}]
// for visible controls and plates, measured by the screen outside the frame
// loop. Render updates area/border geometry and up to eight public labels
// using view.at(sampleX, sampleY) -> {x,y,hidden,out}. Hidden or out points
// are omitted. Labels use transforms and avoid each other and the controls.
// render returns {uncertainVisible, areasVisible} for the screen's lines.
// The screen qualifies gestures and calls mounted.pick(x, y) only for a tap,
// in canvas-local CSS pixels. The layer uses view.pick(x,y) -> {x,y} or null
// and returns {title,text} (plain strings) or null. A rule or Mexico notice
// also carries depth (the map reading or uncertainty) and protectedArea for
// a reserve. Read the depth first, then every applicable note. The screen
// owns the pick result, mode buttons and aria-pressed, key, north and back.
// Mode changes update the key and call view.skin(image) on the current view.
//
// Four squares, 40, 10, 4 and 1.5 nm wide (NM). The screen opens on the third, the
// bank itself. Coming closer than the next square's width / ENTER for 500 ms loads
// that one; zooming out past its own width / ENTER, or off its edge, goes back to
// the wider one, loaded then if it wasn't before. If the bank's square can't be
// had, the widest opens instead. Depth arrays are held for the way back, with one
// live renderer. layer.paint also returns lines (feet between depth lines, given
// to view as lines) and facing (some side is marked), and mounted.settle(layout)
// runs when the picture rests: numbers, arrows, and the current at its middle.
// data.current(latlng, at) is {u, v, kn, words, from} or null, from the app's latest usable
// reading, or for a later hour (at, ms) from the forecast it has: data.ahead(latlng, at) says whether
// that goes by the hour there, data.clock(at) names it. One hour, picked here, feeds pink, arrows and words; data.own() is the angler's own spots, [{name, lat, lng}], never sent.
// data.boat() is null, or where the app last saw the boat: {lat, lng, cog (degrees true, null when it
// isn't moving), old (it may be somewhere else by now), say (the app's own words for that)}.
// data.drift() is the planner's seen(): the same line, fan, closed parts and sentences as its card.
// Both are read once a second; mounted.steer(boat, drift) draws them and returns the depths along them.
// atBoat: latlng is the boat's place, so its position stands in the title and there's no pin.
// Use view.look() ({turn,tilt,zoom,x,y}) to keep the orientation and center
// across grids. Keep the wide grid for return past the finer view's edge.
// Serialize finer loads and ignore results after close. Each
// terrain.view(canvas, {...grid, stretch:4, minZoom, doubt, skin:image, onmove}) uses
// a fresh canvas with the same ID. On swap or close, free the mounted layer
// before view.free() and remove the canvas. Cancel screen listeners and
// timers on close. Context restoration uses the renderer's current view.

const NM = [40, 10, 4, 1.5], WIDE = 0, BANK = 2, CLOSE = 3, ENTER = .75;
const WAIT = {bank: 5000, saved: 3000, wide: 20000}, LATE = new Error('Too slow');
let active = null;
let capable;

function close(reason = 'back') {
  active?.close(reason);
}

const mercator = lat => Math.asinh(Math.tan(lat * Math.PI / 180));
function toSample(grid, {lat, lng}) {
  const {lat0, lat1, lon0, lon1, w, h} = grid;
  const lon = lng + 360 * Math.round(((lon0 + lon1) / 2 - lng) / 360);
  const north = mercator(lat1);
  return {
    x: (lon - lon0) * (w - 1) / (lon1 - lon0),
    y: (north - mercator(lat)) * (h - 1) / (north - mercator(lat0))
  };
}

function toLatLng({lat0, lat1, lon0, lon1, w, h}, x, y) {
  const north = mercator(lat1);
  const row = north + (mercator(lat0) - north) * y / (h - 1);
  return {lat: Math.atan(Math.sinh(row)) * 180 / Math.PI, lng: lon0 + (lon1 - lon0) * x / (w - 1)};
}

// Convert the map's packed palettes to reusable RGB triples once per opening.
function palette(lut, low, high) {
  const colors = Array.from({length: lut.length / 3}, (_, i) =>
    [lut[i * 3], lut[i * 3 + 1], lut[i * 3 + 2]]);
  const last = colors.length - 1;
  return value => colors[Math.max(0, Math.min(last, Math.round((value - low) * last / (high - low))))];
}

function mapData(data) {
  const {depth, temp, names} = data;
  if (!depth.lut) return data;
  const {fit, ticks, stops} = depth;
  const top = fit && fit.hi < 1500 ? 900 : 4800;
  const percent = ft => Math.log1p(ft / 10) * 100 / Math.log1p(top / 10);
  const gradient = stops.map(([ft, r, g, b]) => `rgb(${r},${g},${b}) ${percent(ft)}%`);
  const result = {...data, get doubt() { return data.doubt; }, depth: {   // (doubt grows while a depth tile can't be had: read again, not copied)
    color: palette(depth.lut, 0, 6000),
    range: fit ? [fit.lo, fit.hi] : [ticks[1], ticks[ticks.length - 1]],
    ramp: `linear-gradient(90deg, ${gradient.join(',')})`
  }};
  if (temp) {
    const day = temp.day?.replace(/^(\d{4})-(\d{2})-(\d{2})$/, date =>
      new Date(date + 'T00:00Z').toLocaleDateString('en-US', {month:'short', day:'numeric', timeZone:'UTC'}));
    result.temp = {...temp, day, color: palette(temp.lut, ...temp.range)};
  }
  const places = [];
  function add(name, lat, lng, note) {
    if (name && Number.isFinite(lat) && Number.isFinite(lng)) places.push({name, latlng: {lat, lng}, note});
  }
  for (const [name, lat, lng] of names.towns || []) add(name, lat, lng);
  for (const c of names.canyons || []) add(c.n, c.lat, c.lon, c.note);
  for (const spot of names.spots) {
    if (!spot.private) add(spot.n, spot.lat, spot.lon);
  }
  result.names = places;
  return result;
}

function soundCell({d, w, h}, x, y) {
  for (let j = Math.max(0, y - 1); j <= Math.min(y, h - 2); j++) {
    for (let i = Math.max(0, x - 1); i <= Math.min(x, w - 2); i++) {
      const k = j * w + i;
      if (Number.isFinite(d[k]) && Number.isFinite(d[k + 1]) &&
          Number.isFinite(d[k + w]) && Number.isFinite(d[k + w + 1])) return true;
    }
  }
  return false;
}

// Compare great-circle distances using their half-angle sines. Only native
// water samples supported by at least one complete cell can be destinations.
const radians = Math.PI / 180, radius = 20 * 1852 / 6371000;
function nearestWater(grid, center, doubt) {
  const {d, w, h, lon0, lon1} = grid;
  const cos = Math.cos(center.lat * radians);
  const east = Float64Array.from({length: w}, (_, x) =>
    Math.sin((lon0 + (lon1 - lon0) * x / (w - 1) - center.lng) * radians / 2) ** 2);
  let best = Math.sin(radius / 2) ** 2, point;
  for (let y = 0; y < h; y++) {
    const {lat} = toLatLng(grid, 0, y);
    const north = Math.sin((lat - center.lat) * radians / 2) ** 2;
    if (north > best) continue;
    const weight = cos * Math.cos(lat * radians);
    for (let x = 0; x < w; x++) {
      if (!(d[y * w + x] > 0)) continue;
      const distance = north + weight * east[x];
      if (distance > best || !soundCell(grid, x, y)) continue;
      if (doubt.some(([l, t, r, b]) => x >= l && x <= r && y >= t && y <= b)) continue;
      best = distance;
      point = toLatLng(grid, x, y);
    }
  }
  return point;
}

// Public bank names refer to two-kilometer comparison squares. Exclude
// any detail footprint touching a square whose fine relief is unconfirmed.
const SURVEY_HOLDS = [
  [33.36, -119.04],   // Osborn. Coarser depths were upsampled at the mark.
  [32.655, -117.97],  // 43. Survey coverage alone cannot confirm the isolated peaks.
];
function intersectsSurveyHold({lat, lng}) {
  const reach = (1000 + .75 * 1852 + 5) / 111000;
  return SURVEY_HOLDS.some(([y, x]) => Math.abs(y - lat) <= reach &&
    Math.abs(x - lng) * Math.cos(lat * Math.PI / 180) <= reach);
}

function span(grid) {
  return Math.max((grid.w - 1) * grid.mx, (grid.h - 1) * grid.my);
}

function hasGaps(grid) {
  return grid.missing > 0 || grid.d.includes(NaN);
}

function screenElement() {
  const root = document.createElement('section');
  root.id = 'b3dScreen';
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-modal', 'true');
  root.setAttribute('aria-labelledby', 'b3dTitle');
  root.innerHTML = `
    <div id="b3dStage">
      <svg id="b3dOverlay" aria-hidden="true"></svg>
      <div id="b3dLabels"></div>
      <span id="b3dPin" hidden></span>
    </div>
    <div class="b3dTop">
      <div class="b3dBar">
        <button type="button" id="b3dBack" aria-label="Back">‹</button>
        <strong id="b3dTitle">Bottom in 3-D</strong>
        <span id="b3dPlace"></span>
        <button type="button" id="b3dGoTo" hidden aria-live="polite" aria-atomic="true">Go To<small></small></button>
      </div>
      <div class="b3dControls">
        <button type="button" id="b3dDepth" aria-pressed="true">Depth</button>
        <button type="button" id="b3dTemp" aria-pressed="false" aria-label="Water temp" aria-describedby="b3dTempReason">Temp</button>
        <button type="button" id="b3dRock" aria-pressed="false">Rock</button>
        <button type="button" id="b3dCurrent" aria-pressed="true">Current</button>
        <button type="button" id="b3dNorth" aria-label="North">N<span id="b3dNeedle"></span></button>
      </div>
      <div id="b3dTempReason" hidden></div>
      <div id="b3dKey" hidden>
        <strong id="b3dKeyTitle"></strong>
        <span id="b3dKeyLow"></span><span id="b3dKeyRamp"></span><span id="b3dKeyHigh"></span><span id="b3dKinds" hidden></span>
      </div>
      <div id="b3dWarning" role="status" hidden></div>
    </div>
    <div class="b3dBottom">
      <div class="b3dNotes">
        <button type="button" id="b3dBoat" hidden>Show your boat</button>
        <div id="b3dStatus" role="status">Loading the bottom…</div>
        <button type="button" id="b3dRetry" hidden>Try again</button>
        <div id="b3dUncertain" hidden>Gray stripes: depth uncertain</div>
        <div id="b3dAreaStatus" hidden>Protected areas aren't shown: the list hasn't loaded.</div>
        <div id="b3dAreaHint" hidden><strong>Protected areas here.</strong> Tap a red or purple area for its rule.</div>
        <div id="b3dHours" hidden>
          <button type="button" id="b3dEarlier" aria-label="One hour earlier">‹</button>
          <div><strong id="b3dHour">Now</strong>
            <input type="range" id="b3dHourIn" min="0" max="24" step="1" value="0" aria-label="Hour of the surface current">
            <div aria-hidden="true"><span>Now</span><span>+6 h</span><span>+12 h</span><span>+18 h</span><span>+24 h</span></div></div>
          <button type="button" id="b3dLater" aria-label="One hour later">›</button>
        </div>
        <div id="b3dFacts"><div id="b3dPick" role="status" hidden>
          <strong id="b3dPickTitle"></strong><span id="b3dPickText"></span>
          <span id="b3dBoundary" hidden>These boundaries are CDFW’s as of Jan 1, 2019 and aren’t the legal lines: check <a href="https://wildlife.ca.gov/OceanSportfishMap" target="_blank" rel="noopener noreferrer">CDFW’s map</a>.</span>
        </div>
        <p id="b3dTripRed" class="b3dRead" role="status" hidden></p>
        <div id="b3dTrip" class="b3dRead" hidden>
          <div><strong id="b3dUnder"></strong><span id="b3dDrifting"></span></div>
          <p id="b3dNext"></p>
          <svg id="b3dAlong" role="img" hidden></svg>
          <p id="b3dBasis"></p><p id="b3dTripWords"></p>
        </div>
        <p id="b3dTripNotes" class="b3dRead" hidden></p>
        <div id="b3dFlow" hidden><span id="b3dFlowText"></span><span id="b3dFacing" hidden><i></i>steep sides facing the surface current</span></div>
        <div id="b3dScale" hidden></div></div>
      </div>
      <div class="b3dFoot">
        <div><div id="b3dSource">NOAA depths · not for navigation</div><div id="b3dTempCredit" hidden></div></div>
        <button type="button" id="b3dCredits">All credits</button>
      </div>
    </div>`;
  return root;
}

// The depth along the drift by the minute, from where the boat was to the line's end, with "now" marked.
// Uncertain and missing depths leave it open.
function drawAlong(svg, {past, at, line}, W) {
  const points = [...past.filter(p => p.t < 0), {...at, t: 0}, ...line.filter(p => p.t > 0)], feet = points.map(p => p.feet).filter(f => f != null);
  svg.toggleAttribute('hidden', line.length < 2 || feet.length < 2);
  if (line.length < 2 || feet.length < 2) return svg.replaceChildren();
  const H = parseFloat(getComputedStyle(svg).height) || 62, low = 13, from = points[0].t, to = points[points.length - 1].t, high = Math.min(...feet), deep = Math.max(...feet), room = Math.max(deep - high, 6);
  const X = t => (t - from) / (to - from) * W, Y = f => 5 + (f - high) / room * (H - low - 12);
  const runs = [];
  points.forEach((p, i) => { if (p.feet == null) return; if (!i || points[i - 1].feet == null) runs.push([]); runs[runs.length - 1].push(p); });
  const node = (tag, at, text) => { const el = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in at) el.setAttribute(k, at[k]); if (text != null) el.textContent = text; return el; };
  const path = run => run.map((p, i) => (i ? 'L' : 'M') + X(p.t).toFixed(1) + ' ' + Y(p.feet).toFixed(1)).join('');
  const parts = [node('rect', {width: W, height: H - low, fill: '#4b5a64'})];
  for (const run of runs) {
    const a = X(run[0].t).toFixed(1), b = X(run[run.length - 1].t).toFixed(1), top = path(run);
    parts.push(node('path', {d: `M${a} 0V${H - low}H${b}V0Z`, fill: '#0b202e'}), node('path', {d: `${top}L${b} ${H - low}L${a} ${H - low}Z`, fill: '#2f86b8'}),
      node('path', {d: top, fill: 'none', stroke: '#fff', 'stroke-width': 2}));
    const shut = run.filter(p => p.bad);
    if (shut.length > 1) parts.push(node('path', {d: path(shut), fill: 'none', stroke: '#ff3b30', 'stroke-width': 4}));
  }
  parts.push(node('path', {d: `M${X(0).toFixed(1)} 0V${H - low}`, stroke: '#ff7a1a', 'stroke-width': 2.5}));
  for (const t of [0, 5, 10, 15]) if (t <= to + .01) {
    const last = t === 15 || t + 5 > to + .01, x = Math.max(13, Math.min(W - (last && t ? 20 : 4), X(t)));
    parts.push(node('text', {x: x.toFixed(1), y: H - 1.5, 'text-anchor': 'middle', fill: t ? '#ffe08a' : '#ffa566'}, t ? t + (last ? ' min' : '') : 'now'));
  }
  svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
  svg.replaceChildren(...parts);
}

function open({latlng, name, returnFocus, host, data, atBoat}) {
  if (active) return false;
  const terrain = window.SFCBottom3D;
  if (!['can', 'gather', 'skin', 'view'].every(key => typeof terrain?.[key] === 'function'))
    throw new Error('bottom3d.js');
  capable ??= terrain.can();
  if (!capable) {
    if (returnFocus?.id === 'b3dDrift') return false;   // the drift card says so itself
    const menu = document.getElementById('b3dMenu');
    const readout = document.getElementById('b3dReadout');
    const entry = returnFocus === readout ? readout : menu;
    if (entry) {
      const status = document.createElement('div');
      status.id = entry.id + 'Status';
      status.setAttribute('role', 'status');
      status.textContent = "This phone can't draw the bottom in 3-D.";
      entry.parentElement.after(status);
    }
    if (menu) menu.hidden = true;
    if (readout) readout.hidden = true;
    return false;
  }

  data = mapData(data);
  const controller = new AbortController();
  const {signal} = controller;
  let hour = 0;   // the clock hour whose water is shown (ms), 0 for now
  const layer = window.SFCBottomLayer?.create?.({terrain, data, signal, toSample, toLatLng,
    water: place => data.current?.(place, hour), later: () => hour ? data.clock(hour) : ''});
  if (!['prepare', 'paint', 'mount', 'setAreas', 'free'].every(key => typeof layer?.[key] === 'function')) {
    controller.abort();
    if (typeof layer?.free === 'function') layer.free();
    throw new Error('bottomlayer.js');
  }
  const root = screenElement();
  const find = selector => root.querySelector(selector);
  const stage = find('#b3dStage'), overlay = find('#b3dOverlay'), labels = find('#b3dLabels');
  const pin = find('#b3dPin'), status = find('#b3dStatus'), retry = find('#b3dRetry');
  const depth = find('#b3dDepth'), temp = find('#b3dTemp'), stone = find('#b3dRock'), north = find('#b3dNorth');
  const flow = find('#b3dCurrent');
  const back = find('#b3dBack'), credits = find('#b3dCredits'), goTo = find('#b3dGoTo');
  const held = [];
  const toast = document.getElementById('toast');
  const toastHome = document.createComment('Map notice');
  let grids = [], level = WIDE, detailRead, grid, prepared, canvas, view, mounted, anchor;
  let last, settle, scaleTimer, loadingFine, loadingWide, spare, told, tap, revision = 0, mode = 'depth', current = true;
  let minZoom = 1, canRefine = true, outward = false;
  const pointers = new Map(), pick = find('#b3dPick');
  let width, height, avoid = [], frame = 0;
  let seekingBoat = false, missedBoat = false, trip = null, tripKey, boatAt = null, boatShown = false;
  const tripBox = find('#b3dTrip'), boatButton = find('#b3dBoat');
  const hours = find('#b3dHours'), slider = find('#b3dHourIn');
  let drifting = false, painting = 0, slow = 0;
  let closing = false, creditCard, creditHome;
  const resize = new ResizeObserver(layout);
  const appChanges = new MutationObserver(syncApp);
  const session = {close: dismiss};

  function dismiss(reason) {
    if (active !== session) return;
    if ((reason === 'app' || reason === 'back') && history.state?.bottom3d) {
      if (!closing) history.back();
      closing = true;
      if (reason === 'back') return;
    }
    active = null;
    controller.abort();
    resize.disconnect();
    appChanges.disconnect();
    cancelAnimationFrame(frame);
    restoreCredits();
    releaseView();
    grids = [];
    layer.free();
    if (toast) toastHome.replaceWith(toast);
    root.remove();
    for (const node of held) node.inert = false;
    if (reason === 'app' || reason === 'route') return;
    // Wait for the browser to finish restoring focus to the map fragment.
    requestAnimationFrame(() => {
      if (active || location.href !== originURL) return;
      const trigger = document.getElementById(returnFocus?.id) || returnFocus;
      const fallback = trigger?.id === 'b3dReadout' ? '#rdMore' : '#btnLayers';
      const target = trigger?.getClientRects().length ? trigger : document.querySelector(fallback);
      target?.focus({preventScroll: true});
    });
  }

  function releaseView() {
    clearTimeout(scaleTimer);
    cancelFine();
    cancelAnimationFrame(frame);
    pointers.clear();
    tap = null;
    outward = false;
    clearPick();
    mounted?.free();
    view?.free();
    canvas?.remove();
    mounted = view = canvas = grid = prepared = last = trip = null;
    tripKey = undefined;
    boatShown = false;
    showTrip();
    overlay.replaceChildren();
    labels.replaceChildren();
    pin.hidden = true;
  }

  function restoreCredits() {
    if (!creditCard) return;
    if (!creditCard.hidden) creditCard.querySelector('.opx')?.click();
    for (const line of creditCard.querySelectorAll('.b3dSourceLine')) line.remove();
    creditCard.querySelector('.opx')?.removeAttribute('id');
    creditHome.replaceWith(creditCard);
    creditCard = creditHome = null;
    credits.focus({preventScroll: true});
  }

  // Whose depths the loaded square holds, in few words and in full.
  function sources() {
    const {lat0, lat1, lon0, lon1, detail, surveys} = grid;
    const usgs = detail ? !surveys || surveys.has('usgs') : grid.usgs;
    const sonar = surveys ? surveys.has('sonar') : grid.sonar && (window.SFCDepth?.banks?.() || []).some(([, s, w, n, e]) =>
      s < lat1 && n > lat0 && w < lon1 && e > lon0);
    const short = sonar ? (usgs ? 'USGS, NOAA and ship sonar' : 'NOAA and ship sonar') : usgs ? 'USGS and NOAA' : 'NOAA depths';
    return {short, full: [usgs && 'Depths: USGS and NOAA', !usgs && 'Depths: NOAA', sonar && 'Ship sonar: NOAA NCEI archive, cleaned by us'].filter(Boolean)};
  }

  function showCredits() {
    host.openCredits(credits);
    const card = document.getElementById('credCard');
    if (!card || card.hidden) return;
    creditCard = card;
    creditHome = document.createComment('Map credits');
    card.before(creditHome);
    root.append(card);
    appChanges.observe(card, {childList: true, attributes: true, attributeFilter: ['hidden']});
    syncApp();
  }

  function syncApp() {
    if (signal.aborted) return;
    if (document.body.dataset.sec !== section) return dismiss('route');
    if (creditCard) {
      if (creditCard.hidden) restoreCredits();
      else {
        // The app rebuilds its credits when the underlying map changes. Its
        // active layers may not include the water temperature shown here.
        const list = creditCard.querySelector('ul'), full = data.temp?.credit;
        const lines = [...(grid ? sources().full : []), mode === 'temp' && full, mode === 'rock' && data.rock?.credit].filter(Boolean);
        for (const line of list ? lines : []) {
          if (list.textContent.includes(line)) continue;
          const item = document.createElement('li');
          if (line === full) item.id = 'b3dWaterSource';
          item.className = 'b3dSourceLine';
          item.textContent = line;
          list.append(item);
        }
        const button = creditCard.querySelector('.opx');
        if (button && !button.id) {
          button.id = 'b3dCreditsClose';
          button.focus({preventScroll: true});
        }
      }
    }
    goTo.hidden = !document.querySelector('#navbar:not([hidden]), #navBack:not([hidden])');
    const position = goTo.hidden ? null : host.positionStatus?.();
    const detail = goTo.querySelector('small'), short = position?.short || '';
    const label = position?.aloud ? 'Go To. ' + position.aloud : 'Go To';
    if (detail.textContent !== short) detail.textContent = short;
    if (goTo.getAttribute('aria-label') !== label) goTo.setAttribute('aria-label', label);
    const warning = find('#b3dWarning');
    const words = [...[...document.querySelectorAll('#stamp .sl b')].map(el => el.textContent), mode === 'temp' && host.oldTemps?.()].filter(Boolean).join(' · ');
    if (warning.textContent !== words) warning.textContent = words;
    warning.hidden = !words;
  }

  function keydown(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopImmediatePropagation();
      if (creditCard) restoreCredits();
      else dismiss('back');
    }
    if (event.key !== 'Tab') return;
    const buttons = [...(creditCard || root).querySelectorAll('button:enabled, a[href], [tabindex="0"]')]
      .filter(el => el.getClientRects().length);
    const first = buttons[0], last = buttons[buttons.length - 1];
    if (document.activeElement === (event.shiftKey ? first : last)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    }
  }

  function layout() {
    if (signal.aborted) return;
    measure();
    if (view) render();
  }

  function measure() {
    fade();
    const bounds = stage.getBoundingClientRect();
    width = bounds.width;
    height = bounds.height;
    overlay.setAttribute('viewBox', `0 0 ${width} ${height}`);
    if (!view) return;
    avoid = [];
    const low = find('#b3dFacts').classList.contains('b3dSail') ? '.b3dNotes > *, .b3dFoot' : '.b3dBottom';   // (sideways the drift is drawn beside the panel)
    for (const node of root.querySelectorAll('.b3dBar, .b3dControls, #b3dKey, #b3dTempReason, #b3dWarning, #toast, #credCard, ' + low)) {
      const box = node.getBoundingClientRect();
      if (box.width && box.height) avoid.push({
        left: box.left - bounds.left, right: box.right - bounds.left,
        top: box.top - bounds.top, bottom: box.bottom - bounds.top
      });
    }
    view.size();
  }

  function render(still = false) {
    if (!mounted || signal.aborted) return;
    find('#b3dNeedle').style.transform = `rotate(${-view.look().turn}deg)`;
    const {x, y, hidden, out} = view.at(anchor.x, anchor.y);
    pin.hidden = !!(hidden || out || atBoat);
    if (!pin.hidden) {
      pin.style.transform = `translate(${x}px, ${y}px)`;
      avoid.push({left: x - 10, top: y - 10, right: x + 10, bottom: y + 10});
    }
    const seen = mounted.render({width, height, avoid, current, still}), {uncertainVisible, areasVisible} = seen;
    boatShown = !!seen.boat && !covered(seen.boat);
    if (!pin.hidden) avoid.pop();
    find('#b3dUncertain').hidden = !uncertainVisible;
    find('#b3dAreaHint').hidden = !areasVisible;
  }

  function press() {
    for (const [button, name] of [[depth, 'depth'], [temp, 'temp'], [stone, 'rock']]) button.setAttribute('aria-pressed', String(mode === name));
  }

  function showKey(key, mode) {
    const thermal = mode === 'temp', kinds = find('#b3dKinds');
    press();
    // The rock map's key: its colors, or in words that there's none here.
    kinds.hidden = !key.kinds || !!key.title;
    if (key.kinds && !kinds.childElementCount) for (const [color, name] of key.kinds) {
      const kind = kinds.appendChild(document.createElement('span'));
      kind.append(document.createElement('i'), name);
      kind.firstChild.style.background = `rgb(${color})`;
    }
    for (const part of ['Low', 'Ramp', 'High']) find('#b3dKey' + part).hidden = !!key.kinds;
    find('#b3dKeyTitle').hidden = !key.title;
    find('#b3dKeyTitle').textContent = key.title;
    find('#b3dKeyLow').textContent = key.low;
    find('#b3dKeyHigh').textContent = key.high;
    find('#b3dKeyRamp').style.background = key.ramp;
    find('#b3dKey').hidden = !thermal && !key.kinds && !!view?.lines;   // the lines carry the depths
    const credit = find('#b3dTempCredit');
    const full = thermal ? data.temp.credit : key.kinds && !key.title ? data.rock.credit : '';
    credit.textContent = full?.endsWith('NOAA CoastWatch, NASA JPL (MUR), NDBC/CDIP')
      ? 'NOAA, NASA and buoys' : full;
    credit.hidden = !full;
  }

  function recolor(next) {
    if (mode === next) return;
    const before = mode;
    mode = next;
    if (!view) return;
    if (mode === 'rock' && !grid.rock) {
      if (before === 'temp') repaint();
      return readRock();
    }
    sayRock('');
    repaint();
    retell();
  }

  // What a tap said is asked again, at the same place.
  function retell() {
    if (!pick.hidden && told) tell(mounted.about(told));
  }

  const ROCK_WAIT = 'Loading the rock map…', ROCK_LOST = 'Couldn’t load the rock map. Tap Rock to try again.';
  function sayRock(words) {   // the rock map's own words come after any other message, which stays
    const other = status.hidden ? '' : status.textContent.replace(ROCK_WAIT, '').replace(ROCK_LOST, '').trim();
    status.textContent = [other, words].filter(Boolean).join(' ');
    status.hidden = !status.textContent;
  }

  // The state's rock map for a square is loaded once, the first time Rock colors it, and kept with it.
  function rockOf(held) {
    return held.rocking ||= (async () => {
      const lats = Array.from({length: held.h}, (_, y) => toLatLng(held, 0, y).lat), lngs = Array.from({length: held.w}, (_, x) => toLatLng(held, x, 0).lng);
      const zoom = Math.round(Math.log2(2 * Math.PI * 6378137 * Math.cos((held.lat0 + held.lat1) * Math.PI / 360) / 256 / held.mx));
      held.rock = await data.rock.load(lats, lngs, zoom);
    })().catch(error => { held.rocking = null; throw error; });
  }

  // The depths stay until it's here. Without it the view goes back to Depth: nothing passes for sand because a file is missing.
  async function readRock() {
    const held = grid;
    press();
    sayRock(ROCK_WAIT);
    try { await rockOf(held); } catch { /* said below */ }
    if (signal.aborted || !view || grid !== held || mode !== 'rock') return;
    if (!held.rock) mode = 'depth';
    sayRock(held.rock ? '' : ROCK_LOST);
    repaint();
    retell();
  }

  function repaint() {
    const paint = layer.paint(grid, prepared, mode, current);
    view.skin(paint.image);
    showKey(paint.key, mode);
    syncApp();
    rest();
  }

  function toggleCurrent() {
    current = !current;
    flow.setAttribute('aria-pressed', String(current));
    if (view) newWater();
  }

  // The picture has come to rest: numbers on the lines, arrows, and the words below.
  // Pink, arrows and words come from one look at the water.
  function rest() {
    if (!view || signal.aborted) return;
    showHours();
    if (current && layer.changed?.(grid, prepared)) return newWater();
    showSpan();
    const {here, flowing} = mounted.settle?.({width, height, avoid, current}) || {};
    const still = !here || Math.hypot(here.u, here.v) * 1.94384 < .1;
    find('#b3dFlow').hidden = !current;
    nameHour(here || null);
    find('#b3dFlowText').textContent = (here ? here.words : hour ? 'No surface current forecast for ' + data.clock(hour) : 'No surface current reading') +
      (still && (flowing || prepared.facing) ? hour ? ' (middle of the view)' : ' in the middle of the view' : here ? '' : ' here');
    find('#b3dFacing').hidden = !(current && prepared.facing);
    render(true);
    showTrip();
  }

  // The app takes in new currents while this is open, and a reading grows too old.
  function lookAgain() {
    if (!view || !current || document.hidden || pointers.size) return;
    const was = hours.hidden;
    if (showHours() || layer.changed?.(grid, prepared)) newWater();
    else if (was !== hours.hidden || hour && +slider.value !== hourSteps()) rest();   // (the hour picked is one step nearer when the clock turns)
  }

  // What a tap said about the current was the old one: it's asked again, at the same place.
  function newWater() {
    clearTimeout(painting);
    painting = 0;
    repaint();
    retell();
  }

  const HOUR = 36e5, thisHour = () => Math.floor(Date.now() / HOUR) * HOUR;
  const hourSteps = () => hour ? Math.round((hour - thisHour()) / HOUR) : 0;

  // The slider is there where the app has a forecast by the hour. A drift is about now, and needs the room.
  // True when the hour went back to now with it.
  function showHours() {
    let there = false;
    if (view && current && !drifting && data.ahead) for (let i = 0; i < 25 && !there; i++)
      there = !!data.ahead(toLatLng(grid, (grid.w - 1) * (i % 5) / 4, (grid.h - 1) * Math.floor(i / 5) / 4), thisHour() + HOUR);
    const back = hour && (!there || hour <= Date.now());
    if (back) hour = 0;
    if (hours.hidden === there) {
      hours.hidden = !there;
      measure();
    }
    return back;
  }

  function nameHour(here) {
    const steps = hourSteps();
    const what = hour ? here === null ? 'no forecast' : 'forecast' : {radar: 'measured by radar', model: 'ocean model', navy: 'Navy drift model'}[here?.from];
    const name = hour ? data.clock(hour) : 'Now';
    find('#b3dHour').textContent = name + (what ? ' · ' + what : '');
    slider.value = steps;
    slider.setAttribute('aria-valuetext', name + (what ? ', ' + what : ''));
    slider.style.setProperty('--at', steps / 24);
    find('#b3dEarlier').setAttribute('aria-disabled', String(steps <= 0));   // (never disabled outright: the keyboard would lose its place)
    find('#b3dLater').setAttribute('aria-disabled', String(steps >= 24));
  }

  // The title goes with the finger; the picture follows as fast as this phone paints, and ends on the last hour picked.
  function pickHour(time) {
    hour = time > Date.now() ? Math.min(time, thisHour() + 24 * HOUR) : 0;
    nameHour();
    painting ||= setTimeout(() => {
      const start = performance.now();
      if (view && !signal.aborted) newWater();
      slow = performance.now() - start;
    }, Math.min(400, Math.max(40, slow)));
  }

  function faceNorth() {
    if (!view) return;
    cancelAnimationFrame(frame);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      view.look({turn: 0});
      return;
    }
    const from = (view.look().turn + 180) % 360 - 180;
    const start = performance.now();
    function turn(now) {
      const t = Math.min(1, (now - start) / 333);
      view.look({turn: from * (1 - t) ** 2});
      if (t < 1) frame = requestAnimationFrame(turn);
    }
    frame = requestAnimationFrame(turn);
  }

  function clearPick() {
    pick.hidden = true;
    showTrip();
  }

  // The boat and its drift, once a second: only marks and words change, nothing is loaded.
  function follow() {
    if (signal.aborted) return;
    boatAt = data.boat?.() || null;
    if (atBoat && boatAt) find('#b3dPlace').textContent = host.formatPosition(boatAt);
    if (!mounted?.steer) return showTrip();
    const drift = boatAt && data.drift?.() || null;
    if (drift?.dim) boatAt = {...boatAt, old: true};   // never livelier than the planner's own line
    if (drifting !== !!drift) {
      drifting = !!drift;
      if (showHours()) newWater();
    }
    const key = JSON.stringify([boatAt, drift]);
    if (key === tripKey) return showTrip();
    tripKey = key;
    trip = mounted.steer(boatAt, drift);
    showTrip();
    tellTrip(drift);
    measure();
    render(!pointers.size);
    showTrip();
  }

  function tellTrip(drift) {
    const say = (id, words) => { const el = find(id); if (el.textContent !== words) { el.textContent = words; el.scrollTop = 0; } el.hidden = !words; };
    // Closed water, and what else the planner notes, stay said whatever else is looked at, and wherever the boat is.
    say('#b3dTripRed', (drift?.red || []).join(' '));
    say('#b3dTripNotes', (drift?.notes || []).join(' '));
    if (!trip) return;
    if (missedBoat && trip.at.inside && trip.at.feet != null) { missedBoat = false; status.hidden = true; }
    const {at, line} = trip, live = !boatAt.old && !drift?.dim;
    const feet = at.feet == null ? '' : Math.round(at.feet).toLocaleString('en-US') + ' ft';
    say('#b3dUnder', boatAt.old ? 'Boat last seen here' + (feet && ' · ' + feet) : feet ? 'Under the boat ' + feet : at.uncertain ? 'Depth uncertain under the boat' : 'No depth here');
    say('#b3dDrifting', drift?.st === 'drift' && drift.kn != null ? ' · ' + (drift.kn < .1 ? 'barely moving' : `drifting ${drift.kn.toFixed(1)} kn ${drift.way}`.trim()) : '');
    say('#b3dNext', live ? trip.next : '');   // what's next is only said of a boat that's seen
    say('#b3dBasis', line.length > 1 && live ? `Line from your GPS, last ${Math.max(3, Math.min(10, Math.floor(drift.min)))} min` : '');
    say('#b3dTripWords', [boatAt.say, drift?.words].filter(Boolean).join(' '));
    const along = find('#b3dAlong');
    drawAlong(along, live ? trip : {...trip, line: []}, Math.max(240, find('#b3dFacts').clientWidth - 18));
    along.setAttribute('aria-label', 'Depth along the drift. ' + trip.next);
  }

  // Words that run on below their box fade at its foot.
  function fade() {
    for (const el of root.querySelectorAll('.b3dRead')) el.classList.toggle('b3dMore', el.scrollHeight - el.clientHeight - el.scrollTop > 3);
  }

  // The panels that stay, from the stage's own corner (a passing message isn't one).
  const panels = () => {
    const bounds = stage.getBoundingClientRect();
    return ['.b3dBar', '.b3dControls', '#b3dWarning', '#b3dKey', '#b3dFacts', '.b3dFoot'].map(q => find(q).getBoundingClientRect()).filter(box => box.width && box.height)
      .map(box => ({left: box.left - bounds.left, right: box.right - bounds.left, top: box.top - bounds.top, bottom: box.bottom - bounds.top}));
  };
  // The mark, or the ground under it, behind a panel.
  const covered = q => panels().some(box => q.x > box.left - 8 && q.x < box.right + 8 && (q.y > box.top - 4 && q.y < box.bottom || q.y - 74 > box.top - 16 && q.y - 74 < box.bottom + 16));

  // Turns nothing: moves the view until the boat, and as much of its line as there's room for, stands clear of the panels.
  // first: closer in for a slow drift, whose line would be a few pixels long, but not so close that finer depths are asked for.
  function sight(first) {
    if (!view || !trip?.at.inside) return;
    const {x, y} = trip.at, boxes = panels(), facts = boxes.find(box => box.top > height / 4 && box.right < width * .7);   // (held sideways the facts stand on the left)
    const left = facts ? facts.right : 0, top = Math.max(...boxes.filter(box => box.top < height / 4 && box.right > left).map(box => box.bottom)), bottom = Math.min(height, ...boxes.filter(box => box !== facts && box.top >= height / 4).map(box => box.top));
    view.look({x, y});
    const last = trip.line[trip.line.length - 1];
    if (first && level === BANK && last?.inside) {
      const a = view.at(x, y), b = view.at(last.x, last.y), long = Math.hypot(a.x - b.x, a.y - b.y), zoom = view.look().zoom;
      if (long > 0) view.look({zoom: Math.max(zoom, Math.min(1.95, zoom * 120 / long))});
    }
    // The view turns around the ground in its middle, which rises and falls as it's moved: small steps, by the ground's
    // average way over 300 m, and the best of them is kept.
    const reach = 300 / Math.max(grid.mx, grid.my), clamp = (v, high) => Math.max(0, Math.min(high, v));
    let best = null, least = Infinity;
    for (let i = 0; i < 16; i++) {
      const state = view.look(), q = view.at(x, y);
      if (!Number.isFinite(q.x)) break;
      const line = trip.line.filter(p => p.inside).map(p => view.at(p.x, p.y)).filter(p => Number.isFinite(p.x) && !p.out);
      const middle = (low, high, a, b, from, to) => Math.max(a - from, Math.min(b - to, (a + b - low - high) / 2));   // the whole in the middle, the boat always inside
      const dx = middle(Math.min(q.x - 16, ...line.map(p => p.x)), Math.max(q.x + 16, ...line.map(p => p.x)), left + 14, width - 14, q.x - 16, q.x + 16);
      const dy = middle(q.y - 94, Math.max(q.y + 8, ...line.map(p => p.y)), top + 6, bottom - 6, q.y - 94, q.y + 8), off = Math.hypot(dx, dy);
      if (off < least) { least = off; best = state; }
      if (off < 2) break;
      const slope = (a, b) => {
        const from = {x: clamp(state.x - a, grid.w - 1), y: clamp(state.y - b, grid.h - 1)}, to = {x: clamp(state.x + a, grid.w - 1), y: clamp(state.y + b, grid.h - 1)}, far = to.x - from.x + to.y - from.y;
        view.look(from); const p = view.at(x, y);
        view.look(to); const r = view.at(x, y);
        return {x: (r.x - p.x) / far, y: (r.y - p.y) / far};
      };
      const a = slope(reach, 0), b = slope(0, reach), det = a.x * b.y - b.x * a.y;
      if (!Number.isFinite(det) || Math.abs(det) < 1e-9) break;
      view.look({x: state.x + .7 * (dx * b.y - dy * b.x) / det, y: state.y + .7 * (dy * a.x - dx * a.y) / det});
    }
    if (best) view.look(best);
  }

  function showTrip() {
    tripBox.hidden = !trip?.at.inside || !pick.hidden;
    find('#b3dFacts').classList.toggle('b3dSail', !tripBox.hidden || !find('#b3dTripRed').hidden);
    boatButton.hidden = !view || !boatAt || (!!trip?.at.inside && boatShown && pick.hidden);
  }

  // Is a place on this square, and not at its very edge?
  const onSquare = (held, place, edge = 300) => {
    if (!held) return false;
    const {x, y} = toSample(held, place), a = edge / held.mx, b = edge / held.my;
    return x >= a && y >= b && x <= held.w - 1 - a && y <= held.h - 1 - b;
  };

  async function showBoat() {
    if (!boatAt || !view) return;
    if (onSquare(grid, boatAt) || trip?.at.inside && seekingBoat) {
      clearPick();
      showTrip();
      sight();
      return;
    }
    if (seekingBoat) return;
    const place = {lat: boatAt.lat, lng: boatAt.lng};
    let at = BANK, next = level === CLOSE && grids[BANK]?.prep && onSquare(grids[BANK], place) ? grids[BANK] : null;
    if (!next) {   // the view stays up till there's a better one
      seekingBoat = true;
      cancelFine();
      status.hidden = false;
      status.textContent = 'Loading the bottom around the boat…';
      try {
        next = await loadBank(place);
        const part = spare;
        if (!next && !signal.aborted) {
          at = WIDE;
          next = await within(WAIT.wide, quit => gather(place, WIDE, NM[WIDE], undefined, quit)).catch(() => null);
          if (!next && part) { at = BANK; next = part; }
        }
      } finally { seekingBoat = false; }
      if (signal.aborted) return;
    }
    const prep = next && (next.prep || layer.prepare(next));
    if (!next || prep.allUncertain) {
      status.textContent = next ? 'Depth uncertain around the boat.' : navigator.onLine ? 'No depths around the boat right now.' : 'No depths saved around the boat.';
      missedBoat = true;
      if (trip?.at.inside) sight();
      return;
    }
    latlng = place;
    atBoat = true;
    find('#b3dPlace').textContent = host.formatPosition(place);
    clearPick();
    grids = [];
    grids[at] = next;
    try { mountGrid(at, prep); } catch { failed(); }
  }

  function cancelFine() {
    clearTimeout(settle);
    detailRead?.abort();
    revision++;
  }

  function scheduleFine() {
    cancelFine();
    if (!view || level === CLOSE || !canRefine || pointers.size) return;
    if (span(grid) / view.look().zoom >= NM[level + 1] * 1852 / ENTER) return;
    if (level === BANK && !terrain.gatherDetail) return;
    const token = revision;
    settle = setTimeout(() => refine(token), 500);
  }

  // The grid size stays fixed while the camera moves. Measure the horizontal
  // distance between terrain hits on the middle row, inset for clipped edges.
  function showSpan() {
    if (!view || signal.aborted) return;
    const scale = find('#b3dScale');
    // Even when the entire visible strip lies on one side of the middle,
    // find its outer edges to within one CSS pixel. Never extrapolate into gaps.
    const edge = sign => {
      const lastPixel = Math.floor(width) - 1;
      const sample = n => view.pick(.5 + (sign < 0 ? n : lastPixel - n), height / 2);
      const step = Math.max(1, Math.floor(lastPixel / 48));
      for (let i = 0; i <= lastPixel; i += step) {
        let hit = sample(i);
        if (!hit) continue;
        let left = Math.max(0, i - step), right = i;
        while (right - left > 1) {
          const mid = (left + right) >> 1, point = sample(mid);
          if (point) { right = mid; hit = point; }
          else left = mid;
        }
        return hit;
      }
    };
    const a = edge(-1), b = edge(1);
    const miles = a && b && Math.hypot((b.x - a.x) * grid.mx, (b.y - a.y) * grid.my) / 1852;
    const factor = miles >= 10 ? 1 : miles < 1 ? 100 : 10;
    const label = Math.round(miles * factor) / factor;
    scale.textContent = 'Heights stretched 4 times' + (label > 0 ? ` · about ${label} nm across` : '');
    scale.hidden = false;
  }

  function moved() {
    if (!mounted || signal.aborted) return;
    clearTimeout(scaleTimer);
    scaleTimer = setTimeout(rest, 180);
    const next = view.look();
    if (last && ['turn', 'tilt', 'zoom', 'x', 'y'].some(key => next[key] !== last[key])) {
      clearPick();
      if (['No close survey here', "Couldn't load the wider view.", "Couldn't load the closer view."].includes(status.textContent)) {
        status.hidden = !hasGaps(grid);
        status.textContent = status.hidden ? '' : 'Some depths are missing.';
      }
      if (next.zoom > last.zoom) canRefine = true;
      const edge = next.x <= 0 || next.y <= 0 || next.x >= grid.w - 1 || next.y >= grid.h - 1;
      const zoomedOut = next.zoom <= minZoom && next.zoom < last.zoom;
      if (next.zoom > last.zoom) outward = false;
      if (level > WIDE && ((edge && next.zoom <= 1) || zoomedOut)) outward = true;
      last = next;
      if (outward && !pointers.size) return widen();
      scheduleFine();
    }
    render();
  }

  function camera() {
    const pose = view.look();
    const {x, y, turn, tilt, zoom} = pose;
    const hit = view.pick(width / 2, height / 2);
    return {turn, tilt, pose, detail: grid.detail, target: toLatLng(grid, x, y), distance: span(grid) / zoom,
      middle: hit && toLatLng(grid, hit.x, hit.y)};
  }

  // onmove runs on the next drawing frame, after a pending read can settle.
  function stillHere(saved) {
    if (!view) return false;
    const pose = view.look();
    return ['turn', 'tilt', 'zoom', 'x', 'y'].every(k => pose[k] === saved.pose[k]);
  }

  // Terrain on either side of the optical axis may have different slopes
  // on the two grids. Sliding by the apparent error can overshoot a ledge.
  // Instead, search along the heading for the closest visible projection.
  function alignMiddle(goal, turn) {
    const angle = turn * Math.PI / 180;
    const dx = Math.sin(angle) / grid.mx, dy = -Math.cos(angle) / grid.my;
    const bound = (p, d, n) => Math.abs(d) < 1e-12 ? Infinity : (d > 0 ? n - 1 - p : -p) / d;
    // Past the camera distance a projected point can be behind the eye,
    // reversing the error sign and sending the search towards the far edge.
    const limit = Math.min(.61 * span(grid) / view.look().zoom,
      bound(goal.x, dx, grid.w), bound(goal.y, dy, grid.h));
    if (!(limit > 0)) return false;
    let best = view.look(), error = Infinity;
    function tryOffset(offset) {
      const state = view.look({x: goal.x + dx * offset, y: goal.y + dy * offset});
      const pt = view.at(goal.x, goal.y);
      const diff = pt.y - height / 2;
      if (!pt.out && !pt.hidden && Math.abs(diff) < error) {
        best = state;
        error = Math.abs(diff);
      }
      return diff;
    }
    const start = Math.max(0, Math.min(limit,
      (best.x - goal.x) * grid.mx * Math.sin(angle) - (best.y - goal.y) * grid.my * Math.cos(angle)));
    const first = tryOffset(start);
    let lo = first < 0 ? start : 0, hi = first < 0 ? limit : start;
    for (let i = 0; i < 20 && error > .01; i++) {
      const mid = (lo + hi) / 2;
      if (tryOffset(mid) < 0) lo = mid;
      else hi = mid;
    }
    view.look(best);
    return error < 1;
  }

  function aim(saved) {
    const {turn, tilt, target, distance, middle} = saved;
    const zoom = span(grid) / distance;
    view.look({turn, tilt, zoom, ...toSample(grid, target)});
    // The screen midpoint is below the optical axis. Keep its ground point
    // stable when a change in resolution or the minimum zoom shifts it.
    if (!middle) return;
    const goal = toSample(grid, middle);
    if (grid.detail || saved.detail) {
      if (alignMiddle(goal, turn)) return;
      // New relief can hide the old midpoint or put the camera off the
      // edge. Keep the wider view instead of showing a different ledge.
      if (grid.detail) throw new Error('Center outside visible detail');
    }
    for (let i = 0; i < 3; i++) {
      const hit = view.pick(width / 2, height / 2);
      if (!hit) break;
      const dx = goal.x - hit.x, dy = goal.y - hit.y;
      if (Math.hypot(dx, dy) < .01) break;
      const {x, y} = view.look();
      view.look({x: x + dx, y: y + dy});
    }
  }

  function mountGrid(at, prep, saved) {
    const focused = canvas && document.activeElement === canvas;
    releaseView();
    level = at;
    grid = grids[level];
    grids.length = Math.min(grids.length, CLOSE);   // the closest look isn't held: a few hundred feet on, it's another one
    prepared = grid.prep = prep;
    grid.wider = level === CLOSE && grids[BANK]?.prep ? {grid: grids[BANK], prepared: grids[BANK].prep} : null;   // (the drift can run past this one's edge)
    const paint = layer.paint(grid, prepared, mode, current);
    canvas = document.createElement('canvas');
    canvas.id = 'b3dCanvas';
    canvas.setAttribute('role', 'application');
    canvas.setAttribute('aria-label', 'The bottom in 3-D. Arrow keys turn and tilt it, plus and minus zoom.');
    stage.prepend(canvas);
    anchor = toSample(grid, latlng);
    // As far out as where the wider square handed over to this one.
    minZoom = level === WIDE ? 1 : Math.min(1, ENTER * span(grid) / (NM[level] * 1852));
    view = terrain.view(canvas, {...grid, stretch: 4, lines: paint.lines, centerDepth: true, minZoom, doubt: prepared.doubt, skin: paint.image, onmove: moved});
    if (saved) aim(saved);
    else if (level === BANK) view.look({turn: 30, tilt: 42, zoom: 1.35});
    last = view.look();
    const result = layer.mount({canvas, view, grid, prepared, overlay, labels});
    if (!['render', 'pick', 'free'].every(key => typeof result?.[key] === 'function')) {
      if (typeof result?.free === 'function') result.free();
      throw new Error('Invalid terrain overlay');
    }
    mounted = result;
    follow();
    layout();
    if (focused) canvas.focus({preventScroll: true});
    showKey(paint.key, mode);
    rest();
    if (atBoat && !saved) sight(true);
    find('#b3dSource').textContent = sources().short + ' · not for navigation';
    status.hidden = !grid.detail && !hasGaps(grid);
    status.textContent = usual();
    if (mode === 'rock' && !grid.rock) readRock();
  }

  const usual = () => [hasGaps(grid) && 'Some depths are missing.', grid.detail && 'Smooth can mean no close survey'].filter(Boolean).join(' ');

  function failed() {
    releaseView();
    grids = [];
    status.hidden = false;
    status.textContent = "Couldn't open the 3-D view.";
    retry.hidden = false;
    find('#b3dScale').hidden = find('#b3dKey').hidden = find('#b3dFlow').hidden = hours.hidden = true;
    depth.disabled = temp.disabled = stone.disabled = north.disabled = flow.disabled = true;
  }

  // A grid keeps the depths it was loaded with, so it keeps the uncertain places
  // of that moment too: all that were on the list before, during and after the
  // load. The list shrinks when a missing sonar tile comes, the grid's depths don't.
  async function withUncertain(read, quit) {
    let sonar = false, usgs = false;
    const seen = new Map(), note = () => { for (const box of data.doubt || []) seen.set(box.join(), box); };
    note();
    const next = await read(async (...tile) => {
      if (signal.aborted || quit?.done) throw new Error('Closed');   // no more requests for a view that's gone
      try {
        const depths = await data.getDepth(...tile);
        const dl = window.SFCDepth, ours = !!dl?.isSonar?.(...tile);
        sonar ||= ours;
        usgs ||= !ours && !!dl?.isUsgs?.(...tile);
        return depths;
      } finally { note(); }
    });
    note();
    next.uncertain = [...seen.values()];
    next.usgsTiles = usgs;
    // In Rock the next square brings its rock along, but doesn't wait long for it.
    if (mode === 'rock') await Promise.race([rockOf(next).catch(() => {}), new Promise(resolve => setTimeout(resolve, 1500))]);
    next.sonar = sonar;   // some of our ship sonar came in: without a signal it's NOAA's depths alone
    return next;
  }

  function show(at, saved) {
    canRefine = false;
    try { mountGrid(at, layer.prepare(grids[at]), saved); }
    catch {
      if (at > WIDE && grids[WIDE]) show(WIDE, saved);
      else failed();
    }
  }

  const holds = (held, {lat, lng}) => {
    if (!held) return false;
    const {x, y} = toSample(held, {lat, lng});
    return x >= 0 && y >= 0 && x <= held.w - 1 && y <= held.h - 1;
  };

  // Its finest depths, none lost on the way, and no place uncertain that isn't any more.
  function whole(held) {
    if (held.missing || held.finest === false) return false;
    const now = new Set((data.doubt || []).map(box => box.join()));
    return held.uncertain.every(box => now.has(box.join()));
  }

  // Back to the next wider square. It's loaded only now if the view opened closer in;
  // this one stays up meanwhile, and stays for good if the angler goes back in.
  async function widen() {
    if (!view || level === WIDE || pointers.size || loadingWide) return;
    const to = level - 1, from = view;
    if (!holds(grids[to], view && toLatLng(grid, view.look().x, view.look().y))) {
      const {x, y} = view.look(), {lat, lng} = toLatLng(grid, x, y);
      loadingWide = true;
      cancelFine();
      status.hidden = false;
      status.textContent = 'Loading a wider view…';
      let next;
      try { next = await within(WAIT.wide, quit => gather({lat, lng}, to, NM[to], undefined, quit)); } catch { /* said below */ }
      loadingWide = false;
      if (signal.aborted || view !== from) return;
      const stays = !outward || pointers.size;
      status.textContent = next || stays ? '' : "Couldn't load the wider view.";
      status.hidden = !status.textContent;
      if (next) grids[to] = next;
      if (!next || stays) {
        outward = false;
        return;
      }
    }
    show(to, camera());
  }

  async function closeSurvey(token) {
    const saved = camera(), center = saved.middle;
    const noSurvey = () => {
      status.hidden = false;
      status.textContent = 'No close survey here';
    };
    if (!center || (intersectsSurveyHold(center) && window.SFCDepth?.surveyAt?.(center.lat, center.lng) !== 'sonar')) return noSurvey();
    const read = detailRead = new AbortController();
    try {
      const dl = window.SFCDepth, relief = window.SFCRelief;
      loadingFine = within(WAIT.wide, quit => withUncertain(get => terrain.gatherDetail({
        lat: center.lat, lon: center.lng, get, surveyAt: dl?.surveyAt,
        // an older saved copy may hold none of the ship sonar that belongs here: no closer look until the new one has come
        usgsOf: dl?.usgsOf, isUsgs: (...tile) => dl.isUsgs(...tile) && !(dl.isOld?.(...tile) && dl.sonarTile?.(...tile)), dequant: relief?.dequant, signal: read.signal
      }), quit));
      const next = await loadingFine;
      if (signal.aborted || read.signal.aborted || token !== revision || level !== BANK || !stillHere(saved)) return;
      const prep = layer.prepare(next);
      if (prep.allUncertain) return noSurvey();
      detailRead = null;
      grids[CLOSE] = next;
      try { mountGrid(CLOSE, prep, saved); }
      catch { show(BANK, saved); }
    } catch (error) {
      if (!signal.aborted && token === revision && stillHere(saved) && error?.code === 'NO_SURVEY') noSurvey();
    } finally {
      loadingFine = detailRead = null;
    }
  }

  async function refine(token) {
    if (loadingFine) await loadingFine.catch(() => {});
    if (signal.aborted || token !== revision || !view || level === CLOSE) return;
    if (level === BANK) return closeSurvey(token);
    const saved = camera(), to = level + 1, held = holds(grids[to], saved.target) ? grids[to] : null;
    let next, prep;
    try {
      // The square held from before does, if there's nothing better to be had now.
      loadingFine = held && whole(held) ? Promise.resolve(held) :
        to === BANK ? loadBank(saved.target).then(bank => bank || Promise.reject(LATE)) :
        within(WAIT.wide, quit => gather(saved.target, to, NM[to], undefined, quit));
      next = await loadingFine.catch(error => { if (held) return held; throw error; });
      if (signal.aborted || token !== revision || !stillHere(saved)) return;
      prep = layer.prepare(next);
      if (prep.allUncertain) {
        status.hidden = false;
        status.textContent = 'Depth uncertain throughout the closer view.';
        return;
      }
    } catch {
      if (!signal.aborted && token === revision && stillHere(saved)) {
        status.hidden = false;
        status.textContent = "Couldn't load the closer view.";
      }
      return;
    } finally {
      loadingFine = null;
    }
    const was = level;
    grids[to] = next;
    try { mountGrid(to, prep, saved); }
    catch { show(was, saved); }
  }

  // The bank's square: a depth every 26 ft where our own close surveys are, every 52 ft
  // elsewhere. Quarter-meter steps are rounded off for its surface, never for a reading.
  async function gather(center, at = WIDE, nm = NM[at], z, quit) {
    const dl = window.SFCDepth, bank = at === BANK;
    if (bank && z == null && closest(center)) z = 14;
    const result = await withUncertain(get => terrain.gather({get, lat: center.lat, lon: center.lng, nm, z, round: bank}), quit);
    if (signal.aborted || !result.d.some(Number.isFinite)) throw new Error('No depths');
    if (bank) {
      result.close = true;
      const at = k => k / 8;
      result.usgs = result.usgsTiles && !!dl?.surveyAt && Array.from({length: 81}, (_, k) =>
        toLatLng(result, at(k % 9) * (result.w - 1), at(Math.floor(k / 9)) * (result.h - 1))).some(p => dl.surveyAt(p.lat, p.lng) === 'usgs');
    }
    return result;
  }

  async function menuWater(initial) {
    const {x, y} = toSample(initial, latlng);
    const feet = initial.d[Math.round(y) * initial.w + Math.round(x)];
    if (!(feet <= 0)) return latlng;
    let point = nearestWater(initial, latlng, layer.prepare(initial).doubt);
    // The outer sample centers can fall just inside the 20 nm circle.
    // Extend the search on the same sample lattice if the edge can matter.
    const edge = Math.min(x, y, initial.w - 1 - x, initial.h - 1 - y) - 2;
    if (point) {
      const pos = toSample(initial, point);
      if (Math.hypot(pos.x - x, pos.y - y) < edge * .98) return point;
    }
    const lat = Math.abs(latlng.lat);
    const meters = 6378137 * Math.cos(lat * radians);
    const reach = meters * (mercator(lat + radius / radians) - mercator(lat));
    const z = Math.round(Math.log2(2 * Math.PI * meters / (256 * initial.mx)));
    const extended = await within(WAIT.wide, quit => gather(latlng, WIDE, 2 * (reach + 2 * initial.mx) / 1852, z, quit));
    point = nearestWater(extended, latlng, layer.prepare(extended).doubt);
    if (!point && hasGaps(extended)) throw new Error('Incomplete depths');
    return point;
  }

  // Our own close surveys reach zoom 14 here.
  function closest({lat, lng}) {
    const n = 2 ** 14, x = Math.floor((lng + 180) / 360 * n), y = Math.floor((1 - mercator(lat) / Math.PI) / 2 * n);
    return !!window.SFCDepth?.usgsOf?.(14, (x % n + n) % n, y);
  }

  // One load with a limit; after it, nothing more is asked for.
  async function within(ms, read) {
    const quit = {done: false};
    let timer;
    try { return await Promise.race([read(quit), new Promise((_, reject) => { timer = setTimeout(() => reject(LATE), ms); })]); }
    finally { clearTimeout(timer); quit.done = true; }
  }

  // The bank's square, when it's there and its middle is known.
  // On a weak signal the finest depths can hang for minutes, and a saved area holds
  // coarser ones: the same square is then tried from those before the wide view.
  async function loadBank(center) {
    spare = null;
    let slow = false;
    const zooms = closest(center) ? [14, 13, 12] : [13, 12];
    for (const z of zooms) {
      if (slow && z !== 12) continue;
      try {
        const next = await within(slow ? WAIT.saved : WAIT.bank, quit => gather(center, BANK, NM[BANK], z, quit)), {x, y} = toSample(next, center);
        if (signal.aborted) return null;
        if (!Number.isFinite(next.d[Math.round(y) * next.w + Math.round(x)])) continue;
        if (layer.prepare(next).allUncertain) return null;
        next.finest = z === zooms[0];
        if (next.missing > next.tiles / 4) { spare ||= next; continue; }   // (lost tiles, not places nobody surveyed)
        return next;
      } catch (error) { slow ||= error === LATE; }
      if (signal.aborted) return null;
    }
    return null;
  }

  async function openBank() {
    const next = await loadBank(latlng);
    if (next) grids[BANK] = next;
    return !!next;
  }

  const middleFeet = held => {
    const {x, y} = toSample(held, latlng);
    return held.d[Math.round(y) * held.w + Math.round(x)];
  };

  async function load() {
    status.hidden = false;
    retry.hidden = true;
    status.textContent = 'Loading the bottom…';
    depth.disabled = temp.disabled = stone.disabled = north.disabled = flow.disabled = true;
    grids = [];
    let bank = await openBank();
    if (signal.aborted) return;
    // From the menu the map's middle can be on land: then the nearest water is looked for.
    const menu = returnFocus?.matches('[data-mode="gray"]');
    if (!bank || (menu && middleFeet(grids[BANK]) <= 0)) try {
      const all = (...place) => within(WAIT.wide, quit => gather(place[0], WIDE, NM[WIDE], undefined, quit));
      let wide = await all(latlng);
      if (menu) {
        const point = await menuWater(wide);
        if (signal.aborted) return;
        if (!point) {
          grids = [];
          status.textContent = 'Move the map over the water first.';
          return;
        }
        if (point !== latlng) {
          latlng = point;
          find('#b3dPlace').textContent = host.formatPosition(point);
          grids = [];
          bank = await openBank();
          if (signal.aborted) return;
          if (!bank) {
            const partial = hasGaps(wide);
            wide = await all(point);
            if (partial) wide.missing ||= 1;
          }
        }
      }
      if (!bank) grids[WIDE] = wide;
    } catch {
      if (signal.aborted) return;
      if (!bank && spare && !(menu && middleFeet(spare) <= 0)) {   // part of the bank is more than nothing
        grids = [];
        grids[BANK] = spare;
        bank = true;
      }
      if (!bank) {
        grids = [];
        status.textContent = navigator.onLine ? 'No depths here right now.' : 'No depths saved for this place.';
        retry.hidden = false;
        return;
      }
    }

    if (signal.aborted) return;
    try {
      const at = bank ? BANK : WIDE, prep = layer.prepare(grids[at]);
      if (prep.allUncertain) {
        grids = [];
        status.textContent = 'Depth uncertain throughout this view.';
        return;
      }
      mountGrid(at, prep);
      depth.disabled = stone.disabled = north.disabled = flow.disabled = false;
      temp.disabled = !data.temp;
      if (!data.temp) {
        const reason = find('#b3dTempReason');
        reason.textContent = "The water temperature map hasn't loaded.";
        reason.hidden = false;
        layout();
      }
    } catch { failed(); }
  }

  async function requestAreas() {
    const note = find('#b3dAreaStatus');
    note.hidden = false;
    let areas;
    try { areas = await data.loadAreas(); } catch { return; }
    if (signal.aborted || !areas) return;
    data.areas = areas;
    layer.setAreas(areas);
    note.hidden = true;
    render();
  }

  find('#b3dPlace').textContent = name || host.formatPosition(latlng);
  back.onclick = () => dismiss('back');
  goTo.onclick = () => { dismiss('app'); host.showGoTo(); };
  credits.onclick = showCredits;
  retry.onclick = load;
  depth.onclick = () => recolor('depth');
  temp.onclick = () => recolor('temp');
  stone.onclick = () => recolor('rock');
  if (!data.rock) stone.remove();
  flow.onclick = toggleCurrent;
  slider.oninput = () => pickHour(thisHour() + slider.value * HOUR);
  find('#b3dEarlier').onclick = () => pickHour(hour - HOUR);   // (from the hour that's shown: the clock may have turned since)
  find('#b3dLater').onclick = () => pickHour((hour || thisHour()) + HOUR);
  const watch = setInterval(lookAgain, 10000);
  const sail = setInterval(() => { if (!document.hidden) follow(); }, 1000);
  signal.addEventListener('abort', () => { clearInterval(watch); clearInterval(sail); });
  boatButton.onclick = showBoat;
  document.addEventListener('visibilitychange', () => { lookAgain(); if (!document.hidden) follow(); }, {signal});
  root.addEventListener('scroll', fade, {signal, capture: true, passive: true});
  north.onclick = faceNorth;
  // Observe gestures after the terrain handles its own capture and camera.
  function pinchSpan() {
    const [a, b] = pointers.values();
    return b && Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
  }

  function zoomIntent(out) {
    if (!view) return;
    if (!out) {
      outward = false;
      if (!canRefine) {
        canRefine = true;
        scheduleFine();
      }
    } else if (level > WIDE && view.look().zoom <= minZoom) {
      outward = true;
      widen();
    }
  }

  stage.onwheel = event => {
    if (event.target === canvas && event.deltaY) zoomIntent(event.deltaY > 0);
  };
  stage.onkeydown = event => {
    if (event.target === canvas && event.defaultPrevented && ['-', '+', '='].includes(event.key))
      zoomIntent(event.key === '-');
  };
  stage.onpointerdown = event => {
    if (event.target !== canvas || event.button !== 0) return;
    cancelAnimationFrame(frame);
    cancelFine();
    pointers.set(event.pointerId, event);
    tap = pointers.size === 1 ? event : null;
  };
  stage.onpointermove = event => {
    if (!pointers.has(event.pointerId)) return;
    const before = pinchSpan();
    pointers.set(event.pointerId, event);
    if (before && before !== pinchSpan()) zoomIntent(pinchSpan() < before);
    if (tap && Math.hypot(event.clientX - tap.clientX, event.clientY - tap.clientY) > 6) tap = null;
  };
  stage.onpointerup = stage.onpointercancel = stage.onlostpointercapture = event => {
    if (!pointers.delete(event.pointerId)) return;
    const start = tap;
    tap = null;
    if (pointers.size) return;
    if (start && event.type === 'pointerup' && event.timeStamp - start.timeStamp < 450 &&
        Math.hypot(event.clientX - start.clientX, event.clientY - start.clientY) <= 6) tapped(event);
    if (outward) return widen();
    scheduleFine();
  };

  function tapped(event) {
    const box = canvas.getBoundingClientRect();
    tell(mounted.pick(event.clientX - box.left, event.clientY - box.top));
    pick.scrollTop = 0;
  }

  function tell(hit) {
    told = hit?.at;
    pick.hidden = !hit;
    showTrip();
    if (hit) {
      find('#b3dPickTitle').textContent = hit.depth || hit.title;
      const more = [hit.drop, hit.rock, ...(hit.depth ? [hit.title, hit.text] : [hit.text])].filter(Boolean).join(' · ');
      find('#b3dPickText').textContent = more && (hit.drop || hit.rock ? ' · ' : ' ') + more;
      find('#b3dBoundary').hidden = !hit.protectedArea;
    }
  }

  const originURL = location.href, section = document.body.dataset.sec;
  history.pushState({...history.state, bottom3d: true}, '', originURL);
  // Without entry indices, remember whether this step later has a destination beyond it.
  if (!window.navigation) history.replaceState({...history.state, bottom3d: {end: history.length}}, '');
  active = session;
  for (const node of document.body.children) {
    if (node.inert || node.matches('script, style, link, #anAlarm, #navAsk, #credCard, #toast')) continue;
    node.inert = true;
    held.push(node);
  }
  document.body.append(root);
  if (toast) {
    toast.before(toastHome);
    find('.b3dTop').append(toast);
  }
  back.focus({preventScroll: true});
  window.addEventListener('keydown', keydown, {capture: true, signal});
  window.addEventListener('popstate', () => dismiss(location.href === originURL ? 'popstate' : 'route'), {capture: true, signal});
  // Release the map before another section takes ownership of its inert state.
  window.navigation?.addEventListener('currententrychange', event => {
    if (event.navigationType === 'push' || location.href !== originURL) dismiss('route');
  }, {signal});
  appChanges.observe(document.body, {attributes: true, attributeFilter: ['data-sec']});
  for (const node of document.querySelectorAll('#stamp, #navbar, #navBack')) {
    appChanges.observe(node, {childList: true, subtree: true, characterData: true,
      attributes: true, attributeFilter: ['hidden', 'class']});
  }
  syncApp();
  layout();
  resize.observe(stage);
  if (toast) resize.observe(toast);
  resize.observe(find('.b3dTop'));
  resize.observe(find('.b3dBottom'));
  if (data.areas == null) requestAreas();
  load();
  return true;
}

window.SFCBottomScreen = {open, close};
})();
