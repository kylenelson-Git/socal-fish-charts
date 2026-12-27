/* Bottom in 3-D screen and layer interfaces. */
(() => {
'use strict';

// App entrances: #b3dReadout follows #markIt in #readout .row and uses .xb
// below 360 px. #b3dMenu is the first row of #botBar, which moves between
// the Bottom tray and #optPanel (Layers). Use the same button in both hosts.
// Entrance messages and retry buttons: #b3dReadoutStatus, #b3dReadoutRetry,
// #b3dMenuStatus, #b3dMenuRetry. Loading or capability errors leave the
// originating panel open. Close the menu only once the screen opens.
//
// #b3dScreen is the modal dialog, named by #b3dTitle. Header: #b3dBack,
// #b3dTitle, #b3dPlace and #b3dGoTo. Controls: #b3dDepth, #b3dTemp,
// #b3dNorth and its #b3dNeedle. #b3dTempReason explains a disabled mode.
// #b3dStage holds #b3dCanvas, #b3dOverlay (area and border drawing),
// #b3dLabels (repeated .b3dLabel elements and .b3dLeader lines), and #b3dPin.
// Key: #b3dKey, #b3dKeyTitle, #b3dKeyRamp, #b3dKeyLow, #b3dKeyHigh.
// Lines: #b3dStatus (loading and depth availability), #b3dRetry (button),
// #b3dUncertain, #b3dAreaHint, #b3dAreaStatus, #b3dWarning, #b3dScale,
// #b3dSource and #b3dTempCredit. #b3dPick shows #b3dPickTitle and #b3dPickText.
// #b3dCredits opens the shared #credCard dialog, whose close button is
// #b3dCreditsClose while opened from the screen.

// window.SFCBottomScreen.open({latlng, name, returnFocus, host, data})
// starts one screen session after the files load and can() succeeds.
// latlng is {lat, lng} in degrees, name is optional (host.formatPosition
// formats the fallback), and returnFocus is the readout button or Bottom.
// host.openCredits(button), host.showGoTo(), and host.formatPosition(latlng)
// use the app's existing UI. The screen owns history, focus, inert state,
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
//     returns terrain.skin() ImageData using stretch 6, doubt and the map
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
// and returns {title,text} (plain strings) or null. It checks map areas and
// the Mexico note, then the picked grid depth or uncertainty. The screen
// owns the pick result, mode buttons and aria-pressed, key, north and back.
// Mode changes update the key and call view.skin(image) on the current view.
//
// Screen gathers 40 nm first, then 10 nm after zoom >3 settles for 500 ms.
// Use view.look() ({turn,tilt,zoom,x,y}) to keep the orientation and center
// across grids. Keep the wide grid for return past the finer view's edge.
// Serialize finer loads and ignore results after close. Each
// terrain.view(canvas, {...grid, stretch:6, doubt, skin:image, onmove}) uses
// a fresh canvas with the same ID. On swap or close, free the mounted layer
// before view.free() and remove the canvas. Cancel screen listeners and
// timers on close. Context restoration uses the renderer's current view.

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
  const result = {...data, depth: {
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
    if (!spot.private && /\b(banks?|point|pt|canyon)\b/i.test(spot.n)) add(spot.n, spot.lat, spot.lon);
  }
  result.names = places;
  return result;
}

function screenElement() {
  const root = document.createElement('section');
  root.id = 'b3dScreen';
  root.setAttribute('role', 'dialog');
  root.setAttribute('aria-modal', 'true');
  root.setAttribute('aria-labelledby', 'b3dTitle');
  root.innerHTML = `
    <div id="b3dStage">
      <canvas id="b3dOverlay" aria-hidden="true"></canvas>
      <div id="b3dLabels"></div>
      <span id="b3dPin" hidden></span>
    </div>
    <div class="b3dTop">
      <div class="b3dBar">
        <button type="button" id="b3dBack" aria-label="Back">‹</button>
        <strong id="b3dTitle">Bottom in 3-D</strong>
        <span id="b3dPlace"></span>
        <button type="button" id="b3dGoTo" hidden>Go To</button>
      </div>
      <div class="b3dControls">
        <button type="button" id="b3dDepth" aria-pressed="true">Depth</button>
        <button type="button" id="b3dTemp" aria-pressed="false" aria-describedby="b3dTempReason">Water temp</button>
        <button type="button" id="b3dNorth" aria-label="North">N<span id="b3dNeedle"></span></button>
      </div>
      <div id="b3dTempReason" hidden></div>
      <div id="b3dKey" hidden>
        <strong id="b3dKeyTitle"></strong>
        <span id="b3dKeyLow"></span><span id="b3dKeyRamp"></span><span id="b3dKeyHigh"></span>
      </div>
      <div id="b3dWarning" role="status" hidden></div>
    </div>
    <div class="b3dBottom">
      <div class="b3dNotes">
        <div id="b3dStatus" role="status">Loading the bottom…</div>
        <button type="button" id="b3dRetry" hidden>Try again</button>
        <div id="b3dUncertain" hidden>Gray stripes: depth uncertain</div>
        <div id="b3dAreaStatus" hidden>Protected areas aren't shown: the list hasn't loaded.</div>
        <div id="b3dAreaHint" hidden><strong>Protected areas here.</strong> Tap a red or purple area for its rule.</div>
        <div id="b3dPick" role="status" hidden><strong id="b3dPickTitle"></strong> <span id="b3dPickText"></span></div>
        <div id="b3dScale" hidden></div>
      </div>
      <div class="b3dFoot">
        <div><div id="b3dSource">NOAA depths · not for navigation</div><div id="b3dTempCredit" hidden></div></div>
        <button type="button" id="b3dCredits">All credits</button>
      </div>
    </div>`;
  return root;
}

function open({latlng, name, returnFocus, host, data}) {
  if (active) return false;
  const terrain = window.SFCBottom3D;
  if (!terrain || !window.SFCBottomLayer?.create) throw new Error('Terrain unavailable');
  capable ??= terrain.can();
  if (!capable) {
    const menu = document.getElementById('b3dMenu');
    const readout = document.getElementById('b3dReadout');
    const entry = returnFocus === readout ? readout : menu;
    if (entry) {
      const status = document.createElement('div');
      status.id = entry.id + 'Status';
      status.setAttribute('role', 'status');
      status.textContent = "This phone can't draw the bottom in 3-D.";
      (entry === menu ? menu : entry.parentElement).after(status);
    }
    if (menu) menu.hidden = true;
    if (readout) readout.hidden = true;
    return false;
  }

  data = mapData(data);
  const root = screenElement();
  const find = selector => root.querySelector(selector);
  const stage = find('#b3dStage'), overlay = find('#b3dOverlay'), labels = find('#b3dLabels');
  const pin = find('#b3dPin'), status = find('#b3dStatus'), retry = find('#b3dRetry');
  const depth = find('#b3dDepth'), temp = find('#b3dTemp'), north = find('#b3dNorth');
  const back = find('#b3dBack'), credits = find('#b3dCredits'), goTo = find('#b3dGoTo');
  const controller = new AbortController();
  const {signal} = controller;
  const layer = window.SFCBottomLayer.create({terrain, data, signal, toSample, toLatLng});
  const held = [];
  const toast = document.getElementById('toast');
  const toastHome = document.createComment('Map notice');
  let grid, prepared, canvas, view, mounted, anchor;
  let width, height, avoid = [], frame = 0;
  let closing = false, creditCard, creditHome;
  const resize = new ResizeObserver(layout);
  const appChanges = new MutationObserver(syncApp);
  const session = {close: dismiss};

  function dismiss(reason) {
    if (active !== session) return;
    if (reason !== 'popstate' && history.state?.bottom3d) {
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
    layer.free();
    if (toast) toastHome.replaceWith(toast);
    root.remove();
    for (const node of held) node.inert = false;
    if (reason === 'app') return;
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
    mounted?.free();
    view?.free();
    canvas?.remove();
    mounted = view = canvas = null;
    pin.hidden = true;
  }

  function restoreCredits() {
    if (!creditCard) return;
    if (!creditCard.hidden) creditCard.querySelector('.opx')?.click();
    creditCard.querySelector('.opx')?.removeAttribute('id');
    creditHome.replaceWith(creditCard);
    creditCard = creditHome = null;
    credits.focus({preventScroll: true});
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
    if (creditCard) {
      if (creditCard.hidden) restoreCredits();
      else {
        const button = creditCard.querySelector('.opx');
        if (button && !button.id) {
          button.id = 'b3dCreditsClose';
          button.focus({preventScroll: true});
        }
      }
    }
    goTo.hidden = !document.querySelector('#navbar:not([hidden]), #navBack:not([hidden])');
    const warning = find('#b3dWarning');
    const words = [...document.querySelectorAll('#stamp .sl b')].map(el => el.textContent).join(' · ');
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
    if (signal.aborted || !view) return;
    const bounds = stage.getBoundingClientRect();
    width = bounds.width;
    height = bounds.height;
    avoid = [];
    for (const node of root.querySelectorAll('.b3dBar, .b3dControls, #b3dKey, #b3dTempReason, #b3dWarning, #toast, .b3dBottom, #credCard')) {
      const box = node.getBoundingClientRect();
      if (box.width && box.height) avoid.push({
        left: box.left - bounds.left, right: box.right - bounds.left,
        top: box.top - bounds.top, bottom: box.bottom - bounds.top
      });
    }
    const pw = Math.round(width * devicePixelRatio), ph = Math.round(height * devicePixelRatio);
    if (overlay.width !== pw) overlay.width = pw;
    if (overlay.height !== ph) overlay.height = ph;
    view.size();
    render();
  }

  function render() {
    if (!mounted || signal.aborted) return;
    find('#b3dNeedle').style.transform = `rotate(${-view.look().turn}deg)`;
    const {x, y, hidden, out} = view.at(anchor.x, anchor.y);
    pin.hidden = !!(hidden || out);
    if (!pin.hidden) {
      pin.style.transform = `translate(${x}px, ${y}px)`;
      avoid.push({left: x - 10, top: y - 10, right: x + 10, bottom: y + 10});
    }
    const {uncertainVisible, areasVisible} = mounted.render({width, height, avoid});
    if (!pin.hidden) avoid.pop();
    find('#b3dUncertain').hidden = !uncertainVisible;
    find('#b3dAreaHint').hidden = !areasVisible;
  }

  function showKey(key, mode) {
    const thermal = mode === 'temp';
    depth.setAttribute('aria-pressed', String(!thermal));
    temp.setAttribute('aria-pressed', String(thermal));
    find('#b3dKeyTitle').textContent = key.title;
    find('#b3dKeyLow').textContent = key.low;
    find('#b3dKeyHigh').textContent = key.high;
    find('#b3dKeyRamp').style.background = key.ramp;
    find('#b3dKey').hidden = false;
    const credit = find('#b3dTempCredit');
    credit.textContent = thermal ? data.temp.credit : '';
    credit.hidden = !thermal;
  }

  function recolor(mode) {
    if (!view || (mode === 'temp' ? temp : depth).getAttribute('aria-pressed') === 'true') return;
    const paint = layer.paint(grid, prepared, mode);
    view.skin(paint.image);
    showKey(paint.key, mode);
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

  async function load() {
    status.hidden = false;
    retry.hidden = true;
    status.textContent = 'Loading the bottom…';
    depth.disabled = temp.disabled = north.disabled = true;
    try {
      grid = await terrain.gather({get: data.getDepth, lat: latlng.lat, lon: latlng.lng, nm: 40});
      if (signal.aborted) return;
      if (!grid.d.some(Number.isFinite)) throw new Error('Empty depth grid');
    } catch {
      if (signal.aborted) return;
      status.textContent = navigator.onLine ? 'No depths here right now.' : 'No depths saved for this place.';
      retry.hidden = false;
      return;
    }

    try {
      prepared = layer.prepare(grid);
      if (prepared.allUncertain) {
        status.textContent = 'Depth uncertain throughout this view.';
        return;
      }
      const paint = layer.paint(grid, prepared, 'depth');
      canvas = document.createElement('canvas');
      canvas.id = 'b3dCanvas';
      stage.prepend(canvas);
      anchor = toSample(grid, latlng);
      view = terrain.view(canvas, {...grid, stretch: 6, doubt: prepared.doubt, skin: paint.image, onmove: render});
      mounted = layer.mount({canvas, view, grid, prepared, overlay, labels});
      layout();
      showKey(paint.key, 'depth');
      depth.disabled = north.disabled = false;
      temp.disabled = !data.temp;
      if (!data.temp) {
        const reason = find('#b3dTempReason');
        reason.textContent = "The water temperature map hasn't loaded.";
        reason.hidden = false;
      }
      const scale = find('#b3dScale');
      scale.textContent = 'Heights stretched 6 times · about 40 nm across';
      scale.hidden = false;
      status.hidden = !grid.missing && !grid.d.some(Number.isNaN);
      status.textContent = status.hidden ? '' : 'Some depths are missing.';
    } catch {
      releaseView();
      status.textContent = "Couldn't open the 3-D view.";
      retry.hidden = false;
    }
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
  north.onclick = faceNorth;
  stage.onpointerdown = () => cancelAnimationFrame(frame);

  const originURL = location.href;
  history.pushState({...history.state, bottom3d: true}, '', originURL);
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
  window.addEventListener('popstate', () => dismiss('popstate'), {capture: true, signal});
  for (const node of document.querySelectorAll('#stamp, #navbar, #navBack')) {
    appChanges.observe(node, {childList: true, subtree: true, characterData: true,
      attributes: true, attributeFilter: ['hidden', 'class']});
  }
  syncApp();
  resize.observe(stage);
  resize.observe(find('.b3dTop'));
  resize.observe(find('.b3dBottom'));
  if (data.areas == null) requestAreas();
  load();
  return true;
}

window.SFCBottomScreen = {open, close};
})();
