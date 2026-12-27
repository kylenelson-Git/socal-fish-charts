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
function open({ latlng, name, returnFocus, host, data }) {}
function close(reason) {}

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
})();
