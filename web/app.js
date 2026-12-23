/* Saltwater Dashboard (formerly SCB · SoCal Bight, and before that SoCal Fish Charts) — Leaflet app (also runs inside the iPhone app; see native.js).
   Data: data/app.json (rebuilt daily), data/spots.json; live NOAA chart, relief, depth (depth.js) and tide services. */
(() => {
'use strict';
const VERSION = '0.36.51';
const CFG = {
  paywall: false,                 // turn on when subscriptions go live
  showPrivateSpots: false,        // private marks never ship in the public app
  planBait: true,                 // the Trip plan's one bait-stop line: live squid when this harbor's barge lists it, else mackerel structure on the run (Kyle, Dec 12). false = no line
  rankGrounds: true,              // the Trip plan's known grounds: the owner's order, moved by the day only for a clear reason (water under the fish's range, a rougher forecast, a moderate or strong break within 2 nm), said in words (Kyle, Dec 12). false = his order, as in v0.32.1
  planBreaks: true,               // the Trip plan's temperature breaks: every one the map draws counts, its strength said in °F a nm and a word; the strongest near a named bank shown, never above structure in range (Kyle, Dec 12). false = as in v0.32.1
  planRules: true,                // the Trip plan rules of Dec 13 (spec: plans/requirements/trip-plan-rules.md): a sharp temperature or color break near a bank or high spot lifts most; current counts along the coast under 400 ft. false = v0.35.0's break and current scoring
  knownGrounds: true,             // the Trip plan's known grounds (spec: Trip plan: known grounds, and no month rules; data/grounds.json "known"). false = the plan without them
  homeScreen: true,               // Home, the first screen (spec: Home screen, Kyle Dec 12; home.js). false = the app as in v0.28: the map first, with the tab bar.
                                  // One exception: Home is in index.html so it paints first, so switching it off in a release also means adding
                                  // hidden to <section id="home"> in index.html (else Home shows for a moment until this file runs)
  homeTiles: { groups: true, plan: true, log: true },   // each section's tile on Home (Bennett's rule): false hides one that breaks, and its address opens Home
  homeSmart: { planOrder: true, chatFirst: true, tileNews: true },   // Plan in trip order with jump buttons; one tap to the chat when in one group; what the Groups and Plan tiles say. false = the plain way
  // the sections as their own pages in the Home look (spec: Section dashboards: the requirement; pages.js), each piece its own
  // switch (Bennett's rule): frame = the bottom bar on section pages, and the map's Home button and chat bubble; plan = Plan
  // as a page of cards; trip = the Trip plan tab as a page (needs plan); log = Log book as a page of recent catches (logpage.js, v0.33.0;
  // needs frame). false = that piece exactly as before it.
  // The Log book's later slices (v0.36.0, each needs log): logDetail = a catch opens its own details page; logIO = Backup opens Bring in,
  // save out; logPatterns = Patterns with counts on the page; logSpots = My spots with Spot match on the page; logFill = tide, moon and
  // light worked out for old catches. false = that slice exactly as v0.34.0 had it.
  // settings = Settings as a page in the same look (Dec 14; spec: Groups and Settings pages: the requirement; needs frame). false = the old card.
  // groups = Groups as a page, layout A (Dec 14; same spec; needs frame). false = the old sheet.
  pages: { frame: true, plan: true, trip: true, log: true, logDetail: true, logIO: true, logPatterns: true, logSpots: true, logFill: true, settings: true, groups: true },
  friends: true,                  // Friends (spec: Friends, Kyle Dec 12; friends.js): a buddy added once, a chat and sharing for two. false = no Friends anywhere;
                                  // a #friend= link gets a plain note, and friendships already on the phone stay stored, untouched
  // color styles for Home, the pages, the bar and the harbor picker (spec: Color styles: the requirement, Kyle Dec 12; home.css, boot.js): they
  // follow the one Screen setting (Day, Bright sun, Night; Night vision = Night with Red at night; Auto by the map's rule). false = as in
  // v0.33.0. Switching it off in a release also means ON = false at the top of boot.js (else the first paint shows the style for a moment).
  styles: true,
  stylesAutoDay: 'day',           // Auto by day: 'day' (Kyle: "Auto switches at sunset") or 'phone' (the phone's light or dark look, as the map does by day)
  anchorWatch: false,             // the anchor watch is built (v0.8.4) but on hold: a web page can't sound it with the phone locked. true brings it back
  // Web3Forms access key for the 💬 feedback form (free form-to-email service; the key is public by design and only
  // routes messages to the developer's inbox). Empty = Send opens the phone's share menu instead.
  feedbackKey: '883ac9fd-db5c-41dc-8cef-9267117b4a38',   // Kyle's inbox (Dec 14 review, item 4: feedback must reach him, not "whoever sent you the app")
  // the crew server (server/, a Cloudflare Worker): private crews that share spots and hot bites, scrambled on the phone
  crewApi: 'https://scb-api.socalbight.workers.dev',
  start: { lat: 33.22, lon: -117.78, z: 9 },
  bounds: [[21.9, -120.8], [34.6, -108.9]],   // how far the map goes: Point Conception and San Miguel Island south past Cabo and the East Cape (v0.18)
  home: [[29.9, -120.6], [34.5, -115.4]],      // the chart's own area (pipeline/big_cfg.py), the Santa Barbara Channel south to Isla San Martín: "Save the whole map" covers this
  chart: 'https://gis.charttools.noaa.gov/arcgis/rest/services/MCS/NOAAChartDisplay/MapServer/exts/MaritimeChartService/MapServer/export',
  relief: 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic_hillshade/ImageServer/exportImage',
  dem: 'https://gis.ngdc.noaa.gov/arcgis/rest/services/DEM_mosaics/DEM_global_mosaic/ImageServer',
  tideApi: 'https://api.tidesandcurrents.noaa.gov/api/prod/datagetter',
  // Satellite view: USGS's public-domain aerial photos (USDA NAIP, U.S. only), unless an ArcGIS Location Platform API key is set
  // here: then Esri World Imagery (clearer over shallow water, and it covers Mexico; 2 million tiles a month free, commercial use
  // allowed). The key ships inside the app by design: restrict it to the app's web address in the ArcGIS dashboard.
  esriKey: '',
  satUSGS: 'https://basemap.nationalmap.gov/arcgis/rest/services/USGSImageryOnly/MapServer/tile/{z}/{y}/{x}',
  satEsri: 'https://ibasemaps-api.arcgis.com/arcgis/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}?token=',
  // nearest NOAA tide-prediction station to each harbor
  tides: { 'Dana Point Harbor': ['TWC0419', 'San Clemente'], 'Oceanside Harbor': ['TWC0419', 'San Clemente'],
    'Mission Bay': ['TWC0413', 'Quivira Basin, Mission Bay'], 'Point Loma': ['TWC0405', 'Point Loma'] },
};
const NATIVE = !!(window.SFCN && window.SFCN.on);   // inside the iPhone app (see native.js): live data, offline tiles and the share sheet come from there
const ONBOARD = navigator.webdriver !== true;
const TELL = CFG.friends ? 'Tell friends or groups' : 'Tell my group';   // v0.30: the button that sends a spot or a hot bite
// iOS home-screen web apps with a see-through status bar end the page one status bar short of the bottom (a long-standing WebKit bug).
// app.css (html.iosicon) asks for the whole screen; while the page is still short, the strip below it already clears the home bar:
// don't pad for it a second time. Measured, so it switches itself off once the page fills the screen.
(function iosGap() {
  if (NATIVE) document.documentElement.classList.remove('iosicon');
  if (NATIVE || navigator.standalone !== true) return;   // (native.js defines window.SFCN on the web too: only its .on says it's the app)
  const insets = () => { const probe = document.createElement('div'); probe.style.cssText = 'position:fixed;left:0;top:0;width:0;height:0;visibility:hidden;padding-top:env(safe-area-inset-top);padding-bottom:env(safe-area-inset-bottom)';
    document.documentElement.appendChild(probe); const cs = getComputedStyle(probe), r = [parseFloat(cs.paddingTop) || 0, parseFloat(cs.paddingBottom) || 0]; probe.remove(); return r; };
  // The strip isn't always exactly one status bar tall (iOS 26 changed the top inset), so the test is only that the page ends at
  // least a home bar short of the screen. iPhones only: an iPad web app can be a window of any size. Measured again once the page
  // has settled, because the first numbers iOS gives a home-screen app can be the wrong ones. With nothing over the page's top (st 0), the
  // missing height is the clock's own bar above it, and the page does reach the bottom.
  const de = document.documentElement, phone = /iPhone/.test(navigator.userAgent);
  const fit = () => { const portrait = innerHeight > innerWidth, full = portrait ? Math.max(screen.width, screen.height) : Math.min(screen.width, screen.height), gap = full - innerHeight, [st, sb] = insets();
    const on = phone && st > 0 && sb > 0 && gap >= sb - 1 && gap <= 120;
    de.classList.toggle('iosgap', on); de.style.setProperty('--gap', (on ? gap : 0) + 'px');
    };
  try { localStorage.removeItem('sfc.fullBottom'); } catch (e) { /* private mode */ }   // (a v0.9 test switch, gone in v0.15.3)
  window.sfcGapFit = fit;
  fit(); for (const ev of ['resize', 'pageshow', 'load']) addEventListener(ev, fit); addEventListener('orientationchange', () => setTimeout(fit, 300));
  for (const t of [300, 1200, 3000]) setTimeout(fit, t);
})();   // first-visit help is for people; automated test browsers skip it unless a test asks
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
// Home (home.js) hears about the panel, the tabs, Settings and fresh data through this, and a mistake in Home never breaks the caller
const homeHook = (k, v) => { try { if (typeof window.sfcHome === 'function') window.sfcHome(k, v); } catch (e) { console.error(e); } };
// v0.35.0: the fish drawings (fish.js); without it, no drawing and everything else as before
const FA = window.sfcFish || null, fishImg = (n, px, cls) => FA ? FA.img(n, px, cls) : '';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Icons (Kyle, Dec 13 evening): his printmaker icons and Lucide line icons in place of emoji, drawn by home.css in the look's ink
// (class "ic ic-<name>", tools/make_ui_icons.py). The app's words may still carry an emoji (a toast, a forecast line, a group post's
// title): emo() turns the known ones into icons where the words are shown as HTML (after esc()), and setIc() and toast() do it for
// plain words. Shared text, phone notifications and accessibility labels keep their words as written. Tests: tools/test_icons.py.
const icon = (n, cls = '') => `<i class="ic ic-${n}${cls ? ' ' + cls : ''}" aria-hidden="true"></i>`;
const IC_EMO = { '⚠': 'alert', '🚫': 'ban', '⛔': 'stop', '🔒': 'lock', '📤': 'share', '📥': 'import', '📂': 'folder', '➕': 'plus', '➖': 'minus', '❔': 'help',
  '👋': 'hand', '📡': 'live', '📏': 'ruler', '✨': 'sparkles', '💾': 'save', '🐚': 'shell', '🦪': 'shell', '🎨': 'palette', '🔢': 'hash', '🏘': 'house', '🏠': 'house',
  '📌': 'keep', '👁': 'eye', '👀': 'eye', '🐛': 'bug', '💡': 'idea', '👍': 'thumbs', '🤝': 'friends', '⬇': 'download', '🗓': 'calendar', '📅': 'calendar',
  '🌿': 'leaf', '🌀': 'storm', '🇲🇽': 'flag', '🎯': 'target', '✅': 'ok', '⬜': 'todo', '👑': 'crown', '🔕': 'mute', '📨': 'mail', '👤': 'user', '⏳': 'hourglass',
  '▶': 'play', '⏸': 'pause', '🌫': 'fog', '☔': 'rain', '⚡': 'zap', '😴': 'nobite', '📋': 'rules', '🛟': 'buoy', '🧹': 'tidy', '📶': 'signal', '📱': 'phone',
  '📒': 'book', '🔎': 'search', '🗂': 'files', '📜': 'scroll', '🏷': 'tag', '🏝': 'island', '⏱': 'timer', '🌅': 'sunrise', '🌗': 'moon-half', '🌊': 'waves', '🪨': 'rock',
  '➤': 'go', '🦑': 'fish', '🐟': 'catch', '🎣': 'fishing', '🪝': 'fishing', '🟢': 'water', '⚙': 'settings', '☀': 'sun', '🌙': 'tide', '👥': 'groups', '💬': 'chat',
  '🔔': 'alerts', '🧭': 'tripplan', '⚓': 'spot', '📍': 'mark', '🔥': 'hotbite', '🛥': 'boat', '🚤': 'boat', '📷': 'camera', '🗺': 'chart', '⛰': 'bottom',
  '🛰': 'satellite', '🌡': 'temps', '💨': 'wind', '🌬': 'wind', '🌑': 'moon-new', '🌒': 'moon', '🌓': 'moon-half', '🌔': 'moon-half', '🌕': 'moon-full', '🌖': 'moon-half',
  '🌘': 'moon' };
const IC_RE = new RegExp(`(?:${Object.keys(IC_EMO).sort((a, b) => b.length - a.length).join('|')})\uFE0F?`, 'gu');
const IC_SW = { '🟪': 'purple', '🟧': 'orange', '🔴': 'red' };   // a map color's key: a small swatch of that color
const emo = h => String(h).split(/(<[^>]*>)/).map((t, i) => i % 2 ? t : t   // words only, never inside a tag
  .replace(IC_RE, m => icon(IC_EMO[m.replace('\uFE0F', '')])).replace(/🟪|🟧|🔴/gu, m => `<i class="swk ${IC_SW[m]}" aria-hidden="true"></i>`)).join('');
const setIc = (el, t) => { if (el) el.innerHTML = emo(esc(t)); };
window.sfcIc = Object.freeze({ icon, emo });   // for home.js, pages.js and friends.js
const store = {
  get(k, d) { try { const v = localStorage.getItem('sfc.' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { if (v == null) localStorage.removeItem('sfc.' + k); else localStorage.setItem('sfc.' + k, JSON.stringify(v)); return true; } catch (e) { return false; } },
};
// v0.18.4: marks, routes and tracks are the user's own data: a failed save is said out loud, and nothing is ever dropped to make room
let keepFailed = false;
const keep = (k, v) => { const ok = store.set(k, v); keepFailed = !ok; if (!ok) { keepFailed = true; setTimeout(() => toast('⚠️ Not saved: this phone’s storage for the app is full. Nothing was deleted, but this change is lost when the app closes. Back up now (Settings › Back up everything), then delete some old tracks.', 12000), 50); } return ok; };
// Bait barges: Kyle's printmaker bait boat (Dec 14, his Gemini drawing; spec: Bait barge marks: the requirement), a one-ink icon in the look's ink
const BAIT_ICON = '<i class="ic ic-bait" aria-hidden="true"></i>';
for (const el of document.querySelectorAll('.baitsvg')) el.innerHTML = BAIT_ICON;
// v0.18.4: a spot, route or track deleted with one tap can be taken back for a few seconds
const toastUndo = (msg, undo, ms = 7000) => { toast(msg, ms); const t = $('#toast'), b = document.createElement('button'); b.type = 'button'; b.className = 'undo'; b.textContent = 'Undo';
  b.onclick = () => { t.hidden = true; clearTimeout(toast.h); undo(); }; t.append(' ', b); };
const toast = (msg, ms = 2600, where = '') => { const t = $('#toast'); setIc(t, msg); t.classList.toggle('under', where === 'under'); t.hidden = false; clearTimeout(toast.h); if (ms) toast.h = setTimeout(() => { t.hidden = true; }, ms); };
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const lab = s => `${MON[+s.slice(5, 7) - 1]} ${+s.slice(8, 10)}`;
const dmStr = (v, pos, neg, sp = ' ') => { const a = Math.abs(v); let d = Math.floor(a), m = +((a - d) * 60).toFixed(3); if (m >= 60) { d++; m = 0; }   // v0.18.4: 59.9996′ carries into the degree, never "60.000′"
  return `${d}°${sp}${m.toFixed(3).padStart(6, '0')}′${sp}${v >= 0 ? pos : neg}`; };
const gps = ll => `${dmStr(ll.lat, 'N', 'S')} · ${dmStr(ll.lng, 'E', 'W')}`;
const gpsC = ll => `${dmStr(ll.lat, 'N', 'S', '')} ${dmStr(ll.lng, 'E', 'W', '')}`;
const nmBetween = (a, b) => map.distance(a, b) / 1852;
const bearing = (a, b) => { const r = Math.PI / 180, y = Math.sin((b.lng - a.lng) * r) * Math.cos(b.lat * r), x = Math.cos(a.lat * r) * Math.sin(b.lat * r) - Math.sin(a.lat * r) * Math.cos(b.lat * r) * Math.cos((b.lng - a.lng) * r); return (Math.atan2(y, x) / r + 360) % 360; };
const brg3 = v => String((Math.round(v) % 360 + 360) % 360).padStart(3, '0');
const fmtDur = sec => { const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = Math.floor(sec % 60); return h ? `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}` : `${m}:${String(s).padStart(2, '0')}`; };
const fmtHM = hours => { if (!Number.isFinite(hours)) return '—'; const m = Math.round(hours * 60); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, '0')} min`; };
function download(name, text, type) {   // resolves true once the file is saved or shared
  if (NATIVE)   // an <a download> does nothing inside the iPhone app: the share sheet saves it to Files or sends it on
    return SFCN.share({ title: name, file: { name, text } }).catch(() => { toast('Couldn’t open the share sheet. Try again, or use the website version.', 5000); return false; });
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type })); a.download = name; document.body.appendChild(a); a.click(); setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  return Promise.resolve(true);
}
const gpxWrap = body => `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="Saltwater Dashboard" xmlns="http://www.topografix.com/GPX/1/1">\n${body}\n</gpx>\n`;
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
  if (t === 'q8') { const o = new Int16Array(u.length); for (let k = 0; k < u.length; k++) o[k] = u[k] ? Math.round((u[k] / 4.5) ** 2) : 0; return o; }   // depth in m, square-root steps
  const o = new Int16Array(u.length);
  for (let k = 0; k < u.length; k++) { const v = u[k]; o[k] = t === 'g8' ? v * 10 : v === 255 ? -9999 : t === 't8' ? 5500 + 10 * v : t === 't15' ? 5000 + 15 * v : t === 't16' ? 4500 + 16 * v : Math.round((v / 60 - 2) * 1000); }   // t15: Baja's 50-88 °F in 0.15° steps; t16: the day maps' 45-85.6 °F in 0.16° steps (history.json since Dec 15, 2026)
  return o;
}
let G = null;
function sampler(arr, scale, floor = -9000, grid = null) {   // grid: the chart's own (G) unless another is given (Baja's)
  return (lat, lon) => {
    const g = grid || G, x = (lon - g.lon0) / g.res, y = (lat - g.lat0) / g.res;
    if (!(x >= 0 && y >= 0 && x <= g.nx - 1 && y <= g.ny - 1)) return null;
    const i = Math.floor(x), j = Math.floor(y), fx = x - i, fy = y - j, i1 = Math.min(i + 1, g.nx - 1), j1 = Math.min(j + 1, g.ny - 1);
    let s = 0, w = 0;
    const add = (ii, jj, ww) => { const v = arr[jj * g.nx + ii]; if (v > floor && ww > 0) { s += v * ww; w += ww; } };
    add(i, j, (1 - fx) * (1 - fy)); add(i1, j, fx * (1 - fy)); add(i, j1, (1 - fx) * fy); add(i1, j1, fx * fy);
    return w > 0.35 ? s / w / scale : null;
  };
}
// Baja to Cabo (data/baja.json, pipeline/baja.py; loaded the first time the map goes south of Ensenada): BT = NASA's satellite
// temperature map (MUR) with its breaks, degree lines and coastline; BC = the Navy model's drift, now and every 6 hours to 3 days.
let BJ = null, BT = null, BC = null, bjP = null;
// today's temperature anywhere: the chart's own map wherever it reaches, else the Baja map (south of it, and the Sea of Cortez to
// its east), the two blended across a strip along the chart's south edge (30.30-30.45° N) so the colors run on with no seam.
// History days stay the chart's own (Baja has today only).
const SEAM = .15;
function withBaja(f) {
  return (lat, lon) => {
    const a = f(lat, lon); if (!BT || lat > BT.top || (a != null && lat >= G.lat0 + SEAM)) return a;
    const b = BT.f(lat, lon); if (b == null) return a; if (a == null) return b;
    const w = (lat - G.lat0) / SEAM; return w <= 0 ? b : w >= 1 ? a : a * w + b * (1 - w);
  };
}
const inChartGrid = (lat, lon) => !!G && lat >= G.lat0 && lat <= G.lat0 + G.res * (G.ny - 1) && lon >= G.lon0 && lon <= G.lon0 + G.res * (G.nx - 1);
const bajaTempHere = (lat, lon) => !!BT && dayIdx == null && !inChartGrid(lat, lon) && BT.f(lat, lon) != null;   // the readout names the source
const bajaSrc = () => /MUR/.test(BT.src || '') ? 'NASA’s satellite blend (MUR)' : /Geo-Polar/.test(BT.src || '') ? 'NOAA’s Geo-Polar satellite blend' : 'a satellite blend';   // (MUR, or NOAA's stand-in when MUR won't answer)
// how much the Baja map was eased here to meet the chart's own along its south edge (pipeline/baja.py tie_to_chart), °F
function bajaTieAt(lat, lon) {
  const t = BT && BT.tie; if (!t || !Array.isArray(t.off)) return 0;
  const o = t.off[Math.round((lon - BT.lon0) / BT.res)]; return o == null ? 0 : o * Math.max(0, Math.min(1, 1 - (t.lat - lat) / t.deg));
}
const bajaView = () => { if (!BT || !G) return false; const c = map.getCenter(); return !inChartGrid(c.lat, c.lng) && c.lat > BT.lat0 - .5 && c.lat < BT.top + .3 && c.lng > BT.lon0 && c.lng < BT.east + .5; };

// ---------- color ramps ----------
const ramp = stops => { const lut = new Uint8ClampedArray(256 * 3);
  for (let k = 0; k < 256; k++) { const t = k / 255; let a = stops[0], b = stops[stops.length - 1];
    for (let q = 0; q < stops.length - 1; q++) if (t >= stops[q][0] && t <= stops[q + 1][0]) { a = stops[q]; b = stops[q + 1]; break; }
    const f = b[0] === a[0] ? 0 : (t - a[0]) / (b[0] - a[0]);
    for (let c = 0; c < 3; c++) lut[k * 3 + c] = a[1][c] + (b[1][c] - a[1][c]) * f; }
  return lut; };
const hex = h => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
const SST_C = ramp([[0, hex('#2a0b6e')], [.14, hex('#1d3fb8')], [.3, hex('#1e9be0')], [.44, hex('#2cd2b4')], [.58, hex('#8fe04d')], [.7, hex('#f3e04a')], [.83, hex('#f59a38')], [1, hex('#d4233d')]]);
const CHL_C = ramp([[0, hex('#1b3a9b')], [.25, hex('#1a9cc6')], [.45, hex('#20b089')], [.65, hex('#9fcb3a')], [.82, hex('#d9b03a')], [1, hex('#93531f')]]);
// Color-blind safe colors (v0.10, the "Color-blind safe colors" setting): about 1 in 12 men can't tell red from green, and the
// rainbow scales blur for them. These come from matplotlib's plasma (temperature) and viridis (water color, depth): evenly
// stepped, and their lightness alone keeps the order, so any eye reads which way is warmer or deeper.
const SST_V = ramp([[0, hex('#260591')], [.14, hex('#5e01a6')], [.3, hex('#9613a1')], [.44, hex('#be3885')], [.58, hex('#dd5e66')], [.7, hex('#f0804e')], [.83, hex('#fdab33')], [1, hex('#f4ed27')]]);
const CHL_V = ramp([[0, hex('#481d6f')], [.25, hex('#33628d')], [.45, hex('#218f8d')], [.65, hex('#3aba76')], [.82, hex('#90d743')], [1, hex('#fde725')]]);
let SST = SST_C, CHL = CHL_C;
const cssRamp = lut => `linear-gradient(90deg, ${[0, 32, 64, 96, 128, 160, 192, 224, 255].map(k => `rgb(${lut[k * 3]},${lut[k * 3 + 1]},${lut[k * 3 + 2]})`).join(',')})`;

// ---------- map ----------
// bounceAtZoomLimits off (Kyle, Dec 22): a pinch stops at the closest and farthest zoom. With it on, a pinch ran far past 17 to a blur with
// no detail, then the map jumped back out when the fingers lifted.
const map = L.map('map', { zoomControl: false, minZoom: 6, maxZoom: 17, bounceAtZoomLimits: false, maxBounds: CFG.bounds, maxBoundsViscosity: .7, worldCopyJump: false })
  .setView([CFG.start.lat, CFG.start.lon], CFG.start.z);
// The map can't wander off the app's area, but the middle of the screen (where the crosshair sits) can reach every edge of it:
// the limit is the area plus a screen all round, worked out again at each zoom. (A fixed limit stopped the crosshair half
// a screen short of the top, so zoomed out it couldn't reach Santa Monica Bay.)
function fitMaxBounds() {
  const b = L.latLngBounds(CFG.bounds), v = map.getBounds(), h = v.getNorth() - v.getSouth(), w = v.getEast() - v.getWest();   // a whole screen, so zooming out a step still reaches the edge
  map.setMaxBounds(L.latLngBounds([b.getSouth() - h, b.getWest() - w], [b.getNorth() + h, b.getEast() + w]));
}
map.on('zoomend resize', fitMaxBounds); fitMaxBounds();
L.control.zoom({ position: 'topright' }).addTo(map);
L.control.scale({ position: 'bottomleft', metric: false, imperial: true, maxWidth: 110 }).addTo(map);
map.attributionControl.setPrefix(false);
// Dec 12 small bug: the map's credits (the chart's "not for navigation", "Powered by Esri" when it's on) and the scale sat under the
// bottom bar; the map's bottom corners now sit just above whichever bar shows (the bar's top, as it moves, opens and folds)
(() => {
  const corners = [...map.getContainer().querySelectorAll('.leaflet-bottom')], bars = ['#botBar', '#dayBar', '#wxBar'].map(q => $(q)).filter(Boolean);
  let raf = 0;
  const lift = () => { raf = 0; let top = innerHeight;
    for (const b of bars) { const r = b.getBoundingClientRect(); if (r.height > 0 && r.bottom > innerHeight / 2) top = Math.min(top, r.top); }
    const up = top < innerHeight ? Math.max(0, Math.round(innerHeight - top + 4)) : 0, mb = map.getContainer().getBoundingClientRect().bottom;
    for (const c of corners) c.style.bottom = up ? Math.max(0, up - Math.round(innerHeight - mb)) + 'px' : ''; };
  const soon = () => { if (!raf) raf = requestAnimationFrame(lift); };
  if (window.ResizeObserver) { const ro = new ResizeObserver(soon); bars.forEach(b => ro.observe(b)); }
  const mo = new MutationObserver(soon); bars.forEach(b => mo.observe(b, { attributes: true, attributeFilter: ['hidden', 'class', 'style'] }));
  mo.observe(document.body, { attributes: true, attributeFilter: ['class'] }); const sh = $('#sheet'); if (sh) mo.observe(sh, { attributes: true, attributeFilter: ['data-state', 'style'] });
  addEventListener('resize', soon); soon();
})();
for (const [n, z] of [['relief', 200], ['sat', 210], ['chart', 250], ['water', 350], ['depth', 380], ['wind', 390], ['cur', 400], ['lines', 420], ['pipes', 425], ['tags', 428], ['places', 430], ['trk', 600], ['marks', 610]]) map.createPane(n).style.zIndex = z;   // Dec 14 review, item 8: the buoy temperature tags, bait barges and landing marks ('tags') sit just under the town names; the user's own marks, boat and pins stay on top
for (const n of ['water', 'depth', 'cur']) map.getPane(n).style.pointerEvents = 'none';

// NOAA's services render each tile on request: we ask for the tile's exact Web Mercator box, at the screen's pixel density.
const DPR = Math.min(2, Math.max(1, Math.round(window.devicePixelRatio || 1)));
const RR = encodeURIComponent(JSON.stringify({ rasterFunction: 'ColorHillshade' }));
const ExportLayer = L.TileLayer.extend({
  getTileUrl(c) {
    const s = this.getTileSize(), nw = L.point(c.x * s.x, c.y * s.y), se = nw.add(s), o = this.options;
    const a = L.CRS.EPSG3857.project(map.unproject(nw, c.z)), b = L.CRS.EPSG3857.project(map.unproject(se, c.z));
    return `${o.base}?bbox=${a.x.toFixed(1)},${b.y.toFixed(1)},${b.x.toFixed(1)},${a.y.toFixed(1)}&bboxSR=3857&imageSR=3857`
      + `&size=${s.x * DPR},${s.y * DPR}${o.dpi ? `&dpi=${96 * DPR}` : ''}&format=${o.fmt || 'png'}${o.extra || ''}&f=image`;
  },
  // iPhone app: no service worker there, so tiles load through fetch, where native.js keeps a copy for no-signal days
  createTile(c, done) {
    if (!NATIVE) return L.TileLayer.prototype.createTile.call(this, c, done);
    const t = document.createElement('img'); t.alt = ''; t.setAttribute('role', 'presentation');
    fetch(this.getTileUrl(c), { mode: 'cors' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
      .then(b => {
        if (t.getAttribute('src') === L.Util.emptyImageUrl) return;   // Leaflet dropped this tile while it was loading
        t.onload = () => done(null, t); t.onerror = () => done(new Error('tile'), t); t.src = t._blob = URL.createObjectURL(b);
      })
      .catch(e => done(e, t));
    return t;
  },
});
// crossOrigin: NOAA allows CORS, and CORS responses (unlike opaque ones) cost the offline cache only their real size
// relief as JPEG: 8-13x smaller than PNG with no visible difference (measured Dec 2026), so it loads faster on a weak signal and
// offline areas take far less room. The chart stays PNG: it needs transparency to sit over the relief.
// Bottom map styles. Blue and Depth colors are NOAA's two color hillshades. Sharp is a side-lit gray hillshade the same server
// makes from the depth data with the relief exaggerated, so ledges, banks and canyon walls stand out. Gray and Dark gray are
// the blue map through a filter. Other views keep the blue one underneath (Temps keeps Sharp).
const RELIEF = {
  color: [CFG.relief, { rasterFunction: 'ColorHillshade' }],
  color2: [CFG.relief, { rasterFunction: 'ColorHillshade2' }],   // warm shallows: stands in for Depth colors when zoomed out past the depth tiles
  sharp: [CFG.dem + '/exportImage', { rasterFunction: 'Hillshade', rasterFunctionArguments: { Azimuth: 315, Altitude: 45, ZFactor: 1e-4 } }],
};
const reliefKind = () => S.mode === 'gray' && S.tone === 'relief' ? (map.getZoom() >= 9 ? 'color' : 'color2') : S.mode === 'gray' && S.tone === 'bands' ? (map.getZoom() >= 9 ? 'sharp' : 'color2') : S.mode === 'gray' && S.tone === 'sharp' ? 'sharp' : S.mode === 'temps' && S.tone === 'sharp' ? 'sharp' : 'color';
let reliefSig = 'color', reliefPlain = false;
function reliefSync() {   // point the relief layer at the style in use (called when settings or the zoom change)
  // on the Relief map, the depth layer covers all the water, so NOAA's picture only shows on land: no fine shading worked out
  // under it (v0.9.12; that was about a fifth of the work left when zooming in close)
  const rk = reliefKind(), plain = S.mode === 'gray' && S.tone === 'relief'; if (rk === reliefSig && plain === reliefPlain) return; reliefSig = rk; reliefPlain = plain;
  relief.options.base = RELIEF[rk][0]; relief.options.extra = '&compressionQuality=80&renderingRule=' + encodeURIComponent(JSON.stringify(RELIEF[rk][1]));
  if (map.hasLayer(relief)) relief.redraw();
}
// Depth colors: [down to this many feet, r, g, b]. The breaks are ones fishermen use: 60 and 120 ft (10 and 20 fm), 300 ft (50 fm),
// 600 ft (100 fm) and 1,200 ft (200 fm).
const DSHADE_C = [[30, 232, 69, 44], [60, 242, 138, 46], [120, 242, 201, 76], [200, 163, 220, 74], [300, 63, 191, 138], [600, 58, 160, 216], [1200, 47, 95, 208], [Infinity, 43, 47, 143]];
const DSHADE_V = [[30, 236, 229, 27], [60, 155, 217, 60], [120, 82, 197, 105], [200, 37, 171, 130], [300, 33, 142, 141], [600, 45, 113, 142], [1200, 59, 82, 139], [Infinity, 71, 46, 124]];   // viridis, color-blind safe
let DSHADE = DSHADE_C;
const dShade = d => { for (const b of DSHADE) if (d < b[0]) return [b[1], b[2], b[3], 140]; return null; };
// Relief (the default Bottom map, v0.9.7): depth colors that run smoothly from red in the shallows through orange, yellow and
// green to blue offshore (on a log scale, so the fishing depths get most of the colors), lit from the northwest with a hillshade
// worked out from the app's own depth grid (the USGS 1 m survey near shore), and no chart on top: like a plotter's relief map.
const RAMP_C = [[0, 214, 38, 38], [8, 236, 82, 40], [20, 248, 150, 48], [40, 247, 211, 72], [70, 205, 228, 84], [110, 135, 214, 98], [170, 82, 198, 138],
  [260, 62, 182, 186], [400, 70, 156, 218], [700, 58, 118, 206], [1200, 48, 84, 182], [2400, 38, 56, 148], [4800, 28, 36, 108]];
// color-blind safe: viridis, yellow in the shallows to green, teal and blue offshore, getting darker the deeper it goes
const RAMP_V = [[0, 253, 231, 37], [8, 210, 226, 27], [20, 162, 218, 55], [40, 117, 208, 84], [70, 78, 195, 107], [110, 47, 180, 124], [170, 32, 163, 134],
  [260, 32, 146, 140], [400, 38, 130, 142], [700, 45, 113, 142], [1200, 53, 95, 141], [2400, 62, 76, 138], [4800, 69, 55, 129]];
let RELIEF_RAMP = RAMP_C;
const buildRlut = R => { const n = 6001, o = new Uint8Array(n * 3), L = v => Math.log(v + 10);   // one entry per foot, 0-6,000 ft
  for (let d = 0, k = 0; d < n; d++) { while (k < R.length - 2 && d > R[k + 1][0]) k++;
    const a = R[k], b = R[k + 1], t = Math.max(0, Math.min(1, (L(d) - L(a[0])) / (L(b[0]) - L(a[0]))));
    for (let j = 1; j <= 3; j++) o[d * 3 + j - 1] = Math.round(a[j] + (b[j] - a[j]) * t); }
  return o; };
let RLUT = buildRlut(RELIEF_RAMP);
const reliefZf = z => z >= 15 ? 4 : z >= 13 ? 6 : z >= 11 ? 8 : 10;   // how much the relief is exaggerated: more when zoomed out
const RELIEF_TICKS = [0, 30, 60, 120, 300, 600, 1200, 3000];
// "Fit colors" (on by default from zoom 11): the whole red-to-blue ramp spans the depths on screen, the way a plotter's depth
// shading range does, so a 30-60 ft reef runs red to blue instead of all orange. The range is rounded out to fishermen's numbers
// and the key shows it; the shallow-water hash stays at its real depth.
const NICE = [0, 5, 10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 120, 150, 200, 250, 300, 400, 500, 600, 800, 1000, 1200, 1500, 2000, 3000, 4800];
const Lf = v => Math.log(v + 10);
let RFIT = null, FLUT = RLUT, fitT = null;
function buildFlut(f) {
  const o = new Uint8Array(6001 * 3), L0 = Lf(0), L1 = Lf(f.hi >= 1500 ? 4800 : 900), a = Lf(f.lo), b = Lf(f.hi);   // a close-in range stops at mid blue, not navy, as plotters do
  for (let d = 0; d <= 6000; d++) { const t = Math.max(0, Math.min(1, (Lf(d) - a) / (b - a))), dn = Math.min(6000, Math.max(0, Math.round(Math.exp(L0 + t * (L1 - L0)) - 10))); o.set(RLUT.subarray(dn * 3, dn * 3 + 3), d * 3); }
  return o;
}
// Near shore, where the app has its own depth tiles (USGS 1 m survey blended with NOAA; depth.js), the relief picture is
// redrawn from them, so the shading shows the same reefs and ledges as the contours. Sharp (the Depth colors and Sharp maps) is
// worked out exactly as NOAA's server draws it (same light, same exaggeration), so it meets NOAA's own tiles without a seam.
// Blue keeps NOAA's colors and broad shading and gets the finer shading added; land stays NOAA's picture. Any problem: NOAA's.
const ReliefLayer = ExportLayer.extend({
  createTile(c, done) {
    const D = window.SFCDepth;
    if (reliefPlain || !(c.z >= 14 && D && D.usgsOf(c.z, c.x, c.y)) || typeof createImageBitmap !== 'function') return ExportLayer.prototype.createTile.call(this, c, done);
    const s = this.getTileSize(), t = document.createElement('canvas'); t.width = s.x * DPR; t.height = s.y * DPR;
    const style = reliefSig;
    const pic = fetch(this.getTileUrl(c), { mode: 'cors' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); }).then(b => createImageBitmap(b));
    Promise.all([pic, D.get(c.z, c.x, c.y).catch(() => null)]).then(([bm, g]) => {
      if (!t.width) { if (bm.close) bm.close(); return done(null, t); }   // Leaflet dropped this tile while it was loading
      const ctx = t.getContext('2d'); ctx.drawImage(bm, 0, 0, t.width, t.height); if (bm.close) bm.close();
      if (g && D.isUsgs(c.z, c.x, c.y)) try { reliefDetail(ctx, t.width, g, c, style); } catch (e) { console.error(e); }
      done(null, t);
    }).catch(e => done(e, t));
    return t;
  },
});
function reliefDetail(ctx, W, g, c, style) {
  const D = window.SFCDepth, N = D.N, lat = map.unproject([(c.x + .5) * 256, (c.y + .5) * 256], c.z).lat;
  const hs = D.shade(g, pxMeters(c.z, lat)), sharp = style === 'sharp';
  let hp = null;
  if (!sharp) {   // the fine shading only: the shade minus its own average over 5 x 5 pixels (two passes; land left out)
    const S1 = new Float32Array(N * N), C1 = new Float32Array(N * N); hp = new Float32Array(N * N);
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { let s1 = 0, c1 = 0; for (let dx = -2; dx <= 2; dx++) { const xx = x + dx; if (xx < 0 || xx >= N) continue; const w = hs[y * N + xx]; if (w === w) { s1 += w; c1++; } } S1[y * N + x] = s1; C1[y * N + x] = c1; }
    for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) {
      const v = hs[y * N + x]; if (!(v === v)) { hp[y * N + x] = NaN; continue; }
      let s2 = 0, c2 = 0; for (let dy = -2; dy <= 2; dy++) { const yy = y + dy; if (yy < 0 || yy >= N) continue; s2 += S1[yy * N + x]; c2 += C1[yy * N + x]; }
      hp[y * N + x] = v - s2 / c2;
    }
  }
  const A = sharp ? hs : hp, im = ctx.getImageData(0, 0, W, W), p = im.data, k = N / W;
  for (let Y = 0; Y < W; Y++) {
    const fy = Math.min(N - 1.001, Math.max(0, (Y + .5) * k - .5)), y0 = Math.floor(fy), ty = fy - y0, y1 = Math.min(N - 1, y0 + 1);
    for (let X = 0; X < W; X++) {
      const fx = Math.min(N - 1.001, Math.max(0, (X + .5) * k - .5)), x0 = Math.floor(fx), tx = fx - x0, x1 = Math.min(N - 1, x0 + 1);
      const a = A[y0 * N + x0], b = A[y0 * N + x1], cc = A[y1 * N + x0], d = A[y1 * N + x1];
      let v;
      if (a === a && b === b && cc === cc && d === d) v = (a * (1 - tx) + b * tx) * (1 - ty) + (cc * (1 - tx) + d * tx) * ty;
      else { v = ty < .5 ? (tx < .5 ? a : b) : (tx < .5 ? cc : d); if (!(v === v)) continue; }   // the shore: nearest sample, land stays NOAA's
      const i = (Y * W + X) * 4;
      if (sharp) { const gr = v * 255; p[i] = gr; p[i + 1] = gr; p[i + 2] = gr; }
      else { const f = Math.max(.45, Math.min(1.7, 1 + 1.4 * v)); p[i] = Math.min(255, p[i] * f); p[i + 1] = Math.min(255, p[i + 1] * f); p[i + 2] = Math.min(255, p[i + 2] * f); }
    }
  }
  ctx.putImageData(im, 0, 0);
}
const relief = new ReliefLayer('', { base: CFG.relief, fmt: 'jpg', extra: '&compressionQuality=80&renderingRule=' + RR, pane: 'relief', tileSize: 256, maxZoom: 17, maxNativeZoom: 16, crossOrigin: true, attribution: 'Relief and depths: NOAA NCEI' });
const chart = new ExportLayer('', { base: CFG.chart, dpi: true, pane: 'chart', tileSize: 512, maxZoom: 17, maxNativeZoom: 17, crossOrigin: true, attribution: 'Chart: NOAA Office of Coast Survey · not for navigation' });
// Dec 15 review: offline, chart tiles that aren't on the phone left a blank gray map with no word. Said once per offline spell. Ready for the boat
// saves the Bottom view's relief always and the chart only when it's on, so with a saved area the Bottom view is the one that works
let chartOffSaid = false;
chart.on('tileerror', () => {
  if (chartOffSaid || S.mode !== 'chart' || navigator.onLine !== false) return; chartOffSaid = true;
  toast(store.get('boat', null) || store.get('wholeMap', null) ? 'The chart isn’t saved on this phone here. The Bottom view is saved only inside your saved area; tap Bottom to see.' : 'The chart isn’t saved on this phone. Plan › Ready for the boat saves the map for no signal.', 8000, 'under');
});
window.addEventListener('online', () => { chartOffSaid = false; });
// Satellite: aerial photos over the color relief, like Navionics' satellite overlay on land and shallows. Where there's no photo
// (open water, Mexico: USGS sends white or empty tiles) the white is made see-through, so the blue relief shows instead.
const SatLayer = L.TileLayer.extend({
  getTileUrl(c) { return this._url.replace('{z}', c.z).replace('{y}', c.y).replace('{x}', c.x); },   // any zoom (offline saving asks ahead)
  createTile(c, done) {
    const cv = document.createElement('canvas'); cv.width = cv.height = 256;
    const img = new Image(); img.crossOrigin = 'anonymous';
    // Past the shallows the photo is only dark water with seams between flights, so it fades out from 33 to 66 ft deep (NOAA's
    // depth grid, quarter meters) and the relief takes over; land, kelp and shallow reef keep the photo. No grid: the whole photo.
    const grid = SFCDepth.get(c.z, c.x, c.y).catch(() => null);
    img.onload = () => grid.then(gd => {
      try {
        const g = cv.getContext('2d', { willReadFrequently: true }); g.drawImage(img, 0, 0, 256, 256);
        const d = g.getImageData(0, 0, 256, 256), p = d.data, M = 258; let n = 0;
        for (let y = 0, i = 0; y < 256; y++) for (let x = 0; x < 256; x++, i += 4) {
          if (p[i] > 247 && p[i + 1] > 247 && p[i + 2] > 247) { p[i + 3] = 0; n++; continue; }
          const q = gd ? gd[(y + 1) * M + x + 1] : 0;
          if (q < -40 && q !== SFCDepth.NODATA) { p[i + 3] = q <= -80 ? 0 : Math.round(255 * (q + 80) / 40); n++; }
        }
        if (n) g.putImageData(d, 0, 0);
        done(null, cv);
      } catch (e) { done(e, cv); }
    });
    img.onerror = () => done(new Error('tile'), cv);
    if (NATIVE) fetch(this.getTileUrl(c), { mode: 'cors' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })   // native.js keeps a copy
      .then(b => { img.src = cv._blob = URL.createObjectURL(b); }).catch(e => done(e, cv));
    else img.src = this.getTileUrl(c);
    return cv;
  },
});
const satL = new SatLayer(CFG.esriKey ? CFG.satEsri + encodeURIComponent(CFG.esriKey) : CFG.satUSGS, { pane: 'sat', tileSize: 256, minZoom: 10, maxZoom: 17,
  maxNativeZoom: CFG.esriKey ? 17 : 16, crossOrigin: true, attribution: CFG.esriKey ? 'Powered by Esri · Imagery: Esri, Maxar, Earthstar Geographics' : 'Imagery: USGS The National Map (USDA NAIP)' });
// Photos on land when zoomed in (Bottom view, zoom 13 and closer): the same aerial photos, but only where NOAA's depth survey says
// land, so harbors, jetties, piers and launch ramps look like themselves instead of a dark blur. The water keeps the bottom map.
// The depth tile comes first: a tile with no land in it never asks for a photo.
const LandLayer = SatLayer.extend({
  createTile(c, done) {
    const cv = document.createElement('canvas'); cv.width = cv.height = 256;
    SFCDepth.get(c.z, c.x, c.y).then(g => {
      const M = 258, land = new Uint8Array(M * M); let any = false;
      for (let i = 0; i < M * M; i++) if (g[i] > 0) { land[i] = 1; any = true; }   // above the waterline (missing data reads -32768)
      if (!any) { done(null, cv); return; }
      if (!NATIVE && DW.pics()) {   // in a worker: fetched, decoded and masked there
        DW.run({ kind: 'land', url: this.getTileUrl(c), land }, cv).then(r => { if (r && r.px && cv.width) cv.getContext('2d').putImageData(new ImageData(r.px, 256, 256), 0, 0); done(null, cv); },
          e => { DW.picFailed(e); this.landHere(cv, c, land, done); });
        return;
      }
      this.landHere(cv, c, land, done);
    }, e => done(e, cv));
    return cv;
  },
  landHere(cv, c, land, done) {   // on the page
      const img = new Image(); img.crossOrigin = 'anonymous';
      img.onload = () => {
        try {
          const x2 = cv.getContext('2d', { willReadFrequently: true }); x2.drawImage(img, 0, 0, 256, 256);
          const d = x2.getImageData(0, 0, 256, 256); SFCRelief.landMask(d.data, land);
          x2.putImageData(d, 0, 0); done(null, cv);
        } catch (e) { done(e, cv); }
      };
      img.onerror = () => done(new Error('tile'), cv);
      if (NATIVE) fetch(this.getTileUrl(c), { mode: 'cors' }).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
        .then(b => { img.src = cv._blob = URL.createObjectURL(b); }).catch(e => done(e, cv));
      else img.src = this.getTileUrl(c);
  },
});
const LAND_Z = 13;
const landL = new LandLayer(CFG.esriKey ? CFG.satEsri + encodeURIComponent(CFG.esriKey) : CFG.satUSGS, { pane: 'sat', tileSize: 256, minZoom: LAND_Z, maxZoom: 17,
  maxNativeZoom: 16, crossOrigin: true, attribution: CFG.esriKey ? 'Powered by Esri · Imagery: Esri, Maxar, Earthstar Geographics' : 'Imagery: USGS The National Map (USDA NAIP)' });
if (NATIVE) for (const l of [relief, chart, satL, landL]) l.on('tileunload', e => { if (e.tile._blob) { URL.revokeObjectURL(e.tile._blob); e.tile._blob = null; } });
const awaitingDepth = new Map();
watchDetails(relief, true);
relief.addTo(map); chart.addTo(map);

// ---------- state ----------
const HASH_AT_START = location.hash;          // read before the share-link code below clears it: Home (home.js) opens the map for a link, as always
const VER_BEFORE = store.get('ver', null);   // the version this phone ran last, before it's updated below (null: never): Home's one-time port question (home.js)
const S = Object.assign({ screen: 'auto', nightRed: false, cvd: false, mode: 'gray', tone: 'relief', contrast: 1.5, chartOp: .7, chartOpR: 0, ov: 'temp', ovOp: .8, stretch: true,
  breaks: true, iso: false, fm: true, spots: true, buoys: true, marks: true, port: 0, preset: null,
  dBand: false, dMin: 20, dMax: 80, dShallow: false, dShallowFt: 10, dCont: 'auto', cross: false, speed: 20, cur: 'off', catches: true, hide: false, tBand: false, tMin: 61, tMax: 67, wind: false, hard: false, btype: true, rfit: true, struct: false, mpa: true, blocks: false, high: false, steep: false, wxv: 'wind', bait: true, counts: true, places: true, crew: true, landPhoto: true, legMini: true, fold: { bottom: true }, toolsOpen: false, curLast: 'now', wxCur: false, curDepth: 0 }, store.get('state', {}));
const save = () => store.set('state', S);
if (store.get('toneV', 0) < 1) { if (S.tone === 'gray') S.tone = 'color'; store.set('toneV', 1); save(); }
if (S.tone === 'dark') { S.tone = 'gray'; save(); }   // v0.15.3: Dark gray is gone (Settings › Night darkens the whole app)   // v0.7: gray was only ever the default; dark was a choice, so it stays
const verLess = (a, b) => { const x = String(a).split('.').map(Number), y = String(b).split('.').map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) < (y[i] || 0); return false; };
{ const v = store.get('ver', null); if (v && verLess(v, '0.9.7')) { S.tone = 'relief'; S.hard = false; S.legMini = true; S.fold = { ...(S.fold || {}), bottom: true }; save(); } }   // v0.9.7, once: everyone moves to the new Relief map, rock off, the key and the bottom options folded
const reliefOn = () => S.mode === 'gray' && S.tone === 'relief';
let palNow = false;
function palApply(redraw = true) {   // Classic or color-blind safe colors (S.cvd), everywhere the app colors water
  const v = !!S.cvd; palNow = v; document.documentElement.classList.toggle('cvd', v); SST = v ? SST_V : SST_C; CHL = v ? CHL_V : CHL_C; DSHADE = v ? DSHADE_V : DSHADE_C;
  RELIEF_RAMP = v ? RAMP_V : RAMP_C; RLUT = buildRlut(RELIEF_RAMP); FLUT = RFIT ? buildFlut(RFIT) : RLUT;
  if (!redraw) return;
  wxLuts(); if (map.hasLayer(depthL)) depthL.redraw(); if (map.hasLayer(water)) water.redraw(); if (map.hasLayer(windL)) windL.redraw(); legend();
}
palApply(false);
function computeFit() {   // the depths on screen, 3rd to 97th percentile, rounded out to NICE numbers; null = the full scale
  if (!reliefOn() || !S.rfit || map.getZoom() < 11) return null;
  const z = Math.min(16, Math.round(map.getZoom())), pb = map.getPixelBounds(), sc = map.getZoomScale(z, map.getZoom()), p0 = pb.min.multiplyBy(sc), p1 = pb.max.multiplyBy(sc), v = [];
  for (let tx = Math.floor(p0.x / 256); tx <= Math.floor(p1.x / 256); tx++) for (let ty = Math.floor(p0.y / 256); ty <= Math.floor(p1.y / 256); ty++) {
    const g = DL.peek(z, tx, ty); if (!g) continue;
    const x0 = Math.max(0, Math.floor(p0.x - tx * 256)), x1 = Math.min(255, Math.ceil(p1.x - tx * 256)), y0 = Math.max(0, Math.floor(p0.y - ty * 256)), y1 = Math.min(255, Math.ceil(p1.y - ty * 256));
    for (let y = y0; y <= y1; y += 6) for (let x = x0; x <= x1; x += 6) { const q = g[(y + 1) * 258 + x + 1]; if (q < 0 && q !== DL.NODATA) v.push(-q / DL.SCALE * DL.FT); }
  }
  if (v.length < 40) return RFIT;   // not enough water loaded yet: keep what's showing
  v.sort((a, c) => a - c); const lo = v[Math.floor(v.length * .03)], hi = v[Math.floor(v.length * .97)];
  let i = 0, j = NICE.length - 1; while (i + 1 < NICE.length && NICE[i + 1] <= lo) i++; while (j > 0 && NICE[j - 1] >= hi) j--;
  while (Lf(NICE[j]) - Lf(NICE[i]) < .6 && (i > 0 || j < NICE.length - 1)) { if (j < NICE.length - 1) j++; if (Lf(NICE[j]) - Lf(NICE[i]) < .6 && i > 0) i--; }   // never stretch a flat bottom into noise
  return { lo: NICE[i], hi: NICE[j] };
}
function fitSync() {   // refit; the depth tiles redraw only when the rounded range changes
  const f = computeFit(), k = f ? `${f.lo}-${f.hi}` : 'full', had = RFIT ? `${RFIT.lo}-${RFIT.hi}` : 'full'; if (k === had) return;
  RFIT = f; FLUT = f ? buildFlut(f) : RLUT; if (map.hasLayer(depthL)) depthL.redraw(); legend();
}
const fitSoon = () => { clearTimeout(fitT); fitT = setTimeout(fitSync, 260); };
const chartOpNow = () => reliefOn() ? (S.chartOpR || 0) : S.chartOp;   // Relief hides the chart unless it's turned up; the other styles keep their own setting
let D = null, temp = null, chlNow = null, chlAge = null, depth = null, SP = { spots: [], ports: [] };
// a water-color day's label: "Dec 13", or "Dec 13 (Aqua, estimated calibration)" when that day is mostly from a satellite on its usual match (chl.est, big_chl.py, Dec 15, 2026)
// the newest water color look's age by the temperatures' own rule (tempsLook). Its days come without a year ("Dec 19"): the last one that isn't ahead of today
function colorLook() {
  const d = D && D.chl && D.chl.days && D.chl.days[D.chl.days.length - 1], m = /^(\w{3}) (\d+)$/.exec(d || ''), k = m ? MON.indexOf(m[1]) : -1; if (k < 0) return null;
  const y = +laParts(new Date()).year, iso = n => `${n}-${String(k + 1).padStart(2, '0')}-${m[2].padStart(2, '0')}`, days = daysSince(iso(daysSince(iso(y)) < -1 ? y - 1 : y));
  return { days: Math.max(0, days), old: days >= 2, late: days >= 3 };
}
const chlDay = i => D.chl.days[i] + (D.chl.est && D.chl.est[i] ? ` (${D.chl.est[i]}, estimated calibration)` : '');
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
    const tb = S.tBand && S.ov === 'temp' ? [Math.min(S.tMin, S.tMax), Math.max(S.tMin, S.tMax)] : null;   // highlight a temperature range, dim the rest
    for (let y = 0; y < s.y; y++) for (let x = 0; x < s.x; x++) {
      const v = f(lats[y], lons[x]); if (v == null) continue;
      const k = Math.max(0, Math.min(255, Math.round((v - lo) / span * 255))), p = (y * s.x + x) * 4;
      px[p] = lut[k * 3]; px[p + 1] = lut[k * 3 + 1]; px[p + 2] = lut[k * 3 + 2]; px[p + 3] = !tb || (v >= tb[0] && v <= tb[1]) ? 255 : 52;
    }
    ctx.putImageData(img, 0, 0);
    // cut the land out with the coastline (even-odd, so bays stay open)
    const ox = c.x * s.x, oy = c.y * s.y, pt = q => map.project([q[1], q[0]], c.z);
    ctx.globalCompositeOperation = 'destination-out'; ctx.beginPath();
    for (const ring of [D.land, ...D.rings]) { ring.forEach((q, k) => { const p = pt(q); k ? ctx.lineTo(p.x - ox, p.y - oy) : ctx.moveTo(p.x - ox, p.y - oy); }); ctx.closePath(); }
    ctx.fill('evenodd');
    // Baja: its own coastline (NASA's map's land, every 2 miles), in a pass of its own: in one even-odd pass the strip where the two
    // coastlines overlap would count twice and come back as water
    if (BT && S.ov === 'temp' && lats[s.y - 1] <= BT.top + .05) {
      const la0 = lats[s.y - 1] - .02, la1 = lats[0] + .02, lo0 = lons[0] - .02, lo1 = lons[s.x - 1] + .02; let any = false; ctx.beginPath();
      for (const { r, bb } of BT.rings) { if (bb[0] > la1 || bb[1] < la0 || bb[2] > lo1 || bb[3] < lo0) continue; any = true;
        r.forEach((q, k) => { const p = pt(q); k ? ctx.lineTo(p.x - ox, p.y - oy) : ctx.moveTo(p.x - ox, p.y - oy); }); ctx.closePath(); }
      if (any) ctx.fill('evenodd');
    }
    ctx.globalCompositeOperation = 'source-over';
    return t;
  },
});
const waterCredit = d => `Water: ${d && d.sharpVia ? esc(d.sharpVia) + ', ' : ''}NOAA CoastWatch, NASA JPL (MUR), NDBC/CDIP · Copernicus Sentinel-3`;
const water = new Water({ pane: 'water', opacity: S.ovOp, maxZoom: 17, attribution: waterCredit() });
// the sharp map came from NASA's archive while NOAA's server was down (pipeline/l3s_nasa.py): the map's credit says so
function creditWater() {
  const a = waterCredit(D), c = map.attributionControl; if (a === water.options.attribution) return;
  if (map.hasLayer(water)) { c.removeAttribution(water.options.attribution); c.addAttribution(a); }
  water.options.attribution = a;
}

// ---------- depth highlight, shallow water and fine contours (from NOAA's depth survey, per tile) ----------
const DL = window.SFCDepth;
const BAND = [196, 255, 24, 118], SHALLOW = [255, 64, 40, 128];   // RGBA (alpha out of 255)
function contourStep(z) {
  if (S.dCont === 'off') return 0;
  if (S.dCont === 'auto') return S.mode !== 'gray' && S.mode !== 'sat' ? 0 : z >= 15 ? 5 : z === 14 ? 10 : z === 13 ? 20 : z === 12 ? 30 : z === 11 ? 60 : z === 10 ? 120 : 0;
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
const depthWanted = () => (S.tone === 'bands' && S.mode === 'gray') || (S.tone === 'relief' && S.mode === 'gray') || S.dBand || S.dShallow || ((S.hard || S.steep) && S.mode !== 'temps') || (S.dCont !== 'off' && !(S.dCont === 'auto' && S.mode !== 'gray' && S.mode !== 'sat'));
// Fills (depth band, shallow water, rough bottom) are computed for every canvas pixel and written straight into the tile with
// putImageData. No shared scratch canvas: Safari can carry out a drawImage after the call returns, so a scratch canvas reused by
// the next tile handed one tile another tile's shading (that put depth color on land on iPhones).
// Relief smooths the depths inside their own rounding (relief.js: dequant): NOAA's and the USGS tiles both store quarter meters,
// so a gentle slope comes out as terraces, and the hillshade turned those into stripes (worst zoomed in close).
// The tile's picture (Relief, Depth colors, the shallow hash, the band, rock texture, steep edges) is drawn by relief.js, in a
// background worker when the phone has one (depthwork.js; v0.9.12: zooming in used to freeze the screen for a second or two
// while it worked), here otherwise. Both run the same code, so the pixels are the same.
function rockMask(z, c) {   // no texture shading in the state's mapped waters (its seafloor map shows the rock there) or inside enclosed harbors
  const tb = ROCK && c ? L.latLngBounds(map.unproject([c.x * 256, (c.y + 1) * 256], z), map.unproject([(c.x + 1) * 256, c.y * 256], z)) : null;
  if (!(tb && (ROCK.box.intersects(tb) || ROCK.harbors.some(h => tb.intersects([[h[0], h[1]], [h[2], h[3]]]))))) return null;
  const n = 256 * 2 ** z, lat = new Float64Array(256), lon = new Float64Array(256), CV = new Uint8Array(65536); let anyc = false;
  for (let i = 0; i < 256; i++) { lat[i] = Math.atan(Math.sinh(Math.PI * (1 - 2 * (c.y * 256 + i + .5) / n))) * 180 / Math.PI; lon[i] = (c.x * 256 + i + .5) / n * 360 - 180; }
  const hb = ROCK.harbors.filter(h => tb.intersects([[h[0], h[1]], [h[2], h[3]]]));
  for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) if (rockCov(lat[y], lon[x]) || hb.some(h => lat[y] >= h[0] && lat[y] <= h[2] && lon[x] >= h[1] && lon[x] <= h[3])) { CV[y * 256 + x] = 1; anyc = true; }
  return anyc ? CV : null;
}
function depthJob(W, g, z, temps, c) {   // what relief.js needs for this tile (null: nothing to draw)
  const band = !temps && S.dBand, shallow = !temps && S.dShallow, hard = S.hard && !temps && z >= 13, steep = S.steep && !temps && z >= 13;
  const shade = S.tone === 'bands' && S.mode === 'gray';   // "Depth colors": every depth range gets its own color
  const relief = S.tone === 'relief' && S.mode === 'gray';   // "Relief": smooth depth colors, lit from the northwest
  const want = contourWant(z).want;
  if (!band && !shallow && !hard && !steep && !shade && !relief && !want.length) return null;
  const lat = relief && c ? map.unproject([(c.x + .5) * 256, (c.y + .5) * 256], z).lat : 33;
  return { want, g, z, W, gx0: c ? c.x * W : 0, gy0: c ? c.y * W : 0, relief, shade, band, shallow, hard, steep, lo: Math.min(S.dMin, S.dMax), hi: Math.max(S.dMin, S.dMax), sh: S.dShallowFt,
    pxM: pxMeters(z, lat), pxM33: pxMeters(z, 33), zf: reliefZf(z), dshade: DSHADE, shallowCol: SHALLOW, bandCol: BAND, cv: hard ? rockMask(z, c) : null };
}
function fillDepth(t, g, z, temps, c) {   // drawn here (no worker, or it failed)
  const o = depthJob(t.width, g, z, temps, c); if (!o || !(o.relief || o.shade || o.band || o.shallow || o.hard || o.steep)) return;
  const px = SFCRelief.paint({ ...o, lut: FLUT }); if (px) t.getContext('2d').putImageData(new ImageData(px, t.width, t.width), 0, 0);
}
// the workers: up to three (one fewer than the phone's cores), each with the current Relief colors; tiles the map has dropped
// while they waited (zoomed past) are skipped, not drawn
const DW = (() => {
  let ws = null, dead = false, seq = 0, lv = 0, lutRef = null, picFails = 0; const q = [], busy = new Map(), st = { sent: 0, back: 0, skipped: 0, failed: 0, pics: 0 };
  const giveUp = () => { dead = true; for (const w of ws || []) { try { w.terminate(); } catch (e) {} const j = busy.get(w); if (j) j.no(new Error('worker')); } busy.clear(); ws = null; while (q.length) q.shift().no(new Error('worker')); };
  function init() {
    if (ws || dead) return !!ws;
    try { if (typeof Worker !== 'function' || typeof ImageData !== 'function' || window.sfcNoWorker) throw new Error('none');
      const n = Math.max(1, Math.min(3, (navigator.hardwareConcurrency || 2) - 1)); ws = [];
      for (let i = 0; i < n; i++) { const w = new Worker('depthwork.js'); w.lv = -1; w.onmessage = e => back(w, e.data); w.onerror = e => { e.preventDefault && e.preventDefault(); giveUp(); }; ws.push(w); }
    } catch (e) { dead = true; ws = null; }
    return !!ws;
  }
  function back(w, m) { const j = busy.get(w); busy.delete(w); if (j && j.id === m.id) { if (m.err) { st.failed++; j.no(new Error(m.err)); } else if (++st.back) j.ok({ px: m.px ? new Uint8ClampedArray(m.px.buffer || m.px) : null, cs: m.cs || null }); } pump(); }
  function pump() {
    if (!ws) return;
    for (const w of ws) {
      if (busy.has(w)) continue;
      let j; while ((j = q.shift()) && !j.t.width) { st.skipped++; j.ok(undefined); }   // dropped while waiting
      if (!j) return;
      if (FLUT !== lutRef) { lutRef = FLUT; lv++; }
      const job = { ...j.o, lv }, msg = { id: j.id, job }, tr = [];
      if (job.g) { job.g = job.g.slice(); tr.push(job.g.buffer); }
      if (job.cv) tr.push(job.cv.buffer); if (job.land) tr.push(job.land.buffer);
      if (w.lv !== lv) { msg.lut = FLUT.slice(); msg.lv = lv; w.lv = lv; tr.push(msg.lut.buffer); }
      busy.set(w, j); st.sent++; if (job.kind) st.pics++; w.postMessage(msg, tr);
    }
  }
  return {
    ok: () => init(),
    run(o, t) { return new Promise((ok, no) => { q.push({ id: ++seq, o, t, ok, no }); pump(); }); },
    // pictures (rock, kelp, land photos) in the workers too, unless the phone's workers can't (no OffscreenCanvas) or keep failing
    pics: () => init() && picFails < 4,
    picFailed(e) { if (/OffscreenCanvas|no 2D/.test(String(e && e.message))) picFails = 4; else picFails++; },
    stats: () => ({ ...st, workers: ws ? ws.length : 0, dead }),
  };
})();
function drawDepth(t, g, z, c) {   // all here, at once
  const ctx = t.getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, t.width, t.height);
  fillDepth(t, g, z, S.mode === 'temps', c); depthLines(t, g, z);
}
function drawDepthSoon(t, g, z, c) {   // the picture and the contour lines worked out by a worker, drawn here (a worker problem: all of it here)
  const o = depthJob(t.width, g, z, S.mode === 'temps', c);
  if (!o) { drawDepth(t, g, z, c); return Promise.resolve(); }
  if (!DW.ok()) { drawDepth(t, g, z, c); return Promise.resolve(); }
  return DW.run(o, t).then(r => {
    if (r === undefined || !t.width) return;   // the map dropped this tile while it waited
    const ctx = t.getContext('2d'); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, t.width, t.height);
    if (r.px) ctx.putImageData(new ImageData(r.px, t.width, t.width), 0, 0);
    depthLines(t, g, z, r.cs);
  }, e => { if (t.width) drawDepth(t, g, z, c); });
}
function contourWant(z) {   // the contour depths this tile gets (the lines, plus the depth band's edges)
  const lo = Math.min(S.dMin, S.dMax), hi = Math.max(S.dMin, S.dMax), step = contourStep(z), lv = levels(step), edges = S.dBand ? [lo, hi].filter(v => v > 0) : [];
  return { step, lv, edges, want: [...new Set(lv.concat(edges))].sort((a, b) => a - b) };
}
function depthLines(t, g, z, cs0) {   // contour lines and their depth labels, over the picture (cs0: the lines, worked out by a worker)
  const ctx = t.getContext('2d'), temps = S.mode === 'temps', dark = S.tone === 'dark' && S.mode !== 'chart';
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  const { step, lv, edges, want } = contourWant(z);
  if (!want.length) return;
  const cs = cs0 || DL.contours(g, want), isIdx = ft => step > 0 && ft <= FINE && ft % (5 * step) === 0;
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
    const wait = c.z >= 14 && usgsP ? Promise.race([usgsP, new Promise(r => setTimeout(r, 2500))]) : Promise.resolve();   // close in, the USGS list decides where the grid comes from
    wait.then(() => DL.get(c.z, c.x, c.y)).then(g => (t.width ? drawDepthSoon(t, g, c.z, c) : Promise.resolve()).then(() => { t.hasDepthData = true; }).catch(e => console.error(e)).then(() => { done(null, t); if (reliefOn() && S.rfit) fitSoon(); }), () => done(null, t));   // width 0: the map dropped this tile while its depths were loading
    return t;
  },
});
const depthL = new DepthLayer({ pane: 'depth', minZoom: 9, maxZoom: 17, maxNativeZoom: 16, tileSize: 256, keepBuffer: 1 });
// ---------- rock (hard bottom) in California's mapped waters: the state's seafloor map (data/rock.json, tiles/rock; pipeline/rock.py) ----------
// CDFW's hard/soft map from the state's multibeam surveys. Against NOAA's charted bottom samples it found rock 2-2.5 times as
// often as the app's own texture shading, with about the same false alarms on sand (tools/rock_test.py), so in the waters it
// covers it is the rock layer and the texture shading steps aside; farther out (the outer banks, Mexico) the texture stays.
let ROCK = null;
const rockPx = new Map();   // zoom-14 rock tiles read for the tap readout: "z/x/y" -> 256x256 opacity (null while loading)
// the app's own near-shore depth tiles (USGS 1 m + NOAA, data/usgs.json; depth.js). The list is asked for as soon as the app
// starts, and the first depth tiles wait for it (up to 2.5 s), so they come from the right place the first time; if it comes
// later, the tiles that should come from it are drawn again. (Before v0.9.8 the list waited for today's data, and on a phone
// connection the zoomed-in tiles often stayed NOAA's.)
// Overview colors only, behind every real tile. Never used for soundings, navigation, hazards or structure.
const overviewPane = map.createPane('depthOverview');
overviewPane.style.zIndex = '190';
overviewPane.style.pointerEvents = 'none';
let overview = null, overviewSource = null, overviewColors = null;
function makeOverview(bounds) {
  const values = unpack(D.depth), { nx, ny, lat0, res } = G;
  if (values.length !== nx * ny) return null;
  // Below sea level can also mean inland basins. Require a water path to the Pacific on this grid.
  const ocean = new Uint8Array(values.length), queue = new Int32Array(values.length);
  let tail = 0;
  const add = i => { if (values[i] > 0 && !ocean[i]) { ocean[i] = 1; queue[tail++] = i; } };
  for (let y = 0; y < ny; y++) add(y * nx);
  for (let k = 0; k < tail; k++) {
    const i = queue[k];
    if (i % nx) add(i - 1);
    if (i % nx < nx - 1) add(i + 1);
    if (i >= nx) add(i - nx);
    if (i + nx < values.length) add(i + nx);
  }
  if (!tail) return null;
  const nw = map.project(bounds.getNorthWest(), 10), se = map.project(bounds.getSouthEast(), 10);
  const t = document.createElement('canvas');
  t.width = nx; t.height = Math.round((se.y - nw.y) * nx / (se.x - nw.x));
  const ctx = t.getContext('2d'), img = ctx.createImageData(t.width, t.height), px = img.data;
  // South row first, meters. Reproject the rows for Leaflet. Leave land and missing cells transparent.
  for (let y = 0; y < t.height; y++) {
    const lat = map.unproject([nw.x, nw.y + (y + .5) * (se.y - nw.y) / t.height], 10).lat;
    const row = Math.round((lat - lat0) / res);
    if (row < 0 || row >= ny) continue;
    for (let x = 0; x < nx; x++) {
      const meters = values[row * nx + x];
      if (!ocean[row * nx + x]) continue;
      const k = Math.min(6000, Math.round(meters * 3.28084)) * 3, j = (y * nx + x) * 4;
      px[j] = FLUT[k]; px[j + 1] = FLUT[k + 1]; px[j + 2] = FLUT[k + 2]; px[j + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  ctx.globalCompositeOperation = 'destination-out'; ctx.beginPath();
  for (const ring of [D.land, ...D.rings]) {
    ring.forEach(([lon, lat], i) => {
      const p = map.project([lat, lon], 10), x = (p.x - nw.x) * nx / (se.x - nw.x), y = (p.y - nw.y) * t.height / (se.y - nw.y);
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    });
    ctx.closePath();
  }
  ctx.fill('evenodd');
  return L.imageOverlay(t.toDataURL('image/png'), bounds, { pane: 'depthOverview', className: 'coarseDepth', interactive: false });
}
function overviewSync(gap) {
  const was = !!overview && map.hasLayer(overview);
  let bounds;
  if (gap && reliefOn() && map.getZoom() <= 13 && D && G && D.depth && D.land && D.rings && G.res === .01 && G.lon0 === -120.6 && G.lat0 === 30.3 && G.nx === 481 && G.ny === 421) {
    const { lat0, lon0, nx, ny, res } = G;
    bounds = L.latLngBounds([lat0 - res / 2, lon0 - res / 2], [lat0 + (ny - .5) * res, lon0 + (nx - .5) * res]);
  }
  const need = !!bounds && bounds.intersects(map.getBounds());
  if (was && (!need || overviewSource !== D || overviewColors !== FLUT)) map.removeLayer(overview);
  if (need && (!overview || overviewSource !== D || overviewColors !== FLUT)) {
    overview = null;
    try { overview = makeOverview(bounds); } catch (_) { /* retain the Chart shortcut */ }
    overviewSource = D; overviewColors = FLUT;
  }
  if (need && overview && !map.hasLayer(overview)) overview.addTo(map);

}

// The preview is visual only. It never enters DL's sample, contour or waypoint caches.
// Under the original image pane (200), so late tiles replace the preview on their own.
// Taper the preview only at its coverage limit. Include the one-cell halo from adjoining tiles.
// Distance is in preview pixels. Land stays distinct from a missing survey, as in the source.
function softenCoast(px, g) {
  const stride = DL.M, distance = new Uint8Array(g.length), span = 16;
  for (let i = 0; i < g.length; i++) {
    if (g[i] === DL.NODATA) continue;
    const left = i % stride ? distance[i-1] : span, above = i >= stride ? distance[i-stride] : span;
    distance[i] = Math.min(span, left+1, above+1);
  }
  for (let i = g.length-1; i >= 0; i--) {
    const right = (i+1) % stride ? distance[i+1] : span, below = i+stride < g.length ? distance[i+stride] : span;
    distance[i] = Math.min(distance[i], right+1, below+1);
  }
  for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) {
    const a = distance[(y+1)*stride+x+1] / span;
    if (a === 1) continue;
    px[(y*256+x)*4+3] *= a*a*(3-2*a);
  }
}
const coastPane = map.createPane('coastPreview');
coastPane.style.zIndex = '195';
coastPane.style.pointerEvents = 'none';
const coastKeys = new Set(["678/1634","678/1635","678/1636","678/1637","679/1634","679/1635","679/1636","679/1637","680/1634","680/1635","680/1636","680/1637","680/1638","681/1634","681/1635","681/1636","681/1637","681/1638","681/1639","682/1634","682/1635","682/1636","682/1637","682/1638","682/1639","682/1640","682/1641","683/1634","683/1635","683/1636","683/1637","683/1638","683/1639","683/1640","683/1641","684/1634","684/1635","684/1636","684/1637","684/1639","684/1643","684/1644","684/1645","684/1646","685/1634","685/1635","685/1636","685/1637","685/1643","685/1644","685/1645","685/1646","686/1634","686/1635","686/1636","686/1637","686/1643","686/1644","686/1645","686/1646","687/1635","687/1636","687/1644","687/1645","687/1646","687/1647","688/1635","688/1636","688/1644","688/1645","688/1646","688/1647","688/1650","688/1651","689/1634","689/1635","689/1636","689/1645","689/1646","689/1647","689/1650","689/1651","690/1634","690/1635","690/1636","690/1646","690/1647","690/1655","690/1656","691/1634","691/1635","691/1646","691/1653","691/1654","691/1655","691/1656","692/1634","692/1635","692/1639","692/1640","692/1642","692/1643","692/1653","692/1654","692/1656","693/1634","693/1635","693/1636","693/1642","693/1643","693/1644","693/1645","693/1653","693/1654","693/1655","693/1656","694/1635","694/1636","694/1643","695/1635","695/1636","696/1635","696/1636","697/1635","697/1636","697/1649","698/1635","698/1636","698/1637","698/1638","698/1643","698/1644","698/1648","698/1649","698/1650","698/1651","699/1635","699/1636","699/1637","699/1638","699/1639","699/1643","699/1644","699/1645","699/1649","699/1650","699/1651","699/1652","700/1636","700/1637","700/1638","700/1639","700/1640","700/1643","700/1644","700/1645","700/1650","700/1651","700/1652","700/1653","701/1639","701/1640","701/1644","701/1645","701/1646","701/1651","701/1652","701/1653","702/1639","702/1640","702/1641","702/1642","702/1645","702/1646","703/1639","703/1640","703/1641","703/1642","704/1639","704/1640","704/1641","704/1642","705/1640","705/1641","705/1642","705/1644","705/1654","706/1641","706/1642","707/1641","707/1642","707/1643","708/1642","708/1643","708/1644","709/1643","709/1644","709/1645","710/1644","710/1645","710/1646","711/1645","711/1646","711/1647","712/1646","712/1647","712/1648","712/1649","712/1651","712/1652","712/1653","712/1654","712/1655","713/1647","713/1648","713/1649","713/1650","713/1651","713/1652","713/1653","713/1654","713/1655","713/1656","714/1652","714/1653","714/1654","714/1655","714/1656","715/1653","715/1654","715/1655","715/1656"]);
const CoastPreview = L.GridLayer.extend({
  createTile(c, done) {
    const tile = document.createElement('canvas');
    tile.className = 'coastDepth'; tile.width = tile.height = 256;
    const finish = () => done(null, tile);
    const key = c.x + '/' + c.y;
    if (c.z !== 12 || !coastKeys.has(key) || typeof DecompressionStream === 'undefined' || !DL.readSfd) {
      queueMicrotask(finish);
      return tile;
    }
    const signal = new AbortController();
    tile.previewAbort = signal;
    const timer = setTimeout(() => signal.abort(), 12000);
    fetch(new URL('tiles/usgs/preview1/12/' + key + '.bin', document.baseURI), { signal: signal.signal })
      .then(r => { if (!r.ok) throw Error('Preview unavailable'); return r.arrayBuffer(); })
      .then(DL.readSfd)
      .then(g => {
        if (!tile.width || !reliefOn() || signal.signal.aborted) return;
        const opt = depthJob(256, g, 12, false, c);
        if (!opt) return;
        // Keep the actual measurements, depth bands and fishing layers separate.
        const pixels = SFCRelief.paint({ ...opt, band:false, shallow:false, steep:false, hard:false, lut:FLUT });
        if (pixels && overview && map.hasLayer(overview)) softenCoast(pixels, g);
        if (pixels) tile.getContext('2d').putImageData(new ImageData(pixels, 256, 256), 0, 0);
      })
      .catch(() => {}) // leave transparent so the regional overview stays visible
      .finally(() => { clearTimeout(timer); if (tile.width) finish(); });
    return tile;
  },
});
const coastPreview = new CoastPreview({ pane:'coastPreview', minZoom:12, maxZoom:13, maxNativeZoom:12,
  tileSize:256, keepBuffer:0, updateWhenIdle:true, attribution:'Preview: USGS CoNED and NOAA NCEI' });
coastPreview.on('tileunload', e => {
  const t = e.tile; if (t.previewAbort) t.previewAbort.abort(); t.width = t.height = 0;
});
let previewColors = null, detailStatus = '', detailFrame = 0;
function detailCheck() {
  if (detailFrame) return;
  detailFrame = requestAnimationFrame(() => {
    detailFrame = 0;
    const z = map.getZoom(), want = reliefOn() && map.hasLayer(z < 9 ? relief : depthL);
    let waiting = false, failed = false;
    if (want) {
      const size = map.getSize(), box = map.getContainer().getBoundingClientRect();
      for (const [tile, entry] of awaitingDepth) {
        if (!tile.isConnected || !entry.show || entry.zoom !== Math.min(16, Math.round(z))) continue;
        const rect = tile.getBoundingClientRect();
        if (rect.right <= box.left || rect.left >= box.left + size.x || rect.bottom <= box.top || rect.top >= box.top + size.y) continue;
        if (entry.failed) failed = true; else waiting = true;
      }
    }
    const gap = waiting || failed;
    overviewSync(gap && z <= 13);
    const show = gap && z >= 12 && z <= 13;
    if (!show && map.hasLayer(coastPreview)) map.removeLayer(coastPreview);
    if (show) {
      if (!map.hasLayer(coastPreview)) coastPreview.addTo(map);
      else if (previewColors !== FLUT) coastPreview.redraw();
      previewColors = FLUT;
    }
    const backup = overview && map.hasLayer(overview);
    const msg = !gap ? '' : backup ? (waiting ? 'Approx. depths · loading' : 'Backup · approx. depths') :
      waiting ? 'Loading detail…' : 'Detail unavailable · try Chart';
    if (detailStatus !== msg) { detailStatus = msg; legend(); }
  });
}
function clearDetail(t) {
  const e = awaitingDepth.get(t);
  if (e) { clearTimeout(e.timer); awaitingDepth.delete(t); detailCheck(); }
}
// At zooms 6–8 only the relief imagery loads. From 9 on, the depth grid paints the water.
function watchDetails(layer, wide) {
  layer.on('tileloadstart', e => {
    if (wide && e.coords.z >= 9) return;
    const t = e.tile, entry = { layer, zoom:e.coords.z, show:false, failed:false };
    entry.timer = setTimeout(() => { entry.show = true; detailCheck(); }, 750);
    awaitingDepth.set(t, entry);
  });
  layer.on('tileload tileerror', e => {
    const t = e.tile, entry = awaitingDepth.get(t);
    if (!entry) return;
    if (e.type === 'tileload' && (wide || t.hasDepthData)) clearDetail(t);
    else { clearTimeout(entry.timer); entry.show = entry.failed = true; detailCheck(); }
  });
  layer.on('tileunload', e => clearDetail(e.tile));
  layer.on('remove', () => {
    for (const [t, entry] of awaitingDepth) if (entry.layer === layer) clearDetail(t);
    detailCheck();
  });
}
watchDetails(depthL, false);
map.on('moveend zoomend', detailCheck);

let usgsP = null;
function loadUsgs() {
  if (usgsP) return usgsP;
  usgsP = (async () => {
    try {
      const ix = await fetch('data/usgs.json').then(x => { if (!x.ok) throw new Error(x.status); return x.json(); });
      if (!DL.setUsgs(ix)) return;
    } catch (e) { return; }
    depthSig = null; if (map.hasLayer(depthL)) depthL.redraw(); if (map.hasLayer(relief)) relief.redraw(); hsSig = ''; apply();
  })();
  return usgsP;
}
loadUsgs();
async function loadRock() {
  try {
    const r = await fetch('data/rock.json').then(x => { if (!x.ok) throw new Error(x.status); return x.json(); });
    const b = atob(r.cov.bits), bits = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) bits[i] = b.charCodeAt(i);
    r.has = new Set(); for (const [z, list] of Object.entries(r.t)) for (const [x, y] of list) r.has.add(`${z}/${x}/${y}`);
    r.harbors = Array.isArray(r.harbors) ? r.harbors : [];   // enclosed harbors: no rough-texture shading inside (seawalls, docks and boats fool it)
    r.cov.b = bits; r.box = L.latLngBounds([r.cov.lat0, r.cov.lon0], [r.cov.lat0 + r.cov.ny * r.cov.res, r.cov.lon0 + r.cov.nx * r.cov.res]); ROCK = r;
  } catch (e) { ROCK = null; return; }
  depthSig = null; apply(); legend();   // the texture shading redraws without the state's waters
}
function rockCov(lat, lon) {   // is this spot in the state's map (rock or sand/mud)?
  const c = ROCK && ROCK.cov; if (!c) return false;
  const i = Math.floor((lat - c.lat0) / c.res), j = Math.floor((lon - c.lon0) / c.res);
  if (i < 0 || j < 0 || i >= c.ny || j >= c.nx) return false;
  const k = i * c.nx + j; return ((c.b[k >> 3] >> (7 - (k & 7))) & 1) === 1;
}
const inHarbor = (lat, lon) => !!ROCK && ROCK.harbors.some(h => lat >= h[0] && lat <= h[2] && lon >= h[1] && lon <= h[3]);
const rockUrl = (z, x, y) => new URL(`tiles/rock/${z}/${x}/${y}.png`, location.href).href;
const RockLayer = L.TileLayer.extend({   // only asks for tiles that have rock in them (the list is in rock.json)
  createTile(c, done) {
    if (!ROCK || !ROCK.has.has(`${c.z}/${c.x}/${c.y}`)) { const d = document.createElement('div'); setTimeout(() => done(null, d), 0); return d; }
    return L.TileLayer.prototype.createTile.call(this, c, done);
  },
});
const rockL = new RockLayer('tiles/rock/{z}/{x}/{y}.png', { pane: 'depth', minZoom: 9, maxZoom: 18, maxNativeZoom: 14, keepBuffer: 1 });
const rockOp = () => map.getZoom() >= 14 ? .55 : 1;   // zoomed in close, the orange lets the 1 m relief show through it
map.on('zoomend', () => rockL.setOpacity(rockOp()));
const zoomCls = () => map.getContainer().classList.toggle('lz', map.getZoom() < 9);   // map labels that only fit from zoom 9 in
map.on('zoomend', zoomCls); zoomCls();
function rockAt(ll) {   // true = rock, false = sand or mud, undefined = the tile is still loading (the readout updates itself)
  const p = map.project(ll, 14), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256), k = `14/${tx}/${ty}`;
  if (!ROCK || !ROCK.has.has(k)) return false;
  const a = rockPx.get(k);
  if (!a) { if (!rockPx.has(k)) loadRockPx(k, tx, ty); return undefined; }
  const x = Math.floor(p.x - tx * 256), y = Math.floor(p.y - ty * 256); let hit = false;   // half or more rock within ~10 m
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const xx = x + dx, yy = y + dy; if (xx >= 0 && xx < 256 && yy >= 0 && yy < 256 && a[yy * 256 + xx] >= 100) hit = true; }
  return hit;
}
function loadRockPx(k, tx, ty) {   // read a zoom-14 rock tile's opacity; then the readout and the Bottom type words catch up
  rockPx.set(k, null); const im = new Image();
  im.onload = () => { try { const cv = document.createElement('canvas'); cv.width = cv.height = 256; const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0);
    const d = cx.getImageData(0, 0, 256, 256).data, al = new Uint8Array(65536); for (let i = 0; i < 65536; i++) al[i] = d[i * 4 + 3];
    rockPx.set(k, al); const el = $('#rdBottom'); if (el && el.dataset.lat) botSet(el);
    if (BOT && btOn()) btSoon(); } catch (e) { rockPx.delete(k); } };
  im.onerror = () => rockPx.delete(k); im.src = rockUrl(14, tx, ty);
}
function rockPxAt(ll) {   // the state map's rock opacity (0-255) right here, from the zoom-14 tile; undefined while it loads
  const p = map.project(ll, 14), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256), k = `14/${tx}/${ty}`;
  if (!ROCK || !ROCK.has.has(k)) return 0;
  const a = rockPx.get(k); if (!a) { if (!rockPx.has(k)) loadRockPx(k, tx, ty); return undefined; }
  return a[Math.min(255, Math.floor(p.y - ty * 256)) * 256 + Math.min(255, Math.floor(p.x - tx * 256))];
}
function rockJobs(b, z) {   // the rock tiles over bounds b at zoom z, for saving offline
  if (!ROCK || !S.hard) return [];
  const zz = Math.min(14, z); if (zz < 9) return [];
  const p1 = map.project(b.getNorthWest(), zz).divideBy(256).floor(), p2 = map.project(b.getSouthEast(), zz).divideBy(256).floor(), out = [];
  for (let x = p1.x; x <= p2.x; x++) for (let y = p1.y; y <= p2.y; y++) if (ROCK.has.has(`${zz}/${x}/${y}`)) out.push([rockUrl(zz, x, y), 'rock']);
  return out;
}
// depth in feet at a point (positive down, negative on land); null = no data; undefined = that tile isn't loaded yet
function depthSrcUsgs(ll) {   // was that depth from the app's own (USGS + NOAA) tiles?
  const z0 = Math.max(9, Math.min(16, Math.round(map.getZoom())));
  for (let z = z0; z >= 9; z--) { const p = map.project(ll, z), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256); if (DL.peek(z, tx, ty)) return DL.isUsgs(z, tx, ty); }
  return false;
}
function depthAt(ll) {
  const z0 = Math.max(9, Math.min(16, Math.round(map.getZoom())));
  for (let z = z0; z >= 9; z--) {
    const p = map.project(ll, z), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256), g = DL.peek(z, tx, ty);
    if (g) return DL.sample(g, p.x - tx * 256, p.y - ty * 256);
  }
  return undefined;
}
function fetchDepth(ll, coarse) {   // coarse (v0.18.4): for a catch or the boat, ask only for a wide zoom-9 tile (about 40 nm across), never one that pins the spot
  const z = coarse ? 9 : Math.max(9, Math.min(16, Math.round(map.getZoom()))), p = map.project(ll, z), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256);
  return DL.get(z, tx, ty).then(g => DL.sample(g, p.x - tx * 256, p.y - ty * 256));
}
const ftText = ft => ft == null ? '—' : ft <= 0 ? 'land or dry' : `${Math.round(ft)} ft · ${(ft / 6).toFixed(ft < 60 ? 1 : 0)} fm`;

// ---------- surface current from NOAA/Scripps HF radar (data/currents.json, rebuilt every hour) ----------
// "now" = newest 3 hours; "day" = 25-hour average. Uphill = up the coast toward LA (about 330°T), downhill = toward Mexico.
let C = null;
// All intervals are absolute milliseconds and exclude the right edge.
const Safety = (() => {
  'use strict';
  const H = 3600000, finite = Number.isFinite;
  const interval = (a,b) => finite(a) && finite(b) && a < b;
  const overlap = (a,b,c,d) => interval(a,b) && interval(c,d) && a < d && b > c;
  function windows(sun, departure, back, now) {
    const issues = [], spans = [], clock = finite(now);
    const trip = interval(departure,back);
    if (!clock) issues.push('Current time is unknown. Freshness cannot be checked.');
    if (!trip) issues.push('Return time or departure is unknown. Part of the trip is unchecked.');
    if (!interval(sun?.rise,sun?.set)) issues.push('Daylight hours are unknown.');
    function add(a,b) {
      if (clock) a = Math.max(now,a);
      if (interval(a,b)) spans.push([a,b]);
    }
    // Never narrow the old daylight window. Keep separate intervals separate.
    if (interval(sun?.rise,sun?.set)) add(sun.rise,sun.set);
    if (trip) add(departure-H,back+H);
    else if (interval(departure,sun?.set)) add(departure-H,sun.set);
    const ranges = [];
    for (const [a,b] of spans.sort((p,q)=>p[0]-q[0])) {
      const prior = ranges.at(-1);
      if (!prior || a > prior[1]) ranges.push([a,b]);
      else prior[1] = Math.max(prior[1],b);
    }
    if (!ranges.length) issues.push('No remaining hours could be checked.');
    return {ranges,issues,trip,departure,back,now};
  }
  function segments(s) {
    return Array.isArray(s) ? s.filter(r=>Array.isArray(r) && r.length >= 3 &&
      r.slice(0,3).every(finite) && r[1]>0 && finite(r[0]+r[1])) : [];
  }
  function gaps(f,ranges,bay) {
    const out=[];
    for (const key of bay ? ['wind','gust'] : ['wind','gust','wave','per']) {
      const rows = segments(f?.[key]).filter(r=>r[2]>=0 && (key!=='per'||r[2]>0)).sort((a,b)=>a[0]-b[0]);
      for (const [start,end] of ranges) {
        let t=start;
        for (const [a,len] of rows) {
          if (a>=end || t>=end) break;
          if (a>t) out.push({key,start:t,end:a});
          t=Math.max(t,a+len);
        }
        if (t<end) out.push({key,start:t,end});
      }
    }
    return out;
  }
  const staleFeed=(at,now)=>!finite(now)||!finite(at)||at<=0||at>now||now-at>30*60000;
  // A broad port zone is useful context, not proof of a crossing.
  function routeMatch(alert,legs,plan) {
    if(!interval(alert.onset,alert.ends))return null;
    const hits=[];
    for(const [index,leg] of legs.entries()) {
      if(!leg||!alert.zones?.includes(leg.zone)||!interval(leg.from,leg.to))continue;
      for(const [a,b] of plan.ranges) {
        const from=Math.max(a,leg.from,alert.onset), to=Math.min(b,leg.to,alert.ends);
        const label=typeof leg.name==='string'&&leg.name.trim()?leg.name.trim():'leg '+(index+1);
        if(interval(from,to))hits.push({from,to,label,zone:leg.zone,margin:false});
        else if(overlap(leg.from-H,leg.to+H,Math.max(a,alert.onset),Math.min(b,alert.ends))) {
          const before=alert.ends<=leg.from;
          const gap=before?leg.from-alert.ends:alert.onset-leg.to;
          hits.push({from:Math.max(a,leg.from-H,alert.onset),to:Math.min(b,leg.to+H,alert.ends),
            label,zone:leg.zone,margin:true,before,gap});
        }
      }
    }
    hits.sort((x,y)=>Number(x.margin)-Number(y.margin)||x.from-y.from);
    return hits.length?{...hits[0],hits}:null;
  }
  function relevance(alert,scope,plan,endUnconfirmed=false) {
    // An unchecked end cannot exclude a zone, even if it precedes the departure margin.
    // Only ignore the end for matching. Keep the original time for display.
    if(endUnconfirmed)alert={...alert,ends:null};
    const {ranges,trip,now}=plan, {zones,legs,unknown}=scope;
    const valid=interval(alert.onset,alert.ends);
    const touches=valid&&ranges.some(([a,b])=>overlap(a,b,alert.onset,alert.ends));
    if(finite(now)&&finite(alert.ends)&&alert.ends<=now)return '';
    if(valid&&!touches&&trip&&ranges.length)return '';
    if(!Array.isArray(alert.zones)||!alert.zones.length)return 'zone unknown';
    if(trip && routeMatch(alert,legs,plan))return 'route';
    const direct=alert.zones.some(z=>scope.direct?.has(z));
    const relevant=legs.filter(l=>l&&alert.zones.includes(l.zone));
    if(!direct && relevant.some(l=>!interval(l.from,l.to)))return 'route timing unknown';
    if(alert.zones.some(z=>zones.has(z))) {
      if(!direct&&scope.routeMissing)return 'Route could not be checked';
      if(!valid)return 'time uncertain';
      return touches?'match':'trip hours uncertain';
    }
    if(relevant.length&&(!trip||!valid))return 'route timing unknown';
    if(scope.routeMissing && unknown)return 'Route could not be checked';
    return unknown?'zone coverage unknown':'';
  }
  function tripTiming(alert,plan) {
    const {departure,back,trip}=plan;
    const {onset,ends}=alert;
    if(!trip||!interval(onset,ends))return '';
    if(overlap(onset,ends,departure,back))return 'During your trip';
    const early=ends<=departure, gap=early?departure-ends:onset-back;
    if(gap>=H)return 'Outside your trip hours · '+(early?'Ends ':'Starts ')+Math.floor(gap/60000)+' min '+(early?'before departure':'after return');
    const amount=gap===0?'':(gap<60000?'<1':String(Math.floor(gap/60000)))+' min ';
    return 'Within your safety margin · '+(early?
      (amount?'Ends '+amount+'before departure':'Ends at departure'):
      (amount?'Starts '+amount+'after return':'Starts at return'));
  }
  const active=(a,now)=>!finite(a.ends)||a.ends>now;
  const outdated=(a,now)=>!!a.cached||(finite(a.expires)&&a.expires<=now);
  const possible=a=>a.limitedArea||!interval(a.onset,a.ends)||!a.zones?.length||/^(possible|unknown)$/i.test(a.certainty||'');
  // Reconcile the supplied active snapshot as a set. Never link by event name.
  function reconcile(features,prior,now,knownZone,options={}) {
    // A delta alone cannot establish that unrelated events have ended.
    // A complete active list may remove omissions, even if the list is empty.
    const partial=options.complete===false || (options.complete!==true && Array.isArray(features) &&
      features.length>0 && features.every(f=>['Update','Cancel'].includes(f?.properties?.messageType)));
    const remembered=(Array.isArray(options.history)?options.history:[]).filter(h=>h &&
      typeof h.id==='string' && h.id && finite(h.sent) && finite(h.until) && h.until>now &&
      typeof h.zone==='string' && knownZone(h.zone) && typeof h.sender==='string');
    const revisions=new Map();
    const key=(id,sent,sender,z)=>JSON.stringify([id,sent,sender||'',z]);
    for(const h of remembered)revisions.set(key(h.id,h.sent,h.sender,h.zone),h);
    const rows=[],links=[],notices=[];
    let damaged=false;
    const date=s=>typeof s==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:\d\d)$/i.test(s)&&finite(Date.parse(s))?Date.parse(s):null;
    if(!Array.isArray(features))throw Error('Missing alert list');
    for(const feature of features) {
      const a=feature?.properties;
      if(!a||typeof a.event!=='string'||!a.event.trim()){damaged=true;continue;}
      if (a.status && a.status!=='Actual') { damaged=true; continue; }
      const id=String(a.id||feature.id||'');
      const codes=a.geocode?.UGC;
      const zones=Array.isArray(codes)?codes.filter(z=>typeof z==='string'&&knownZone(z)):[];
      const issued=date(a.sent), onset=date(a.onset), expires=date(a.expires);
      const end=date(a.ends), ends=finite(end)&&(!finite(onset)||end>onset)?end:null;
      const cancel=a.messageType==='Cancel'||a.urgency==='Past';
      const detail=/\*\s*WHAT\.\.\.([\s\S]*?)(?=\n\s*\n|\*\s*WHERE|$)/.exec(String(a.description||''));
      const limitedArea = !!feature.geometry || /special marine warning/i.test(a.event);
      // Source severity is separate from the event name and the display rank.
      const severity = ['Extreme','Severe','Moderate','Minor','Unknown'].includes(a.severity) ? a.severity : null;
      const row={id,event:a.event,severity,limitedArea,zones,onset,ends,expires,issued,sender:a.sender||'',
        certainty:String(a.certainty||''),what:String(detail?.[1]||a.headline||'').replace(/\s+/g,' ').trim(),
        rank:/Warning/i.test(a.event)?3:/Advisory|Watch/i.test(a.event)?2:1};
      const malformed=!zones.length||(a.onset!=null&&!finite(onset))||(a.ends!=null&&!finite(ends))||(a.expires!=null&&!finite(expires));
      if(!cancel) {
        if(malformed)damaged=true;
        rows.push(row);
      }
      if(cancel||a.messageType==='Update') {
        const refs=Array.isArray(a.references)?a.references:[];
        if(!id||!finite(issued)||issued>now||!zones.length||!refs.length||(!cancel&&malformed)){damaged=true;continue;}
        for(const ref of refs) {
          const target=ref?.identifier||ref?.id;
          const sent=date(ref?.sent);
          if(typeof target!=='string'||!target||target===id||!finite(sent)||sent>=issued){damaged=true;continue;}
          links.push({target,sent,sender:ref.sender||'',row,cancel});
        }
      }
    }
    const before=prior;
    const conflicting=new Set();
    for(const row of rows){
      if(!row.id)continue;
      if(rows.some(other=>other!==row && other.id===row.id &&
           JSON.stringify(row)!==JSON.stringify(other))){
        conflicting.add(row.id);
        damaged=true;
      }
    }
    const superseded=new Set(), removedZones=new Map();
    for(const link of links) {
      if(conflicting.has(link.target)||conflicting.has(link.row.id))continue;
      const candidates=[...rows,...before].filter(a=>a.id===link.target);
      // Keep only explicit references. Match area, sender, ID and issue time.
      if(link.sender && link.row.sender!==link.sender){damaged=true;continue;}
      if(!candidates.length && link.sender) {
        for(const zone of link.row.zones) {
          const h={id:link.target,sent:link.sent,sender:link.sender,zone,until:now+7*24*H};
          revisions.set(key(h.id,h.sent,h.sender,zone),h);
        }
      }
      for(const old of candidates) {
        const affected=old.zones.filter(z=>link.row.zones.includes(z));
        if(old.issued!==link.sent||(old.sender&&(old.sender!==link.sender||old.sender!==link.row.sender))||
           !affected.length) {damaged=true;continue;}
        if(!removedZones.has(old))removedZones.set(old,new Set());
        const removed=removedZones.get(old);
        for(const z of affected){
          removed.add(z);
          const h={id:old.id,sent:old.issued,sender:old.sender||'',zone:z,until:now+7*24*H};
          revisions.set(key(h.id,h.sent,h.sender,z),h);
        }
        if(old.zones.every(z=>removed.has(z)))superseded.add(old);
        if(link.cancel&&!notices.some(x=>x.id===old.id&&x.update===link.row.id))
          notices.push({id:old.id,update:link.row.id,event:old.event,onset:old.onset,at:link.row.issued,zones:affected});
      }
    }
    let replayed=false;
    for(const a of rows) {
      if(!a.id||!finite(a.issued)||superseded.has(a))continue;
      for(const z of a.zones){
        if(!revisions.has(key(a.id,a.issued,a.sender,z)))continue;
        if(!removedZones.has(a))removedZones.set(a,new Set());
        removedZones.get(a).add(z);
        replayed=true;
      }
      if(a.zones.length&&a.zones.every(z=>removedZones.get(a)?.has(z)))superseded.add(a);
    }
    const remaining=a=>removedZones.has(a)?{...a,zones:a.zones.filter(z=>!removedZones.get(a).has(z))}:a;
    const checkedAt=finite(options.started)&&options.started<=now ? options.started : now;
    const incoming=rows.filter(a=>!superseded.has(a)&&active(a,checkedAt)).map(remaining);
    // An update or cancellation for just one zone cannot clear the other zones.
    // A damaged row with the same ID cannot displace a stronger saved warning.
    for(const row of before){
      // An omission in a snapshot begun before the scheduled end cannot
      // establish post-end conditions. Honor a referenced replacement or cancellation.
      const crossedEnd=finite(row.ends)&&checkedAt<row.ends&&row.ends<=now;
      if(superseded.has(row)||(!damaged&&!partial&&!replayed&&!crossedEnd&&!removedZones.has(row)))continue;
      const old=remaining(row);
      const duplicate=incoming.some(a=>a.id&&a.id===old.id&&a.issued===old.issued&&a.rank>=old.rank&&(a.severity??null)===(old.severity??null)&&
        a.onset===old.onset&&a.ends===old.ends&&old.zones.every(z=>a.zones.includes(z)));
      if(!duplicate)incoming.push({...old,cached:true});
    }
    const history=Array.from(revisions.values()).slice(-512);
    return {list:incoming,notices,damaged,partial:partial||replayed,history};
  }
  // Both vector components must use identical support. 0.3 is inclusive.
  function direct(g,x,y,cell) {
    const i=Math.floor(x),j=Math.floor(y),fx=x-i,fy=y-j;
    let u=0,v=0,weight=0,wind=0;
    for(const [a,b,w] of [[i,j,(1-fx)*(1-fy)],[i+1,j,fx*(1-fy)],[i,j+1,(1-fx)*fy],[i+1,j+1,fx*fy]]) {
      if(a<0||b<0||a>=g.nx||b>=g.ny||!(w>0))continue;
      const c=cell(b*g.nx+a);
      if(!c||!finite(c[0])||!finite(c[1]))continue;
      u+=w*c[0];v+=w*c[1];weight+=w;if(c[2])wind+=w;
    }
    return weight>=.30 ? {u:u/weight/100,v:v/weight/100,support:weight,near:false,km:0,
      variant:wind===0?'plain':wind===weight?'wind':'mixed'} : null;
  }
  function distance(lat,lon,a,b) {
    const rad=Math.PI/180;
    return 12742*Math.asin(Math.min(1,Math.sqrt(Math.sin((a-lat)*rad/2)**2+
      Math.cos(lat*rad)*Math.cos(a*rad)*Math.sin((b-lon)*rad/2)**2)));
  }
  // Reject a fallback if the straight segment hits a shoreline, including islands.
  function crosses(lat,lon,a,b,rings) {
    for (const r of rings) {
      if(!r?.length)continue;
      for(let i=0,j=r.length-1;i<r.length;j=i++){
        const [x,y]=r[i],[z,w]=r[j];
        if(Math.min(x,z)>Math.max(lon,b)||Math.max(x,z)<Math.min(lon,b)||
           Math.min(y,w)>Math.max(lat,a)||Math.max(y,w)<Math.min(lat,a))continue;
        const side=(x,y,z,w,p,q)=>(z-x)*(q-y)-(w-y)*(p-x);
        if(side(x,y,z,w,lon,lat)*side(x,y,z,w,b,a)<=0 &&
           side(lon,lat,b,a,x,y)*side(lon,lat,b,a,z,w)<=0)return true;
      }
    }
    return false;
  }
  function nearby(g,lat,lon,cell,connected,limit=4) {
    const x=(lon-g.lon0)/g.dlon,y=(lat-g.lat0)/g.dlat;
    const dx=limit/(110*Math.max(.01, Math.cos(lat*Math.PI/180))*g.dlon),dy=limit/(110*g.dlat);
    let best=null;
    for(let j=Math.max(0,Math.ceil(y-dy));j<=Math.min(g.ny-1,Math.floor(y+dy));j++)
      for(let i=Math.max(0,Math.ceil(x-dx));i<=Math.min(g.nx-1,Math.floor(x+dx));i++){
        const a=g.lat0+j*g.dlat,b=g.lon0+i*g.dlon, km=distance(lat,lon,a,b);
        if(km>limit || (best&&best.km<=km))continue;
        const c=cell(j*g.nx+i);
        if(!c||!finite(c[0])||!finite(c[1])||!connected(lat,lon,a,b))continue;
        best={u:c[0]/100,v:c[1]/100,km,near:true,support:null,variant:c[2]?'wind':'plain'};
      }
    return best;
  }
  function score(fc,s) {
    if(!s||s.near!==false||!finite(s.u)||!finite(s.v)||s.baja||!s.zone||!s.g||!['plain','wind'].includes(s.variant)||
        !finite(s.lead)||!finite(s.origin)||s.end!==s.origin||s.lead<0||Math.hypot(s.u,s.v)*1.94384<.1)return null;
    const row=fc?.score?.[s.zone]?.[s.lead];
    if (!row || row.method!=='direct' || row.grid!==s.g || row.variant!==s.variant || row.lead!==s.lead ||
        row.observingEnd!==s.end || !finite(row.dir)||row.dir<0||row.dir>100||!Number.isInteger(row.n)||row.n<1)return null;
    return Math.round(row.dir);
  }
  return {overlap,windows,gaps,segments,staleFeed,relevance,routeMatch,tripTiming,possible,active,outdated,reconcile,direct,nearby,crosses,score};
})();

function setCurrents(c) {
  if (!c || !Array.isArray(c.grids)) throw new Error('Missing current grids');
  const all = [];
  for (const g of c.grids) {
    if (!g || !gridGeometry(g)) continue;
    const model = g.model === true && !RADAR_NAMES.includes(g.name);
    if (!model && (!RADAR_NAMES.includes(g.name) || g.model || g.depthFt)) continue;
    if (!model && c.grids.filter(x => x?.name === g.name).length !== 1) continue;
    const pair = (u, v, count) => {
      try {
        if (!u.startsWith('i8:') || !v.startsWith('i8:')) return null;
        const U = unpack(u), V = unpack(v), n = g.nx * g.ny;
        if (U.length !== n || V.length !== n) return null;
        let cells = 0;
        for (let i = 0; i < n; i++) {
          if ((U[i] === -128) !== (V[i] === -128)) return null;
          if (U[i] !== -128) cells++;
        }
        return cells && (count === undefined || count === cells) ? [U, V] : null;
      } catch { return null; }
    };
    const live = pair(g.nu, g.nv, g.cellsNow), day = pair(g.du, g.dv, g.cellsDay);
    if (model && !live && !day) continue;
    const blank = () => new Int8Array(g.nx * g.ny).fill(-128);
    const [NU, NV] = live || [blank(), blank()], [DU, DV] = day || [blank(), blank()];
    all.push({ ...g, NU, NV, DU, DV, hasNow: !!live, hasDay: !!day,
      end: radarTime(g.nowEnd), dayMs: radarTime(g.dayEnd) });
  }
  C = { ...c, G: all.filter(g => !g.depthFt), D: all.filter(g => g.depthFt).sort((a, b) => a.depthFt - b.depthFt) };
  homeHook('draw');
}
// the depth the arrows show: 0 (the surface) unless a depth is picked and the model has it this run
const curDepthOn = () => S.curDepth > 0 && C && C.D && C.D.some(g => g.depthFt === S.curDepth) ? S.curDepth : 0;
// the model's current at a depth here, or null (no model data, or the bottom is shallower than that)
function curAtDepth(lat, lon, ft, which = 'now') {
  const g = C && C.D && C.D.find(d => d.depthFt === ft); if (!g) return null;
  const dm = depth ? depth(lat, lon) : null; if (dm != null && dm * 3.28084 < ft * 1.1) return null;
  const s = gridSample(g, which, lat, lon); return s ? { ...s, model: true, lat, lon } : null;
}
const deepNote = () => { const g = curModel(), q = (g && g.qc) || {}, a = q.nAll >= 30 ? q.agreeAll : null, o = q.nNow >= 30 ? q.agreeNow : null;
  return 'Below the surface nothing measures the current day to day, so these are NOAA’s ocean model (WCOFS), not measurements.'
    + (a != null ? ` At the surface, where the radar can check it, the same model got uphill vs downhill right ${o != null ? `${Math.round(o * 100)}% of the time out past the islands and ` : ''}${Math.round(a * 100)}% across all the radar’s water today.` : ''); };
// Grid times describe the observation window, never the build time or a guaranteed last sample at one cell.
const CUR_OLD_H = 6, RADAR_NAMES = ['2 km', '6 km'];
const radarStamp = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', timeZone: TZ, timeZoneName: 'short' });
function radarTime(value) {
  if (typeof value !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:00(?::00(?:\.000)?)?Z$/.test(value)) return NaN;
  const ms = Date.parse(value);
  return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 16) === value.slice(0, 16) ? ms : NaN;
}
const gridGeometry = g => Number.isSafeInteger(g.nx) && g.nx > 0 && Number.isSafeInteger(g.ny) && g.ny > 0 &&
  g.nx * g.ny <= 1e6 && [g.lat0, g.lon0, g.dlat, g.dlon].every(Number.isFinite) &&
  g.dlat > 0 && g.dlon > 0 && Math.abs(g.lat0) <= 90 && Math.abs(g.lon0) <= 180;
function gridIssue(g, which = 'now', now = Date.now()) {
  if (!g) return 'missing';
  if (g.model) return '';
  if (!Number.isFinite(now)) return 'clock unverified';
  const forecast = which === 'forecast', day = which === 'day', file = forecast ? FC : C;
  const t = forecast ? g.t0h * 36e5 : day ? g.dayMs : g.end;
  if (!Number.isFinite(t) || t <= 0 || t > now) return 'time unverified';
  if (!forecast && !(day ? g.hasDay : g.hasNow)) return 'no usable vectors';
  if (which === 'now' && ((g.nowHours !== undefined && ![1, 2, 3].includes(g.nowHours)) ||
      (g.nowStart !== undefined && t - radarTime(g.nowStart) !== (g.nowHours - 1) * 36e5))) return 'window unverified';
  if ([file.held, file.reused, g.held, g.reused].some(v => v !== undefined && typeof v !== 'boolean')) return 'status unverified';
  const keptNewer = !forecast && g.keptNewer === true && radarTime(g.freshEnd) < t;
  const held = file.held || file.reused || g.held || (g.reused && !keptNewer);
  if (now - t > CUR_OLD_H * 36e5) return held ? 'stale, reused' : 'stale';
  if (held) return file.held || g.held ? 'held' : 'reused';
  if (forecast) {
    const observed=C?.G.find(r=>!r.model && r.name===g.name);
    if (!observed || gridIssue(observed,'now',now)) return 'radar unavailable';
    if (observed.end!==t) return 'radar time mismatch';
  }
  return '';
}
const curGrid = c => c && !c.baja ? C?.G.find(g => !!g.model === !!c.model && g.name === c.g) : null;
function radarSignature() {
  return [gridSummary(), gridSummary('day'), gridSummary('forecast')].join('|');
}
function radarGap(lat, lon) {
  for (const g of C?.G || []) {
    if (g.model || !gridIssue(g) || !gridSample(g, 'now', lat, lon)) continue;
    const issue = gridIssue(g);
    return issue.startsWith('stale') ? Math.max(7,Math.round((Date.now()-g.end)/36e5))+' h old' : issue === 'reused' ? 'Reused grid' : 'Unverified';
  }
  return 'No reading';
}
const curEndMs = c => c && !c.model ? curGrid(c)?.end ?? NaN : NaN;
const curAgeH = c => { const t = curEndMs(c); return Number.isFinite(t) ? (Date.now() - t) / 36e5 : null; };
function gridSummary(which = 'now', now = Date.now()) {
  const forecast = which === 'forecast', file = forecast ? FC : C;
  return RADAR_NAMES.map(name => {
    const g = file?.G.find(x => x.name === name), issue = gridIssue(g, which, now);
    const t = g && (forecast ? g.t0h * 36e5 : which === 'day' ? g.dayMs : g.end);
    const time = t > 0 && t <= now ? radarStamp.format(t) : '';
    return [name, issue || (g.reused ? 'kept newer' : ''), time].filter(Boolean).join(' ');
  }).join(' · ');
}
function observationLabel(c, which = 'now') {
  if (!c) return 'No current radar reading here';
  if (c.baja || c.model) return c.baja ? 'Navy drift model' : 'NOAA ocean model';
  const g = curGrid(c), day = which === 'day', issue = gridIssue(g, which);
  if (issue) return `${c.g} radar · ${issue}`;
  const hours = !day && g.nowHours ? `${g.nowHours} h ` : '';
  return `${c.g} radar · ${sampleLabel(c)} · ${hours}grid through ${radarStamp.format(day ? g.dayMs : g.end)}${g.reused ? ' · kept newer' : ''}`;
}
function vectorAt(g,which,k) {
  const u=(which==='now'?g.NU:g.DU)[k], v=(which==='now'?g.NV:g.DV)[k];
  return u===-128 || v===-128 ? null : [u,v];
}
function gridIndex(point,start,step) {
  const index=(point-start)/step, nearest=Math.round(index);
  // Only exact grid coordinates qualify. Never round a weak flow to zero.
  return start+nearest*step===point ? nearest : index;
}
function gridSample(g, which, lat, lon) {
  let allZero=true;
  const s=Safety.direct(g,gridIndex(lon,g.lon0,g.dlon),gridIndex(lat,g.lat0,g.dlat),k=>{
    const cell=vectorAt(g,which,k);
    if(cell && (cell[0]!==0 || cell[1]!==0))allZero=false;
    return cell;
  });
  return s ? {...s,g:g.name,allZero} : null;
}
function waterPath(lat,lon,a,b) {
  return !!D?.land?.length && !onLand(lat,lon) && !onLand(a,b) &&
    !Safety.crosses(lat,lon,a,b,[D.land,...(D.rings||[])]);
}
function curAt(lat, lon, which='now', reach=2) {
  const c=curAtC(lat,lon,which,reach) || bcAt(lat,lon);
  return c ? {...c,lat,lon}:null;
}
function curAtC(lat,lon,which='now',reach=2) {
  if(!C)return null;
  const now=Date.now(), available=C.G.filter(g=>!gridIssue(g,which,now) && (!g.model||lon<=(g.west??-118.3)));
  const grids=available.filter(g=>!g.model).sort((a,b)=>RADAR_NAMES.indexOf(a.name)-RADAR_NAMES.indexOf(b.name));
  for(const g of grids) {
    const c=gridSample(g,which,lat,lon);
    if(c)return c;
  }
  let best=null;
  if(reach>0) for(const g of grids) {
    const c=Safety.nearby(g,lat,lon,k=>vectorAt(g,which,k),waterPath);
    if(c && (!best||c.km<best.km))best={...c,g:g.name};
  }
  if(best)return best;
  for(const g of available.filter(g=>g.model)){
    const c=gridSample(g,which,lat,lon);
    if(c)return {...c,model:true};
  }
  return null;
}
const COMPASS = ['N', 'NNE', 'NE', 'ENE', 'E', 'ESE', 'SE', 'SSE', 'S', 'SSW', 'SW', 'WSW', 'W', 'WNW', 'NW', 'NNW'];
// v0.36 (Kyle, Dec 13, 11:57 AM): uphill and downhill follow the mainland coast directly inshore of each point, toward Point Conception
// being up: a bearing per 0.05-degree cell (pipeline/coastdir.py; published in currents.json as "coast", and this copy of the same grid
// for when that hasn't loaded). Past the line's ends (west of Point Conception, south of 30.3 N): none, and the compass way only.
const COAST0 = {"step":0.05,"lat0":30.3,"lon0":-120.6,"ny":85,"nx":97,"b":"////rq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urqCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgqqqqqqqqqqqqqqqqqqqqkJCQkJCQkIuLi6GipP///66urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urqCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKqqqqqqqqqqqqqqqqqqqqqQkJCQi4uZn6H///+urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urqCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKqqqqqqqqqqqqqqqqqqqqqqoZuSkJme////rq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6goKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKqqqqqqqqqqqqqqqqqqqqqnko6UlP///66urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6goKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCysrKysrKysrKysrKyAQGSjpT///+urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6goKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKAAAAAAAAAAAAADAwMFBQWQ////rq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6uoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoJ2dBQUFBQUFBQQEAQEBsf///6aurq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6uoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgnZ2drKyurgKysrGxsbH///+mpqamrq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6cnKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCdnZ2drKysrq+wsbGx////n5+fpqampq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6cnJygoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCgoJ2dnZ2dqKioqLCwsP///5+fn5+fpqampqaurq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urpycnJygoKCgoKCgoKCgoKCgoKCgoKCgoKCgoKCenZ2dnKGjpaenp6f///+fn5+fn5+fn6ampqampq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urpycnJycoKCgoKCgoKCgoKCgoKCgoKCgoKCgoJ6enZuboaOlpaWn////n5+fn5+fn5+fn6ampqampqaurq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6unJycnJycnKCgoKCgoKCgoKCgoKCgoKCgoKCfnJ6cm5uhoaWlpf///5+fn5+fn5+fn5+fn6ampqampqamrq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6unJycnJycnKCgoKCgoKCgoKCgoKCgoKCgn5yanJybm6Gho6X///+fn5+fn5+fn5+fn5+fn5+mpqampqampq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6unJycnJycnKOjo6urq6urq6urq6urq6ugnZucm5uboaGh////n5+fn5+fn5+fn5+fn5+fn5+mpqampqampqaurq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6cnJycnJyco6Ojo6OjsrKysrKysrKzs7OdnJybm5uhof///6Ghn5+fn5+fn5+fn5+fn5+fn5+fpqampqampqampq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urq6cnJycnJyco6Ojo6OjogICAgICAQEBAQEBmpubm6H///+poaGhoZ+fn5+fn5+fn5+fn5+fn5+fpqampqampqampqaurq6urq6urq6urq6urq6urq6urq6urq6urq6urq6urpycnJycnJylo6Ojo6OioqSpra+vr6+vr6+vr5ub////nampqaGhoaGfn5+fn5+fn5+fn5+fn5+fn6ampqampqampqamrq6urq6urq6urq6urq6urq6urq6urq6urq6urq6uqJycnJycnJylo6Ojo6KipKWnrK+vr6+vr6+vr////52dnampqamhoaGhn5+fn5+fn5+fn5+fn5+fn6ampqampqampqampq6urq6urq6urq6urq6urq6urq6urq6urq6urq6uppycnJycnKWlpaOjo6Kio6Onp6yvr6+vr6////+dnZ2dqampqampoaGhoZ+fn5+fn5+fn5+fn5+fn6ampqampqampqampqaurq6urq6urq6urq6urq6urq6urq6urq6urq6onJycnJycpaWlpaOjoqKio6Onp6esr6+v////nZ2dnZ2cnKmpqampoaGhoZ+fn5+fn5+fn5+fn5+fn5+mpqampqampqampqampq6urq6urq6urq6urq6urq6urq6urq6urq6mnJycnJyjpaWmpaOioqKio6Onp6esrP///52dnZ2dnZ2cnKmpqampqaGhoaGfn5+fn5+fn5+fn5+fn5+mpqampqampqampqampisrrq6urq6urq6urq6urq6urq6urq6urqimnJycnJ+jpKampaOioqKio6Onp6f///+dnZ2dnZ2dnZycnJypqampqamhoaGhn5+fn5+fn5+fn5+fn5+fpqampqampqampqampqYrKysrrq6urq6urq6urq6urq6urq6uqKaenJyenp+jo6ampqKioqKio6On////lJ2dnZ2dnZ2dnJycnJypqampqampoaGhoZ+fn5+fn5+fn5+fn5+fpqampqampqampqampqamKysrKysrrq6urq6urq6urq6urq6upqOfnJ6en5+jpqampqKioqKio////5SdnZ2dnZ2dnZ2dnJycnJycqampqampqaGhoaGfn5+fn5+fn5+fn5+fpqampqampqampqampqamKysrKysrKysrrq6urq6urq6urq6qo5+dnp6fn5+jpqamoqKioqL///+UlJ2dnZ2dnZ2dnZ2cnJycnJycqampqampqaGhoaGfn5+fn5+fn5+fn5+fn6ampqampqampqampqampisrKysrKysrKysrr6+vr6+vsrKysp2enp6fn5+jpqamoqKi////lJSUnZ2dnZ2dnZ2dnZycnJycnJycnKmpqampqamhoaGhn5+fn5+fn5+fn5+fn6ampqampqampqampqampisrKysrKysrKysrK7Gxr7KysrKyERGenp+fn5+jpqamov///5SUlJ2dnZ2dnZ2dnZ2dnJycnJycnJycnKmpqampqampoaGhoZ+fn5+fn5+fn5+fn5+mpqampqampqampqampqIrKysrKysrKysrowEADhEREQ4ODg4ODrCfn5+jpqb///+UlJSUnZ2dnZ2dnZ2dnZ2dnJycnJycnJycnJypqampqampqaGhoaGfn5+fn5+fn5+fn5+mpqampqampqampqampp6eKysrKysrKysXEBEODg4OsLCwsLCwsLCwsLCw////lJSUlJSdnZ2dnZ2dnZ2dnZ2cnJycnJycnJycnJypqampqampqamhoaGfn5+fn5+fn5+fn5+mpqampqampqampqamnp6enSsrKysrFwICsLCwsLCwsLCwsLCwsLCwsP///5SUlJSUnZ2dnZ2dnZ2dnZ2dnZycnJycnJycnJycnJycqampqampqamhoaGhn5+fn5+fn5+fn5+fpqampqampqampqainp6dnp6enpugpKqqqqqqqqqqqqqqqqqqqqr///+UlJSUlJSdnZ2dnZ2dnZ2dnZ2dnaWcnJycnJycnJycnJycqampqampqampoaGhoZ+fn5+fn5+fn5+fpqampqampqampqaenp2dnp6bnKOkpKSqqqqqqqqqqqqqqqqq////lJSUlJSUlJ2dnZ2dnZ2dnZ2dnZ2dpaWlnJycnJycnJycnJycnKmpqampqampqaGhoaGfn5+fn5+fn5+fnaampqampqampqKenZudnZueo6OkpKSkqqqqqqqqqqqqqv///5SUlJSUlJSUnZ2dnZ2dnZ2dnZ2dnZ2lpaWlpZycnJycnJycnJycnKmpqampqampqamhoaGhn5+fn5+fn5+dnaampqampqampp6enJycm56jo6SkpKSkqqqqqqqqqqr///+UlJSUlJSUlJ2dnZ2dnZ2dnZ2dnZ2dnaWlpaWlpZycnJycnJycnJycnJypqampqampqamhoaGhn5+fn5+fn5+dnZ2pqampqamqnp2cnJyco6Ojo6SkpKSkpKqqqqqq////lJSUlJSUlJSUnZ2dnZ2dnZ2dnZ2dnZ2dnaWlpaWlpaWcnJycnJycnJycnJysqampqampqampoaGhoZ+fn5+fn52dnaurrbCwsKurnZycnJyjo6OjpKSkpKSkpKSqqv///5SUlJSUlJSUlJSdnZ2dnZ2dnZ2dnZ2dnZ2dpaWlpaWlpaWlnJycnJycnJycnJycrKmpqampqampqaGhoaGfn5+fn52dnaurra+vr6+vnJycnKOjo6OkpKSkpKSkpKT///+UlJSUlJSUlJSUnZ2dnZ2dnZ2dnZ2dnZ2dnZ2lpaWlpaWlpaWlpZycnJycnJycnJycrKysqampqampqamhoaGhn5+fnZ2coqapqamvr6+vnJyco6Ojo6OkpKSkpKSk////lJSUlJSUlJSUlJSdnZ2dnZ2dnZ2dnZ2dnZ2dnaWlpaWlpaWlpaWlpaWcnJycnJycnJycrKysrKmpqampqamnoaGhoZ+dnJ2hoaSkpKmpr6+cnJyjo6Ojo6SkpKSkJ////5SUlJSUlJSUlJSUlJ2dnZ2dnZ2dnZ2dnZ2dnZ2dnaWlpaWlpaWlpaWlpaWcnJycnJycnJycnKysrKysqampqampp6ahoaCcnZ6hoaGkpKSkqamcnKOjo6Ojo4cnJyf///+UlJSUlJSUlJSUlJSdnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dpaWlpaWlpaWlpaWlpaWlnJycnJycnJycnK6urKysrKmpqampqaenpJydnaGhoaGkpKSkpKSco6OjNzeHJycn////lJSUlJSUlJSUlJSUlJ2dnZ2dnZ2dnZ2dnZ2dnZ2dnZ2lpaWlpaWlpaWlpaWlpaWlpZycnJycnJycnK6urq6srKyqqampqamnnJ2dnqGhoaGhpKSkpKQ3Nzc3hycnJ////5SUlJSUlJSUlJSUlJSUnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnYOlpaWlpaWlpaWlpaWlpaWlpaWcnJycnJycnK6urq6urqysq6qqqamdnZ2doaGhoaGhoTc3Nzc3N4cnJyf///+FlJSUlJSUlJSUlJSUlJSdnZ2dnZ2dnZ2dnZ2dnZ2dnZ2Dg6WlpaWlpaWlpaWlpaWlpaWlpaWlnJycnJycnJyvr6+vr66urquqqamdnZ2hoaGhoTc3Nzc3NzeHJycn////hZSUlJSUlJSUlJSUlJSUnZ2dnZ2dnZ2dnZ2dnZ2dnZ2dnYODs6WlpaWlpaWlpaWlpaWlpaWlpaWlnJycnJycnLGxsbGxsbGxsbGxqp2dnZ6hoT43Nzc3Nzc3hycnJ////4WFlJSUlJSUlJSUlJSUlJSdnZ2dnZ2dnZ2dnZ2dnZ2dnZ2Dg4ODs7Ozs7OlpaWlpaWlpaWlpaWlpaWlpZycnJycra2srKysrKysrKysrJ2dnT4+Pjc3Nzc3N4cnJyf///+FhZSUlJSUlJSUlJSUlJSUlJ2dnZ2dnZ2dnZ2dnZ2dnZ2dg4ODg4Ozs7Ozs7Ozs7Ozs6WlpaWlpaWlpaWlpaWcnJ5HTEysrKysrKysrKysrD4+Pj4+Nzc3NzeHJycn////hYWYlJSUlJSUlJSUlJSUlJSdnZ2dnZ2dnZ2dnZ2dnZ2dnZ2Dg4ODmpqzs7Ozs7Ozs7Ozs7Ozs7Ompqampqampqafnp5HR0ysrKysrKysrEU+Pj4+Pjc3Nzc3hycnJ////4WFhZiUlJSUlJSUlJSUlJSUlJ2dnZ2dnZ2dnZ2dnZ2dnZ2dg4ODg4OEhICzs7Ozs7Ozs7Ozs7Ozs7Ozs7Orq6urq5+enUdHR0dMrKysrKxFRUU+Pj4+Nzc3N4cnJyf///+FhYWYmJSUlJSUlJSUlJSUlJSPnZ2dnZ2dnZ2dnZ2dnZ2dnZ2Dg6CckYSAgJqzs7Ozs7Ozs7Ozs7Ozs7Ozs7Ozsq6urp6enkdHR0dHTKxFRUVFRT4+Pj43NzeHJycn////hYWFoJiUlJSUlJSUlJSUlJSUlI+dnZ2dnZ2dnZ2dnZ2dnZ2dg4OioJiko4CampycAAAAAAAAAAAAAAAAAAAAAAAAAQEBAZ6dR0dHR0dHp0VFRUVFRT4+Nzc3hycnJ////4WFhYWgmJSUlJSUlJSUlJSUlJSPnZ2dnZ2dnZ2dnZ2dnZ2dnYOoqaqaoaGampqanJyiogAAAAAAAAAAAAAAAAEBAQEBAQEBAQEBR0dHBQWwp0VFRUVFPj43N4cnJyT///+FhYWFoKCYlJSUlJSUlJSUlJSUlI+dnZ2dnZ2dnZ2dnZ2dnZ2pqaiflZmampqampqcnKKioqOpqamqq62tra2wsLOzs7Ozs7Ozs7OzswUFBQUFsKdFRUU+PjeHJyQk////hYWFhYugmJiUlJSUlJSUlJSUlJSPj52dnZ2dnZ2dnZ2dnZ2dpaelpJ+Dg5qampqampycoqKioqOjqamqqqurrKyurq6urrOzs7Ozs7MFBQUFBQUFsLCnRUU3hyciff///4WFhYWLoKCYmJSUlJSUlJSUlJSUkY+PnZ2dnZ2dnZ2dnZ2dnaSko6ODg4OXmpqampqcnJycoqKio6Ojqampqqqrq6ysrKysrq6urq4FBQUFBQUFBQUFBbCnpYciHX3///+FhYWFi4ugoJiYlJSUlJSUlJSUlJSPj4+dnZ2dnZ2dnZ2dnZ2kpKODg4ODl5eampqampycnJyioqKio6Okp6ioqKqqq6ysrKysrKysBQUFBQUFBQUFBQUFBQ8TZR19////hYWFhYuLoKCgmJSUlJSUlJSUlId+fo+Pop2dnZ2dnZ2dnZ2dnZ2Dg4ODg4OXmpqampqanJycnaCioqKio6OlpqeoqKioqqusrKysrAUFBQUFBQUFBQUODg4REkwBAf///4WFhYWLi4ugoKCYlJSUlJSUoJKHfrCwj4+inZ2dnZ2dnZ2dnZ2dnYODg4ODl5eam5qampqcnJydn6CioqKio6WmpqanqKioqKqrrKyjo6MFBQUFDg4OpqaprKymTU3///+FhYWFi4uLoKCgoJiUlJSUBweklp+lpY+Pj6KinZ2dnZ2dnZ2dnZ2DioqKenqXl5qbmpqampycnJ2eoKGioqKio6Wmpqamp6ioqKikoqOjo6Kjpqamqaenp6eopk1N////hYWFhYuLi4ugoKCYmJSUlAcHeoecn5GPj4+IoqKdnZ2dnZ2dnZ2omJWKinp6l5eXmpuampqanJycnZ6goaGioqKjo6ampqamp6elpaWioqOjo6OjpqamqamqqqqqTf///4WFhYWNi4uLoKCgoJiYlJSUenqHlJSUj4+PiIiiop2dnZ2dnZ2dqKijiqqqrpmXl5iam5uampqcnJydnZ+goaKioqOjo6ampqampaWlpaSio6OjoqOjpKanqamqqpL///+FhYWFhYuLi4ugoKCgmJiUlJSUlJSUlJGPj4+IbBKiop2dnZ2dlZayXZadqoOZl5eXmJqbm5qampucnJ2dnqChoaKioqOjo6ampaWlpaWlpKKio6Ojo6OipKSlkpKS////hYWFhYWLi4uLi6CgoKCYlJSUlJSUlJSRj4+PbGxsEqKinZ2dm5aUlZSTmp2DmZmXl5eYmpybm5qam5ycnZ2dn6ChoqKio6OjprGxq6WlpaWloqKjo6OjoqKjkpKSiP///4WFhYWEjYuLi4ugoKCgoJiUlJSUlJSUlJGPj2xsbBKioqKinZubkZOUk4ODg4OZmZeXl5qanJubmpqbm5ydnZ2foKGioqKjo7GxsbGxsaulpaWkoqGjo6OimJSUkoj///+FhYWFhI2Li4uLi6CgoKCgmJSUlJSUlJSRj4+PbGyIoqKioqKdm5GdnYaDg4ODnJmZl5eYmZycm5qampubnJ2dnZ6goaGioqKxsbGxsbGxsaurpaWioaKimpiYlY6L////hYWFhYSNi4uLi4ugoKCgoJiYlJSUlJSUlJGPj4iIiIiioqKiop2dnZ2Tg4ODg5ycmZeXl5iZnJycmpqam5ucnZ2dnZ+goaKxsbGxsbGxsbGxsbGrqKKhn5uZl5eOi////4WFhYWEjY2Li4uLi6CgoKCgmJiUlJSUlJSRj4+PiIiIiKuroqKiop2dnYaDg4WFnJyZl5eXl5ucnJyampqbm5ydnZ2dnqChs7Ozs7Ozs7Ozs7OzswEQoKCfnJeXl4v///+FhYWFhI2Ni4uLi4ugoKCgoKCYmJSUlJSUkZGPj4iIiIiHq6urq6KinZ2Tg3CFhZucnJiXl5eZm5ycnJqampubm52dnZ2ds7Ozs7Ozs7Ozs7MGBhUVc5SboKCdl5eL////hYWFhYSRjYuLi4uLh6CgoKCgoJiUlJSUlJSRj4+PiIiIh4erq6urq6uilYJwg46Tl5ycmJeXl5mcnJycmpqam5ubnZ2dnbOzs7Ozs7OzswYGFRV1eIONlpegoJeXl////4WFhYSEhY2Ni4uLi4eHoaCgoKCgmJSUlJSUkY+Pj4iIiIeHh66urq6urq+Af4CMkJaWm5yXl5eXmZycnJyampqbm5udnZ2zs7Ozs7MGBhUVdXV1eIODg42Wl56gl5f///+FhYWEhJuGhX19i4uHh6GhoKCgoKCYlJSUlJGRj4+PiIiHh4eFqaywsLKxsX+AjJCTlpabnJeXl5eZnJycnJqampubm52zs7OzBgYVFXV1dXV1eHiDg4ODjZaWm6CX////hYWFhKWekoV9e2mLjoqHfHyhoKCgoJiUlJSUkY+Pj4iIh4eGhYikp6mqrKysgIyMkJOWlpecl5eXl5mcnJycmpqam5ubswYGFRV1dXV1dXV4eHiDg4ODg42NlpaXnv///4eKjZukpZ5/fGlpmo6Kh3x5hHV1oKCYmJSUlJGRj4+PiIeHgoWInqSlpqiqqoCMjJCQlpaWlpyXl5eXmZycnJyampqbmxUVdXV1dXV1dXV4eHiDg4ODg4ODjY2Wlpb///+Hho2Jm4F+iJmeo6mhioeciH91AACgoJiYlJSSkZCPj4uHhIKFiJWcoKOjpqaojIyMkJCWlpaWnJeXl5ecnJycnJqampt1dXV1dXV1dXh4eHh4g4ODg4ODg4ONjZaW////gYSNmpKMfoiYmJKiiIyNlZl8kqmpoaCgmJWUk5GRj5CMh4SChYiOl5meo6OjpqaMjJCQk5aWlpaXl5eXl5ycnJycmpp1dXV1dXV1dXh4eHh4g4ODg4ODg4ODjY2Nlv///36IjY2FhX6UmJKSjYuKjY58fJKpoaGhoKCYlJOSkZCQjISEgoWIjpOXmZ6io6OjpoyMkJCWlpaWlpeXl5eXnJycnJqadXV1dXV1dXh4eHh4g4ODg4ODg4ODg4ONjZb///+FhY2EhYWKkZGNi42Lh4eFhZiYm5uko6GhnJeTk5KQkI+EhIWFiI6Ok5eXnKCjo6OjjJCQkJaWlpaWl5eXl5ecnJycmnV1dXV1eHh4eHh4eIODg4ODg4ODg4ODg42N////hYWEhIWFipGRjY2Li4eHhYWVmJibm6Oko6Kcl5OSkJCPhISFhYiOjpOXl5eZnqKjo6OMkJCTlpaWlpaXl5eXl5ycnJx1dXV1eHh4eHh4eIODg4ODg4ODg4ODg4ONjf///4WFhISFhYqKkZGNi4uHh4WFlZaYmZqbn6Ojo5yTk5KQj4+EhYWIjo6Ok5eXl5ecoKOjo5CQkJOWlpaWlpeXl5eXnJx1dXV4eHh4eHh4eIODg4ODg4ODg4ODg4ODg43///+FhYSEhYWKipGRjYuLiIeFhZKVlpiZmpygoaGjo5OSkI+PhIWFiI6OjpOTl5eXl5mgo6OjkJCQlpaWlpaWl5eXl5ecdXV4eHh4eHh4eIODg4ODg4ODg4ODg4ODg4OD////hYWEhIWFioqQkY2Ni4iHhYWLlZaXmJmZnaChoaGhk5KQj4WFhYiOjo6Tk5eXl5eXmZ6io6OQkJOWlpaWlpaXl5eXnHV4eHh4eHh4eHiDg4ODg4ODg4ODg4ODg4ODg////4WEhISFhYqKjZGRjYuKiIWFi5CVlpeYmZmgoKChoaGTkI+FhYWIjo6OjpOTl5eXl5eXnKCjkJCQk5aWlpaWlpeXl5d4eHh4eHh4eHiDg4ODg4ODg4ODg4ODg4ODg4P///+FhISEhYaIio2OkZCMioiFhYqPkZWWl5mZmaCgoKGhoZKPhYWFiI6Ojo6Tk5OXl5eXl5eZnqKQkJCWlpaWlpaWl5eXeHh4eHh4eHiDg4ODg4ODg4ODg4ODg4ODg4OD////h4SEhIWGiImNjo+QjIqIhYaKj4+VlZaXmZmZoKCgoKGhkIWFhYiOjo6OjpOTk5eXl5eXl5ecoJCQk5aWlpaWlpaXl3h4eHh4eHh4g4ODg4ODg4ODg4ODg4ODg4ODgw=="};
let coastG = null;
function upcoast(lat, lon) {   // degrees true up the coast here, or null
  const src = C && C.coast && typeof C.coast.b === 'string' ? C.coast : COAST0;
  if (!coastG || coastG.src !== src) { const raw = atob(src.b), a = new Uint8Array(raw.length); for (let i = 0; i < raw.length; i++) a[i] = raw.charCodeAt(i); coastG = { src, a }; }
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  const j = Math.round((lat - src.lat0) / src.step), i = Math.round((lon - src.lon0) / src.step);
  if (j < 0 || i < 0 || j >= src.ny || i >= src.nx) return null; const v = coastG.a[j * src.nx + i]; return v === 255 || v == null ? null : v * 2;
}
// the words, the same cut-offs as the paid build: within 45 degrees of up the coast "uphill", of down "downhill"; 45 to 70 "slight";
// past 70 "across the coast"; under 0.1 kn "slack". c.lat, c.lon (or lat, lon) say where; without a place, the old single bearing (330).
function curDesc(c, lat, lon) {
  if (!c || !Number.isFinite(c.u) || !Number.isFinite(c.v)) return null;
  const kn = Math.hypot(c.u, c.v) * 1.94384, dir = (Math.atan2(c.u, c.v) * 180 / Math.PI + 360) % 360, comp = COMPASS[Math.round(dir / 22.5) % 16];
  const la = lat ?? c.lat, lo = lon ?? c.lon, up = la != null && lo != null ? upcoast(la, lo) : 330;
  let along = null, off = null, word;
  if (up != null) { const a = up * Math.PI / 180; along = (c.u * Math.sin(a) + c.v * Math.cos(a)) * 1.94384; off = Math.abs(((dir - up) % 360 + 540) % 360 - 180); }
  if (kn < .1) word = 'Slack';
  else if (up == null) word = `Toward ${comp}`;
  else word = off <= 45 ? 'Uphill' : off >= 135 ? 'Downhill' : off <= 70 ? 'Slight uphill' : off >= 110 ? 'Slight downhill' : 'Across the coast';
  return { kn, dir, along, up, off, word, way: kn < .1 ? 'slack' : up == null ? 'none' : off <= 70 ? 'up' : off >= 110 ? 'down' : 'cross', comp, model: !!c.model, baja: !!c.baja };
}
const curModel = () => C && C.G.find(g => g.model);
// Baja: the Navy model's drift at a place and time (frames every 6 hours from h0, each the 25-hour average around its hour, so
// the tide and the daily wind swing are averaged out). { u, v } in m/s like the radar's; near the beach, where the model's cells
// are land, the nearest cell with water (within one, about 10 miles). Null outside the model's box or its 3 days.
function bcAt(lat, lon, tMs = Date.now()) {
  if (!BC) return null;
  const x = (lon - BC.lon0) / BC.dlon, y = (lat - BC.lat0) / BC.dlat; if (!(x >= 0 && y >= 0 && x <= BC.nx - 1 && y <= BC.ny - 1)) return null;
  const p = (tMs / 36e5 - BC.h0) / BC.step; if (p < -1 || p > BC.n - .5) return null;   // up to 6 hours before the first frame (each is a day's average)
  const f0 = Math.max(0, Math.min(BC.n - 1, Math.floor(p))), f1 = Math.min(BC.n - 1, f0 + 1), ft = Math.max(0, Math.min(1, p - f0)), nn = BC.nx * BC.ny;
  const cell = k => { let u = 0, v = 0, w = 0; for (const [f, fw] of [[f0, 1 - ft], [f1, ft]]) { const q = f * nn + k; if (fw <= 0 || BC.U[q] === -128) continue; u += BC.U[q] * fw; v += BC.V[q] * fw; w += fw; } return w > .5 ? [u / w, v / w] : null; };
  const i = Math.min(Math.floor(x), BC.nx - 2), j = Math.min(Math.floor(y), BC.ny - 2), fx = x - i, fy = y - j; let su = 0, sv = 0, w = 0;
  for (const [ii, jj, ww] of [[i, j, (1 - fx) * (1 - fy)], [i + 1, j, fx * (1 - fy)], [i, j + 1, (1 - fx) * fy], [i + 1, j + 1, fx * fy]]) {
    if (ww <= 0) continue; const c = cell(jj * BC.nx + ii); if (!c) continue; su += c[0] * ww; sv += c[1] * ww; w += ww; }
  if (w >= .3) return { u: su / w / 100, v: sv / w / 100, g: 'baja', model: true, baja: true, lat, lon };
  let best = null;
  for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) { const ii = Math.round(x) + di, jj = Math.round(y) + dj; if (ii < 0 || jj < 0 || ii >= BC.nx || jj >= BC.ny) continue;
    const c = cell(jj * BC.nx + ii), d2 = di * di + dj * dj; if (c && (!best || d2 < best.d2)) best = { d2, c }; }
  return best ? { u: best.c[0] / 100, v: best.c[1] / 100, g: 'baja', model: true, baja: true, near: true } : null;
}
function bajaCurNote() {   // where the Baja arrows come from, and how far to trust them: the model's own score off San Diego, over two weeks when there are
  const all = BC && BC.qcAll && BC.qcAll.days >= 2 && BC.qcAll.n >= 60 ? BC.qcAll : null, q = all || (BC && BC.qc) || {};
  const a = q.n >= 30 && q.agree != null ? Math.round(q.agree * 100) : null, o = q.nOut >= 20 && q.out != null ? Math.round(q.out * 100) : null;
  const when = all ? `over the last ${all.days} days` : 'over the last day', verdict = a == null ? '' : a < 58 ? 'about a coin toss, so take the arrows as a hint at best' : a < 72 ? 'a rough guide, not a reading' : 'a fair guide, still not a reading';
  return 'The U.S. Navy’s global ocean model (HYCOM): the drift averaged over a day, tides smoothed out. No radar reaches this far south to measure it.'
    + (a != null ? ` Off San Diego, where the radar can check the same model, it had the way the water runs along the coast right ${a}% of the time ${when}${o != null ? ` (${o}% out past the islands)` : ''}: ${verdict}.` : ' Take it as a rough guide, not a reading.');
}

// ---------- current forecast (data/curfc.json, pipeline/forecast_currents.py) ----------
// The phone gets the pieces for every radar cell (steady tide, background, what the water is doing now, and in the outer waters
// how it answers to the wind) and works out any hour to three days ahead right here, with no network. The file also carries
// how the same forecast scored against the radar over the last two weeks, so the app never claims more than that.
let FC = null, curAhead = 0;   // curAhead: hours ahead the map's arrows show (0 = what the radar measured)
function setFc(d) {
  FC = null; if (!d || d.v !== 1 || !Array.isArray(d.grids) || !Array.isArray(d.per) || d.per.length !== 5) return;
  const dec = b64 => { const b = atob(b64), a = new Int8Array(b.length); for (let i = 0; i < b.length; i++) a[i] = b.charCodeAt(i); return a; };
  try {
    if (!d.per.every(x => Number.isFinite(x) && x > 0) ||
        ![d.tauB, d.tauF].every(x => Number.isFinite(x) && x > 0) ||
        !Number.isInteger(d.hours) || d.hours <= 0 || d.hours > 72) return;
    const G = [];
    for (const g of d.grids) {
      if (!g || !RADAR_NAMES.includes(g.name) || g.model || g.depthFt || !gridGeometry(g) ||
          d.grids.filter(x => x?.name === g.name).length !== 1 || !Number.isSafeInteger(g.t0h)) continue;
      try {
        const P = dec(g.p), n = g.nx * g.ny;
        if (P.length !== n * 26) continue;
        let cells = 0, bad = false;
        for (let i = 0; i < P.length; i += 26) {
          if (P[i] === -128) continue;
          cells++;
          for (let j = 1; j < 26; j++) if (P[i + j] === -128) bad = true;
        }
        if (bad || !cells || (g.cells !== undefined && g.cells !== cells)) continue;
        const w = g.wind, WG = w ? dec(w.g) : null, GRP = w ? dec(w.grp) : null;
        if (w && (WG.length !== n * 8 || WG.includes(-128) || GRP.length !== n || !Array.isArray(w.w) ||
            GRP.some(i => i < 0 || i > w.w.length) || !w.w.every(a => Array.isArray(a) && a.length &&
              a.every(row => Array.isArray(row) && row.length === 4 && row.every(Number.isFinite))))) continue;
        const gq = w ? w.gq ?? .01 : 0;
        if (w && (!Number.isFinite(gq) || gq <= 0 || gq > 1)) continue;
        G.push({ ...g, P, WG, GRP, W: w ? w.w : null, gq });
      } catch { /* A damaged sibling must not disable a good grid. */ }
    }
    FC = { ...d, G, om: d.per.map(x => 2 * Math.PI / x), memo: new Map() };
  } catch (e) { FC = null; }
}
function forecastCovers(g,t,now) {
  const horizon=g?.hours??FC?.hours;
  return !gridIssue(g,'forecast',now) && Number.isFinite(t) && Number.isFinite(horizon) &&
    horizon>=0 && t>=g.t0h*36e5 && t<=(g.t0h+Math.min(FC.hours,horizon))*36e5;
}
const fcOk = tMs => !!FC && FC.G.some(g => forecastCovers(g, tMs, Date.now()));
const fcCs = th => FC.om.flatMap(w => [Math.cos(w * th), Math.sin(w * th)]);
function fcCell(g, k, L, cs) {   // one cell, L hours after the grid's newest radar hour: [east, north] in cm/s, or null where there's no forecast
  const P = g.P, o = k * 26; if (P[o] === -128) return null;
  const eb = Math.exp(-L / FC.tauB), ef = Math.exp(-L / FC.tauF); let u = P[o] + P[o + 1] * eb + P[o + 2] * ef, v = P[o + 13] + P[o + 14] * eb + P[o + 15] * ef;
  for (let i = 0; i < 5; i++) { u += .5 * (P[o + 3 + 2 * i] * cs[2 * i] + P[o + 4 + 2 * i] * cs[2 * i + 1]); v += .5 * (P[o + 16 + 2 * i] * cs[2 * i] + P[o + 17 + 2 * i] * cs[2 * i + 1]); }
  if (g.GRP && g.GRP[k] > 0 && g.W[g.GRP[k] - 1]) {   // the outer waters: the wind forecast's push
    const W = g.W[g.GRP[k] - 1], a = Math.min(W.length - 1, Math.floor(L)), b = Math.min(W.length - 1, a + 1), f = L - Math.floor(L), w = k * 8;
    for (let j = 0; j < 4; j++) { const r = W[a][j] * (1 - f) + W[b][j] * f; u += g.WG[w + j] * g.gq * r; v += g.WG[w + 4 + j] * g.gq * r; }
  }
  const usedWind=!!(g.GRP && g.GRP[k]>0);
  return [u,v,usedWind];
}
function fcAt(lat,lon,tMs) {
  const th=tMs/36e5, now=Date.now(), cs=FC && fcCs(th), fallbacks=[];
  const grids=(FC?.G||[]).filter(g=>forecastCovers(g,tMs,now))
    .sort((a,b)=>RADAR_NAMES.indexOf(a.name)-RADAR_NAMES.indexOf(b.name));
  for (const g of grids) {
    const x=(lon-g.lon0)/g.dlon, y=(lat-g.lat0)/g.dlat;
    if(x < -3 || y < -3 || x>g.nx+2 || y>g.ny+2)continue;
    const origin=g.t0h*36e5,lead=(tMs-origin)/36e5;
    const cell=k=>fcCell(g,k,lead,cs), B=FC.box||[];
    const zone=g.name==='2 km'?'near':lat>=B[0]&&lat<=B[1]&&lon>=B[2]&&lon<=B[3]?'mid':'outer';
    const info={origin,lead,zone,lat,lon,g:g.name,fc:true,end:C.G.find(r=>r.name===g.name).end};
    const sample=Safety.direct(g,x,y,cell);
    if(sample)return {...info,...sample};
    fallbacks.push({g,cell,info});
  }
  let best=null;
  for (const {g,cell,info} of fallbacks) {
    const c=Safety.nearby(g,lat,lon,cell,waterPath);
    if(c && (!best||c.km<best.km))best={...info,...c};
  }
  if(best)return best;
  const c=bcAt(lat,lon,tMs);
  return c?{...c,zone:'baja',lead:th-BC.h0,fc:true}:null;
}
// Aggregate diagnostic only. A point readout requires matching metadata in Safety.score.
function fcSure(zone, lead) {
  if (zone === 'baja') return null;   // the radar's score is for its own forecast, not the Navy model's
  const sc = FC && FC.score && (FC.score[zone] !== undefined ? FC.score[zone] : FC.score.mid); if (!sc) return null;   // null = that zone couldn't be scored: no score, never another zone's (a file without the zone at all: mid's, as before)
  const pts = (FC.leads || []).filter(l => sc[l]).map(l => [l, sc[l].dir]); if (!pts.length) return null;
  if (lead <= pts[0][0]) return Math.round(pts[0][1]); for (let i = 1; i < pts.length; i++) if (lead <= pts[i][0]) { const [a, pa] = pts[i - 1], [b, pb] = pts[i]; return Math.round(pa + (pb - pa) * (lead - a) / (b - a)); }
  return Math.round(pts[pts.length - 1][1]);
}
const fcDay = tMs => { const d = new Date(tMs), same = laDay(d) === laDay(new Date()); return `${same ? '' : new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone: 'America/Los_Angeles' }).format(d) + ' '}${fmtClock.format(d).replace(':00', '')}`; };
const FC_STEPS = [6, 12, 24, 36, 48, 60];
// the strip under a current reading: the next three days at this spot, when the water turns, and how far to trust it
function fcStrip(lat, lon) {
  const now = Date.now(); if (!fcOk(now + 6 * 36e5) && !BC) return '';
  const wd = t => laDay(new Date(t)) === laDay(new Date()) ? 'Today' : new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone: 'America/Los_Angeles' }).format(new Date(t));
  const samples = FC_STEPS.map(h => { const t = now + h * 36e5, f = fcAt(lat, lon, t), d = f && curDesc(f); return d ? { h, t, f, d } : null; }).filter(Boolean);
  const same = f => f && !f.near && samples.length && f.g === samples[0].f.g &&
    f.origin === samples[0].f.origin && f.variant === samples[0].f.variant;
  const cells = samples.filter(c => same(c.f));
  if (cells.length < 2) return '';
  const cls = d => d.way === 'up' || d.way === 'down' ? d.way : '';
  const row = cells.map(c => `<span class="fcc ${cls(c.d)}"><small><span>${esc(wd(c.t))}</span><span>${esc(fmtClock.format(new Date(c.t)).replace(':00', ''))}</span></small>${c.d.word === 'Slack' ? '<i aria-hidden="true">·</i>' : `<i style="transform:rotate(${Math.round(c.d.dir)}deg)" aria-hidden="true">↑</i>`}<b>${c.d.way === 'slack' ? 'Slack' : c.d.way === 'up' ? 'Up' : c.d.way === 'down' ? 'Down' : c.d.way === 'cross' ? 'Across' : esc(c.d.comp)}</b><em>${c.d.kn.toFixed(1)} kn</em></span>`).join('');
  // when it turns: the first hour the water runs the other way along the coast and stays that way 3 hours
  let turn = ''; const al = []; for (let h = 0; h <= 48; h++) { const f = fcAt(lat, lon, now + h * 36e5); al.push(same(f) ? curDesc(f).along : null); }
  // (0.15 kn is the least that counts as running a way: in nearly slack water the sign flips back and forth and means nothing)
  const RUN = .15, live = al.filter(a => a != null), s0 = al.find(a => a != null && Math.abs(a) >= RUN), thru = new Intl.DateTimeFormat('en-US', { weekday: 'long', timeZone: 'America/Los_Angeles' }).format(new Date(now + 48 * 36e5));
  if (live.length > 24 && s0 == null) turn = `Little current along the coast through ${thru}.`;
  else if (s0 != null) { let at = -1; for (let h = 1; h + 2 < al.length; h++) if ([0, 1, 2].every(k => al[h + k] != null && Math.abs(al[h + k]) >= RUN && Math.sign(al[h + k]) !== Math.sign(s0))) { at = h; break; }
    turn = at > 0 ? `Turns ${s0 > 0 ? 'downhill' : 'uphill'} about ${fcDay(now + at * 36e5)}.` : `No turn ${s0 > 0 ? 'downhill' : 'uphill'} in sight through ${thru}.`; }
  if (live.length !== al.length) turn = '';   // Never imply a turn or no turn across missing hours.
  const z = cells[0].f.zone;
  if (z === 'baja') return `<div class="fcbox"><div class="fcrow">${row}</div><p class="fcturn">${turn ? `<b>${esc(turn)}</b> ` : ''}<span>The Navy model’s drift ahead.</span></p><p class="fine">Each step is the model’s average over the day around that hour${BC.modelTo ? `; its run reaches ${esc(fcDay(Date.parse(BC.modelTo.replace('Z', ':00Z'))))}` : ''}. Nothing measures the current down here to score it.</p></div>`;
  return `<div class="fcbox"><p class="fine">First forecast · ${esc(forecastLabel(cells[0].f))}</p><div class="fcrow">${row}</div>${turn?`<p class="fcturn">${esc(turn)}</p>`:''}</div>`;
}
// the whole map at one hour ahead, for the arrows (kept for the last few hours looked at)
function fcGrids(tMs) {
  const now = Date.now(), key = tMs / 36e5;
  const active = FC.G.filter(g => forecastCovers(g, key * 36e5, now));
  const signature = key + '/' + active.map(g => g.name).join('/');
  let m = FC.memo.get(signature); if (m) return m; m = {}; const cs = fcCs(key);
  for (const g of active) { const L = key - g.t0h, n = g.nx * g.ny, NU = new Int8Array(n).fill(-128), NV = new Int8Array(n).fill(-128);
    if (L >= 0 && L <= FC.hours) for (let k = 0; k < n; k++) { const c = fcCell(g, k, L, cs); if (c) { NU[k] = Math.max(-127, Math.min(127, Math.round(c[0]))); NV[k] = Math.max(-127, Math.min(127, Math.round(c[1]))); } }
    m[g.name] = { name: g.name, lat0: g.lat0, lon0: g.lon0, dlat: g.dlat, dlon: g.dlon, nx: g.nx, ny: g.ny, NU, NV, DU: NU, DV: NV }; }
  if (FC.memo.size > 5) FC.memo.clear(); FC.memo.set(signature, m); return m;
}
// hours ahead the arrows are showing right now (0 = the radar's own reading)
const frameTime = h => Math.floor(Date.now()/60000)*60000 + h * 36e5;
// An expired selection stays a forecast with no arrows until the user chooses Now.
const fcAhead = () => curAhead > 0 && !curDepthOn() ? curAhead : 0;
function modelNote(which = 'now') {   // how well the model matched the radar today, out where both reach
  const g = curModel(); if (!g) return ''; const q = g.qc || {}, a = which === 'day' ? q.agreeDay : q.agreeNow, n = which === 'day' ? q.nDay : q.nNow;
  if (which === 'now' && g.nowFrom === 'day' && a != null && n >= 30)   // the pipeline swapped in the 24-hour average (pipeline/model_currents.py)
    return `Out there, “now” shows the model’s 24-hour average: it matched the radar’s latest hours on uphill vs downhill ${Math.round(a * 100)}% of the time today, better than the model’s own latest hours (${Math.round((q.modelNow || 0) * 100)}%).`;
  return a != null && n >= 30 ? `Out where the radar does reach, the model matched it on uphill vs downhill ${Math.round(a * 100)}% of the time today.` : 'Not enough radar out there to check the model today.';
}
const curLine = d => !d ? 'no radar reading here' : (d.word === 'Slack' ? 'Slack (under 0.1 kn)' : d.way === 'none' ? `${d.kn.toFixed(1)} kn toward ${d.comp} (${brg3(d.dir)}°T)` : `${d.word} · ${d.kn.toFixed(1)} kn toward ${d.comp} (${brg3(d.dir)}°T)`) + (d.model ? ' · model' : '');
const curShort = d => !d ? '' : (d.word === 'Slack' ? 'slack' : `${d.word.toLowerCase()} ${d.kn.toFixed(1)} kn`) + (d.model ? ' (model)' : '');
const fmtWkd = new Intl.DateTimeFormat('en-US', { weekday: 'short', timeZone: TZ });
const curWhen = c => { if (!c) return C ? gridSummary() : ''; const t = curEndMs(c); if (!Number.isFinite(t)) return ''; const e = new Date(t); return (Date.now() - t > 18 * 36e5 || laDay(e) !== laDay(new Date()) ? fmtWkd.format(e) + ' ' : '') + fmtClock.format(e); };   // v0.18.4: an old reading (offline, or the radar down) names its day; fixes-data: so does one from yesterday
const curColor = kn => kn < .25 ? '#c4e9ff' : kn < .5 ? '#4cc3ff' : kn < .8 ? '#ffd23f' : '#ff7a3d';
function arrow(ctx, x, y, u, v, model) {   // model = hollow head and dashed shaft: an estimate, not a measurement
  const kn = Math.hypot(u, v) * 1.94384, col = curColor(kn);
  if (kn < .1) {
    ctx.beginPath(); ctx.arc(x,y,3.3,0,Math.PI*2);
    ctx.lineWidth=2;ctx.strokeStyle='#091d2a';ctx.stroke();
    ctx.fillStyle=model?'#143d56':'#f4fcff';ctx.fill();
    if(model){ctx.lineWidth=1.7;ctx.strokeStyle='#f4fcff';ctx.stroke()}
    return;
  }
  const len = Math.min(34, 10 + kn * 26), ang = Math.atan2(-v, u), dx = Math.cos(ang) * len / 2, dy = Math.sin(ang) * len / 2;
  const tx = x + dx, ty = y + dy, hx = Math.cos(ang), hy = Math.sin(ang), h = 6.5;
  const path = () => { ctx.beginPath(); ctx.moveTo(x - dx, y - dy); ctx.lineTo(tx - hx * h * .6, ty - hy * h * .6); };
  const head = () => { ctx.beginPath(); ctx.moveTo(tx, ty); ctx.lineTo(tx - hx * h - hy * h * .62, ty - hy * h + hx * h * .62); ctx.lineTo(tx - hx * h + hy * h * .62, ty - hy * h - hx * h * .62); ctx.closePath(); };
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  path(); ctx.lineWidth = 4.4; ctx.strokeStyle = 'rgba(11,34,57,.82)'; ctx.stroke();
  head(); ctx.lineWidth = 2.6; ctx.stroke(); ctx.fillStyle = model ? '#fff' : col; ctx.fill();
  if (model) { head(); ctx.lineWidth = 1.6; ctx.strokeStyle = col; ctx.stroke(); ctx.setLineDash([3.5, 3]); }
  path(); ctx.lineWidth = 2.2; ctx.strokeStyle = col; ctx.stroke(); ctx.setLineDash([]);
}
// Which current arrows are on the map: 'off', 'now' or 'day'. Wind view keeps its own switch (off until asked for), so it
// opens clean, and the button on the right flips whichever one applies.
const curShown = () => !C && !BC ? 'off' : S.mode === 'wind' ? (S.wxCur ? (S.cur !== 'off' ? S.cur : S.curLast || 'now') : 'off') : S.cur;
const CurLayer = L.GridLayer.extend({
  createTile(c) {
    const t = document.createElement('canvas'); t.width = t.height = 256 * DPR;
    const cm = curShown(); if (cm === 'off') return t;
    const ctx = t.getContext('2d'); ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    const z = c.z, ox = c.x * 256, oy = c.y * 256, nw = map.unproject([ox - 24, oy - 24], z), se = map.unproject([ox + 280, oy + 280], z);
    const ft = curDepthOn(), fa = fcAhead(), F = fa ? (FC ? fcGrids(frameTime(fa)) : {}) : null;
    if (ft) {   // below the surface: the model everywhere the bottom is deeper than this
      const g = C.D.find(d => d.depthFt === ft), U = cm === 'now' ? g.NU : g.DU, V = cm === 'now' ? g.NV : g.DV, st = z <= 8 ? 3 : z === 9 ? 2 : 1;
      const i0 = Math.max(0, Math.floor((nw.lng - g.lon0) / g.dlon)), i1 = Math.min(g.nx - 1, Math.ceil((se.lng - g.lon0) / g.dlon));
      const j0 = Math.max(0, Math.floor((se.lat - g.lat0) / g.dlat)), j1 = Math.min(g.ny - 1, Math.ceil((nw.lat - g.lat0) / g.dlat));
      for (let j = Math.ceil(j0 / st) * st; j <= j1; j += st) for (let i = Math.ceil(i0 / st) * st; i <= i1; i += st) {
        const k = j * g.nx + i, lat = g.lat0 + j * g.dlat, lon = g.lon0 + i * g.dlon; if (U[k] === -128) continue;
        const dm = depth ? depth(lat, lon) : null; if (dm != null && dm * 3.28084 < ft * 1.1) continue;
        const p = map.project([lat, lon], z); arrow(ctx, p.x - ox, p.y - oy, U[k] / 100, V[k] / 100, true);
      }
      return t;
    }
    if (BC) bajaArrows(ctx, z, ox, oy, nw, se, cm, curAhead > 0 ? Date.now() + curAhead * 36e5 : Date.now());
    if (!C) return t;
    const layerGrid = name => F ? F[name] : C.G.find(g => g.name === name && !gridIssue(g, cm));
    const g2 = layerGrid('2 km'), g6 = layerGrid('6 km');   // a forecast is drawn hollow, like the model: an estimate, not a measurement
    // gap: where a fine cell has no reading, fill from the coarser grid (if it has one there)
    const draw = (g, stride, skip, gap) => {
      const U = cm === 'now' ? g.NU : g.DU, V = cm === 'now' ? g.NV : g.DV;
      const i0 = Math.max(0, Math.floor((nw.lng - g.lon0) / g.dlon)), i1 = Math.min(g.nx - 1, Math.ceil((se.lng - g.lon0) / g.dlon));
      const j0 = Math.max(0, Math.floor((se.lat - g.lat0) / g.dlat)), j1 = Math.min(g.ny - 1, Math.ceil((nw.lat - g.lat0) / g.dlat));
      for (let j = Math.ceil(j0 / stride) * stride; j <= j1; j += stride) for (let i = Math.ceil(i0 / stride) * stride; i <= i1; i += stride) {
        const k = j * g.nx + i, lat = g.lat0 + j * g.dlat, lon = g.lon0 + i * g.dlon;
        if (skip && skip(lat, lon)) continue;
        let u, v;
        if (U[k] !== -128 && V[k] !== -128) { u = U[k] / 100; v = V[k] / 100; }
        else if (gap) {
          const dm = depth ? depth(lat, lon) : null; if (dm == null || dm < 3) continue;   // only over water
          const s = gridSample(gap, cm, lat, lon); if (!s) continue; u = s.u; v = s.v; }
        else continue;
        const p = map.project([lat, lon], z); arrow(ctx, p.x - ox, p.y - oy, u, v, !!F);
      }
    };
    const inside2 = (lat, lon) => g2 && lat >= g2.lat0 && lat <= g2.lat0 + (g2.ny - 1) * g2.dlat && lon >= g2.lon0 && lon <= g2.lon0 + (g2.nx - 1) * g2.dlon;
    if (g2) draw(g2, z <= 8 ? 8 : z === 9 ? 5 : z === 10 ? 3 : z === 11 ? 2 : 1, null, g6);
    if (g6) draw(g6, z <= 8 ? 3 : z === 9 ? 2 : 1, g2 ? inside2 : null);
    const gm = F ? null : C.G.find(g => g.model);
    if (gm) {   // model arrows out in the banks and outer waters, only where no radar cell nearby has a reading
      const U = cm === 'now' ? gm.NU : gm.DU, V = cm === 'now' ? gm.NV : gm.DV, st = z <= 8 ? 3 : z === 9 ? 2 : 1;
      const radarNear = (lat, lon) => [g2, g6].some(g => { if (!g) return false; const RU = cm === 'now' ? g.NU : g.DU, x = Math.round((lon - g.lon0) / g.dlon), y = Math.round((lat - g.lat0) / g.dlat);
        for (let dj = -1; dj <= 1; dj++) for (let di = -1; di <= 1; di++) { const ii = x + di, jj = y + dj; if (ii >= 0 && jj >= 0 && ii < g.nx && jj < g.ny && RU[jj * g.nx + ii] !== -128) return true; } return false; });
      const i0 = Math.max(0, Math.floor((nw.lng - gm.lon0) / gm.dlon)), i1 = Math.min(gm.nx - 1, Math.ceil((se.lng - gm.lon0) / gm.dlon));
      const j0 = Math.max(0, Math.floor((se.lat - gm.lat0) / gm.dlat)), j1 = Math.min(gm.ny - 1, Math.ceil((nw.lat - gm.lat0) / gm.dlat));
      for (let j = Math.ceil(j0 / st) * st; j <= j1; j += st) for (let i = Math.ceil(i0 / st) * st; i <= i1; i += st) {
        const k = j * gm.nx + i, lat = gm.lat0 + j * gm.dlat, lon = gm.lon0 + i * gm.dlon;
        if (U[k] === -128 || lon > (gm.west ?? -118.3) || radarNear(lat, lon)) continue;
        const dm = depth ? depth(lat, lon) : null; if (dm != null && dm < 3) continue;
        const p = map.project([lat, lon], z); arrow(ctx, p.x - ox, p.y - oy, U[k] / 100, V[k] / 100, true);
      }
    }
    return t;
  },
});
// Baja: the Navy model's arrows (hollow: a model, not a measurement) wherever the radar and NOAA's model have nothing nearby,
// spaced about 40 px apart at any zoom (the model's cells are 0.16°: at zoom 6 they'd sit 7 px apart)
function bajaArrows(ctx, z, ox, oy, nw, se, cm, tMs) {
  const px = BC.dlon * 256 * 2 ** z / 360, st = Math.max(1, Math.ceil(40 / px));
  const i0 = Math.max(0, Math.floor((nw.lng - BC.lon0) / BC.dlon)), i1 = Math.min(BC.nx - 1, Math.ceil((se.lng - BC.lon0) / BC.dlon));
  const j0 = Math.max(0, Math.floor((se.lat - BC.lat0) / BC.dlat)), j1 = Math.min(BC.ny - 1, Math.ceil((nw.lat - BC.lat0) / BC.dlat));
  for (let j = Math.ceil(j0 / st) * st; j <= j1; j += st) for (let i = Math.ceil(i0 / st) * st; i <= i1; i += st) {
    const lat = BC.lat0 + j * BC.dlat, lon = BC.lon0 + i * BC.dlon;
    if (curAtC(lat, lon, cm, 1)) continue;   // the radar or NOAA's model has it
    if (BT && BT.f(lat, lon) == null && lat <= BT.top) continue;   // on land by NASA's map (the model's coast is coarser)
    const c = bcAt(lat, lon, tMs); if (!c || c.near) continue;
    const p = map.project([lat, lon], z); arrow(ctx, p.x - ox, p.y - oy, c.u, c.v, true);
  }
}
const curL = new CurLayer({ pane: 'cur', maxZoom: 17, tileSize: 256, attribution: 'Current: NOAA/Scripps HF radar; offshore, NOAA WCOFS model; Baja, U.S. Navy HYCOM model' });
async function loadCurrents() {
  try { const c = await fetch('data/currents.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); setCurrents(c); }
  catch (e) { refreshRadarAge(); return; }
  $('#curBox').hidden = false; $('#curLayers').hidden = false;
  try { setFc(await fetch('data/curfc.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null)); } catch (e) { /* no forecast this time: the readings stand alone */ }
  const had = map.hasLayer(curL); apply(); if (had) curL.redraw();
  legend(); refreshTappedCurrent(); refreshPlanWarnings();
  renderCurrent(); renderSpots(); renderNow(); if (!$('#p-log').hidden) renderSpotMatch();
}
function renderCurrent() {
  const port = SP.ports[S.port]; if (!C || !port) return;
  const hp = harborPoint(1.5), lat = hp.lat, lon = hp.lng;   // a mile and a half outside the harbor, toward open water
  $('#curNote').textContent = `HF radar grids · ${gridSummary()}. Times refer to each grid, not every point. The app refreshes it every hour. Check the time shown for delays. Uphill means up the coast toward Point Conception. Downhill means toward Mexico.`
    + (curModel() ? ` Hollow arrows outside radar coverage are NOAA ocean model estimates. ${modelNote('now')}` : '');
  const c0 = curAt(lat, lon, 'now', 3), now = curDesc(c0), daily = curAt(lat, lon, 'day', 3), day = curDesc(daily);
  if (c0 && c0.baja) {   // past the radar's reach (Ensenada and south): the Navy model's drift, said to be a model
    $('#curHead').textContent = `Current off ${port.n}`;
    $('#curNow').innerHTML = `<span class="cw">${esc(curLine(now))}</span><br><span class="fine">${esc(bajaCurNote())}</span>` + fcStrip(lat, lon);
    return;
  }
  $('#curHead').textContent = `Current off ${port.n}`;
  const cls = now && (now.way === 'up' || now.way === 'down') ? now.way : '';
  const deep = C.D && C.D.length ? C.D.map(g => { const d = curDesc(curAtDepth(lat, lon, g.depthFt, 'now')); return d ? `${g.depthFt} ft ${curShort({ ...d, model: false })}` : null; }).filter(Boolean) : [];
  $('#curNow').innerHTML = (now ? `<span class="cw ${cls}">${esc(curLine(now))}</span><br><span class="fine">${esc(observationLabel(c0))}${day ? ` · 24-hour average (not a live reading): ${esc(curLine(day))} (${esc(observationLabel(daily, 'day'))})` : ''}</span>` : 'No radar reading near this harbor right now.')
    + (deep.length ? `<br><span class="fine">Below (NOAA’s model, not measured): ${esc(deep.join(' · '))}</span>` : '') + fcStrip(lat, lon);
}

const breaks = L.layerGroup(), iso = L.layerGroup(), fm = L.layerGroup(), spotsL = L.layerGroup(), buoysL = L.layerGroup(), marksL = L.layerGroup();
const canvasR = L.canvas({ pane: 'lines', padding: .3 });

function buildLines() {
  breaks.clearLayers(); iso.clearLayers(); fm.clearLayers();
  const ll = line => line.map(p => [p[1], p[0]]);
  for (const line of D.brk) { breaks.addLayer(L.polyline(ll(line), { renderer: canvasR, color: '#ffffff', weight: 4.5, opacity: .7, interactive: false }));
    breaks.addLayer(L.polyline(ll(line), { renderer: canvasR, color: '#ff3d9a', weight: 2.4, opacity: 1, interactive: false })); }
  for (const g of D.iso || []) for (const line of g.lines) iso.addLayer(L.polyline(ll(line), { renderer: canvasR, color: '#fff', weight: Number.isInteger(g.f) ? 1.4 : .8, opacity: .75, interactive: false }));
  if (BT && dayIdx == null) {   // Baja's breaks and degree lines where the chart's own don't reach (so no water gets two sets)
    const mine = p => p[1] <= G.lat0 + .004 || !inChartGrid(p[1], p[0]);
    const south = line => { const out = []; let run = []; for (const p of line) { if (mine(p)) run.push(p); else { if (run.length > 1) out.push(run); run = []; } } if (run.length > 1) out.push(run); return out; };
    for (const line of BT.brk || []) for (const seg of south(line)) { breaks.addLayer(L.polyline(ll(seg), { renderer: canvasR, color: '#ffffff', weight: 4.5, opacity: .7, interactive: false }));
      breaks.addLayer(L.polyline(ll(seg), { renderer: canvasR, color: '#ff3d9a', weight: 2.4, opacity: 1, interactive: false })); }
    for (const g of BT.iso || []) for (const line of g.lines) for (const seg of south(line)) iso.addLayer(L.polyline(ll(seg), { renderer: canvasR, color: '#fff', weight: Number.isInteger(g.f) ? 1.4 : .8, opacity: .75, interactive: false }));
  }
  for (const g of D.contFm) for (const line of g.lines) {
    const fifty = g.label === 50;
    fm.addLayer(L.polyline(ll(line), { renderer: canvasR, color: fifty && S.preset === 'rockfish' ? '#ffb020' : '#13283f', weight: fifty && S.preset === 'rockfish' ? 2.6 : 1, opacity: fifty && S.preset === 'rockfish' ? .95 : .55, dashArray: g.label >= 500 ? '4 4' : null, interactive: false }));
  }
}

let mkZ = -1;
const markZ = () => { const z = map.getZoom(); return z >= 13 ? 2 : z >= 11 ? 1 : 0; };
const pinsOff = new Map(); let pinSig = '';   // the built-in spots drawn gray, and the fish and reserve map they were drawn for
const pinState = () => `${areaFish()}|${!!MPAS}|${planDay || ''}`;
let rdArgs = null;   // what the open spot card shows
function pinsForFish() {
  if (!SP || !D || pinSig === pinState()) return;
  buildMarkers(); drawMarks(); renderSpots();
  if (rdArgs && !$('#readout').hidden) showReadout(...rdArgs);   // an open spot card answers for the fish picked now, not the one before
}
function pinRoute(s) {   // a gray pin is never a stop on a route
  const ll = L.latLng(s.lat, s.lon), off = areaIssue(ll, areaFish());
  if (off) toast(`${s.s}: ${off.word.toLowerCase()}, so it isn’t added to the route. ${off.why}`, 6000); else addRoutePt(ll);
}
function buildMarkers() {
  pinSig = pinState(); pinsOff.clear();
  mkZ = markZ(); spotsL.clearLayers();
  for (const s of visibleSpots()) {
    const off = areaIssue(L.latLng(s.lat, s.lon), areaFish());   // closed or unconfirmed: gray, dashed, and the word itself, never the color alone
    const m = L.circleMarker([s.lat, s.lon], off ? { pane: 'marks', radius: 6, color: '#4a525c', weight: 2, dashArray: '3 2', fillColor: '#b4bac1', fillOpacity: .9 }
      : { pane: 'marks', radius: 6, color: '#0b2239', weight: 2, fillColor: '#ffb020', fillOpacity: 1 });
    if (off) pinsOff.set(s.id, off);
    const z = map.getZoom();   // close in, the label adds the depth
    m.bindTooltip(esc(s.s + (off ? ` · ${off.word}` : z >= 13 && s.dep ? ` · ${s.dep}` : '')), { className: 'lbl', direction: 'right', offset: [8, 0], permanent: z >= 11 });
    m.on('click', e => { L.DomEvent.stopPropagation(e); if (measuring) { pinRoute(s); return; } showReadout(L.latLng(s.lat, s.lon), s); });
    spotsL.addLayer(m);
  }
}
function buildBuoyTags() {   // on their own: redrawing the spot pins for another fish or the reserve map must not move these to the end of the map's labels
  buoysL.clearLayers();
  for (const b of D.buoys.filter(b => b.f24 != null)) {
    const m = L.marker([b.lat, b.lon], { pane: 'tags', icon: L.divIcon({ className: '', html: `<div class="buoytag">${b.f24.toFixed(1)}°</div>`, iconSize: [42, 20], iconAnchor: [21, 10] }) });
    m.on('click', e => { L.DomEvent.stopPropagation(e); showReadout(L.latLng(b.lat, b.lon), null, b); });
    buoysL.addLayer(m);
  }
}
const visibleSpots = () => SP.spots.filter(s => CFG.showPrivateSpots || !s.private);

// ---------- stretch the color scale to what's on screen ----------
function computeRange() {
  if (!D) return;
  const b = map.getBounds(), gE = G.lon0 + G.res * (G.nx - 1), bj = !!BT && dayIdx == null && (b.getSouth() < G.lat0 || b.getEast() > gE) && b.getSouth() < BT.top && b.getNorth() > BT.lat0 && b.getWest() < BT.east && b.getEast() > BT.lon0;   // Baja on screen
  const lo0 = bj ? Math.min(D.range[0], BT.range[0]) : D.range[0], hi0 = bj ? Math.max(D.range[1], BT.range[1]) : D.range[1];
  if (!S.stretch) { range = [Math.floor(lo0), Math.ceil(hi0)]; return; }
  const vals = [], st = bj ? Math.min(BT.res, Math.max(G.res, (b.getNorth() - b.getSouth()) / 24)) : G.res;   // (with Baja on screen, one spacing for both maps, so neither counts for more; closer than Baja's own when zoomed in)
  for (let lat = Math.max(b.getSouth(), G.lat0); lat <= Math.min(b.getNorth(), G.lat0 + G.res * (G.ny - 1)); lat += st) {
    for (let lon = Math.max(b.getWest(), G.lon0); lon <= Math.min(b.getEast(), G.lon0 + G.res * (G.nx - 1)); lon += st) { const v = temp(lat, lon); if (v != null) vals.push(v); }
  }
  if (bj) for (let lat = Math.max(b.getSouth(), BT.lat0); lat <= Math.min(b.getNorth(), BT.top); lat += st)
    for (let lon = Math.max(b.getWest(), BT.lon0); lon <= Math.min(b.getEast(), BT.east); lon += st) { if (inChartGrid(lat, lon)) continue; const v = BT.f(lat, lon); if (v != null) vals.push(v); }
  range = fitRange(vals) || [Math.floor(lo0), Math.ceil(hi0)];
}
// the colors fit to a set of temperatures: the 2nd to the 98th percentile, out to the half degree, at least 2°F (null: too few to fit).
// The Temps map's rule for what's on screen, and Home's picture's (home.js), so the two never disagree.
function fitRange(vals) {
  if (vals.length < 12) return null;
  vals.sort((a, b) => a - b);
  let lo = vals[Math.floor(vals.length * .02)], hi = vals[Math.ceil(vals.length * .98) - 1];
  lo = Math.floor(lo * 2) / 2; hi = Math.ceil(hi * 2) / 2; if (hi - lo < 2) { const m = (hi + lo) / 2; lo = m - 1; hi = m + 1; }
  return [lo, hi];
}
function legend() {
  const el = $('#legend'), parts = [];
  if (S.mode === 'wind' && W) parts.push(wxLegend());
  if (D && D.chl && S.mode === 'temps' && S.ov === 'chl') { const [a, b] = D.chl.range; parts.push(`<div class="sc"><div class="lt">Water color, mg/m³ chlorophyll</div><div class="bar" style="background:${cssRamp(CHL)}"></div><div class="ends"><span>${(10 ** a).toFixed(2)} clear</span><span>${(10 ** b).toFixed(1)} green</span></div></div>`); }
  else if (D && S.mode === 'temps' && S.ov === 'temp') parts.push(`<div class="sc"><div class="lt">Water temperature, °F${tempsBlend() && dayIdx == null ? ' · blend, no sharp map' : ''}${dayIdx != null && HIST ? ` · <b>${lab(HIST.days[dayIdx].day)}</b>` : ''}</div><div class="bar" style="background:${cssRamp(SST)}"></div><div class="ends"><span>${range[0].toFixed(1)}</span><span>${range[1].toFixed(1)}</span></div></div>`);
  if (D && S.mode === 'temps' && S.ov === 'temp' && S.tBand) parts.push(`<div class="lg"><i style="background:#fff;border-color:#0b2239"></i>bright = ${Math.min(S.tMin, S.tMax)}–${Math.max(S.tMin, S.tMax)}°F</div>`);
  const lo = Math.min(S.dMin, S.dMax), hi = Math.max(S.dMin, S.dMax);
  if (S.mode === 'gray' && S.tone === 'bands') parts.push(`<div class="sc"><div class="lt">Depth, feet</div><div class="bar" style="background:linear-gradient(90deg, ${DSHADE.map((b, i) => `rgb(${b[1]},${b[2]},${b[3]}) ${i * 12.5}% ${(i + 1) * 12.5}%`).join(',')})"></div>${[0, 1].map(r => `<div class="ticks t2">${DSHADE.slice(0, -1).map((b, i) => i % 2 === r ? `<span style="left:${(i + 1) * 12.5}%">${b[0]}</span>` : '').join('')}</div>`).join('')}${map.getZoom() < 9 ? '<div class="fine">Zoom in for the depth colors.</div>' : ''}</div>`);
  if (reliefOn()) { const pos = d => ((Lf(d) - Lf(0)) / (Lf(4800) - Lf(0)) * 100).toFixed(1);   // the ramp itself always fills the bar
    let ticks;
    const top = RFIT && RFIT.hi < 1500 ? 900 : 4800, bp = d => ((Lf(d) - Lf(0)) / (Lf(top) - Lf(0)) * 100).toFixed(1);   // a close-in fit uses the ramp up to mid blue
    if (RFIT) { const fp = d => (Lf(d) - Lf(RFIT.lo)) / (Lf(RFIT.hi) - Lf(RFIT.lo)) * 100; ticks = [[RFIT.lo, 0]];
      for (const v of NICE) if (v > RFIT.lo && v < RFIT.hi && fp(v) - ticks[ticks.length - 1][1] >= 11 && 100 - fp(v) >= 11) ticks.push([v, fp(v)]);
      ticks.push([RFIT.hi, 100]); ticks = ticks.map(([v, q]) => [v, q.toFixed(1)]); }
    else ticks = RELIEF_TICKS.slice(1).map(v => [v, pos(v)]);
    parts.push(`<div class="sc"><div class="lt">Depth, feet${RFIT ? (detailStatus ? ' · adjusted scale' : ' · fit to view') : ''}</div><div class="bar" style="background:linear-gradient(90deg, ${RELIEF_RAMP.map(r => `rgb(${r[1]},${r[2]},${r[3]}) ${bp(r[0])}%`).join(',')})"></div>${[0, 1].map(r => `<div class="ticks t2">${ticks.map(([v, q], i) => i % 2 === r ? `<span class="${+q <= 0 ? 'st' : +q >= 99 ? 'en' : ''}" style="left:${q}%">${v.toLocaleString('en-US')}</span>` : '').join('')}</div>`).join('')}${map.getZoom() < 9 ? '<div class="fine">Zoom in for detail.</div>' : ''}${S.dShallow ? `<div class="fine"><b class="shh"></b>red hash: under ${S.dShallowFt} ft</div>` : ''}</div>`); }
  const wx = S.mode === 'wind';   // Wind view hides the fishing layers, so their lines leave the key too
  if (S.dBand && !wx) parts.push(`<div class="lg"><i style="background:${S.mode === 'temps' ? '#c8ff00' : 'rgba(196,255,24,.75)'}"></i>${lo}–${hi} ft${S.mode === 'temps' ? ' (edges)' : ''}</div>`);
  if (S.dShallow && S.mode !== 'temps' && !wx && !reliefOn()) parts.push(`<div class="lg"><i style="background:rgba(255,64,40,.75)"></i>under ${S.dShallowFt} ft</div>`);
  if (S.high && S.mode !== 'temps' && !wx && map.getZoom() >= 11) parts.push(`<div class="lg"><i class="hsi">▲</i>high spot: top depth ▲ rise</div>`);
  if (S.steep && S.mode !== 'temps' && !wx && map.getZoom() >= 13) parts.push(`<div class="lg"><i style="background:rgba(176,48,255,.6)"></i>steep edge or drop-off</div>`);
  if (S.hard && S.mode !== 'temps' && !wx) {
    const z = map.getZoom(), inState = ROCK && z >= 9 && ROCK.box.intersects(map.getBounds());
    if (inState) parts.push(`<div class="lg"><i style="background:rgba(255,106,0,.7)"></i>rock: the state’s seafloor map${z >= 13 ? '; rough texture beyond it' : ''}</div>`);
    else if (z >= 13) parts.push(`<div class="lg"><i style="background:rgba(255,106,0,.7)"></i>rough bottom: rock, reef or ledges</div>`);
  }
  if (BOT && btOn()) { const v = map.getBounds(), inState = !!ROCK && ROCK.box.intersects(v);
    parts.push(`<div class="lg btk"><i style="background:${BT_COL.sand}"></i><span>NOAA &amp; USGS bottom samples</span></div>`);
    if (inState) parts.push(`<div class="lg btk"><i class="rk"></i><span>rock · <em>sand/mud</em>: state map</span></div>`);
    const more = [kelpInView() ? `<span class="it"><i class="eel kmat" style="background-image:url(${KELPP.url})"></i>kelp now (satellite)</span>` : '',
      BOT.kp.some(p => v.contains([p[0], p[1]])) || BOT.kelp.some(k => v.intersects(k.bb)) ? '<span class="it"><span class="kg old in"><i class="ic ic-leaf" aria-hidden="true"></i></span> charted kelp</span>' : '',
      BOT.grass.some(g => v.intersects(g.bb)) ? `<span class="it"><i class="eel" style="background-image:url(${GRASS.url})"></i>eelgrass</span>` : ''].filter(Boolean);
    if (more.length) parts.push(`<div class="lg btk wrap">${more.join('')}</div>`); }
  if (S.mpa && !wx && MPAS) { const v = map.getBounds(), seen = nt => MPAS.areas.some(a => a.bb && !!a.noTake === nt && v.intersects(a.bb));   // each color only when it's on screen
    if (seen(true)) parts.push('<div class="lg"><i style="background:rgba(214,31,69,.35);border-color:#d61f45"></i>red: no fishing</div>');
    if (seen(false)) parts.push('<div class="lg"><i style="background:rgba(123,47,247,.25);border:1px dashed #7b2ff7"></i>purple: limited fishing</div>'); }
  if (S.wind && S.mode !== 'wind') parts.push(`<div class="lg cur">Wind, kn: <b class="w0">■</b>&lt;10 <b class="w1">■</b>10–15 <b class="w2">■</b>15–20 <b class="w3">■</b>20+ · 6′ = seas</div>`);
  if (curShown() !== 'off' && fcAhead()) parts.push(`<div class="lg cur">Current <b>forecast</b> for ${esc(fcDay(frameTime(fcAhead())))} (<b class="hollow">△</b> not measured): <b style="color:#4cc3ff">▲</b>&lt;.5 <b style="color:#ffd23f">▲</b>.5–.8 <b style="color:#ff7a3d">▲</b>.8+ kn</div>`);
  else if (curShown() !== 'off') parts.push(`<div class="lg cur">Current ${curDepthOn() ? `at ${curDepthOn()} ft ` : ''}${curShown() === 'now' ? 'now' : '24 h avg'}${curDepthOn() ? ' <span class="nw">(<b class="hollow">△</b> model)</span>' : ''}: <b style="color:#4cc3ff">▲</b>&lt;.5 <b style="color:#ffd23f">▲</b>.5–.8 <b style="color:#ff7a3d">▲</b>.8+ kn${(curModel() || (BC && map.getBounds().getSouth() < 31)) && !curDepthOn() ? ' · <b class="hollow">△</b> model, out past the radar' : ''}</div>`);
  if (curShown() !== 'off' && !curDepthOn()) {
    const which = fcAhead() ? 'forecast' : curShown();
    const gaps = RADAR_NAMES.map(name => {
      const g = (fcAhead() ? FC : C)?.G.find(x => x.name === name);
      const issue = gridIssue(g, which) || (fcAhead() && !forecastCovers(g, frameTime(fcAhead()), Date.now()) ? 'out of range' : '');
      return issue ? `${name} ${issue}` : '';
    }).filter(Boolean);
    parts.push('<div class="lg cur">Blank water ≠ calm. Tap to check.</div>');
    if (gaps.length) parts.push(`<div class="lg cur" role="status">${esc(gaps.join(' · '))}</div>`);
  }
  if (reliefOn() && detailStatus && parts.length) {
    parts[0] = parts[0].replace(/<\/div>$/, '<div class="bottomStatus" role="status">' + esc(detailStatus) + '</div></div>');
  }
  detailCheck();
  const sc = parts.length && parts[0].startsWith('<div class="sc">');   // folded, a color scale stays: the colors need their numbers
  el.innerHTML = parts.join('') + (parts.length && !(S.legMini && sc) ? `<div class="legtog" aria-hidden="true">${S.legMini ? '▸ tap for the key' : '▾ tap to fold'}</div>` : '');
  el.hidden = !parts.length; el.classList.toggle('mini', !!S.legMini); el.classList.toggle('hassc', !!sc);
  el.setAttribute('aria-label', S.legMini ? 'Map key, folded. Tap to open.' : 'Map key. Tap to fold.');
  fitLegend();
}
let rt = null;
map.on('moveend', () => { if (!D || !S.stretch || S.ov !== 'temp') return; clearTimeout(rt); rt = setTimeout(() => { const o = range.join(); computeRange(); if (range.join() !== o) { water.redraw(); legend(); } }, 250); });
map.on('zoomend', () => { if (D && markZ() !== mkZ) buildMarkers(); if ((S.tone === 'bands' || S.tone === 'relief') && S.mode === 'gray') { reliefSync(); legend(); } });   // spot markers: only when their labels change (v0.10.1)
map.on('moveend', () => { if (reliefOn() && (S.rfit || RFIT)) fitSoon(); });

// ---------- apply settings ----------
let depthSig = '', curSig = '', tbSig = '', tagSig = null, cynSig = null;
function apply() {
  if (S.mode !== 'wind' && wxF != null) { wxStop(); wxF = null; wxRO(); }   // an hour picked in Wind stays in Wind
  rdFresh();
  if (!!S.cvd !== palNow) palApply();   // the color-blind safe setting changed
  if (LAND && S.preset !== landPre) { landPre = S.preset; drawLandings(); renderLand(); }   // the landings' map labels follow the target fish
  const rp = map.getPane('relief'), sat = S.mode === 'sat', wx = S.mode === 'wind';
  // Wind view is about the weather: the bottom goes a quiet gray so the colors read true against the key, and the fishing
  // layers step aside (the crosshair box and a tap on the water still give depth, temperature and current)
  rp.classList.toggle('gray', S.tone === 'gray' && !sat && !wx); rp.classList.toggle('dark', S.tone === 'dark' && !sat && !wx);
  rp.classList.toggle('wx', wx && S.tone !== 'dark'); rp.classList.toggle('wxd', wx && S.tone === 'dark');
  if (sat && !map.hasLayer(satL)) satL.addTo(map); if (!sat && map.hasLayer(satL)) map.removeLayer(satL);
  const wantLand = S.mode === 'gray' && S.landPhoto !== false && S.tone !== 'dark';   // Bottom view: photos on land from zoom 13
  if (wantLand && !map.hasLayer(landL)) landL.addTo(map); if (!wantLand && map.hasLayer(landL)) map.removeLayer(landL);
  if (wantLand && landL.getContainer()) landL.getContainer().style.filter = S.tone === 'gray' ? 'grayscale(1) brightness(1.15)' : 'brightness(1.18) saturate(1.1)';   // the chart is multiplied over them
  rp.style.setProperty('--c', S.contrast);
  const cp = map.getPane('chart'), over = S.mode !== 'chart';
  cp.classList.toggle('blend', over && (S.tone !== 'dark' || sat)); cp.classList.toggle('blend-dark', over && S.tone === 'dark' && !sat);
  const showRelief = S.mode !== 'chart'; reliefSync();
  if (showRelief && !map.hasLayer(relief)) relief.addTo(map); if (!showRelief && map.hasLayer(relief)) map.removeLayer(relief);
  const cOp = S.mode === 'chart' ? 1 : sat ? S.chartOp * .6 : wx ? S.chartOp * .4 : chartOpNow(); chart.setOpacity(cOp);
  if (cOp > 0 && !map.hasLayer(chart)) chart.addTo(map); if (!(cOp > 0) && map.hasLayer(chart)) map.removeLayer(chart);   // a hidden chart downloads nothing
  const wantWater = S.mode === 'temps' && S.ov !== 'none';
  if (wantWater && !map.hasLayer(water)) water.addTo(map); if (!wantWater && map.hasLayer(water)) map.removeLayer(water);
  water.setOpacity(S.ovOp);
  const tsig = [S.tBand, S.tMin, S.tMax].join(); if (tsig !== tbSig) { tbSig = tsig; if (D && map.hasLayer(water)) water.redraw(); }
  const wantDepth = depthWanted() && !wx, sig = [S.mode === 'sat' ? 'gray' : S.mode, S.tone, S.dBand, S.dMin, S.dMax, S.dShallow, S.dShallowFt, S.dCont, S.hard, S.steep, S.tone === 'bands' && S.mode === 'gray', S.rfit].join();
  if (wantDepth && !map.hasLayer(depthL)) { depthL.addTo(map); depthSig = sig; }
  if (!wantDepth && map.hasLayer(depthL)) map.removeLayer(depthL);
  if (wantDepth && sig !== depthSig) { depthSig = sig; depthL.redraw(); }
  const wantRock = S.hard && !!ROCK && !wx && S.mode !== 'temps';
  if (wantRock && !map.hasLayer(rockL)) rockL.addTo(map); if (!wantRock && map.hasLayer(rockL)) map.removeLayer(rockL);
  refreshTappedCurrent();
  const cm = curShown(), wantCur = cm !== 'off', csig = cm + '@' + curDepthOn() + (fcAhead() ? `+${fcAhead()}:${Math.round(Date.now() / 36e5)}` : '');
  if (wantCur && !map.hasLayer(curL)) { curL.addTo(map); curSig = csig; }
  if (!wantCur && map.hasLayer(curL)) map.removeLayer(curL);
  if (wantCur && csig !== curSig) { curSig = csig; curL.redraw(); }
  $$('#curMode button').forEach(b => b.classList.toggle('on', b.dataset.cur === S.cur));
  const hasDeep = !!(C && C.D && C.D.length); $('#curDepth').hidden = !hasDeep; $('#curDepthNote').hidden = !hasDeep || !curDepthOn();
  if (hasDeep) { $$('#curDepth button, #curPick button[data-depth]').forEach(b => b.classList.toggle('on', +b.dataset.depth === curDepthOn())); $('#curDepthNote').textContent = deepNote(); }
  $$('#curPick button[data-ahead]').forEach(b => { const on = +b.dataset.ahead === fcAhead(); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
  rockL.setOpacity(rockOp()); btSync(); if (!reliefOn() || !S.rfit) { if (RFIT) fitSync(); } else fitSoon();
  $('#btnCur').classList.toggle('on', wantCur); $('#btnCur').setAttribute('aria-pressed', wantCur ? 'true' : 'false');
  const wantWx = S.mode === 'wind';
  if (wantWx && !map.hasLayer(windL)) windL.addTo(map); if (!wantWx && map.hasLayer(windL)) { map.removeLayer(windL); wxStop(); }
  for (const [layer, on] of [[baitL, S.bait && !wx], [countsL, S.counts !== false && !wx], [breaks, S.breaks && S.mode === 'temps'], [iso, S.iso && S.mode === 'temps'], [fm, S.fm && S.mode !== 'chart' && !wx], [spotsL, S.spots && !wx], [buoysL, S.buoys && !wx], [wxL, wxLiveOn()], [structL, S.struct && !wx], [pipeL, pipesWanted()], [mpaL, S.mpa && !wx], [blockL, S.blocks && !wx], [highL, S.high && S.mode !== 'temps' && !wx], [marksL, S.marks && !S.hide], [savedL, S.marks && !S.hide], [catchesL, S.catches && !S.hide]]) {
    if (on && !map.hasLayer(layer)) layer.addTo(map); if (!on && map.hasLayer(layer)) map.removeLayer(layer);
  }
  if (pipesWanted() !== pipeWas) { pipeWas = pipesWanted(); drawPipeLayer(); }
  if (map.hasLayer(spotsL) !== cynSig) { const first = cynSig === null; cynSig = map.hasLayer(spotsL); if (!first) drawPlaces(); }   // a pinned canyon's name comes and goes with its pin
  const tg = S.buoys && !wx; if (tg !== tagSig) { const first = tagSig === null; tagSig = tg; if (!first && wxLiveOn()) drawWx(); if (!first) drawPlaces(); }   // labels move beside or off the temperature tags (town names too: Dec 12)
  $$('#modes button').forEach(b => b.classList.toggle('on', b.dataset.mode === S.mode));
  $$('#tones button').forEach(b => b.classList.toggle('on', b.dataset.tone === S.tone));
  $$('#overlays button').forEach(b => b.classList.toggle('on', b.dataset.ov === S.ov));
  $$('#presets button').forEach(b => b.classList.toggle('on', b.dataset.preset === S.preset));
  $$('#dCont button').forEach(b => b.classList.toggle('on', b.dataset.c === String(S.dCont)));
  $$('#dQuick button').forEach(b => b.classList.toggle('on', S.dBand && b.dataset.r === `${S.dMin},${S.dMax}`));
  $('#contrast').value = S.contrast; $('#contrastOut').textContent = `${(+S.contrast).toFixed(1)}×`;
  { const co = chartOpNow(); $('#chartOp').value = co; $('#chartOpOut').textContent = `${Math.round(co * 100)}%`; }
  $('#ovOp').value = S.ovOp; $('#ovOpOut').textContent = `${Math.round(S.ovOp * 100)}%`;
  $('#stretch').checked = S.stretch;
  for (const [id, k] of [['lBreaks', 'breaks'], ['lIso', 'iso'], ['lFm', 'fm'], ['lSpots', 'spots'], ['lBuoys', 'buoys'], ['lWind', 'wind'], ['lBait', 'bait'], ['lCounts', 'counts'], ['lPlaces', 'places'], ['lCrew', 'crew'], ['lLand', 'landPhoto'], ['lStruct', 'struct'], ['lMpa', 'mpa'], ['lBlocks', 'blocks'], ['dHard', 'hard'], ['lBtype', 'btype'], ['lFit', 'rfit'], ['lCvd', 'cvd'], ['lHigh', 'high'], ['lSteep', 'steep'], ['lMarks', 'marks'], ['lCatches', 'catches'], ['dBand', 'dBand'], ['dShallow', 'dShallow'], ['tBand', 'tBand']]) $('#' + id).checked = S[k];
  for (const k of ['dMin', 'dMax', 'dShallowFt', 'tMin', 'tMax']) if (document.activeElement !== $('#' + k)) $('#' + k).value = S[k];
  for (const b of ['#hideBtn', '#hideBtn2']) $(b).textContent = S.hide ? 'Show my stuff' : 'Hide my stuff';
  $('#btnCross').classList.toggle('on', S.cross); crossEl.hidden = hudEl.hidden = !S.cross;
  { const tp = $('#tip'), txt = tipText(S.preset); setIc(tp, txt); if (/CDFW/.test(txt)) tp.insertAdjacentHTML('beforeend', ' ' + cdfwLink(txt)); }
  if (dayIdx != null && !(S.mode === 'temps' && S.ov === 'temp')) setDay(null); else dayUI();
  wxUI(); botUI(); optsUI(); legend(); save(); hud(); scheduleHighSpots();
}
// Limits from CDFW's Southern Region summary (checked Dec 2026); the dated ones switch to a reminder when the season ends.
// When CDFW posts the 2027 depth limits (due before Apr 1, 2027), update together: GF_OPEN, NO_GF (the federal rule lets one cowcod and one yelloweye
// be kept in December 2027), shelfMin and the FISH legalMin on Rockfish, Vermilion rockfish, Bocaccio and Lingcod; and salmonRule/SALMON_SET once the
// April 2027 salmon seasons are set.
// v0.18.4: the app said "check CDFW" in a dozen places and linked to none of them
const CDFW_REGS = 'https://wildlife.ca.gov/Fishing/Ocean/Regulations/Fishing-Map/Southern', CDFW_GF = 'https://wildlife.ca.gov/Fishing/Ocean/Regulations/Groundfish-Summary', CDFW_MPA = 'https://wildlife.ca.gov/OceanSportfishMap', CDFW_GEA = 'https://wildlife.ca.gov/Conservation/Marine/GroundfishExclusionAreas';
const cdfwLink = (txt, label = 'CDFW’s current rules') => `<a href="${/rockfish|lingcod|groundfish/i.test(txt) ? CDFW_GF : CDFW_REGS}" target="_blank" rel="noopener noreferrer">${label}</a>`;
const inSeason2026 = (d = new Date()) => d <= new Date('2026-12-31T23:59:59-08:00');   // d: the day being fished (the plan can look past New Year)
const rockRule = d => inSeason2026(d)
  ? 'CDFW, through Dec 31: shelf rockfish (vermilion, bocaccio and others) and lingcod only seaward of the 50 fm boundary line. Nearshore rockfish (gopher, copper, kelp, grass, calico, treefish and others), cabezon and greenlings are closed. The yellow 50 fm line here is a depth contour, not the legal line, which is a set of waypoints.'
  : gfNext(d);
// Sheephead, 14 CCR 28.26: closed to boats Jan 1 through the last day of February every year; 2 fish, 12 in. Not tied to a year.
const sheepClosed = (d = new Date()) => +laParts(d).month <= 2;
const SHEEP_CLOSED = 'The boat-based sheephead season is closed Jan 1 through the last day of February. It reopens Mar 1 (shore anglers and divers can fish year-round).';
const sheepRule = d => sheepClosed(d) ? `CDFW: ${SHEEP_CLOSED} 2 fish, 12 in minimum.` : 'CDFW: 2 fish, 12 in minimum. Open to boat anglers Mar 1 through Dec 31 (shore anglers and divers year-round).';
const CHECK = 'Limits change: check CDFW before keeping fish.';
// Southern Management Area, Oct 1–Dec 31, 2026: shelf rockfish and lingcod only seaward of the 50 fm line, nearshore closed (CDFW groundfish summary).
const shelfMin = after => inSeason2026() ? 300 : after;   // where the deep-reef presets start: the 50 fm rule while it's in force, the fish's own depth after
// After 2026 (added Dec 9, 2026). Boats are closed Jan 1–Mar 31 south of Point Conception: NOAA's 2027–28 groundfish rule (91 FR, Nov 30, 2026,
// 50 CFR 660.360(c)(3)) and CDFW's standing season agree. From Apr 1 the season is open, but CDFW had not posted 2027 depth limits for state waters
// when this was written, so the text says to check. Bag numbers are the ones in both the federal rule and CDFW's summary.
const gfClosed = (d = new Date()) => !inSeason2026(d) && +laParts(d).month <= 3;
const GF_CLOSED = 'Boat-based fishing for rockfish, cabezon, greenlings and lingcod is closed Jan 1 through Mar 31 south of Point Conception. It reopens Apr 1 (shore anglers and spear divers can fish year-round). For cabezon and greenlings, federal rules changed Jan 1, 2027 and California’s may follow: check CDFW.';
const GF_OPEN = 'The boat season for rockfish and lingcod opened Apr 1. This year’s depth limits aren’t in the app: check CDFW’s groundfish page before the trip. Bag: 10 rockfish, cabezon and greenlings in total, with no more than 2 vermilion, 2 canary and 1 copper; 2 lingcod, 22 in minimum.';
// Checked twice Dec 22, 2026: rockfish and lingcod are closed to boats Jan 1 to Mar 31, 2027 under NOAA's final rule (FR 2026-24262) and the state rule in force
// (14 CCR 27.45), and both open them at all depths Apr 1 to Jun 30. The federal rule opens cabezon and greenlings on Jan 1; the state's still closes them, and its
// matching rule is pending: recheck CDFW right before Jan 1. Until that rule is final the state's 50 fm limits return Jul 1, and this app doesn't have them, so from
// Jul 1 these fish read as unconfirmed and the Plan suggests no spots for them. Once it's final, correct GF_OPEN and the FISH legalMin and set this to true.
const GF_JUL_2027_CONFIRMED = false;
const gfUnconfirmed = (d = new Date()) => !inSeason2026(d) && !GF_JUL_2027_CONFIRMED && +laParts(d).month >= 7;
const GF_UNCONFIRMED = '2027 rules unconfirmed from Jul 1. California’s depth limits for the second half of the year aren’t settled, so this app can’t say where rockfish and lingcod may be kept on this date. Before fishing for them, check CDFW’s groundfish page.';
const gfNext = (d = new Date()) => gfUnconfirmed(d) ? `${GF_UNCONFIRMED} ${NO_GF}` : gfClosed(d) ? GF_CLOSED : `${GF_OPEN} ${NO_GF}`;   // the never-keep fish and the descending device don't expire with the year
const NO_GF = 'Bronzespotted rockfish, cowcod, quillback and yelloweye can never be kept, and CDFW requires a descending device for taking rockfish and lingcod from a boat.';
const LINE50 = 'The yellow 50 fm line here is a depth contour, not the legal line, which is a set of waypoints.';
const verRule = d => inSeason2026(d) ? `CDFW, through Dec 31: vermilion only seaward of the 50 fm boundary line, and no more than 2 vermilion (sunset rockfish count as vermilion) in the 10-fish rockfish bag. ${LINE50} ${NO_GF}` : gfNext(d);
const bocRule = d => inSeason2026(d) ? `CDFW, through Dec 31: bocaccio only seaward of the 50 fm boundary line. They count in the 10-fish rockfish bag, with no separate limit. ${LINE50} ${NO_GF}` : gfNext(d);
const lingRule = d => inSeason2026(d) ? `CDFW: 2 lingcod, 22 in minimum. Through Dec 31, boats may keep them only seaward of the 50 fm boundary line. ${LINE50} CDFW requires a descending device for taking rockfish and lingcod from a boat.` : gfNext(d);
// ocean salmon: the 2026 season is over; 2027's comes out of the March–April 2027 PFMC meetings
const SALMON_SET = new Date('2027-04-01T00:00:00-07:00');
const salmonRule = (d = new Date()) => d < SALMON_SET
  ? 'CDFW: the 2026 ocean salmon season is over. The 2027 season is set at the March and April 2027 PFMC meetings. In 2026, south of Pigeon Point, it was 2 salmon a day, 20 in minimum, no coho.'
  : 'CDFW sets ocean salmon seasons every spring: check the open dates and limits before the trip. Coho can never be kept.';
const REG = {   // CDFW's ocean sport-fishing rules (checked Dec 2026)
  bsb: 'CDFW: take is prohibited. Black (giant) sea bass are protected: release every one right away.',
  coho: 'CDFW: coho (silver) salmon may not be taken or kept anywhere in California. Release them.',
  bays: 'CDFW: 5 bass combined (spotted bay, calico and barred sand bass, with no more than 4 barred sand bass), 14 in minimum (10 in alternate length).',
  bonefish: 'CDFW has no bonefish rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.',
  striper: 'CDFW, south of Point Conception: 2 striped bass, no minimum size (18 in minimum north of it), open all year.',
  whitefish: 'CDFW: 10 ocean whitefish within the 20-fish general bag, no size limit, open all year at all depths.',
  sculpin: 'CDFW, south of Point Conception: 5 sculpin (California scorpionfish), no size limit, open all year at all depths, except inside Groundfish Exclusion Areas such as The 43. Fillets must keep all of their skin. From a boat you must carry a descending device: sculpin are federal groundfish.',   // CDFW Southern Region page, 14 CCR 28.54; descending device: 14 CCR 27.20 and 1.91 (Groundfish Summary page), checked Dec 10, 2026
  skipjack: 'CDFW: no limit on skipjack tuna, and no size limit.',
  // v0.22.0 (review): the headline fish had no rule line. CDFW Southern Region page (updated Nov 2, 2026) for halibut, yellowtail and bass; 14 CCR 28.38 for tunas; 27.60(a) for the general bag
  halibut: 'CDFW: 5 fish south of Point Sur, 22 in minimum (total length). Open all year.',
  yellowtail: 'CDFW: 10 fish; 24 in fork length minimum, except up to 5 under 24 in may be kept. Open all year.',
  sandbass: 'CDFW: no more than 4 barred sand bass within the 5-bass combined limit (calico, barred sand and spotted bay bass); 14 in minimum (10 in alternate length).',
  yellowfin: 'CDFW: 10 yellowfin per day, counted in the 20-fish general limit. Tunas are open all year.',
  bluefin: 'CDFW: 2 bluefin per day, on top of the 20-fish general limit. Tunas are open all year.',
  albacore: 'CDFW: south of Point Conception, 10 albacore per person, on top of the 20-fish general limit.',
  dorado: 'CDFW has no dorado rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.',
  wahoo: 'CDFW has no wahoo rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.',   // 14 CCR 27.60(a): "No more than 20 finfish in combination of all species with not more than 10 of any one species"; wahoo named nowhere in 27.60 (wildlife.ca.gov/Fishing/Ocean/Regulations/Sport-Fishing/General-Ocean-Fishing-Regs, page updated Jan 2, 2025; read Dec 13, 2026)
  bonito: 'CDFW: 10 bonito; 24 in fork length (or 5 lb) minimum, except up to 5 smaller may be kept.',
  swordfish: 'CDFW: 2 swordfish, no size limit, open all year.',   // 14 CCR 28.38(c) and 27.60(b), checked Dec 9, 2026
  trigger: 'CDFW has no triggerfish rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.',
  barracuda: 'CDFW: 10 barracuda within the 20-fish general bag; 28 in minimum (17 in alternate length).',
  opah: 'CDFW has no opah rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.',
};
const NO_KEEP = { 'Black sea bass': 'Black (giant) sea bass are protected in California: catch and release only.', 'Coho salmon': 'Coho (silver) salmon can’t be kept anywhere in California: release them.' };
// lobster season: 6 PM on the Friday before the first Wednesday in October, through the first Wednesday after March 15
const lobsterRule = () => {   // v0.18.4: in Pacific time whatever zone the phone is set to (both ends of the season fall in daylight time, UTC-7)
  const now = new Date(), md = d => new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: TZ }).format(d);
  const wedFrom = (yr, m, day) => { const d = new Date(Date.UTC(yr, m, day)); while (d.getUTCDay() !== 3) d.setUTCDate(d.getUTCDate() + 1); return d; };
  const opener = yr => new Date(Date.UTC(yr, 9, wedFrom(yr, 9, 1).getUTCDate() - 5, 18 + 7));   // 6 PM on the Friday before the first Wednesday in October
  const closer = yr => new Date(Date.UTC(yr, 2, wedFrom(yr, 2, 16).getUTCDate(), 23 + 7, 59, 59));   // the end of the first Wednesday after March 15
  const lp = laParts(now), y = +lp.month >= 7 ? +lp.year : +lp.year - 1, open = opener(y), close = closer(y + 1);
  if (now >= open && now <= close) return `CDFW: season open through ${md(close)}. 7 lobster per person, 3¼ in carapace minimum, report card required; check hoop nets at least every 2 hours. No take in marine reserves.`;
  return `CDFW: lobster season is closed. It opens at 6 PM on ${md(now < open ? open : opener(y + 1))}.`;
};
// a tip that points at the pink break lines says when there are none: a chart without NOAA's sharp map draws no breaks (review, Dec 13)
const tipText = k => { const t = TIPS[k] ? TIPS[k]() : ''; return tempsBlend() && /pink lines/i.test(t) ? `⚠️ No pink lines today: NOAA’s sharp satellite map hasn’t downloaded, so temperature breaks aren’t drawn. ${t}` : t; };
const gfTip = () => gfUnconfirmed() ? '2027 rules unconfirmed. The green depths are where these fish live, not where fishing is allowed. ' : '';
const TIPS = {
  offshore: () => 'Pink lines are temperature breaks that showed up in the newest satellite maps. Tap anywhere for the temperature, depth and distance.',
  yellowtail: () => 'Green marks 150–300 ft, where local yellowtail hold on deep structure. Look for high spots, ridges and steep edges in the relief, then yo-yo iron or drop live squid. Flip to Temps to find the warmest water and breaks nearby.\nCDFW: 10 fish; 24 in fork length minimum, except up to 5 under 24 in may be kept. ' + CHECK,
  wsb: () => 'Green marks 30–120 ft. Work kelp edges and squid beds, best at night and first light. Turn up “Chart on top” to see the chart’s kelp symbols.\nCDFW: 3 fish (only 1 from Mar 15 to Jun 15 south of Point Conception); 28 in minimum. ' + CHECK,
  calico: () => 'Green marks 20–80 ft. Look for the chart’s kelp symbols and rough, blotchy reef texture in the relief; fish the edges and the kelp line.\nCDFW: 5 bass combined (calico, barred sand and spotted bay bass), 14 in minimum. ' + CHECK,
  sandbass: () => 'Green marks 40–120 ft. Fish where smooth sand meets reef or artificial-reef texture: the edges hold bait and bass, and summer spawning schools stack on the flats.\nCDFW: no more than 4 barred sand bass within the 5-bass combined limit, 14 in minimum. ' + CHECK,
  halibut: () => 'Green marks 20–80 ft, with fine contours from NOAA’s survey. Smooth gray reads as sand or mud and grainy or blotchy texture as rock and reef: drift the sand edges next to structure.\nCDFW: 5 fish south of Point Sur, 22 in minimum. ' + CHECK,
  sheephead: () => 'Green marks 30–150 ft. Sheephead live on rocky reef: look for blotchy, rough texture with hard shadow edges in the relief.\n' + sheepRule() + ' ' + CHECK,
  bluefin: () => 'Bright water is 61–67°F; the rest is dimmed. Bluefin push along temperature breaks (pink lines) and current edges, and over high spots like the 43, the 182, the 302, the Butterfly Bank, Tanner and Cortes. Look where the bright water meets a break or a bank, and watch for birds, foamers and sonar marks.\nCDFW: 2 bluefin per day (6 in possession on trips of 3 days or more), on top of the 20-fish general limit. ' + CHECK,
  yellowfin: () => 'Bright water is 68–76°F; the rest is dimmed. Yellowfin like warm blue water, often offshore and to the south: work breaks, kelp paddies and porpoise schools in the bright water.\nCDFW: 10 yellowfin per day, counted in the 20-fish general limit. ' + CHECK,
  albacore: () => 'Bright water is 60–65°F; the rest is dimmed. Albacore run offshore in cool, clean blue water: look along temperature breaks (pink lines) and current edges, often far outside the islands and around Tanner, Cortes and the outer banks. Troll feathers and cedar plugs at 6–8 kn, then switch to live bait on a stop.\nCDFW: south of Point Conception, 10 albacore per person, on top of the 20-fish general limit. ' + CHECK,
  marlin: () => 'Bright water is 68–75°F; the rest is dimmed. Striped marlin show on warm breaks and around high spots and banks like the 9 Mile, the 43, the 182 and the back sides of Catalina and San Clemente Island, mostly late summer and fall. Watch for birds, bait balls and tailing fish; troll lures at 7–9 kn or pitch live bait to a sighted fish.\nCDFW: 1 marlin per person (striped, blue or black), no size limit; many anglers release them. ' + CHECK,
  wahoo: () => 'Bright water is 72–80°F, the warmest water on the map. Wahoo are rare north of the border except in very warm years; most bite off Baja around islands, high spots and kelp paddies. Troll fast (12–16 kn) on wire leaders: they cut monofilament.\nCDFW has no wahoo-specific rule, so the general limit applies: 10 per person within the 20-fish general bag. South of the border, a Mexican license and Mexican rules apply. ' + CHECK,
  swordfish: () => 'Green marks bottom 1,000–2,500 ft: the slopes of banks, ridges, seamounts and canyon walls where daytime swordfish feed. By day they hold deep, mostly 700–1,400 ft, so deep-drop a bait to about 650–1,200 ft along those edges (calm days are easiest); at night they come up toward the surface. The local bite runs July through December and peaks in September. Flip to Temps for breaks over the deep edges.\nCDFW: 2 swordfish, no size limit, open all year. ' + CHECK,
  lobster: () => 'Green marks 15–80 ft. Set hoop nets on rocky reef edges, boulder fields and kelp edges (rough, blotchy texture in the relief), and along jetties; most lobster are caught at night.\n' + lobsterRule() + ' ' + CHECK,
  rockfish: () => `${gfTip()}Green marks ${inSeason2026() ? '300–600 ft (50–100 fm)' : '100–600 ft'}. Every rockfish except vermilion and bocaccio, which have their own buttons. Reefs, ridges and high spots stand out as rough texture with hard light and shadow edges.\n` + rockRule() + (inSeason2026() ? ' ' + NO_GF : ''),
  vermilion: () => `${gfTip()}Green marks ${shelfMin(150)}–600 ft. Vermilion (and their deeper twin, sunset rockfish) live on high, rocky relief: pinnacles, ridges and boulder piles, which show as ▲ high spots and rough texture. The big ones are mostly deeper than 100 ft. Drop right on the structure.\n` + verRule(),
  bocaccio: () => `${gfTip()}Green marks ${shelfMin(250)}–800 ft. Adult bocaccio live on rocky reefs, banks and oil-platform bases from about 130 to 980 ft, and often hold a little off the bottom. The biggest are usually the deepest.\n` + bocRule(),
  lingcod: () => `${gfTip()}Green marks ${shelfMin(100)}–600 ft. Lingcod lie on rocky reefs, ledges and pinnacles: work the edges of the structure close to the bottom with a big live bait, a heavy swimbait or a jig.\n` + lingRule(),
  blackseabass: () => 'Green marks 30–150 ft. Black (giant) sea bass hold on the edges of rocky reef next to kelp, and gather there to spawn from late spring through summer. Some move off the reef over sand to feed on spawning squid.\n' + REG.bsb + ' ' + CHECK,
  whitefish: () => 'Green marks 60–300 ft. Ocean whitefish feed over rocky reef and the sand and gravel next to it, around the islands, the Coronados and offshore reefs. Fish close to the bottom with squid or small strip baits.\n' + REG.whitefish + ' ' + CHECK,
  triggerfish: () => 'Green marks 15–120 ft. Finescale triggerfish are a warm-water reef fish, common off Baja but uncommon here except in warm years. Look on rocky reef and kelp edges next to sand. Use small, strong hooks: they pick baits apart.\n' + REG.trigger + ' ' + CHECK,
  barracuda: () => 'Bright water is 62–72°F; the rest is dimmed. Barracuda school along the coast, the kelp beds and the islands as the water warms in spring and summer: look for that warm water near shore, and watch for birds and bait.\n' + REG.barracuda + ' ' + CHECK,
  opah: () => 'Bright water is 60–68°F; the rest is dimmed. That’s where the offshore tuna boats work, and opah are rare, prized catches on those trips: mostly at dawn and dusk, often on a heavy jig fished 200–300 ft down near breaks and banks.\n' + REG.opah + ' ' + CHECK,
  spottedbass: () => 'Green marks 3–30 ft. Spotted bay bass live in the bays and harbors (San Diego Bay, Mission Bay, Newport, Alamitos and others): work eelgrass flats, channel edges, docks, pilings and rock piles, best on a moving tide.\n' + REG.bays + ' ' + CHECK,
  bonefish: () => 'Green marks 1–15 ft. California bonefish cruise the shallow mud and sand flats of San Diego Bay (the back of the south bay especially) and Mission Bay, all year. Fish the flats and channel edges as the tide comes in; ghost shrimp is the bait.\n' + REG.bonefish + ' ' + CHECK,
  stripedbass: () => 'Green marks 3–30 ft. Striped bass are rare in SoCal salt water: most live from San Francisco Bay to Monterey and in inland lakes. Down here a few turn up in the surf, bays and harbors most years.\n' + REG.striper + ' ' + CHECK,
  chinook: () => 'Bright water is 50–56°F, the coldest water on the map; the rest is dimmed. Chinook salmon are uncommon south of Point Conception (the main ocean fishery is from Monterey north). If they show, look in the coldest water near bait.\n' + salmonRule() + ' ' + CHECK,
  coho: () => 'Bright water is 50–56°F, the coldest water on the map; the rest is dimmed. Coho (silver) salmon are rare this far south.\n' + REG.coho,
  chart: () => 'NOAA’s nautical chart with soundings, depth contours, hazards and kelp. Not for navigation.',
  rocks: () => 'Zoom in close. ▲ marks high spots (rock piles, pinnacles and humps: the top’s depth and how far it rises), purple shades steep edges and drop-offs, and orange shading marks rough bottom (likely rock, reef or boulders) where NOAA’s survey is detailed, mostly inside 3 nm; smooth gray is usually sand or mud. With Bottom type on, words show NOAA’s bottom samples (sand, mud, gravel, rock, shells). ⚓ wrecks (red = dangerous), ◆ artificial reefs, dots are rocks and obstructions. Red areas are no-fishing reserves.',
};
const species = (dMin, dMax, contrast, chartOp, fmOn) => ({ mode: 'gray', contrast, chartOp, fm: fmOn, dBand: true, dMin, dMax, dShallow: false, dCont: 'auto', tBand: false });
const tuna = (tMin, tMax) => ({ mode: 'temps', contrast: 1.2, chartOp: .15, ov: 'temp', ovOp: .85, breaks: true, fm: true, dBand: false, dShallow: false, dCont: 'auto', cur: 'now', tBand: true, tMin, tMax, stretch: false });
const PRESETS = {
  offshore: { mode: 'temps', contrast: 1.2, chartOp: .15, ov: 'temp', ovOp: .82, breaks: true, fm: true, dBand: false, dShallow: false, dCont: 'auto', cur: 'now', tBand: false, stretch: true },
  yellowtail: species(150, 300, 1.9, .5, true),
  wsb: species(30, 120, 1.7, .65, false),
  calico: species(20, 80, 1.9, .7, false),
  sandbass: species(40, 120, 1.8, .55, false),
  halibut: species(20, 80, 1.8, .55, false),
  sheephead: species(30, 150, 2.1, .55, false),
  get rockfish() { return species(shelfMin(100), 600, 2.0, .5, true); },   // getters: the deep-reef bands follow the 50 fm rule while it's in force
  get vermilion() { return species(shelfMin(150), 600, 2.0, .5, true); },
  get bocaccio() { return species(shelfMin(250), 800, 2.0, .45, true); },
  get lingcod() { return species(shelfMin(100), 600, 2.0, .5, true); },
  blackseabass: species(30, 150, 2.0, .6, false),
  whitefish: species(60, 300, 1.9, .55, false),
  triggerfish: species(15, 120, 2.0, .6, false),
  spottedbass: species(3, 30, 1.8, .7, false),
  bonefish: species(1, 15, 1.8, .7, false),
  stripedbass: species(3, 30, 1.8, .6, false),
  lobster: species(15, 80, 2.1, .6, false),
  swordfish: species(1000, 2500, 1.8, .4, true),
  barracuda: tuna(62, 72),
  opah: tuna(60, 68),
  chinook: tuna(50, 56),
  coho: tuna(50, 56),
  bluefin: tuna(61, 67),
  yellowfin: tuna(68, 76),
  albacore: tuna(60, 65),
  marlin: tuna(68, 75),
  wahoo: tuna(72, 80),
  chart: { mode: 'chart', dBand: false, dShallow: false, cur: 'off', tBand: false },
  rocks: { mode: 'gray', contrast: 1.9, chartOp: .45, dBand: false, dShallow: false, dCont: 'auto', cur: 'off', tBand: false, hard: true, struct: true, mpa: true, high: true, steep: true },
};
function setPreset(p) {
  Object.assign(S, PRESETS[p], { preset: p });
  if (p === 'rocks') { loadStruct(); loadMpa(); if (map.getZoom() < 13) toast('Orange is rock. Near shore it’s the state’s seafloor map; zoom in close for the bottom texture farther out.', 4500); }
  if (D) buildLines();
  if (PRESETS[p].dBand && map.getZoom() < 11) toast('Zoom in on a reef, bank or kelp line to read the bottom.');
  apply(); if (D) { computeRange(); water.redraw(); legend(); }
}

// ---------- tap readout ----------
// Privacy: depths come from NOAA map tiles (the same image squares any online map loads for the area on screen).
// The app never sends an exact point anywhere, so a tap, mark or catch can't be pinned down from a server log.
let tapMarker = null;
const TYPES = { pin: ['📍', 'Mark'], fish: ['🐟', 'Fish'], reef: ['🪨', 'Reef or rock'], wreck: ['⚓', 'Wreck'], kelp: ['🌿', 'Kelp'], bottom: ['🐚', 'Bottom note'], bait: ['🦑', 'Bait'], hazard: ['⚠️', 'Hazard'] };
// what's on the bottom at a mark, in the angler's own words: the things no public map has (mussel and clam beds, grass).
// Kept with the mark on this phone; it goes to someone else only when the mark is shared.
const BTAGS = { sand: 'Sand', mud: 'Mud', gravel: 'Gravel', rock: 'Rock', boulders: 'Boulders', shells: 'Shells', mussels: 'Mussels', clams: 'Clams', kelp: 'Kelp', eelgrass: 'Eelgrass', surfgrass: 'Surfgrass' };
const btagList = v => (Array.isArray(v) ? v : typeof v === 'string' ? v.split(',') : []).map(k => String(k).trim().toLowerCase()).filter((k, i, a) => BTAGS[k] && a.indexOf(k) === i).slice(0, 6);
const btagTxt = m => btagList(m && m.bot).map(k => BTAGS[k]).join(', ');
function splitBot(note) {   // "Bottom: Mussels, Rock. the rest" (how this app writes it into GPX and KML) back into tags and the note
  const mt = /^\s*Bottom:\s*([A-Za-z ,]+?)\s*(?:\.|$)\s*/.exec(note || ''); if (!mt) return { bot: [], note: note || '' };
  const bot = btagList(mt[1].split(',')); return bot.length ? { bot, note: (note || '').slice(mt[0].length) } : { bot: [], note: note || '' };
}
const markDesc = m => [btagTxt(m) && `Bottom: ${btagTxt(m)}.`, m.note].filter(Boolean).join(' ');
const SYM = { pin: 'Waypoint', fish: 'Fishing Area', reef: 'Reef', wreck: 'Shipwreck', kelp: 'Kelp', bottom: 'Waypoint', bait: 'Bait', hazard: 'Danger Area' };
// the bottom line in the readout: what's there up front; where each word came from only under More
function botSet(el) {   // refresh the readout's bottom line as more data loads; a row with nothing to say hides until More
  const b = bottomAt(L.latLng(+el.dataset.lat, +el.dataset.lon)); el.innerHTML = botHtml(b);
  for (const e of [el, el.previousElementSibling]) if (e) e.classList.toggle('xr', !b);
}
const botHtml = b => (b || '—').split(' · ').map(p => { const i = p.search(/ \(|, on the |; /); return i > 0 ? `${esc(p.slice(0, i))}<span class="fine">${esc(p.slice(i))}</span>` : esc(p); }).join(' · ');
function sampleLabel(s) {
  if(s.near)return `nearby · ${s.km.toFixed(2)} km from the selected point`;
  return Number.isFinite(s.support)?`direct · ${Math.floor(s.support*100+1e-8)}% grid support`:'direct';
}
function forecastLabel(f) {
  if (f.baja) return 'Navy drift model · daily average';
  const mode=f.variant==='wind'?'with wind':f.variant==='mixed'?'mixed wind support':'without wind';
  const minutes=Math.round(f.lead*60);
  return `${f.g} forecast · ${sampleLabel(f)} · ${mode} · origin ${radarStamp.format(f.origin)} · lead ${Math.floor(minutes/60)} h${minutes%60?' '+minutes%60+' min':''}`;
}
function currentAtTap(ll) {
  const lat = ll.lat, lon = ll.lng, bay = bayAt(lat, lon);
  if (bay) return `<strong>Bay: tide sets the flow</strong><div class="fine">Inside ${esc(bay.n)} the tide moves the water. Coastal radar is outside the bay.</div>`;
  if (onLand(lat,lon)) return '<div>On land · tap a point on the water.</div>';
  const parts = [], h = curShown() !== 'off' ? fcAhead() : 0;
  if (h) {
    const target = frameTime(h), f = fcAt(lat, lon, target), projected = curDesc(f);
    parts.push(`<div><b>Map forecast +${h} h · ${esc(radarStamp.format(target))}</b></div>`);
    parts.push(projected ? `<div>${esc(projected.word==='Slack'?'Weak or slack (under 0.1 kn)':curLine(projected))} · ${esc(forecastLabel(f))}</div>` : '<div>No forecast here at this hour.</div>');
    if(projected&&!f.baja){
      const score=Safety.score(FC,f);
      parts.push(`<div class="fine">${score==null?'No matching direction score for this sample.':score+'% direction agreement for this sample type.'}</div>`);
    }
    const offshore = FC?.G.find(g => g.name === '6 km');
    if (!forecastCovers(offshore, target, Date.now())) parts.push(`<div>No 6 km forecast · ${esc(gridIssue(offshore, 'forecast') || 'out of range')}</div>`);
  }
  const n = curAt(lat, lon), daily = curAt(lat, lon, 'day');
  const observed = curDesc(n), average = curDesc(daily);
  if (observed) {
    const weak=observed.word==='Slack';
    const measured=n.allZero && !n.model && !n.baja && !n.near;
    const value=weak ? (measured ? 'Measured zero · 0 kn' : 'Weak or slack · Under 0.1 kn') : curLine(observed);
    parts.push(`<div><strong>${n.model || n.baja ? 'Model estimate' : 'Observed current'} · ${esc(value)}</strong></div>`);
    if(weak)parts.push('<div class="fine">No reliable direction at this speed.</div>');
    parts.push(`<div class="fine">${esc(n.baja ? bajaCurNote() : observationLabel(n))}</div>`);
  } else parts.push('<div>No radar reading here.</div><div class="fine">Flow is unknown. Blank water does not mean slack.</div>');
  if (!observed || (!n.baja && (n.model || RADAR_NAMES.some(name => gridIssue(C?.G.find(g => g.name === name))))))
    parts.push(`<div>Radar grids · ${esc(gridSummary())}</div>`);
  if (average && !daily.baja) parts.push(`<div class="fine">24-hour average (not a live reading) · ${esc(curShort(average))} · ${esc(observationLabel(daily, 'day'))}</div>`);
  if(!h)parts.push(fcStrip(lat, lon));
  return parts.join('');
}
function refreshTappedCurrent() {
  const el = $('#rdCur');
  if (el && tapMarker && !$('#readout').hidden) {
    const html = currentAtTap(tapMarker.getLatLng());
    if (el.innerHTML !== html) el.innerHTML = html;
  }
}
// ---------- the short spot panel (spec: "Less covering the map", step 1): name or position, depth and distance; any note that matters; water, wind and seas ----------
// a built-in spot's note stays in view when it names a danger or a rule; a note someone wrote (a mark, a shared spot) always does
const RD_DANGER = /keep the boat clear|within a few feet of the surface|can come shallower|Mind the posted|inside the .* reserves/;
const rdWarns = spot => !!(spot.hazard || RD_DANGER.test(spot.note || ''));   // these stay under More too, once
const markSpot = m => { const bt = btagTxt(m); return { n: m.name || 'Mark', s: m.name || 'Mark', mine: true, hazard: m.type === 'hazard', note: [bt && `Bottom: ${bt} (your note)`, m.note].filter(Boolean).join(' · ') }; };   // the same words from the map, the Plan and its left-out list
function rdNote(spot) {
  if (!spot) return '';
  const note = spot.note || '';
  if (rdWarns(spot)) return `<div class="mxrow haz"><i class="ic ic-alert" aria-hidden="true"></i> ${spot.hazard ? `<strong>Hazard</strong>${note ? ': ' : ''}` : ''}${note ? `<span class="snote">${esc(note)}</span>` : ''}</div>`;
  return note && !spot.id && !spot.found ? `<div class="snote sh">${esc(note)}</div>` : '';
}
const rdTitle = (ll, spot, buoy) => spot ? emo(esc(spot.n)) : esc(buoy ? `Buoy ${buoy.id}` : gps(ll));
const rdDeep = (ft, rough) => ft == null ? 'Depth —' : ft <= 0 ? (rough ? 'Maybe land' : 'On land') : `Depth ${rough ? '≈' : ''}${Math.round(ft).toLocaleString('en-US')} ft`;
function rdDist() {   // from the boat while its position is fresh, else from the port; always says which
  const el = $('#rdFar'); if (!el || !rdArgs) return;
  const boat = lastFix && Date.now() - lastFix.t < 120000, port = SP.ports[S.port], from = boat ? lastFix.ll : port ? L.latLng(port.lat, port.lon) : null;
  el.textContent = from ? `${nmBetween(from, rdArgs[0]).toFixed(1)} nm from ${boat ? 'the boat' : 'port'}` : '';
}
let rdLand = false, rdSure = false, rdHtml = '', rdOldHtml = '';
function rdFresh() {   // the three numbers again: the forecast arrived, or its hour moved on
  const el = $('#rdNums'), ll = rdArgs && rdArgs[0]; if (!el || !ll || $('#readout').hidden) return;
  const t = temp ? temp(ll.lat, ll.lng) : null, html = rdNums(ll, t), old = rdOldNote(ll, t);
  if (html !== rdHtml) el.innerHTML = rdHtml = html; if (old !== rdOldHtml) $('#rdOld').innerHTML = rdOldHtml = old;
}
setInterval(() => { if (!$('#readout').hidden) { rdDist(); rdFresh(); } }, 15000);
const wxEnded = () => !!W && W.T[W.T.length - 1] < Date.now() - 3 * 36e5;   // the forecast saved on this phone doesn't reach now, whatever hour is picked
function rdOldNote(ll, t) {   // old data says so without a tap, and under More too
  const p = W ? wxPoint(ll, wxFrame()) : null, out = [], now = dayIdx == null && t != null, baja = now && bajaTempHere(ll.lat, ll.lng), k = now && !baja ? tempsLook() : null, bd = baja ? daysSince(BT.day) : 0, end = W ? W.T[W.T.length - 1] : 0;
  if (k && k.late) out.push(`Water temperature is from ${k.words}.`); else if (bd >= 3) out.push(`Water temperature is from ${lab(BT.day)}, ${daysOld(bd)}.`);
  if (p && wxEnded()) out.push(`The wind and seas forecast on this phone ended ${fmtStamp.format(end)}, ${nOf(Math.max(1, Math.round((Date.now() - end) / 864e5)), 'day')} ago. Update with a signal.`);
  return out.length ? `<div class="mxrow old"><i class="ic ic-alert" aria-hidden="true"></i> ${esc(out.join(' '))}</div>` : '';
}
function rdNums(ll, t) {   // three numbers, each under its name; the water's date, and that wind and seas are a forecast, stay with them
  const p = W ? wxPoint(ll, wxFrame()) : null, hist = dayIdx != null && HIST, k = hist ? null : tempsLook(), baja = !hist && bajaTempHere(ll.lat, ll.lng), day = hist ? lab(HIST.days[dayIdx].day) : baja ? lab(BT.day) : k ? lab(k.day) : '';
  const seas = p && p.seas != null && !rdSure ? (p.seas < 1 ? 'under 1' : p.seas.toFixed(p.seas < 3 ? 1 : 0)) : null, gust = p && p.gust != null && p.gust > p.kt + 2 ? Math.round(p.gust) : null;
  const age = baja ? daysSince(BT.day) : k ? k.days : 0, at = W ? W.T[wxFrame()] : 0, made = W ? Date.parse(W.built) : NaN, b = rdArgs && rdArgs[2], bt = b && b.t ? Date.parse(b.t) : NaN, also = p ? [gust ? `gusts ${gust} kn` : '', !rdSure && p.per != null && p.per < 7 && p.seas >= 3 ? 'seas short and steep' : '', p.storm ? 'thunderstorms possible' : '', ['', 'patchy fog', 'areas of fog', 'widespread fog'][p.fog] || '', p.rain != null && p.rain >= 20 ? `${p.rain}% rain` : ''].filter(Boolean) : [];
  const when = [b && b.f != null ? `Buoy read ${b.f.toFixed(1)}°F${Number.isFinite(bt) ? ` ${fmtStamp.format(bt)}` : ''}` : '', t != null && !hist && age > 0 && !(baja ? age >= 3 : k && k.late) ? `Water ${daysOld(age)}` : '', p ? `<span class="ws">Wind and seas: </span><span class="wn">wind </span>forecast ${[`for ${Math.abs(at - Date.now()) > 6 * 864e5 ? fmtStamp.format(at) : wxWhen(at)}`, Date.now() - made > 12 * 36e5 ? `made ${fmtStamp.format(made)}` : '', ...also].filter(Boolean).join(', ')}` : W ? 'No wind forecast here' : 'No wind forecast on this phone yet'].filter(Boolean);
  return `<div class="nm"><span>${rdLand ? 'Nearest water' : `${b ? 'Chart' : 'Water'}${t != null && !hist ? ' est.' : ''}`}${t != null && day ? `, ${esc(day)}` : ''}<b>${t != null ? t.toFixed(1) + '°F' : '—'}</b></span><span>Wind${p && p.kt >= 1 ? ` from ${fromDir(p.dir)}` : ''}<b>${!p ? '—' : p.kt < 1 ? 'Calm' : `${Math.round(p.kt)} kn`}</b></span><span>Seas<b>${seas == null ? '—' : `${seas} ft${p.per != null ? `<small> at ${Math.round(p.per)} s</small>` : ''}`}</b></span></div>
    <div id="rdWhen">${when.join(' · ')}</div>`;
}
function rdAll(open) {   // everything, or short again
  const r = $('#readout'), m = r.querySelector('#rdMore'); if (r.hidden || !m) return;
  r.classList.toggle('brief', !open); r.scrollTop = 0; m.textContent = open ? 'Less ▴' : 'More ▾';
  for (const b of [m, r.querySelector('#rdName')]) b.setAttribute('aria-expanded', open);
  if (open) wxReadoutWire(r);   // the wind strip scrolls to its hour only once it shows
  rdAside(); if (!rdHeld) rdInSight();
}
function rdAside() {   // the button strip steps aside while a spot is open; on small phones, and under everything, the map views too
  const r = $('#readout'), b = document.body.classList; b.toggle('spot-open', !r.hidden); b.toggle('spot-all', !r.hidden && !r.classList.contains('brief'));
  if (r.hidden && b.contains('homeon') && !$('#hud').hidden) fitLegend();   // the key's height, measured again now that it shows
}
new MutationObserver(rdAside).observe($('#readout'), { attributes: true, attributeFilter: ['hidden'] });
// a list or the Plan moves the map as it opens the spot, a phone turns, a note arrives: look again, unless they've since moved the map themselves
let rdHeld = false, rdWatch = 0, rdTries = 0;
map.on('dragstart', () => { rdHeld = true; });
map.on('zoomstart', () => { if (Date.now() > rdWatch) rdHeld = true; });   // a pinch or a double tap is theirs too
map.on('moveend', () => { if (!rdHeld && Date.now() < rdWatch && rdTries-- > 0) rdInSight(); });   // twice at most: at the map's edge it would only be pushed back
map.on('resize', () => { if (!rdHeld) setTimeout(rdInSight, 60); });
if (window.ResizeObserver) new ResizeObserver(() => { if (!rdHeld) rdInSight(); }).observe($('#readout'));
function rdInSight() {   // move the map only when the tapped spot is under a panel or off the screen
  const r = $('#readout'); if (r.hidden || !tapMarker || placing) return;
  if (map._animatingZoom) { map.once('zoomend', () => setTimeout(rdInSight, 0)); return; }
  const w = innerWidth, h = innerHeight, M = 16, at = map.getContainer().getBoundingClientRect(), p = map.latLngToContainerPoint(tapMarker.getLatLng()).add([at.left, at.top]), wide = w >= 900;
  const over = ['#top', '#navbar', '#modes', '#legend', '#tools', '#hud', '#readout', ...(wide ? ['#sheet'] : [])].map(q => $(q)).filter(e => e && e.getClientRects().length).map(e => e.getBoundingClientRect());
  const clear = (x, y) => x >= M && x <= w - M && y >= M && y <= h - M && !over.some(b => x > b.left - M && x < b.right + M && y > b.top - M && y < b.bottom + M);
  if (clear(p.x, p.y)) return;
  // the nearest clear place to where it was tapped, so the map moves as little as it can
  let best = null, far = Infinity;
  for (let y = M; y <= h - M; y += 6) for (let x = M; x <= w - M; x += 12) { const d = Math.hypot(x - p.x, (y - p.y)); if (d < far && clear(x, y)) { far = d; best = [x, y]; } }
  if (best) map.panBy([p.x - best[0], p.y - best[1]], { animate: !matchMedia('(prefers-reduced-motion: reduce)').matches, duration: .3 });
}
{ let y0 = null, x0 = 0;   // a swipe up on the short panel shows everything
  const r = $('#readout');
  r.addEventListener('touchstart', e => { const t = e.touches[0]; y0 = e.touches.length === 1 && r.classList.contains('brief') && r.scrollTop + r.clientHeight >= r.scrollHeight - 2 ? t.clientY : null; x0 = t.clientX; }, { passive: true });
  r.addEventListener('touchend', e => { const t = e.changedTouches[0], up = y0 == null ? 0 : y0 - t.clientY; y0 = null; if (up > 28 && up > Math.abs(t.clientX - x0) * 1.5) rdAll(true); }, { passive: true });
}
function showReadout(ll, spot = null, buoy = null) {
  const r = $('#readout'), same = !r.hidden && !!rdArgs && rdArgs[0] === ll, all = same && !r.classList.contains('brief'), down = all ? r.scrollTop : 0; baitClose(); rdArgs = [ll, spot, buoy];   // same: an open panel drawn again (another fish picked), so the map stays put
  const pinOff = spot?.id && areaIssue(ll, areaFish());   // a built-in spot that's closed or unconfirmed gets no directions
  if (tapMarker) map.removeLayer(tapMarker);
  tapMarker = L.circleMarker(ll, { pane: 'marks', radius: 7, color: '#fff', weight: 3, fillColor: '#ff3d9a', fillOpacity: 1, interactive: false }).addTo(map);
  const t = temp ? temp(ll.lat, ll.lng) : null, c = chlNow ? chlNow(ll.lat, ll.lng) : null;
  const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null;
  const cls = v => v < .12 ? 'clear blue' : v < .25 ? 'blue-green' : v < .6 ? 'green' : 'dirty green';
  const ageI = c != null && chlAge ? chlAge[Math.round((ll.lat - G.lat0) / G.res) * G.nx + Math.round((ll.lng - G.lon0) / G.res)] : -1;
  const ftNow = depthAt(ll), dCoarse = depth ? depth(ll.lat, ll.lng) : null;
  rdSure = ftNow != null && ftNow <= 0; rdLand = rdSure || (ftNow === undefined && dCoarse != null && dCoarse <= 0);   // sure: the survey says land, not only the rough chart
  const depthHtml = ftNow !== undefined ? `<strong>${ftText(ftNow)}</strong> <span class="fine">${depthSrcUsgs(ll) ? 'USGS 1 m survey' : 'NOAA depth survey'}</span>`
    : `${dCoarse == null ? '—' : '≈' + ftText(dCoarse * 3.28084)} <span class="fine">coarse grid, checking NOAA…</span>`;
  r.innerHTML = `
    <div class="pos"><button class="rdname" type="button" id="rdName" aria-expanded="false"><b class="sh${spot || buoy ? '' : ' at'}">${rdTitle(ll, spot, buoy)}</b><span class="lg">${esc(gps(ll))}</span></button><span class="rdsub sh" id="rdSub"><span id="rdDeep">${rdDeep(ftNow !== undefined ? ftNow : dCoarse == null ? null : dCoarse * 3.28084, ftNow === undefined)}</span><span id="rdFar" aria-live="off"></span></span><button class="x" type="button" aria-label="Close">×</button></div>
    ${rdNote(spot)}
    ${(() => { const x = STORMS.length ? stormConeAt(ll) : null; return x ? `<div class="mxrow storm"><i class="ic ic-storm" aria-hidden="true"></i> <strong>Inside ${esc(stormTitle(x))}’s forecast cone</strong><span class="fine">: NHC expects its center to pass within this area in the next 5 days. Plan › Today has the advisory.</span></div>` : ''; })()}
    ${inMexico(ll) ? '<div class="mxrow"><i class="ic ic-flag" aria-hidden="true"></i> <strong>Mexican waters</strong><span class="fine">: you need a Mexican fishing license and a boat permit (CONAPESCA); Mexican rules apply, not California’s.</span></div>' : ''}
    ${areaRow(ll, spot)}
    ${(() => { if (!MPAS) { loadMpa(); return '<div class="mparow"><i class="ic ic-alert" aria-hidden="true"></i> The reserve map hasn’t loaded, so this spot isn’t checked against the reserves.</div>'; }
      const a = mpaAt(ll), all = a && !a.noTake ? areasAt(ll) : [a];   // the closure around Anacapa and the conservation area under it each have a rule: both show
      return a ? `<div class="mparow ${a.noTake ? 'nt' : ''}">${a.noTake ? '<i class="ic ic-ban" aria-hidden="true"></i>' : '<i class="ic ic-alert" aria-hidden="true"></i>'} ${all.map(x => `Inside <strong>${esc(x.name)}</strong>: ${esc(x.rule)}${x.rule.endsWith('.') ? '' : '.'}`).join('<br>')} These boundaries are CDFW’s as of Jan 1, 2019 and aren’t the legal lines: check <a href="${CDFW_MPA}" target="_blank" rel="noopener noreferrer">CDFW’s map</a>.</div>` : ''; })()}
    <div id="rdOld">${rdOldHtml = rdOldNote(ll, t)}</div>
    <div class="sh" id="rdNums">${rdHtml = rdNums(ll, t)}</div>
    ${spot ? `<div class="lg"><strong>${emo(esc(spot.n))}</strong>${spot.dep ? ` · ${esc(spot.dep)}` : ''}${spot.note && !rdWarns(spot) ? `<span class="snote">${esc(spot.note)}</span>` : ''}${spot.approx ? '<span class="fine snote">≈ This mark gets you to the area. Use your sounder for the exact spot.</span>' : ''}</div>` : ''}
    ${buoy ? `<div class="lg"><strong>Buoy ${esc(buoy.id)}</strong> · ${esc(buoy.name)} · latest ${buoy.f != null ? buoy.f.toFixed(1) + '°F' : '—'}<span class="fine">, 24-hour average ${buoy.f24 != null ? buoy.f24.toFixed(1) + '°F' : '—'}</span></div>` : ''}
    ${S.mode === 'wind' ? wxReadout(ll) : ''}
    <dl>
      <dt>Depth</dt><dd id="rdDepth">${depthHtml}</dd>
      <dt>Water</dt><dd id="rdWater"><span class="big">${t != null ? t.toFixed(1) + '°F' : '—'}</span>${t != null ? ` <span class="rdday">${esc(tapDay(ll))}</span>` : ''} <span class="fine">${dayIdx != null && HIST ? `on the ${esc(lab(HIST.days[dayIdx].day))} map (satellite where clear)` : bajaTempHere(ll.lat, ll.lng) ? `${esc(bajaSrc())} for ${esc(lab(BT.day))}; no buoy this far south to check it${Math.abs(bajaTieAt(ll.lat, ll.lng)) >= .3 ? `; eased ${bajaTieAt(ll.lat, ll.lng) > 0 ? 'up' : 'down'} ${Math.abs(bajaTieAt(ll.lat, ll.lng)).toFixed(1)}°F to meet the buoy-tuned chart at the border` : ''}` : tempsBlend() ? `NASA’s blend tuned to the buoys through ${esc(D.headline.buoyEnd)}; no sharp map today, so it’s smoother than usual` : `best guess, buoys through ${esc(D ? D.headline.buoyEnd : '')}`}</span></dd>
      <dt>Current</dt><dd id="rdCur">${currentAtTap(ll)}</dd>
      ${C && C.D && C.D.length ? (() => { const rows = C.D.map(g => { const d = curDesc(curAtDepth(ll.lat, ll.lng, g.depthFt, 'now')); return d ? `${g.depthFt} ft ${curShort({ ...d, model: false })}` : null; }).filter(Boolean);
        return rows.length ? `<dt class="xr">Below</dt><dd id="rdCurDeep" class="xr">${esc(rows.join(' · '))}<br><span class="fine">NOAA’s ocean model, not measured. ${esc(deepNote().split('. ')[1] || '')}</span></dd>` : ''; })() : ''}
      ${S.mode !== 'wind' ? wxReadout(ll) : ''}
      ${(() => { const b = bottomAt(ll); return b ? `<dt>Bottom</dt><dd id="rdBottom" data-lat="${ll.lat}" data-lon="${ll.lng}">${botHtml(b)}</dd>` : ''; })()}
      ${c != null ? `<dt>Color</dt><dd id="rdColor"><strong>${cls(10 ** c)}</strong><span class="fine"> · ${(10 ** c).toFixed(2)} mg/m³${ageI >= 0 && D.chl ? ` · seen ${esc(chlDay(ageI))}` : ''}</span></dd>` : '<dt class="xr">Color</dt><dd id="rdColor" class="xr">cloud or no reading</dd>'}
      ${pp ? `<dt>From</dt><dd>${nmBetween(pp, ll).toFixed(1)} nm at ${brg3(bearing(pp, ll))}°T from ${esc(port.n)}</dd>` : ''}
      ${(() => { const b = blockAt(ll); return b ? `<dt class="xr">Block</dt><dd class="xr">CDFW ${b.id}${/Mexic/.test(b.where) ? ' · Mexican waters' : ''}</dd>` : ''; })()}
    </dl>
    <div class="row">${pinOff ? '' : '<button class="btn go" type="button" id="goIt"><i class="ic ic-go" aria-hidden="true"></i> Go to</button>'}<button class="btn" type="button" id="markIt">Mark it</button><button class="btn ghost xb" type="button" id="copyIt">Copy GPS</button>${pinOff ? '' : '<button class="btn ghost xb" type="button" id="routeIt">Route here</button>'}${crewApi() ? `<button class="btn ghost xb" type="button" id="crewIt"><i class="ic ic-groups" aria-hidden="true"></i> ${TELL}</button>` : ''}<button class="btn ghost xb" type="button" id="logIt"><i class="ic ic-fishing" aria-hidden="true"></i> Log catch</button><button class="btn ghost xb" type="button" id="obsIt"><i class="ic ic-eye" aria-hidden="true"></i> Log conditions</button><button class="btn ghost" type="button" id="rdMore" aria-expanded="false">More ▾</button></div>
    <div class="types"><span>Save as</span>${Object.entries(TYPES).filter(([k]) => k !== 'pin').map(([k, v]) => `<button type="button" data-type="${k}" aria-label="Save as ${v[1]}" title="${v[1]}">${emo(v[0])}</button>`).join('')}</div>`;
  r.classList.add('brief'); r.hidden = false; r.scrollTop = 0; rdDist(); rdAside(); wxReadoutWire(r);   // short first: the notes and the numbers; all the rest under More, the name or a swipe up
  r.querySelector('#rdMore').onclick = r.querySelector('#rdName').onclick = () => rdAll(r.classList.contains('brief'));
  if (all) { const held = rdHeld; rdHeld = true; rdAll(true); rdHeld = held; r.scrollTop = down; }   // someone reading keeps their place
  if (!same) { rdHeld = false; rdTries = 2; rdWatch = Date.now() + 1500; rdInSight(); }
  const close = () => { r.hidden = true; if (tapMarker) { map.removeLayer(tapMarker); tapMarker = null; } };
  r.querySelector('.x').onclick = close;
  r.querySelector('#markIt').onclick = () => openSpotForm(ll, 'where you tapped', spot ? spot.s : '');
  if (!pinOff) r.querySelector('#goIt').onclick = () => startNav(ll, spot ? spot.s : (buoy ? `Buoy ${buoy.id}` : ''));
  r.querySelector('#copyIt').onclick = () => copy(`${ll.lat.toFixed(5)}, ${ll.lng.toFixed(5)}  (${gps(ll)})`);
  if (!pinOff) r.querySelector('#routeIt').onclick = () => { close(); startMeasure(); if (pp) addRoutePt(pp); addRoutePt(ll); };
  r.querySelector('#logIt').onclick = () => { close(); openForm(ll, 'tap'); };
  if (r.querySelector('#crewIt')) r.querySelector('#crewIt').onclick = () => { close(); crewTellCard(ll); };
  r.querySelector('#obsIt').onclick = () => { close(); openForm(ll, 'tap'); form.obs = true; formUI(); };
  r.querySelector('.types').onclick = e => { const b = e.target.closest('button[data-type]'); if (!b) return; if (b.dataset.type === 'bottom') openSpotForm(ll, 'where you tapped', spot ? spot.s : '', 'bottom'); else addMark(ll, spot ? spot.s : '', b.dataset.type); };
  // a tap on land: the temperature grid carries the nearest water's reading inland, and radar and color have nothing there
  function onLand() {
    const w = $('#rdWater'), cu = $('#rdCur'), co = $('#rdColor'); if (!w) return;
    w.innerHTML = t != null ? `<span class="big">${t.toFixed(1)}°F</span> <span class="mut">nearest water (this spot is on land)</span>` : '<span class="mut">on land</span>';
    const dp = $('#rdDeep'); rdLand = rdSure = true; rdFresh(); if (dp) dp.textContent = 'On land';
    if (cu) cu.innerHTML = '<span class="mut">on land</span>'; if (co) co.innerHTML = '<span class="mut">on land</span>';
  }
  if (ftNow != null && ftNow <= 0) onLand();
  if (ftNow === undefined) {
    const mine = () => !!rdArgs && rdArgs[0] === ll && !r.hidden;   // a slow answer for the last tap never lands on this one
    const show = ft => { const el = $('#rdDepth'); if (!mine() || !el) return true; if (ft === undefined) return false; el.innerHTML = `<strong>${ftText(ft)}</strong> <span class="fine">NOAA depth survey</span>`; const dp = $('#rdDeep'); if (dp) dp.textContent = rdDeep(ft); if (ft != null) { rdLand = rdSure = ft <= 0; rdFresh(); } if (ft != null && ft <= 0) onLand(); return true; };
    fetchDepth(ll).then(show).catch(() => false).then(ok => { if (!ok && mine()) { const el = $('#rdDepth .fine'); if (el) el.textContent = 'coarse grid (NOAA depth tiles unavailable right now)'; } });
  }
}
map.on('click', e => {
  if (placing) { placing.move(e.latlng); return; }   // choosing where a catch was: the tap moves the pin
  if (window.innerWidth < 900 && $('#sheet').dataset.state !== 'closed') { setSheet('closed'); return; }   // first tap just closes the panel
  if (measuring) { addRoutePt(e.latlng); return; } showReadout(e.latlng); });
map.on('contextmenu', e => { if (placing) return; openSpotForm(e.latlng, 'where you pressed'); });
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
    const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null, far = pp ? `${nmBetween(pp, ll).toFixed(1)} nm ${brg3(bearing(pp, ll))}°T` : '';
    const inBay = !!bayAt(ll.lat, ll.lng), cd = !inBay && (C || BC) ? curDesc(curAt(ll.lat, ll.lng, 'now')) : null, cur = inBay ? 'Bay: tide sets the flow' : cd ? `Current ${esc(curShort(cd))}${cd.word !== 'Slack' ? ` toward ${cd.comp}` : ''}` : '';
    const w = S.mode === 'wind' ? wxHud(ll) : null;
    hudEl.classList.toggle('wx', !!w);
    if (w) {   // Wind view: the forecast you picked leads, at the slider's time; depth, temperature and current follow in small type
      const ftTxt = ft === undefined ? '…' : ft == null ? '' : ft <= 0 ? 'land' : `${Math.round(ft).toLocaleString('en-US')} ft`;
      hudEl.innerHTML = `<div class="d">${w.big}</div>${w.sub ? `<div class="s">${w.sub}</div>` : ''}`
        + `<div class="s m">${[ftTxt, t != null ? t.toFixed(1) + '°F' : '', far].filter(Boolean).join(' · ')}</div>${cur ? `<div class="s m">${cur}</div>` : ''}<div class="s m">${esc(gpsC(ll))}</div>`;
    } else {
      const dTxt = ft === undefined ? '…' : ft == null ? '—' : ft <= 0 ? 'land' : `${Math.round(ft)} ft <small>${(ft / 6).toFixed(ft < 60 ? 1 : 0)} fm</small>`;
      hudEl.innerHTML = `<div class="d">${dTxt}</div><div class="s">${t != null ? t.toFixed(1) + '°F' : ''}${t != null && far ? ' · ' : ''}${far}</div>`
        + `${cur ? `<div class="s">${cur}</div>` : ''}<div class="s">${esc(gpsC(ll))}</div>`;
    }
    if (ft === undefined) { clearTimeout(hudT); hudT = setTimeout(() => fetchDepth(map.getCenter()).then(() => hud(), () => {}), 350); }
    fitLegend();
  });
}
function fitLegend() {   // a long key stops above the crosshair box (and scrolls) instead of covering it
  const el = $('#legend'), box = $('#hud'); el.style.maxHeight = '';
  if (el.hidden || !S.cross || !box || box.hidden) return;
  const a = el.getBoundingClientRect(), b = box.getBoundingClientRect();
  if (a.right <= b.left || a.left >= b.right || a.bottom <= b.top) return;
  const room = Math.floor(b.top - a.top - 8); if (room >= 44) el.style.maxHeight = room + 'px';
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
$('#rbSpeed').onchange = e => { const v = parseFloat(e.target.value); if (v > 0 && v < 100) { S.speed = v; save(); if (S.planTrip && TRIPS[S.planTrip]) { $('#planRange').value = String(tripNm(S.planTrip)); S.planRange = +$('#planRange').value; save(); } } e.target.value = S.speed; routeBar(); planTripUI(); };
$('#rbSave').onclick = () => {
  if (rpts.length < 2) { toast('Add at least two points first.'); return; }
  if (!naming) { naming = true; $('#rbTotal').innerHTML = `<input type="text" id="rbName" value="${esc(`Route ${routes.length + 1}`)}" aria-label="Route name" style="flex:1;min-height:36px;font-size:16px;padding:0 8px;border-radius:8px;border:1px solid var(--line)">`;
    $('#rbSave').textContent = 'Save route'; const inp = $('#rbName'); inp.focus(); inp.select(); return; }
  const name = ($('#rbName').value || '').trim() || `Route ${routes.length + 1}`, id = Date.now().toString(36);
  routes.push({ id, name, pts: rpts.map(p => [+p.lat.toFixed(6), +p.lng.toFixed(6)]), t: new Date().toISOString() });
  keep('routes', routes); shown.routes.add(id); stopMeasure(); renderMine(); drawSaved(); if (!keepFailed) toast(`Saved ${name}`);
};

// ---------- track recording ----------
let rec = null, wake = null, anchor = store.get('anchor', null);   // anchor: the anchor watch (below), kept so a reload picks it up again
async function wakeOn() { try { if (!wake && 'wakeLock' in navigator && document.visibilityState === 'visible') wake = await navigator.wakeLock.request('screen'); } catch (e) { /* not allowed */ } }
function wakeOff() { if (rec || navTo || anchor) return; try { if (wake) wake.release(); } catch (e) { /* already released */ } wake = null; }   // stays on while recording or navigating
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') { wake = null; if (rec || navTo || anchor) wakeOn(); } });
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
    if (err.code === 1) { stopTrack(true); locHelp('track'); } }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
  rec.tick = setInterval(trackUI, 1000); wakeOn(); trackUI(); userMoved = 0;
  if (lastFix && Date.now() - lastFix.t < 120000) boatFix('track', lastFix.ll, 30, null, null, true);   // the boat shows right away where it was last seen
  toast('Recording. The red arrow is your boat. Keep the app open: the screen stays on.', 4500);
}
function onFix(p) {
  if (!rec) return;
  const c = p.coords, now = Date.now(), ll = L.latLng(c.latitude, c.longitude), kn = c.speed != null && c.speed >= 0 ? c.speed * 1.94384 : null;
  if (c.accuracy <= 300) boatFix('track', ll, c.accuracy, kn, c.heading != null && !Number.isNaN(c.heading) && c.speed > .4 ? c.heading : null, true);   // the boat shows even while the fix is too rough to add to the line
  if (c.accuracy > 60) return;
  const last = rec.pts[rec.pts.length - 1], tsec = Math.round((now - rec.start) / 1000); rec.lastKn = kn;
  if (last) { const d = map.distance([last[0], last[1]], ll); if (d < 8 && tsec - last[2] < 30) return; rec.dist += d / 1852; }
  rec.pts.push([+ll.lat.toFixed(6), +ll.lng.toFixed(6), tsec, kn != null ? +kn.toFixed(1) : null]); lastFix = { ll, t: now };
  rec.line.addLatLng(ll); rec.casing.addLatLng(ll);
  if (rec.pts.length % 5 === 1) store.set('trackLive', { start: rec.start, pts: rec.pts, dist: rec.dist });
  trackUI();
}
function saveTrack(t) {
  const d = new Date(t.start), id = t.start.toString(36);
  const dur = t.pts.length ? t.pts[t.pts.length - 1][2] : 0;
  const tr = { id, name: `Track ${fmtStamp.format(d)}`, start: t.start, pts: t.pts, dist: +t.dist.toFixed(3), dur };
  tracks.push(tr);
  keep('tracks', tracks);
  return tr;
}
function stopTrack(quiet) {
  if (!rec) return;
  navigator.geolocation.clearWatch(rec.watch); clearInterval(rec.tick); const r0 = rec; rec = null; wakeOff(); rec = r0;
  map.removeLayer(rec.line); map.removeLayer(rec.casing); boatDone('track');
  let trSaved = true;   // v0.18.4: if the phone was too full to save it, the copy kept while recording stays, so the track comes back next time
  if (rec.pts.length >= 2) { const tr = saveTrack(rec); trSaved = !keepFailed; shown.tracks.add(tr.id); if (trSaved) toast(`Saved ${tr.name}: ${tr.dist.toFixed(2)} nm`); }
  else if (quiet !== true) toast('Track too short to save.');
  if (trSaved) store.set('trackLive', null); rec = null; $('#recPill').classList.remove('confirm'); trackUI(); renderMine(); drawSaved();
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
const marksCanvas = L.canvas({ pane: 'marks', padding: .2 });
function drawMarks() {
  marksL.clearLayers();
  const many = marks.length > 250;
  marks.forEach(m => {
    const ty = TYPES[m.type] ? m.type : 'pin';
    const off = ty === 'hazard' ? null : areaIssue(L.latLng(m.lat, m.lon), areaFish());   // a hazard is a hazard whatever the fishing rule: it keeps its red
    const mk = many ? L.circleMarker([m.lat, m.lon], { renderer: marksCanvas, radius: 5, color: '#fff', weight: 1.5, fillColor: ty === 'hazard' ? '#d61f45' : off ? '#b4bac1' : '#1d6fe0', fillOpacity: 1 })
      : L.marker([m.lat, m.lon], { pane: 'marks', icon: L.divIcon({ className: '', html: `<div class="mk ${ty}${off ? ' mk-off' : ''}">${TYPES[ty][0]}</div>`, iconSize: [30, 30], iconAnchor: [15, 15] }) });
    const bt = btagTxt(m);
    mk.bindTooltip(esc(m.name) + (off ? ` · ${off.word}` : '') + (bt ? ` <span class="btt">${esc(bt)}</span>` : ''), { className: 'lbl', direction: 'right', offset: [many ? 6 : 14, 0], permanent: !many && marks.length <= 60 });
    mk.on('click', e => { L.DomEvent.stopPropagation(e); if (measuring) { addRoutePt(L.latLng(m.lat, m.lon)); return; } showReadout(L.latLng(m.lat, m.lon), markSpot(m)); });
    marksL.addLayer(mk);
  });
  renderMine();
}
function renderMine() {
  if (S.hide) { for (const id of ['#markList', '#routeList', '#trackList']) $(id).innerHTML = '<li class="hiddenrow"><span class="t">Hidden. Tap <strong>Show my stuff</strong> above.</span></li>'; return; }
  $('#markList').innerHTML = marks.length ? marks.map((m, i) => `<li><span class="mki">${emo((TYPES[m.type] || TYPES.pin)[0])}</span><span class="t">${esc(m.name)}<small>${esc(gps(L.latLng(m.lat, m.lon)))}${btagTxt(m) ? ` · <i class="ic ic-shell" aria-hidden="true"></i> ${esc(btagTxt(m))}` : ''}${m.note ? ` · ${esc(m.note.length > 70 ? m.note.slice(0, 68) + '…' : m.note)}` : ''}</small></span>
    <button type="button" data-go="${i}">Go</button><button type="button" data-share="${i}" aria-label="Share"><i class="ic ic-share" aria-hidden="true"></i></button><button type="button" data-ed="${i}">Edit</button><button type="button" data-del="${i}" aria-label="Delete">✕</button></li>`).join('')
    : '<li><span class="t">No spots yet. Tap <strong><i class="ic ic-mark" aria-hidden="true"></i> Save a spot</strong> on the water, press and hold the chart, or paste spots with <strong>Add spots</strong>.</span></li>';
  $('#routeList').innerHTML = routes.length ? routes.map((r, i) => { const pts = r.pts.map(p => L.latLng(p[0], p[1])), d = routeNm(pts);
    return `<li><span class="t">${esc(r.name)}<small>${d.toFixed(1)} nm · ${fmtHM(d / S.speed)} at ${S.speed} kn · ${pts.length - 1} leg${pts.length > 2 ? 's' : ''}</small></span>
    <button type="button" data-rshow="${i}" class="${shown.routes.has(r.id) ? 'on' : ''}">Show</button><button type="button" data-rgpx="${i}">GPX</button><button type="button" data-rdel="${i}" aria-label="Delete">✕</button></li>`; }).join('')
    : '<li><span class="t">No routes yet. Tap the route button, then tap the chart.</span></li>';
  $('#trackList').innerHTML = tracks.length ? tracks.map((t, i) => `<li><span class="t">${esc(t.name)}<small>${(+t.dist || 0).toFixed(2)} nm · ${fmtDur(t.dur)}${t.dur > 60 ? ` · ${(t.dist / (t.dur / 3600)).toFixed(1)} kn avg` : ''}</small></span>
    <button type="button" data-tshow="${i}" class="${shown.tracks.has(t.id) ? 'on' : ''}">Show</button><button type="button" data-tgpx="${i}">GPX</button><button type="button" data-tdel="${i}" aria-label="Delete">✕</button></li>`).join('')
    : '<li><span class="t">No tracks yet. Tap the record button to log a drift or a run.</span></li>';
}
function addMark(ll, name, type = 'pin', bot = []) {
  const tags = btagList(bot);
  marks.push({ name: name || `${type === 'pin' ? 'Mark' : TYPES[type][1]} ${marks.length + 1}`, lat: +ll.lat.toFixed(6), lon: +ll.lng.toFixed(6), type, t: new Date().toISOString(), ...(tags.length ? { bot: tags } : {}) });
  keep('marks', marks); drawMarks(); if (!keepFailed) toast(`Saved ${marks[marks.length - 1].name}`);
}
const fitTo = pts => { if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [40, 40], maxZoom: 14 }); };
$('#p-marks').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const ds = b.dataset;
  if (ds.bt) { b.classList.toggle('on'); b.setAttribute('aria-pressed', b.classList.contains('on')); return; }   // a bottom tag in the editor
  if (ds.go) { const m = marks[+ds.go]; startNav(L.latLng(m.lat, m.lon), m.name); }
  if (ds.share) { const m = marks[+ds.share]; shareSpots([m], m.name); }
  if (ds.del) { const at = +ds.del, gone = marks.splice(at, 1)[0]; keep('marks', marks); drawMarks();
    toastUndo(`Deleted ${gone.name}`, () => { marks.splice(Math.min(at, marks.length), 0, gone); keep('marks', marks); drawMarks(); toast(`${gone.name} is back`); }); }
  if (ds.ed) { const i = +ds.ed, li = b.closest('li');
    li.innerHTML = `<input type="text" value="${esc(marks[i].name)}" aria-label="Name"><select aria-label="Icon">${Object.entries(TYPES).map(([k, v]) => `<option value="${k}"${(marks[i].type || 'pin') === k ? ' selected' : ''}>${v[1]}</option>`).join('')}</select><button type="button" data-ok="${i}">Save</button>
      <div class="chips btags sm" role="group" aria-label="What's on the bottom here">${Object.entries(BTAGS).map(([k, v]) => { const on = btagList(marks[i].bot).includes(k); return `<button type="button" data-bt="${k}" class="${on ? 'on' : ''}" aria-pressed="${on}">${v}</button>`; }).join('')}</div>`;
    li.querySelector('input').focus(); }
  if (ds.ok) { const i = +ds.ok, li = b.closest('li'), v = li.querySelector('input').value.trim(); if (v) marks[i].name = v; marks[i].type = li.querySelector('select').value;
    const tags = btagList([...li.querySelectorAll('button[data-bt].on')].map(x => x.dataset.bt)); if (tags.length) marks[i].bot = tags; else delete marks[i].bot;
    keep('marks', marks); drawMarks(); if (BOT && btOn()) btSoon(); }
  if (ds.rshow) { const r = routes[+ds.rshow]; if (shown.routes.has(r.id)) shown.routes.delete(r.id); else { shown.routes.add(r.id); fitTo(r.pts); sheet(false); } drawSaved(); renderMine(); }
  if (ds.rgpx) { const r = routes[+ds.rgpx];
    download(`${fileSafe(r.name)}.gpx`, gpxWrap(`  <rte><name>${esc(r.name)}</name>\n${r.pts.map((p, k) => `    <rtept lat="${p[0]}" lon="${p[1]}"><name>${esc(r.name)} ${k + 1}</name></rtept>`).join('\n')}\n  </rte>`), 'application/gpx+xml'); }
  if (ds.rdel) { const at = +ds.rdel, gone = routes.splice(at, 1)[0], was = shown.routes.delete(gone.id); keep('routes', routes); drawSaved(); renderMine();
    toastUndo(`Deleted ${gone.name}`, () => { routes.splice(Math.min(at, routes.length), 0, gone); if (was) shown.routes.add(gone.id); keep('routes', routes); drawSaved(); renderMine(); toast(`${gone.name} is back`); }); }
  if (ds.tshow) { const t = tracks[+ds.tshow]; if (shown.tracks.has(t.id)) shown.tracks.delete(t.id); else { shown.tracks.add(t.id); fitTo(t.pts.map(p => [p[0], p[1]])); sheet(false); } drawSaved(); renderMine(); }
  if (ds.tgpx) { const t = tracks[+ds.tgpx];
    download(`${fileSafe(t.name)}.gpx`, gpxWrap(`  <trk><name>${esc(t.name)}</name><trkseg>\n${t.pts.map(p => `    <trkpt lat="${p[0]}" lon="${p[1]}"><time>${new Date(t.start + p[2] * 1000).toISOString()}</time></trkpt>`).join('\n')}\n  </trkseg></trk>`), 'application/gpx+xml'); }
  if (ds.tdel) { const at = +ds.tdel, gone = tracks.splice(at, 1)[0], was = shown.tracks.delete(gone.id); keep('tracks', tracks); drawSaved(); renderMine();
    toastUndo(`Deleted ${gone.name}`, () => { tracks.splice(Math.min(at, tracks.length), 0, gone); if (was) shown.tracks.add(gone.id); keep('tracks', tracks); drawSaved(); renderMine(); toast(`${gone.name} is back`); }); }
});
// ---------- send to a chartplotter: all the fisherman's spots, routes and tracks in one file ----------
// GPX is what plotters read (Garmin, Simrad, Lowrance, B&G, Raymarine, Furuno, Humminbird); KML is for Google Earth and some
// apps. On a phone the share sheet takes the file (AirDrop, Files, a card reader); elsewhere it downloads. Nothing is uploaded.
function plotterFile(kind) {
  if (kind === 'csv') {   // spots only, one row each, for Excel, Numbers or Google Sheets
    const q = v => { v = String(v == null ? '' : v); if (/^[=+\-@\t\r]/.test(v)) v = "'" + v;   // v0.18.4: a name like =HYPERLINK(...) stays text in Excel
      return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; };
    return '\ufeff' + ['Name,Latitude,Longitude,Position,Type,Note,Saved'].concat(marks.map(m => [q(m.name || 'Spot'), m.lat.toFixed(6), m.lon.toFixed(6), q(gpsC(L.latLng(m.lat, m.lon))), q((TYPES[m.type] || TYPES.pin)[1]), q(markDesc(m)), q((m.t || '').slice(0, 10))].join(','))).join('\r\n') + '\r\n';
  }
  if (kind === 'kml') {
    const pt = m => `  <Placemark><name>${esc(m.name || 'Spot')}</name><description>${esc(markDesc(m) || (TYPES[m.type] || TYPES.pin)[1])}</description><Point><coordinates>${m.lon},${m.lat},0</coordinates></Point></Placemark>`;
    const line = (name, pts) => `  <Placemark><name>${esc(name || 'Line')}</name><LineString><tessellate>1</tessellate><coordinates>${pts.map(p => `${p[1]},${p[0]},0`).join(' ')}</coordinates></LineString></Placemark>`;
    return `<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2">\n<Document><name>My fishing spots</name>\n${[...marks.map(pt), ...routes.map(r => line(r.name, r.pts)), ...tracks.map(t => line(t.name, t.pts))].join('\n')}\n</Document>\n</kml>\n`;
  }
  return gpxWrap([   // GPX wants waypoints, then routes, then tracks
    ...marks.map(m => `  <wpt lat="${m.lat}" lon="${m.lon}"><time>${m.t}</time><name>${esc(m.name)}</name>${markDesc(m) ? `<desc>${esc(markDesc(m))}</desc>` : ''}<sym>${SYM[m.type] || SYM.pin}</sym><type>${esc((TYPES[m.type] || TYPES.pin)[1])}</type></wpt>`),
    ...routes.map(r => `  <rte><name>${esc(r.name)}</name>\n${r.pts.map((p, k) => `    <rtept lat="${p[0]}" lon="${p[1]}"><name>${esc(r.name)} ${k + 1}</name></rtept>`).join('\n')}\n  </rte>`),
    ...tracks.map(t => `  <trk><name>${esc(t.name)}</name><trkseg>\n${t.pts.map(p => `    <trkpt lat="${p[0]}" lon="${p[1]}"><time>${new Date(t.start + p[2] * 1000).toISOString()}</time></trkpt>`).join('\n')}\n  </trkseg></trk>`),
  ].join('\n'));
}
function plotterUI() {
  const n = marks.length, r = routes.length, t = tracks.length, any = n + r + t > 0;
  $('#plotWhat').textContent = any ? `One file with ${[n ? nOf(n, 'spot', 'spots') : '', r ? nOf(r, 'route', 'routes') : '', t ? nOf(t, 'track', 'tracks') : ''].filter(Boolean).join(', ').replace(/, ([^,]*)$/, ' and $1')}.` : 'Nothing to send yet: save a spot, a route or a track first.';
  $('#plotGpx').disabled = $('#plotKml').disabled = !any; $('#plotCsv').disabled = !n;
}
$('#gpxBtn').onclick = () => { const box = $('#plotBox'); box.hidden = !box.hidden; if (!box.hidden) { plotterUI(); box.scrollIntoView({ block: 'nearest' }); } };
async function plotterSend(kind) {
  if (!(marks.length + routes.length + tracks.length) || (kind === 'csv' && !marks.length)) { toast('Nothing to send yet.'); return; }
  const name = `my-fishing-spots.${kind}`, type = kind === 'kml' ? 'application/vnd.google-earth.kml+xml' : kind === 'csv' ? 'text/csv' : 'application/gpx+xml', text = plotterFile(kind);
  if (!NATIVE && typeof File === 'function' && navigator.canShare) {   // phones: the share sheet (AirDrop, Save to Files, a card reader)
    const file = new File([text], name, { type });
    if (navigator.canShare({ files: [file] })) { try { await navigator.share({ files: [file], title: 'My fishing spots' }); return; } catch (e) { if (e && e.name === 'AbortError') return; } }
  }
  await download(name, text, type);
}
$('#plotGpx').onclick = () => plotterSend('gpx'); $('#plotKml').onclick = () => plotterSend('kml'); $('#plotCsv').onclick = () => plotterSend('csv');

// ---------- your boat on the map ----------
// One marker for everything that follows the GPS (the locate button, track recording, Go to): a red arrow with a white rim, like a
// plotter's boat, big enough to pick out on a phone in the sun, with a slow pulse. It points the way the boat is moving; stopped
// or drifting (under about 1 knot) it's a round dot. A faint ring shows how sure the GPS is. While it's being followed the map
// keeps it on screen, unless the fisherman has just dragged the map somewhere else.
const boatUsers = new Set();
let boatM = null, boatAcc = null, boatPrev = null, userMoved = 0;
map.on('dragstart', () => { userMoved = Date.now(); });
function boatFix(who, ll, acc, sog = null, cog = null, follow = false) {   // sog in knots, cog in degrees true; either may be unknown
  boatUsers.add(who);
  if ((sog == null || cog == null) && boatPrev) { const dts = (Date.now() - boatPrev.t) / 1000, d = map.distance(boatPrev.ll, ll);   // work it out from the last fix
    if (dts > 1 && d > 6) { if (sog == null) sog = d / dts * 1.94384; if (cog == null) cog = bearing(boatPrev.ll, ll); } }
  if (!boatPrev || map.distance(boatPrev.ll, ll) > 6 || Date.now() - boatPrev.t > 20000) boatPrev = { ll, t: Date.now() };
  const moving = sog != null && sog >= .8 && sog < 70 && cog != null && !Number.isNaN(cog);
  if (!boatM) {
    boatAcc = L.circle(ll, { pane: 'marks', radius: 1, color: '#e8112d', weight: 1, opacity: .55, fillOpacity: .07, interactive: false }).addTo(map);
    boatM = L.marker(ll, { pane: 'marks', interactive: false, keyboard: false, zIndexOffset: 2000, icon: L.divIcon({ className: 'boat', iconSize: [44, 44], iconAnchor: [22, 22],
      html: '<i class="pulse"></i><svg viewBox="-22 -22 44 44" aria-hidden="true"><path class="arrow" d="M0-18 12 14 0 7-12 14Z"/><circle class="dot" r="9"/></svg>' }) }).addTo(map);
  }
  boatM.setLatLng(ll); boatAcc.setLatLng(ll).setRadius(Math.max(1, Math.min(acc || 1, 2000)));
  const el = boatM.getElement(); if (el) { el.classList.toggle('moving', moving); if (moving) el.querySelector('svg').style.transform = `rotate(${Math.round(cog)}deg)`; el.dataset.cog = moving ? Math.round(cog) : ''; }
  if (follow && !placing && $('#readout').hidden && Date.now() - userMoved > 20000 && !map.getBounds().pad(-.18).contains(ll)) map.panTo(ll, { animate: true });
}
function boatDone(who) {
  boatUsers.delete(who); if (boatUsers.size) return;
  for (const l of [boatM, boatAcc]) if (l) map.removeLayer(l); boatM = boatAcc = boatPrev = null;
}
// ---------- location help: when the phone blocks GPS for the app, a short line where it matters and a card that shows how to turn it on ----------
const HOME_APP = !NATIVE && (navigator.standalone === true || matchMedia('(display-mode: standalone)').matches);   // opened from the Home Screen icon
const locBtn = what => `<button type="button" class="lochelp" data-lochelp="${what}">Show me how</button>`;
const LOC_WHY = { nav: 'navigate to your spot', locate: 'show where you are', track: 'record a track', anchor: 'watch your anchor', anwatch: 'watch your anchor', live: 'share where you are with your group' };
const LOC_RETRY = { nav: () => navRetry(), locate: () => { if (watch == null) $('#btnLocate').click(); }, track: () => { if (!rec) startTrack(); }, anchor: () => anStart(),
  anwatch: () => { if (anWatch != null) { navigator.geolocation.clearWatch(anWatch); anWatch = null; } anWatchOn(); },
  live: () => { liveDenied = false; liveWatchOff(); liveWatchOn(); liveTimerOn(); if (!$('#crewCard').hidden) liveCard(false); } };
let locWhat = '', locBusy = false;
function locSteps() {   // the steps for this phone and the way the app was opened: { dev, lead, steps, warn, still, more: [title, text, offer a backup] }
  const ua = navigator.userAgent, dev = IOS ? (/iPhone/.test(ua) ? 'iPhone' : 'iPad') : /Android/i.test(ua) ? 'phone' : 'browser';
  const SET = `Open the ${dev}’s <b>Settings</b> › <b>Privacy &amp; Security</b> › <b>Location Services</b> and make sure the switch at the top is on.`;
  const SAF = 'Go to <b>Settings</b> › <b>Apps</b> › <b>Safari</b> › <b>Location</b> and choose <b>Ask</b> or <b>Allow</b>. (Older iPhones: Settings › Safari › Location.)';
  if (NATIVE) return { dev, steps: [SET, 'In the list of apps, tap <b>Saltwater Dashboard</b>. Choose <b>While Using the App</b> and turn on <b>Precise Location</b>.', 'Come back here and tap <b>Try again</b>.'] };
  if (IOS && HOME_APP) return { dev, lead: 'Home Screen apps use Safari’s location setting, so that’s where the fix is.',
    steps: [SET, 'In that list, tap <b>Safari Websites</b>. Choose <b>While Using the App</b> and turn on <b>Precise Location</b>.',
      'At the bottom of the same list, tap <b>System Services</b> and turn on <b>In-App Web Browsing</b>.', SAF,
      'Close Saltwater Dashboard all the way: swipe up from the bottom of the screen, flick Saltwater Dashboard off the top, then open it again and tap <b>Allow</b> when it asks.'],
    warn: '⚠️ Don’t delete the Saltwater Dashboard icon to fix this. Your spots and logs are stored inside it, so deleting it deletes them.',
    still: 'Still blocked. After you change Settings, Saltwater Dashboard has to be closed all the way and opened again before the iPhone asks.',
    more: ['Still blocked after all five steps?', 'Then it’s likely the iPhone, not you: some iPhone software versions block location in Home Screen apps while Safari keeps working. Use Saltwater Dashboard in Safari until an iPhone update fixes it. To bring your spots along, back up here, then open Saltwater Dashboard in Safari and choose <i class="ic ic-settings" aria-hidden="true"></i> › Restore a backup.', true] };
  if (IOS) { const other = /CriOS|FxiOS|EdgiOS|OPiOS|DuckDuckGo/.test(ua);
    return { dev, steps: [SET, other ? 'In that list, tap your browser (Chrome, Firefox…). Choose <b>While Using the App</b> and turn on <b>Precise Location</b>.' : 'In that list, tap <b>Safari Websites</b>. Choose <b>While Using the App</b> and turn on <b>Precise Location</b>.',
      ...(other ? [] : [SAF]), 'Come back to this page, tap <b>Try again</b>, and tap <b>Allow</b> when it asks.'],
      still: 'Still blocked. Reload this page after changing Settings, then tap Allow when it asks.',
      more: other ? null : ['Still blocked?', 'This site may be set to Deny on its own. In Safari, tap the page menu next to the address (<b>ᴀA</b> or <b>⋯</b>) › <b>Website Settings</b> › <b>Location</b> › <b>Allow</b>, then reload the page.'] }; }
  if (dev === 'phone') return { dev, steps: ['Swipe down from the top of the phone and make sure <b>Location</b> is on.',
      'Open <b>Chrome</b> › <b>⋮</b> › <b>Settings</b> › <b>Site settings</b> › <b>Location</b>. Find this site under <b>Not allowed</b>, tap it and choose <b>Allow</b>.',
      'Come back here and tap <b>Try again</b>.'],
    still: 'Still blocked. The phone may be blocking Chrome itself: see below.',
    more: ['Still blocked?', 'The phone can block Chrome itself. Open the phone’s <b>Settings</b> › <b>Apps</b> › <b>Chrome</b> › <b>Permissions</b> › <b>Location</b> and choose <b>Allow only while using the app</b>.'] };
  return { dev, steps: ['Click the icon at the left end of the address bar (a lock or two sliders), find <b>Location</b> and switch it to <b>Allow</b>.', 'Reload the page.'],
    still: 'Still blocked. Reload the page after changing the setting.',
    more: ['On a Mac or a Windows PC', 'The computer can block the browser too. Mac: System Settings › Privacy &amp; Security › Location Services, on for your browser. Windows: Settings › Privacy &amp; security › Location, on for desktop apps.'] };
}
function locHelp(what) {
  locWhat = what || ''; const P = locSteps(), el = $('#locCard'), why = LOC_WHY[locWhat];
  el.innerHTML = `<div class="lf-head"><strong><i class="ic ic-mark" aria-hidden="true"></i> Turn on location</strong><button class="x" type="button" data-lx aria-label="Close">×</button></div>
    <p class="why">${why ? `Your ${P.dev} is blocking location for Saltwater Dashboard, so it can’t ${why}.` : 'Saltwater Dashboard needs your location to show the boat, navigate to a spot, record a track and watch your anchor.'} ${P.lead || ''} Here’s how to turn it on:</p>
    <ol class="steps">${P.steps.map(x => `<li>${x}</li>`).join('')}</ol>${P.warn ? `<p class="locwarn">${P.warn}</p>` : ''}
    <p class="locstill" id="locStill" hidden></p>
    <div class="row"><button type="button" class="btn big" id="locTry">Try again</button></div>
    ${P.more ? `<details><summary>${P.more[0]}</summary><p>${P.more[1]}</p>${P.more[2] ? '<div class="row"><button type="button" class="btn ghost" id="locBk"><i class="ic ic-save" aria-hidden="true"></i> Back up everything</button></div>' : ''}</details>` : ''}`;
  el.hidden = false; el.scrollTop = 0;
  el.querySelector('[data-lx]').onclick = () => { el.hidden = true; };
  const bk = el.querySelector('#locBk'); if (bk) bk.onclick = () => { el.hidden = true; backupAll(); };
  el.querySelector('#locTry').onclick = () => {
    const b = el.querySelector('#locTry'); if (locBusy || !('geolocation' in navigator)) return; locBusy = true; b.disabled = true; b.textContent = 'Checking…';
    const done = ok => { locBusy = false; if (el.hidden || !b.isConnected) return;   // closed, or opened again, while it was checking
      if (ok) { el.hidden = true; toast('✅ Location is on.'); const f = LOC_RETRY[locWhat]; if (f) f(); }
      else { b.disabled = false; b.textContent = 'Try again'; const st = el.querySelector('#locStill'); st.textContent = P.still || 'Still blocked.'; st.hidden = false; if (st.scrollIntoView) st.scrollIntoView({ block: 'nearest' }); } };
    navigator.geolocation.getCurrentPosition(() => done(true), e => done(e.code !== 1), { enableHighAccuracy: false, maximumAge: 60000, timeout: 12000 });   // no fix yet is fine: only "blocked" counts
  };
}
document.addEventListener('click', e => { const b = e.target.closest ? e.target.closest('[data-lochelp]') : null; if (b) { e.preventDefault(); locHelp(b.dataset.lochelp); } });

// ---------- GPS ----------
let watch = null, firstFix = true;
$('#btnLocate').onclick = () => {
  const btn = $('#btnLocate');
  if (watch != null) { navigator.geolocation.clearWatch(watch); watch = null; btn.classList.remove('on'); boatDone('locate'); return; }
  if (!('geolocation' in navigator)) { toast('This browser can’t share its position.'); return; }
  btn.classList.add('on'); firstFix = true; toast('Finding your position…');
  watch = navigator.geolocation.watchPosition(p => {
    const ll = L.latLng(p.coords.latitude, p.coords.longitude), c = p.coords;
    boatFix('locate', ll, c.accuracy, c.speed != null && c.speed >= 0 ? c.speed * 1.94384 : null, c.heading != null && !Number.isNaN(c.heading) && c.speed > .4 ? c.heading : null, !firstFix);
    if (p.coords.accuracy < 100) lastFix = { ll, t: Date.now() };
    if (firstFix) { rdHeld = true; if (!placing) map.setView(ll, Math.max(map.getZoom(), 12)); firstFix = false; const kn = p.coords.speed != null ? ` · ${(p.coords.speed * 1.94384).toFixed(1)} kn` : ''; toast(`You’re here (±${Math.round(p.coords.accuracy)} m)${kn}`); }
  }, err => { if (watch != null) navigator.geolocation.clearWatch(watch); watch = null; btn.classList.remove('on'); boatDone('locate');
    if (err.code === 1) { $('#toast').hidden = true; locHelp('locate'); } else toast('Couldn’t get a GPS fix. Try again in the open.'); },
  { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 });
};

// ---------- offline: save the tiles for this view (cached by the service worker) ----------
const TILE_KB = { relief: 30, chart: 180, depth: 28, sat: 25, rock: 3, usgs: 11 };   // typical tile sizes, measured Dec 2026 (relief JPEG, chart PNG, depth LERC (61% of the old TIFF's 45), USGS photo JPEG)
async function saveTiles(jobs, progress, stop) {   // fetch each tile through the service worker (or the iPhone app), four at a time; stop.now ends it early
  let done = 0, failed = 0; const queue = jobs.slice();
  // sfcPin: in the iPhone app these tiles are kept ahead of ones you just scrolled past (the website ignores it)
  const worker = async () => { while (queue.length && !(stop && stop.now)) { const [u] = queue.shift(); try { const r = await fetch(u, { mode: 'cors', sfcPin: true }); if (!r.ok) failed++; } catch (e) { failed++; } done++; if (done % 20 === 0 && progress) progress(done, jobs.length); } };
  await Promise.all([worker(), worker(), worker(), worker()]);
  return { done, failed };
}
const jobsMB = jobs => Math.max(1, Math.round(jobs.reduce((t, j) => t + TILE_KB[j[1] === 'depth' && j[0].includes('/tiles/usgs/') ? 'usgs' : j[1]], 0) / 1024));
const offlineReady = () => NATIVE || ('serviceWorker' in navigator && !!navigator.serviceWorker.controller);

// ---------- Ready for the boat: one tap saves what the app needs with no signal ----------
// The map around the harbor out to the trip's range (as far in as about 1,200 tiles allows), close-ups around your own spots and
// the plan's, the newest chart, wind, currents and bait, and the tide tables. On the website the tiles move into their own cache
// (sfc-keep), which the everyday tile cache's trimming never touches; in the iPhone app they're pinned (sfcPin).
const KEEP = 'sfc-keep', TILE_CACHE = 'sfc-tiles2';
function reliefUrlFor(kind, c) { const k = RELIEF[kind]; return ExportLayer.prototype.getTileUrl.call({ getTileSize: () => relief.getTileSize(), options: { ...relief.options, base: k[0], extra: '&compressionQuality=80&renderingRule=' + encodeURIComponent(JSON.stringify(k[1])) } }, c); }
function boatJobs(b, z) {   // the tiles every view needs over bounds b at zoom z: blue relief, the Bottom style picked, chart, depths
  const out = [], tiles = size => { const p1 = map.project(b.getNorthWest(), z).divideBy(size).floor(), p2 = map.project(b.getSouthEast(), z).divideBy(size).floor(), r = []; for (let x = p1.x; x <= p2.x; x++) for (let y = p1.y; y <= p2.y; y++) r.push({ x, y, z }); return r; };
  const style = S.tone === 'relief' ? (z >= 9 ? 'color' : 'color2') : S.tone === 'bands' ? (z >= 9 ? 'sharp' : 'color2') : S.tone === 'sharp' ? 'sharp' : 'color';
  for (const k of new Set(['color', style])) for (const c of tiles(256)) out.push([reliefUrlFor(k, c), 'relief']);
  if (chartOpNow() > 0 || S.mode === 'chart') for (const c of tiles(512)) out.push([chart.getTileUrl(c), 'chart']);
  if (z >= 9) for (const c of tiles(256)) out.push([DL.tileUrl(c.z, c.x, c.y), 'depth']);
  out.push(...rockJobs(b, z));
  return out;
}
function boatPlan() {
  const port = SP.ports[S.port]; if (!port) return null;
  const nm = Math.max(10, S.planRange || 15), home = L.latLng(port.lat, port.lon), area = home.toBounds(nm * 2 * 1852);
  let jobs = [], zTop = 7;
  for (let z = 8; z <= 12; z++) { const j = boatJobs(area, z); if (jobs.length + j.length > 1200) break; jobs = jobs.concat(j); zTop = z; }
  const near = [...marks.map(m => L.latLng(m.lat, m.lon)), ...(lastPlan && lastPlan.spots ? lastPlan.spots.map(x => x.ll) : [])].filter(ll => area.contains(ll)).slice(0, 30);
  if (zTop === 12 && near.length) { const j = boatJobs(area, 13); if (jobs.length + j.length <= 1200) jobs = jobs.concat(j); }   // v0.18.4: close-ups for the whole area or none, so no download is centred on a mark
  const seen = new Set(); jobs = jobs.filter(j => !seen.has(j[0]) && seen.add(j[0]));
  return { port, nm, zTop, near: near.length, jobs };
}
async function keepTiles(urls) {   // website: move the boat's tiles out of reach of the everyday cache's trimming
  if (NATIVE || !('caches' in window)) return;
  await new Promise(r => setTimeout(r, 1500));   // the service worker stores each tile just after handing it over
  const tiles = await caches.open(TILE_CACHE), keep = await caches.open(KEEP), want = new Set(urls);
  for (const req of await keep.keys()) if (!want.has(req.url)) { const r = await keep.match(req); if (r) await tiles.put(req, r); await keep.delete(req); }   // the last trip's area goes back to the everyday cache
  for (const u of urls) {
    if (await keep.match(u)) continue;
    let r = await tiles.match(u);
    if (!r) { try { r = await fetch(u, { mode: 'cors' }); } catch (e) { r = null; } if (!r || !r.ok) continue; }
    await keep.put(u, r); await tiles.delete(u);
  }
}
const whenTxt = t => { const p = laParts(new Date(t)), h = +p.hour % 24; return `${WEEKDAY[new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 12)).getUTCDay()]} ${(h % 12) || 12}:${p.minute} ${h < 12 ? 'AM' : 'PM'}`; };
// ---------- the whole map, offline ----------
// Every tile of the app's area from zoom 7 to 10, zoom 11 wherever there's water, and zoom 12 over water shallower than
// 1,000 ft (the coast, the islands and the banks), for the blue relief, the Bottom style in use, the chart and the depth tiles.
// On the website they go into their own cache (sfc-keep-all), which nothing trims; Remove deletes it. It can be stopped and
// picked up later: tiles already saved come straight back from the phone.
const KEEP_ALL = 'sfc-keep-all';
let wholeStop = null;
function wholeJobs() {
  const b = L.latLngBounds(CFG.home), out = [], seen = new Set(), add = j => { if (!seen.has(j[0])) { seen.add(j[0]); out.push(j); } };
  const water = (tb, shallow) => {   // any water in the tile (or water shallower than 1,000 ft), from the app's depth grid; unknown counts as water
    let unknown = 0;
    for (let i = 0; i < 4; i++) for (let j = 0; j < 4; j++) {
      const d = depth ? depth(tb.getSouth() + (tb.getNorth() - tb.getSouth()) * (i + .5) / 4, tb.getWest() + (tb.getEast() - tb.getWest()) * (j + .5) / 4) : null;
      if (d == null) { unknown++; continue; } if (d >= .5 && (!shallow || d < 305)) return true;
    }
    return !shallow && unknown > 0;
  };
  const style = z => S.tone === 'relief' ? (z >= 9 ? 'color' : 'color2') : S.tone === 'bands' ? (z >= 9 ? 'sharp' : 'color2') : S.tone === 'sharp' ? 'sharp' : 'color';
  for (let z = 7; z <= 12; z++) for (const size of [256, 512]) {
    const p1 = map.project(b.getNorthWest(), z).divideBy(size).floor(), p2 = map.project(b.getSouthEast(), z).divideBy(size).floor();
    for (let x = p1.x; x <= p2.x; x++) for (let y = p1.y; y <= p2.y; y++) {
      const tb = L.latLngBounds(map.unproject([x * size, (y + 1) * size], z), map.unproject([(x + 1) * size, y * size], z));
      if (z >= 11 && !water(tb, z >= 12)) continue;
      const c = { x, y, z };
      if (size === 512) { if (chartOpNow() > 0 || S.mode === 'chart') add([chart.getTileUrl(c), 'chart']); continue; }
      for (const k of new Set(['color', style(z)])) add([reliefUrlFor(k, c), 'relief']);
      if (z >= 9 && water(tb, false)) add([DL.tileUrl(z, x, y), 'depth']);
    }
  }
  if (ROCK && S.hard) for (const [z, list] of Object.entries(ROCK.t)) for (const [x, y] of list) add([rockUrl(+z, x, y), 'rock']);   // all of it: about 2.6 MB
  return out;
}
async function keepWhole(urls, progress) {   // website: give the whole map's tiles their own cache, which nothing trims
  if (NATIVE || !('caches' in window)) return;
  await new Promise(r => setTimeout(r, 1500));
  const all = await caches.open(KEEP_ALL), tiles = await caches.open(TILE_CACHE), keep = await caches.open(KEEP);
  let i = 0;
  for (const u of urls) {
    if (++i % 200 === 0 && progress) progress(i, urls.length);
    if (await all.match(u)) continue;
    let r = await tiles.match(u); const fromTiles = !!r;
    if (!r) r = await keep.match(u);
    if (!r) { try { r = await fetch(u, { mode: 'cors' }); } catch (e) { r = null; } if (!r || !r.ok) continue; }
    await all.put(u, r); if (fromTiles) await tiles.delete(u);
  }
}
$('#wholeGo').onclick = async () => {
  const btn = $('#wholeGo');
  if (wholeStop) { wholeStop.now = true; btn.textContent = 'Stopping…'; return; }
  if (!offlineReady()) { toast('Offline saving starts working after the app is installed or reloaded once.', 4000); return; }
  if (navigator.onLine === false) { toast('No connection right now. Save the map while you have Wi-Fi.', 4000); return; }
  const jobs = wholeJobs(), mb = jobsMB(jobs);
  if (btn.dataset.armed !== '1') {   // always a deliberate second tap: this is a big download
    let room = '';
    try { const e = await navigator.storage.estimate(); if (e && e.quota && e.quota - e.usage < mb * 1.3 * 1048576) { toast(`This phone doesn’t have room for the whole map (about ${mb} MB). Free up some space, or use Ready for the boat for your area.`, 7000); return; } room = e && e.quota ? ` You have room for it.` : ''; } catch (e) { /* can't tell */ }
    btn.dataset.armed = '1'; clearTimeout(btn.armT); btn.armT = setTimeout(() => { btn.dataset.armed = ''; }, 9000);
    toast(`The whole map is about ${mb} MB (${jobs.length.toLocaleString('en-US')} map tiles) and takes a while. Use Wi-Fi.${room} Tap again to start.`, 8000); return;
  }
  btn.dataset.armed = ''; clearTimeout(btn.armT);
  wholeStop = { now: false }; const label = btn.textContent; btn.textContent = 'Stop (0% saved)';
  try { if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {}); } catch (e) { /* the browser decides */ }   // ask the browser not to clear it
  try {
    const { done, failed } = await saveTiles(jobs, (d, n) => { if (!wholeStop.now) btn.textContent = `Stop (${Math.round(d / n * 100)}% saved)`; }, wholeStop);
    const stopped = wholeStop.now; btn.textContent = 'Finishing…';
    await keepWhole(jobs.slice(0, done).map(j => j[0]), (i, n) => { btn.textContent = `Finishing… ${Math.round(i / n * 100)}%`; }).catch(() => {});
    store.set('wholeMap', { at: Date.now(), n: done - failed, of: jobs.length, mb, stopped: stopped || done < jobs.length });
    toast(stopped ? `Stopped. ${(done - failed).toLocaleString('en-US')} of ${jobs.length.toLocaleString('en-US')} tiles are saved; tap Save the whole map again to finish.`
      : failed ? `Saved, but ${failed} tiles didn’t come through. Tap again later to fill them in.` : `The whole map is saved (about ${mb} MB).`, 6000);
  } finally { wholeStop = null; btn.textContent = label; renderBoat(); }
};
$('#wholeDel').onclick = async () => {
  const btn = $('#wholeDel');
  if (btn.dataset.armed !== '1') { btn.dataset.armed = '1'; btn.textContent = 'Tap again to remove'; setTimeout(() => { btn.dataset.armed = ''; btn.textContent = 'Remove'; }, 5000); return; }
  btn.dataset.armed = ''; btn.textContent = 'Remove';
  try { if ('caches' in window) await caches.delete(KEEP_ALL); } catch (e) { /* nothing to remove */ }
  store.set('wholeMap', null); renderBoat(); toast('The saved whole map is removed. Your harbor area from Ready for the boat stays.', 4000);
};
function renderBoat() {
  const box = $('#boatList'); if (!box) return;
  const rec = store.get('boat', null), port = SP.ports[S.port], st = tideStation(), look = tempsLook();
  const tidesOk = st && Object.keys(localStorage).some(k => k.startsWith(`sfc.tide.${st[0]}.`));
  const mapOk = rec && port && rec.port === port.n;
  const items = [
    [mapOk, mapOk ? `Map around ${esc(port.n)} out to ${rec.nm} nm${rec.near ? `, with close-ups of ${nOf(rec.near, 'spot', 'spots')}` : ''} (saved ${esc(whenTxt(rec.at))}${rec.failed ? `; ${rec.failed} tiles missing` : ''})` : `Map around ${esc(port ? port.n : 'your harbor')}: not saved yet`],
    [!look ? false : look.late ? 'old' : true, look ? `Water temperatures from ${esc(look.words)}${look.why ? `. ${esc(look.why)}` : ''}` : 'Water chart: not loaded'],
    [!!W, W ? `Wind and seas forecast through ${esc(wxWhen(W.T[W.T.length - 1]).split(' ')[0])}` : 'Wind and seas forecast: not loaded'],
    [!!C, C ? 'Currents (the latest radar and the model)' : 'Currents: not loaded'],
    [tidesOk, tidesOk ? `Tides at ${esc(st[1])}, today and the next 2 days` : 'Tides: not saved yet'],
    [true, `Your spots, routes, tracks and catch log (always on this phone)`],
  ];
  const wm = store.get('wholeMap', null);
  if (wm) items.splice(1, 0, [wm.stopped ? 'old' : true, wm.stopped ? `Whole map: ${Math.round(wm.n / wm.of * 100)}% saved (tap Save the whole map to finish)` : `Whole map saved (${esc(whenTxt(wm.at))}, about ${wm.mb} MB)`]);
  $('#wholeDel').hidden = !wm;
  box.innerHTML = items.map(([ok, t]) => `<li class="${ok === 'old' ? 'old' : ok ? 'ok' : 'no'}">${ok === 'old' ? '<i class="ic ic-alert" aria-hidden="true"></i>' : ok ? '<i class="ic ic-ok" aria-hidden="true"></i>' : '<i class="ic ic-todo" aria-hidden="true"></i>'} ${t}</li>`).join('');
  $('#boatGo').textContent = mapOk ? 'Update' : 'Save for offline';
}
// ---------- anchor watch ----------
// Drop anchor here marks the boat's spot; the GPS then watches the boat, and two fixes in a row outside the circle sound an alarm
// (a loud two-tone beep through the speaker, a red screen, and a buzz on phones that can). Fixes worse than ±165 ft don't count.
// A web page can't wake a locked phone, so the screen stays on and the card says to keep the app open and the phone plugged in.
// The anchor's spot and circle are kept (store 'anchor'), so a reload or a crash picks the watch up again.
const AN_FT = [100, 150, 200, 300, 400], FT = .3048, AN_BAD = 50;   // circle choices in feet; fixes looser than 50 m don't count
let anWatch = null, anOut = 0, anAudio = null, anBeep = null, anLayer = null, anTrail = [], anLast = null, anQuiet = 0, anMax = 0, anAlarm = false;
const anFt = m => `${Math.round(m / FT).toLocaleString('en-US')} ft`;
function anSound(on) {   // a two-tone beep every half second until silenced
  clearInterval(anBeep); anBeep = null; if (!on || !anAudio) return;
  let hi = true; const beep = () => { try { const o = anAudio.createOscillator(), g = anAudio.createGain(); o.type = 'square'; o.frequency.value = hi ? 1250 : 900; hi = !hi;
    g.gain.setValueAtTime(.0001, anAudio.currentTime); g.gain.exponentialRampToValueAtTime(.9, anAudio.currentTime + .02); g.gain.exponentialRampToValueAtTime(.0001, anAudio.currentTime + .38);
    o.connect(g).connect(anAudio.destination); o.start(); o.stop(anAudio.currentTime + .4); } catch (e) { /* no sound */ } };
  beep(); anBeep = setInterval(beep, 500);
  try { if (navigator.vibrate) navigator.vibrate([600, 200, 600, 200, 600]); } catch (e) { /* no vibration */ }
}
function anUnlock() {   // sound has to be switched on by a tap: do it on Drop anchor, with a short chirp so you know it works
  try { if (navigator.audioSession) navigator.audioSession.type = 'playback'; } catch (e) { /* older Safari */ }   // play through the silent switch where the phone allows
  try { anAudio = anAudio || new (window.AudioContext || window.webkitAudioContext)(); anAudio.resume();
    const o = anAudio.createOscillator(), g = anAudio.createGain(); o.frequency.value = 1250; g.gain.value = .25; o.connect(g).connect(anAudio.destination); o.start(); o.stop(anAudio.currentTime + .12); } catch (e) { anAudio = null; }
}
function anDraw() {
  if (anLayer) { map.removeLayer(anLayer); anLayer = null; }
  if (!anchor) return;
  const c = L.latLng(anchor.lat, anchor.lon), out = anAlarm;
  const m = L.marker(c, { pane: 'marks', draggable: true, autoPan: true, keyboard: false, title: 'Anchor (drag to move it)', icon: L.divIcon({ className: 'anicon', html: '⚓', iconSize: [30, 30], iconAnchor: [15, 15] }) });
  m.on('dragend', () => { const ll = m.getLatLng(); anchor.lat = +ll.lat.toFixed(6); anchor.lon = +ll.lng.toFixed(6); store.set('anchor', anchor); anOut = 0; anDraw(); anBar(); toast('Anchor moved.', 1800); });
  anLayer = L.layerGroup([L.circle(c, { pane: 'lines', radius: anchor.r, color: out ? '#e5484d' : '#2fbf71', weight: 3, fillOpacity: .08, interactive: false }),
    ...(anTrail.length > 1 ? [L.polyline(anTrail, { pane: 'lines', color: '#1d6fe0', weight: 2, opacity: .8, interactive: false })] : []), m]).addTo(map);
}
function anBar() {
  const bar = $('#anchorBar'); bar.hidden = !anchor; document.body.classList.toggle('anchored', !!anchor);
  if (anchor) {
    const L1 = anLast;
    $('#anStatus').innerHTML = !L1 ? 'Waiting for GPS…' : L1.acc > AN_BAD ? `GPS is weak (±${anFt(L1.acc)}): not counting this one`
      : `<b class="${L1.d > anchor.r ? 'bad' : 'good'}">${anFt(L1.d)}</b> from the anchor · circle ${anFt(anchor.r)}${anMax ? ` · farthest ${anFt(anMax)}` : ''}`;
  }
  anchorCard();
}
function anchorCard() {
  const box = $('#anchorBox'); if (!box) return;
  box.querySelector('.anpick').hidden = !!anchor; $('#anStop2').hidden = !anchor;
  setIc($('#anGo'), anchor ? `Watching: circle ${anFt(anchor.r)}` : '⚓ Drop anchor here'); $('#anGo').disabled = !!anchor;
  $$('#anFt button').forEach(b => { const on = +b.dataset.ft === (S.anFt || 200); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
}
function onAnFix(p) {
  if (!anchor) return;
  const ll = L.latLng(p.coords.latitude, p.coords.longitude), d = map.distance(ll, [anchor.lat, anchor.lon]), acc = p.coords.accuracy || 0;
  anLast = { d, acc, t: Date.now() };
  if (acc <= AN_BAD) {
    anTrail.push(ll); if (anTrail.length > 400) anTrail.shift(); anMax = Math.max(anMax, d);
    anOut = d > anchor.r ? anOut + 1 : 0;
    if (anOut >= 2 && !anAlarm && Date.now() > anQuiet) anAlarmOn(d);
    if (anAlarm) $('#anAlarmTxt').textContent = `${anFt(d)} from the anchor (circle ${anFt(anchor.r)})`;
    if (anAlarm && anOut === 0) anAlarmOff(0);   // back inside: the alarm stops by itself
  }
  anDraw(); anBar();
}
function anAlarmOn(d) {
  homeHook('show', 'map');   // (Home: the alarm and the boat on the map, never behind Home)
  anAlarm = true; $('#anAlarm').hidden = false; document.body.classList.add('anchorAlarm');
  $('#anAlarmTxt').textContent = `${anFt(d)} from the anchor (circle ${anFt(anchor.r)})`; anSound(true); anDraw();
}
function anAlarmOff(quietMs) { anAlarm = false; $('#anAlarm').hidden = true; document.body.classList.remove('anchorAlarm'); anSound(false); anQuiet = Date.now() + quietMs; anDraw(); }
function anWatchOn() {
  if (anWatch != null || !anchor || !('geolocation' in navigator)) return;
  anWatch = navigator.geolocation.watchPosition(onAnFix, e => { anLast = null; if (e.code === 1) $('#anStatus').innerHTML = `Location is off: can’t see the boat. ${locBtn('anwatch')}`; else $('#anStatus').textContent = 'Waiting for GPS…'; },
    { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 });
  wakeOn(); anDraw(); anBar();
}
function anStart() {
  if (!('geolocation' in navigator)) { toast('This browser can’t share its position.'); return; }
  anUnlock(); const btn = $('#anGo'); btn.disabled = true; btn.textContent = 'Finding the boat…';
  navigator.geolocation.getCurrentPosition(p => {
    if ((p.coords.accuracy || 0) > AN_BAD * 2) toast(`GPS is rough right now (±${anFt(p.coords.accuracy)}). Drag the ⚓ on the map if it’s off.`, 5000);
    anchor = { lat: +p.coords.latitude.toFixed(6), lon: +p.coords.longitude.toFixed(6), r: (S.anFt || 200) * FT, t: Date.now() }; store.set('anchor', anchor);
    anTrail = []; anMax = 0; anOut = 0; anLast = null; anWatchOn(); setSheet('closed'); map.setView([anchor.lat, anchor.lon], Math.max(map.getZoom(), 16));
    toast('Anchor watch on. Keep the app open and the screen on (plug the phone in). You’ll hear an alarm if the boat leaves the circle.', 6000);
  }, e => { anchorCard(); if (e.code === 1) locHelp('anchor'); else toast('Couldn’t get a GPS fix. Try again in the open.', 5000); },
  { enableHighAccuracy: true, maximumAge: 0, timeout: 30000 });
}
function anStop() {
  if (anWatch != null) navigator.geolocation.clearWatch(anWatch); anWatch = null;
  anAlarmOff(0); anchor = null; store.set('anchor', null); anTrail = []; anLast = null; anMax = 0;
  anDraw(); anBar(); wakeOff(); toast('Anchor watch off.', 1800);
}
$('#anFt').onclick = e => { const b = e.target.closest('button[data-ft]'); if (!b) return; S.anFt = +b.dataset.ft; save(); anchorCard(); };
$('#anGo').onclick = anStart; $('#anStop').onclick = anStop; $('#anStop2').onclick = anStop;
$('#anOk').onclick = () => anAlarmOff(60000);   // quiet for a minute while you deal with it; still outside after that, it sounds again
$('#anBigger').onclick = () => { if (!anchor) return; const i = AN_FT.findIndex(f => f * FT > anchor.r + 1); anchor.r = (AN_FT[i < 0 ? AN_FT.length - 1 : i]) * FT; store.set('anchor', anchor); anOut = 0; anDraw(); anBar(); toast(`Circle now ${anFt(anchor.r)}.`, 1800); };
if (!CFG.anchorWatch) { $('#anchorBox').hidden = true; if (anchor) { anchor = null; store.set('anchor', null); } }   // on hold: no card, and no watch left running
else if (anchor) { anTrail = []; setTimeout(() => { anWatchOn(); toast('Anchor watch is still on.', 3000); }, 800); }   // picked up again after a reload

$('#boatGo').onclick = async () => {
  const btn = $('#boatGo'); if (btn.disabled) return;
  if (!offlineReady()) { toast('Offline saving starts working after the app is installed or reloaded once.', 4000); return; }
  if (navigator.onLine === false) { toast('No connection right now. Save for offline while you still have signal.', 4000); return; }
  const P = boatPlan(); if (!P) return;
  const mb = jobsMB(P.jobs);
  if (mb > 120 && btn.dataset.armed !== '1') {
    btn.dataset.armed = '1'; clearTimeout(btn.armT); btn.armT = setTimeout(() => { btn.dataset.armed = ''; }, 8000);
    toast(`That’s about ${mb} MB of map. Wi-Fi is best. Tap again to start.`, 7000); return;
  }
  btn.dataset.armed = ''; btn.disabled = true; const label = btn.textContent;
  try {
    btn.textContent = 'Getting the latest data…';
    await Promise.all([refreshData().catch(() => {}), loadWind().catch(() => {}), loadBait().catch(() => {}), loadLandings().catch(() => {}), loadTides().catch(() => {}),
      ...TIDE_ST.map(t => tideEvents(t[0], Date.now()).catch(() => null)), ...TIDE_ST.map(t => tideEvents(t[0], Date.now() + 2 * 864e5).catch(() => null))]);
    const { done, failed } = await saveTiles(P.jobs, (d, n) => { btn.textContent = `Saving the map… ${Math.round(d / n * 100)}%`; });
    btn.textContent = 'Finishing…'; await keepTiles(P.jobs.map(j => j[0])).catch(() => {});
    store.set('boat', { at: Date.now(), port: P.port.n, nm: P.nm, z: P.zTop, near: P.near, n: done, failed });
    toast(failed > done * .1 ? `Saved, but ${failed} of ${done} map tiles didn’t come through. Try again with a better signal.` : `Ready for the boat: ${P.nm} nm around ${P.port.n} saved (about ${mb} MB).`, 5000);
  } finally { btn.disabled = false; btn.textContent = label; renderBoat(); }
};
let swCheck = async () => false;   // ↻ Refresh asks whether a newer version of the app is out
if ('serviceWorker' in navigator && location.protocol === 'https:') {
  const hadController = !!navigator.serviceWorker.controller; let reloaded = false, swReg = null;
  navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(r => { swReg = r; r.update().catch(() => {}); }).catch(() => {});
  const busy = () => rec || measuring || placing || !$('#logForm').hidden || !$('#fbForm').hidden || !$('#spotForm').hidden || !$('#addSpots').hidden || !$('#shareIn').hidden;
  navigator.serviceWorker.addEventListener('controllerchange', () => {   // a new version took over: load it now unless you're in the middle of something
    if (!hadController || reloaded) return;
    if (!busy()) { reloaded = true; location.reload(); } else toast('App updated. The new version loads next time you open it.', 6000);
  });
  // home-screen apps can sit in the background for days without a fresh start, so check for a new version whenever the app comes back
  const check = () => { if (swReg && document.visibilityState === 'visible') swReg.update().catch(() => {}); };
  document.addEventListener('visibilitychange', check); setInterval(check, 30 * 60000);
  swCheck = async () => { if (!swReg) return false; try { await swReg.update(); return !!(swReg.installing || swReg.waiting); } catch (e) { return false; } };
}
function showTips() { $('#tipsCard').hidden = false; }
$('#tipsOk').onclick = () => { $('#tipsCard').hidden = true; store.set('tipsSeen', 1); };
$('#tipsOpen').onclick = () => { sheet(false); homeHook('show', 'map'); showTips(); };   // the tips are about the map: show them there (Dec 14 review, item 3)
let newsShow = () => {};   // Settings › What's new
{ const seen = store.get('ver', null); store.set('ver', VERSION);   // what's new, once per update
  if (!seen && !store.get('tipsSeen', 0) && ONBOARD && !/^#(spots|crew|friend)=/.test(location.hash)) setTimeout(showTips, 1200);   // first time on this phone
  const NEWS = [['0.36.51', ['📍 Log a catch and Edit: set or change where you caught it with your location, one of your spots, typed coordinates or a pin on the map. The water, wind and tide follow the place and time.', 'No GPS? The catch saves with no position and you add the place later. Save this spot asks you to put the pin first.', 'Going back while you edit a catch keeps the form on screen.']],
    ['0.36.49', ['Behind the scenes: a second source for the sharp temperature map, NASA\'s copy of the same map, is ready for when NOAA\'s server is down. It isn\'t switched on yet.']],
    ['0.36.48', ['Tap inside a protected area to read what may be taken there and how, such as hook and line at Dana Point or spear only in the Naples conservation area. Where the closure around Anacapa overlaps the conservation area there, a tap shows both rules.', 'The notes on Farnsworth Bank and Coronado Canyon are corrected.']],
    ['0.36.47', ['Pick a departure harbor just for this trip. Compare halibut drift areas, look for open water with Offshore, or request a change below your plan.', 'Spots that are closed for your fish, or that depend on how you fish, turn gray on the map and say why. The plan leaves them out. Rockfish and lingcod show as closed to boats Jan 1 through Mar 31.', 'Pinching the map stops at the closest and farthest zoom, instead of blurring and jumping back.']],
    ['0.36.46', ['Home has more room. Tap a tile to open a section. The bottom menu is still there on Plan, Log book, Groups and Settings.']],
    ['0.36.45', ['Add spots can zoom in on small coordinates in a chartplotter photo. Check the pin and every digit before saving.']],
    ['0.36.44', ['When the selected date changes overnight, rebuild the trip before sharing. Warning checks use the time the request began so a delayed reply cannot make an old warning look freshly cleared.']],
    ['0.36.43', ['Trip plans and shares keep a last-known warning for your waters when its scheduled end passed before the trip window and no fresh check confirmed it.']],
    ['0.36.42', ['Marine warnings lead the trip plan. If a scheduled end passes before the next check, the warning stays marked last known. Check NWS for changes.','Trip counts now separate reports by boat and trip length. Conflicting versions are left out.','Changing harbors clears your old plan. Shared plans hide saved spot names and personal catch counts, and include conditions at each flagged stop.']],
    ['0.36.41', ['Trip plan checks before first light and adds an hour at each end of the estimated trip. It flags unknown warning times and incomplete coverage.', 'Set your boat’s cruising speed with the slider or step buttons. Open Currents from Trip plan to check the map.', 'Currents separates fresh coastal and offshore readings, forecasts, and missing data.']],
    ['0.36.29', ['🗺️ Bottom map: when NOAA’s detailed relief pictures are slow or down, approximate depth colors fill in instead of a gray map (labeled approximate; no close-up detail). The detailed picture returns on its own.']], ['0.36.28', ['📏 Accuracy no longer shows a percentage for the water temperature map for now; the other scores are unchanged.']], ['0.36.27', ['🧭 Fixes: bait reports say their day ("yesterday 3:53 PM"), spots inside a bay say the tide sets the flow there, the Temps bar’s notice folds to one line on small phones, the Chart says when it isn’t saved for offline, and the map’s group button and the forecast’s issue time read right.']], ['0.36.26', ['📏 Accuracy says “near shore” for the water temperature score (that’s where the buoys are), and the current forecast is now compared with “same as now” on the same checks.']], ['0.36.25', ['🛰️ Water color stays fresher when the morning satellite is clouded out: an afternoon satellite fills in, and a day built mostly from its estimated calibration says so, e.g. “Dec 13 (Aqua, estimated calibration)”.']], ['0.36.17', ['🌊 Water color no longer shows a straight seam near 120° W, where two satellites’ maps meet: they’re matched and blended there.']], ['0.36.16', ['🏘️ Town names on the map move out from under the buoys’ temperature chips, so Del Mar and Malibu read clearly again.']], ['0.36.15', ['👆 Small buttons are easier to tap: the status pill, Plan’s day chips and boxes, the spot list and the panel’s close all take a full fingertip.']], ['0.36.14', ['🌡️ The day-by-day water maps now show water colder than 55°F (spring upwelling) instead of stopping at 55, and the current, wind-fog and accuracy numbers are scored and labeled more honestly.']], ['0.36.13', ['🗺️ The map’s credits and scale now sit above the bottom bar instead of under it, so the chart’s “not for navigation” note always shows.']], ['0.36.12', ['🧭 Fixes: Back always takes you somewhere new, currents and spot forecasts say when they’re old, Refresh says only what it could check, and long harbor names fit on narrow phones.']], ['0.36.11', ['🦐 Harbors with no bait barge nearby now say there’s no bait report online, instead of leaving the bait list out.']], ['0.36.10', ['⛵ Small boat: a flag now says which limit is over and which is inside, so a 10 kn wind beside 4 ft seas no longer reads as over the wind limit.']], ['0.36.9', ['🌊 On the narrowest phones, the Plan tile on Home shows the next tide and the morning wind in full instead of cutting them off.']], ['0.36.8', ['👥 Groups opens as its own page now, like Plan and the Log book: your groups, friends, the newest hot bites and joining a group on one page, and a chat opens right there.']], ['0.36.7', ['⚙️ Settings opens as its own page now, like Plan and the Log book: one card per section, and Back returns you to where you were.']], ['0.36.6', ['📍 Plan’s notices show only your harbor’s own waters, and say so when there are none.', '🗺️ Trip plan: places in If things change open on the map.', '💬 Ideas and bugs now go straight to the developer.']], ['0.36.5', ['🦑 The bait barge marks on the map now match the hand-drawn printmaker look, in every look.', '🦀 Crabs you log get their own drawing.']], ['0.36.4', ['🧭 Trip plan: yellowfin plans follow the water: outside banks to the Mexican border compete equally, and the buoys don’t lead by themselves. Skipjack follows the yellowfin rule.', '🏝️ Island shores count like the coast for current, with their own uphill and downhill.', '🐟 When you target pelagics, the fish counts in the plan count pelagics only. San Clemente Basin is offered from Dana Point on trips that reach it.', '🗂️ Your four fish groups in Layers and the Trip plan too.', '📖 Older catches get their tides filled in; the back swipe returns to the Log book list; My spots counts fish.', '📊 Fish counts are back to plain counts (no fish per angler).']], ['0.36.3', ['🐟 Log a catch: fish grouped as Pelagic, Inshore, Deepwater and Bait, with your recent fish on top, and a one-tap button to log another of the last fish (with Undo).', '💨 Home’s wind falls back to the forecast, and a warning leads with its own wind range.', '🌊 Uphill and downhill currents now follow the coast right inshore of each spot.']], ['0.36.2', ['🎨 New hand-drawn printmaker icons on the map buttons, Home and the bars.', '🗺️ The map keeps its real colors in Day, Night and Bright sun: no more dimming or extra contrast. Night vision still dims it for your eyes.', '🐟 Fish drawings sit right on the page at night, with no white boxes.']], ['0.36.1', ['🧭 Trip plan: a sharp temperature or water-color break near a bank or high spot now counts most.', '🌊 Current counts along the coast in water under 400 ft, much less offshore.', '🐟 Yellowfin are looked for 4 miles out in 300 ft or more, with the Green Beach, Torrey Pines and San Clemente Basin buoys as known grounds.']], ['0.36.0', ['📖 Log book: tap a catch for its own page, with the water, tide, moon, light, current, wind, waves and depth that day.', '🔎 Patterns, in counts: e.g. how many of your yellowtail came in which water, tide or light, once you have 5 fish from 3 trips.', '💾 Bring in, save out: back up, restore, export a spreadsheet or share your spots, all in one place.', '📍 My spots: your spots with their catches, plus Spot match.', '🌙 Older catches get their moon and light filled in.']], ['0.35.1', ['🛟 Behind the scenes: a backup for the sharp temperature map if NOAA’s copy goes missing for a long stretch. It stays off for now; when it’s ever on, the chart says so.']], ['0.35.0', ['🎨 A new look in Day, Night and Bright sun: paper and ink, like a printed almanac. The screens and buttons are where they were.', '🗺️ A new app icon: the map’s layers stacked up, from currents and water temperature down to the bottom and a fish.', '📱 An iPhone home screen keeps the old icon unless you add the app again.', '💾 Back up first (Log book › Backup): a new copy can start empty.', '🐟 Each fish has its own drawing now, in the fish counts, the Log book, Log a catch and the Trip plan. A name the app doesn’t know shows a plain fish.', '🧭 Trip plan moves a known ground down for the weather only when its forecast is 8 kn windier or its seas 2 ft higher than the calmest of the others (it was 5 kn or 1 ft).', '🔴 In Night vision the map keeps its real colors now, dimmed, and the menus stay red.', '💨 When a new wind forecast can’t be downloaded, the Wind map keeps the last good one, and a Heads up line says so and how far it runs.']],
    ['0.34.0', ['🌅 Auto (Settings › Screen) is the light Day look all day now, even on a phone set to dark mode, then Night after dark (Night vision if Red at night is on). The map’s panels too.', '🌗 Home, Plan and the Log book come in four looks now: Day (light, like the new logo), Night (the dark look), Bright sun (pure white and heavier type for glare) and Night vision (dim red, to keep your eyes adjusted in the dark).', '☀️ The button next to the name on Home picks one in two taps. It is the same setting as Settings › Screen, so the map changes with it. Auto turns to Night after dark, and to Night vision if Red at night is on.', '📱 On iPhones the strip at the very bottom of the screen now matches what is above it in every look: no more navy band under the bar or the map.']],
    ['0.33.1', ['🧭 Trip plan keeps its known grounds in their listed order, and moves one only for a clear reason it states: water below the fish’s range, a forecast clearly rougher there, or a moderate or strong temperature break within 2 nm.', '🌡️ Temperature breaks show how strong they are, in °F a nm and a word (weak, moderate, strong). The one shown is the strongest near a named bank, and it never ranks above a known ground or a named spot in range.', '🐟 Wahoo are in the Trip plan, for warm water or when the boats are catching them.', '🦑 One bait line: live squid when your harbor’s barge lists it, or charted structure on your run where mackerel often hold.', '⚠️ A backup place inside a protected area now carries that area’s rule.']],
    ['0.33.0', ['📒 Log book opens as its own page now, in the Plan look: your newest catches first, grouped by trip (a day at a spot), each trip with the water temperature, tide and moon saved that day.', '🔎 Search your catches by fish, spot, bait or notes, and filter by fish, spot, date, water temperature, tide (incoming, outgoing, or slack at the high or the low) or moon. It says how many catches match, and Clear all brings everything back.', '💾 The Backup button at the top takes you to Back up everything and Restore a backup. Patterns and My spots open where they were for now; their own pages come next.']],
    ['0.32.1', ['🧭 Trip plan now leads with known fishing grounds near your harbor. From Dana Point that is Box Canyon, Aliso pipe, Salt Creek, Yellowtail Kelp and San Mateo Point, each shown as a general area.', '🪸 Artificial reefs and bare temperature breaks are backups for yellowtail now, never the lead.', '📅 No more month rules: a fish is offered whenever the water and the counts fit, so yellowtail and white seabass can lead a December plan.', '🌡️ Yellowtail, tunas, dorado and white seabass are no longer marked down for water warmer than 72°F.']],
    ['0.32.0', ['🤝 Friends: add a fishing buddy once and talk and share with just them, no group needed. In Groups, tap Add a friend and send the link; they tap Accept. Scrambled on the phone like a code group.', '📨 Each friend has a chat (on the website), Share my location, and what they’ve sent you. Tap the water and Tell friends or groups sends a spot or hot bite to friends and groups in one go.', '👥 New group can invite your friends straight in: they get a Join button. Remove friend ends it on both phones.']], ['0.31.1', ['💬 With “Newest message on Home” or notification words off, a new message’s note says only “New message” and its group, never the words.', '⚠️ If Home can’t check or show the warnings, its chip says so and opens Plan: it never looks like no warning.', '🌡️ If Home’s temperature picture doesn’t load, it says so in place of an old picture.']],
    ['0.31.0', ['🧭 Plan opens as its own page now, in the Home look: a card for each part of the day (wind, waves and water, the 48-hour forecast, tides, current, live bait, fish counts, offline). Tap a card for its details.', '🗓️ Trip plan is a page of its own, with your plan at the top once you make one.', '⬇️ A bar along the bottom of Home and Plan takes you Home, to the map, Plan, Log book or Groups in one tap.', '🏠 On the map, the Home button says Home, and a chat bubble shows when your groups have new messages.', '🌊 Currents now refresh every hour.']], ['0.29.1', ['🔔 A notification tapped while Home is open now opens its chat or hot bite where you can see it, and the chat counts as read only once it shows. A shared link opened from a message has Home one step back.', '🌡️ Home’s picture says the same day for the temperatures as the top of the map (orange when they’re older than yesterday), and a scale on it shows what its colors span, fit the same way as the Temps map’s.', '💬 Settings › Code groups › Newest message on Home: turn off the message’s words on the Groups tile (it then says who and when only).', '🛟 If today’s data doesn’t load, Home says so and has Try again; the map still works.', '🧭 Plan has a Trip plan tab now: the planner moved there from Today.', '📱 On iPhones the strip under Home is dark now, not white.', '🦑 The bait report opens as a card you can read.', '🗓️ The trip planner states the conditions, with plain flags where they pass a limit.']],
    ['0.29.0', ['🏠 Home: the app opens to Home now, with today’s water temperatures around your port, any marine warning, and the wind, waves, water and current just outside the harbor. Tap Map for the full map, or Groups, Plan, Log book or Settings.', '🗂️ The tabs at the bottom moved: Layers has its own button on the right of the map, Today and Spots are in Plan, and Mine and Log are in Log book. The SD mark at the top left takes you back Home.', '👥 Groups shows the newest message on its tile; in one group, one tap opens its chat, and in several each has its own Chat button.', '🧭 Plan runs in the order you plan a trip, with jump buttons at the top (Now, Wind, Tides, Best bet and more). Its tile shows the next tide and tomorrow morning’s wind and seas.']],
    ['0.28.0', ['🟧 The name has its new look: an orange bar and SD in the top bar (the full name on wider screens), and a new SD icon for your Home Screen. An icon already on your Home Screen keeps its old picture; new installs get the new one.']],
    ['0.27.0', ['🏷️ New name: Saltwater Dashboard. Same app, same address: your spots, catches and settings are all still here.']],
    ['0.26.1', ['〰️ The Santa Barbara Channel’s sewer pipes, checked on the seafloor survey too: Goleta’s redrawn on its ridge (NOAA’s chart had its end 270 m west), Santa Barbara’s confirmed, and Montecito, Summerland and Carpinteria marked unconfirmed, with how far their permits disagree.']], ['0.26.0', ['〰️ Pipes show on the Bottom view by themselves now, labeled with the outfall’s name. The big sewer outfalls were checked against their ridges on the seafloor survey: Dana Point, Cardiff and Carlsbad were redrawn on the real pipe (NOAA’s chart had Dana Point’s up to 480 m east), Palos Verdes moved 70 m west, and Oceanside and South Bay, missing from NOAA’s chart, were added. Tap one to see where its position comes from.']], ['0.25.0', ['〰️ Pipes on the map: sewer outfalls, intakes and oil lines from NOAA’s charts now show as lines with the wrecks and rocks (⚓ in the layers). Tap one for what it is, how long it is and how deep its far end is. They hold fish like a reef: the Dana Point pipe runs 2.3 miles out from Doheny to about 110 ft.']], ['0.24.1', ['📏 How accurate is SCB? (in ⚙️ Settings): one plain percentage each for the water temperature map, the current’s direction, the wind and the seas. SCB checks itself against the buoys and the radar every 3 hours.']],
    ['0.24.0', ['Every 3 hours SCB now saves what it showed you and checks it against the buoys and the radar once their readings come in.']],
    ['0.23.1', ['Chat fixes from two independent reviews: a deleted message now leaves your buddies’ phones too; the name on a message is the sender’s name in the group, so nobody can write as someone else; kept messages go in your backups; you can have notifications on a phone and a tablet at once.',
      'On an iPhone: ⚙️ › Code groups shows how to bring your groups into the Home Screen app (back up in Safari, restore there), where notifications work. New in ⚙️: turn off the words in notifications so they only say a message came in.']],
    ['0.23.0', ['💬 Chat in every code group: open the group and tap Chat. Messages are scrambled on your phone like posts, and deleted after 14 days. With 2 days left a message shows ⏳ and the day it goes; 📌 Keep saves a copy on your phone.',
      '🔔 Notifications: turn them on in a group’s chat (or Settings › Code groups) and your phone buzzes for new messages and hot bites from your groups, even with SCB closed. Mute any group. On an iPhone, add SCB to your Home Screen first (Share › Add to Home Screen).']],
    ['0.21.0', ['🪸 Named fishing grounds in the Plan: kelp beds (only where the satellite has seen kelp this season), halibut sand off the beaches, and named places inside Mission Bay, San Diego Bay and Dana Point Harbor.',
      '⚓ A “Stay in the bay” switch: the plan stays inside your harbor’s own bay and judges the day on wind alone.',
      '🌙 Moon advice for halibut and bluefin, and halibut plans now back up with bass or sheephead.']],
    ['0.20.0', ['🎣 The Plan now goes by what’s biting. It reads the last three days of boat counts near your harbor and says what its pick rests on. Inside 15 nm it leads with halibut unless yellowtail or white seabass look really good; past 15 nm, with the yellowtail, tuna or dorado the boats are catching.',
      '🧭 Four backups on every plan: the wind comes up, the fish won’t bite, the water is off, no bait at the barge. Each is a different place, with a reason.',
      '🚤 A Small boat switch in the Plan: it flags wind of 15 kn or seas of 3 ft.',
      '⚠️ Advisories name their waters and when they end, and are checked against the Weather Service’s own zone shapes, so one for the outer waters no longer flags an inshore plan.',
      '🐟 Sculpin and skipjack joined the fish list. And a fix: white seabass are open all year (1 fish a day from Mar 15 to Jun 15, 3 the rest); the Plan used to say closed.']],
    ['0.18.3', ['📜 Housekeeping for a paid version: every built-in spot is now set from NOAA’s own survey and charts. Pukey Point, the Middle Grounds, Ribbon Kelp, South Kelp Ridge and the Rockpile came from fishing reports, so they’re off the public list; save them as your own marks if you use them. The 9 Mile Bank ends, the 43, the 125, Avalon, Tanner and Cortes banks sit on NOAA’s surveyed tops, and the islands on NOAA’s elevation map. A new Licenses page lists every source and its terms, the credits link each license, and the privacy page names every server the app can talk to.']],
    ['0.18.2', ['⚓ Nine more harbors in Today: Santa Barbara, Ventura, Channel Islands Harbor, Marina del Rey, Redondo Beach, San Pedro, Long Beach, Newport Beach and Ensenada, listed north to south. Each gets its own NOAA tide station, its own NWS marine zones and the forecast 3 nm outside its own entrance; Santa Barbara and Oxnard add three live wind stations. Ensenada gets the National Hurricane Center’s offshore forecast (the NWS writes none for Mexican waters) and the Navy model’s current.']],
    ['0.18.1', ['🚫 Reserves now reach Point Conception: every marine protected area from Point Dume and Malibu to the northern Channel Islands shows on the map; the crosshair warns inside them and the Plan keeps its picks out of them, like down south. The state’s rocky-bottom map, fishing blocks, wrecks, charted rocks, bottom types and the town and pier names (Ventura, Santa Barbara, Stearns Wharf, Goleta) cover that water too, and the special closures at Anacapa and San Miguel say what they actually limit: where boats may go.', '🟢 Fresher water color: NASA’s Aqua satellite now fills cloud gaps too, while NOAA’s afternoon feed has been stuck since Dec 2. Aqua is matched to Sentinel-3’s level and dropped on any day a test says it makes the map worse.']],
    ['0.18.0', ['🗺️ More water: the chart now runs north to Point Conception and out past San Miguel and San Nicolas, so Santa Monica Bay, the Ventura and Santa Barbara coast, the Santa Barbara Channel and the northern Channel Islands get the buoy-tuned temps (with their own buoys), breaks, water color, radar and model currents, the wind map and the current forecast. Catches up there get their tide from the nearest NOAA station.', '🧹 The current arrows’ time and depth switch folds into a small pill beside the current button (it says what the arrows show, like “Now” or “+12 h”): tap it to change, and it folds again after you pick.']],
    ['0.17.0', ['📡 See where your buddies are fishing: in a code group, tap 📡 on the map (or Groups › Share my location), pick the groups and how long (1 hour, 4 hours or all day), and they see your boat on their map with your name and the way you’re heading, while the app is open on your screen. Theirs show on yours the same way, with how old each fix is. It’s scrambled on your phone like a post, the server forgets it after 20 minutes, and it stops by itself when the time’s up.']],
    ['0.16.0', ['🇲🇽 Baja, all the way to Cabo: pan south (or zoom out a step) for water temperature with breaks and degree lines, the wind and seas forecast, and the current, down past Cabo, the Gordo Banks and the East Cape. Down there it’s NASA’s satellite map, a day behind with no buoys to check it, and the current is the Navy’s ocean model, a rough guide: each says so when you tap the water.',
      '🌀 Hurricanes: when the National Hurricane Center has a storm in the eastern Pacific near these waters, it’s on the map with its forecast track and cone, at the top of the screen when it’s near what you’re looking at, and in Today with a link to the advisory.']],
    ['0.15.3', ['🧹 Tidier: each button lives in one place now. Back up and restore are in ⚙️ Settings, feedback is the beta pill or Settings, files come in through Mine › Add spots, and offline maps are in Today › Ready for the boat. The Bottom view’s switches live on its own bar, so Layers is shorter. The Dark gray map style is gone: ⚙️ Settings › Night darkens everything.']],
    ['0.15.0', ['📷 Add spots from a screenshot (Mine › Add spots): pick screenshots or photos of a marker or waypoint list and the app reads the names and numbers right on your phone. Nothing is uploaded. It lists them and pins them on the map so you can check before saving.',
    '📥 More ways in: KMZ files, Google Maps saved places, spreadsheets saved as CSV, and pasted lists with the name on one line and the numbers on the next. Steps for Navionics, plotters and other apps are in Mine.',
    '📤 Send my spots to… (Mine): GPX for plotters and Navionics, KML for Google Earth, and now CSV for a spreadsheet, with how to get the file onto each.']],
    ['0.14.0', ['🌊 Current forecast: tap the water (or look at Today) and under the current you get the next three days at that spot, when it turns uphill or downhill, and how often the forecast has been right. It’s made from the radar’s own last 30 days and scored against the radar every day: near shore it has the way the water runs right about 9 times in 10 half a day out.',
    '🧭 Forecast arrows: with the current arrows on, tap +6 h, +12 h, +24 h or +48 h beside the button. Hollow arrows are the forecast; Now goes back to what the radar measured. Plans for a later day use it too.',
    '👥 Groups has its own tab at the bottom: your code groups, the newest posts from all of them in one list, and a count on the tab when something new comes in.',
    '🔥 In more than one group? Tell my group lets you pick which ones get a hot bite or a spot, and one tap sends it to several.']],
    ['0.13.0', ['⚙️ Settings, up top: Screen (day, bright sun, night), color-blind colors, your home port and cruising speed, the navigation dashboard, your name in code groups, backups and what’s new. Layers is just the map now.',
    '📍 Location is off? The app says so in three words with a Show me how button: the steps for your phone (iPhone Home Screen app, Safari, Android or a computer), then Try again. No more hunting through Settings.',
    '👑 A code group whose leader hasn’t opened it in two weeks (a lost or new phone) can be taken over by a member, so no group gets stuck. Backups carry your groups to a new phone.',
    '🎯 Spot match is stricter: a spot that only bites on one current direction says Not today when the water runs the other way.']],
    ['0.12.0', ['👑 Code group leaders: whoever makes a group leads it. Open the group › Members: the leader can remove someone (their phone stops getting posts, and the old invite link stops working; everyone still in the group gets the new link by itself), hand the lead to someone else, and delete any post. In a group made before today, its maker’s phone takes the lead the next time it opens.',
      '🧭 Navigation dashboard: ➤ Go to opens big tiles for the helm: your heading, the course to the spot and which way to steer, speed, distance, time to go, arrival time, how fast you’re really closing, how far off the straight line you’ve drifted, and the depth under you, with the water temperature and current. Hide folds it back to the thin bar, and the app remembers.',
      '🌊 Currents out past the radar: on days the NOAA model’s latest hours miss the radar’s uphill/downhill, the map uses the model’s 24-hour average out there when that matches the radar better, and says so.']],
    ['0.11.0', ['🚤 Landing fish counts: a boat at each landing (Point Loma, Mission Bay, Oceanside, Dana Point, up to Marina del Rey and Oxnard) shows the day’s best catch. Tap it for every boat’s count, the last 3 days, and the top boat. The Today tab adds your harbor’s counts and what’s biting around the Bight. Pick a target fish and the boats show that fish first.',
      '📍 Spot match (Log tab): your spots ranked for right now. Each spot’s own record (current direction and strength, tide, water) against the current, tide and water now, with why. Log the slow stops too (😴 No bite here now) so it learns which current a spot hates.',
      '👥 Crews are now Code groups. Same groups, same invite links.']],
    ['0.10.1', ['⚡ Smoother zooming close in: the rock dots, kelp and shore photos are now drawn in the background too.']],
    ['0.10.0', ['🌙 Screen (Layers → Screen): Bright sun for direct sun (black text, stronger colors), Night for the dark (dark panels, dimmed map, red if you like), and Auto, which goes to Night after dark.',
    '📶 About 40% less data for the depth map: NOAA’s depth tiles now come in a smaller format with the same depths.']],
    ['0.9.12', ['⚡ Smoother zooming: the depth map is now drawn in the background. On a mid-range phone the screen used to freeze for up to 2 seconds while zooming in close; now it’s about a quarter second.']],
    ['0.9.11', ['👁 Color-blind safe colors (Layers → On the map): depth runs yellow to blue, water temperature dark blue to yellow, wind light to dark. About 1 in 12 men can’t tell the classic reds from greens.',
    '👆 Bigger buttons on the right: easier to hit on a rocking boat.']],
    ['0.9.10', ['👆 A tap on the map now shows just the numbers: depth, water, current, wind, bottom. Tap More for where each one comes from and the other buttons (copy GPS, route, log).']],
    ['0.9.9', ['🌿 Kelp now: the app finds this season’s kelp canopy in Sentinel-2 satellite images (refreshed weekly) and draws it as green fronds; tap it to see when the satellite saw it. NOAA’s chart kelp (old surveys) stays as faint symbols.']],
    ['0.9.8', ['🗺️ The sharp 1-meter bottom now loads reliably on a phone connection. Before, a slow connection could leave the zoomed-in map on NOAA’s coarser survey.',
    '✨ Smoother Relief: the faint stripes on flat bottom are gone (the depth data comes in 9-inch steps), and reefs and ledges keep their shape.',
    '🐚 4,000 more bottom samples from USGS seafloor surveys, so La Jolla, San Clemente, Oceanside and the banks show sand, mud, gravel or rock in many more places.']],
    ['0.9.7', ['⛰️ New Relief bottom, like a plotter: red shallows to blue deep water, lit from the northwest, with the chart hidden. 🎨 Fit colors stretches the colors over the depths on screen, so a 30–60 ft reef runs red to blue. Your old styles are still under Map.',
    '🐚 Bottom type, zoomed in close: words for NOAA’s bottom samples (sand, mud, gravel, rock, shells), the state’s rock map in dots, kelp, and eelgrass beds in the bays. Tap anywhere for what’s on the bottom and where that comes from.',
    '🦪 Your own bottom notes: when you save a spot, tag what’s down there (mussels, clams, eelgrass, surfgrass, sand…). Only you see them unless you share the spot.',
    '🔴 Shallow-water warning as red hash lines, set to your depth (Layers or the Bottom bar).',
    '🧹 Less clutter: 4 buttons on the right (tap ⋯ for crosshair, currents, route and track), no zoom buttons on phones (pinch), the key and the Bottom options start folded, and rock is off until you want it.',
    '🏷️ New name: SCB · SoCal Bight. Your spots, catches and settings are all still here.']],
    ['0.9.6', ['🌊 Quick current depth: with the current arrows on, Surface · 50 · 100 · 200 ft sits right beside the current button.',
    '🧭 A tapped current says it’s from the radar and how old it is (NOAA posts the radar a few hours late), and the model’s score shows how it does out past the islands and near shore.',
    '🪨 Zoomed in close, the orange rock is lighter, so the new 1-meter bottom shows through it.',
    '🧹 Fish in Today’s plan are grouped like the Layers buttons, the offline and catch-log text is tidier, the warning pill stays compact on big screens, and a stray test line at the bottom of Layers is gone.']],
    ['0.9.5', ['🗺️ Sharper bottom near shore: zoom in close (U.S. waters out to about 400 ft) and the depths, contours and shading come from the USGS 1-meter survey where it beats NOAA’s, so reefs, ledges and rock piles show. Inside kelp beds and out on the banks, where NOAA’s data is better, it stays NOAA’s.',
    '🌊 Currents below the surface: Layers › Current arrows › 50, 100 or 200 ft. They come from NOAA’s ocean model (nothing measures them day to day), so they’re hollow arrows. Tap the water to see all three depths.',
    '🎣 14 more fish under Layers › Target species, now grouped (offshore, coast, deep reef, bays and surf, cold water): swordfish, opah, barracuda, whitefish, triggerfish, black (giant) sea bass, vermilion, bocaccio, lingcod, spotted bay bass, bonefish, striped bass, and Chinook and coho salmon, each with where to look and CDFW’s current rules. They’re in Today’s plan and the catch log too. Black sea bass and coho can’t be kept, and the app says so.',
    '🛥️ The bait barges have a bait-boat icon now.',
    '✛ The crosshair can reach every edge of the map, even zoomed out (Santa Monica Bay).']],
    ['0.9.4', ['🏝️ New marks around the Coronado Islands: the Rockpile, the Middle Grounds, Pukey Point, Ribbon Kelp and South Kelp Ridge, plus the 371 offshore. They are from public fishing reports, so tap one to see how exact it is.',
    '🎯 Every public spot was checked against NOAA’s depth survey. 21 marks moved onto the real high spot (most by a few hundred yards; the 152, the 302, the 711 and Sixtymile Bank by more), and depths now show what NOAA measured.',
    '🗺️ More map: the panel at the bottom is slimmer when it’s closed.']],
    ['0.9.3', ['🔴 Your boat is easy to see now: a big red arrow that points the way you’re moving (a dot when stopped). It shows as soon as you record a track or use Go to, and the map keeps it on screen.',
      '🛰️ Harbors look like harbors: zoom in on the coast in Bottom view and the land shows aerial photos (streets, docks, jetties, launch ramps) while the water keeps the bottom map. The orange outlines around harbor walls are gone. Layers can turn the photos off.']],
    ['0.9.2', ['👥 Crews: a private group for your fishing buddies. Tap the water and 👥 Tell my crew to send a hot bite or a spot; it shows on their map and in Mine › Crews. Scrambled on your phone before it leaves, so not even our server can read it. Make one in Mine › Crews and send the invite link.']],
    ['0.9.1', ['🪨 Rock near shore now comes from the state’s seafloor survey map, so reefs and kelp-bed rock show from Malibu to the border and around the islands, even zoomed out. Tap a spot for rock or sand. Checked against NOAA’s charted bottom samples, it finds twice as much of the charted rock as the old shading did.']],
    ['0.9.0', ['🌬️ Upwelling ahead: when the NWS forecasts 3 days of NW wind strong enough to pull cold water up along the coast, Today says so (and the Temps bar, for a strong one). Two years of buoys show the coast cools about 1.5°F during wind like that.']],
    ['0.8.9', ['🟢 Water color sees through more cloud: NOAA’s afternoon satellites now fill the spots the morning Sentinel-3 pass lost to the marine layer, matched to Sentinel-3’s level. Near the coast, the newest look is often days fresher.']],
    ['0.8.8', ['🏘️ Town and pier names along the coast, from Malibu to San Quintín: the big towns when zoomed out, the rest and the fishing piers as you zoom in. Turn them off in Layers.']],
    ['0.8.7', ['🗺️ Save the whole map (Today › Ready for the boat): every area from Newport to Isla San Martín, sharper over the coast, islands and banks. About 170 MB, so use Wi-Fi. You can stop it and finish later, or remove it.']],
    ['0.8.6', ['📥 Bring your spots from Navionics (Mine): the steps, and one button that takes the .gpx files. Names, notes and dates come along, and importing twice is safe. Tap a spot to see its note.']],
    ['0.8.5', ['▾ The Temps, Wind and Bottom bars fold away: tap ▾ in the corner for more map, and tap the one-line bar to open it again.']],
    ['0.8.3', ['🛥️ Ready for the boat (Today): one tap saves the map around your harbor out to your trip range, plus the latest chart, wind, currents and tides, with a checklist of what will work with no signal.']],
    ['0.8.2', ['🌊 Wave period and direction: the crosshair box says “6 ft seas at 17 s from NW”, the Seas map labels read 6′ 17s with an arrow the way the waves are going, and the plan flags short, steep seas.']],
    ['0.8.1', ['📤 Send to plotter: in Mine, one button puts all your spots, routes and tracks in a file your chartplotter reads (GPX), or KML for Google Earth.']],
    ['0.8.0', ['🛟 When NOAA has a bad day, the chart keeps the last good copy of that layer and tells you in a Heads up line. Past 24 hours old, the top of the screen says so. It never swaps in a different product.']],
    ['0.7.8', ['💨 Wind map fixed on iPhones: no more missing or mismatched squares of color, and the color now runs to the beach.', '🌬️ Each spot in the plan shows the wind and seas forecast out there, and the plan warns you when it’s rougher offshore than at the harbor.']],
    ['0.7.7', ['🗺️ Bottom view has its own bar: pick the map (Blue, Depth colors, Sharp, Gray, Dark) and tap extras on and off (depth highlight, high spots, steep edges, rocky bottom, wrecks).', '🌡️ Temps bar: Breaks, Degree lines and Highlight a range are one tap now.']],
    ['0.7.6', ['⏱️ Trip length in the plan: Half day, Full day or Long day sets how far it looks, using your boat speed. Every spot shows its run time and when to leave.']],
    ['0.7.5', ['🗓️ Plan for any day: in Today, tap a day (or 📅 Later for a date) and the plan is made for it. The wind map opens on that morning.']],
    ['0.7.4', ['🌊 New button on the right: one tap shows the current arrows, one tap hides them. It works in every view, Wind included.']],
    ['0.7.3', ['💨 A cleaner Wind view: just wind, seas and rain. The crosshair box leads with them at the slider’s time; depth, temperature and current are still there in small type.']],
    ['0.7.2', ['🌡️ Temps has its own bar now: one tap for 🟢 Water color, Best guess or the Latest satellite day, and a line saying where the map comes from.']],
    ['0.7.0', ['🎨 The Bottom map is in color now: blue by depth. Gray is still in Layers › Map tone.', '🛰️ Satellite view: aerial photos of the coast and shallows.',
      '👆 Bigger view buttons up top, and the map key folds away with a tap.', '🌊 Currents out at Cortes and Tanner. Hollow arrows are NOAA’s ocean model, where the radar doesn’t reach.']],
    ['0.6.9', ['💨 Wind map: tap Wind for wind, gusts, seas and rain over 5 days.', '🦑 Live bait from the bait barges, in Today.']],
    ['0.6.8', ['🗓️ Tomorrow’s plan in Today, and backups straight to Google Drive or Files.']]];
  const vnum = v => (v || '0').split('.').reduce((a, x) => a * 1000 + (+x || 0), 0);
  const news = NEWS.filter(([v]) => vnum(v) > vnum(seen)).flatMap(([, l]) => l).slice(0, 6);
  if (seen && seen !== VERSION && ONBOARD && news.length && !/^#(spots|crew)=/.test(location.hash)) setTimeout(() => {
    $('#newsList').innerHTML = news.map(x => `<li>${esc(x)}</li>`).join(''); $('#newsCard').hidden = false; }, 1500);
  $('#newsOk').onclick = () => { $('#newsCard').hidden = true; };
  newsShow = () => { $('#newsList').innerHTML = NEWS.slice(0, 2).flatMap(([, l]) => l).slice(0, 8).map(x => `<li>${esc(x)}</li>`).join(''); $('#newsCard').hidden = false; $('#newsCard').scrollTop = 0; }; }

// ---------- panel ----------
const sheetEl = $('#sheet');
function setSheet(st) { sheetEl.dataset.state = st; sheetEl.classList.toggle('open', st !== 'closed'); homeHook('sheet', st); }
const sheet = open => setSheet(open === undefined ? (sheetEl.dataset.state === 'closed' ? 'half' : 'closed') : open ? (sheetEl.dataset.state === 'closed' ? 'half' : sheetEl.dataset.state) : 'closed');
let drag = null, swallowClick = false;
const peek = () => { const p = parseFloat(getComputedStyle(document.body).getPropertyValue('--peek')); return Number.isFinite(p) ? p : 60; };   // the closed panel's height (app.css; 0 with Home: no tab bar), read when it's needed (Home starts after this file)
const visibleH = () => window.innerHeight - sheetEl.getBoundingClientRect().top;
function dragStart(y) { drag = { y0: y, v0: visibleH(), moved: false, last: y, t: performance.now(), vel: 0 }; }
function dragMove(y) {
  if (!drag) return false; const dy = y - drag.y0;
  if (!drag.moved && Math.abs(dy) < 7) return false;
  drag.moved = true; sheetEl.classList.add('dragging');
  const H = sheetEl.offsetHeight, vis = Math.max(peek(), Math.min(H, drag.v0 - dy)), now = performance.now();
  sheetEl.style.transform = `translateY(${H - vis}px)`;
  drag.vel = (y - drag.last) / Math.max(1, now - drag.t); drag.last = y; drag.t = now;
  return true;
}
function dragEnd() {
  if (!drag) return; const d = drag; drag = null;
  if (!d.moved) return;
  const vis = visibleH(), H = window.innerHeight, snaps = [['closed', peek()], ['half', H * .52], ['full', sheetEl.offsetHeight]];
  let st;
  if (d.vel > .5) st = vis > H * .52 + 60 ? 'half' : 'closed';          // flicked down
  else if (d.vel < -.5) st = vis < H * .52 - 60 ? 'half' : 'full';       // flicked up
  else st = snaps.sort((a, b) => Math.abs(a[1] - vis) - Math.abs(b[1] - vis))[0][0];
  sheetEl.classList.remove('dragging'); sheetEl.style.transform = ''; setSheet(st);
  swallowClick = true; setTimeout(() => { swallowClick = false; }, 350);
}
// capture the pointer only once a drag really starts: capturing on touch-down sends the tap's click to the tab bar, not the tab
for (const el of [$('#grab'), $('.tabs')]) {
  el.addEventListener('pointerdown', e => { if (window.innerWidth >= 900) return; dragStart(e.clientY); drag.pid = e.pointerId; });
  el.addEventListener('pointermove', e => { if (!drag || drag.pid !== e.pointerId) return;
    if (dragMove(e.clientY) && !drag.cap) { drag.cap = true; try { el.setPointerCapture(e.pointerId); } catch (x) { /* not capturable */ } } });
  el.addEventListener('pointerup', dragEnd); el.addEventListener('pointercancel', dragEnd);
}
sheetEl.addEventListener('click', e => { if (swallowClick && e.target.closest('#grab, .tabs')) { e.stopPropagation(); e.preventDefault(); } }, true);
// lists: pull down from the top to shrink the panel; in the half state, swipe up to open it fully
let pull = null;
sheetEl.addEventListener('touchstart', e => { const pnl = e.target.closest('.panel'); if (!pnl || window.innerWidth >= 900) return; pull = { pnl, y: e.touches[0].clientY, on: false }; }, { passive: true });
sheetEl.addEventListener('touchmove', e => {
  if (!pull) return; const y = e.touches[0].clientY, dy = y - pull.y, atTop = pull.pnl.scrollTop <= 0;
  if (!pull.on) {
    if (Math.abs(dy) < 8) return;
    if ((dy > 0 && atTop) || (dy < 0 && sheetEl.dataset.state === 'half' && atTop)) { pull.on = true; dragStart(pull.y); } else { pull = null; return; }
  }
  e.preventDefault(); dragMove(y);
}, { passive: false });
sheetEl.addEventListener('touchend', () => { if (pull && pull.on) dragEnd(); pull = null; });
$('#grab').onclick = () => { if (!swallowClick) sheet(); };
function toolsUI(first) {   // ⋯ folds the occasional tools away; one that's on (crosshair, currents, a route, a recording) stays out
  const open = !!S.toolsOpen, b = $('#btnMore'); $('#tools').classList.toggle('open', open); b.setAttribute('aria-expanded', String(open));
  b.setAttribute('aria-label', open ? 'Fewer map tools' : 'More map tools: crosshair, currents, route and track'); b.title = open ? 'Fewer tools' : 'More tools';
  if (!first) curPickUI();   // the current depth switch sits beside the current button, which may have moved
}
$('#btnMore').onclick = () => { S.toolsOpen = !S.toolsOpen; save(); toolsUI(); };
toolsUI(true);
$('#sheetClose').onclick = () => setSheet('closed');
$('#stamp').onclick = () => { tab('today'); sheet(true); };
let grpMark = null;   // Groups tab: what counted as seen when the tab was opened (its "new" marks stay while it's open)
const tab = name => { $$('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === name)); $$('.panel').forEach(p => { p.hidden = p.id !== 'p-' + name; });
  if (name === 'today') { planDaysUI(); renderBoat(); anchorCard(); renderTides(); renderNow(); loadForecast(); loadMarine(); loadLive(); renderAlerts(); } if (name === 'log') renderLog();
  if (name === 'groups') grpTab(); else grpMark = null; homeHook('tab', name); };
$$('.tabs button').forEach(b => b.onclick = () => { if (swallowClick) return; tab(b.dataset.tab); sheet(true); });
$('#modes').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.mode = b.dataset.mode; S.preset = null;
  if (S.mode === 'temps' && S.ov === 'none') S.ov = 'temp'; apply(); if (D) { water.redraw(); }
  modeTip(S.mode);
  if (S.mode === 'sat' && map.getZoom() < 10) map.setZoom(10);
  if (S.mode === 'wind') { const go = planWx; planWx = null; wxF = null;   // starts at "now", unless a plan just asked for a morning
    if (!W) { toast(navigator.onLine === false ? 'The wind forecast needs a connection the first time.' : 'Loading the wind forecast…');
      loadWind().then(ok => { if (!ok && S.mode === 'wind') toast('The wind forecast isn’t available right now. Try again in a little while.', 4000); else if (ok && S.mode === 'wind') wxAt(go); }); }
    else { windL.repaint(); wxAt(go); } loadLive(); wxUI(); legend(); hud(); } };
$('#presets').onclick = e => { const b = e.target.closest('button'); if (b) setPreset(b.dataset.preset); };
$('#tones').onclick = e => { const b = e.target.closest('button'); if (!b) return; S.tone = b.dataset.tone; apply(); };
// ---------- each view's options bar: Bottom's map styles and one-tap extras; the same strip of extras in Temps ----------
// The extras are the Layers checkboxes by another door: a tap flips the checkbox and lets its own handler do the work.
function botUI() { $('#botBar').hidden = !(S.mode === 'gray' && !navTo && !measuring && $('#readout').hidden); foldUI(); curPickUI(); }
// While the arrows are on, a quick switch for the time (now or a forecast) and the depth sits beside the current button (Layers ›
// Current arrows has the rest). Folded to one small pill that says what the arrows show ("Now", "+12 h", "Now · 50 ft") until
// it's tapped (v0.18: the open rows hid a good piece of the map); a pick, or a tap on the map, folds it again.
let cpOpen = false;
const cpFold = (ms = 0) => { clearTimeout(cpFold.t); cpFold.t = setTimeout(() => { if (cpOpen) { cpOpen = false; curPickUI(); } }, ms); };
function curPickUI() {
  const el = $('#curPick'), btn = $('#btnCur'); if (!el || !btn) return;
  const deep = !!(C && C.D && C.D.length), ahead = !!fcAhead() || fcOk(frameTime(6));
  const show = (deep || ahead) && curShown() !== 'off' && !navTo && !measuring && $('#readout').hidden && btn.offsetParent !== null;
  el.hidden = !show; if (!show) { cpOpen = false; return; }
  $('#cpDepth').hidden = !deep; $('#cpAhead').hidden = !ahead;
  const d = curDepthOn(), sum = `${fcAhead() ? `+${fcAhead()} h` : deep && !ahead ? 'Surface' : 'Now'}${d ? ` · ${d} ft` : ''}`, mini = $('#cpMini');
  el.classList.toggle('open', cpOpen); mini.textContent = `${sum} ▾`; mini.setAttribute('aria-expanded', String(cpOpen));
  mini.setAttribute('aria-label', `Current arrows: ${sum}. Tap to change the time or depth.`);
  const r = btn.getBoundingClientRect(), h = el.offsetHeight, box = $('#hud').getBoundingClientRect(); let top = r.top + r.height / 2 - h / 2;
  if (!cpOpen && box.height && top < box.bottom + 4 && top + h > box.top - 4) top = box.top - h - 6;   // folded, it never covers the crosshair's numbers (Dec 22: it did on an iPhone): just above them instead
  el.style.top = `${Math.round(top)}px`; el.style.right = `${Math.round(innerWidth - r.left + 8)}px`;
}
if (window.ResizeObserver) new ResizeObserver(() => curPickUI()).observe($('#hud'));   // the box comes, goes and grows with what it has to say
addEventListener('resize', () => curPickUI());
// ---------- the view bars fold away ----------
// Each view's bar (Bottom, Temps, Wind) folds down to one line with its ▾ and opens again with a tap on that line. Remembered
// per view (S.fold), so the map can have the room while the choices stay one tap away.
const FOLD = { botBar: 'bottom', dayBar: 'temps', wxBar: 'wind' };
function foldSum(k) {
  if (k === 'temps') { const src = $('#srcPick button.on'), warn = $('#tbNote').classList.contains('warn');
    return `${warn ? '⚠️ ' : ''}${S.ov === 'chl' ? '🟢 Water color' : `🌡 Temperature${src ? ` · ${src.textContent.trim()}` : ''}`}`; }
  if (k === 'bottom') { const n = $$('#botOpts button.on').length;
    return `🗺 ${{ relief: 'Relief', color: 'Blue', bands: 'Depth colors', sharp: 'Sharp', gray: 'Gray', dark: 'Dark' }[S.tone] || 'Relief'} map${n ? ` · ${n} extra${n > 1 ? 's' : ''} on` : ''}`; }
  return `💨 ${{ wind: 'Wind', gust: 'Gusts', seas: 'Seas', rain: 'Rain' }[S.wxv] || 'Wind'} · ${$('#wxLabel').textContent}`;
}
function foldUI() {
  const f = S.fold || {};
  for (const [id, k] of Object.entries(FOLD)) {
    const bar = $('#' + id), on = !!f[k], b = bar.querySelector('.barfold'); bar.classList.toggle('folded', on);
    b.textContent = on ? '▴' : '▾'; b.setAttribute('aria-expanded', String(!on)); b.setAttribute('aria-label', on ? 'Show the options' : 'Hide these options');
    if (on) setIc(bar.querySelector('.barsum'), foldSum(k));
  }
}
for (const [id, k] of Object.entries(FOLD)) $('#' + id).addEventListener('click', e => {
  const folded = $('#' + id).classList.contains('folded');
  if (!e.target.closest('.barfold') && !(folded && e.target.closest('.barsum'))) return;
  S.fold = { ...(S.fold || {}), [k]: !folded }; save(); foldUI();
});
function optsUI() {
  $$('.optrow button[data-opt]').forEach(b => { const on = !!$('#' + b.dataset.opt).checked; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
  $$('#botStyle button').forEach(b => { const on = b.dataset.tone === S.tone; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
  $('#obBand').textContent = `Highlight ${Math.min(S.dMin, S.dMax)}–${Math.max(S.dMin, S.dMax)} ft`;
  $('#obFit').hidden = S.tone !== 'relief'; $('#obShallow').textContent = `Shallow: under ${S.dShallowFt} ft`;
  $('#obTemp').textContent = `Highlight ${Math.min(S.tMin, S.tMax)}–${Math.max(S.tMin, S.tMax)}°`;
}
$('#botStyle').onclick = e => { const b = e.target.closest('button[data-tone]'); if (!b) return; S.tone = b.dataset.tone; apply();
  if (S.tone === 'relief') toast(map.getZoom() < 9 ? 'Relief: zoom in a little for the depth colors.' : `Relief: ${S.cvd ? 'yellow shallows to blue' : 'red shallows to blue'} deep water, lit from the northwest, with the chart hidden. Slide “Chart on top” to bring it back.`, 3600, 'under');
  else if (S.tone === 'sharp') toast('Sharp: light from the northwest, relief exaggerated. Ledges, banks and canyon walls stand out.', 3200, 'under');
  else if (S.tone === 'bands') toast(map.getZoom() < 9 ? 'Depth colors: zoom in a little to see them.' : 'Depth colors: each depth range has its own color. The key has the numbers.', 3200, 'under'); };
for (const id of ['botOpts', 'tempOpts']) $('#' + id).onclick = e => { const b = e.target.closest('button[data-opt]'); if (!b) return;
  const c = $('#' + b.dataset.opt); c.checked = !c.checked; c.dispatchEvent(new Event('change', { bubbles: true })); optsUI(); };
$('#tbNote').onclick = () => { const n = $('#tbNote'), w = n.classList.contains('warn');   // a heads-up opens in full on the first tap and Today (where it's spelled out) on the next; an upwelling outlook opens Today
  if (n.classList.contains('upw') || (w && n.classList.contains('open'))) { n.classList.remove('open'); n.setAttribute('aria-expanded', 'false'); tab('today'); sheet(true); }
  else n.setAttribute('aria-expanded', String(n.classList.toggle('open'))); };
new MutationObserver(() => botUI()).observe($('#readout'), { attributes: true, attributeFilter: ['hidden'] });
new MutationObserver(() => { botUI(); document.body.classList.toggle('routing', !$('#routebar').hidden); }).observe($('#routebar'), { attributes: true, attributeFilter: ['hidden'] });   // the route bar needs the room the last round button takes
function setOv(v) {
  S.ov = v; S.preset = null; if (S.ov === 'chl' && !(D && D.chl)) { S.ov = 'temp'; toast('No water-color data in today’s build.'); }
  if (S.ov === 'chl' && dayIdx != null) setDay(null);   // water color has no satellite days: back to today
  if (S.ov !== 'none') S.mode = 'temps'; else if (S.mode === 'temps') S.mode = 'gray'; apply(); if (D) { computeRange(); water.redraw(); legend(); }
}
$('#overlays').onclick = e => { const b = e.target.closest('button'); if (b) setOv(b.dataset.ov); };
for (const [id, k] of [['contrast', 'contrast'], ['chartOp', 'chartOp'], ['ovOp', 'ovOp']]) $('#' + id).addEventListener('input', e => { S[k === 'chartOp' && reliefOn() ? 'chartOpR' : k] = +e.target.value; apply(); });
$('#stretch').onchange = e => { S.stretch = e.target.checked; computeRange(); water.redraw(); apply(); };
for (const [id, k] of [['lBreaks', 'breaks'], ['lIso', 'iso'], ['lFm', 'fm'], ['lSpots', 'spots'], ['lBuoys', 'buoys'], ['lMarks', 'marks'], ['lCatches', 'catches']]) $('#' + id).onchange = e => { S[k] = e.target.checked; apply(); };
const MODE_TIP = {
  chart: 'Chart: the NOAA nautical chart.',
  gray: 'Bottom: the seafloor, colored by depth like a plotter’s relief map. Reefs, ledges and humps stand out.',
  sat: `Satellite: aerial photos of the coast and shallows (they fade out past about 50 ft). Zoom in to see them.`,
  temps: 'Temps: water temperature, or tap 🟢 Water color at the bottom for plankton and bait water.',
  wind: 'Wind: the 5-day forecast. Tap the water for that spot hour by hour.',
};
function modeTip(m) {   // the first time each view is picked, one short line under the buttons (it never blocks a tap)
  const seen = store.get('modeTips', {}); if (!ONBOARD || seen[m] || !MODE_TIP[m]) return;
  seen[m] = 1; store.set('modeTips', seen); toast(MODE_TIP[m], 3500, 'under');
}
$('#legend').addEventListener('click', e => { if (e.target.closest('a,button,input')) return; S.legMini = !S.legMini; save(); legend(); });
$('#lWind').onchange = e => { S.wind = e.target.checked; apply(); if (S.wind) { drawWx(); loadLive(); } };
$('#lBait').onchange = e => { S.bait = e.target.checked; apply(); };
$('#lCounts').onchange = e => { S.counts = e.target.checked; apply(); renderLand(); if (!S.counts) $('#landCard').hidden = true; };
$('#lPlaces').onchange = e => { S.places = e.target.checked; save(); drawPlaces(); };
$('#lCrew').onchange = e => { S.crew = e.target.checked; save(); drawCrew(); drawLive(); };
$('#lLand').onchange = e => { S.landPhoto = e.target.checked; apply(); if (S.landPhoto && S.mode !== 'gray') toast('Land photos show in the Bottom view when you zoom in on the coast.', 3500); };
// ---------- towns and piers along the coast (data/places.json: NOAA's charts, built by pipeline/places.py) ----------
// Big and landmark towns from zoom 8, the rest from 10, piers from 11. Labels that would overlap one already placed are
// left out (the bigger towns go first), so the coast never turns into a pile of names.
let PLACES = null;
const placesL = L.layerGroup().addTo(map);
async function loadPlaces() { try { PLACES = await fetch('data/places.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); } catch (e) { PLACES = null; } drawPlaces(); }
// Canyon names on the water (Kyle, Dec 22; spec: Canyon names on the map), from zoom 9: names only, never a spot or a Trip plan ground. One that has a pin
// sits under it while the pin's own name is hidden, and gives way to that name from zoom 11.
function canyonNames(z) {
  const pins = map.hasLayer(spotsL);
  return (Array.isArray(PLACES.canyons) ? PLACES.canyons : []).filter(c => c && typeof c.n === 'string' && c.n && Number.isFinite(c.lat) && Number.isFinite(c.lon) && !(c.spot && pins && z >= 11))
    .map(c => ({ n: c.n, ll: L.latLng(c.lat, c.lon), r: 1.6, k: 'canyon', note: c.note, pin: !!c.spot && pins }));
}
// a name's real width in this phone's own lettering (it differs by a quarter from phone to phone), so a canyon's name never runs into another
let plcCtx = null; const plcW = new Map();
function placeWidth(x) {
  const k = `${x.k} ${x.r === 1} ${x.n}`; let w = plcW.get(k);
  if (w == null) { plcCtx = plcCtx || document.createElement('canvas').getContext('2d'); plcCtx.font = `${x.k === 'town' ? '' : 'italic '}${x.k === 'canyon' ? 700 : x.k === 'pier' ? 600 : x.r === 1 ? 750 : 650} ${x.r === 1 ? 14 : x.k === 'pier' ? 12 : 12.5}px system-ui, -apple-system, "Segoe UI", sans-serif`;
    w = plcCtx.measureText(x.n).width + x.n.length * .14 + (x.k === 'pier' ? 14 : 0); plcW.set(k, w); }
  return w;
}
function drawPlaces() {
  placesL.clearLayers(); if (!PLACES || S.places === false) return;
  const z = map.getZoom(), vb = map.getBounds().pad(.15), taken = [];
  // Dec 12 small bug (place names covered): a buoy's temperature chip (42 x 20, on the buoy) is taken room too, so a town's name moves
  // above or below it, as it does for another name, or is left out
  if (D && D.buoys && map.hasLayer(buoysL)) for (const b of D.buoys) if (b.f24 != null) { const p = map.latLngToContainerPoint([b.lat, b.lon]); taken.push({ l: p.x - 21, r: p.x + 21, t: p.y - 10, b: p.y + 10 }); }
  const items = [...PLACES.towns.map(t => ({ n: t[0], ll: L.latLng(t[1], t[2]), r: t[3], k: 'town' })), ...PLACES.piers.map(p => ({ n: p[0], ll: L.latLng(p[1], p[2]), r: 1.5, k: 'pier' })), ...canyonNames(z)]   // piers after the big towns, before the small ones
    .filter(x => (x.k === 'canyon' ? z >= 9 : x.k === 'pier' ? z >= 11 : x.r === 1 ? z >= 8 : z >= 10) && vb.contains(x.ll)).sort((a, b) => a.r - b.r);
  const pins = map.hasLayer(spotsL) ? visibleSpots().map(s => { const p = map.latLngToContainerPoint([s.lat, s.lon]); return { l: p.x + 2, r: p.x - 2, t: p.y - 8, b: p.y + 8 }; }) : [];   // (a pin's rim may touch the end of a name, never sit on it)
  for (const x of items) {
    const pt = map.latLngToContainerPoint(x.ll), w = x.n.length * (x.r === 1 ? 7.6 : 6.8) + (x.k === 'pier' ? 14 : 0), h = x.note ? 30 : 17, mw = placeWidth(x), cyn = x.k === 'canyon';
    // a pier's name sits seaward (west) of it; a town's name goes on its spot, or just above or below it when that's taken
    const tries = x.k === 'pier' ? [0] : x.pin ? [0, 5, -5, 35, -35].flatMap(dx => [[x.note ? 23 : 17, dx], [x.note ? -23 : -17, dx]]) : x.k === 'canyon' ? [0, -15, 15, 30, [0, 25], [15, 25], [30, 25], [0, -25], [15, -25]] : [0, -15, 15], free = (t, off) => { const [dy, dx = 0] = [t].flat(); const bx = x.k === 'pier' ? { l: pt.x - w, r: pt.x + 6, t: pt.y - h / 2, b: pt.y + h / 2 }
      : { l: pt.x + dx - w / 2, r: pt.x + dx + w / 2, t: pt.y + dy - h / 2, b: pt.y + dy + h / 2 }; const c = (bx.l + bx.r) / 2; [bx.L, bx.R] = x.k === 'pier' ? [bx.r - mw, bx.r] : [c - mw / 2, c + mw / 2]; bx.cyn = cyn;
      return [...taken, ...(off || [])].some(o => { const real = cyn || o.cyn, [l, r] = real ? [bx.L, bx.R] : [bx.l, bx.r], [ol, or] = real && o.L != null ? [o.L, o.R] : [o.l, o.r]; return l < or + 4 && r > ol - 4 && bx.t < o.b && bx.b > o.t; }) ? null : bx; };
    let dy = null, dx = 0, bx = null; for (const off of !cyn ? [null] : z < 10 ? [pins] : [pins, null]) { for (const t of tries) { bx = free(t, off); if (bx) { [dy, dx = 0] = [t].flat(); break; } } if (bx) break; }   // a canyon's name keeps off the spots' pins, or waits for zoom 10
    if (!bx) continue;
    taken.push(bx);
    placesL.addLayer(L.marker(x.ll, { pane: 'places', interactive: false, keyboard: false,
      icon: L.divIcon({ className: `plc ${x.k} r${Math.floor(x.r)}`, html: `<span${dy ? ` style="margin:${dy}px 0 0 ${dx}px"` : ''}>${esc(x.n)}${x.k === 'pier' ? '<i></i>' : ''}${x.note ? `<small>${esc(x.note)}</small>` : ''}</span>`, iconSize: [0, 0] }) }));
  }
}
map.on('zoomend moveend', () => drawPlaces());
$('#tBand').onchange = e => { S.tBand = e.target.checked; S.preset = null; if (S.tBand && S.mode !== 'temps') { S.mode = 'temps'; if (S.ov !== 'temp') S.ov = 'temp'; } apply(); };
for (const id of ['tMin', 'tMax']) $('#' + id).addEventListener('change', e => { const v = +e.target.value; if (Number.isFinite(v) && v >= 45 && v <= 90) S[id] = Math.round(v * 2) / 2; S.tBand = true; S.preset = null; apply(); });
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
const setPort = v => {
  const changed = +v !== S.port;
  S.port = +v;
  if (changed) $('#planPort').value = String(S.port);
  if (changed && planRevision) invalidateTripPlan('Harbor changed. Make a new plan to check warnings for this harbor.');
  baitAll = false; save(); $('#port').value = $('#port2').value = S.port; renderSpots(); renderMine(); loadTides().then(renderBoat, renderBoat); renderCurrent(); renderNow(); loadForecast(); planDaysUI(); renderBoat(); mfPick = 0; renderAlerts(); renderMarine(); loadMarine(); renderBait(); renderLand(); upUI(); hud(); homeHook('port'); };
$('#btnCur').onclick = () => {   // one tap on, one tap off, in whatever view is showing
  if (!C) { toast('The currents haven’t loaded yet. Try again in a moment.'); return; }
  const on = curShown() !== 'off';
  if (S.mode === 'wind') S.wxCur = !on;
  else if (on) { S.curLast = S.cur; S.cur = 'off'; } else S.cur = S.curLast || 'now';
  apply();
  const windArrows = S.mode === 'wind' && (S.wxv === 'wind' || S.wxv === 'gust');
  toast(on ? 'Current arrows off.' : map.getZoom() > 13 ? 'Current arrows on. Zoom out a little to see them (one every 2 km).'
    : windArrows ? 'Current arrows on: the colored ones. The white arrows are the wind.'
    : `Current arrows on${curDepthOn() ? ` at ${curDepthOn()} ft (model)` : ''}${curShown() === 'day' ? ' (24-hour average)' : ''}. They point where the water is going.`, 2800, 'under');
};
$('#cpMini').onclick = e => { e.stopPropagation(); cpOpen = true; curPickUI(); };
map.on('click movestart', () => cpFold());
$('#cpAhead').onclick = e => { const b = e.target.closest('button[data-ahead]'); if (!b) return;   // the arrows, some hours ahead (surface only: nothing forecasts the water below)
  cpFold(450); curAhead = +b.dataset.ahead; if (curAhead) { S.curDepth = 0; if (S.cur === 'off') S.cur = S.curLast || 'now'; } apply(); legend();
  if (curAhead) {
    const ll = map.getCenter(), t = frameTime(curAhead), f = fcAt(ll.lat, ll.lng, t);
    toast(`Current forecast · ${radarStamp.format(t)}. ${f ? forecastLabel(f) : 'No forecast at map center.'} Tap for local coverage.`, 5200, 'under');
  } else toast(`Radar grids · ${gridSummary()}`, 4000, 'under');
};
$('#curDepth').onclick = $('#curPick').onclick = e => { const b = e.target.closest('button[data-depth]'); if (!b) return; curAhead = 0; cpFold(450);
  S.curDepth = +b.dataset.depth; if (S.cur === 'off') S.cur = S.curLast || 'now'; apply(); legend();
  toast(S.curDepth ? `Current at ${S.curDepth} ft: NOAA’s ocean model (hollow arrows), not a measurement. Tap the water to compare depths.` : 'Current at the surface: HF radar where it reaches.', 4000); };
$('#curMode').onclick = e => { const b = e.target.closest('button[data-cur]'); if (!b) return; S.cur = b.dataset.cur; if (S.cur !== 'off') S.curLast = S.cur; apply();
  if (S.cur !== 'off' && map.getZoom() > 13) toast('Zoom out a little to see the current arrows (one every 2 km).'); };
$('#port').onchange = e => setPort(e.target.value);
$('#port2').onchange = e => setPort(e.target.value);

function renderSpots() {
  const port = SP.ports[S.port], pp = port ? L.latLng(port.lat, port.lon) : null;
  const tt = todayTemp(), rows = visibleSpots().map(s => ({ s, d: pp ? nmBetween(pp, L.latLng(s.lat, s.lon)) : 0, t: tt ? tt(s.lat, s.lon) : null })).sort((a, b) => a.d - b.d);
  const cur = s => { if (bayAt(s.lat, s.lon)) return ' · Bay: tide sets the flow'; if (!C) return ''; const cd = curDesc(curAt(s.lat, s.lon, 'now')); return cd ? ` · current ${esc(curShort(cd))}` : ''; };   // Dec 15 review: the radar reads the ocean, not a bay
  const off = s => areaIssue(L.latLng(s.lat, s.lon), areaFish());
  $('#spotList').innerHTML = rows.map(({ s, d, t }) => ({ s, d, t, o: off(s) })).map(({ s, d, t, o }) => `<li${o ? ' class="spot-off"' : ''}><span class="t">${esc(s.n)}<small>${o ? `<b>${o.word}</b> · ` : ''}${s.dep ? esc(s.dep) + ' · ' : ''}${d.toFixed(1)} nm at ${pp ? brg3(bearing(pp, L.latLng(s.lat, s.lon))) : '—'}°T${cur(s)}</small></span>
    <span class="v">${t != null ? t.toFixed(1) + '°' : '—'}</span><button type="button" data-spot="${esc(s.id)}">Show</button>${o ? '' : `<button type="button" data-nav="${esc(s.id)}" aria-label="Go to"><i class="ic ic-go" aria-hidden="true"></i></button>`}</li>`).join('');
  spotsNote(rows.length);
}
function spotsNote(n = visibleSpots().length) {
  const port = SP.ports[S.port], t = tempsLook();
  $('#spotsNote').textContent = port ? `${n} spots, nearest first from ${port.n}.${t ? ` Temperatures are from ${t.words}.` : ''}` : '';
}
$('#spotList').addEventListener('click', e => { const n = e.target.closest('button[data-nav]'); if (n) { const s = SP.spots.find(x => x.id === n.dataset.nav); if (s) startNav(L.latLng(s.lat, s.lon), s.s); return; }
  const b = e.target.closest('button[data-spot]'); if (!b) return; const s = SP.spots.find(x => x.id === b.dataset.spot);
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
let tideData = null, tideErr = '', tideFor = '', tideRequest = 0, harborTideCached = false;
const tideStation = () => { const port = SP.ports[S.port]; if (!port) return null; return 'tide' in port ? port.tide : (CFG.tides[port.n] || null); };   // spots.json "tide" (null: none near)
async function loadTides() {
  const request = ++tideRequest;
  const st = tideStation();
  if (!st) { tideData = null; tideFor = ''; harborTideCached = false; renderTides(); homeHook('draw'); return; }
  const y = laParts(new Date(Date.now() - 864e5)), begin = `${y.year}${y.month}${y.day}`, key = `tide.${st[0]}.${begin}`;
  tideErr = '';
  if (tideFor !== key) {
    tideFor = key; tideData = null; harborTideCached = false;
    renderTides(); homeHook('draw');
  }
  let data = store.get(key, null);
  if (!Array.isArray(data) || !data.length || data.some(q => !q || typeof q.h !== 'boolean' || !Number.isFinite(q.v) || typeof q.t !== 'string')) data=null;
  const fromCache = !!data;
  if (!data) {
    try {
      const url = `${CFG.tideApi}?product=predictions&application=SoCalFishCharts&begin_date=${begin}&range=96&datum=MLLW&station=${st[0]}&time_zone=lst_ldt&units=english&interval=hilo&format=json`;
      const response = await fetch(url);
      if (!response.ok) throw new Error('prediction service unavailable');
      const j = await response.json();
      // A late station response must not evict a newer harbor's saved predictions.
      if (request !== tideRequest || tideFor !== key) return;
      if (!j.predictions) throw new Error(j.error && j.error.message ? j.error.message : 'no predictions');
      data = j.predictions.filter(q=>q && ['H','L'].includes(q.type) && typeof q.t==='string' &&
        (typeof q.v==='number'||(typeof q.v==='string'&&q.v.trim())) && Number.isFinite(+q.v))
        .map(q => ({ t: q.t, v: +q.v, h: q.type === 'H' }));
      if (!data.length) {data=null; throw new Error('no valid predictions');}
      for (let i = localStorage.length - 1; i >= 0; i--) { const k = localStorage.key(i); if (k && k.startsWith('sfc.tide.') && k !== 'sfc.' + key) localStorage.removeItem(k); }
      store.set(key, data);
    } catch (e) { if (request !== tideRequest) return; tideErr = navigator.onLine === false ? 'offline' : String(e.message || e); }
  }
  if (request !== tideRequest || tideFor !== key) return;
  harborTideCached = fromCache;
  tideData = data; renderTides(); homeHook('draw');
}
function renderTides() {
  const port = SP.ports[S.port], st = tideStation(); if (!port) return;
  const now = new Date(), today = laDay(now), nowMin = laMin(now);
  const noon = d => { const p = laParts(d); return new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 20)); };
  const sun = sunTimes(noon(now), port.lat, port.lon), mo = moon(now);
  const moonTxt = `${mo.name}, ${Math.round(mo.lit * 100)}% lit${mo.toFull < 7 && mo.toFull > .5 ? ` · full in ${Math.round(mo.toFull)} day${Math.round(mo.toFull) === 1 ? '' : 's'}` : mo.toNew < 7 && mo.toNew > .5 ? ` · new in ${Math.round(mo.toNew)} day${Math.round(mo.toNew) === 1 ? '' : 's'}` : ''}`;
  $('#sunFacts').innerHTML = [['First light', fmtClock.format(sun.dawn)], ['Sunrise', fmtClock.format(sun.rise)], ['Sunset', fmtClock.format(sun.set)], ['Last light', fmtClock.format(sun.dusk)], ['Moon', moonTxt]]
    .map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('');
  if (!st) { $('#tideChart').innerHTML = ''; $('#tideList').innerHTML = ''; $('#tideNote').textContent = `NOAA has no tide prediction station near ${port.n}.`; return; }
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
  $('#tideNote').textContent = (harborTideCached ? 'Saved · ' : '') + `NOAA tide predictions for ${st[1]} (station ${st[0]}), feet above mean lower low water. Shading marks first and last light. Times are Pacific.`;
}
setInterval(() => { if (!$('#p-today').hidden) renderTides(); }, 300000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && tideFor && !tideFor.endsWith(laParts(new Date(Date.now() - 864e5)).day)) loadTides(); });

function renderToday() {
  const h = D.headline, st = D.stats;
  $('#h1').textContent = h.h1;
  $('#lede').innerHTML = esc(h.lede).replace(/&lt;(\/?)strong&gt;/g, '<$1strong>');
  $('#facts').innerHTML = [
    ['Buoys through', h.buoyEnd],
    ['Sharp satellite', D.sdays.length ? `${lab(D.sdays[0])}–${lab(D.sdays[D.sdays.length - 1])}` : 'not in this build: NOAA’s sharp map didn’t download, so the chart is the blend tuned to the buoys, with no temperature breaks'],
    ['Satellite blend', `${lab(D.days[0])}–${lab(D.days[D.days.length - 1])}`],
    ['Water color', D.chl ? `newest clear view per spot: ${D.chl.days.map((_, i) => chlDay(i)).join(', ')}` : 'not in today’s build'],
  ].map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b)}</dd>`).join('');
  $('#buoyTable tbody').innerHTML = D.buoys.map(b => `<tr><td>${esc(b.name.split(/[-,(]/)[0].trim())}<br><span class="fine">${esc(b.id)}${b.used ? '' : ' · not used'}</span></td><td class="n">${b.f != null ? b.f.toFixed(1) + '°' : '—'}</td><td class="n">${b.f24 != null ? b.f24.toFixed(1) + '°' : '—'}</td></tr>`).join('');
  const m = h.buoyEnd.match(/^(\w+) \w+ \d+, (.+?) PST$/);
  stampTxt = `buoys ${m ? m[1] + ' ' + m[2] : h.buoyEnd}`; paintStamp();
}
// the temperatures' day as the stamp says it: the newest sharp satellite day (Home's chip says the same, through these). A build
// without NOAA's sharp map (pipeline SFC_BLEND_FALLBACK: stats.src 'blend') has no sharp day: the blend's day, and it says "blend"
const tempsBlend = () => !!(D && D.stats && D.stats.src === 'blend');
const tempsDay = () => (D && D.stats && (D.stats.fromSharp || (tempsBlend() && D.stats.blendDay))) || null;
const tempsLabel = () => { const t = tempsLook(); return t ? `Temps ${lab(t.day)}${tempsBlend() ? ' · blend' : ''}${t.aged ? ` · ${daysOld(t.days)}` : ''}` : null; };   // the age joins once it's old (tempsLook)

// ---------- latest buoy and shore readings (data/now.json, rebuilt every 2 hours with quality checks) ----------
let NOW = null;
function nearestObs(ll, key, maxNm = 35) {
  if (!NOW) return null; let best = null;
  for (const s of NOW.stations) { if (s[key] == null) continue; const nm = nmBetween(ll, L.latLng(s.lat, s.lon)); if (nm <= maxNm && (!best || nm < best.nm)) best = { ...s, nm }; }
  return best;
}
const fromDir = deg => deg == null ? '' : COMPASS[Math.round(deg / 22.5) % 16];
// v0.18.4: a buoy reading used to show a clock time only, so last night's 7:50 PM read as tonight's. Now: the day when it isn't today, the age past
// 90 minutes, a warning past 3 hours, and nothing shown as "now" past 12 hours.
const obsAgeH = t => t ? (Date.now() - Date.parse(t.replace('Z', ':00Z'))) / 36e5 : Infinity;
const obsTime = t => { if (!t) return ''; const d = new Date(t.replace('Z', ':00Z')), h = (Date.now() - d) / 36e5;
  return `${laDay(d) !== laDay(new Date()) ? fmtWkd.format(d) + ' ' : ''}${fmtClock.format(d)}${h >= 1.5 ? ` (${Math.round(h)} h old)` : ''}${h > 3 ? ' ⚠️ old reading' : ''}`; };
async function loadNow() {
  try { NOW = await fetch('data/now.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); } catch (e) { return; }
  renderNow();
}
const harborPoint = (nm = 1.5, port = SP.ports[S.port]) => { if (!port) return null; const r = nm / 60, a = (port.out ?? 240) * Math.PI / 180;   // out: the harbor's way to open water (spots.json)
  return L.latLng(+(port.lat + r * Math.cos(a)).toFixed(4), +(port.lon + r * Math.sin(a) / Math.cos(port.lat * Math.PI / 180)).toFixed(4)); };
function renderNow() {
  const port = SP.ports[S.port], hp = harborPoint(); if (!port || !hp) return;
  const rows = []; let tooOld = 0;
  if (NOW) {
    const young = (o, k) => { if (o && obsAgeH(o[k]) > 12) { tooOld++; return null; } return o; };
    let wv = nearestObs(hp, 'waveFt', 25), wd = nearestObs(hp, 'windKn', 25), off = NOW.stations.filter(s => s.windKn != null && /^46/.test(String(s.id)) && !(wd && s.id === wd.id) && nmBetween(hp, L.latLng(s.lat, s.lon)) <= 70).sort((a, b) => nmBetween(hp, L.latLng(a.lat, a.lon)) - nmBetween(hp, L.latLng(b.lat, b.lon)))[0], wt = nearestObs(hp, 'waterF', 25);
    wv = young(wv, 'waveT'); wd = young(wd, 'windT'); off = young(off, 'windT'); wt = young(wt, 'waterT');
    if (wv) rows.push(['Waves', `${wv.waveFt.toFixed(1)} ft${wv.waveS ? ` @ ${wv.waveS} s` : ''}${wv.waveDir != null ? ` from ${fromDir(wv.waveDir)}` : ''}`, `${wv.name} buoy, ${wv.nm.toFixed(0)} nm · ${obsTime(wv.waveT)}`]);
    if (wd) rows.push(['Wind', `${Math.round(wd.windKn)} kn${wd.windDir != null ? ` from ${fromDir(wd.windDir)}` : ''}${wd.gustKn != null ? `, gusts ${Math.round(wd.gustKn)}` : ''}`, `${wd.name}, ${wd.nm.toFixed(0)} nm · ${obsTime(wd.windT)}`]);
    if (off) rows.push(['Offshore wind', `${Math.round(off.windKn)} kn from ${fromDir(off.windDir)}${off.gustKn != null ? `, gusts ${Math.round(off.gustKn)}` : ''}`, `${off.name} buoy · ${obsTime(off.windT)}`]);
    if (wt) rows.push(['Water', `${wt.waterF.toFixed(1)}°F`, `${wt.name} · ${obsTime(wt.waterT)}`]);
  }
  $('#nowFacts').innerHTML = rows.map(([a, b, c]) => `<dt>${esc(a)}</dt><dd><strong>${esc(b)}</strong><br><span class="fine">${emo(esc(c))}</span></dd>`).join('');
  const live = LIVE.map(o => ({ ...o, nm: nmBetween(hp, L.latLng(o.lat, o.lon)) })).filter(o => o.nm <= (port.mx ? 40 : 60)).sort((a, b) => a.nm - b.nm).slice(0, 6);   // (none of San Diego's for Ensenada)
  $('#liveWind').innerHTML = live.length ? `<h2>Live wind at shore and island stations</h2><table class="livewind"><tbody>${live.map(o => `<tr>
    <td>${esc(o.name)}<br><span class="fine">${o.nm.toFixed(0)} nm away · ${esc(ageTxt(o.t))}</span></td>
    <td class="n"><b class="${o.kn < 1 ? 'w0' : wcls(o.kn)}">${o.kn < 1 ? 'Calm' : `${windArrow(o.dir)}${Math.round(o.kn)}<small> kn</small>`}</b><br><span class="fine">${o.kn < 1 ? '&nbsp;' : esc(`${o.dir != null ? `from ${fromDir(o.dir)}` : 'variable'}${o.gust != null && o.gust > o.kn + 2 ? `, gusts ${Math.round(o.gust)}` : ''}`)}</span></td></tr>`).join('')}</tbody></table>
    <p class="fine">Arrows point where the wind blows. Island and airport readings are hourly; pier readings every 6 minutes.${live.some(o => o.visMi != null && o.visMi < 3) ? ' <strong>Fog or haze:</strong> ' + esc(live.filter(o => o.visMi != null && o.visMi < 3).map(o => `${o.name} ${o.visMi < 1 ? 'under 1' : o.visMi.toFixed(0)} mi`).join(', ')) + ' visibility.' : ''}</p>` : '';
  setIc($('#qcNote'), (tooOld ? `⚠️ The buoy readings saved on this phone are over 12 hours old${NOW && NOW.built ? ` (from ${fmtStamp.format(Date.parse(NOW.built))})` : ''}, so they aren’t shown as the sea right now. ` : '') + qcLine());
  $('#nowBox').hidden = !rows.length && !live.length;
  homeHook('draw');
}
function qcLine() {   // what the automatic checks threw out in this update
  const parts = [];
  if (NOW && NOW.qc) { const q = NOW.qc, n = (q.range || 0) + (q.spike || 0) + (q.stuck || 0) + (q.neighbor || 0);
    parts.push(n ? `${n} bad buoy reading${n === 1 ? '' : 's'} dropped (${[q.spike && `${q.spike} spike${q.spike > 1 ? 's' : ''}`, q.stuck && `${q.stuck} stuck sensor${q.stuck > 1 ? 's' : ''}`, q.neighbor && `${q.neighbor} far off its neighbors`, q.range && `${q.range} impossible`].filter(Boolean).join(', ')})` : 'every buoy reading passed'); }
  if (C && C.grids) { const w = C.grids.reduce((a, g) => a + ((g.qc && g.qc.fast) || 0) + ((g.qc && g.qc.wild) || 0), 0); parts.push(w ? `${w} wild radar arrow${w === 1 ? '' : 's'} dropped` : 'every radar arrow passed');
    const gm = curModel(); if (gm && gm.qc && gm.qc.agreeNow != null && gm.qc.nNow >= 30) parts.push(`out past the islands the current model matched the radar ${Math.round(gm.qc.agreeNow * 100)}% of the time`); }
  return parts.length ? `Quality checks this update: ${parts.join('; ')}. NOAA’s own checks run first; anything that fails both is left out.` : '';
}

// ---------- NWS wind and wave forecast for a point just off the harbor (api.weather.gov) ----------
const isoDur = s => { const m = /P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?/.exec(s || '') || []; return ((+m[1] || 0) * 24 + (+m[2] || 0)) * 3600e3 + (+m[3] || 0) * 6e4; };
var fcOkAt = 0, windOkAt = 0;   // fixes-data: when the forecast and the wind map last loaded (Refresh says only what it reached; var: read before this line runs is 0, not an error)
async function loadForecast(force, port = SP.ports[S.port]) {
  const p = harborPoint(3, port); if (!port || !p) return;
  // Trip-only requests may populate their own cache, never Today's forecast or its freshness indicator.
  const publish = data => {
    store.set(key, data);
    if (port !== SP.ports[S.port]) return;
    fcOkAt = Date.now(); renderForecast(data); planDaysUI();
  };
  const key = `fc.${p.lat},${p.lng}`, cached = store.get(key, null);
  if (port.mx) {   // (made: when the wind map itself was built, so the Plan can tell how old this copy is, v0.18.4) no NWS point forecast in Mexico: the wind map's copy for the same spot (the NHC's offshore grids), saved where the plan looks
    const g = wxAsForecast(p);
    // fixes-data (Dec 14): saved with the wind map's own build time as both at and made (never Date.now()), so Home, the Plans page and the
    // Plan all see how old this copy really is; a wind map with no build time counts as old
    const made = W && Date.parse(W.built) || 0;
    if (g) { const data = { at: made, made, src: 'grid', updated: W.built, ...g }; publish(data); }
    else if (port !== SP.ports[S.port]) return;
    else if (cached && cached.src === 'grid') renderForecast(cached, true);
    else { $('#fcBox').hidden = false; $('#fcStrip').innerHTML = ''; $('#fcNote').textContent = W ? 'The wind map has no forecast for this harbor right now.' : 'Loading the wind map…'; }
    if (port === SP.ports[S.port]) renderMarine(); return;
  }
  if (cached && !force && Date.now() - cached.at < 3600e3) { if (port === SP.ports[S.port]) renderForecast(cached); return; }   // (Refresh always forces, so this never counts as checked)
  try {
    let grid = store.get(`fcgrid.${p.lat},${p.lng}`, null);
    const H = { headers: { Accept: 'application/geo+json' } };
    if (!grid) { const pt = await fetch(`https://api.weather.gov/points/${p.lat},${p.lng}`, H).then(r => r.json()); grid = pt.properties.forecastGridData; store.set(`fcgrid.${p.lat},${p.lng}`, grid); }
    const pr = (await fetch(grid, H).then(r => r.json())).properties;
    const ser = k => ((pr[k] && pr[k].values) || []).map(v => { const [a, b] = v.validTime.split('/'); return [Date.parse(a), isoDur(b), v.value]; });
    const data = { at: Date.now(), updated: pr.updateTime, wind: ser('windSpeed'), gust: ser('windGust'), dir: ser('windDirection'), wave: ser('waveHeight'), per: ser('wavePeriod'), swell: ser('primarySwellHeight'), swellDir: ser('primarySwellDirection') };
    publish(data);
  } catch (e) { if (port !== SP.ports[S.port]) return; if (cached) renderForecast(cached, true); else { $('#fcBox').hidden = false; $('#fcStrip').innerHTML = ''; $('#fcNote').textContent = 'Couldn’t load the NWS forecast right now.'; } }
}
function renderForecast(f, stale) {
  const port = SP.ports[S.port]; if (!port) return;
  homeHook('draw');
  const at = (s, t) => { for (const v of s || []) if (t >= v[0] && t < v[0] + v[1]) return v[2]; return null; };   // (the wind map's copy has no swell series)
  const t0 = Math.ceil(Date.now() / 10800e3) * 10800e3, cols = [];
  for (let t = t0; t < t0 + 48 * 3600e3; t += 10800e3) {
    const kmh = at(f.wind, t), g = at(f.gust, t), d = at(f.dir, t), w = at(f.wave, t), sw = at(f.swell, t), per = at(f.per, t);
    if (kmh == null && w == null) continue;
    const kn = kmh == null ? null : kmh / 1.852, p = laParts(new Date(t)), h = +p.hour;
    const lab = `${(h % 12) || 12}${h < 12 ? 'a' : 'p'}`, day = h < 3 ? WEEKDAY[new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 12)).getUTCDay()] : '';
    const cls = kn == null ? '' : kn < 10 ? 'w0' : kn < 15 ? 'w1' : kn < 20 ? 'w2' : 'w3';
    cols.push(`<div class="fc ${day ? 'day' : ''}"><div class="fd">${day || '&nbsp;'}</div><div class="ft">${lab}</div>
      <div class="fw ${cls}">${d != null ? `<svg viewBox="0 0 12 12" style="transform:rotate(${(d + 180) % 360}deg)"><path d="M6 1v9M2.6 4.4 6 1l3.4 3.4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>` : ''}${kn != null ? Math.round(kn) : '–'}</div>
      <div class="fg">${g != null ? `g${Math.round(g / 1.852)}` : '&nbsp;'}</div><div class="fv">${w != null ? (w * 3.28084).toFixed(0) + '′' : '–'}</div><div class="fp">${per != null ? Math.round(per) + 's' : ''}</div></div>`);
  }
  $('#fcStrip').innerHTML = `<div class="fc keycol"><div class="fd">&nbsp;</div><div class="ft">&nbsp;</div><div class="fw">kn</div><div class="fg">gust</div><div class="fv">seas</div><div class="fp">period</div></div>${cols.join('')}`;
  const up = f.updated && Number.isFinite(issuedMs(f.updated, f.src === 'grid' ? null : f.at)) ? fmtStamp.format(new Date(issuedMs(f.updated, f.src === 'grid' ? null : f.at))) : '';
  $('#fcNote').innerHTML = (f.src === 'grid'
    ? `Forecast for 3 nm off ${esc(port.n)} from the wind map: the National Hurricane Center’s offshore forecast (the NWS has no point forecast for Mexican waters), wave period from NOAA’s WaveWatch III${up ? `, built ${esc(up)}` : ''}${stale ? ' (saved copy)' : ''}.`
    : `NWS forecast for 3 nm off ${esc(port.n)}${up ? `, issued ${esc(up)}` : ''}${stale ? ' (saved copy; no connection)' : ''}.`)
    + ' Arrows point where the wind blows; colors go green under 10 kn, gold 10–15, orange 15–20, red 20+.';
  $('#fcBox').hidden = false;
}

// ---------- the plan for a day ----------
// Worked out on the phone for the day picked in "Plan for" (tomorrow unless changed): that day's NWS wind and seas off the harbor,
// tides, first light and the moon, today's water and currents (the best guess for the next day: over a month of tests they beat
// NOAA's forecast model; further out they're a rough guide and the plan says so) and, once there are 3 or more of a fish in the
// log, the fisherman's own pattern for it. Nothing is sent anywhere.
// Typical SoCal surface temperatures (°F) where each fish bites best and the bottom it likes: rules of thumb that
// the fisherman's own catches replace. min/max: depth in feet.
// No months (Kyle, Dec 12, 2026: "Yes, remove month rules"): nothing here picks, ranks or rules out a fish by the calendar. The boats' counts, today's water
// and current decide; the law's closures (closed) stay. warm: an open-water fish that is not marked down for warm water ("Pretty much all pelagic fish can
// be warmer than 72"): t holds its lower bound only. struct: it needs real structure to lead (yellowtail: artificial reefs and a bare temperature break are
// backups, "Below real structure, never the lead"). White seabass is warm too: the owner's first-hand report of Dec 12, 2026 had them biting in 71°F water.
// how to fish each species (v0.18.4): the usual Southern California presentations, shown in the Plan and in its shared text
const HOW = {
  "Yellowtail": "Fly-lined sardine or mackerel; surface iron (Salas 7X, Tady 45) on breezing fish; yo-yo iron or a dropper loop when they hold deep.",
  "Calico bass": "Fly-lined anchovy or sardine along the kelp edge; 4–5 in swimbaits on a 3/4–1 oz leadhead; surface iron over the kelp.",
  "Sand bass": "Swimbaits or grubs on a leadhead, bounced on the bottom; dropper loop or drop-shot with live squid or anchovy.",
  "White seabass": "Live squid fly-lined or on a dropper loop near squid boats and kelp, best at dawn, dusk and night; yo-yo iron when they show on the meter.",
  "Halibut": "Drift slowly over sand with live anchovy or sardine on a sliding-sinker rig; drag swimbaits along the bottom; keep the bait on the bottom.",
  "Sheephead": "Squid strips, crab, mussels or shrimp on a dropper loop over rocky bottom; small, strong hooks and just enough lead to hold.",
  "Rockfish": "Dropper loop or shrimp flies baited with squid or fish strips, enough lead to stay on the bottom; reel up a few cranks after a bite.",
  "Vermilion rockfish": "Shrimp flies or a dropper loop with squid strips on deep rocky high spots; heavy enough lead to hold straight down.",
  "Bocaccio": "Shrimp flies or a dropper loop with squid strips over rocky bottom, often suspended a little off it.",
  "Lingcod": "Heavy swimbaits or jigs worked close to the rocks; a live sanddab or small fish on the bottom.",
  "Whitefish": "Squid strips on a dropper loop near rocky bottom and kelp edges.",
  "Sculpin": "Squid strips on a dropper loop, fished right on the bottom over rock and rubble. The spines are venomous: don’t grab one bare-handed.",
  "Skipjack": "Troll small feathers and cedar plugs around the yellowfin; small chrome jigs or a fly-lined sardine on the stop. Bleed and ice them right away.",
  "Bonito": "Small iron or Krocodile spoons cast and cranked fast; trolled feathers; fly-lined anchovy.",
  "Barracuda": "Small iron (Salas 6X Jr.) cast and cranked fast; trolled feathers or Rapalas; fly-lined anchovy.",
  "Black sea bass": "Keeping one is illegal in California; if one takes a heavy bottom bait, release it quickly and carefully.",
  "Triggerfish": "Small hooks with squid or shrimp on the bottom near structure, jetties and pipes.",
  "Spotted bay bass": "Small swimbaits, grubs and drop-shot plastics around eelgrass, docks and channel edges in the bays.",
  "Bonefish": "Ghost shrimp or bloodworms on a light sliding-sinker rig over shallow sand flats; let them run before setting the hook.",
  "Striped bass": "Swimbaits and topwater at dawn and dusk; live bait or cut bait in the surf, bays and harbors.",
  "Chinook salmon": "Troll a flasher with a hoochie or anchovy, or mooch a cut-plug anchovy or herring.",
  "Coho salmon": "Keeping coho is illegal in California’s ocean; release any you hook.",
  "Opah": "Usually hooked by chance on deep baits or while tuna fishing; there’s no dependable way to target one.",
  "Bluefin tuna": "Fly-lined sardine on light fluorocarbon with a small hook; knife jigs and poppers on foaming fish; kite or balloon baits for big ones.",
  "Yellowfin tuna": "Troll cedar plugs or feathers, then live sardine or chunks on the stop; poppers on breaking fish.",
  "Albacore": "Troll feathers and cedar plugs at 6–8 knots, then fly-lined anchovy or sardine on the stop.",
  "Dorado": "Look for kelp paddies: fly-lined sardine or small iron around the paddy.",
  "Wahoo": "Troll fast, 12–16 knots, with wire leaders: they cut monofilament. On the stop, a sardine or mackerel on a short wire trace, or a fast-cranked jig.",
  "Swordfish": "Deep-drop squid or mackerel baits near the bottom by day, or drift baits under lights at night."
};
const wsbOne = d => { const m = d.getUTCMonth() + 1, x = d.getUTCDate(); return (m === 3 && x >= 15) || m === 4 || m === 5 || (m === 6 && x <= 15); };
const wsbRule = (d = new Date()) => wsbOne(d) ? 'CDFW: 1 white seabass a day from Mar 15 through Jun 15 south of Point Conception (3 the rest of the year); 28 in minimum (20 in alternate length). Open all year.'
  : 'CDFW: 3 white seabass (only 1 from Mar 15 through Jun 15 south of Point Conception); 28 in minimum (20 in alternate length). Open all year.';
const FISH = {
  'Yellowtail': { rule: () => REG.yellowtail, open: 1, t: [63], warm: 1, struct: 1, pel: 1, hab: /kelp|bank|island|point|reef|rock|fathom|ridge|high spot/i },
  'Calico bass': { rule: () => REG.bays, near: 6, t: [63, 72], hab: /kelp|reef|rock|point|bed|jetty|wreck/i, max: 130 },
  'Sand bass': { rule: () => REG.sandbass, near: 8, t: [64, 73], hab: /sand|flat|bay|pipe|jetty|wreck|bar\b/i, max: 130 },
  // v0.20.0: open all year. The app had this as closed Mar 15 to Jun 15; CDFW's rule is a smaller limit in those months, not a closure (Southern Region page, updated Nov 2, 2026)
  'White seabass': { open: 1, near: 6, t: [58], warm: 1, hab: /kelp|squid|bed|point|island/i, max: 200, rule: d => wsbRule(d) },
  'Halibut': { rule: () => REG.halibut, near: 5, t: [58, 75], hab: /sand|flat|bay|harbor|beach|bar\b|strand/i, max: 120 },
  'Sheephead': { t: [55, 70], hab: /reef|rock|kelp|point|wreck|bank/i, max: 180, rule: d => sheepRule(d), closed: d => sheepClosed(d), closedTxt: SHEEP_CLOSED },   // v0.18.4: the Plan follows the rule text
  // legalMin: the 50 fm rule in rockRule; after 2026: closed Jan 1–Mar 31 (gfClosed), then open with a note to check CDFW's depth limits (GF_OPEN)
  'Rockfish': { t: null, hab: /reef|rock|bank|ridge|knoll|hole|fathom|canyon|wreck|high spot/i, min: 100, max: 700, legalMin: d => inSeason2026(d) ? 300 : 0, rule: d => rockRule(d), closed: d => gfClosed(d), closedTxt: GF_CLOSED, unconf: d => gfUnconfirmed(d) },
  'Vermilion rockfish': { t: null, hab: /reef|rock|bank|ridge|knoll|pinnacle|fathom|canyon|wreck|high spot/i, min: 120, max: 700, legalMin: d => inSeason2026(d) ? 300 : 0, rule: d => verRule(d), closed: d => gfClosed(d), closedTxt: GF_CLOSED, unconf: d => gfUnconfirmed(d) },
  'Bocaccio': { t: null, hab: /reef|rock|bank|ridge|knoll|pinnacle|fathom|canyon|wreck|platform|high spot/i, min: 150, max: 1000, legalMin: d => inSeason2026(d) ? 300 : 0, rule: d => bocRule(d), closed: d => gfClosed(d), closedTxt: GF_CLOSED, unconf: d => gfUnconfirmed(d) },
  'Lingcod': { t: null, hab: /reef|rock|bank|ridge|knoll|fathom|canyon|high spot/i, min: 100, max: 700, legalMin: d => inSeason2026(d) ? 300 : 0, rule: d => lingRule(d), closed: d => gfClosed(d), closedTxt: GF_CLOSED, unconf: d => gfUnconfirmed(d) },
  'Whitefish': { t: null, hab: /reef|rock|bank|ridge|fathom|high spot/i, min: 60, max: 400, rule: () => REG.whitefish },
  // v0.19.0: in the boats' counts every week, so the Plan can pick it. The rule is the same in 2026 and 2027 (14 CCR 28.54 and NOAA's final rule, checked Dec 22, 2026)
  'Sculpin': { t: null, hab: /reef|rock|wreck|pipe|bank|ridge|rubble|high spot/i, min: 40, max: 600, rule: d => inSeason2026(d) ? REG.sculpin : +laParts(d).year === 2027 ? `${REG.sculpin} Same in 2027 (checked Dec 22, 2026): check CDFW before you keep any.` : `${REG.sculpin} That’s the 2027 rule: check CDFW for this year.` },
  'Bonito': { rule: () => REG.bonito, t: [62], warm: 1, pel: 1 },
  'Barracuda': { near: 12, t: [62], warm: 1, pel: 1, max: 250, rule: () => REG.barracuda },
  // rare: never the "best bet" unless it's in their own log; closed: always, for the two that can't be kept
  'Black sea bass': { t: null, hab: /kelp|reef|rock|point|island|bed|wreck/i, min: 25, max: 160, closed: () => true, closedTxt: NO_KEEP['Black sea bass'] },
  'Triggerfish': { t: [64, 74], hab: /kelp|reef|rock|jetty|breakwater|island|point|wreck/i, max: 180, rare: 1, rule: () => REG.trigger },
  'Spotted bay bass': { need: 1, t: null, hab: /\bbay\b|harbou?r|marina|eelgrass|channel|lagoon|flats?\b|slough/i, max: 40, rule: () => REG.bays },
  'Bonefish': { need: 1, t: null, hab: /\bbay\b|flats?\b|lagoon|channel|slough/i, max: 20, rare: 1, rule: () => REG.bonefish },
  'Striped bass': { need: 1, t: null, hab: /surf|beach|\bbay\b|harbou?r|jetty|lagoon|pier/i, max: 40, rare: 1, rule: () => REG.striper },
  'Chinook salmon': { t: [50, 57], pel: 1, rare: 1, closed: d => d < SALMON_SET, closedTxt: 'The 2026 ocean salmon season is over; the 2027 dates are set at the March and April 2027 PFMC meetings.', rule: d => salmonRule(d) },
  'Coho salmon': { t: [50, 57], pel: 1, rare: 1, closed: () => true, closedTxt: NO_KEEP['Coho salmon'] },
  'Opah': { off: 10, t: [60, 68], pel: 1, min: 600, rare: 1, rule: () => REG.opah },
  'Bluefin tuna': { rule: () => REG.bluefin, off: 8, t: [60], warm: 1, pel: 1, min: 600 },
  // Kyle, Dec 13 (trip-plan-rules.md D4 to D6): "typically at least 4 miles out", regular miles (3.48 nm); water 300 ft or deeper with no slack, a bank or high spot judged by
  // the deepest water within 1 nm of its mark. Box Canyon is a rare, low-scored exception and three weather buoys are known grounds (data/grounds.json "known", how)
  'Yellowfin tuna': { rule: () => REG.yellowfin, off: 4 * 1609.344 / 1852, t: [68], warm: 1, pel: 1, floor: 300 },
  'Skipjack': { off: 4 * 1609.344 / 1852, t: [68], warm: 1, pel: 1, floor: 300, rule: () => REG.skipjack },   // v0.19.0: comes in with the yellowfin; Kyle, Dec 14, 7:40 AM: yellowfin's own rule (4 regular miles, 300 ft; it was 8 nm and 600 ft)
  'Albacore': { rule: () => REG.albacore, off: 20, t: [61], warm: 1, pel: 1, min: 600 },
  'Dorado': { rule: () => REG.dorado, off: 5, t: [70], warm: 1, pel: 1, min: 300 },
  // v0.32.2 (Kyle, Dec 12): wahoo, a warm-water open-water fish handled like dorado and yellowfin: a lower bound only, no months. 70°F: ICCAT's manual has them
  // "prefer temperatures between 20 and 30ºC" (68-86°F; https://www.iccat.int/Documents/SCRS/Manual/CH2/2_1_10_10_WAH_ENG.pdf, which also cites a Baja California
  // tagging study averaging 25.0°C), and Pacific longline catches climb from 0.2 to 5.4 a thousand hooks between 19 and 24°C (J. Mar. Sci. Eng. 2020, 8(3), 184,
  // https://www.mdpi.com/2077-1312/8/3/184). Rarely caught north of the border, so 5 or more in the counts or warm water is what puts them in a plan.
  'Wahoo': { rule: () => REG.wahoo, off: 5, t: [70], warm: 1, pel: 1, min: 300 },
  // daytime deep-drop: bait at 650-1,200 ft over the slopes of banks, ridges, seamounts and canyons (CDFW 2022: catches July-December, peak September)
  'Swordfish': { rule: () => REG.swordfish, t: null, hab: /canyon|ridge|bank|knoll|escarpment|esc\.|seamount|fathom|high spot|the \d{3}/i, min: 900, max: 3000 },
};
// Kyle, Dec 14, 7:44 AM: "Four fish groups everywhere": the Trip plan's fish picker and Layers › Target species use Log a catch's groups (LOG_GROUPS),
// in the same order; a group with no fish here (Bait: no Trip plan rules for bait) is left out
const planGroups = () => LOG_GROUPS.map(([, name, list]) => [name, list]);
let planCurT = 0;   // Forecast target for a later trip. Each ranked spot keeps its own source.
let lastPlan = null, planDay = null, planWx = null, planDaysSig = '';   // planDay: 'YYYY-MM-DD' in San Diego time (tomorrow until picked); planWx: a time the wind map should open at next
const dayAdd = (s, n) => new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10) + n, 12)).toISOString().slice(0, 10);
const dayNoon = s => new Date(Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10), 20));   // around noon in San Diego
const dayWk = s => WEEKDAY[dayNoon(s).getUTCDay()];
// The selection belongs to this open planner, never to the saved Home settings.
function departurePort() {
  const index = $('#planPort').value;
  return SP.ports[index === '' ? S.port : Number(index)];
}
function planFcEnd() {   // how far the NWS wind forecast on this phone reaches (ms): the harbor's point forecast or the wind map, whichever is longer
  let end = W && W.T.length ? W.T[W.T.length - 1] + 3 * 36e5 : 0;
  const p = harborPoint(3, departurePort()), f = p ? store.get(`fc.${p.lat},${p.lng}`, null) : null;
  if (f && f.wind && f.wind.length) { const v = f.wind[f.wind.length - 1]; end = Math.max(end, v[0] + v[1]); }
  return end > Date.now() ? end : 0;
}
function planDaysUI() {   // "Plan for": today, each day the forecast reaches, and a calendar for anything later
  const box = $('#planDays'); if (!box) return;
  const today = laDay(new Date());
  if (!planDay || planDay < today) {
    const rolled = !!planDay;
    planDay = dayAdd(today, 1);
    if (rolled && planRevision) invalidateTripPlan('Trip date changed. Check the selected day and make a new plan before sharing.');
  }
  const end = planFcEnd(); let n = end ? 1 : 5;   // no forecast on the phone yet: offer the usual 5 days
  if (end) for (let k = 2; k <= 7; k++) { if (+dayNoon(dayAdd(today, k)) - 2 * 36e5 <= end) n = k; else break; }   // a day counts when the forecast covers its morning
  const days = []; for (let k = 0; k <= n; k++) days.push(dayAdd(today, k));
  const later = !days.includes(planDay), sig = `${days.join()}|${planDay}`;
  if (sig === planDaysSig) return; planDaysSig = sig;
  box.innerHTML = days.map((d, k) => `<button type="button" data-day="${d}" class="${d === planDay ? 'on' : ''}" aria-pressed="${d === planDay}">${k === 0 ? 'Today' : `${dayWk(d)} ${+d.slice(8)}`}</button>`).join('')
    + `<label class="later${later ? ' on' : ''}"><span><i class="ic ic-calendar" aria-hidden="true"></i> ${later ? `${dayWk(planDay)} ${lab(planDay)}` : 'Later'}</span><input type="date" id="planDate" min="${today}" max="${dayAdd(today, 365)}" value="${later ? planDay : ''}" aria-label="Pick a later date"></label>`;
}
function pickPlanDay(d) {
  if (!/^\d{4}-\d\d-\d\d$/.test(d) || d < laDay(new Date())) return;
  planDay = d; planDaysUI();
  const on = $('#planDays .on'); if (on && on.scrollIntoView) on.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  planRun();
}
function wxAt(t) {   // wind map's slider to the frame nearest a time; false when the forecast doesn't reach it or it has passed
  if (!W || t == null || t < Date.now() - 2 * 36e5 || t > W.T[W.T.length - 1] + 3 * 36e5) return false;
  let b = 0; W.T.forEach((x, i) => { if (Math.abs(x - t) < Math.abs(W.T[b] - t)) b = i; }); setWxF(b); return true;
}
// Trip length: how long each way you're willing to run. With the boat speed (set in the route tool) that becomes "Run up to".
const TRIPS = { half: [.5, 'Half day'], full: [1.5, 'Full day'], long: [3, 'Long day'] };
const tripNm = k => { const want = TRIPS[k][0] * (S.speed || 20), opts = [...$('#planRange').options].map(o => +o.value); return opts.reduce((a, b) => Math.abs(b - want) < Math.abs(a - want) ? b : a); };
const runTxt = (nm, speed = S.speed || 20) => { const m = Math.max(1, Math.round(nm / speed * 60)); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`; };
function planTripUI() {
  const nm = +$('#planRange').value || 15; if (S.planTrip && (!TRIPS[S.planTrip] || tripNm(S.planTrip) !== nm)) S.planTrip = null;   // the distance was changed by hand, or the boat speed changed
  $$('#planTrip button').forEach(b => { const on = b.dataset.trip === S.planTrip; b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
  $('#planTripNote').textContent = `${S.planTrip ? `${TRIPS[S.planTrip][1]}: s` : 'S'}pots up to ${nm} nm from the harbor, about ${runTxt(nm)} each way at ${S.speed || 20} kn.`;
  showSpeed(S.speed || 20);
}
function showSpeed(kn) {
  $('#planSpeed').value = kn;
  const range = $('#cruiseRange');
  range.value = Math.round(kn);
  range.setAttribute('aria-valuetext', kn+' knots');
  $('#slower').disabled = kn<=3;
  $('#faster').disabled = kn>=60;
}
function setSpeed(v) {   // boat cruising speed, shared by the plan and the route tool; a picked trip length keeps its hours and changes its distance
  if (!(v >= 3 && v <= 60)) return false;
  S.speed = Math.round(v * 10) / 10;
  if (S.planTrip && TRIPS[S.planTrip]) { $('#planRange').value = String(tripNm(S.planTrip)); S.planRange = +$('#planRange').value; }
  save(); planTripUI(); return true;
}
function planInit() {
  planDaysUI();
  const fish = Object.keys(FISH), mine = [...new Set(catches.filter(e => !e.obs && FISH[e.species]).map(e => e.species))];
  const opt = f => `<option value="${esc(f)}">${esc(f === 'Rockfish' ? 'Other rockfish' : f)}</option>`, seen = new Set(mine);
  const grp = planGroups().map(([name, list]) => { const l = list.filter(f => FISH[f] && !seen.has(f)); l.forEach(f => seen.add(f)); return l.length ? `<optgroup label="${esc(name)}">${l.map(opt).join('')}</optgroup>` : ''; }).join('');
  const rest = fish.filter(f => !seen.has(f));
  $('#planFish').innerHTML = `<option value="best">Best bet</option>${mine.length ? `<optgroup label="In your log">${mine.map(opt).join('')}</optgroup>` : ''}${grp}${rest.length ? `<optgroup label="More">${rest.map(opt).join('')}</optgroup>` : ''}`;
  $('#planFish').value = FISH[S.planFish] ? S.planFish : 'best'; planFishArt();
  $('#planRange').value = String(S.planRange || 15); if (!$('#planRange').value) $('#planRange').value = '15';
  if ($('#planSmall')) $('#planSmall').checked = !!S.planSmall; if ($('#planBay')) $('#planBay').checked = !!S.planBay;   // (a page saved before v0.20.0 has no switch)
  planTripUI(); tripConflict();
}
function breakNm(ll, brk) {   // distance to the nearest temperature break, in nm
  if (!brk || !brk.length) return null;
  const k = Math.cos(ll.lat * Math.PI / 180) * 60, px = ll.lng * k, py = ll.lat * 60; let best = Infinity;
  for (const line of brk) for (let i = 1; i < line.length; i++) {
    const ax = line[i - 1][0] * k, ay = line[i - 1][1] * 60, dx = line[i][0] * k - ax, dy = line[i][1] * 60 - ay, l2 = dx * dx + dy * dy;
    const f = l2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l2)) : 0, d = Math.hypot(ax + f * dx - px, ay + f * dy - py);
    if (d < best) best = d;
  }
  return best;
}
// v0.18.4: where each fish lives, as distances from land (a tester: "each species needs location parameters"). FISH carries:
//   off:  at least this many nm from the mainland (tuna and dorado aren't a beach fish, however deep a canyon runs close in)
//   near: at most this many nm from the mainland or an island (calico bass and halibut aren't caught 15 nm out). Kept loose: depth already does
//         most of this work, and Horseshoe Kelp and the Huntington Flats reefs sit 3 to 7 nm off the beach
//   need: the spot's name or notes must match the fish's kind of bottom (bay fish only in bays)
// A spot where the user has logged that fish themselves is never ruled out by these: their own catch beats this table.
let SHORE = null;
function shoreSegs() {   // the mainland coast and the islands (and bay shores) as line segments, built once per chart
  if (!D || !D.land) return null; if (SHORE && SHORE.built === D.built) return SHORE;
  const seg = ring => ring.map((p, i) => [p, ring[(i + 1) % ring.length]]);
  return SHORE = { built: D.built, main: seg(D.land), isl: (D.rings || []).flatMap(seg), memo: new Map() };
}
const segNm = (lat, lon, [a, b]) => { const k = Math.cos(lat * Math.PI / 180), px = lon * k, ax = a[0] * k, bx = b[0] * k, dx = bx - ax, dy = b[1] - a[1], q = dx * dx + dy * dy,
  t = q ? Math.max(0, Math.min(1, ((px - ax) * dx + (lat - a[1]) * dy) / q)) : 0; return Math.hypot(px - ax - t * dx, lat - a[1] - t * dy) * 60; };
function landDist(ll) {   // { main: nm from the mainland, any: nm from the mainland or an island }, or null before the chart has loaded
  const s = shoreSegs(); if (!s) return null; const key = `${ll.lat.toFixed(3)},${ll.lng.toFixed(3)}`; let v = s.memo.get(key);
  if (!v) { let m = Infinity, i = Infinity; for (const g of s.main) m = Math.min(m, segNm(ll.lat, ll.lng, g)); for (const g of s.isl) i = Math.min(i, segNm(ll.lat, ll.lng, g)); v = { main: m, any: Math.min(m, i) }; s.memo.set(key, v); }
  return v;
}
function fishHere(F, ll, txt, mineHere) {   // does this place fit the fish's off / near / need / open? (true when it has none, or the user has caught it here)
  if (mineHere) return true;
  if (F.open && inHarbor(ll.lat, ll.lng)) return false;   // v0.19.0: open-coast fish (yellowtail, white seabass) are never sent into a bay; "Fiesta Island" read as an island
  if (F.need && !(F.hab && F.hab.test(txt || ''))) return false;
  if (!F.off && !F.near) return true; const d = landDist(ll); if (!d) return true;
  return !(F.off && d.main < F.off) && !(F.near && d.any > F.near);
}
const planDepthFt = c => { const m = /(\d[\d,]*)(?:\s*[–-]\s*[\d,]+)?\s*(fm|fathom|ft|feet)?/i.exec(c.dep || '');   // "114–116 ft", "≈279 fm", "209 fm top": fathoms are 6 ft
  if (m) return +m[1].replace(/,/g, '') * (/^f(m|athom)/i.test(m[2] || '') ? 6 : 1); const d = depth ? depth(c.lat, c.lon) : null; return d == null ? null : d * 3.28084; };
// Wrecks and artificial reefs on NOAA's chart (data/structure.json) are places to fish too: public knowledge, and near some harbors
// the only named structure a short run reaches. One per half mile, none in a harbor or under 15 ft, none already a spot or a mark.
function planCharted(known) {
  if (!STRUCT || !STRUCT.items) return [];
  const out = [];
  for (const r of STRUCT.items) {
    // v0.18.4: no 'wreck!' (NOAA's "dangerous wreck", a hazard to boats) and no wreck that shows above water: the Plan was sending people to them before first light
    if ((r[0] !== 'reef' && r[0] !== 'wreck') || /above water/i.test(r[5] || '')) continue;
    const ll = L.latLng(r[1], r[2]); if (inHarbor(r[1], r[2])) continue;
    const dm = depth ? depth(r[1], r[2]) : null, ft = r[4] != null ? r[4] : dm != null ? Math.round(dm * 3.28084) : null; if (ft != null && ft < 15) continue;
    if (r[0] === 'wreck' && (ft == null || ft < 30)) continue;   // nor a wreck in under 30 ft, or one whose depth nobody knows
    if (known.some(k => nmBetween(ll, L.latLng(k.lat, k.lon)) < .25) || out.some(k => { const d = nmBetween(ll, L.latLng(k.lat, k.lon)); return d < .5 || (r[3] && k.raw === r[3] && d < 3); })) continue;   // one entry for a reef charted in several pieces
    const kind = r[0] === 'reef' ? 'artificial reef' : 'wreck', n = r[3] ? `${r[3]}${new RegExp(kind.split(' ').pop(), 'i').test(r[3]) ? '' : ` (${kind})`}` : `Charted ${kind}`;
    out.push({ n, lat: r[1], lon: r[2], dep: ft != null ? `${ft} ft` : null, txt: `${r[3] || ''} ${kind} ${r[0] === 'reef' ? 'reef rock' : ''}`, chart: true, art: r[0] === 'reef', raw: r[3] || '', spot: { n, s: n } });
  }
  return out;
}
let GROUNDS = null;   // v0.21.0: named fishing grounds the owner approved (data/grounds.json, pipeline/grounds.py)
async function loadGrounds() { if (GROUNDS) return; try { const g = await fetch('data/grounds.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); GROUNDS = g.grounds || []; KNOWN = Array.isArray(g.known) ? g.known : []; } catch (e) { /* the plan goes without them */ } }
// Known grounds (Kyle, Dec 12, 2026; spec: Trip plan: known grounds, and no month rules): the general areas local boats fish for one fish from one harbor
// (data/grounds.json "known", written by pipeline/grounds.py from pipeline/known_grounds.json). Each is a centre and a radius, never a mark, and is
// offered only for its own harbor and fish. CFG.knownGrounds = false leaves them out.
let KNOWN = [];
const kgFor = (g, x) => g && g.for && Array.isArray(g.for[x.port]) && g.for[x.port].includes(x.name) && ['confirmed', 'sure', 'likely'].includes(g.conf) && isFinite(g.lat) && isFinite(g.lon);
const knownSpots = x => !CFG.knownGrounds || !x.port ? [] : KNOWN.filter(g => kgFor(g, x) && !(g.how && g.how[x.name])).map((g, i) =>   // one marked "needs Kyle" is simply not offered
  ({ n: g.n, lat: +g.lat, lon: +g.lon, txt: `${g.n} known ground`, kg: g, ko: i, spot: { n: g.n, s: g.n, note: `A known ${kgName(x.name)} ground: a general area about ${+(2 * (g.r || .5)).toFixed(1)} nm across, not a mark.` } }));
// Kyle, Dec 13 (7:02 to 7:05 PM): a ground can be known for a fish without leading by right. how = "bonus": an ordinary place that must pass the fish's own rules,
// with a lift (the three weather buoys for yellowfin); how = "rare": a rare exception, offered past the fish's depth and distance rules only in its water, scored low (Box Canyon)
const knownExtra = x => !CFG.knownGrounds || !x.port ? [] : KNOWN.filter(g => kgFor(g, x) && g.how && (g.how[x.name] === 'bonus' || g.how[x.name] === 'rare')).map(g =>
  ({ n: g.n, lat: +g.lat, lon: +g.lon, txt: `${g.n} known ground`, [g.how[x.name] === 'rare' ? 'kx' : 'kb']: g, spot: { n: g.n, s: g.n, note: `A known ${kgName(x.name)} ground: a general area about ${+(2 * (g.r || .5)).toFixed(1)} nm across, not a mark.` } }));
const ringLL = (r, la, lo) => { let c = false; for (let i = 0, j = r.length - 1; i < r.length; j = i++) { const [xa, ya] = r[i], [xb, yb] = r[j]; if ((ya > la) !== (yb > la) && lo < (xb - xa) * (la - ya) / (yb - ya) + xa) c = !c; } return c; };
const onLand = (la, lo) => !!(D && D.land && (ringLL(D.land, la, lo) || (D.rings || []).some(r => ringLL(r, la, lo))));   // the chart's mainland and islands ([lon, lat] rings)
// v0.22.0 (review, Dec 10): a kelp bed goes on the kelp itself, read from the satellite kelp tiles' 20 m pixels: the most persistent kelp in the bed's box
// (the share of clear looks that saw canopy), the one nearest the box's middle among those, on water and outside every reserve. If a tile's picture can't
// load, the bed goes on the nearest water at kelp depth (15-110 ft) in that square instead. No kelp seen, no kelp bed (the owner's rule).
async function kelpPixels(x, y) {
  const k = `${x}/${y}`; if (kelpPx.get(k)) return kelpPx.get(k);
  const im = await kelpImage(x, y); if (!im) return null;
  try { const cv = document.createElement('canvas'); cv.width = cv.height = 256; const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0);
    const d = cx.getImageData(0, 0, 256, 256).data, al = new Uint8Array(65536); for (let i = 0; i < 65536; i++) al[i] = d[i * 4 + 3] > 127 ? Math.max(1, d[i * 4]) : 0; kelpPx.set(k, al); return al; } catch (e) { return null; }
}
const kelpTileLL = (x, y, px = 128, py = 128) => { const n = 256 * 2 ** KELP.z, X = x * 256 + px + .5, Y = y * 256 + py + .5; return [Math.atan(Math.sinh(Math.PI * (1 - 2 * Y / n))) * 180 / Math.PI, X / n * 360 - 180]; };
const kelpBoxTiles = b => !KELP || !KELP.tiles ? [] : KELP.tiles.filter(([x, y]) => { const [la, lo] = kelpTileLL(x, y); return la >= b[0] - .012 && la <= b[2] + .012 && lo >= b[1] - .012 && lo <= b[3] + .012; });
async function kelpWarm() { if (!KELP || !GROUNDS) return; await Promise.all(GROUNDS.filter(g => g.k === 'kelp' && !g.hold).flatMap(g => kelpBoxTiles(g.box)).map(([x, y]) => kelpPixels(x, y))); }
function kelpSeen(g) {
  if (!KELP || !KELP.tiles || !KELP.tiles.length) return null; const [a, b, c, d] = g.box, mid = L.latLng((a + c) / 2, (b + d) / 2), inside = (la, lo) => la >= a && la <= c && lo >= b && lo <= d;
  const ok = (la, lo) => { if (!inside(la, lo) || onLand(la, lo)) return false; const ll = L.latLng(la, lo); return !(MPAS && mpaAt(ll)); };
  const cands = [];
  for (const [x, y] of kelpBoxTiles(g.box)) { const al = kelpPx.get(`${x}/${y}`);
    if (al) { let top = 0; for (let i = 0; i < 65536; i++) if (al[i] > top) top = al[i];
      for (let i = 0; i < 65536; i++) if (al[i] && al[i] >= top * .5) { const [la, lo] = kelpTileLL(x, y, i & 255, i >> 8); if (inside(la, lo)) cands.push({ la, lo, px: true, m: nmBetween(mid, L.latLng(la, lo)) }); } }
    else for (let j = 8; j < 256; j += 16) for (let i = 8; i < 256; i += 16) { const [la, lo] = kelpTileLL(x, y, i, j), ft = depth ? depth(la, lo) * 3.28084 : null;   // the picture didn't load
      if (inside(la, lo) && ft != null && ft >= 15 && ft <= 110) cands.push({ la, lo, px: false, m: nmBetween(L.latLng(...kelpTileLL(x, y)), L.latLng(la, lo)) }); } }
  cands.sort((p, q) => q.px - p.px || p.m - q.m);
  const best = cands.find(q => ok(q.la, q.lo)); return best ? { lat: best.la, lon: best.lo, onKelp: best.px } : null;
}
const groundSpots = name => (GROUNDS || []).filter(g => !g.hold && g.fish.includes(name)).map(g =>   // v0.22.0: a held ground (misplaced, review Dec 10) stays out until the owner re-places it
  { const at = g.k === 'kelp' ? kelpSeen(g) : g; if (!at) return null;
  return { n: g.n, lat: +at.lat.toFixed(4), lon: +at.lon.toFixed(4), kelpPx: g.k === 'kelp' ? !!at.onKelp : undefined, txt: `${g.n} ${g.k === 'kelp' ? 'kelp bed' : g.k === 'sand' ? 'sand flat' : 'bay flats channel'} ${g.note || ''}`, ground: g, spot: { n: g.n, s: g.n } }; }).filter(Boolean);
// v0.22.0 (review, Dec 10): "in the bay" is the bay's own outline, not its box. San Diego Bay's is the chart's coastline from Ballast Point around the bay
// to North Island, closed across the entrance, so the ocean off Coronado and Zuñiga Shoal are not in it. Mission Bay's and Dana Point Harbor's boxes hold no ocean.
// No other harbor has bay places yet, so nothing else counts as a bay in the Plan.
const SD_BAY = [[32.6825,-117.2363],[32.6875,-117.2384],[32.7,-117.2387],[32.7125,-117.2359],[32.725,-117.2258],[32.7241,-117.2175],[32.7307,-117.215],[32.7263,-117.195],[32.728,-117.1875],[32.7265,-117.18],[32.728,-117.1775],[32.725,-117.1741],[32.7125,-117.1734],[32.71,-117.1712],[32.7034,-117.16],[32.6966,-117.155],[32.6959,-117.15],[32.6835,-117.1275],[32.6725,-117.1194],[32.67,-117.1206],[32.6625,-117.1188],[32.6575,-117.1209],[32.65,-117.1209],[32.6475,-117.1147],[32.6463,-117.1175],[32.6425,-117.1184],[32.635,-117.1091],[32.6275,-117.1084],[32.625,-117.1016],[32.6225,-117.1016],[32.62,-117.1053],[32.6175,-117.1016],[32.615,-117.1016],[32.6138,-117.105],[32.6159,-117.1075],[32.6153,-117.1125],[32.61,-117.1046],[32.604,-117.11],[32.602,-117.115],[32.61,-117.1309],[32.62,-117.1291],[32.63,-117.1356],[32.6325,-117.1346],[32.635,-117.1384],[32.64,-117.1391],[32.65,-117.1441],[32.6525,-117.1484],[32.6575,-117.1491],[32.6612,-117.155],[32.6675,-117.1585],[32.6725,-117.1584],[32.6782,-117.155],[32.6805,-117.1575],[32.6766,-117.1625],[32.6766,-117.17],[32.68,-117.1753],[32.6809,-117.17],[32.6793,-117.1675],[32.685,-117.1641],[32.6925,-117.1641],[32.6984,-117.1675],[32.7016,-117.18],[32.7066,-117.19],[32.7134,-117.1925],[32.7134,-117.21],[32.705,-117.2235],[32.7,-117.2259],[32.6875,-117.2259]];
const PLAN_BAYS = [{ n: 'Mission Bay', box: [32.757, -117.252, 32.8, -117.2] }, { n: 'San Diego Bay', box: [32.59, -117.238, 32.738, -117.085], ring: SD_BAY }, { n: 'Dana Point Harbor', box: [33.455, -117.708, 33.466, -117.688] }];
const inBayBox = (b, la, lo) => la >= b.box[0] && la <= b.box[2] && lo >= b.box[1] && lo <= b.box[3];
const bayAt = (la, lo) => PLAN_BAYS.find(b => inBayBox(b, la, lo) && (!b.ring || inRing(b.ring, la, lo))) || null;
const llOf = s => s.ll ? [s.ll.lat, s.ll.lng] : [s.lat, s.lon];
const planInBay = s => s.ground ? s.ground.k === 'bay' : !!bayAt(...llOf(s));   // an approved bay place is in its bay; anything else is judged by the outline
const sameBay = (harbor, c) => { if (!planInBay(c)) return true; const [la, lo] = llOf(c), b = bayAt(la, lo) || PLAN_BAYS.find(x => inBayBox(x, la, lo)); if (!b) return true;   // a bay place is offered only from a harbor in that bay:
  const h = b.box; return harbor.lat >= h[0] - .02 && harbor.lat <= h[2] + .02 && harbor.lng >= h[1] - .02 && harbor.lng <= h[3] + .02; };   // from another one the straight line crosses land. The harbor's point sits at the entrance, so the box gets about a mile of slack
const planGround = (F, s) => !!(s.kg || s.brk || s.mine || !F.hab || F.hab.test(s.txt || ''));   // the bottom suits the fish (or it's a temperature break, or their own mark)
// Temperature breaks (v0.32.2, revised Dec 13 with the coordinator, from Kyle's Dec 12 decisions). The pipeline draws a break wherever its map, lightly
// smoothed, changes 0.22°F a nm or more (pipeline/big_export.py), so every line in D.brk is a break: none is thrown away, and the plan shows no break the map
// does not draw. Its strength is read off the app's own map the same way: smoothed over two cells each side (binomial, about the pipeline's one-cell Gaussian),
// the steepest change within 1 nm either side of the line, in °F a nm. On the pinned maps (Dec 4-9 sharp and Dec 11 blend, 2026: 13,307 points on the drawn
// lines) that reads 0.22 at the 10th percentile, 0.29 at the median and 0.45 at the 90th. So: weak from the floor to the median (under 0.30), moderate to the
// steepest tenth, strong from 0.45, about twice the floor.
// Kyle, Dec 13, 10:25 PM (trip-plan-rules.md D6): moderate from 0.33°F a nm (0.1°C a km, the fisheries front cut-off), sharp from 0.5 (about the top 3% of open
// water on the app's chart); the word shown is "sharp". Under 0.33 a drawn line is a weak break.
const BRK_FLOOR = .22, BRK_MOD = .33, BRK_STRONG = .5;
const brkWord = g => g >= BRK_STRONG ? 'sharp' : g >= BRK_MOD ? 'moderate' : 'weak';
const brkF = g => g >= BRK_STRONG ? 1 : g >= BRK_MOD ? .75 : .5;   // how much a break near a place adds
const BANK_NM = 3;   // "near a named bank": within 3 nm of a public named bank or a known ground (artificial reefs and bay spots aren't banks)
// a place's notes in a plan line, plain text (the line is escaped where it's shown): Mexican waters, and the reserve it's inside
const reserveNote = s => !MPAS && s.kg?.mpa ? ` (inside ${s.kg.mpa}: ${MPA_KNOWN[s.kg.mpa] || 'limited take: check the CDFW rules for what’s allowed'})` : placeNote(s.ll);   // a known ground names its own reserve, so the note survives a missing map
const placeNote = ll => `${inMexico(ll) ? ' (🇲🇽 Mexican waters: license and boat permit needed)' : ''}${(a => a ? ` (inside ${a.name}: ${a.rule})` : '')(MPAS ? mpaAt(ll) : null)}`;
const KG_BRK_NM = 2, KG_WX_KN = 8, KG_WX_FT = 2;   // known grounds: a moderate or strong break within 2 nm moves one up; a forecast 8 kn windier (top of the range) or seas 2 ft higher than the calmest of the others moves one down (Kyle, Dec 13: was 5 kn or 1 ft)
const BK5 = [1, 4, 6, 4, 1];
function gradAt(temp, la, lo) {   // °F a nm at a point, on the map smoothed like the pipeline's; null where the map runs out
  const c = G ? G.res : .01, k = Math.cos(la * Math.PI / 180);
  const S = (y, x) => { let s = 0, w = 0; for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) { const v = temp(y + (i - 2) * c, x + (j - 2) * c); if (v != null) { s += v * BK5[i] * BK5[j]; w += BK5[i] * BK5[j]; } } return w >= 128 ? s / w : null; };
  const e = S(la, lo + c), wv = S(la, lo - c), n = S(la + c, lo), so = S(la - c, lo);
  return e == null || wv == null || n == null || so == null ? null : Math.hypot((e - wv) / (2 * c * 60 * k), (n - so) / (2 * c * 60));
}
function breakStrength(temp, line, i) {   // { g: °F a nm at its sharpest within 1 nm of the line, a, b: the water 1 nm either side, square to it }, or null
  const p = line[i], q = line[Math.min(line.length - 1, i + 1)], o = line[Math.max(0, i - 1)], k = Math.cos(p[1] * Math.PI / 180);
  let tx = (q[0] - o[0]) * k, ty = q[1] - o[1]; const l = Math.hypot(tx, ty); if (!l) return null; tx /= l; ty /= l;
  const pt = s => [p[1] + tx * s / 60, p[0] - ty * s / 60 / k]; let g = null;
  for (let s4 = -4; s4 <= 4; s4++) { const v = gradAt(temp, ...pt(s4 / 4)); if (v != null && (g == null || v > g)) g = v; }
  if (g == null) return null; const a = temp(...pt(1)), b = temp(...pt(-1));
  return { g, a, b };
}
function breakNear(ll, x) {   // the nearest break: { d: nm, g: °F a nm (CFG.planBreaks), f: how much it adds, dir: which way it lies }, or null
  if (!x.brk || !x.brk.length) return null; const k = Math.cos(ll.lat * Math.PI / 180); let best = null;
  for (const line of x.brk) for (let i = 0; i < line.length; i++) { const d = Math.hypot((line[i][0] - ll.lng) * k, line[i][1] - ll.lat) * 60; if (!best || d < best.d) best = { d, line, i }; }
  const bd = breakNm(ll, x.brk), dir = COMPASS[Math.round(bearing(ll, L.latLng(best.line[best.i][1], best.line[best.i][0])) / 22.5) % 16];
  if (!CFG.planBreaks) return { d: bd, f: 1, g: null, dir };
  const st = breakStrength(x.tmap || x.temp, best.line, best.i), g = st ? st.g : BRK_FLOOR;   // a line the map drew is a break even where the map runs out beside it
  return { d: bd, g, f: brkF(g), dir, a: st ? st.a : null, b: st ? st.b : null };
}
// The Trip plan rules of Dec 13, 2026 (Kyle; plans/requirements/trip-plan-rules.md; CFG.planRules). R1: "sharp temp brakes or temp lines and chlorophyll
// lines/breaks near a bank or high spot is always best bet" (3:13 PM). R2: "Current plays a bigger role when fishing the coast line with water shallower
// than 400ft, doesnt matter as much when offshore" (3:15 PM). R3: yellowfin 4 regular miles out and 300 ft (FISH). R4: counts against water, pelagics and
// white seabass only (1:09 PM).
const BANK_RE = /\bbanks?\b|high spot|ridge|knoll|canyon|escarpment|\besc\.|seamount|fathom|\bthe \d{2,3}\b/i;   // a bank or high spot, by its name or notes (criterion 3)
const FLOOR_RE = /\bbanks?\b|high spot|ridge|knoll|seamount|fathom|\bthe \d{2,3}\b/i;   // a top that rises out of deep water: judged for the yellowfin floor by the water around it
const bankF = d => d == null || d >= 3 ? 0 : d <= 1 ? 1 : (3 - d) / 2;   // D6: full credit within 1 nm of the bank, none by 3 nm
// Kyle, Dec 14, 7:39 AM (San Diego yellowfin "could be at the outside banks to in and near mexico"): a known ground of the "bonus" kind (the weather buoys)
// never leads by being one. Its lift counts only where the water there already looks right (a temperature or color break within 3 nm), scaled by how
// well the water suits the fish, and is smaller than any break on a bank: the banks, the Coronados and the Mexican side are equal candidates. (It was 1.0.)
const BRK_ON_BANK = 2.5, BRK_OFF_BANK = .5, KNOWN_YF = .3, RARE_F = .25;
const kgName = n => n.replace(/ tuna$/i, '').toLowerCase();   // Kyle, Dec 14, 7:40 AM: "a known yellowfin ground" (not "yellowfin tuna ground")
const LIFT_SAY = .3;   // a lift this big or more is said first   // a sharp break on a bank adds 2.5 (good water alone, up to 2); away from a bank half of v0.35's lift
const tierF = g => g >= BRK_STRONG ? 1 : g >= BRK_MOD ? .6 : .25;
const CBRK_MOD = Math.log10(4 / 3), CBRK_SHARP = Math.log10(1.5), CLEAR_MG = .25;   // color: a 1.33x change a nm (the pipeline's line), sharp at 1.5x; clear side 0.25 mg/m³ or under
const cbrkOf = (a, b) => { if (a == null || b == null || !(a > 0 && b > 0)) return null; const lo = Math.min(a, b), hi = Math.max(a, b); if (lo > CLEAR_MG) return null;   // green to greener is not a pelagic break
  const g = Math.max(CBRK_MOD, Math.log10(hi / lo) / 2); return { g, lo, hi, w: g >= CBRK_SHARP - 1e-9 ? 'sharp' : 'moderate' }; };   // the water 1 nm either side; a line the pipeline drew is at least moderate
const chlWord = c => c < .15 ? 'clear blue' : c < .3 ? 'blue-green' : c < 1 ? 'green' : 'off-color green';
function cbrkNear(ll, x) {   // the nearest color break (data/app.json chl.cbrk, pipeline/big_chl.py): { d: nm, g, lo, hi, w }, or null (none, or no reading beside it, or green on both sides)
  if (!x.cbrk || !x.cbrk.length || !x.chl) return null; const k = Math.cos(ll.lat * Math.PI / 180); let best = null;
  for (const line of x.cbrk) for (let i = 0; i < line.length; i++) { const d = Math.hypot((line[i][0] - ll.lng) * k, line[i][1] - ll.lat) * 60; if (!best || d < best.d) best = { d, line, i }; }
  const p = best.line[best.i], q = best.line[Math.min(best.line.length - 1, best.i + 1)], o = best.line[Math.max(0, best.i - 1)], kp = Math.cos(p[1] * Math.PI / 180);
  let tx = (q[0] - o[0]) * kp, ty = q[1] - o[1]; const l = Math.hypot(tx, ty); if (!l) return null; tx /= l; ty /= l;
  const c = cbrkOf(x.chl(p[1] + tx / 60, p[0] - ty / 60 / kp), x.chl(p[1] - tx / 60, p[0] + ty / 60 / kp)); return c ? { ...c, d: breakNm(ll, x.cbrk) } : null;
}
// along the coast: under 400 ft and within 5 nm of a shore; offshore a quarter. Kyle, Dec 14, 7:39 AM: "The coast around an island is pretty much the same as
// the actual california coast line, just more pelagics at the islands typically but not always": an island's shore counts as coast, at full weight (it was the mainland's only)
const CUR_W = .6, CUR_FULL = .6, CUR_OFF = .25, CUR_FT = 400, COAST_NM = 5;
const curCoast = (ft, shore) => ft != null && ft < CUR_FT && shore != null && shore <= COAST_NM;   // shore: nm from the mainland or an island, whichever is nearer
const curLift = (kn, ft, shore) => kn == null || kn < .1 ? 0 : CUR_W * Math.min(1, (kn - .1) / (CUR_FULL - .1)) * (curCoast(ft, shore) ? 1 : CUR_OFF);   // slack (under 0.1 kn) adds nothing; from there it grows with the speed to a cap at 0.6 kn
function floorFt(c) {   // the depth a fish's floor is judged by: a bank or high spot by the deepest water within 1 nm of its mark (D6), anything else by its own depth
  const ft = planDepthFt(c); if (!depth || !FLOOR_RE.test(c.txt || c.n || '')) return ft;
  let deep = ft; const k = Math.cos(c.lat * Math.PI / 180);
  for (const r of [.25, .5, .75, 1]) for (let b = 0; b < 360; b += 30) { const d = depth(c.lat + r * Math.cos(b * Math.PI / 180) / 60, c.lon + r * Math.sin(b * Math.PI / 180) / 60 / k); if (d != null && (deep == null || d * 3.28084 > deep)) deep = d * 3.28084; }
  return deep;
}
// R4 (Kyle, 1:09 PM Dec 13: "Only care when there are pelagics or seabass in the count really"): anything that sets the boats' counts beside the water
// counts only these: the Pelagic group as Kyle set it at 11:18 PM Dec 13 (barracuda, white seabass and the two salmon in it)
const PLAN_COUNT_FISH = new Set(['Yellowtail', 'Bluefin tuna', 'Yellowfin tuna', 'Albacore', 'Skipjack', 'Bonito', 'Barracuda', 'Dorado', 'Wahoo', 'Striped marlin', 'Swordfish', 'Opah', 'Thresher shark', 'Mako shark', 'Chinook salmon', 'Coho salmon', 'White seabass']);
const and2 = a => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`;
// California Groundfish Exclusion Areas, effective 2024-01-01. Year-round point screen.
// https://wildlife.ca.gov/Conservation/Marine/GroundfishExclusionAreas
// 14 CCR §§1.91, 27.50 and 50 CFR §660.70(t). Coordinates are degrees and decimal minutes.
// No assessment of tracks, drift paths or catch aboard. Recheck regulations before fishing.
const GEA_TARGETS = new Set(['Rockfish', 'Vermilion rockfish', 'Bocaccio', 'Lingcod', 'Sculpin']);
const GEA_RINGS = [
  [[33, 46.14, 119, 10.45], [33, 46.14, 119, 5.96], [33, 41.40, 119, 5.96], [33, 41.40, 119, 10.45]], // Hidden Reef
  [[33, 33.64, 119, 18.54], [33, 33.64, 119, 7.57], [33, 27.90, 119, 7.57], [33, 27.90, 119, 18.54]], // West of Santa Barbara Island
  [[33, 21.00, 119, 53.00], [33, 21.00, 119, 45.67], [33, 11.00, 119, 45.67], [33, 11.00, 119, 53.00]], // Potato Bank
  [[33, 5.51, 119, 41.29], [33, 8.64, 119, 36.71], [33, 3.50, 119, 31.69], [33, 0.36, 119, 36.27]], // 107/118 Bank
  [[32, 50.86, 119, 29.40], [32, 56.96, 119, 19.82], [32, 54.69, 119, 17.78], [32, 48.59, 119, 27.35]], // Cherry Bank
  [[32, 43.75, 119, 37.00], [32, 43.75, 119, 34.29], [32, 31.95, 119, 26.94], [32, 30.47, 119, 29.71], [32, 39.54, 119, 37.00]], // Seamount 109
  [[32, 42.00, 118, 0.05], [32, 42.00, 117, 50.00], [32, 36.70, 117, 50.00], [32, 36.18, 117, 50.27], [32, 36.18, 118, 0.05]], // 43-Fathom Spot
  [[32, 27.39, 119, 37.00], [32, 27.39, 119, 31.60], [32, 20.00, 119, 31.60], [32, 20.00, 119, 37.00]], // Northeast Bank
].map(r => r.map(([n, m, w, t]) => [n + m / 60, -w - t / 60]));
function inGroundfishArea(ll) {
  const { lat, lng } = ll;
  if (lat < 32 || lat > 34 || lng < -120 || lng > -117) return false;
  return GEA_RINGS.some(r => inRing(r, lat, lng) || r.some(([a, b], i) => {
    // Count a point on an edge or vertex even where the crossing test excludes it.
    const [c, d] = r[(i + 1) % r.length], eps = 1e-9;
    return Math.abs((lat - a) * (d - b) - (lng - b) * (c - a)) <= eps * Math.hypot(c - a, d - b) &&
      (lat - a) * (lat - c) + (lng - b) * (lng - d) <= eps;
  }));
}
const geaCaution = 'Groundfish Exclusion Area. No groundfish fishing or fishing with groundfish aboard. Check CDFW before leaving.';

// Fishing method and geography, separate from forecast zone, legal status and distance run.
// A place name containing "bank" or "canyon" is insufficient. Use stable public chart IDs
// for known exceptions. A saved mark that happens to have the same name is still a private mark.
const INSHORE_NM = 5;  // Planning fallback only. Independent of current scoring and warning zones.
const WATER_BY_ID = new Map([
  ['f43', 'offshore'], ['m14', 'offshore'], ['mackerel', 'offshore'], ['cortes', 'offshore'],
  ['farns', 'inshore'], ['coronados', 'inshore']
]);
function fishingWater(sp) {
  const id = !sp.mine && sp.spot?.id;
  if (WATER_BY_ID.has(id)) return WATER_BY_ID.get(id);
  if ((sp.kg || sp.kx)?.n === 'Box Canyon' || planInBay(sp) || sp.ground) return 'inshore';
  const shore = landDist(sp.ll);
  if (!shore) return 'unknown';
  if (shore.any <= INSHORE_NM && !sp.brk) return 'inshore';
  return 'offshore';
}
function openWaterLead(sp) {
  return fishingWater(sp) === 'offshore' && !sp.art && !sp.chart &&
    (sp.brk || sp.kg || sp.lf?.bank || BANK_RE.test(sp.txt || '') || sp.lf?.brk > 0 || sp.lf?.cbrk > 0);
}
function driftOptions(ranked, limit) {
  // Alternatives, never a timed route. Keep distinct areas in rank order.
  const out = [];
  for (const sp of ranked) {
    if (sp.bk || !planGround(FISH.Halibut, sp) || fishingWater(sp) !== 'inshore') continue;
    if (out.some(other => sp.n === other.n || nmBetween(sp.ll, other.ll) < 1)) continue;
    out.push(sp);
    if (out.length === limit) break;
  }
  return out;
}
function driftWhy(sp, first) {
  // Don't turn a text match, local mark or temperature into an observed bottom survey.
  const g = sp.ground;
  const depth = g && /about (\d+) ft/i.exec(g.note || '');
  const at = depth ? ` around ${depth[1]} ft` : '';
  if (g?.k === 'sand') {
    if (/shoal/i.test(g.n)) return `The shoal changes depth${at}. Look for a sand edge outside traffic lanes.`;
    const firstDepth = /about (\d+) ft/i.exec(first?.ground?.note || '');
    const change = depth && firstDepth ? Number(depth[1]) - Number(firstDepth[1]) : 0;
    if (change) return `Try sand${at}, about ${Math.abs(change)} ft ${change > 0 ? 'deeper' : 'shallower'} than the first area. Check for bait near the bottom.`;
    return `Sand${at} gives halibut cover to ambush bait. Look for a change in the bottom along the flat.`;
  }
  if (g?.k === 'bay') return 'This ground is inside the bay. Look for a sandy edge clear of channels, moorings and traffic.';
  if (sp.mine) return 'Your saved mark is in range. Check the bottom for sand and bait before choosing a drift.';
  return 'This coastal area fits your range. Check for sand next to structure and bait near the bottom.';
}

function offshoreWhy(sp) {
  if (sp.brk) return 'Check both sides of this temperature break for bait, birds and floating kelp.';
  if (sp.lf?.cbrk > 0) return 'Look for a color change nearby. Check the edge for bait before covering more water.';
  if (sp.lf?.brk > 0) return 'Look for a temperature change near the structure. Check both sides for bait.';
  if (sp.kg) return 'A known fishing area. Look for bait before spending time here.';
  if (/canyon/i.test(sp.n)) return 'Work across the canyon edge and compare the water on each side. Watch for a seam or diving birds.';
  if (/escarpment/i.test(sp.n)) return 'Search along the drop-off. Current crossing the edge can concentrate bait.';
  if (sp.mine) return 'Your mark is within range. Look for bait, birds or a water change before stopping.';
  return 'Search the up-current side of the high ground for bait and bird activity.';
}
// The fish's own season on the day planned. Unconfirmed comes first: an unsettled rule is never read as open or closed.
function seasonIssue(name, day) {
  const F = FISH[name];
  if (F?.unconf?.(day)) return { k: 'unconfirmed', short: '2027 rules unconfirmed', txt: GF_UNCONFIRMED };
  return F?.closed?.(day) ? { k: 'closed', short: 'Closed on this date', txt: F.closedTxt } : null;
}
// The same for a trip that ends on a later day: what's aboard has to be legal then too (14 CCR 27.20(b)(1)(A)).
function tripSeason(name, day, endDay) {
  const now = seasonIssue(name, day), late = !now && endDay ? seasonIssue(name, endDay) : null;
  return now || (late && { ...late, late: true, short: `${late.short.replace(' on this date', '')} by your return`, txt: `If you’re out past midnight, it will be ${lab(laDay(endDay))}. ${late.txt}` });
}
// Places the Plan never suggests, and why (Kyle, Dec 22: gray pins with a clear reason, left out of stops, routes and shared plans).
// "closed": closed for the fish picked, or for everything. "unconfirmed": it depends on something this app doesn't know, such as how you fish.
const FARNSWORTH = [33.34333, -118.5205];
// Farnsworth Offshore SMCA, 14 CCR 632(b)(130), read Dec 22, 2026. Its "pelagic finfish" (632(a)(3)), as this app names them.
const PELAGIC = /tuna|yellowtail|bonito|dorado|barracuda|skipjack|albacore|marlin|swordfish|mako|thresher|salmon|mackerel/i;
function areaIssue(ll, fish) {
  if (GEA_TARGETS.has(fish) && inGroundfishArea(ll))
    return { k: 'closed', word: 'Closed', why: 'Closed to rockfish, lingcod, sculpin and other groundfish all year (Groundfish Exclusion Area, since Jan 1, 2024).' };
  const a = MPAS ? mpaAt(ll) : null;
  if (a?.noTake) return { k: 'closed', word: 'Closed', why: `No fishing: inside ${a.name}.` };
  const far = nmBetween(ll, L.latLng(FARNSWORTH[0], FARNSWORTH[1]));
  if (a ? a.name === 'Farnsworth Offshore SMCA' : !MPAS && far < .1) {
    const shut = fish && fish !== 'White seabass' && !PELAGIC.test(fish);
    return { k: shut ? 'closed' : 'unconfirmed', word: shut ? 'Closed' : 'Unconfirmed', why: `Inside Farnsworth Offshore SMCA, a state conservation area. ${shut ? `${fish} can’t be taken here: only` : 'It depends on how you fish, which this app doesn’t know: only'} open-water fish like yellowtail and tuna (hook and line or spear) and white seabass (spear only) are allowed.` };
  }
  // Without the reserve map, still hold back the one built-in spot known to sit in a limited-take reserve.
  if (a && MPA_KNOWN[a.name]) return null;   // allowed by the methods the plan covers
  if (a || (!MPAS && far < 2))
    return { k: 'unconfirmed', word: 'Unconfirmed', why: `Inside ${a ? a.name : 'a Farnsworth conservation area'}, ${!a || /MCA/.test(a.name) ? 'a conservation area with limited take' : 'a protected area with its own limits'}. What you can keep depends on the fish and how you fish, and this app doesn’t know your method.` };
  return null;
}
const areaFish = () => { const v = $('#planFish')?.value; return v && v !== 'best' ? v : lastPlan?.pick || ''; };   // the fish the pins answer for
function areaRow(ll, spot) {   // a tapped place: closed or unconfirmed first, else the groundfish warning that goes with an open one
  const fish = areaFish(), issue = areaIssue(ll, fish);
  if (issue && (spot?.id || spot?.mine || inGroundfishArea(ll))) return `<div class="mparow nt area-off"><i class="ic ic-ban" aria-hidden="true"></i> <strong>${issue.word}${GEA_TARGETS.has(fish) && inGroundfishArea(ll) ? ` for ${esc(fish.toLowerCase())}` : ''}</strong>. ${esc(issue.why)} The Plan leaves it out. <a href="${inGroundfishArea(ll) ? CDFW_GEA : CDFW_MPA}" target="_blank" rel="noopener noreferrer">Check CDFW</a>.</div>`;
  const season = spot?.id && fish && seasonIssue(fish, dayNoon(planDay || dayAdd(laDay(new Date()), 1)));   // the day being planned
  if (season) return `<div class="mparow"><i class="ic ic-alert" aria-hidden="true"></i> <strong>${esc(fish)}</strong>. ${esc(season.txt)}</div>`;
  return inGroundfishArea(ll) ? `<div class="mparow nt"><i class="ic ic-alert" aria-hidden="true"></i> <strong>Groundfish Exclusion Area</strong>. Closed to rockfish, lingcod, sculpin and other groundfish all year. No fishing here for anything else with groundfish aboard. <a href="${CDFW_GEA}" target="_blank" rel="noopener noreferrer">Check CDFW</a>.</div>` : '';
}
function skippedPlaces(x) {   // named places in range that the Plan left out, nearest first, with the reason: silence would read as approval
  const seen = new Set();
  return [...visibleSpots(), ...marks.map(m => ({ n: m.name || 'Mark', lat: m.lat, lon: m.lon, mine: true, m }))].map(s => {
    const ll = L.latLng(s.lat, s.lon), nm = nmBetween(x.harbor, ll);
    if (nm > x.range || (x.bay && !planInBay(s))) return null;
    const issue = areaIssue(ll, x.name);
    return issue && { n: s.n, ll, nm, mine: !!s.mine, spot: s.mine ? markSpot(s.m) : s, ...issue };
  }).filter(s => s && !seen.has(s.n) && seen.add(s.n)).sort((a, b) => a.nm - b.nm);
}
function planSpots(x) {   // spots, marks and charted structure within range, scored for this fish
  const F = x.F, out = [];
  if ((x.offshore && !F.pel) || tripSeason(x.name, x.day, x.endDay)) return [];
  const excludeGEA = GEA_TARGETS.has(x.name);
  const known = [...visibleSpots().map(sp => ({ n: sp.n, lat: sp.lat, lon: sp.lon, dep: sp.dep, txt: `${sp.n} ${sp.note || ''}`, art: /artificial reef/i.test(sp.n) || /reef coordinates/i.test(sp.src || ''), spot: sp })),
    ...marks.map(m => ({ n: m.name || 'Mark', lat: m.lat, lon: m.lon, txt: `${m.name || ''} ${(TYPES[m.type] || TYPES.pin)[1]}`, mine: true, spot: markSpot(m) }))];
  const list = known.concat(groundSpots(x.name), knownSpots(x), knownExtra(x), planCharted(known)), rules = !!CFG.planRules;
  for (const c of list) {
    if (x.bay && !planInBay(c)) continue;   // v0.21.0: "Stay in the bay": this harbor's own bay only
    const ll = L.latLng(c.lat, c.lon), nm = nmBetween(x.harbor, ll); if (nm > x.range) continue;
    if (excludeGEA && inGroundfishArea(ll)) continue;
    if ((!c.mine || x.bay) && !sameBay(x.harbor, c)) continue;   // v0.20.0: a place inside a bay is offered only from a harbor in that bay. From another one the straight-line run crosses land
    const mp = MPAS ? mpaAt(ll) : null;
    if (!MPAS && areaIssue(ll, x.name)) continue;
    if (mp && !(c.mine && MPA_KNOWN[mp.name]) && !(c.kg && !mp.noTake && c.kg.mpa === mp.name)) continue;   // no-fishing reserves. A known ground stays only in a limited-take area its own entry names, never in a no-take one
    const ft = planDepthFt(c), legal = F.legalMin ? F.legalMin(x.day) : 0;   // a depth rule in force that day is a hard line: no slack, and no spots of unknown depth
    if (legal && (ft == null || ft < legal)) continue;
    if (!c.kg && !c.kx && ((F.min && ft != null && ft < F.min * .8) || (F.max && ft != null && ft > F.max * 1.5))) continue;
    if (!c.kg && !c.kx && F.floor) { const fft = floorFt(c); if (fft != null && fft < F.floor) continue; }   // Kyle, Dec 13: a floor with no slack (yellowfin 300 ft); a bank by the water around it   // the table's depths are rules of thumb: a known ground is the owner's word, and beats them (yellowtail and white seabass in 250 ft, Dec 12, 2026)
    if (!c.kg && !c.kx && !fishHere(F, ll, c.txt, x.log.some(e => nmBetween(L.latLng(e.lat, e.lon), ll) < 1))) continue;   // v0.18.4: this fish's distance from land, and bay fish in bays
    const t = x.temp ? x.temp(c.lat, c.lon) : null, why = [], lifts = [], lf = {}; let sc = 0, wf = 1;   // wf: how well the water suits the fish, 0 to 1   // lifts: [how much, its words], the biggest said first (rules)
    if (c.kx && (t == null || !x.rng || t < x.rng[0])) continue;   // a rare exception only in the fish's own water (yellowfin at Box Canyon: 68°F or warmer)
    const bank = BANK_RE.test(c.txt || ''), bN = F.pel ? breakNear(ll, x) : null, cN = F.pel && rules ? cbrkNear(ll, x) : null;
    if (legal) why.push(`${Math.round(ft / 6)} fm: deeper than the ${Math.round(legal / 6)} fm rule`);
    if (F.t) {
      if (t == null) continue;
      const r = x.rng, off = t < r[0] ? r[0] - t : t > r[1] ? t - r[1] : 0;
      // v0.18.4: warm-enough water alone isn't a sign that open-water fish are there; for offshore fish (tuna, swordfish, opah)
      // it counts in full only with a temperature break near the spot or their own catches near it
      const roam = F.pel && (F.min || F.floor || 0) >= 300, backed = !roam || (bN && bN.d < 3) || (cN && cN.d < 3) || x.log.some(e => nmBetween(L.latLng(e.lat, e.lon), ll) < 3);
      wf = Math.max(0, 1 - off / 4); sc += (backed ? 2 : .8) * wf;
      why.push(off < .05 ? `${t.toFixed(1)}°F, right in ${x.mine ? 'your' : 'its'} range` : `${t.toFixed(1)}°F, ${off.toFixed(1)}° ${t < r[0] ? 'cooler' : 'warmer'} than ${x.mine ? 'you usually catch them' : 'ideal'}`);
    } else sc += (F.min || 0) >= 900 ? .8 : 1.6;   // v0.18.4: fish that live on the spot all year (rockfish, sheephead) are a surer bet than 1 point said; deep roamers (swordfish) aren't
    const artBk = !!(F.struct && c.art);   // Kyle, Dec 12: for yellowtail an artificial reef is a backup, below real structure, and not "the right kind of bottom"
    if (c.kg) sc += .8;
    else if (artBk) why.push('an artificial reef: a backup, below real structure');
    else if (F.hab && F.hab.test(c.txt)) { sc += .8; why.push('the right kind of bottom'); }
    if (F.pel && !rules) { const b = bN, bd = b && b.d; if (bd != null && bd < 3) { const w = b.g != null ? `${brkWord(b.g)} ` : ''; sc += (3 - bd) / 3 * b.f; why.push(bd < .5 ? `right on a ${w}temperature break` : `${bd.toFixed(1)} nm from a ${w}temperature break`); } }   // v0.32.2: counted by the break's strength
    if (F.pel && rules) {   // R1: a break near a bank or high spot lifts most; the same break away from one, half of what it did. Temperature or color, the larger counts
      const at = d => d < .5 ? 'across' : `${d.toFixed(1)} nm from`, cap = w => w[0].toUpperCase() + w.slice(1); let tl = null, cl = null;
      if (bN && bN.d < 3) { const g = bN.g != null ? bN.g : BRK_FLOOR, w = brkWord(g), v = bank ? BRK_ON_BANK * tierF(g) * bankF(bN.d) : BRK_OFF_BANK * bN.f * (3 - bN.d) / 3;
        const rg = bN.a != null && bN.b != null ? ` (${span(Math.min(bN.a, bN.b).toFixed(1), Math.max(bN.a, bN.b).toFixed(1))}°F)` : '';
        tl = [v, bank && bankF(bN.d) > 0 ? `${cap(w)} temperature break${rg} ${at(bN.d)} ${c.n}` : bN.d < .5 ? `right on a ${w} temperature break` : `${bN.d.toFixed(1)} nm from a ${w} temperature break`]; lf.brk = +v.toFixed(4); }
      if (cN && cN.d < 3) { const v = bank ? BRK_ON_BANK * (cN.w === 'sharp' ? 1 : .6) * bankF(cN.d) : BRK_OFF_BANK * (cN.w === 'sharp' ? 1 : .75) * (3 - cN.d) / 3;
        cl = [v, bank && bankF(cN.d) > 0 ? `${cap(cN.w)} water color break ${at(cN.d)} ${c.n}: ${chlWord(cN.hi)} to ${chlWord(cN.lo)}` : `${cN.d.toFixed(1)} nm from a ${cN.w} water color break`]; lf.cbrk = +v.toFixed(4); }
      const top = tl && cl ? (cl[0] > tl[0] ? cl : tl) : tl || cl; if (top) { sc += top[0]; lifts.push(top); }
    }
    if (c.kb) { const kw = `a known ${kgName(x.name)} ground: a general area about ${+(2 * (c.kb.r || .5)).toFixed(1)} nm across`, v = (bN && bN.d < 3) || (cN && cN.d < 3) ? KNOWN_YF * wf : 0;   // Kyle, Dec 13: adds to the score; Dec 14: only where the water lifts it
      sc += v; lf.known = +v.toFixed(4); if (v >= LIFT_SAY) lifts.push([v, kw]); else why.push(kw); }   // not lifted: said right after the water, so it stays among the three reasons shown
    const fcd = planCurT ? fcAt(c.lat, c.lon, planCurT) : null;   // a later day: the current forecast for that morning, where the radar reaches
    const fz = planFix && planFix.curAt ? planFix.curAt.find(z => nmBetween(L.latLng(z[0], z[1]), ll) <= z[2]) : null;   // tests pin the current by place
    const current = planFix && planFix.noCur ? null : fz ? fz[3] : C ? (planCurT ? fcd : curAt(c.lat, c.lon, 'now')) : null;
    // A nearby estimate, a model or today's reading cannot stand in for a future point.
    const cd = current && !current.near && !current.model && !current.baja && (!planCurT || current.fc || !!fz)
      ? curDesc(current,c.lat,c.lon) : null;
    if (rules && cd) { const dm = landDist(ll), main = dm ? dm.main : null, shore = dm ? dm.any : null, v = curLift(cd.kn, ft, shore); lf.cur = +v.toFixed(4); lf.ft = ft == null ? null : Math.round(ft); lf.main = main == null ? null : +main.toFixed(2); lf.shore = shore == null ? null : +shore.toFixed(2);   // R2
      if (v > 0) { sc += v; lifts.push([v, curCoast(ft, shore) ? `Current ${cd.kn.toFixed(1)} kn ${cd.word.toLowerCase()}: moving water helps along the coast` : `Current ${cd.kn.toFixed(1)} kn: counted lightly this far out`]); } }
    if (cd && x.pat && x.pat.cur.length && curSimple(cd.word) === x.pat.cur[0][0]) { sc += .5; why.push(`${curShort(cd)}: how you catch them`); }
    const near = x.log.filter(e => nmBetween(L.latLng(e.lat, e.lon), ll) < 1).reduce((n, e) => n + (e.count || 1), 0);
    if (near) { sc += Math.min(1, near * .25); why.push(`you’ve logged ${near} here`); }
    if (c.mine) sc += .2;
    if (c.ground) { sc += c.ground.k === 'sand' ? .6 : .3; if (c.ground.k === 'kelp') why.push(c.kelpPx === false ? 'kelp seen in this square by satellite this season' : 'kelp seen there by satellite this season'); }   // a named ground the owner approved outranks a bare chart symbol
    if (!F.pel && nm > 15) sc *= Math.max(.3, 1 - (nm - 15) / 40);   // v0.22.0 (review): bottom fish aren't worth a long run when there's ground closer in
    if (c.chart) { sc -= .15; why.push('on NOAA’s chart'); }   // a named spot or one of their own marks wins a tie
    if (rules && lifts.length) { lifts.sort((a, b) => b[0] - a[0]); why.unshift(...lifts.filter(l => l[0] >= LIFT_SAY).map(l => l[1])); why.push(...lifts.filter(l => l[0] < LIFT_SAY).map(l => l[1])); }   // the first reason names the rule that lifted the place most; a small lift (a 0.1 kn drift) is said last, so the place's own reasons stay in the three shown
    if (c.kx) { sc *= RARE_F; why.unshift(`${c.n}: closer in than ${x.name.replace(/ tuna$/, '').toLowerCase()} usually are, but a known exception`); }   // Kyle, Dec 13: "very rare", scored low
    if (c.kg) { if (mp) why.unshift(`inside ${mp.name} (${mp.rule})`); why.unshift(`a known ${kgName(x.name)} ground`); }   // first, so the three reasons shown always carry them
    if (inMexico(ll)) why.unshift('🇲🇽 Mexican waters: license and boat permit needed');   // first: the list shows three reasons, and this one must never be cut
    const tier = c.kg && (!F.t || t >= x.rng[0]) ? 0 : artBk ? 2 : 1;   // a known ground in water at or above the fish's lower bound ranks first; a backup ranks last
    if (c.kg && tier === 1 && CFG.rankGrounds && F.t && t != null) why.splice(why.indexOf(`a known ${kgName(x.name)} ground`) + (mp ? 2 : 1), 0, `moved down: ${t.toFixed(1)}°F, below the ${+x.rng[0].toFixed(1)}°F low end of its range`);   // v0.32.2: says why it is below the other grounds
    out.push({ ...c, ll, nm, t, cd, current, sc: sc - nm / x.range * .4, why, tier, bk: tier === 2, lf: rules ? { ...lf, bank } : null });
  }
  if (F.pel && x.brk && x.temp && !x.bay) {   // open-water fish: the best stretch of temperature break within range is a spot of its own
    // v0.32.2 (Kyle, Dec 12: "Strongest near a named bank"; CFG.planBreaks; revised Dec 13): of the breaks in range, in this fish's water, the one shown is the
    // strongest within BANK_NM of a named bank or known ground, else the strongest. Every break the map draws counts. It is listed below every known ground and
    // named place in range (the sort below), so it leads only when nothing else is in range.
    const rank = !!CFG.planBreaks, named = rank ? visibleSpots().filter(sp => !sp.private && isFinite(sp.lat) && !/artificial reef/i.test(sp.n) && !/reef coordinates/i.test(sp.src || '') && !planInBay({ lat: sp.lat, lon: sp.lon }) && !areaIssue(L.latLng(sp.lat, sp.lon), x.name))
      .map(sp => ({ n: sp.n, ll: L.latLng(sp.lat, sp.lon) })).concat(knownSpots(x).map(g => ({ n: g.n, ll: L.latLng(g.lat, g.lon) }))) : [];
    const better = (p, q) => !q || (p.bank ? 1 : 0) - (q.bank ? 1 : 0) || p.g - q.g || q.nm - p.nm;   // near a bank first, then the stronger, then the nearer
    let best = null;
    for (const line of x.brk) for (let i = 0; i < line.length; i += 2) {
      const ll = L.latLng(line[i][1], line[i][0]), nm = nmBetween(x.harbor, ll); if (nm > x.range || areaIssue(ll, x.name)) continue;
      const bft = planDepthFt({ lat: ll.lat, lon: ll.lng });   // v0.18.4: a break counts only in this fish's water: tuna past the shelf, not on it
      if (F.min && (bft == null || bft < F.min * .8)) continue; if (F.max && bft != null && bft > F.max * 1.5) continue; if (F.floor && (bft == null || bft < F.floor)) continue;
      if (!fishHere(F, ll, '', false)) continue;
      const t = x.temp(ll.lat, ll.lng); if (t == null) continue;
      const r = x.rng, off = t < r[0] ? r[0] - t : t > r[1] ? t - r[1] : 0;
      const sc = 2 * Math.max(0, 1 - off / 4) + (x.cnt >= 5 ? 1 : 0) - nm / x.range * .4;   // Kyle, Dec 12: the big bonus only when the boats' counts show 5 or more of this fish
      if (!rank) { if (!best || sc > best.sc) best = { ll, nm, t, sc, str: null, bank: null }; continue; }
      if (off >= 4) continue;   // water far outside the fish's range: no break there is a reason to run
      const str = breakStrength(x.tmap || x.temp, line, i), g = str ? str.g : BRK_FLOOR; let bank = null;
      for (const b of named) { const d = nmBetween(ll, b.ll); if (d <= BANK_NM && (!bank || d < bank.d)) bank = { n: b.n, d }; }
      const cand = { ll, nm, t, sc, str, g, bank };
      if (!best || better(cand, best) > 0) best = cand;
    }
    if (best) {
      const d = 1 / 60, around = best.str && best.str.a != null && best.str.b != null ? [best.str.a, best.str.b] : [[d, 0], [-d, 0], [0, d], [0, -d]].map(([a, b]) => x.temp(best.ll.lat + a, best.ll.lng + b / Math.cos(best.ll.lat * Math.PI / 180))).filter(v => v != null);
      const lo = Math.min(best.t, ...around), hi = Math.max(best.t, ...around), dir = COMPASS[Math.round(bearing(x.harbor, best.ll) / 22.5) % 16];
      const where = best.bank ? `near ${best.bank.n}` : `${best.nm.toFixed(0)} nm ${dir}`;
      const why = rank ? [`${best.g.toFixed(2)}°F a nm at its sharpest: a ${brkWord(best.g)} break`, ...(best.bank ? [`${best.bank.d.toFixed(1)} nm from ${best.bank.n}`] : []), `${span(lo.toFixed(1), hi.toFixed(1))}°F across it in 2 nm`]
        : [`${span(lo.toFixed(1), hi.toFixed(1))}°F across it`];
      out.push({ n: `Temperature break ${where}`, lat: best.ll.lat, lon: best.ll.lng, ll: best.ll, nm: best.nm, t: best.t, sc: best.sc + .3, brk: true, tier: F.struct ? 2 : 1, bk: !!F.struct, str: rank ? +best.g.toFixed(2) : null, bank: best.bank ? best.bank.n : null,
        why: [...why, ...(CFG.planRules && !best.bank ? ['not near a bank'] : []), ...(F.struct ? ['open water with no structure: a backup'] : []), gps(best.ll)], spot: { n: 'Temperature break', s: 'Break', note: `${span(lo.toFixed(1), hi.toFixed(1))}°F across the break` } });
    }
  }
  if (CFG.rankGrounds) {   // v0.32.2 (Kyle, Dec 12, as read on Dec 13): his order is the starting order; the day moves a ground only for a clear reason, said in words
    const k0 = out.filter(q => q.tier === 0);
    if (k0.length) {
      const refs = knownSpots(x).map(g => ({ n: g.n, ll: L.latLng(g.lat, g.lon), w: x.wxAt ? x.wxAt(g) : null })).filter(r => r.w);   // all his grounds for this fish, whatever the range, so the range never reorders them
      for (const q of k0) {
        const w = x.wxAt ? x.wxAt(q) : null, others = refs.filter(r => r.n !== q.n), down = [], told = new Set();
        const nmd = r => { const t = told.has(r.n) ? '' : placeNote(r.ll); told.add(r.n); return r.n + t; };   // Dec 15: the calmer place it is compared to carries its Mexico or reserve note, once
        if (w && others.length) {
          const cw = others.reduce((m, r) => r.w.hi < m.w.hi ? r : m), dk = w.hi - cw.w.hi;
          if (dk >= KG_WX_KN) down.push(`forecast ${Math.round(dk)} kn windier than ${nmd(cw)}`);
          const os = others.filter(r => r.w.seas != null);
          if (w.seas != null && os.length) { const cs = os.reduce((m, r) => r.w.seas < m.w.seas ? r : m), df = w.seas - cs.w.seas; if (df >= KG_WX_FT) down.push(`seas ${df.toFixed(1)} ft higher than ${nmd(cs)}`); }
        }
        const b = F.pel ? breakNear(q.ll, x) : null, up = !!(b && b.d <= KG_BRK_NM && (b.g == null || b.g >= BRK_MOD));   // a weak break is common inshore: it is said in the ground's line, and moves nothing
        q.mv = (up ? 1 : 0) - (down.length ? 1 : 0);
        const say = [...(up ? [`moved up: a ${b.g != null ? `${brkWord(b.g)} ` : 'temperature '}break ${b.d < .5 ? 'across it' : `${b.d.toFixed(1)} nm ${b.dir}`}`] : []), ...(down.length ? [`moved down: ${down.join(' and ')}`] : [])];
        const at = q.why.indexOf(`a known ${kgName(x.name)} ground`) + 1; q.why.splice(at + (q.why[at] && /^inside /.test(q.why[at]) ? 1 : 0), 0, ...say);
      }
    }
  }
  const brkLast = !!CFG.planBreaks;   // a break never ranks above a known ground or a named place in range
  out.sort((a, b) => a.tier - b.tier || (brkLast ? (a.brk ? 1 : 0) - (b.brk ? 1 : 0) : 0) || (a.tier === 0 ? (b.mv || 0) - (a.mv || 0) || a.ko - b.ko || a.nm - b.nm : 0) || b.sc - a.sc);   // known grounds first: his order, moved only for a clear reason, the run the last tie-break; then everything else by score; backups last
  if (x.offshore) return out.filter(openWaterLead);
  if (x.coast) return out.filter(sp => fishingWater(sp) === 'inshore');
  return out;
}
async function planForecast(port) {   // the same NWS forecast the Today tab shows; fetched again if it's over 3 hours old
  const p = harborPoint(3, port); if (!p) return null;
  const key = `fc.${p.lat},${p.lng}`; let f = store.get(key, null);
  if (!f || Date.now() - f.at > 3 * 3600e3) { await loadForecast(true, port); f = store.get(key, null); }
  return f;
}
// a range in the planner's words: "6–9", and one number when its two ends are the same ("wind 8 kn", never "8–8 kn")
const span = (a, b) => (String(a) === String(b) ? String(a) : `${a}–${b}`);
// Use the same minute for the itinerary, harbor forecast, spot weather and marine notices.
// Resolve the local calendar day first. An offshore run can start on the previous Pacific date.
function planStart(sun, first, speed, today, now) {
  if (today) return now;
  const nm = first && first.nm;
  const midnight = laInputMs(laDay(new Date(sun.rise)) + 'T00:00');
  const run = Number.isFinite(nm) && nm >= 0 && Number.isFinite(speed) && speed > 0
    ? Math.floor((sun.dawn - nm / speed * 36e5) / 60000) * 60000 : midnight;
  // Inside a bay the channel distance is unknown. Cover at least the whole morning.
  return Math.max(now, first && first.inBay ? Math.min(run, midnight) : run);
}
function planWeather(f, start, set, small, fromNow, legacySunset=false) {
  if (start >= set) return null;
  f = Object.fromEntries(['wind','wave','gust','per'].map(k=>[k,Safety.segments(f?.[k])]));
  const at = (sr,t) => {
    const vs=sr.filter(v=>t>=v[0]&&t<v[0]+v[1]).map(v=>v[2]);
    return vs.length?Math.max(...vs):null;
  };
  // Include the partial launch hour and changes between hourly samples. Count each gust hour only once.
  const times = new Set([start]);
  if(legacySunset && set%36e5===0)times.add(set);
  for (let t = Math.ceil(start / 36e5) * 36e5; t < set; t += 36e5) times.add(t);
  for (const series of [f.wind, f.wave, f.gust, f.per]) for (const [begin, duration] of series || []) {
    for (const t of [begin, begin + duration]) if (t > start && t < set) times.add(t);
  }
  const hrs = [];
  let periodConflict = false;
  function periodAt(t) {
    const periods = f.per.filter(([start,duration,value]) => value > 0 && start <= t && t < start + duration).map(r => r[2]);
    if (!periods.length) return null;
    if (new Set(periods).size > 1) periodConflict = true;
    return Math.min(...periods);
  }
  let missing = false;
  for (const t of [...times].sort((a, b) => a - b)) {
    const k = at(f.wind, t), w = at(f.wave, t), g = at(f.gust, t), pr = periodAt(t);
    if (k == null) missing = true;
    if (k == null && w == null && g == null) continue;
    hrs.push({ t, kn: k == null ? null : k / 1.852, ft: w == null ? null : w * 3.28084, g: g == null ? null : g / 1.852, per: pr });
  }
  if (!hrs.length) return null;
  const kn = hrs.map(h => h.kn).filter(v => v != null), ft = hrs.map(h => h.ft).filter(v => v != null), mx = kn.length ? Math.max(...kn) : null, mn = kn.length ? Math.min(...kn) : null, seas = ft.length ? Math.max(...ft) : null, r = Math.round;
  const hr = h => +laParts(new Date(h.t)).hour, am = hrs.filter(h => hr(h) < 11), pm = hrs.filter(h => hr(h) >= 12);
  // v0.18.4: gusts and steep seas count too. The Weather Service's small-craft level for these waters is 21 kn of sustained wind, seas over 10 ft, or
  // steep seas. Treating two hours of gusts at 21 kn as rough is this app's cautious choice, not the Service's wording. Limits are tested on the rounded numbers shown.
  const gusty = hrs.filter(h => h.g != null && h.g > h.kn + 2), gmx = gusty.length ? Math.max(...gusty.map(h => h.g)) : null, gustHrs = new Set(hrs.filter(h => h.g != null && r(h.g) >= 21).map(h => Math.floor(h.t / 36e5))).size;
  const big = hrs.filter(h => h.ft != null).sort((a, b) => b.ft - a.ft)[0], steepAt = hrs.find(h => h.ft != null && h.per != null && h.per < 7 && h.ft >= 4);   // the same steepness test as spotWx
  const amMax = am.length ? Math.max(...am.map(h => h.kn)) : mx, pmMax = pm.length ? Math.max(...pm.map(h => h.kn)) : mx, first = hrs.find(h => h.kn >= 12), amG = Math.max(-1, ...am.filter(h => h.g != null).map(h => h.g));
  const gust = gmx != null && r(gmx) >= r(mx) + 3 ? `, gusts to ${r(gmx)}` : '', sea = seas != null ? `, seas to ${r(seas)} ft${big.per != null ? ` at ${r(big.per)} s` : ''}` : '', windText = mx == null ? 'wind unavailable' : `wind to ${r(mx)} kn`;
  const sum = `${mx == null ? 'wind unavailable' : span(r(mn), r(mx)) + ' kn'}${gust}${sea}`;
  const out = o => ({ ...o, sum, seasKnown: seas != null, missing, periodConflict });
  const windRough = r(mx) >= 20 || gustHrs >= 2, seaRough = seas != null && r(seas) >= 8;
  if (steepAt && !windRough && !seaRough) return out({ cls: 'rough', why: `short, steep seas, ${r(steepAt.ft)} ft at ${r(steepAt.per)} s`, txt: `⚠️ Seas to ${r(steepAt.ft)} ft at ${r(steepAt.per)} s: short and steep. ${windText}${gust}.` });
  if (windRough || seaRough) return out({ cls: 'rough', why: `${windText}${gust}${sea}`, txt: `⚠️ Flagged: ${windText}${gust}${sea}. Flag levels: wind 20 kn, two hours of gusts to 21 kn, or seas 8 ft.` });
  if (small) {   // v0.20.0 (Kyle, Dec 9): the Small boat switch. Flagged at 15 kn of wind or 3 ft of sea, and (Kyle, Dec 10) gusts of 20 kn; when only the afternoon is over, a morning trip
    const gTop = Math.max(-1, ...hrs.filter(h => h.g != null).map(h => h.g)), gTxt = r(gTop) >= 20 ? `, gusts to ${r(gTop)}` : gust, lim = 'Small-boat limit: wind 15 kn, gusts 20 kn, seas 3 ft.';
    const seaNo = seas != null && r(seas) >= 3, windNo = r(mx) >= 15, gustNo = r(gTop) >= 20, bad = hrs.find(h => r(h.kn) >= 12 || (h.g != null && r(h.g) >= 20)), ovr = hrs.find(h => r(h.kn) >= 15 || (h.g != null && r(h.g) >= 20) || (h.ft != null && r(h.ft) >= 3));
    const gN = r(gTop) >= 20 ? r(gTop) : gust ? r(gmx) : null, hLim = smallLim([mx != null && [windNo, windText, '15 kn', r(mx) === 15], gN != null && [gustNo, `gusts to ${gN} kn`, '20 kn', gN === 20], seas != null && [seaNo, `seas to ${r(seas)} ft${big.per != null ? ` at ${r(big.per)} s` : ''}`, '3 ft', r(seas) === 3]]);   // the review, Dec 14: the harbor's flag names its limits too
    const limitWord = r(mx) > 15 || r(gTop) > 20 || (seas != null && r(seas) > 3) ? 'Over' : 'At';
    if (seaNo || ((windNo || gustNo) && (missing || !(amMax < 12 && r(amG) < 20 && bad)))) return out({ cls: 'rough', small: true, why: `${limitWord.toLowerCase()} your small-boat limit${ovr ? ` at ${fmtClock.format(new Date(ovr.t))}` : ''}: ${hLim}`, txt: `⚠️ ${limitWord} your small-boat limit${ovr ? ` at ${fmtClock.format(new Date(ovr.t))}` : ''}: ${hLim}. ${lim}` });
    if (windNo || gustNo) return out({ cls: 'early', txt: `⚠️ Small boat: under 12 kn until about ${fmtClock.format(new Date(bad.t))}, then up to ${r(mx)} kn${gTxt}${sea}. ${lim}` });
  }
  if (new Set(hrs.filter(h => h.kn != null).map(h => Math.floor(h.t / 36e5))).size < 3) return null;
  if (missing) return out({ cls: 'unk', txt: `⚠️ Wind coverage is incomplete. Available forecast: ${sum}. Check the missing hours before leaving.` });
  if (amMax < 12 && pmMax >= 15 && first && r(amG) < 18) return out({ cls: 'early', txt: `Under 12 kn until about ${fmtClock.format(new Date(first.t))}, then up to ${r(pmMax)} kn${gust}${sea}.` });
  const span0 = `${fromNow?'now':fmtStamp.format(start)} to ${fmtStamp.format(set)}`;
  if (r(mx) < 12 && (seas == null || r(seas) < 5) && (gmx == null || r(gmx) < 18)) return out({ cls: 'good', txt: `Forecast, ${span0}: wind ${span(r(mn), r(mx))} kn${gust}${sea}.` });
  return out({ cls: 'breezy', txt: `Forecast, ${span0}: wind ${span(r(mn), r(mx))} kn${gust}${sea}.` });
}
function spotWx(ll, from, to) {   // the wind map's forecast at a spot over the plan window: calmest and windiest knots, biggest seas
  if (!W) return null; let lo = Infinity, hi = -1, seas = null, at = null, steep = false;
  for (let i = 0; i < W.T.length; i++) { if (W.T[i] < from - 1.5 * 36e5 || W.T[i] > to + 1.5 * 36e5) continue; const p = wxPoint(ll, i); if (!p) continue;
    lo = Math.min(lo, p.kt); hi = Math.max(hi, p.kt); if (p.seas != null && (seas == null || p.seas > seas)) { seas = p.seas; at = p; }
    if (p.seas != null && p.per != null && p.per < 7 && p.seas >= 4) steep = true; }   // v0.18.4: at any hour of the day, not only at the biggest seas   // short-period seas this big are rough going whatever the wind
  return hi < 0 ? null : { lo, hi, seas, per: at && at.per, rough: Math.round(hi) >= 20 || (seas != null && Math.round(seas) >= 8) || steep };   // (fixes-data: the limits on the rounded numbers shown, as the harbor's line)
}
function planTides(ev, dawn, dusk, pref) {   // the daylight stretch of moving water: the middle of a run between turns moves the most
  const day = ev.filter(e => e[0] >= dawn - 36e5 && e[0] <= dusk + 36e5), runs = [];
  for (let i = 0; i < ev.length - 1; i++) {
    const a = ev[i], b = ev[i + 1], from = Math.max(a[0] + (b[0] - a[0]) * .2, dawn), to = Math.min(a[0] + (b[0] - a[0]) * .8, dusk);
    if (to - from >= 36e5) runs.push({ from, to, word: b[2] ? 'incoming' : 'outgoing', swing: Math.abs(b[1] - a[1]) });
  }
  return { day, best: runs.sort((x, y) => (pref ? (y.word === pref) - (x.word === pref) : 0) || y.swing - x.swing)[0] || null };
}
// ---------- v0.19.0: the Plan goes by what's being caught, then today's water (agreed with Kyle, Dec 9, 2026) ----------
// The landings near the harbor, their last three days, and the trip length that matches the range: half-day boats inside 15 nm,
// 3/4-day and full-day boats to 40 nm, overnight and longer beyond. Counts beat the season table; a closed fish never shows.
const BITE_CLS = { half: /^1\/2 Day/i, mid: /^(3\/4 Day|Full Day)/i, long: /^(Overnight|\d+(\.\d+)? Day|Multi)/i };
const BITE_BOATS = { half: 'Half-day boats', mid: '3/4-day and full-day boats', long: 'Overnight and longer boats' };
// Cut off the log and landing reports once, before any asynchronous part of this plan.
// The logbook and raw landing view keep every record. Only ranking uses this subset.
function validReportDay(d) {
  return typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) &&
    Number.isFinite(Date.parse(d)) && new Date(d).toISOString().slice(0, 10) === d;
}
// Shared source files can contain more precision than a logged catch.
// Avoid treating a fraction after an issue cutoff as the issue itself.
function knownBy(t, at, feed = false) {
  if (typeof t !== 'string' || !validReportDay(t.slice(0, 10))) return false;
  const m = /^T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.(\d+))?(Z|[+-](?:(?:0\d|1[0-3]):[0-5]\d|14:00))$/.exec(t.slice(10));
  if (!m || m[2] === '-00:00') return false;
  const fraction = m[1] || '';
  if (!feed && fraction.length > 3) return false;
  const ms = Date.parse(t.slice(0, 19) + '.' + fraction.slice(0, 3).padEnd(3, '0') + m[2]);
  return ms < at || (ms === at && !/[1-9]/.test(fraction.slice(3)));
}
function validCountRow(t) {
  const whole = n => Number.isSafeInteger(n) && n >= 0;
  return typeof t.b === 'string' && !!t.b.trim() && typeof t.t === 'string' &&
    whole(t.a) && t.a > 0 && Array.isArray(t.f) &&
    t.f.every(x => Array.isArray(x) && typeof x[0] === 'string' && !!x[0].trim() && whole(x[1]) && whole(x[2]));
}
function planEvidence(port, at = Date.now(), bayOnly = false) {
  const today = laDay(new Date(at));
  const log = catches.filter(e => e && !e.obs && hasPos(e) && knownBy(e.t, at));
  const evidence = { today, log, weekStart: at - 7 * 864e5, near: [], trips: [], skipped: false };
  if (bayOnly) return evidence;
  if (!LAND || !Array.isArray(LAND.trips)) return { ...evidence, missing: true };
  if (LAND.built != null && !knownBy(LAND.built, at, true)) return { ...evidence, invalidBuild: true };
  if (Number.isFinite(LAND.readAt) && LAND.readAt <= at) evidence.readAt = LAND.readAt;
  const here = L.latLng(port.lat, port.lon);
  evidence.near = LAND.ports.filter(p => nmBetween(here, L.latLng(p.lat, p.lon)) <= 12);
  const ids = new Set(evidence.near.map(p => p.id));
  // No stable trip ID is published. Preserve AM and PM and all trip qualifiers.
  // Do not infer which of two conflicting reports arrived first.
  const seen = new Map();
  const norm = s => String(s || '').trim().replace(/\s+/g, ' ').toLowerCase();
  for (const t of LAND.trips) {
    const pid = LAND.byId[t.l]?.port;
    if (!ids.has(pid) || /Twilight|Lobster|Whale/i.test(t.t)) continue;
    if (!validReportDay(t.d) || t.d > today) { evidence.skipped = true; continue; }
    const key = JSON.stringify([t.l, norm(t.b), t.d, norm(t.t)]);
    if (t.invalidForPlan || !validCountRow(t)) {
      seen.set(key, null);
      evidence.skipped = true;
      continue;
    }
    const counts = t.f.map(([n, k, r]) => [n, k, r]);
    const signature = JSON.stringify([t.a, counts.map(x => JSON.stringify(x)).sort()]);
    if (!seen.has(key)) seen.set(key, { signature, trip: { ...t, f: counts, pid } });
    else if (seen.get(key)?.signature !== signature) {
      seen.set(key, null);
      evidence.skipped = true;
    }
  }
  for (const record of seen.values()) if (record) evidence.trips.push(record.trip);
  return evidence;
}
const fleetClasses = range => range <= 15 ? ['half'] : range <= 40 ? ['mid', 'half'] : ['long', 'mid'];
const newestReport = trips => trips.reduce((d, t) => t.d > d ? t.d : d, '');
function fleetWindow(evidence, classes) {
  const eligible = evidence.trips.filter(t => classes.some(c => BITE_CLS[c].test(t.t)));
  if (!eligible.length) return { why: 'none' };
  const newest = newestReport(eligible);
  const ageD = Math.round((dayNoon(evidence.today) - dayNoon(newest)) / 864e5);
  if (ageD > 4) return { why: 'old', ageD };
  const since = dayAdd(newest, -2);
  return { trips: eligible.filter(t => t.d >= since) };
}
function reportDays(trips) {
  return [...new Set(trips.map(t => t.d))].sort();
}
function reportDates(days) {
  if (days.length === 1) return lab(days[0]);
  if (days.length === 2 && dayAdd(days[0], 1) !== days[1]) return days.map(lab).join(' and ');
  const a = lab(days[0]), z = lab(days[days.length - 1]);
  return a.split(' ')[0] === z.split(' ')[0] ? a + '–' + z.split(' ')[1] : a + '–' + z;
}
function biteFor(port, range, evidence = planEvidence(port)) {
  const want = fleetClasses(range), group = fleetWindow(evidence, want);
  if (group.why) return group;
  const oldest = dayAdd(evidence.today, -4);
  for (const cls of want) {
    const tr = group.trips.filter(t => BITE_CLS[cls].test(t.t));
    if (!tr.length || newestReport(tr) < oldest) continue;
    const anglers = tr.reduce((n, t) => n + t.a, 0);
    if (anglers < 10) continue;
    const by = new Map(); for (const t of tr) for (const [n, k, r] of t.f) { const o = by.get(n) || { n, kept: 0, rel: 0 }; o.kept += k; o.rel += r; by.set(n, o); }
    const list = [...by.values()].map(o => { const w = o.kept + o.rel * .5; return { ...o, w, per: w / anglers }; }).sort((a, b) => b.w - a.w);   // a released fish counts half (Kyle, Dec 9): it shows a bite, but fish that came home count for more
    const ports = [...new Set(tr.map(t => t.pid))].map(id => (evidence.near.find(p => p.id === id) || {}).n).filter(Boolean);
    return { cls, fell: cls !== want[0], ports, days: reportDays(tr), trips: tr.length, boats: new Set(tr.map(t => t.b)).size, anglers, list };
  }
  return { why: 'few' };
}
// The short-trip trigger adds kept and released fish. Explain the contribution of
// each trip length separately from the weighted, single-class comparison.
function biteReport(evidence, name, classes) {
  const { trips = [] } = fleetWindow(evidence, classes);
  const groups = new Map();
  for (const t of trips) {
    const label = /^1\/2 Day/i.test(t.t) ? 'Half-day' : /^3\/4 Day/i.test(t.t) ? 'Three-quarter-day' :
      /^Full Day/i.test(t.t) ? 'Full-day' : 'Overnight or longer';
    if (!groups.has(label)) groups.set(label, { label, trips: [], count: 0, anglers: 0 });
    const g = groups.get(label);
    g.trips.push(t);
    g.anglers += t.a;
    for (const [fish, kept, released] of t.f) if (fish === name) g.count += kept + released;
  }
  const parts = [...groups.values()].filter(g => g.count > 0).sort((a,b) => b.count - a.count || a.label.localeCompare(b.label));
  return { name, count: parts.reduce((n,g) => n + g.count, 0), parts };
}
function biteCount(port, name, classes, evidence = planEvidence(port)) {
  return biteReport(evidence, name, classes).count;
}
function reportedCatch(report) {
  const lines = report.parts.map(g => g.label + ' trips reported ' + g.count + ' ' + report.name.toLowerCase() +
    ' (' + reportDates(reportDays(g.trips)) + ', ' + nOf(g.anglers, 'angler') + ', ' +
    nOf(new Set(g.trips.map(t => t.b)).size, 'boat') + ')');
  const sum=report.parts.length>1 ? report.count + ' total (' + report.parts.map(g=>g.count).join(' + ') + '), ' : '';
  return 'landing counts including releases — ' + sum + lines.join(' + ');
}
function fleetStatus(e, bay) {
  if (bay) return 'Open-coast counts aren’t used for a bay plan.';
  if (e.missing) return 'Boat counts unavailable when this plan was made.';
  if (e.invalidBuild) return 'Boat report time could not be verified. Counts excluded.';
  const note = e.skipped ? 'Some reports conflicted or were invalid or future-dated. They were excluded.' : '';
  const read = e.trips.length && e.readAt ? 'Counts loaded ' + fmtStamp.format(e.readAt) + ' PT.' : '';
  return [note, read].filter(Boolean).join(' ');
}
// v0.20.0 (Kyle, Dec 9): the fish people run past 15 nm for. One of these headlines whenever the water suits it; skipjack never does.
const PRIZED = ['Yellowtail', 'Yellowfin tuna', 'Bluefin tuna', 'Albacore', 'Dorado', 'Wahoo'], MIX = new Set(['Yellowtail', 'Yellowfin tuna', 'Bluefin tuna', 'Albacore', 'Dorado', 'Skipjack', 'Bonito']);   // wahoo (v0.32.2) is prized, but not named "with" another fish
function biteTxt(b, pick) {   // "Half-day boats from Mission Bay and Point Loma, Dec 6–8: 150 anglers kept 89 calico bass and released 265. Also bonito 32, sheephead 28."
  const days = reportDates(b.days);
  const top = b.list.find(x => x.n === pick), who = nOf(b.anglers, 'angler');
  const lead = top && top.kept + top.rel ? `${who} ${top.kept ? `kept ${top.kept} ${pick.toLowerCase()}${top.rel ? ` and released ${top.rel}` : ''}` : `released ${top.rel} ${pick.toLowerCase()}`}` : `${who}, and no ${pick.toLowerCase()} in the counts`;
  const also = b.list.filter(x => x.n !== pick && x.kept + x.rel > 0).slice(0, 3).map(x => `${x.n.toLowerCase()} ${x.kept ? `${x.kept}${x.rel ? ` (${x.rel} released)` : ''}` : `${x.rel} released`}`).join(', ');
  return `${b.fell ? 'Using shorter trips because longer trips lack enough recent reports. ' : ''}${BITE_BOATS[b.cls]} from ${b.ports.join(' and ')}, ${days}: ${lead}.${also ? ` Also ${also}.` : ''}${b.boats === 1 ? ' All from one boat, so a thin read.' : ''}`;
}
const BITE_NONE = { few: () => 'No eligible trip group with ten or more anglers for a rate comparison.', bay: () => 'Boat counts come from the open coast, so a bay plan leaves them out.', old: (p, b) => `No recent counts: the newest matching report near ${p.n} is ${b.ageD} days old.`, noplace: () => 'No recent counts that fit: none of the fish the boats are catching has a place within range today.' };
// Backups: always a different place, never the same place with a different fish. The same fish where another spot suits it; otherwise halibut or yellowtail.
const LURE = { 'Calico bass': 'swimbaits on a leadhead and surface iron work without it.', 'Sand bass': 'swimbaits and grubs on a leadhead work without it.', 'Yellowtail': 'surface iron and yo-yo iron work without it.',
  'Yellowfin tuna': 'troll feathers and cedar plugs, and throw poppers on breaking fish.', 'Bluefin tuna': 'troll, and throw poppers or sinker jigs on breaking fish.', 'Albacore': 'troll feathers and cedar plugs.',
  'Dorado': 'troll feathers past the kelp paddies and throw small jigs.', 'Wahoo': 'fast-trolled lures and jigs work without it.', 'Halibut': 'drag swimbaits or plastics along the bottom.', 'White seabass': 'yo-yo iron and big swimbaits; the tackle shop has fresh-dead squid.',
  'Bonito': 'small jigs, feathers and spoons work without it.', 'Sculpin': 'cut squid from the tackle shop is the usual bait anyway.', 'Skipjack': 'they come on trolled feathers more than on bait.', 'Whitefish': 'cut squid from the tackle shop is the usual bait anyway.', 'Barracuda': 'chrome jigs and surface iron work without it.', 'Spotted bay bass': 'plastics are the usual way anyway.' };
function planBackups(ctx, all, main, ctxFor, evidence) {
  if (!main) return [];
  const apart = s => nmBetween(s.ll, main.ll) >= 1.5 && !inGroundfishArea(s.ll), suits = (F, s) => s.kg || s.brk || s.mine || !F.hab || F.hab.test(s.txt || '');   // a place that's merely in range isn't a backup: the bottom has to suit the fish
  const same = all.filter(s => apart(s) && suits(ctx.F, s)).map(s => ({ ...s, fish: ctx.name }));
  const otherFish = n => { const F = FISH[n]; if (n === ctx.name || !F || tripSeason(n, ctx.day, ctx.endDay)) return [];
    return planSpots(ctxFor(n, false)).filter(s => apart(s) && suits(F, s)).map(s => ({ ...s, fish: n })); };
  const ytOk = biteReport(evidence, 'Yellowtail', fleetClasses(ctx.range)).count > 0
    || evidence.log.some(e => e.species === 'Yellowtail' && Date.parse(e.t) > evidence.weekStart);
  const others = (ctx.name === 'Halibut' ? (ctx.bay ? ['Spotted bay bass', 'Calico bass', 'Sand bass'] : ['Calico bass', 'Sand bass', 'Sheephead']) : ctx.F.pel ? ['Yellowtail', 'Halibut'] : ['Halibut', 'Yellowtail']).filter(n => n !== 'Yellowtail' || ytOk).flatMap(otherFish);   // v0.20.1 (Kyle): on a halibut plan the other fish is bass or sheephead, not yellowtail
  const used = [], free = s => used.every(u => nmBetween(u.ll, s.ll) >= 1), take = s => { if (s) used.push(s); return s || null; };   // each backup is its own place, whatever the fish
  const off = s => ctx.rng && s.t != null ? (s.t < ctx.rng[0] ? ctx.rng[0] - s.t : s.t > ctx.rng[1] ? s.t - ctx.rng[1] : 0) : 0;
  const closer = l => l.filter(s => s.nm < main.nm - 1).sort((a, b) => a.nm - b.nm)[0], bay = s => planInBay(s), inBay = bay(main);
  // Offshore is a search style. Keep the sheltered fallback if the wind changes.
  const shelter = ctx.offshore ? planSpots({ ...ctxFor('Halibut'), offshore: false, coast: true, bay: true })
    .filter(s => apart(s) && suits(FISH.Halibut, s)).map(s => ({ ...s, fish: 'Halibut' }))[0] : null;
  const wind = inBay ? null : take(shelter || same.find(bay) || others.find(bay) || closer(same) || closer(others));   // v0.20.0: when the wind comes up, water inside the bay beats water that's merely nearer
  const bite = take(same.find(free) || others.find(free));
  const water = take(same.filter(free).sort((a, b) => off(a) - off(b))[0] || others.find(free));
  return [{ k: 'wind', s: wind, inBay }, { k: 'bite', s: bite }, { k: 'water', s: water }, { k: 'bait', s: null }];
}
// An advisory in force during the trip, for this harbor's own zones: which waters, and until when, in plain words.
let ZONES = null;   // v0.20.0: the Weather Service's own zone shapes (data/zones.json, from pipeline/zones.py), so "which waters" is read off the map, not guessed
async function loadZones() { if (ZONES) return; try { const z = await fetch('data/zones.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); if (z && z.zones) ZONES = z.zones; } catch (e) { /* planZone falls back, and counts what it can't tell */ } }
const zoneAt = ll => { if (!ZONES) return undefined; for (const k of Object.keys(ZONES)) if (inPoly(ZONES[k].rings, ll)) return k; return null; };   // null: in no zone (inside a bay, or south of the border); undefined: the shapes didn't load
function planZone(ll, z) {   // the forecast zone a place is in: a zone id; 'bay' inside a bay (no zone covers it); 'unknown' when it can't be told (the shapes didn't load, or it's past the coastal zones)
  if (bayAt(ll.lat, ll.lng)) return 'bay';
  const k = zoneAt(ll); if (k) return k;
  if (k === null && inMexico(ll) && z[1] === 'PZZ745') { const d = landDist(ll); if (d) return d.main > 10 ? z[1] : z[0]; }   // San Diego's zones split 10 nm out, and the same water runs on south of the border
  return 'unknown';
}
// v0.22.0 (review, Dec 10): every advisory in force from the start through sunset that touches the plan is printed, not just one: the harbor's two zones and any zone a spot is in.
// It covers the plan when a spot is in its water, or a spot can't be placed, or it covers the departure harbor’s own zone. Bay-only fishing never removes the harbor.
const warningKey=a=>JSON.stringify([a.id,a.event,a.rank,a.severity,a.onset,a.ends,a.zones,a.what]);
function planAdvisories(sun,spots,bayOnly,start,now=Date.now(),travel) {
  const plan={...(travel||Safety.windows(sun,start,sun.set,now)),now};
  const z=portZones(departurePort()), zs=spots.map(s=>s.inBay?'bay':planZone(s.ll,z));
  const direct=new Set(zs.filter(k=>k&&k!=='bay'&&k!=='unknown'));
  if (!bayOnly && z[0]) direct.add(z[0]);   // a gale or stronger covers the harbor in bay-only too: see strong, below
  // Gale or stronger in either of the harbor's own zones covers the trip. Which fishing style is on never changes that.
  // So it is matched on the harbor's two zones, the open-water places for this fish, and the whole day, which are the same with bay-only on or off.
  const strong=new Set([...direct,...z,...(plan.open||[]).map(ll=>planZone(ll,z)).filter(k=>k!=='bay'&&k!=='unknown')]);
  const strongPlan=plan.day?{...plan,...plan.day}:plan;
  const mine=new Set([...z,...direct]), legs=Array.isArray(plan.legs)?plan.legs:[];
  const routeMissing=!bayOnly&&(!plan.trip||!legs.length||legs[0]?.from!==plan.departure||legs.at(-1)?.to!==plan.back||
    legs.some((l,i)=>!l?.zone||!Object.hasOwn(MZ,l.zone)||!Number.isFinite(l.from)||!Number.isFinite(l.to)||l.to<=l.from||
      (i>0&&l.from!==legs[i-1]?.to)));
  const scope={zones:mine,direct,legs,routeMissing,unknown:!ZONES||zs.includes('unknown')||!z.length};
  const list=[],seen=new Set();
  for(const a of ALERTS) {
    const overdue=endUnverified(a,now);
    const covering=a.rank>=3?strong:direct;
    let match=Safety.relevance(a,{...scope,direct:covering,zones:a.rank>=3?new Set([...mine,...strong]):mine},a.rank>=3?strongPlan:plan,overdue);
    if(overdue && match)match='scheduled end passed without confirmation';
    if(!match)continue;
    const route=match==='route'?Safety.routeMatch(a,legs,plan):null;
    const hit=a.zones.filter(x=>mine.has(x)||(a.rank>=3&&strong.has(x))||legs.some(l=>l?.zone===x));
    const known=!!route||hit.some(k=>covering.has(k));
    if(!known&&match==='match'&&zs.includes('unknown'))match='zone coverage unknown';
    if(!overdue&&a.limitedArea)match='exact area not checked';
    else if((match==='match'||match==='route')&&Safety.possible(a))match='bulletin certainty unconfirmed';
    const possible=match!=='match'&&match!=='route';
    const where=(hit.length?hit:a.zones).map(x=>MZ[x]).filter(Boolean).join(', ')||'area unconfirmed';
    const key=warningKey(a);
    if(seen.has(key))continue;
    seen.add(key);
    // A zone on a fully timed route can be relevant even outside its one-hour margin.
    const otherTime=!route&&!routeMissing&&!possible&&!known ? otherLegTime(a,legs) : '';
    list.push({...a,covers:known&&!possible,where,when:warningTime(a),possible,otherTime,
      reason:possible?match:'',cached:overdue||warningOld(a,now),route,timing:overdue?'':route?routeTiming(route):known?Safety.tripTiming(a,plan):otherTime});
  }
  list.sort((a,b)=>b.covers-a.covers||b.rank-a.rank);
  list.beyond=spots.filter((sp,i)=>zs[i]==='unknown'&&!inMexico(sp.ll)).map(sp=>sp.n);
  list.unknown=scope.unknown;
  list.routeMissing=routeMissing;
  list.cancelled=alertNotices.filter(n=>n.zones.some(k=>mine.has(k)||legs.some(l=>l?.zone===k)));
  return list;
}
const endUnverified=(a,now)=>Number.isFinite(a.ends)&&a.ends<=now&&
  (a.cached||alertsFailed||!alertsTried||partialAlerts||alertDamage||!alertsAt||alertsAt<a.ends);
const showBulletin=(a,now)=>Safety.active(a,now)||endUnverified(a,now);
const warningOld=(a,now)=>endUnverified(a,now)||alertsFailed||Safety.staleFeed(alertsAt,now)||Safety.outdated(a,now);
const warningTime=a=>endUnverified(a,Date.now())?'Was due to end '+fmtStamp.format(a.ends)+' PT · End unconfirmed · Check NWS for updates':Number.isFinite(a.onset)
  ? fmtStamp.format(a.onset)+(Number.isFinite(a.ends)?' · Scheduled to end '+fmtStamp.format(a.ends)+' PT':' PT · End time unknown')
  : Number.isFinite(a.ends)?'Start time unknown · Scheduled to end '+fmtStamp.format(a.ends)+' PT':'Start time unknown · End time unknown';
function otherLegTime(a,legs) {
  const gaps=legs.filter(l=>a.zones.includes(l.zone)).map(l=>{
    const before=a.ends<=l.from, gap=before?l.from-a.ends:a.onset-l.to;
    return {before,gap,label:l.name||'route segment'};
  }).sort((x,y)=>x.gap-y.gap);
  if(!gaps.length||!(gaps[0].gap>=3600000))return '';
  const {before,gap,label}=gaps[0];
  return (before?'Ends ':'Starts ')+Math.floor(gap/60000)+' min '+(before?'before':'after')+' your '+label;
}
function routeTiming(route) {
  return route.hits.map(hit=>{
    if(!hit.margin)return 'During your trip · Zone and time match · '+hit.label+' · '+fmtClock.format(hit.from)+' to '+fmtClock.format(hit.to)+' PT';
    const amount=hit.gap===0?'':(hit.gap<60000?'<1':Math.floor(hit.gap/60000))+' min ';
    return 'Within your safety margin · '+(hit.before?'Ends ':'Starts ')+amount+
      (hit.gap===0?'at the '+(hit.before?'start':'end')+' of ':hit.before?'before ':'after ')+'your '+hit.label;
  }).join('. ');
}
function warningWaters(a, port) {
  const [inner,outer] = portZones(port);
  const inside = inner && a.zones.includes(inner), outside = outer && a.zones.includes(outer);
  if (inside && outside) return 'Inshore and offshore waters';
  if (inside || outside) return inside ? 'Inshore waters' : 'Offshore waters';
  return a.zones.map(z=>MZ[z]).filter(Boolean).join(', ') || 'Area unknown';
}
const severityText = a => 'NWS severity · ' + (['Extreme','Severe','Moderate','Minor','Unknown'].includes(a.severity) ? a.severity : 'Unavailable');
const advTxt=(a, port)=>[
  a.cached?'Last known · Not rechecked ·':'',a.possible?'May apply ·':'',a.event+' ·',a.rank>=3?warningWaters(a, port)+' ·':'',a.when+'.',severityText(a)+'.',
  alertsAt>0&&alertsAt<=Date.now()?'Last complete check '+fmtStamp.format(alertsAt)+' PT.':'Last complete check unknown.',
  a.timing?a.timing+'.':'',a.covers?'Zone match. Exact route not checked.':'',
  a.where+'.',a.possible||a.other?(a.reason==='time uncertain'?'':a.reason[0].toUpperCase()+a.reason.slice(1)+'.'):a.covers||a.otherTime?'':'Other waters in this forecast zone.', a.what||'',
  Number.isFinite(a.issued)?'Issued '+fmtStamp.format(a.issued)+' PT.':'',
  a.cached?'Check for updates.':a.possible?'Check before leaving.':''
].filter(Boolean).join(' ');
function warningGroups(advs) {
  return [['Matches',advs.filter(a=>a.covers)],['Possible warnings',advs.filter(a=>a.possible)],
    ['In this zone at another time',advs.filter(a=>a.otherTime)],
    ['Other area warnings',advs.filter(a=>!a.covers&&!a.possible&&!a.otherTime&&!a.other)],['Other warnings loaded',advs.filter(a=>a.other)]].filter(([,rows])=>rows.length);
}
const hrsOld = h => (h < 48 ? `${Math.round(h)} hours old` : `${Math.round(h / 24)} days old`);
function planVerdict(wx, first, advs, small) {   // v0.22.0 (review): one flag line (Kyle, Dec 12: plain flags, no verdict), from the worst of the harbor's forecast, the first spot's forecast and every advisory over the plan's water
  const r = Math.round, no = [], care = [], fw = first && first.wx, fwTxt = w => `wind to ${r(w.hi)} kn${w.seas != null ? `, seas to ${r(w.seas)} ft` : ''}`;
  for (const a of advs.filter(x => x.covers)) {
    const name=(a.cached?'Last known ':'')+a.event+' · '+a.when+(a.timing?' · '+a.timing:'');
    if (a.rank >= 3) no.push(`${name}`);
    else if (/Small Craft/i.test(a.event)) (small ? no : care).push(`${name}`);   // Kyle, Dec 10
    else if (/Watch/i.test(a.event)) care.push(`${name}: conditions are possible, so check the Weather Service for updates`);
    else care.push(`${name}`);
  }
  if (wx && wx.cls === 'rough') no.push(`off the harbor, ${wx.why || 'rough'}`);
  const fwOld = fw && fw.old ? ` (the wind map’s forecast, ${hrsOld(fw.ageH)})` : '';   // fixes-data: an old wind map still flags, and says its age
  if (fw && fw.rough) no.push(`at ${first.n}, ${fwTxt(fw)}${fwOld}`);
  else if (small && fw && (r(fw.hi) >= 15 || (fw.seas != null && r(fw.seas) >= 3))) no.push(`${spotLimitWord(fw).toLowerCase()} your small-boat limit at ${first.n}: ${smallLimTxt(fw)}${fwOld}`);
  else if (fw && fw.old) care.push(`at ${first.n}, the wind map’s forecast is ${hrsOld(fw.ageH)} and couldn’t be updated (it said ${fwTxt(fw)})`);   // never called calm
  if (no.length) return { cls: 'rough', nogo: true, txt: `⚠️ Flags: ${no.join('; ')}.${small ? ' Small-boat limit: wind 15 kn, gusts 20 kn, seas 3 ft.' : ''}` };
  if (care.length) return { cls: 'unk', txt: `⚠️ ${care.join('; ')}.${wx ? ` Off the harbor: ${wx.sum}.` : ''}` };
  if (!wx || !small || wx.missing || wx.old) return wx;
  const spotSeas = fw ? fw.seas != null || fw.bay : null;
  if (!wx.seasKnown && !spotSeas) return { ...wx, txt: `${wx.txt} Seas not checked (no sea forecast): only the wind was checked against the small-boat limit.` };
  return wx.cls === 'good' || wx.cls === 'breezy' ? { ...wx, txt: `${wx.txt} Inside the small-boat limit (15 kn, gusts to 20, 3 ft) off the harbor${fw ? ` and at ${first.n}` : ''}.` } : wx;
}
// Duet's Dec 14 review: a Small boat flag says which limit is over and which is inside, so 10 kn next to 4 ft of sea never reads as over the 15 kn limit
const spotLimitWord = w => Math.round(w.hi) > 15 || (w.seas != null && Math.round(w.seas) > 3) ? 'Over' : 'At';
const smallLim = parts => { const p = parts.filter(Boolean).sort((a, b) => b[0] - a[0]).map(([o, t, l, equal]) => `${t} (${equal ? 'at' : o ? 'over' : 'inside'} the ${l} limit)`);   // what's over comes first
  return p.length > 1 ? `${p.slice(0, -1).join(', ')} and ${p[p.length - 1]}` : p.join(''); };
const smallLimTxt = w => { const r = Math.round; return smallLim([[r(w.hi) >= 15, `wind to ${r(w.hi)} kn`, '15 kn', r(w.hi) === 15], w.seas != null && [r(w.seas) >= 3, `seas to ${r(w.seas)} ft`, '3 ft', r(w.seas) === 3]]); };
let planStamp = 0, planFix = null;   // planFix: tests pin the water (°F), its color (mg/m³) and the current, so a plan doesn't hang on the day's data
let moreDrifts = false;
let planRevision=0;
let planStatus = '';
function showPlanStatus(message) {
  planStatus = message;
  $('#planRevise').hidden = true;
  const now = Date.now(), zones = portZones(departurePort());
  const warnings = ALERTS.filter(a => showBulletin(a, now) &&
    (!zones.length || !a.zones.length || a.zones.some(z => zones.includes(z))))
    .sort((a,b) => b.rank - a.rank);
  const html = ['<p class="fine" role="status">' + esc(message) + '</p>'];
  const notice = $('#bubbleCaution');
  const warning = warnings.find(a => a.rank >= 3);
  notice.hidden = !warning;
  notice.textContent = warning ? (warningOld(warning, now) ? 'Last known · ' : '') + warning.event + ' · Check waters and timing below.' : '';
  if (warnings.length) {
    html.push('<p class="fine">Marine warnings · Trip times and route not checked</p>');
    for (const a of warnings) {
      const label = (warningOld(a, now) ? 'Last known · ' : '') +
        ((!zones.length || !a.zones.length || a.limitedArea || Safety.possible(a)) ? 'May apply · ' : '') + a.event;
      const area = a.zones.map(z => MZ[z] || z).join(', ') || 'Area unknown';
      html.push('<div class="al ' + (a.rank > 2 ? 'warn' : 'adv') + '"><strong>' +
        esc(label) + '</strong> ' + esc(warningTime(a)) + '<br>' + esc(severityText(a)) + '<br>' + esc(area) +
        (a.what ? '<br>' + esc(a.what) : '') + '</div>');
    }
  }
  if (!zones.length || !alertsTried || alertDamage || partialAlerts || alertsFailed || Safety.staleFeed(alertsAt, now))
    html.push('<p class="fine">Marine warnings not fully verified. Check the latest bulletins before leaving.</p>');
  $('#planOut').innerHTML = html.join('');
}
function invalidateTripPlan(message) {
  ++planRevision; // Ignore any unfinished calculation for the old settings.
  lastPlan = null;
  showPlanStatus(message);
}
async function makePlan(id) {
  const port = departurePort(); if (!port || !D) {
    invalidateTripPlan('Trip data unavailable. Make a new plan when the data loads.');
    toast('Today’s data isn’t loaded yet.');
    return;
  }
  const fishSel = $('#planFish').value, range = +$('#planRange').value || 15, bayOnly = !!S.planBay;
  const searchOffshore = $('#planOffshore').checked;
  // Best bet looks for island or mainland fishing unless the user requests open water.
  // A specific target still has to pass all its habitat, depth, closure and range checks.
  const coast = !searchOffshore && (fishSel === 'best' || fishSel === 'Halibut' || bayOnly);
  const evidence = planEvidence(port, Date.now(), bayOnly);
  S.planFish = fishSel; S.planRange = range; save();
  lastPlan = null;
  showPlanStatus('Working it out…');
  if (!ZONES) await loadZones(); if (!ROCK) await loadRock(); if (!GROUNDS) await loadGrounds(); try { await loadKelp(); await kelpWarm(); } catch (e) { /* no kelp map: no kelp beds */ }   // v0.20.0: zone shapes for advisories; the bay boxes for the same-bay rule
  if (!MPAS) await loadMpa();   // v0.18.4: the same loader as the map's; if it fails, the plan says its spots aren't checked
  if(id!==planRevision || port!==departurePort())return;
  const today = evidence.today;
  if (!planDay) planDay = dayAdd(today, 1);
  planDaysUI();
  if(id!==planRevision)return;
  const requestedDay=planDay;
  const day = dayNoon(planDay), ahead = Math.round((day - dayNoon(today)) / 864e5), isToday = ahead === 0;   // the day picked in "Plan for"
  const sn = sunTimes(day, port.lat, port.lon), sun = { dawn: +sn.dawn, rise: +sn.rise, set: +sn.set, dusk: +sn.dusk };
  // The day the trip ends, when it isn't the day it starts: a return time already past at the start, a departure after dark with no return time, or a slow run home past midnight.
  const typedBack = $('#backTime').value, homeRun = range / (S.speed || 20) * 36e5, afterDark = isToday && Date.now() >= sun.set;
  let tripEnd = typedBack ? laInputMs(planDay + 'T' + typedBack) : afterDark ? sun.rise + 864e5 + homeRun : sun.set + homeRun;
  if (typedBack && tripEnd <= (isToday ? Date.now() : sun.dawn - homeRun)) tripEnd += 864e5;
  let endDay = Number.isFinite(tripEnd) && laDay(new Date(tripEnd)) > planDay ? dayNoon(laDay(new Date(tripEnd))) : null;
  const lightFrom = isToday ? Math.max(sun.rise, Date.now()) : sun.rise;   // Keep candidate ranking independent of the selected run.
  planCurT = !isToday ? sun.rise + 2 * 36e5 : 0;   // currents for a later day: forecast for two hours after sunrise
  const f = await planForecast(port);
  if(id!==planRevision || port!==departurePort())return;
  const st = nearestTide(port.lat, port.lon); let ev = [];
  try { ev = await tideEvents(st.id, +day); } catch (e) { /* no tide table saved yet */ }
  if(id!==planRevision || port!==departurePort())return;
  const harbor = L.latLng(port.lat, port.lon), tNow = planFix && planFix.t != null ? (la, lo) => { const o = (planFix.tAt || []).find(z => nmBetween(L.latLng(z[0], z[1]), L.latLng(la, lo)) <= z[2]); return o ? o[3] : planFix.t; } : (NOWD && NOWD.temp) || temp, brk = (NOWD && NOWD.brk) || D.brk;
  // water color for the rules (mg/m³ or null): tests pin it (chl everywhere, chlAt by place, noChl for none); the color-break lines are the pipeline's (data/app.json chl.cbrk)
  const chlAt = (la, lo) => { if (planFix) { if (planFix.noChl) return null; const z = (planFix.chlAt || []).find(q => nmBetween(L.latLng(q[0], q[1]), L.latLng(la, lo)) <= q[2]); if (z) return z[3]; if (planFix.chl != null) return planFix.chl; }
    const v = chlNow ? chlNow(la, lo) : null; return v == null ? null : 10 ** v; };
  const cbrk = planFix && planFix.cbrk ? planFix.cbrk : (D.chl && Array.isArray(D.chl.cbrk) ? D.chl.cbrk : []);
  const bite = bayOnly ? { why: 'bay' } : biteFor(port, range, evidence); let biteWhy = bite.why || '';
  const cntOf = n => { const x = bite.why ? null : bite.list.find(y => y.n === n); return x ? x.kept + x.rel : 0; };   // how many of a fish the boats' counts show (kept and released)
  // rng: the water the fish is scored against. A warm fish (FISH.warm) has a lower bound only: nothing is marked down for warm water
  const rankingWx = c => { const fx = planFix && planFix.wx ? (planFix.wx[c.n] || planFix.wx['*'] || null) : undefined; return fx !== undefined ? fx : spotWx(L.latLng(c.lat, c.lon), lightFrom, sun.set); };   // the forecast at a place (tests pin it by name)
  const ctxFor = name => { const F = FISH[name], log = evidence.log.filter(e => e.species === name), pat = log.length >= 3 ? patterns(log) : null, r0 = F.t ? (pat && pat.sst ? [pat.sst[0] - .5, pat.sst[2] + .5] : F.t) : null;
    return { F, name, log, pat, offshore: searchOffshore, coast, cnt: cntOf(name), port: port.n, bay: bayOnly, mine: !!(pat && pat.sst), rng: r0 ? (F.warm ? [r0[0], Infinity] : r0) : null, harbor, range, temp: tNow, tmap: (NOWD && NOWD.temp) || temp, brk, chl: chlAt, cbrk, day, endDay, wxAt: rankingWx }; };
  const top = c => planSpots(c).find(q => !q.bk) || null;   // a fish's best place; a backup (an artificial reef or a bare break, for yellowtail) is never it
  let pick = fishSel, alts = [], withFish = '';   // the boats fish the open coast: their counts say nothing about the bay
  const caught = n => !bite.why && bite.list.some(x => x.n === n && x.kept + x.rel > 0), shut = n => !!tripSeason(n, day, endDay);
  // v0.20.0 (Kyle, Dec 9): the headline is a prized fish whenever the water suits it; what the boats catch most shows beside it as "also there".
  // For a coastal trip within 15 nm: yellowtail only when everything lines up, white seabass when the boats are catching them, halibut otherwise. Offshore: yellowtail, tuna or dorado
  // when the boats are catching them (5 or more) and the water suits, otherwise what the boats are catching. No month decides any of it (Kyle, Dec 12).
  const colorAt = ll => planFix && planFix.chl != null ? planFix.chl : (v => v == null ? null : 10 ** v)(chlNow ? chlNow(ll.lat, ll.lng) : null);
  const curHere = ll => planFix && planFix.cur ? curDesc(planFix.cur, ll.lat, ll.lng) : C ? curDesc(planCurT ? fcAt(ll.lat, ll.lng, planCurT) : curAt(ll.lat, ll.lng, 'now')) : null;
  const first = (n, need, ocean) => { if (shut(n)) return null; const c = ctxFor(n), sp = planSpots(c).find(q => !q.bk && (!need || planGround(c.F, q)) && (!ocean || !planInBay(q))); return sp ? { n, c, sp, off: c.rng && sp.t != null ? (sp.t < c.rng[0] ? c.rng[0] - sp.t : sp.t > c.rng[1] ? sp.t - c.rng[1] : 0) : 0 } : null; };
  const and = a => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`;
  let lead = null, hasMark = false;
  if (fishSel === 'best' && !searchOffshore && (range <= 15 || bayOnly)) {
    const yt = first('Yellowtail', true), ytReport = biteReport(evidence, 'Yellowtail', ['half', 'mid']), boats = ytReport.count, wk = evidence.weekStart;
    const own = evidence.log.filter(e => e.species === 'Yellowtail' && Date.parse(e.t) > wk && nmBetween(harbor, L.latLng(e.lat, e.lon)) <= range).length;
    const cd = yt ? curHere(yt.sp.ll) : null, mg = yt ? colorAt(yt.sp.ll) : null, r1 = v => +v.toFixed(1);
    const miss = !yt ? [] : [boats >= 5 || own ? '' : 'recent catches', !cd ? 'a current reading there (none today)' : cd.word !== 'Slack' ? '' : 'a moving current', yt.off === 0 ? '' : `water in its range (${r1(yt.c.rng[0])}°F or warmer)`, mg == null ? 'a water-color reading (none today)' : mg < .25 ? '' : 'blue-green water or better'].filter(Boolean);
    const ws = first('White seabass', true), wsReport = biteReport(evidence, 'White seabass', ['half', 'mid']), wsBoats = wsReport.count, hb = first('Halibut', true, !bayOnly);   // each needs its own kind of ground; v0.22.0: an ocean plan needs ocean ground, a bay place can't carry it: a halibut plan built on reefs isn't one
    const wsOwn = evidence.log.filter(e => e.species === 'White seabass' && Date.parse(e.t) > wk && nmBetween(harbor, L.latLng(e.lat, e.lon)) <= range).length, wsOn = wsBoats >= 5 || wsOwn > 0;   // what the month used to stand for: are they being caught
    const squid = BAIT && (BAIT.barges || []).find(b => b.lat != null && b.lon != null && nmBetween(harbor, L.latLng(b.lat, b.lon)) <= 15 && (b.bait || []).some(x => /squid/i.test(x)) && (!b.asofIso || Math.abs(+day - Date.parse(b.asofIso)) < 3 * 864e5));
    if (yt && !miss.length) lead = { kind: 'yellowtail', n: 'Yellowtail', shareWhy: spots => {
      const where = planReasonPlace(yt.sp, spots);
      const report = boats >= 5 ? `${reportedCatch(ytReport)}, and ` : '';
      if (yt.sp.mine) return `Why yellowtail: ${report}the water at ${where} suits them.`;
      return `Why yellowtail: ${report}at ${where} the current is moving, the water is ${yt.sp.t.toFixed(1)}°F and it’s ${mg < .12 ? 'clear blue' : 'blue-green'}.`;
    }, why: `Why yellowtail: ${boats >= 5 ? reportedCatch(ytReport) : `you logged ${own} this week`}, and at ${yt.sp.n} the current is moving, the water is ${yt.sp.t.toFixed(1)}°F and it’s ${mg < .12 ? 'clear blue' : 'blue-green'}.` };
    else if (ws && wsOn && ws.off <= 3) lead = { kind: 'wsb', n: 'White seabass', shareWhy: spots => {
      const where = planReasonPlace(ws.sp, spots);
      const report = wsBoats >= 5 ? `${reportedCatch(wsReport)}. The` : 'the';
      if (ws.sp.mine) return `Why white seabass: ${report} water at ${where} suits them.`;
      return `Why white seabass: ${report} water at ${where} is ${ws.sp.t.toFixed(1)}°F${squid ? `, and there’s squid at ${squid.name}: a good sign` : ''}.`;
    }, why: `Why white seabass: ${wsBoats >= 5 ? reportedCatch(wsReport) : `you logged ${wsOwn} this week`}. The water at ${ws.sp.n} is ${ws.sp.t.toFixed(1)}°F${squid ? `, and there’s squid at the ${squid.name}: a good sign` : ''}.` };   // counts say what's biting out of this port, never where (Kyle, Dec 12)
    else if (hb && bayOnly) lead = { kind: 'halibut', n: 'Halibut', shareWhy: () => hasMark ? '' : lead.why, why: 'Why halibut: in the bay it’s the fish to target. Spotted bay bass live there too, if the halibut won’t bite.' };
    else if (hb) lead = { kind: 'halibut', n: 'Halibut', shareWhy: () => hasMark || yt?.sp.mine || ws?.sp.mine ? 'Why halibut: on the coast it leads unless yellowtail or white seabass look really good.' : lead.why, why: `Why halibut: on the coast it leads unless yellowtail or white seabass look really good. ${yt ? `Yellowtail is missing ${and(miss)}` : 'Yellowtail has no place in range'}${!ws ? '; the app has no white seabass spots in range' : !wsOn ? '; there’s too little recent evidence for white seabass' : '; the water is more than 3° off what white seabass like'}.` };
  } else if (fishSel === 'best' && searchOffshore) {
    const cands = PRIZED.map(n => { const x = first(n); if (!x) return null; const any = bite.why ? null : bite.list.find(y => y.n === n), cn = any && any.kept + any.rel >= 5 ? any : null;   // one or two fish in three days isn't a bite
      return cn && x.off <= 3 ? { ...x, per: cn.per } : null; }).filter(Boolean).sort((a, b) => b.per - a.per || b.sp.sc - a.sp.sc);   // Kyle, Dec 12: no "in season"; without 5 in the counts, what the boats are catching leads
    if (cands.length) lead = { kind: 'prized', n: cands[0].n, why: `Why ${cands[0].n.toLowerCase()}: of the fish people run this far for, it’s the one the boats are catching most, and the water suits it.` };
  }
  // Kyle, Dec 14, 7:39 AM: "Pelagics only when targeting pelagics": when the fish is a pelagic (his Pelagic group, white seabass in it), the blend counts pelagics only
  const counted = (pel, from = bite, ctxOf = ctxFor) => from.why ? [] : from.list.filter(x => FISH[x.n] && x.n !== 'Skipjack' && (!pel || PLAN_COUNT_FISH.has(x.n)) && x.kept + x.rel >= 5 && !shut(x.n)).map(x => { const c = ctxOf(x.n), sp = top(c); if (!sp) return null;
    const off = c.rng && sp.t != null ? (sp.t < c.rng[0] ? c.rng[0] - sp.t : sp.t > c.rng[1] ? sp.t - c.rng[1] : 0) : 0;
    return { n: x.n, sc: x.per * (.6 + .4 * Math.max(0, 1 - off / 4)) * (1 + Math.min(.1, c.log.length * .01)) }; }).filter(Boolean).sort((a, b) => b.sc - a.sc);
  if (lead) { pick = lead.n; alts = counted(PLAN_COUNT_FISH.has(pick)).filter(x => x.n !== pick).slice(0, 2).map(x => x.n); }
  else if (fishSel === 'best' && !bite.why) {   // v0.19.0: no prized fish suits, so what the boats are catching decides, weighed by how well today's water suits each fish at its best place in range
    const cand = counted();
    if (cand.length) { pick = cand[0].n; alts = (PLAN_COUNT_FISH.has(pick) ? counted(true) : cand).filter(x => x.n !== pick).slice(0, 2).map(x => x.n); } else biteWhy = 'noplace';
  }
  if (fishSel === 'best' && !bite.why && MIX.has(pick)) {   // named together only when they school together: yellowfin with skipjack, never calico with whitefish or bluefin with barracuda
    const top = bite.list.find(x => x.n === pick), nx = top && top.kept + top.rel >= 5 && bite.list.find(x => x.n !== pick && MIX.has(x.n) && x.kept > 0 && !shut(x.n) && x.w >= .5 * top.w); if (nx) withFish = nx.n;
  }
  if (fishSel === 'best' && pick === 'best') {   // no counts to go by: every fish the law has open, scored at its best spot within range on today's water; fish they log often get a small nudge
    const scored = Object.keys(FISH).filter(n => !shut(n) && (!FISH[n].rare || evidence.log.some(e => e.species === n)))
      .map(n => { const c = ctxFor(n), sp = top(c); return sp ? { n, sc: sp.sc + Math.min(.6, c.log.length * .05) } : null; }).filter(Boolean).sort((a, b) => b.sc - a.sc);
    if (!scored.length && searchOffshore) {
      invalidateTripPlan('No matching offshore search areas within ' + range + ' nm. Try inshore or review your range.');
      planStamp++; return;
    }
    if (!scored.length && bayOnly) { invalidateTripPlan(`The app has no bay spots for ${port.n} yet. Switch off “Stay in the bay”, or save your own spots inside the bay (tap the map, then Mark it): the plan uses them.`); planStamp++; return; }
    if (!scored.length) { invalidateTripPlan(`No spots for any fish within ${range} nm. Try a longer run, or save your own spots (tap the map, then Mark it): the plan uses them.`); planStamp++; return; }
    pick = scored[0].n; alts = scored.slice(1, 3).map(x => x.n);
  }
  const longRun = sp => !!sp.brk || (d => !!d && (d.main >= 8 || d.any + 2 <= d.main))(landDist(sp.ll));   // v0.22.0 (review): a bank, an island or a break, not a beach reef 37 nm up the coast
  const inLead = !!lead && ['yellowtail', 'wsb', 'halibut'].includes(lead.kind), ctx = ctxFor(pick);
  const chooseStops = (ctx, inLead, coast, bayOnly) => {   // the places a plan names; also asked for the open-water plan when bay-only is on, to match a gale on the same waters
  const pick = ctx.name, all = planSpots(ctx).filter(q => !inLead || planGround(ctx.F, q)).filter((q, i, arr) => q.kg ? true : ctx.F.pel ? q.nm <= 25 || longRun(q) : q.nm <= 25 || !arr.some(z => z.nm <= 25)), spots = pick === 'Halibut' ? driftOptions(all, moreDrifts || S.planTrip === 'long' ? 5 : S.planTrip === 'full' || range > 15 ? 4 : 3) : all.slice(0, 3);   // v0.22.0: past 25 nm, open-water fish go to offshore ground only; bottom fish stay within 25 nm when there's ground that close   // an inshore headline shows only its own kind of ground
  if (inLead && pick !== 'Halibut' && !bayOnly && spots[0] && planInBay(spots[0])) { const oc = all.find(q => !planInBay(q)); if (oc) { const rest = spots.filter(q => q !== oc); spots.length = 0; spots.push(oc, ...rest.slice(0, 2)); } }   // the first spot of an ocean plan is in the ocean
  if (spots[0] && spots[0].bk) spots.length = 0;   // Kyle, Dec 12: a backup never leads. With nothing but backups in range the plan names no first place, and says so
  const far = !coast && range >= 25 && ctx.F.pel && spots.length ? all.find(sp => !sp.bk && !sp.brk && sp.nm > range * .5 && longRun(sp)) : null;   // a longer run was asked for: one of the three uses it, for open-water fish only
  if (far && !spots.includes(far)) {
    // When offering a longer run for a pelagic trip, keep the first choice.
    // Preserve the other offshore structure over a nearshore alternative
    // if both are in the same tier. Never promote a backup or a break here.
    if (spots.length === 3 && spots[1].tier === spots[2].tier &&
        !spots[2].bk && !spots[2].brk && !longRun(spots[1]) && longRun(spots[2])) {
      spots[1] = spots[2];
    }
    spots[Math.min(spots.length, 2)] = far;
  }
  if (searchOffshore && fishSel === 'best' && caught(pick) && bite.cls === 'long') {   // v0.19.0: the pick came from overnight boats, and they don't fish 5 nm from the harbor: the first spot is a long run when there is one
    const nb = sp => !CFG.planBreaks || !sp.brk;   // v0.32.2: a break leads only when nothing else is in range
    const lr = !spots.length ? null : spots.find(sp => !sp.bk && nb(sp) && sp.nm >= 25 && longRun(sp)) || all.find(sp => !sp.bk && nb(sp) && sp.nm >= 25 && longRun(sp)) || all.find(sp => !sp.bk && nb(sp) && longRun(sp)) || all.find(sp => !sp.bk && longRun(sp));   // no long run on offshore ground in range: the nearest offshore ground, never a beach reef
    if (lr && spots[0] !== lr) { const rest = spots.filter(sp => sp !== lr); spots.length = 0; spots.push(lr, ...rest.slice(0, 2)); }
  }
  if (pick === 'Halibut' && !bayOnly) {
    const ocean = spots.findIndex(q => !planInBay(q));
    if (ocean > 0) spots.unshift(...spots.splice(ocean, 1));
  }
  return { all, spots };
  };
  const { all, spots } = chooseStops(ctx, inLead, coast, bayOnly);
  let firstStop = spots[0];
  hasMark = spots.some(s => s.mine);   // kept even if the season rule below clears the stops: the start was still worked out from them
  if (firstStop) firstStop.inBay = planInBay(firstStop);
  const now = Date.now(), speed = S.speed || 20;
  const from = planStart(sun, firstStop, speed, isToday, now);
  // The list is a set of alternatives, not a timed boat track. Allow a return from
  // the farthest suggested stop at sunset. Bay channel times are unknown.
  const radius = Math.max(0,...spots.map(sp=>sp.nm));
  const estimatedBack = !bayOnly && radius>0 && Number.isFinite(radius) && speed>0 ?
    sun.set + Math.ceil(radius / speed * 60) * 60000 : null;
  const entry=$('#backTime').value;
  let back=estimatedBack, nextDay=false;
  if(entry) {
    back=laInputMs(planDay+'T'+entry);
    // Anchor to the selected Pacific date, even if departure falls on the previous date.
    nextDay=back<=from;
    const date=nextDay ? dayAdd(planDay,1) : planDay;
    back=laInputMs(date+'T'+entry);
    if(!Number.isFinite(back)||toLocalInput(back)!==date+'T'+entry)back=null;
  }
  if (hasMark && entry && !isToday && !endDay && laInputMs(planDay+'T'+entry)<=sun.dawn) ctx.endDay = endDay = dayNoon(dayAdd(planDay,1));   // else the season line in a shared plan would hint at the run to a saved spot
  if (nextDay && back && !endDay) { endDay = dayNoon(laDay(new Date(back))); ctx.endDay = endDay; }   // the exact start can put a dawn return on the next day
  const season = tripSeason(pick, day, endDay);
  if (season && spots.length) { all.length = 0; spots.length = 0; firstStop = null; }
  const travel=Safety.windows(sun,from,back,now);
  travel.estimated=!entry;
  travel.nextDay=nextDay;
  if(entry&&!travel.trip)travel.issues.push('Check your return time. Use a valid Pacific time after departure.');
  travel.legs=[];
  // What a gale is matched on: from the evening before to the run home from the longest run picked, and the open-water places these fish would use.
  travel.day={trip:!entry||travel.trip,ranges:[[Math.max(now,Math.min(from,laInputMs(planDay+'T00:00'))-36e5),Math.max(sun.set+range/speed*36e5,back||0,from+2*range/speed*36e5,!entry&&from>=sun.set?sun.rise+864e5+range/speed*36e5:0)+36e5]]};   // leaving after sunset with no return time: through the night and the run home after sunrise
  // A longer best bet is picked from the counts. Bay-only doesn't read those, so work out here which fish the open-water plan would pick.
  const openPick=()=>{
    if(!bayOnly)return pick;
    const cf=n=>({...ctxFor(n),bay:false,coast:true}), c=counted(false,biteFor(port,range,planEvidence(port,Date.now(),false)),cf);
    if(c.length)return c[0].n;
    return Object.keys(FISH).filter(n=>!shut(n)&&!FISH[n].rare).map(n=>({n,sc:top(cf(n))?.sc??-1})).sort((a,b)=>b.sc-a.sc)[0].n;
  };
  const longBest=fishSel==='best'&&!searchOffshore&&range>15;
  travel.open=(longBest?[openPick()]:[...new Set(fishSel==='best'&&!searchOffshore?['Halibut','Yellowtail','White seabass',pick]:[pick])]).flatMap(n=>{
    const open=!searchOffshore&&(fishSel==='best'||n==='Halibut');
    return chooseStops({...ctxFor(n),bay:false,coast:open},fishSel==='best'&&!searchOffshore&&!longBest,open,false).spots.map(s=>s.ll);
  });
  const inBayF=q=>bayOnly && q?{...q,wave:null,per:null}:q;
  const coverage=Safety.gaps(f|| (W && wxAsForecast(harborPoint(3, port))),travel.ranges,bayOnly);
  const priority={rough:5,early:4,unk:3,breezy:2,good:1};
  // Keep the original checks (including sunset) even if the extra hours have gaps.
  let conflictingPeriods = false;
  const evaluate=q=>{
    if(!q)return null;
    const checks=[...travel.ranges,[from,sun.set,true]].map(([a,b,legacy])=>planWeather(inBayF(q),a,b,!!S.planSmall,a===now,legacy)).filter(Boolean);
    if(checks.some(c => c.periodConflict)) conflictingPeriods = true;
    return checks.sort((a,b)=>priority[b.cls]-priority[a.cls])[0]||null;
  };
  let wx=evaluate(f),fAt=f?.made||f?.at;
  if((!wx||wx.missing||coverage.length)&&W){
    const other=evaluate(wxAsForecast(harborPoint(3, port)));
    if(other&&(!wx||(wx.cls!=='rough'&&other.cls==='rough'))){wx=other;fAt=Date.parse(W.built);}
  }
  // v0.18.4: a forecast saved days ago used to drive this line with no age shown (a calm day from one the Weather Service had since changed).
  // Past 6 hours it says how old it is and is never marked as calm.
  const fAgeH = wx && fAt ? (Date.now() - fAt) / 36e5 : 0;
  if (wx && fAgeH > 6) wx = { ...wx, old: true, cls: wx.cls === 'rough' ? 'rough' : 'unk', txt: `⚠️ This forecast was saved ${fAgeH < 48 ? `${Math.round(fAgeH)} hours` : `${Math.round(fAgeH / 24)} days`} ago and couldn’t be updated. It said: ${wx.txt.replace(/^[^\w\s]+\s/, '')}` };
  const fcEnd = planFcEnd(), wxWhy = wx ? '' : isToday && sun.set - Date.now() < 3 * 36e5 ? 'late' : fcEnd && from + 3 * 36e5 > fcEnd ? 'beyond' : 'none';
  planDaysUI();   // the forecast may have just arrived: the day buttons reach as far as it does
  if(id!==planRevision || requestedDay!==planDay || port!==departurePort())return;
  if (S.mode === 'wind') wxAt(from); else planWx = from;   // the wind map goes to that morning (now, or the next time it's opened)
  const wAgeH = W && Date.parse(W.built) ? (Date.now() - Date.parse(W.built)) / 36e5 : null;   // how old the wind map (every spot's forecast) is
  for (const sp of spots) { const fx = planFix && planFix.wx ? (planFix.wx[sp.n] || planFix.wx['*'] || null) : undefined;   // tests pin the forecast at named spots
    sp.wx = fx !== undefined ? (fx ? { ...fx, rough: Math.round(fx.hi) >= 20 || (fx.seas != null && Math.round(fx.seas) >= 8) } : null) : travel.ranges.map(([a,b])=>spotWx(sp.ll,a,b)).filter(Boolean)
      .sort((a,b)=>b.rough-a.rough||b.hi-a.hi)[0]||null;   // each spot gets its own forecast
    sp.inBay = planInBay(sp); sp.overLand = sp.inBay;   // v0.22.0 (review): the run to a bay place follows the channel, not the straight line
    if (sp.wx && sp.inBay) sp.wx = { ...sp.wx, seas: null, per: null, bay: true, rough: Math.round(sp.wx.hi) >= 20 };   // v0.20.0: the wind map's seas are the open ocean's
    if (sp.wx && wAgeH != null && wAgeH > 6) sp.wx = { ...sp.wx, old: true, ageH: wAgeH }; }   // fixes-data: the wind map past the harbor line's 6 hours: said, and a calm spot isn't called calm (planVerdict)
  const backups = planBackups(ctx, all, spots[0], ctxFor, evidence), advs = planAdvisories(sun, spots, bayOnly, from, now, travel);
  const miss = !CFG.planRules || !spots.length ? [] : [...(ctx.F.pel && spots.every(q => chlAt(q.lat, q.lon) == null) ? ['No water-color reading today (clouds or no satellite look); ranked on temperature only.'] : []),
    ...(spots.every(q => !q.cd) ? ['No current reading here today; ranked without it.'] : [])];   // a rule that couldn't be checked is said, never guessed
  const harborWx = wx;
  wx = planVerdict(wx, spots[0], advs, !!S.planSmall);   // v0.22.0: one flag line
  const gea = spots.some(s => inGroundfishArea(s.ll)), skipped = season ? [] : skippedPlaces(ctx);
  const baitLine = CFG.planBait ? planBaitLine(port, harbor, spots[0], ctx.name, ahead, day) : null;
  const signal = firstStop?.current;
  const currentNote = firstStop ? `First spot · ${signal?.fc ? forecastLabel(signal) : signal ? observationLabel(signal) : 'No current used here.'}` : '';
  // Leave time for the run home. A tide window is not a route or a guarantee of arrival.
  const fishUntil = entry && travel.trip ? Math.min(sun.dusk, back - radius / speed * 36e5) : sun.dusk;
  renderPlan({ hasMark, entry, gea, season, skipped, searchOffshore, travel, conflictingPeriods, coverage, miss, baitLine, all, port, harborWx, currentNote, speed, radarState: radarSignature(), day, dayStr: planDay, ahead, isToday, wxWhy, fcEnd, from, sun, wx, advs, backups, withFish, lead, small: !!S.planSmall, bayOnly, fleetNote: fleetStatus(evidence, bayOnly), bite: bite.why ? null : bite, biteWhy: fishSel === 'best' ? biteWhy : '', biteNo: bite, st, mo: moon(day), pick, alts, ctx, spots, noMpa: !MPAS, best: fishSel === 'best', tides: planTides(ev, Math.max(sun.dawn, from), fishUntil, ctx.pat && ctx.pat.tide.length ? ctx.pat.tide[0][0] : null) });
}
// v0.32.2 (Kyle, Dec 12: "Bait stop line only to fish for mackerel or live squid if it's around"; CFG.planBait): one line, two cases, else none.
// Live squid: only when this harbor's own barge lists it in Everingham Bros.' report (the day's or the next day's plan, a report under 3 days old).
// Mackerel: a charted wreck or artificial reef from the app's public data, within 1 nm of the straight run from the harbor to the first place, outside every
// reserve, for a fish mackerel are a bait for. Mackerel often hold on such structure; the line never says they're there.
const MACK_FOR = new Set(['Yellowtail', 'White seabass', 'Bluefin tuna', 'Yellowfin tuna', 'Albacore', 'Dorado', 'Wahoo', 'Swordfish']);
const MACK_FT = 200;   // a bait stop is shallow structure: none deeper than this (the chart's depth, else the depth map's). Dec 13 review: the pinned day named a wreck in 716 ft
function planBaitLine(port, harbor, first, fish, ahead, day) {
  const bb = ahead <= 1 ? baitFor(port) : null, fresh = bb && bb.asofIso && Math.abs(+day - Date.parse(bb.asofIso)) < 3 * 864e5;   // Dec 13 review: a report with no date can't say squid is around now
  const sq = fresh ? (bb.bait || []).find(x => /squid/i.test(x)) : null;
  if (sq) return { k: 'squid', txt: `🦑 Bait stop: the ${bb.name} lists ${baitTxt({ bait: [sq] })}, as of ${baitWhen(bb)} (${(BAIT && BAIT.source) || 'the bait report'}).` };
  if (!first || !MACK_FOR.has(fish) || planInBay(first) || first.nm < 2) return null;
  const k = Math.cos(harbor.lat * Math.PI / 180), ax = harbor.lng * k, ay = harbor.lat, bx = first.ll.lng * k - ax, by = first.ll.lat - ay, l2 = bx * bx + by * by;
  const pub = visibleSpots().filter(sp => !sp.private && (/artificial reef/i.test(sp.n) || /reef coordinates/i.test(sp.src || ''))).map(sp => ({ n: sp.n, lat: sp.lat, lon: sp.lon, art: true }));
  let best = null;
  for (const c of pub.concat(planCharted(pub))) {
    const px = c.lon * k - ax, py = c.lat - ay, f = l2 ? (px * bx + py * by) / l2 : 0; if (f < 0 || f > 1) continue;   // along the run, not behind the harbor or past the first place
    const off = Math.hypot(px - f * bx, py - f * by) * 60, ll = L.latLng(c.lat, c.lon), nm = nmBetween(harbor, ll);
    if (off > 1 || nm < .5 || inGroundfishArea(ll) || inHarbor(c.lat, c.lon) || areaIssue(ll, fish) || !MPAS || mpaAt(ll)) continue;
    const dft = /^\d+ ft$/.test(c.dep || '') ? parseInt(c.dep, 10) : depth && depth(c.lat, c.lon) != null ? depth(c.lat, c.lon) * 3.28084 : null; if (dft == null || dft > MACK_FT) continue;
    if (!best || off < best.off - .05 || (Math.abs(off - best.off) < .05 && nm < best.nm)) best = { c, off, nm };
  }
  if (!best) return null;
  const n = /^Charted /.test(best.c.n) ? `a ${best.c.n.toLowerCase().replace(/^charted /, 'charted ')}${best.c.dep ? ` in ${best.c.dep}` : ''}` : best.c.n;
  return { k: 'mackerel', n: best.c.n, lat: best.c.lat, lon: best.c.lon, txt: `🐟 Bait stop: mackerel often hold on structure like ${n}, ${best.nm.toFixed(1)} nm out and ${best.off < .1 ? 'on' : `${best.off.toFixed(1)} nm off`} your run to your first stop${inMexico(L.latLng(best.c.lat, best.c.lon)) ? ' (🇲🇽 Mexican waters: license and boat permit needed)' : ''}. Not a promise they’re there.` };
}
function refreshPlanWarnings() {
  if (planStatus) { showPlanStatus(planStatus); return; }
  const P = lastPlan;
  if (!P || !$('#planShare')) return;
  if (P.dayStr !== planDay || departurePort() !== P.port) {
    invalidateTripPlan('Trip settings changed. Make a new plan before sharing.');
    return;
  }
  if (P.speed!==(S.speed||20)) return;
  const advs = planAdvisories(P.sun,P.spots,P.bayOnly,P.from,Date.now(),P.travel);
  const wx = planVerdict(P.harborWx, P.spots[0], advs, P.small);
  const state = JSON.stringify([alertsAt, advs, advs.beyond, wx, planNotice({...P,advs,wx}, Date.now())]);
  if (P.warningState !== state) renderPlan({ ...P, advs, wx });
}
// The warnings that go with a shared plan that has a saved spot in it. Which of them the plan matched would hint at where that spot is, so this lists every
// warning loaded. The ones for the harbor's own zones and the public stops say so; whether any other is near is judged from the harbor and the run picked alone.
function shareAdvisories(P, now) {
  const run = P.ctx.range / P.speed * 36e5, midnight = laInputMs(P.dayStr + 'T00:00'), pub = P.spots.filter(s => !s.mine), dark = P.isToday && P.from >= P.sun.set;
  const back = P.travel.estimated ? 0 : laInputMs((returnDayKnown(P) ? laDay(new Date(P.travel.back || P.sun.set)) : dayAdd(P.dayStr, 1)) + 'T' + P.entry) || 0;
  const win = [Math.max(now, Math.min(midnight, P.sun.dawn - run) - 36e5), Math.max(P.sun.set + run, P.isToday ? P.from + 2 * run : 0, dark && P.travel.estimated ? P.sun.rise + 864e5 + run : 0, back) + 36e5];
  const list = planAdvisories(P.sun, pub, false, P.from, now, { ...P.travel, trip: true, ranges: [win], day: null, open: [], legs: [] }).map(a => ({ ...a, timing: '', otherTime: '' }));
  const near = new Set(), k = Math.cos(P.port.lat * Math.PI / 180);
  for (let r = P.ctx.range / 12; r <= P.ctx.range + .01; r += P.ctx.range / 12) for (let b = 0; b < 36; b++) {
    const z = zoneAt(L.latLng(P.port.lat + r / 60 * Math.cos(b * Math.PI / 18), P.port.lon + r / 60 / k * Math.sin(b * Math.PI / 18))); if (z) near.add(z); }
  const seen = new Set(list.map(warningKey));
  for (const a of ALERTS) {
    if (seen.has(warningKey(a))) continue;
    seen.add(warningKey(a));
    const over = endUnverified(a, now), close = (!ZONES || !a.zones.length || a.zones.some(z => near.has(z))) && (over || !((Number.isFinite(a.ends) && a.ends <= win[0]) || (Number.isFinite(a.onset) && a.onset >= win[1])));
    list.push({ ...a, covers: false, possible: close, other: !close, otherTime: '', timing: '', route: null, cached: over || warningOld(a, now), where: a.zones.map(x => MZ[x]).filter(Boolean).join(', ') || 'area unconfirmed', when: warningTime(a),
      reason: !close ? 'outside the harbor’s waters or this trip’s times, and not checked against the saved spots' : ZONES && a.zones.length ? 'within reach of the harbor on this trip' : 'zone coverage unknown' });
  }
  list.cancelled = alertNotices.slice();
  return list;
}
// Can the day of a typed return be told from what the skipper typed alone? Before first light it depends on the start, which is worked out from the first stop.
const returnDayKnown = P => P.isToday || laInputMs(P.dayStr + 'T' + P.entry) > P.sun.dawn;
const leadWarning = (a, port, now) => [a.cached?'Last known ·':'',a.possible?'May apply ·':'', a.event, '· '+warningWaters(a, port), endUnverified(a,now)?'· End unconfirmed': '',
  a.covers?'· Zone match':a.possible?'':'· Other area', '· Exact route not checked.'].filter(Boolean).join(' ');
function planNotice(P, now, hidden = false) {   // hidden: a shared plan with a saved spot in it. Lines worked out from the stops would hint at where it is
  const notes = [];
  const at=t=>laDay(new Date(t))===P.dayStr ? fmtClock.format(t) : fmtStamp.format(t);
  const travel=P.travel;
  if(!hidden)for(const [a,b] of travel.ranges)notes.push(`Marine alert window · ${fmtStamp.format(a)} to ${fmtStamp.format(b)} PT.`);
  if(hidden && travel.estimated)notes.push('Return time not shared.');
  else if(travel.estimated && travel.trip)notes.push('Estimated return '+fmtStamp.format(travel.back)+' PT from the farthest stop at sunset. Set your return time for a later or overnight trip.');
  else if(travel.trip)notes.push('Planned return '+(hidden&&!returnDayKnown(P)?fmtClock.format(travel.back)+' PT. Day not shown: ask the skipper which day.':fmtStamp.format(travel.back)+' PT.'));
  if(!hidden)for(const issue of travel.issues)notes.push('⚠ '+issue);
  if(!hidden && P.radarState!==radarSignature())notes.push('⚠ Current data changed or expired. Rebuild this plan to update the spot ranking.');
  if(!alertsTried || alertsFailed || Safety.staleFeed(alertsAt,now)) {
    const when=Number.isFinite(alertsAt)&&alertsAt>0&&alertsAt<=now?' Last good check '+fmtStamp.format(alertsAt)+' PT.':'';
    notes.push('⚠ '+(alertsFailed?'Alert update failed.':'Marine alerts unverified.')+when+' Check NWS before leaving.');
  }
  if(!P.advs.length && alertsAt>0 && alertsAt<=now && !alertsFailed && !alertDamage && !partialAlerts && !Safety.staleFeed(alertsAt,now))
    notes.push('Marine warnings checked '+fmtStamp.format(alertsAt)+' PT.');
  if(partialAlerts)notes.push('⚠ Incomplete update. Check the latest marine warnings before leaving.');
  if(alertDamage)notes.push('⚠ Some warning details are missing. Check the original bulletin.'+
    (alertsAt>0&&alertsAt<=now&&!alertsFailed&&!Safety.staleFeed(alertsAt,now)?' Last complete check '+fmtStamp.format(alertsAt)+' PT.':''));
  if(hidden || (P.advs.routeMissing && !P.advs.length))notes.push('Checked forecast zones, not an exact route. Confirm warning areas along your course.');
  for(const c of P.advs.cancelled||[])notes.push(c.event+(Number.isFinite(c.onset)?' · '+fmtWkd.format(c.onset)+' '+fmtClock.format(c.onset)+' PT':'')+' · Cancelled for '+c.zones.map(z=>MZ[z]||z).join(', ')+' at '+fmtStamp.format(c.at)+' PT.');
  if(P.advs.unknown && !hidden)notes.push('⚠ Zone coverage is incomplete. Check warnings along the route.');
  if(P.advs.some(a=>a.possible))notes.push('⚠ Some warnings may apply. Confirm their times and areas.');
  if(P.spots.some(sp=>inMexico(sp.ll)&&!(hidden&&sp.mine)))notes.push('⚠ Mexican waters are outside this marine alert feed.');
  if(P.conflictingPeriods && !hidden)notes.push('⚠ Wave periods disagree. The steep-seas check uses the shorter period during overlaps. Verify the marine forecast.');
  if(P.harborWx?.old)notes.push('⚠ The saved weather forecast is outdated.');
  if(hidden)return notes;
  const names={wind:'Wind',wave:'Wave height',gust:'Wind gusts',per:'Wave period'};
  for(const gap of P.coverage.slice(0,5)){
    notes.push(`⚠ ${names[gap.key]} missing from ${at(gap.start)} to ${at(gap.end)} PT.${gap.key==='per'?' Wave steepness unchecked.':''}`);
  }
  if(P.coverage.length>5)notes.push('⚠ More forecast gaps. Check the full forecast before leaving.');
  if (P.from < now && !P.isToday) notes.push('⚠️ The calculated start has passed. Update this plan for a new departure.');
  if (P.harborWx?.missing && !P.wx?.missing && !P.coverage.some(g=>g.key==='wind')) notes.push('⚠️ Wind coverage is incomplete. Check the missing hours before leaving.');
  if (!P.harborWx && P.from < P.sun.set) notes.push('⚠️ Harbor weather coverage is incomplete. Check wind and seas before departure.');
  return notes;
}
// Use the source of each field. A private name may also be part of an official warning.
function planSharePlace(sp, i) {
  return sp.mine ? (i < 0 ? 'a saved spot (name hidden)' : `Spot ${i + 1} (name hidden)`) : sp.n;
}
function planReasonPlace(sp, spots) {
  const index = spots.findIndex(x => x.mine && x.lat === sp.lat && x.lon === sp.lon);
  return planSharePlace(sp, index);
}
function laterSpotCautions(P, sharing) {
  // A public ground and a saved entry can represent the same stop. Deduplicate only
  // identical wording and conditions, and keep every applicable position visible.
  const lines = new Map();
  function add(line, position) {
    if (!lines.has(line)) lines.set(line, []);
    lines.get(line).push(position);
  }
  for (let i = 1; i < P.spots.length; i++) {
    const sp = P.spots[i], w = sp.wx;
    if (!w) continue;
    if (sharing && sp.mine) {   // a saved spot: that it's flagged, never its forecast, area or country
      if (w.rough) add(`Rough conditions at ${planSharePlace(sp, i)}.`, i + 1);
      else if (P.small && (Math.round(w.hi) >= 15 || (w.seas != null && Math.round(w.seas) >= 3))) add(`At or over your small-boat limit at ${planSharePlace(sp, i)}.`, i + 1);
      continue;
    }
    const name = sharing ? planSharePlace(sp, i) : sp.n;
    const age = w.old ? ` (the wind map’s forecast, ${hrsOld(w.ageH)})` : '';
    if (w.rough) {
      const mexico = inMexico(sp.ll) ? ' (🇲🇽 Mexican waters: license and boat permit needed)' : '';
      const reserve = MPAS ? mpaAt(sp.ll) : null;
      const rule = !reserve ? '' : ` (inside ${reserve.name}: ${reserve.rule})`;
      const seas = w.seas == null ? '' : `, seas to ${Math.round(w.seas)} ft${w.per == null ? '' : ` at ${Math.round(w.per)} s`}`;
      const label = sharing || P.wx?.cls === 'rough' ? 'Rough conditions' : 'Wind and seas are higher out';
      add(`${label} at ${name}${mexico}${rule}: wind to ${Math.round(w.hi)} kn${seas}${age}.`, i + 1);
    } else if (P.small && (Math.round(w.hi) >= 15 || (w.seas != null && Math.round(w.seas) >= 3))) {
      add(`${spotLimitWord(w)} your small-boat limit at ${name}: ${smallLimTxt(w)}${age}.`, i + 1);
    }
  }
  return Array.from(lines, ([text, positions]) =>
    positions.length === 1 ? text : `Spots ${positions.join(' and ')} · ${text}`);
}
function shareEditMessage(P) {
  if (P.port !== departurePort()) return 'Rebuild the plan for your departure harbor before sharing.';
  const speed = $('#planSpeed'), back = $('#backTime');
  if ((speed && (!speed.validity.valid || speed.valueAsNumber !== P.speed)) || P.speed !== (S.speed || 20))
    return 'Confirm your cruising speed before sharing.';
  if (back.validity?.badInput || back.validity?.valid === false || back.value !== P.entry || (P.entry && !P.travel.trip))
    return 'Enter a valid return time or choose Use estimate before sharing.';
  return '';
}
function updatePlanShare() {
  const button = $('#planShare');
  if (!button || !lastPlan) return;
  const message = shareEditMessage(lastPlan);
  button.disabled = !!message;
  const hint = $('#planShareHint');
  if (hint) hint.textContent = message || (lastPlan.hasMark
    ? 'Your saved spots and personal catch counts stay hidden, along with times, forecasts and area rules that could hint at where they are. Marine warnings, public places and whether a stop looks rough are still shared.'
    : 'Saved spot names and personal catch counts stay hidden. Times and public places may reveal your route.');
}
function renderPlan(P) {
  const tm = ms => fmtClock.format(new Date(ms)), F = P.ctx.F, pt = P.ctx.pat, h = [];
  planStamp++;
  const priorityAlert = P.advs.find(a => a.rank >= 3 && (a.covers || a.possible))
    || P.advs.find(a=>a.rank>=3&&!a.otherTime);
  const cautionFirst = !!priorityAlert || P.wx?.cls === 'rough';
  const warningLead = priorityAlert ? leadWarning(priorityAlert, P.port, Date.now()) : '';
  const noWx = P.wxWhy === 'late' ? 'Not much daylight left today. Pick another day for a full plan.'
    : P.wxWhy === 'beyond' ? `Wind and seas aren’t forecast that far out yet: the NWS forecast reaches ${dayWk(laDay(new Date(P.fcEnd)))} ${lab(laDay(new Date(P.fcEnd)))}. The tides, light, moon and rules below are good now. Make the plan again closer in.`
    : 'No wind forecast saved yet: check the NWS forecast before the trip.';
  const notes = planNotice(P, Date.now());
  const caution = notes.some(n => n.startsWith('⚠'));
  const uncertain=(P.advs||[]).find(a=>a.possible&&(a.rank>=3||!P.travel.trip));
  const outsideMargin=P.advs.find(a=>a.otherTime&&a.rank>=3);
  const style = P.wx && ((!caution&&!outsideMargin) || P.wx.cls === 'rough') ? P.wx.cls : 'unk';
  const headline = uncertain&&P.wx?.cls!=='rough'?
    (uncertain.cached?'Last known · ':'')+'May apply · '+uncertain.event+' · '+uncertain.when+'. '+
      (!P.travel.trip?'Weather check incomplete. '+(!Number.isFinite(P.travel.back)?'Return time not set.':'Check your trip times.'):'Check the warning details.'):
    outsideMargin&&['good','breezy','early'].includes(P.wx?.cls)&&!P.advs.some(a=>a.covers||a.possible)?
    (outsideMargin.cached?'Last known · ':'')+outsideMargin.event+' · In this zone at another time · '+outsideMargin.otherTime+'.'+
      (caution?' Weather check incomplete.':''):
    caution && (!P.wx||['good','breezy','early'].includes(P.wx.cls)) ?
    'Weather check incomplete. Review the gaps before leaving.'+(P.wx?.sum?' Available forecast · '+(P.wx.sum.startsWith('wind')?'':'wind ')+P.wx.sum+'.':'') : P.wx?.txt||noWx;
  const scopeNote = P.advs.length ? ' Zone check only. Exact route not checked.' : '';
  P.summary = warningLead || headline+scopeNote;
  P.flagged = style==='rough'||!!uncertain;
  P.cautionFirst = cautionFirst; P.placeNotes = P.spots.map(reserveNote);
  P.cardLine = cautionFirst && P.spots[0] ? P.summary.replaceAll(P.spots[0].n, 'your first stop') : P.summary;
  P.flagName = priorityAlert ? (priorityAlert.cached?'Last known · ':'')+priorityAlert.event : cautionFirst ? 'Rough conditions flagged' : '';   // for the Home tile
  h.push(`<div class="planverdict ${style}">${esc(P.summary)}</div>`);
  const timedNote = 'Times are for checking conditions only. No departure is recommended.';
  if (cautionFirst) h.push('<p class="planbite">'+esc(timedNote)+'</p>');
  for(const [group,rows] of warningGroups(P.advs)) {
    h.push('<h4 class="warning-group">'+esc(group)+'</h4>');
    for(const item of rows)h.push('<div class="planverdict '+(item.covers&&item.rank>=3?'rough':'unk')+'">'+esc(advTxt(item, P.port))+'</div>');
  }
  if (P.season) h.push(`<div class="planverdict ${P.season.k === 'closed' ? 'rough' : 'unk'}"><i class="ic ic-stop" aria-hidden="true"></i> ${esc(P.season.txt)}</div>`);   // before the weather gaps, so it's never buried
  if (warningLead && P.wx?.cls === 'rough') h.push('<div class="planverdict rough">'+esc(P.wx.txt)+'</div>');
  P.warningState = JSON.stringify([alertsAt, P.advs, P.advs.beyond, P.wx, notes]);
  const isTimeNote = n => /^(Marine alert window|Estimated return|Planned return)/.test(n);
  for (const note of notes) {
    if (priorityAlert && isTimeNote(note)) continue;
    h.push(note.startsWith('⚠') ? `<div class="planverdict unk">${esc(note)}</div>` : `<p class="fine">${esc(note)}</p>`);
  }
  const wxOn = W && P.from >= Date.now() - 2 * 36e5 && P.from <= W.T[W.T.length - 1] + 3 * 36e5;   // the wind map reaches that morning
  if (wxOn) h.push(`<p class="planwx"><button type="button" class="linkbtn" id="planWxBtn">💨 See the wind map for ${P.isToday ? 'right now' : `${WEEKDAY[P.day.getUTCDay()]} morning`} ›</button></p>`);
  for (const n of (P.advs && P.advs.beyond) || []) h.push(`<div class="planverdict unk">⚠️ ${esc(n)} is past the coastal forecast zones, so no advisories are checked there. Check NOAA’s offshore forecast before you run out.</div>`);

  if (tempsBlend()) h.push('<div class="planverdict unk">⚠️ No temperature breaks today: NOAA’s sharp satellite map hasn’t downloaded, so spots aren’t scored on breaks. Water temperatures are NASA’s smoother blend tuned to the buoys.</div>');
  { const t = tempsLook(); if (t && t.late) h.push(`<div class="planverdict unk">⚠️ Water temperatures are from ${esc(t.words)}, so the spots are ranked on old water. ${esc(t.why)}</div>`); }
  if (P.gea) h.push('<div class="planverdict rough">' + esc(geaCaution) + '</div>');
  if (GEA_TARGETS.has(P.pick)) h.push('<p class="fine">Groundfish Exclusion Areas screened at spot coordinates only. Check the whole drift and current rules with CDFW.</p>');
  if (P.noMpa) h.push('<div class="planverdict rough">⚠️ The reserve map didn’t load, so these spots aren’t checked against the no-fishing reserves.</div>');
  const later = laterSpotCautions(P, false);
  for (const line of later) h.push(`<div class="planverdict rough"><i class="ic ic-alert" aria-hidden="true"></i> ${esc(line)}</div>`);
  if (later.length) h.push('<p class="fine">Check each stop. The top forecast covers the harbor and first spot.</p>');
  if (priorityAlert) {
    h.push('<details class="planning-details"><summary>Planning details</summary>');
    for (const note of notes.filter(isTimeNote)) h.push('<p class="fine">'+esc(note)+'</p>');
  }
  const timeCells = [
    [P.isToday?'From now':P.spots[0]&&!P.spots[0].inBay?'Calculated start':'Check from',P.from],
    ['First light',P.sun.dawn],['Sunrise',P.sun.rise],[P.travel.estimated?'Est. return':'Return',P.travel.back]
  ];
  h.push('<div class="tripTimes" aria-label="Pacific time">'+timeCells.map(([label,t])=>{
    const valid=Number.isFinite(t), different=valid&&laDay(new Date(t))!==P.dayStr;
    return `<div><span>${label} · PT</span><b>${valid?(different?fmtWkd.format(t)+' ':'')+tm(t):'Unknown'}</b></div>`;
  }).join('')+'</div>');
  h.push(`<div class="plantitle">${WEEKDAY[P.day.getUTCDay()]} ${esc(lab(laDay(P.day)))} from ${esc(P.port.n)}${P.bayOnly ? ', in the bay' : ''}: ${fishImg(P.pick, 40, 'ptart')}<b>${esc(P.pick)}</b>${P.withFish ? `, with ${fishImg(P.withFish, 40, 'ptart')}${esc(P.withFish.toLowerCase())}` : ''}${P.best && !cautionFirst ? ' <span class="fine">(best bet)</span>' : ''}</div>`);
  if (P.fleetNote) h.push(`<p class="planbite fine">${esc(P.fleetNote)}</p>`);
  if (P.bite) h.push(`<p class="planbite"><i class="ic ic-catch" aria-hidden="true"></i> <b>Trip comparison:</b> ${esc(biteTxt(P.bite, P.pick))} <span class="fine">Counts: Fish Reports Network. Reported at landings. Fishing locations and catch odds are unknown.</span></p>`);
  else if (P.biteWhy && !P.bayOnly && !(P.biteWhy === 'none' && P.fleetNote)) h.push(`<p class="planbite fine">${esc((BITE_NONE[P.biteWhy] || (p => `No recent counts from the landings near ${p.n} for this trip.`))(P.port, P.biteNo))}${P.lead ? '' : ' This pick is from today’s water, not from counts.'}</p>`);
  if (P.lead) h.push(`<p class="planwhy fine">${esc(P.lead.why)}</p>`);
  const when = [`First light ${tm(P.sun.dawn)}, sunrise ${tm(P.sun.rise)}, sunset ${tm(P.sun.set)}.`];
  const canSuggestStart = !cautionFirst && P.spots.length && !P.isToday && P.wx && !P.wx.nogo &&
    !P.advs.some(a => a.covers) && !caution && !P.harborWx?.missing && !P.harborWx?.old &&
    P.from <= P.sun.dawn - P.spots[0].nm / P.speed * 36e5;
  if (P.spots.length && !P.isToday && P.spots[0].overLand) when.push(`${esc(P.spots[0].n)} is inside the bay: allow for the run through the channel, which is longer than the straight line.`);
  else if (canSuggestStart) when.push(`A ${laDay(new Date(P.from)) === P.dayStr ? tm(P.from) : fmtStamp.format(P.from)} start reaches ${inMexico(P.spots[0].ll) || (MPAS && mpaAt(P.spots[0].ll)) ? 'your first stop' : esc(P.spots[0].n)} at first light (${runTxt(P.spots[0].nm, P.speed)} at ${P.speed} kn).`);
  if (P.tides.best) when.push(`Moving water ${span(tm(P.tides.best.from), tm(P.tides.best.to))} (${P.tides.best.word}, ${P.tides.best.swing.toFixed(1)} ft swing)${pt && pt.tide.length && pt.tide[0][0] === P.tides.best.word ? ', your best tide for these' : ''}.`);
  if (P.tides.day.length) when.push(`Tides at ${esc(P.st.name)}: ${P.tides.day.map(e => `${e[2] ? 'high' : 'low'} ${e[1].toFixed(1)} ft ${tm(e[0])}`).join(' · ')}.`);
  else when.push(navigator.onLine === false ? 'The tide table for that day isn’t on this phone yet. It needs a connection once.' : 'NOAA’s tide service didn’t answer just now. Make the plan again in a little while for the tides.');
  when.push(`Moon: ${esc(P.mo.name)}, ${Math.round(P.mo.lit * 100)}% lit.`);
  { const syn = 29.530588853, near = Math.min(P.mo.toNew, syn - P.mo.toNew) <= 3 ? 'new' : Math.min(P.mo.toFull, syn - P.mo.toFull) <= 3 ? 'full' : '';   // v0.20.1 (Kyle, Dec 9): the moon as advice only. He's "pretty sure", so it doesn't change the pick
    if (P.pick === 'Halibut' && near) when.push(`🌙 Near the ${near} moon, so the tides run bigger: halibut usually bite better on them.`);
    else if (P.pick === 'Bluefin tuna' && near === 'full') when.push('🌙 Near the full moon bluefin can be slow by day. The night bite on jigs is usually the better one.'); }
  const bb = P.ahead <= 1 ? baitFor(P.port) : null; if (bb) when.push(`Bait at the ${esc(bb.name)}: ${esc(baitTxt(bb))}, as of ${esc(baitWhen(bb))}. It can change during the day.`);
  if (P.baitLine) when.push(FA ? esc(P.baitLine.txt).replace(/^(🦑|🐟) /, () => fishImg(P.baitLine.k === 'squid' ? 'Squid' : 'Mackerel', 30, 'blart')) : esc(P.baitLine.txt));
  h.push(`<h3>When</h3><ul class="planlist">${when.map(x => `<li>${x}</li>`).join('')}</ul>`);
  const drifts = P.pick === 'Halibut';
  h.push('<h3>' + (drifts ? 'Halibut drift areas' : P.searchOffshore ? 'Offshore search areas' : 'Where') + '</h3>');
  if (P.spots.length && (drifts || P.searchOffshore)) {
    h.push('<p class="fine">Alternatives from port. Times are one way at cruising speed. Check the course, return time and local restrictions for each area.</p>');
    if (drifts && P.spots.length < 2) h.push('<p class="fine">Only one matching drift area within your limits.</p>');
    if (P.searchOffshore) h.push('<p class="planbite">Look for bait and birds along breaks or around high spots. Watch for floating kelp. These are search areas, with no confirmed paddy sightings.</p>');
  }
  h.push(P.season ? `<p class="fine">No spots suggested for ${esc(P.pick.toLowerCase())}. ${esc(P.season.short)}.</p>` : (P.spots.length ? `<ol class="planspots">${P.spots.map((x, i) => `<li><button type="button" class="planspot" data-plan-spot="${i}">${esc(x.n)}</button>${inGroundfishArea(x.ll) ? " · Groundfish Exclusion Area" : ""} <span class="fine">${x.overLand ? `${x.nm.toFixed(1)} nm straight line · inside the bay, by water it’s farther` : `${x.nm.toFixed(1)} nm · ${runTxt(x.nm)} run`}${x.mine ? ' · your spot' : x.kg ? ' · general area' : x.chart ? ' · charted' : ''}</span>${drifts || P.searchOffshore ? `<div class="drift-why">${esc(drifts ? driftWhy(x, P.spots[0]) : offshoreWhy(x))}</div>` : ''}<div class="fine">${esc((inMexico(x.ll) && !x.why.slice(0, 3).some(w => /Mexican waters/.test(w)) ? ['🇲🇽 Mexican waters: license and boat permit needed'] : []).concat(x.why.slice(0, 3)).join(' · ') || 'within range')}</div>${x.wx ? `<div class="fine">${x.wx.rough ? '<i class="ic ic-alert" aria-hidden="true"></i> ' : ''}Forecast there: ${span(Math.round(x.wx.lo), Math.round(x.wx.hi))} kn${x.wx.seas != null ? `, seas to ${Math.round(x.wx.seas)} ft${x.wx.per != null ? ` at ${Math.round(x.wx.per)} s` : ''}` : x.wx.bay ? ', inside the bay, out of the swell' : ''}${x.wx.old ? ` (the wind map’s, ${hrsOld(x.wx.ageH)})` : ''}</div>` : ''}</li>`).join('')}</ol>`
    : (bk => `<p class="fine">No ${esc(P.pick.toLowerCase())} spots within ${P.ctx.range} nm. ${bk.length ? `In range there are only backups for ${esc(P.pick.toLowerCase())} (${bk.slice(0, 3).map(q => esc(q.n)).join(', ')}): an artificial reef or open water with no structure never comes first. ` : ''}Try a longer run or another fish.</p>`)((P.all || []).filter(q => q.bk))));
  if (P.skipped?.length) h.push(`<h3>Not suggested</h3><ul class="planlist planskip">${P.skipped.slice(0, 5).map((s, i) => `<li><button type="button" class="planspot" data-plan-skip="${i}">${esc(s.n)}</button> · <b>${s.word}</b><div class="fine">${esc(s.why)}</div></li>`).join('')}</ul>${P.skipped.length > 5 ? `<p class="fine">${P.skipped.length - 5} more in range. Their pins are gray on the map.</p>` : ''}`);
  if (P.spots.length && !P.noMpa) h.push('<p class="fine">Places above were checked against this app’s reserve and groundfish closure lists only. That isn’t a full rules check.</p>');
  for (const m of P.miss || []) h.push(`<p class="fine planmiss">${esc(m)}</p>`);
  if (pt) {
    const bits = []; if (pt.sst) bits.push(`${span(pt.sst[0].toFixed(0), pt.sst[2].toFixed(0))}°F water`); if (pt.cur.length) bits.push(`${pt.cur[0][0]} current`);
    if (pt.tide.length) bits.push(`${pt.tide[0][0]} tide`); if (pt.light.length) bits.push(`mostly ${pt.light[0][0]}`); if (pt.bait.length) bits.push(`best bait: ${pt.bait[0][0]}`);
    h.push(`<h3>Your pattern</h3><p>From your log (${nOf(pt.n, 'fish', 'fish')}): ${esc(bits.join(' · ') || 'not enough detail yet')}.</p>`);
  } else if (!P.best || P.ctx.log.length) h.push(`<p class="fine">Log 3 or more ${esc(P.pick.toLowerCase())} with the <i class="ic ic-catch" aria-hidden="true"></i> button and the plan uses your own pattern instead of rules of thumb.</p>`);
  if (P.backups && P.backups.length) {   // v0.19.0: one line each; a backup is always a different place
    const pl = s => `${s.fish !== P.pick ? `${s.fish.toLowerCase()} at ` : ''}${s.n}, ${s.nm.toFixed(1)} nm from the harbor${s.t != null ? `, ${s.t.toFixed(1)}°F` : ''}${inMexico(s.ll) ? ' (🇲🇽 Mexican waters: license and boat permit needed)' : ''}${(a => a ? ` (inside ${a.name}: ${a.rule})` : '')(MPAS ? mpaAt(s.ll) : null)}`, B = Object.fromEntries(P.backups.map(b => [b.k, b.s])), main = P.spots[0];
    // v0.20.0 (Kyle, Dec 9): one line plus why, from what the app knows: how much closer, whether it's the same fish, how far from the first spot
    // Dec 14 review, item 7 (Kyle: tap a place to open it on the map): the place's name is a button, like the Where list's
    const plH = (s, k) => { const t = pl(s), pre = s.fish !== P.pick ? `${s.fish.toLowerCase()} at ` : ''; return `${esc(pre)}<button type="button" class="planspot" data-plan-bk="${k}">${esc(s.n)}</button>${esc(t.slice(pre.length + s.n.length))}`; };
    const closer = s => planInBay(s) ? 'It’s inside the bay, out of the swell.' : `It’s ${Math.max(1, Math.round(main.nm - s.nm))} nm closer in.`, mainIn = (P.backups.find(b => b.k === 'wind') || {}).inBay, apartNm = s => Math.max(1, Math.round(nmBetween(main.ll, s.ll)));
    const dayW = P.isToday ? 'today' : P.ahead === 1 ? 'tomorrow' : 'that day';   // Dec 14 review, item 6: the plan's own day
    h.push(`<h3>If things change</h3><ul class="planlist planbk">
      <li><i class="ic ic-wind" aria-hidden="true"></i> <b>If the wind comes up early:</b> ${B.wind ? `${plH(B.wind, 'wind')}. ${closer(B.wind)}` : mainIn ? 'your first spot is already inside the bay, the most sheltered water in range.' : 'your first spot is already the closest one in. There is no closer water in range.'}</li>
      <li><i class="ic ic-fishing" aria-hidden="true"></i> <b>If the ${esc(P.pick.toLowerCase())} won’t bite:</b> ${B.bite ? `${B.bite.fish === P.pick ? 'move to ' : ''}${plH(B.bite, 'bite')}. ${B.bite.fish === P.pick ? `It’s the next-best place for them ${dayW}.` : 'A different fish on different ground.'}` : `no other place in range suits them ${dayW}. A longer run opens more.`}</li>
      <li><i class="ic ic-temps" aria-hidden="true"></i> <b>If the water is off</b> (colder or dirtier than the chart showed): ${B.water ? `${plH(B.water, 'water')}. It’s ${apartNm(B.water)} nm from your first spot, so different water.` : 'make the plan again that morning. It reads the water fresh each time.'}</li>
      <li><i class="ic ic-fishing" aria-hidden="true"></i> <b>If the barge has no bait:</b> ${esc(LURE[P.pick] || 'frozen squid or shrimp from the tackle shop does the job.')}</li></ul>`);
  }
  if (P.alts.length) h.push(`<p class="fine">Also worth a look ${P.isToday ? 'today' : P.ahead === 1 ? 'tomorrow' : 'that day'}: ${P.alts.map(esc).join(', ')}.</p>`);
  if (HOW[P.pick] && !P.season) h.push(`<p class="planhow"><i class="ic ic-fishing" aria-hidden="true"></i> <b>How to fish it:</b> ${esc(HOW[P.pick])}</p>`);
  if (F.rule && P.season?.k !== 'unconfirmed' && !P.season?.late) { const rt = F.rule(P.day); h.push(`<p class="fine"><i class="ic ic-rules" aria-hidden="true"></i> ${esc(rt)} ${cdfwLink(rt)}</p>`); }
  if (P.spots[0] && inMexico(P.spots[0].ll)) h.push('<p class="fine"><i class="ic ic-flag" aria-hidden="true"></i> Your first spot is in Mexican waters: Mexican rules and a Mexican license and boat permit apply there, not California’s.</p>');
  const look = tempsLook(), old = !!look && look.old;   // v0.22.0 (review): an old chart is never called today's
  const water = !look ? '' : `Water temperatures are from ${look.words}${tempsBlend() ? ' (NASA’s blend tuned to the buoys)' : ''}${old ? ': the spots are ranked on them' : ''}.`;
  const tempScope = P.isToday ? '' : ' This chart does not predict trip-day water temperatures.';
  const grids = (C?.G || []).filter(g => !g.model).map(g => {
    const status = gridIssue(g);
    const age = Number.isFinite(g.end) && Date.now()>=g.end ? nOf(Math.max(status.startsWith('stale') ? 7 : 0, Math.round((Date.now()-g.end)/36e5)), 'hour')+' old' : '';
    return [g.name, status, age].filter(Boolean).join(' ');
  });
  const waterTxt = `${water}${tempScope} ${P.currentNote}` + (grids.length ? ' Radar grids · '+grids.join(' · ')+'.' : '');
  h.push(`<p class="fine">${waterTxt} Made on your phone: nothing was sent anywhere. ${esc(CHECK)}</p>`);
  if (priorityAlert) h.push('</details>');
  h.push(`<div class="row"><button type="button" class="btn ghost" id="planShare" aria-describedby="planShareHint"><i class="ic ic-share" aria-hidden="true"></i> Share this plan</button></div><p id="planShareHint" role="status" class="fine"></p>`);
  $('#planOut').innerHTML = emo(h.join(''));
  $$('[data-plan-bk]').forEach(b => b.onclick = () => { const x = ((P.backups || []).find(q => q.k === b.dataset.planBk) || {}).s; if (!x) return; setSheet('closed'); map.setView(x.ll, Math.max(map.getZoom(), 12)); showReadout(x.ll, x.spot); });
  $$('[data-plan-spot]').forEach(b => b.onclick = () => { const x = P.spots[+b.dataset.planSpot]; setSheet('closed'); map.setView(x.ll, Math.max(map.getZoom(), 12)); showReadout(x.ll, x.spot); });
  $$('[data-plan-skip]').forEach(b => b.onclick = () => { const x = P.skipped[+b.dataset.planSkip]; setSheet('closed'); map.setView(x.ll, Math.max(map.getZoom(), 12)); showReadout(x.ll, x.spot); });
  if (wxOn) $('#planWxBtn').onclick = () => { planWx = P.from; setSheet('closed'); $('#modes [data-mode=wind]').click(); };
  $('#planShare').onclick = () => {
    refreshPlanWarnings();
    if (planStatus || lastPlan !== P) { toast('Plan updated. Review the latest warnings before sharing.'); return; }   // names only: no coordinates leave unless the fisherman adds them
    const edit = shareEditMessage(P);
    if (edit) { updatePlanShare(); toast(edit); return; }
    // With a saved spot in the plan, nothing worked out from it is shared: not its area, country, forecast, run, start or return.
    // Who gets it is told so in words that are the same for every saved spot. Every marine warning loaded goes along.
    const hidden=P.hasMark, pub=P.spots.filter(s=>!s.mine);
    const roughOut=hidden?planVerdict(P.harborWx,P.spots[0],[],P.small)?.cls==='rough':P.wx?.cls==='rough';   // the forecast alone: which warnings matched is part of the hint
    const sharedHeading=!hidden?headline:roughOut?'⚠️ Rough conditions flagged for this trip. Check the NWS forecast for wind and seas.':'Check the NWS forecast for wind and seas before leaving.';
    const advsOut=hidden?shareAdvisories(P,Date.now()):P.advs, topOut=hidden?advsOut.find(a=>a.rank>=3&&a.covers)||advsOut.find(a=>a.rank>=3&&!a.other):priorityAlert;
    const leadOut=hidden?topOut?leadWarning(topOut,P.port,Date.now()):'':warningLead, cautionOut=hidden?!!leadOut||roughOut:cautionFirst;
    const scopeOut=advsOut.length?' Zone check only. Exact route not checked.':'';
    const tripTitle = `Fishing plan for ${WEEKDAY[P.day.getUTCDay()]} ${lab(laDay(P.day))} from ${P.port.n}: ${P.pick}.`;
    const snapshot = alertsAt>0 && alertsAt<=Date.now()
      ? 'Snapshot as of '+fmtStamp.format(alertsAt)+' PT (last complete warning check).'
      : 'Snapshot only. Last complete warning check unknown.';
    const shareNotice = snapshot+' Warnings may have changed. Check NWS. '+timedNote;
    const warningLines = warningGroups(advsOut).flatMap(([title,items])=>[title,...items.map(item => advTxt(item, P.port))]);
    const leadLines = cautionOut ? [leadOut||sharedHeading+scopeOut, ...warningLines, shareNotice, leadOut && roughOut?sharedHeading:'', tripTitle] : [tripTitle, sharedHeading+scopeOut, snapshot+' Warnings may have changed. Check NWS.', ...warningLines];
    // Rules come after any warning and before the plan's title, so whoever is sent this reads them before a fish or a place.
    const rules = P.season ? [`${P.season.txt} No spots shared.`] : [pub.some(s => inGroundfishArea(s.ll)) ? geaCaution : '', P.noMpa ? 'The reserve map didn’t load. These places aren’t checked against the no-fishing reserves.' : ''];
    leadLines.splice(cautionOut && leadOut ? 1 + warningLines.length : 0, 0, ...rules);   // before any line that can name a stop
    const placeNotes = P.season ? [] : P.spots.map((s, i) => [planSharePlace(s, i), s.mine ? '' : reserveNote(s)]).filter(x => x[1]).map(([n, note]) => `${n}${note}`);
    const text = [...leadLines, ...laterSpotCautions(P, true), ...planNotice({...P, advs: advsOut}, Date.now(), hidden), hidden ? 'This plan has saved spots. Their names, times, conditions and area rules aren’t shared. Ask the skipper, and check CDFW and any other rules for where you’ll fish.' : `Calculated start ${fmtStamp.format(P.from)} PT · Cruising speed ${P.speed} kn · ${P.travel.estimated?'Estimated return':'Return'} ${P.travel.trip?fmtStamp.format(P.travel.back)+" PT":"unknown"}.`, hidden ? '' : P.currentNote, !hidden && look && look.old ? `Water temperatures are from ${look.words}.` : '', hidden ? '' : P.fleetNote, P.bite && !P.season && !hidden ? `Trip comparison: ${biteTxt(P.bite, P.pick)} (Fish Reports Network)` : '', ...placeNotes, P.lead?.shareWhy ? P.lead.shareWhy(P.spots) : P.lead?.why, P.tides.best && !hidden ? `Moving water ${tm(P.tides.best.from)}–${tm(P.tides.best.to)} (${P.tides.best.word}).` : '',
      P.spots.length ? `${P.searchOffshore ? 'Offshore search areas (no paddy sighting confirmed)' : P.pick === 'Halibut' ? 'Alternative drift areas' : 'Spots'}: ${P.spots.map(planSharePlace).join(', ')}.` : '', HOW[P.pick] && !P.season ? `How: ${HOW[P.pick]}` : '', bb ? `Bait (${bb.name}): ${baitTxt(bb)}, as of ${baitWhen(bb)}.` : '', P.season ? '' : 'Ideas for a trip, not permission to fish. Check NWS and CDFW.', '(Saltwater Dashboard)'].filter(Boolean).join('\n');
    if (NATIVE) SFCN.share({ title: 'Fishing plan', text }).catch(() => copy(text));
    else if (navigator.share) navigator.share({ title: 'Fishing plan', text }).catch(() => {});
    else copy(text);
  };
  planStatus = '';
  lastPlan = P;
  pinsForFish();
  $('#planRevise').hidden = false; requestPreview();
  updatePlanShare();
}
// Preferences are explicit and local. Unknown requests never change any settings.
function readTripRequest(raw, range) {
  const q = raw.trim().toLowerCase().replace(/\s+/g, ' ').replace(/[.!?]+$/, '').replace(/^please /, '').replace(/ please$/, '');
  const runs = [...$('#planRange').options].map(o => Number(o.value));
  let nm;
  if (/^(?:stay |go |fish )?closer(?: (?:to (?:port|home|shore|the harbor)|in))?$/.test(q)) {
    nm = runs.filter(n => n < range).pop();
    if (!nm) return { error: 'Already at the shortest run.' };
  } else {
    const d = /^(?:stay |keep it |fish )?(?:within |up to |max |no more than )?(\d{1,2})\s*(?:nm|nautical miles?)$/.exec(q);
    if (d) {
      nm = Number(d[1]);
      if (!runs.includes(nm)) return { error: 'Choose one of the distances in Run up to.' };
    }
  }
  if (nm) return { nm, label: `Limit this trip to ${nm} nm from port.` };
  const time = /^(?:(?:be |get )?back|return|home) (?:at |by )?(1[0-2]|0?[1-9])(?::([0-5]\d))?\s*([ap])\.?m$/.exec(q);
  if (time) {
    const minutes = time[2] || '00', hour = Number(time[1]) % 12 + (time[3] === 'p' ? 12 : 0);
    const back = String(hour).padStart(2, '0') + ':' + minutes;
    if (lastPlan) {
      const date = lastPlan.dayStr + 'T' + back, until = laInputMs(date);
      if (!Number.isFinite(until) || toLocalInput(until) !== date || until <= Math.max(lastPlan.from, Date.now()))
        return { error: 'Choose a later time on the trip day. For overnight trips, use Return to port.' };
      const speed = lastPlan.speed;
      if (lastPlan.spots.some(s => !s.inBay && s.nm * 2 / speed * 36e5 >= until - lastPlan.from))
        return { error: 'That leaves too little time for the round trip. Try “closer” or a later return.' };
    }
    return { back, label: `Return by ${+time[1]}:${minutes} ${time[3].toUpperCase()}M Pacific.` };
  }
  if (/^(?:show |give me |try )?more (?:halibut )?(?:drifts|drift areas|areas|spots)$/.test(q)) {
    if (lastPlan?.pick !== 'Halibut') return { error: 'Choose halibut to ask for additional drift areas.' };
    return { more: true, label: 'Look for up to five distinct drift areas within this run.' };
  }
  return { error: 'I couldn’t match that. Try one example above, or adjust the trip controls directly.' };
}
function requestPreview() {
  const input = $('#planRequest'), button = $('#applyRequest');
  const change = readTripRequest(input.value, +$('#planRange').value);
  $('#requestNote').textContent = input.value.trim() ? (change.error || change.label) : '';
  button.disabled = !!change.error;
  return change;
}
$('#planRequest').oninput = requestPreview;
$('#applyRequest').onclick = async () => {
  const change = requestPreview();
  if (change.error || !lastPlan || planStatus) return;
  if (change.nm) {
    $('#planRange').value = String(change.nm);
    S.planRange = change.nm; S.planTrip = null; planTripUI();
  }
  if (change.back) $('#backTime').value = change.back;
  if (change.more) moreDrifts = true;
  $('#planRequest').value = '';
  await planRun();
  if (lastPlan && !planStatus) {
    $('#requestNote').textContent = 'Plan updated. ' + change.label;
    $('#planOut').scrollIntoView({ block: 'start' });
  }
};

function tripConflict() {
  const off = $('#planOffshore').checked, bay = $('#planBay').checked;
  const name = $('#planFish').value, mismatch = off && name !== 'best' && !FISH[name]?.pel;
  const box = $('#fishBubble');
  $('#planOffshore').disabled = bay;
  $('#planBay').disabled = off;
  $('#waterNote').textContent = bay ? 'Bay only. Clear Stay in the bay to search offshore.' :
    off ? 'Look for temperature breaks, blue water and floating kelp near banks or high spots.' :
      'Fish the coast and islands. Check Offshore to search open water.';
  $('#bayHint').textContent = off ? 'turn off Offshore first' : 'spots inside your harbor’s bay only';
  box.hidden = !mismatch;
  if (!mismatch) $('#offPicker').hidden = true;
  if (mismatch) {
    $('#fishLine').textContent = name === 'Halibut' ? 'I’m a flatfish. I like my sand with a side of shoreline!' : `Looking for ${name.toLowerCase()}? Try the coast or islands.`;
    $('#bubbleArt').hidden = name !== 'Halibut';
  }
  $('#planGo').disabled = mismatch || (off && bay);
  return $('#planGo').disabled;
}
function changeWater() {
  const hadPlan = !!lastPlan || planStatus === 'Working it out…';
  if (tripConflict()) {
    invalidateTripPlan('Choose a fishing style and target that go together.');
    $('#fishBubble').scrollIntoView({ block: 'nearest' });
  } else if (hadPlan) planRun();
  else if (planStatus) showPlanStatus('Select Make my plan to see the new options.');
}
$('#planOffshore').onchange = changeWater;
$('#fishInshore').onclick = () => {
  $('#planOffshore').checked = false;
  if (!tripConflict()) planRun();
};
$('#pickOffshore').onclick = () => {
  const picker = $('#offFish');
  picker.replaceChildren(new Option('Choose a fish…', ''), new Option('Best bet offshore','best'));
  for (const [name, fish] of Object.entries(FISH)) if (fish.pel) picker.add(new Option(name, name));
  $('#offPicker').hidden = false; picker.focus();
};
$('#offFish').onchange = e => {
  if (!e.target.value) return;
  $('#planFish').value = e.target.value; planFishArt(); pinsForFish();
  if (!tripConflict()) planRun();
};

$('#planPort').onchange = () => {
  moreDrifts = false;
  const rerun = !!lastPlan || planStatus === 'Working it out…';
  invalidateTripPlan('Select Make my plan to check this departure.');
  planDaysUI();
  if (rerun) planRun();
};
$('#planTrip').onclick = e => { const b = e.target.closest('button[data-trip]'); if (!b) return; S.planTrip = b.dataset.trip; $('#planRange').value = String(tripNm(S.planTrip)); S.planRange = +$('#planRange').value; save(); planTripUI(); planRun(); };
$('#planRange').addEventListener('change', () => { S.planTrip = null; S.planRange = +$('#planRange').value; save(); planTripUI(); if (lastPlan || planStatus === 'Working it out…') planRun(); });
$('#planFish').addEventListener('change', () => { moreDrifts = false; planFishArt(); changeWater(); pinsForFish(); });
function planFishArt() { const el = $('#planFishArt'), v = $('#planFish').value; if (el) el.innerHTML = v && v !== 'best' ? fishImg(v, 34, 'pfart') : ''; }   // v0.35.0: the chosen fish's drawing by the picker
if ($('#planBay')) $('#planBay').addEventListener('change', e => { S.planBay = e.target.checked; save(); changeWater(); });   // v0.21.0: keep the plan inside this harbor's bay
if ($('#planSmall')) $('#planSmall').addEventListener('change', e => { S.planSmall = e.target.checked; save(); if (lastPlan || planStatus === 'Working it out…') planRun(); });   // v0.20.0: the small-boat limit, remembered
$('#planSpeed').addEventListener('change', e => { if (!setSpeed(parseFloat(e.target.value))) { showSpeed(S.speed || 20); updatePlanShare(); } else if (lastPlan || planStatus === 'Working it out…') planRun(); });   // once there's a plan, changing the fish or the distance redoes it
const planRun = () => {
  if (tripConflict()) { invalidateTripPlan('Choose a fishing style and target that go together.'); return; }
  const id=++planRevision;
  return makePlan(id).catch(e => { if(id!==planRevision)return; console.error(e); invalidateTripPlan('Couldn’t make the plan just now. Try again in a minute.'); }); };
$('#planGo').onclick = planRun;
$('#cruiseRange').oninput = e => { showSpeed(e.target.valueAsNumber); updatePlanShare(); };
$('#planSpeed').addEventListener('input', updatePlanShare);
$('#backTime').addEventListener('input', updatePlanShare);
function changeCruise(kn) {
  if (setSpeed(Math.min(60,Math.max(3,kn))) && (lastPlan || planStatus === 'Working it out…')) planRun();
}
$('#cruiseRange').onchange = e => changeCruise(e.target.valueAsNumber);
$('#slower').onclick = () => changeCruise((S.speed||20)-1);
$('#faster').onclick = () => changeCruise((S.speed||20)+1);
$('#backTime').onchange = () => { if (lastPlan || planStatus === 'Working it out…') planRun(); };
$('#autoBack').onclick = () => { $('#backTime').value=''; if (lastPlan || planStatus === 'Working it out…') planRun(); };
$('#planCurrents').onclick = () => {
  sheet(false);
  homeHook('show','map');
  curAhead = 0;
  S.curDepth = 0;
  S.cur = S.curLast = 'now';
  if (S.mode==='wind') S.wxCur=true;
  apply(); legend();
  toast('Currents · Tap the water for a reading. Blank areas do not mean calm.',4800,'under');
};
$('#planDays').addEventListener('click', e => {
  const b = e.target.closest('button[data-day]'); if (b) { pickPlanDay(b.dataset.day); return; }
  const inp = e.target.closest('.later') ? $('#planDate') : null;   // phones open the calendar from the tap itself; computers need asking
  if (inp && inp.showPicker) try { inp.showPicker(); } catch (err) { /* already open */ }
});
$('#planDays').addEventListener('change', e => { if (e.target.id === 'planDate' && e.target.value) pickPlanDay(e.target.value); });

// ---------- live weather: NWS marine warnings, the NWS marine forecast and live wind (api.weather.gov, NOAA CO-OPS) ----------
const NWS_H = { headers: { Accept: 'application/geo+json' } };
const getJSON = (u, o) => fetch(u, o).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); });
const MZ = {   // NWS marine forecast zones that cover the app
  PZZ740: 'Inside 10 nm, San Mateo Point to Mexico', PZZ745: '10 to 60 nm off San Diego County, incl. San Clemente Island',
  PZZ655: 'Inner waters, Point Mugu to San Mateo Point, incl. Catalina', PZZ676: 'Outer waters, Santa Cruz Island to San Clemente Island, to 60 nm',
  PZZ650: 'East Santa Barbara Channel', PZZ673: 'Point Sal to Santa Cruz Island, incl. San Miguel and Santa Rosa' };
// [inshore, offshore] zones for the harbor: north of San Mateo Point is NWS Los Angeles' area
const portZones = (port = SP.ports[S.port]) => { if (port && Array.isArray(port.z)) return port.z;   // spots.json "z": [inshore, offshore], [] in Mexico
  return port && port.lat > 33.39 ? ['PZZ655', 'PZZ676'] : ['PZZ740', 'PZZ745']; };
const sentence = s => s.charAt(0) + s.slice(1).toLowerCase();
let stormsState = '', stormsBuilt = 0;   // '' fresh · 'old': the storm file is over 12 hours old · 'none': it couldn't be read (v0.18.4)
let alertDamage=false, ALERTS=[], stampTxt='', alertsAt=0, alertsTried=false, alertsFailed=false;
let alertNotices=[], alertRequest=0, alertHistory=[], partialAlerts=false;
try {
  const sv=store.get('alerts'), now=Date.now();
  if(sv&&Array.isArray(sv.list)&&Number.isFinite(sv.at)&&sv.at>=0&&sv.at<=now) {
    ALERTS=sv.list.filter(a=>a&&typeof a.event==='string'&&Array.isArray(a.zones));
    if(sv.schema!==2) ALERTS=ALERTS.map(a=>({...a,ends:null,onset:null,cached:true}));
    alertsAt=sv.schema===2?sv.at:0;
    alertDamage=!!sv.damaged;
    alertHistory=Array.isArray(sv.history)?sv.history:[];
    partialAlerts=!!sv.partial;
  }
} catch(e) {}
async function loadAlerts() {
  const request=++alertRequest, started=Date.now();
  try {
    const j=await getJSON('https://api.weather.gov/alerts/active?zone='+Object.keys(MZ).join(','), {...NWS_H,cache:'no-store'});
    if(request!==alertRequest)return;
    const now=Date.now(), complete=j?.pagination?.next || j?.partial ? false : j?.complete;
    // Arrival time can validate a newly issued update, but does not prove when the snapshot was taken.
    if(started>now)throw new Error('Clock changed during warning check');
    const result=Safety.reconcile(j?.features,ALERTS,now,z=>Object.hasOwn(MZ,z),{history:alertHistory,complete,started});
    alertHistory=result.history;
    partialAlerts=result.partial;
    ALERTS=result.list;
    alertNotices=result.notices;
    alertDamage=result.damaged;
    if(!alertDamage&&!partialAlerts)alertsAt=started;
    store.set('alerts',{schema:2,at:alertsAt,list:ALERTS,damaged:alertDamage,history:alertHistory,partial:partialAlerts});
    alertsFailed=false;
  } catch(e) {
    if(request!==alertRequest)return;
    alertsFailed=true;
  }
  alertsTried=true;
  renderAlerts();
  refreshPlanWarnings();
}
const mineAlert = a => !a.zones.length || a.zones.some(z => portZones().includes(z));
// Keep the imminent event and one other distinct event on Home, even if
// both fall on the same side of the 12-hour boundary. Plan lists the rest.
function harborOthers(primary, now) {
  const seen = new Set();
  const key = a => JSON.stringify([a.id, a.issued, a.event, a.onset, a.ends, a.zones.slice().sort()]);
  if (primary) seen.add(key(primary));
  const others = ALERTS.filter(a => mineAlert(a) && showBulletin(a, now))
    .sort((a,b) => b.rank - a.rank || a.onset - b.onset)
    .filter(a => { const k=key(a); if(seen.has(k))return false; seen.add(k); return true; });
  return others.map(a => {
    const lastKnown = warningOld(a,now);
    const prefix = (lastKnown?'Last known · ':'') + (Safety.possible(a)?'May apply · ':'');
    const date = Number.isFinite(a.onset) && a.onset > now ? ' · '+fmtWkd.format(a.onset)+' '+fmtClock.format(a.onset) : '';
    const area=warningWaters(a)+(a.limitedArea?' · Exact area not checked':'');
    const timing = endUnverified(a,now)?warningTime(a):[!Number.isFinite(a.onset)?'Start time unknown':'',
      !Number.isFinite(a.ends)?'End time unknown':(a.rank>=3||lastKnown||!Number.isFinite(a.onset))?'Scheduled to end '+fmtWkd.format(a.ends)+' '+fmtClock.format(a.ends)+' PT':''].filter(Boolean).join(' · ');
    const status=[prefix.replace(/ · $/,''),timing,area].filter(Boolean).join(' · ');
    return { ...a, waters:warningWaters(a), overdue:endUnverified(a,now), prefix, status, lastKnown, label:prefix+a.event+date };
  });
}
// Home's warnings (spec: Tester fixes 1; Kyle's pick, Dec 22): one banner for the harbor's offshore waters and one for inshore, telling the
// strongest warning in effect and what follows it: "Gale Warning / Until Tue 6:00 PM, then Small Craft Advisory until Wed 3:00 AM".
// After hours with no warning, the next one gives its start too. Whatever that line doesn't name (a watch, fog, a warning a stronger one
// covers the whole time) follows with its own times, so nothing hides behind a count.
// NWS calls every warning a warning: a storm outranks a gale here, and a gale outranks hazardous seas.
const warnForce = a => { const e = a.event;
  if (a.rank < 3) return /small craft|brisk/i.test(e) ? 4 : a.rank;
  return /tsunami|hurricane|typhoon/i.test(e) ? 9 : /(^|tropical )storm/i.test(e) ? 8 : /gale/i.test(e) ? 7 : /special marine/i.test(e) ? 6.5 : /seas/i.test(e) ? 6 : 5; };
function areaBanner(area, rows, now) {   // { area, rank, warn, unsure, title, detail } or null
  if (!rows.length) return null;
  const at = t => `${fmtWkd.format(t)}${Math.abs(t - now) > 6 * 864e5 ? ` ${fmtMonDay.format(t)},` : ''} ${fmtClock.format(t)}`, cap = t => t[0].toUpperCase() + t.slice(1);
  const list = rows.map(a => { const late = endUnverified(a, now), known = Number.isFinite(a.ends);
    return { a, event: a.event, force: warnForce(a), late, from: Number.isFinite(a.onset) ? a.onset : -Infinity, to: late || !known ? Infinity : a.ends,   // Infinity: nobody knows when it ends
      marks: [warningOld(a, now) ? 'Last known' : '', Safety.possible(a) ? 'May apply' : '', a.limitedArea ? 'Exact area not checked' : ''].filter(Boolean),
      until: late ? `was due to end ${at(a.ends)}, end not confirmed` : known ? `until ${at(a.ends)}` : 'end time unknown' }; });
  const same = list.every(x => x.marks.join() === list[0].marks.join()) ? list[0].marks : null;   // every one has the same doubt: said once, at the front; else each carries its own
  const name = x => x.event + (same || !x.marks.length ? '' : ` (${x.marks.join(', ').toLowerCase()})`), key = x => name(x);
  const own = x => !Number.isFinite(x.from) ? `start time unknown, ${x.until}` : x.from <= now + 60e3 ? x.until : `from ${at(x.from)}${x.until.startsWith('until') ? ' ' : ', '}${x.until}`;
  const say = (n, w) => `${n}${/^(until|from)/.test(w) ? ' ' : ', '}${w}`;
  const aside = x => x.a.rank < 3 && !/small craft|brisk/i.test(x.event), main = list.some(x => !aside(x)) ? list.filter(x => !aside(x)) : list;
  // Hour by hour only where one warning really takes over from another: wind warnings, or ones that don't overlap, all equally sure and with known times.
  // Anything else is listed, each with its own times: a warning that may not apply, or has no known end, never ends one that's certain, and seas,
  // squalls and fog don't stop because the wind has a warning of its own.
  const wind = x => /hurricane|typhoon|storm|gale|small craft|brisk/i.test(x.event), over = (p, q) => p.from < q.to - 60e3 && q.from < p.to - 60e3;
  const chain = main.length === 1 || main.every((p, i) => !aside(p) && Number.isFinite(p.from) && Number.isFinite(p.to) && p.marks.join() === main[0].marks.join()
    && main.slice(i + 1).every(q => p.event === q.event || (wind(p) && wind(q)) || !over(p, q)));
  let lead, text, rest, later;
  if (chain) {   // the strongest at each moment, in stretches: { x (the last one holding it), from, to }
    const edges = [...new Set([now, ...main.flatMap(x => [x.from, x.to])])].filter(t => t >= now && Number.isFinite(t)).sort((p, q) => p - q), runs = [];
    edges.forEach((t, i) => {   // (a minute's gap or overlap between two warnings is none; one in its last minute is still in effect)
      const x = main.filter(m => m.from <= t + 60e3 && m.to > t + (i ? 60e3 : 0)).sort((p, q) => q.force - p.force || q.to - p.to)[0], last = runs[runs.length - 1];
      if (!x) return; const to = i + 1 < edges.length ? edges[i + 1] : Infinity;
      if (last && last.to >= t && key(last.x) === key(x)) { last.to = to; last.x = x; } else runs.push({ x, from: t, to });
    });
    if (!runs.length) return null;
    const ends = r => Number.isFinite(r.to) ? `until ${at(r.to)}` : r.x.until, times = r => `from ${at(r.from)}${Number.isFinite(r.to) ? ' ' : ', '}${ends(r)}`;
    lead = runs[0].x; text = main.length === 1 ? own(lead) : runs[0].from > now ? times(runs[0]) : ends(runs[0]); later = runs.slice(1).map(r => r.x);
    runs.slice(1).forEach((r, i) => { text += `, then ${say(name(r.x), r.from > runs[i].to ? times(r) : ends(r))}`; });
    rest = list.filter(x => !runs.some(r => key(r.x) === key(x) && r.from < x.to && x.from < r.to));
  } else {
    const on = x => x.from <= now + 60e3, order = main.slice().sort((p, q) => on(q) - on(p) || (on(p) ? q.force - p.force || p.marks.length - q.marks.length : p.from - q.from || q.force - p.force));
    lead = order[0]; text = own(lead); rest = list.filter(x => x !== lead); later = rest.filter(x => !on(x));
  }
  const extra = new Set(rest.sort((p, q) => q.force - p.force || p.from - q.from).map(x => say(name(x), own(x)))); extra.delete(say(name(lead), own(lead)));
  for (const t of extra) text += `. Also ${t}`;
  const next = later.sort((p, q) => q.force - p.force)[0], rank = Math.max(...rows.map(a => a.rank));
  return { area, rank, force: Math.max(...list.map(x => x.force)), warn: rank > 2, unsure: lead.marks.length > 0, title: `${area}: ${name(lead)}${next && next.force > lead.force ? `, ${name(next)} later` : ''}`,
    detail: `${same && same.length ? `${same.join(' · ')} · ` : ''}${cap(text)}` };
}
function areaBanners(now = Date.now()) {
  const [inner, outer] = portZones(), live = ALERTS.filter(a => mineAlert(a) && showBulletin(a, now)), inZone = z => (z ? live.filter(a => a.zones.includes(z)) : []);
  return [areaBanner('Offshore', inZone(outer), now), areaBanner('Inshore', inZone(inner), now), areaBanner('Area unknown', live.filter(a => !a.zones.length), now)]
    .filter(Boolean).sort((a, b) => b.force - a.force);
}
function harborAlert() {   // the worst warning in this harbor's waters now or within 12 hours
  const now = Date.now(), pz = portZones();
  const a = ALERTS.filter(x => mineAlert(x) && (!Number.isFinite(x.onset) || x.onset < now + 12 * 3600e3) && showBulletin(x,now)).sort((x, y) => y.rank - x.rank || (x.onset > now + 60e3) - (y.onset > now + 60e3) || warnForce(y) - warnForce(x) || x.onset - y.onset)[0];   // of equal ones, first what's in effect now
  if (!a) return null;
  return { ...a, waters:warningWaters(a), overdue:endUnverified(a,now), label: (warningOld(a,now)?"Last known · ":"")+(Safety.possible(a)?"May apply · ":"")+`${sentence(a.event)}${!a.zones.length ? ' · area unknown' : a.zones.includes(pz[0]) ? '' : ' offshore'}${a.onset > now + 60e3 ? ` from ${laDay(new Date(a.onset)) !== laDay(new Date(now)) ? fmtWkd.format(a.onset) + ' ' : ''}${fmtClock.format(a.onset)}` : ''}` };
}
// v0.36 (Kyle, Dec 13, 11:59 AM): when a warning or advisory for the harbor's inshore zone is in effect now, Home's Wind cell leads with
// the alert's own wind range, read word for word from its WHAT text: the direction word, the first "x to y kt" (the alert's lead, before
// any "becoming"), and "gusts up to z kt" in the same sentence. Text without a readable range gives nothing: never a guessed number.
const DIR_AB = { north: 'N', northeast: 'NE', east: 'E', southeast: 'SE', south: 'S', southwest: 'SW', west: 'W', northwest: 'NW' };
const DIR_RE = 'north|south|east|west|northeast|northwest|southeast|southwest';
function windRange(t) {
  const m = new RegExp(`\\b(?:((?:${DIR_RE})(?:\\s+to\\s+(?:${DIR_RE}))?)\\s+)?(?:[a-z]+\\s+)?winds?\\s+(\\d{1,3})\\s+to\\s+(\\d{1,3})\\s*kt\\b`, 'i').exec(String(t || ''));
  if (!m) return null; const lo = +m[2], hi = +m[3]; if (!(lo < hi && hi <= 150)) return null;
  const dir = m[1] ? m[1].toLowerCase().split(/\s+to\s+/).map(w => DIR_AB[w]).join('-') : '';
  const rest = String(t).slice(m.index + m[0].length).split(/\.|\bbecoming\b/i)[0], g = /gusts?\s+(?:up\s+)?to\s+(\d{1,3})\s*kt/i.exec(rest);
  return { dir, lo, hi, gust: g && +g[1] > hi ? +g[1] : null };
}
function harborWindAlert() {   // { event, dir, lo, hi, gust } or null: only from warnings read in the last 30 minutes, in effect now, for the inshore zone
  const now = Date.now(), pz = portZones()[0]; if (!pz || !alertsAt || now - alertsAt > 30 * 60e3) return null;
  const list = ALERTS.filter(a => !warningOld(a,now) && !Safety.possible(a) && a.zones.includes(pz) && a.onset <= now && a.ends > now && /Warning|Advisory/i.test(a.event)).sort((x, y) => y.rank - x.rank || x.onset - y.onset);
  for (const a of list) { const r = windRange(a.what); if (r) return { event: sentence(a.event), ...r }; }
  return null;
}
// ---------- honest freshness: how old the temperatures are, and the data build's "Heads up" lines (pipeline/heads.py) ----------
// Every screen takes the temperatures' day and age from here (spec: Tester fixes 1). The age is in calendar days in San Diego from the
// newest satellite look (tempsDay), never from the build or the download: a chart built an hour ago on a three-day-old look is 3 days old.
//   old   from before yesterday, the blend alone, or a copy the phone hasn't been able to compare with the published one for a day: marked
//   late  3 days old or more, or that same unchecked copy: said first, with why. (2 days is an ordinary wait for NOAA's sharp map.)
// chartOkAt: when the site itself last answered with its newest chart. A copy kept on the phone (sw.js marks it) doesn't count, so the phone
// can't tell whether a newer one is out: only then is "Update with a signal" any help.
let chartOkAt = 0;
const chartFrom = r => r.json().then(j => { if (r.ok && r.headers.get('X-SFC-Saved') == null) chartOkAt = Date.now(); return j; });   // (only a whole chart counts)
const chartNewest = () => chartOkAt > 0 && Date.now() - chartOkAt < 3 * 36e5 && navigator.onLine !== false;
const daysSince = day => Math.round((Date.parse(`${laDay(new Date())}T12:00:00Z`) - Date.parse(`${day}T12:00:00Z`)) / 864e5);   // day: "2026-12-19"
const daysOld = n => (n < 1 ? 'today' : `${nOf(n, 'day')} old`);
function tempsLook() {   // { day: "2026-12-19", days: 3, aged (its label says the age), old, late, words: "Dec 19, 3 days old", why } or null with no chart
  if (!D) return null;
  const built = Date.parse(D.built), day = tempsDay() || (Number.isFinite(built) ? laDay(new Date(built)) : null); if (!day) return null;
  const days = Math.max(0, daysSince(day)), newest = chartNewest(), unchecked = !newest && Number.isFinite(built) && Date.now() - built > 864e5;
  // NOAA is only behind when our own builds are running and got what NOAA has: a build that failed has its own line, one that never ran is said, and so is a download that failed
  const late = days >= 3 || unchecked, heads = Array.isArray(D.heads) ? D.heads.map(String) : [], failed = /couldn’t be built/.test(heads[0] || ''), missed = heads.some(x => /^The sharp satellite.*didn’t download/.test(x));
  const why = !late ? '' : !newest ? `${navigator.onLine === false ? 'Your phone is offline, so it can’t check for a newer chart.' : 'This phone couldn’t check for a newer chart.'} Update with a signal.`
    : failed ? '' : Number.isFinite(built) && Date.now() - built > 12 * 36e5 ? `A newer chart hasn’t been made since ${fmtStamp.format(built)}.` : tempsBlend() ? 'This is the newest chart there is.'
    : missed ? 'The last satellite download from NOAA failed, so the app can’t tell if there’s a newer look.' : 'NOAA’s satellite feed is behind, and this is the newest look the app has from it.';
  return { day, days, late, aged: days >= 2 || (unchecked && days > 0), old: days >= 2 || unchecked || tempsBlend(), words: `${lab(day)}, ${daysOld(days)}`, why };
}
function headsList() {
  const out = [], t = tempsLook();
  if (t && t.late) out.push(`Water temperatures are from ${t.words}.${t.why ? ` ${t.why}` : ''}`);
  if (D && Array.isArray(D.heads)) for (const x of D.heads) if (x) out.push(String(x));
  return out;
}
function renderHeads() {
  const box = $('#headsBox'), list = headsList(); if (!box) return;
  box.hidden = !list.length;
  box.innerHTML = list.length ? `<div class="al adv"><strong><i class="ic ic-alert" aria-hidden="true"></i> Heads up</strong>${list.map(x => `<br>${esc(x)}`).join('')}</div>` : '';
}
function paintStamp() {
  // a hurricane near what's on screen outranks the home harbor's advisories, but not a warning for the harbor itself
  const hw = harborAlert(), hs = STORMS.length && !(hw && hw.rank > 2) ? stormHit() : null, hit = hs ? null : hw, t = tempsLook(), old = !hit && !hs && !!t && t.late;
  const el = $('#stamp');
  el.classList.toggle('warn', (!!hit && hit.rank > 2) || !!hs); el.classList.toggle('adv', (!!hit && hit.rank <= 2) || old);
  if (hit) { setIc(el, `⚠️ ${hit.label}`); el.setAttribute('aria-label', `${hit.label}. Open today’s conditions.`); }
  else if (hs) { setIc(el, `🌀 ${stormTitle(hs)}${hs.kt != null ? ` · ${hs.kt} kt` : ''}`); el.setAttribute('aria-label', `${stormLine(hs)}. Open today’s conditions.`); }
  else if (old) { setIc(el, `⚠️ ${tempsLabel()}`); el.setAttribute('aria-label', `Water temperatures are from ${t.words}. Open today’s conditions for why.`); }
  else { if (stampTxt) el.textContent = `${tempsLabel()}${t && t.aged ? '' : ` · ${stampTxt}`}`; el.setAttribute('aria-label', 'Today’s conditions'); }
  renderHeads(); homeHook('draw');
}
function renderAlerts() {
  // Dec 14 review (item 1): only the warnings for the home port's own two zones, each naming only those waters (the Trip plan still reads every zone it crosses)
  const now = Date.now(), pz = portZones(), list = ALERTS.filter(a => showBulletin(a,now) && (mineAlert(a)||!a.zones.length)).sort((a, b) => b.rank - a.rank || a.onset - b.onset);
  const when = a => warningTime(a)+' · '+severityText(a);
  const unchecked = alertsTried && (alertDamage || partialAlerts || alertsFailed || now - alertsAt > 30 * 60e3);   // v0.18.4: "no warnings" and "couldn't check" must not look the same
  const uncheckedHtml = unchecked ? `<div class="al adv"><strong><i class="ic ic-alert" aria-hidden="true"></i> Marine warnings ${alertsAt ? `not checked since ${esc(fmtStamp.format(alertsAt))}` : 'couldn’t be checked'}</strong><br>${alertDamage&&!alertsFailed?'Incomplete National Weather Service bulletin.':'No answer from the National Weather Service.'} <a href="https://forecast.weather.gov/shmrn.php?mz=${(portZones()[0] || 'PZZ740').toLowerCase()}" target="_blank" rel="noopener noreferrer">NWS marine forecast</a></div>` : '';
  const stormNote = stormsState ? `<div class="al adv"><strong><i class="ic ic-alert" aria-hidden="true"></i> Storm tracks ${stormsState === 'old' ? `not updated since ${esc(fmtStamp.format(stormsBuilt))}` : 'couldn’t be checked'}</strong><br>For tropical storms off Baja, see the <a href="https://www.nhc.noaa.gov/" target="_blank" rel="noopener noreferrer">National Hurricane Center</a>.</div>` : '';
  $('#alertBox').innerHTML = stormsHtml() + stormNote + uncheckedHtml + [false,true].map(maybe=>{const group=list.filter(a=>Boolean(endUnverified(a,now)||Safety.possible(a))===maybe);return group.length?(maybe?"<h4>Possible warnings</h4>":"<h4>Matches</h4>")+group.map(a => `<div class="al ${a.rank > 2 ? 'warn' : 'adv'}"><strong><i class="ic ic-alert" aria-hidden="true"></i> ${esc((warningOld(a,now)?'Last known · ':'')+(Safety.possible(a)?'May apply · ':'')+a.event)}</strong> <span class="when">${esc(when(a))}</span>
    <br><span class="where">${esc((a.zones.filter(z => pz.includes(z)).map(z => MZ[z]).join('; ') || 'Area unknown') + (a.limitedArea?' · Exact area not checked':''))}</span>${a.what ? `<br>${esc(a.what)}` : ''}</div>`).join(''):""}).join("")
    + (list.length ? `<p class="fine">National Weather Service marine warnings, checked every 10 minutes. <a href="https://forecast.weather.gov/shmrn.php?mz=${(portZones()[0] || 'PZZ740').toLowerCase()}" target="_blank" rel="noopener noreferrer">NWS marine forecast</a></p>` : '');
  const mxp = SP.ports[S.port], mx = !!(mxp && mxp.mx);
  if (mx) $('#alertBox').insertAdjacentHTML('afterbegin', '<div class="al adv mxline"><strong><i class="ic ic-flag" aria-hidden="true"></i> Mexican waters</strong><br>A Mexican fishing license and boat permit are needed.</div>');
  $('#alertBox').hidden = !list.length && !STORMS.length && !mx && !unchecked && !stormsState;
  paintStamp();
}

// the NWS marine forecast text for the harbor's inshore and offshore zones (what you'd hear on the VHF weather channel)
const MF = {}; let mfPick = 0;
// an NWS issue time as shown (Dec 15 review: "issued Tue 12:10 PM" at 8:40 AM; the feed had labeled 12:10 AM as PM). A time an hour or more
// after the time it was fetched (the correction follows the fetch time, so a saved copy reads the same all day; the grid's update time gets none), labeled PM (the slip only turns AM into PM), that is in the past 12 hours earlier is that slip, and is shown 12 hours earlier;
// anything else is shown as given
const issuedMs = (v, ref) => { const t = Date.parse(v), now = ref === undefined ? Date.now() : ref; return now != null && Number.isFinite(now) && Number.isFinite(t) && t - now >= 36e5 && t - 12 * 36e5 <= now && /T(1[2-9]|2\d):/.test(String(v)) ? t - 12 * 36e5 : t; };
async function loadMarine(force) {
  await Promise.all(portZones().map(async z => {
    const c = store.get(`mf.${z}`, null);
    if (c && !force && Date.now() - c.at < 30 * 60e3) { MF[z] = c; return; }
    try {
      const p = (await getJSON(`https://api.weather.gov/zones/coastal/${z}/forecast`, NWS_H)).properties || {};
      if (!(p.periods || []).length) throw new Error('no periods');
      MF[z] = { at: Date.now(), updated: p.updated, periods: p.periods.slice(0, 6).map(x => [String(x.name || ''), String(x.detailedForecast || '')]) };
      store.set(`mf.${z}`, MF[z]);
    } catch (e) { if (c) MF[z] = { ...c, stale: true }; }
  }));
  renderMarine();
}
function renderMarine() {
  const zones = portZones(), z = zones[mfPick] || zones[0], f = MF[z], el = $('#mfText');
  $('#mfZone').hidden = !zones.length;
  if (!zones.length) { el.innerHTML = '<p class="fine">The NWS writes no zone forecast for Mexican waters. The wind and seas above are the National Hurricane Center’s offshore forecast.</p>'; return; }
  $$('#mfZone button').forEach(b => b.classList.toggle('on', +b.dataset.z === mfPick));
  if (!f) { el.innerHTML = `<p class="fine">${navigator.onLine === false ? 'The NWS marine forecast needs a connection.' : 'Loading the NWS marine forecast…'}</p>`; return; }
  el.innerHTML = f.periods.slice(0, 4).map(([n, t]) => { const [main, wave] = t.split(/Wave Detail:/i);
    return `<p><b>${esc(n)}:</b> ${esc(main.trim())}${wave ? `<br><span class="fine">Wave detail: ${esc(wave.trim())}</span>` : ''}</p>`; }).join('')
    + `<p class="fine">${esc(MZ[z])} (${z}), issued ${f.updated && Number.isFinite(issuedMs(f.updated, f.at)) ? esc(fmtStamp.format(new Date(issuedMs(f.updated, f.at)))) : '—'}${f.stale ? ' · saved copy, no connection' : ''}. <a href="https://forecast.weather.gov/shmrn.php?mz=${z.toLowerCase()}" target="_blank" rel="noopener noreferrer">Full forecast</a></p>`;
}
$('#mfZone').onclick = e => { const b = e.target.closest('button[data-z]'); if (!b) return; mfPick = +b.dataset.z; renderMarine(); };

// live wind from airport, navy and pier stations that report around the clock (buoys come from data/now.json)
const LIVE_ST = [['KNZY', 'North Island, Point Loma', 32.6908, -117.2089, 'nws'], ['9410230', 'Scripps Pier, La Jolla', 32.8669, -117.2571, 'nos'],
  ['KOKB', 'Oceanside airport', 33.2181, -117.3514, 'nws'], ['9410665', 'Long Beach, Pier J', 33.733, -118.1857, 'nos'],
  ['9410840', 'Santa Monica Pier', 34.0083, -118.5, 'nos'], ['KAVX', 'Catalina airport, 1,580 ft up', 33.4042, -118.4146, 'nws'],
  ['KNUC', 'San Clemente Island', 33.0218, -118.5827, 'nws'], ['KNSI', 'San Nicolas Island', 33.2338, -119.4559, 'nws'],
  ['9411340', 'Santa Barbara harbor', 34.4046, -119.6925, 'nos'], ['KSBA', 'Santa Barbara airport', 34.4261, -119.8436, 'nws'], ['KOXR', 'Oxnard airport', 34.2006, -119.2031, 'nws']];   // v0.18.2: up the coast
let LIVE = [], liveAt = 0, liveBusy = null;
const val = o => o && o.value != null && !/^[XQB]$/.test(o.qualityControl || '') ? o.value : null;   // skip readings NWS quality control rejected or questioned
async function liveObs([id, name, lat, lon, src]) {
  try {
    if (src === 'nws') {
      const p = (await getJSON(`https://api.weather.gov/stations/${id}/observations/latest`, NWS_H)).properties, kmh = val(p.windSpeed);
      if (kmh == null) return null;
      return { id, name, lat, lon, live: true, t: Date.parse(p.timestamp), kn: kmh / 1.852, dir: val(p.windDirection), gust: val(p.windGust) != null ? val(p.windGust) / 1.852 : null,
        visMi: val(p.visibility) != null ? val(p.visibility) / 1609.34 : null, sky: p.textDescription || '' };
    }
    const d = ((await getJSON(`${CFG.tideApi}?station=${id}&product=wind&date=latest&units=english&time_zone=gmt&format=json&application=SoCalFishCharts`)).data || [])[0];
    if (!d || d.s === '' || d.s == null || /1/.test(d.f || '')) return null;   // CO-OPS flags: limit or rate-of-change exceeded
    return { id, name, lat, lon, live: true, t: Date.parse(d.t.replace(' ', 'T') + 'Z'), kn: +d.s, dir: d.d === '' ? null : +d.d, gust: d.g === '' || d.g == null ? null : +d.g };
  } catch (e) { return null; }
}
function loadLive(force) {
  if (liveBusy) return liveBusy;
  if (!force && LIVE.length && Date.now() - liveAt < 10 * 60e3) return Promise.resolve();
  liveBusy = Promise.all(LIVE_ST.map(liveObs)).then(got => {
    const ok = got.filter(o => o && Number.isFinite(o.t) && Number.isFinite(o.kn) && o.kn >= 0 && o.kn <= 80 && Date.now() - o.t < 4 * 3600e3);
    for (const o of ok) if (o.gust != null && (o.gust < o.kn || o.gust > 100)) o.gust = null;
    if (ok.length) { LIVE = ok; liveAt = Date.now(); }
  }).finally(() => { liveBusy = null; renderNow(); drawWx(); });
  return liveBusy;
}
const wcls = kn => kn == null ? '' : kn < 10 ? 'w0' : kn < 15 ? 'w1' : kn < 20 ? 'w2' : 'w3';
const windArrow = d => d == null ? '' : `<svg viewBox="0 0 12 12" style="transform:rotate(${(d + 180) % 360}deg)" aria-hidden="true"><path d="M6 1v9M2.6 4.4 6 1l3.4 3.4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>`;
const windTxt = o => o.kn < 1 ? 'Calm' : `${Math.round(o.kn)} kn${o.dir != null ? ` from ${fromDir(o.dir)}` : ''}${o.gust != null && o.gust > o.kn + 2 ? `, gusts ${Math.round(o.gust)}` : ''}`;
const ageTxt = t => { const m = Math.round((Date.now() - t) / 6e4); return `${fmtClock.format(t)}${m > 90 ? ` (${Math.round(m / 60)} h old)` : ''}`; };

// map layer: wind arrows (live stations and buoys) and sea heights (buoys)
const wxL = L.layerGroup();
function drawWx() {
  wxL.clearLayers(); if (!wxLiveOn()) return;
  const pts = LIVE.map(o => ({ ...o }));
  if (NOW) for (const s of NOW.stations) {
    const near = pts.find(p => p.live && map.distance([s.lat, s.lon], [p.lat, p.lon]) < 3 * 1852);
    if (near) { if (s.waveFt != null && near.waveFt == null) Object.assign(near, { waveFt: s.waveFt, waveS: s.waveS }); continue; }
    if (s.windKn == null && (s.waveFt == null || map.getZoom() < 10)) continue;   // wave-only buoys crowd the coast when zoomed out
    const t = Date.parse(String(s.windT || s.waveT || '').replace('Z', ':00Z'));
    pts.push({ id: s.id, name: s.name, lat: s.lat, lon: s.lon, t, kn: s.windKn, dir: s.windDir, gust: s.gustKn, waveFt: s.waveFt, waveS: s.waveS, waveDir: s.waveDir });
  }
  // a buoy that also wears a water-temperature tag: the wind and seas label sits beside the tag instead of on top of it
  // (matched on screen, so a pier station a short way from a buoy pairs up with it when zoomed out and parts from it close in)
  const tags = D && S.buoys && S.mode !== 'wind' ? D.buoys.filter(b => b.f24 != null).map(b => ({ b, pt: map.latLngToContainerPoint([b.lat, b.lon]), n: 0 })) : [];
  for (const p of pts) {
    const calm = p.kn != null && p.kn < 1, at = map.latLngToContainerPoint([p.lat, p.lon]);
    const hit = tags.find(g => g.n < 2 && Math.abs(g.pt.x - at.x) < 44 && Math.abs(g.pt.y - at.y) < 20), tag = hit ? hit.b : null, left = hit ? hit.n++ > 0 : false;
    const html = `<div class="wxm${p.live ? '' : ' buoy'}${tag ? (left ? ' side l' : ' side') : ''}">${p.kn != null ? `<b class="${calm ? 'w0' : wcls(p.kn)}">${calm ? 'calm' : windArrow(p.dir) + Math.round(p.kn)}</b>` : ''}${p.waveFt != null ? `<i>${p.waveFt.toFixed(0)}′</i>` : ''}</div>`;
    const m = L.marker(tag ? [tag.lat, tag.lon] : [p.lat, p.lon], { pane: 'marks', icon: L.divIcon({ className: 'wxicon', html, iconSize: [0, 0] }), keyboard: false, title: p.name });
    m.on('click', e => { L.DomEvent.stopPropagation(e);
      toast(`${p.name}: ${p.kn != null ? windTxt(p) : 'no wind sensor'}${p.waveFt != null ? ` · seas ${p.waveFt.toFixed(1)} ft${p.waveS ? ` @ ${p.waveS} s` : ''}` : ''}${Number.isFinite(p.t) ? ` · ${ageTxt(p.t)}` : ''}${p.live ? '' : ' (buoy)'}`, 6000); });
    wxL.addLayer(m);
  }
}
map.on('zoomend', () => { if (wxLiveOn()) drawWx(); });
let satHint = false;
map.on('zoomend', () => { if (S.mode === 'sat' && map.getZoom() < 10 && !satHint) { satHint = true; toast('Zoom in to see the satellite photos.', 3000, 'under'); } });

// ---------- Wind mode: the NWS gridded forecast of wind, gusts, seas and rain for 5 days (data/wind.json, rebuilt every 2 hours) ----------
// A grid every 1/8° over the whole map, one character per point per frame (pipeline/wind.py). Colors go over water only;
// arrows point where the wind blows. The live station and buoy readings show on top while the slider is at "now".
let W = null, wxF = null, wxPlayT = null;
const wxMasks = new Map();
const WCH = (() => { const m = new Uint8Array(128).fill(255); let v = 0; for (let c = 35; c < 127; c++) if (c !== 92) m[c] = v++; return m; })();
const WSC = { s: 1, g: 1, w: .5, r: 2, d: 4, x: 1, p: .5, q: 4 };   // stored steps to knots, feet, percent, degrees, seconds (p: wave period; q: wave direction)
const WIND_STOPS = [[0, '#3fbf8a'], [9.5, '#a3dc4a'], [10, '#f2c94c'], [14.5, '#f5ad2f'], [15, '#ff8c2b'], [19.5, '#ff6b2c'], [20, '#e8344e'], [27, '#b51f7a'], [34, '#6b2bb8'], [40, '#4a1f8f']];
// color-blind safe (plasma, light to dark as it gets rougher): the same steps at 10, 15 and 20 kn, told apart by lightness too
const WIND_STOPS_V = [[0, '#f4ed27'], [9.5, '#fbd724'], [10, '#fca636'], [14.5, '#f79143'], [15, '#e56a5d'], [19.5, '#d9586a'], [20, '#bf3984'], [27, '#9613a1'], [34, '#6300a7'], [40, '#38049a']];
const SEAS_STOPS = [[0, '#8fd6ff'], [1.9, '#7ccaf5'], [2, '#3fbf8a'], [3.9, '#a3dc4a'], [4, '#f2c94c'], [5.9, '#f5ad2f'], [6, '#ff8c2b'], [7.9, '#ff6b2c'], [8, '#e8344e'], [12, '#b51f7a'], [16, '#6b2bb8']];
const SEAS_STOPS_V = [[0, '#f4ed27'], [1.9, '#f9dc24'], [2, '#feb72d'], [3.9, '#fca338'], [4, '#f2844b'], [5.9, '#ea7457'], [6, '#d9586a'], [7.9, '#cd4a76'], [8, '#b6308b'], [12, '#8808a6'], [16, '#4903a0']];
const WXV = {
  wind: { k: 's', title: 'Wind, knots', top: 40, stops: WIND_STOPS, ticks: [[0, '0'], [10, '10'], [15, '15'], [20, '20'], [27, '27'], [34, '34+']], alpha: () => .7 },
  gust: { k: 'g', title: 'Gusts, knots', top: 40, stops: WIND_STOPS, ticks: [[0, '0'], [10, '10'], [15, '15'], [20, '20'], [27, '27'], [34, '34+']], alpha: () => .7 },
  seas: { k: 'w', title: 'Seas (wave height), feet', top: 16, stops: SEAS_STOPS,
    ticks: [[0, '0'], [2, '2'], [4, '4'], [6, '6'], [8, '8'], [12, '12+']], alpha: () => .7 },
  rain: { k: 'r', title: 'Chance of rain (12 h)', top: 100, stops: [[0, '#9bd2ff'], [20, '#8cc8ff'], [40, '#4a90e2'], [60, '#2f5fd0'], [80, '#6b2bb8'], [100, '#4b1a8a']],
    ticks: [[10, '10'], [30, '30'], [50, '50'], [70, '70'], [90, '90%']], alpha: v => v < 10 ? 0 : v < 30 ? .25 + (v - 10) * .015 : .6 },
};
function wxLuts() {   // a 256-step color table and a matching CSS bar for the legend (Classic or color-blind safe colors)
  WXV.wind.stops = WXV.gust.stops = S.cvd ? WIND_STOPS_V : WIND_STOPS; WXV.seas.stops = S.cvd ? SEAS_STOPS_V : SEAS_STOPS;
  for (const V of Object.values(WXV)) {
    V.lut = ramp(V.stops.map(([v, c]) => [v / V.top, hex(c)]));
    V.alut = new Float32Array(256); for (let k = 0; k < 256; k++) V.alut[k] = V.alpha(k / 255 * V.top);
    V.css = `linear-gradient(90deg, ${V.stops.map(([v, c]) => `${c} ${(v / V.top * 100).toFixed(1)}%`).join(',')})`;
  }
}
wxLuts();
const WNB = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [-1, 1], [1, -1], [-1, -1]];
// The file holds two grids: W, every 1/8° over the chart (NWS), and W.far, every 1/4° from 30° N down past Cabo (wind.py: the
// NWS's offshore grids, which in Mexican waters are the National Hurricane Center's). Each function takes the grid (W unless
// given); W.far keeps its own frame times, matched to W's by farF.
function wF(k, f, g = W) {   // field k at frame f, decoded once: 255 = no value
  const key = k + f; let a = g.cache[key]; if (a) return a;
  const s = g[k][f]; a = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); a[i] = c < 128 ? WCH[c] : 255; }
  if (k !== 'x') {   // one grid cell of reach past the forecast's edge (the nearest cell's value), so the color doesn't stop short of the beach
    const nx = g.nx, ny = g.ny, b = a.slice();
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const q = j * nx + i; if (b[q] !== 255) continue;
      for (const [dx, dy] of WNB) { const x = i + dx, y = j + dy; if (x < 0 || y < 0 || x >= nx || y >= ny) continue; const v = b[y * nx + x]; if (v !== 255) { a[q] = v; break; } } }
  }
  return (g.cache[key] = a);
}
function wS(a, x, y, g = W) {   // bilinear at grid position x, y (columns from the west, rows from the south), skipping empty points
  if (!(x >= 0 && y >= 0 && x <= g.nx - 1 && y <= g.ny - 1)) return null;
  const nx = g.nx, i = Math.min(x | 0, nx - 2), j = Math.min(y | 0, g.ny - 2), fx = x - i, fy = y - j, k = j * nx + i;
  const v00 = a[k], v10 = a[k + 1], v01 = a[k + nx], v11 = a[k + nx + 1]; let s = 0, w = 0, ww;
  if (v00 !== 255) { ww = (1 - fx) * (1 - fy); s += v00 * ww; w += ww; }
  if (v10 !== 255) { ww = fx * (1 - fy); s += v10 * ww; w += ww; }
  if (v01 !== 255) { ww = (1 - fx) * fy; s += v01 * ww; w += ww; }
  if (v11 !== 255) { ww = fx * fy; s += v11 * ww; w += ww; }
  return w > .3 ? s / w : null;
}
function wxVec(f, x, y, g = W) {   // wind as a vector (knots toward east and north), averaged so direction swings don't cancel speed
  if (!(x >= 0 && y >= 0 && x <= g.nx - 1 && y <= g.ny - 1)) return null;
  const SS = wF('s', f, g), DD = wF('d', f, g), nx = g.nx, i = Math.min(x | 0, nx - 2), j = Math.min(y | 0, g.ny - 2), fx = x - i, fy = y - j, k = j * nx + i;
  let u = 0, v = 0, sp = 0, w = 0;
  for (const [kk, ww] of [[k, (1 - fx) * (1 - fy)], [k + 1, fx * (1 - fy)], [k + nx, (1 - fx) * fy], [k + nx + 1, fx * fy]]) {
    const s = SS[kk], d = DD[kk]; if (s === 255 || d === 255 || ww <= 0) continue;
    const r = d * 4 * Math.PI / 180; u -= s * Math.sin(r) * ww; v -= s * Math.cos(r) * ww; sp += s * ww; w += ww;
  }
  return w > .3 ? { u: u / w, v: v / w, kt: sp / w } : null;
}
const wxXY = (lat, lon, g = W) => [(lon - g.lon0) / g.res, (lat - g.lat0) / g.res];
// the Baja grid's frame for W's frame f: the same hour (within 2), or -1
function farF(f) {
  const F = W && W.far; if (!F || !F.T || W.T[f] == null) return -1; const t = W.T[f]; let b = -1, d = 72e5;
  for (let i = 0; i < F.T.length; i++) { const e = Math.abs(F.T[i] - t); if (e <= d) { d = e; b = i; } }
  return b;
}
function wxPoint(ll, f) {   // everything the forecast has for one place and time
  if (!W) return null;
  let g = W, ff = f, [x, y] = wxXY(ll.lat, ll.lng), vec = wxVec(f, x, y);
  if (!vec && W.far) { ff = farF(f); if (ff < 0) return null; g = W.far; [x, y] = wxXY(ll.lat, ll.lng, g); vec = wxVec(ff, x, y, g); }   // Baja
  if (!vec) return null;
  const gu = wS(wF('g', ff, g), x, y, g), w = wS(wF('w', ff, g), x, y, g), r = g.r ? wS(wF('r', ff, g), x, y, g) : null;
  const xi = Math.round(x), yi = Math.round(y), xc = g.x ? wF('x', ff, g)[yi * g.nx + xi] : 255, code = xc === 255 || xc == null ? 0 : xc;
  const pv = g.p && w != null ? wS(wF('p', ff, g), x, y, g) : null, qc = g.q && w != null ? wF('q', ff, g)[yi * g.nx + xi] : 255;   // wave period and direction (WaveWatch III)
  return { kt: vec.kt, dir: (Math.atan2(vec.u, vec.v) * 180 / Math.PI + 540) % 360, gust: gu, seas: w == null ? null : w * WSC.w,
    per: pv == null ? null : pv * WSC.p, pdir: qc === 255 || qc == null ? null : qc * WSC.q,
    rain: r == null ? null : Math.round(r * WSC.r / 10) * 10, fog: code & 3, storm: !!(code & 4), far: g !== W };
}
// "4 ft at 9 s from W": height from the NWS, period and direction from the wave model; short steep seas get a word of warning
function seasTxt(p, withFt = true) {
  if (p.seas == null) return null;
  const h = p.seas < 1 ? 'under 1' : p.seas.toFixed(p.seas < 3 ? 1 : 0), steep = p.per != null && p.per < 7 && p.seas >= 3;
  return `${h}${withFt ? ' ft' : ''}${p.per != null ? ` at ${Math.round(p.per)} s` : ''}${p.pdir != null ? ` from ${fromDir(p.pdir)}` : ''}${steep ? ' (short and steep)' : ''}`;
}
const wxNowIdx = () => { if (!W) return 0; const now = Date.now(); let b = 0; W.T.forEach((t, i) => { if (Math.abs(t - now) < Math.abs(W.T[b] - now)) b = i; }); return b; };
const wxFrame = () => !W ? 0 : wxF == null ? wxNowIdx() : Math.min(wxF, W.t.length - 1);
const wxLiveOn = () => S.wind || (S.mode === 'wind' && wxF == null);
const wxWhen = t => { const p = laParts(new Date(t)), h = +p.hour % 24; return `${WEEKDAY[new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 12)).getUTCDay()]} ${(h % 12) || 12} ${h < 12 ? 'AM' : 'PM'}`; };
const mercLat = (py, n) => Math.atan(Math.sinh(Math.PI * (1 - 2 * py / n))) * 180 / Math.PI, mercLon = (px, n) => px / n * 360 - 180;
function wxGrid(lat, lon, f) {   // the grid with a wind forecast here at W's frame f: { g, ff (its frame), x, y }, or null
  let [x, y] = wxXY(lat, lon); if (wxVec(f, x, y)) return { g: W, ff: f, x, y };
  const F = W.far, ff = F ? farF(f) : -1; if (ff < 0) return null;
  [x, y] = wxXY(lat, lon, F); return wxVec(ff, x, y, F) ? { g: F, ff, x, y } : null;
}
function wxMask(lat, lon) {   // 1 over water, 0 on land: the app's depth grid where it reaches, else where the NWS forecasts waves
  const dm = depth ? depth(lat, lon) : null;
  if (dm != null) return dm >= .5 ? 1 : dm > 0 ? dm * 2 : 0;
  if (BT && lat < BT.top && lat >= BT.lat0 && lon >= BT.lon0 && lon <= BT.east) return BT.f(lat, lon) != null ? 1 : 0;   // Baja: NASA's map knows water from land every 2 miles
  const [x, y] = wxXY(lat, lon), f = wS(W.wet, x, y);
  if ((f == null || f < .7) && W.far) { const [x2, y2] = wxXY(lat, lon, W.far), f2 = wS(W.far.wet, x2, y2, W.far); if (f2 != null && f2 > (f || 0)) return Math.max(0, Math.min(1, (f2 - .3) / .4)); }
  return f == null ? 0 : Math.max(0, Math.min(1, (f - .3) / .4));
}
function wArrow(ctx, x, y, u, v, kt) {   // white wind arrow with a dark edge, longer for stronger wind
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  if (kt < 1.5) { ctx.beginPath(); ctx.arc(x, y, 2.6, 0, 7); ctx.fillStyle = '#fff'; ctx.fill(); ctx.lineWidth = 1.5; ctx.strokeStyle = 'rgba(11,34,57,.85)'; ctx.stroke(); return; }
  const m = Math.hypot(u, v) || 1, hx = u / m, hy = -v / m, len = Math.min(30, 13 + kt * .7), h = 7;
  const x0 = x - hx * len / 2, y0 = y - hy * len / 2, x1 = x + hx * len / 2, y1 = y + hy * len / 2;
  const shaft = () => { ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1 - hx * h * .6, y1 - hy * h * .6); };
  const head = () => { ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x1 - hx * h - hy * h * .62, y1 - hy * h + hx * h * .62); ctx.lineTo(x1 - hx * h + hy * h * .62, y1 - hy * h - hx * h * .62); ctx.closePath(); };
  shaft(); ctx.lineWidth = 4.6; ctx.strokeStyle = 'rgba(11,34,57,.85)'; ctx.stroke();
  head(); ctx.lineWidth = 2.8; ctx.stroke(); ctx.fillStyle = '#fff'; ctx.fill();
  shaft(); ctx.lineWidth = 2.2; ctx.strokeStyle = '#fff'; ctx.stroke();
}
function wTick(ctx, x, y, from) {   // a short arrow the way the waves are heading (they come FROM `from`)
  const a = (from + 180) * Math.PI / 180, hx = Math.sin(a), hy = -Math.cos(a), L2 = 7, h = 5;
  const x0 = x - hx * L2, y0 = y - hy * L2, x1 = x + hx * L2, y1 = y + hy * L2;
  const path = () => { ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(x1, y1); ctx.moveTo(x1 - hx * h - hy * h * .7, y1 - hy * h + hx * h * .7); ctx.lineTo(x1, y1); ctx.lineTo(x1 - hx * h + hy * h * .7, y1 - hy * h - hx * h * .7); };
  ctx.lineCap = 'round'; ctx.lineJoin = 'round';
  path(); ctx.lineWidth = 4; ctx.strokeStyle = 'rgba(11,34,57,.85)'; ctx.stroke(); path(); ctx.lineWidth = 1.8; ctx.strokeStyle = '#fff'; ctx.stroke();
}
function wLabel(ctx, x, y, txt) {
  ctx.font = '800 13px system-ui, -apple-system, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round'; ctx.lineWidth = 3.6; ctx.strokeStyle = 'rgba(11,34,57,.9)'; ctx.strokeText(txt, x, y); ctx.fillStyle = '#fff'; ctx.fillText(txt, x, y);
}
// The color field is worked out on a 65 x 65 lattice of points per tile (the lattice shares its edge points with the tiles
// next door, so colors run on without seams) and stretched to the tile's pixels here, then written straight into the tile with
// putImageData. No scratch canvas and no drawImage: Safari can carry out a drawImage after the call returns, so a scratch canvas
// reused by the next tile gave tiles each other's colors or none at all (whole squares of the wind map missing on iPhones).
const WXN = 64, WXM = WXN + 1, wxVal = new Float32Array(WXM * WXM);
function paintWind(t, c) {
  const ctx = t.getContext('2d'); if (!ctx) return; ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, t.width, t.height);
  if (!W || S.mode !== 'wind') return;
  const V = WXV[S.wxv] || WXV.wind, f = wxFrame(), a = wF(V.k, f), n = 256 * 2 ** c.z, ox = c.x * 256, oy = c.y * 256, sc = WSC[V.k], st = 256 / WXN;
  const mk = `${c.z}/${c.x}/${c.y}`; let m = wxMasks.get(mk);
  if (!m) {   // land and water at the lattice points: it never changes, so work it out once
    m = new Uint8Array(WXM * WXM);
    for (let r = 0; r < WXM; r++) { const lat = mercLat(oy + r * st, n); for (let q = 0; q < WXM; q++) m[r * WXM + q] = Math.round(255 * wxMask(lat, mercLon(ox + q * st, n))); }
    wxMasks.set(mk, m); if (wxMasks.size > 400) wxMasks.delete(wxMasks.keys().next().value);
  }
  let some = false;
  const FG = W.far, fr = FG && FG[V.k] ? farF(f) : -1, fa = fr >= 0 ? wF(V.k, fr, FG) : null;   // Baja's grid fills in where the chart's has nothing
  for (let r = 0; r < WXM; r++) {   // the forecast at the lattice points (NaN where there's none)
    const lat = mercLat(oy + r * st, n), y = (lat - W.lat0) / W.res, y2 = fa ? (lat - FG.lat0) / FG.res : 0;
    for (let q = 0; q < WXM; q++) { const k = r * WXM + q; let v = null;
      if (m[k]) { const lon = mercLon(ox + q * st, n); v = wS(a, (lon - W.lon0) / W.res, y); if (v == null && fa) v = wS(fa, (lon - FG.lon0) / FG.res, y2, FG); }
      wxVal[k] = v == null ? NaN : v * sc; if (v != null) some = true; }
  }
  if (some) {
    const Wd = t.width, img = ctx.createImageData(Wd, Wd), px = img.data, lut = V.lut, alut = V.alut, kx = WXN / Wd, top = 255 / V.top;
    for (let yy = 0; yy < Wd; yy++) {
      const fy = (yy + .5) * kx, r0 = Math.min(WXN - 1, fy | 0), ty = fy - r0, i0 = r0 * WXM, i1 = i0 + WXM; let o = yy * Wd * 4;
      for (let xx = 0; xx < Wd; xx++, o += 4) {
        const fx = (xx + .5) * kx, q0 = Math.min(WXN - 1, fx | 0), tx = fx - q0, k0 = i0 + q0, k1 = i1 + q0;
        const w00 = (1 - tx) * (1 - ty), w10 = tx * (1 - ty), w01 = (1 - tx) * ty, w11 = tx * ty;
        const al = m[k0] * w00 + m[k0 + 1] * w10 + m[k1] * w01 + m[k1 + 1] * w11; if (al < 2) continue;
        const v00 = wxVal[k0], v10 = wxVal[k0 + 1], v01 = wxVal[k1], v11 = wxVal[k1 + 1]; let sum = 0, w = 0;
        if (v00 === v00) { sum += v00 * w00; w += w00; } if (v10 === v10) { sum += v10 * w10; w += w10; }   // (NaN isn't equal to itself)
        if (v01 === v01) { sum += v01 * w01; w += w01; } if (v11 === v11) { sum += v11 * w11; w += w11; }
        if (w < .02) continue;
        let li = (sum / w * top + .5) | 0; if (li < 0) li = 0; else if (li > 255) li = 255;
        px[o] = lut[li * 3]; px[o + 1] = lut[li * 3 + 1]; px[o + 2] = lut[li * 3 + 2]; px[o + 3] = al * alut[li];
      }
    }
    ctx.putImageData(img, 0, 0);
  }
  ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
  const arrows = V.k === 's' || V.k === 'g', sp = arrows ? 62 : 110, mg = arrows ? 24 : 36;   // spaced so the colors carry the map; labels reach further past the tile edge (they're wider)
  for (let gy = Math.floor((oy - mg) / sp) * sp; gy <= oy + 256 + mg; gy += sp) {
    const st = (Math.round(gy / sp) & 1) ? sp / 2 : 0;   // every other row shifted half a step
    for (let gx = Math.floor((ox - mg - st) / sp) * sp + st; gx <= ox + 256 + mg; gx += sp) {
      const lat = mercLat(gy, n), lon = mercLon(gx, n); if (wxMask(lat, lon) < .5) continue;
      const h = wxGrid(lat, lon, f); if (!h) continue; const { g, ff, x, y } = h;
      if (arrows) { const vec = wxVec(ff, x, y, g), gu = V.k === 'g' ? wS(wF('g', ff, g), x, y, g) : null; wArrow(ctx, gx - ox, gy - oy, vec.u, vec.v, gu != null ? gu : vec.kt); continue; }
      if (!g[V.k]) continue; const v = wS(wF(V.k, ff, g), x, y, g); if (v == null) continue; const val = v * sc;
      if (V.k === 'w') { const pp = g.p ? wS(wF('p', ff, g), x, y, g) : null, xi = Math.round(x), yi = Math.round(y), qc = g.q ? wF('q', ff, g)[yi * g.nx + xi] : 255;
        wLabel(ctx, gx - ox, gy - oy, pp == null ? `${Math.round(val)}′` : `${Math.round(val)}′ ${Math.round(pp * WSC.p)}s`);
        if (qc !== 255 && qc != null) wTick(ctx, gx - ox, gy - oy - 17, qc * WSC.q); }
      else if (val >= 15) wLabel(ctx, gx - ox, gy - oy, `${Math.round(val / 10) * 10}%`);
    }
  }
}
const WindLayer = L.GridLayer.extend({
  createTile(c) { const t = document.createElement('canvas'); t.width = t.height = 256 * DPR; paintWind(t, c); return t; },
  repaint() { for (const k in this._tiles) { const tl = this._tiles[k]; if (tl && tl.el) paintWind(tl.el, tl.coords); } },
});
const windL = new WindLayer({ pane: 'wind', maxZoom: 17, tileSize: 256, attribution: 'Wind and seas: NWS forecast' });
// iPhones count a canvas's memory until it's garbage-collected, and past a cap new canvases come up blank: whole squares of a
// layer go missing. Emptying each tile's canvas as Leaflet drops it gives that memory back right away.
for (const lyr of [water, depthL, curL, windL, satL, landL, relief]) lyr.on('tileunload', e => { const t = e.tile; if (t && t.getContext) t.width = t.height = 0; });
async function loadWind() {   // true when there's a forecast to show
  let w;
  let saved = false;
  try { w = await fetch('data/wind.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); saved = r.headers.get('X-SFC-Saved') != null; return r.json(); }); } catch (e) { return !!W; }
  if (w && w.t && w.t.length && w.s && !saved) windOkAt = Date.now();   // (fixes-data: reached, new or the same build; the phone's saved copy isn't a check)
  if (!w || !w.t || !w.t.length || !w.s || (W && W.built === w.built)) return !!W;
  const wetOf = s => { const a = new Uint8Array(s.length); for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); a[i] = c < 128 && WCH[c] !== 255 ? 1 : 0; } return a; };   // where the NWS forecasts waves, before any reach is added
  w.cache = {}; w.T = w.t.map(s => Date.parse(s)); W = w; W.wet = wetOf(w.w[0]);
  const F = w.far; if (F && !(Array.isArray(F.t) && F.t.length && Array.isArray(F.s) && Array.isArray(F.w) && F.w[0] && F.w[0].length === F.nx * F.ny)) delete w.far;   // Baja's grid (wind.py "far"), if whole
  else if (F) { F.cache = {}; F.T = F.t.map(s => Date.parse(s)); F.wet = wetOf(F.w[0]); }
  wxMasks.clear(); if (wxF != null && wxF >= W.t.length) wxF = null;
  if (S.mode === 'wind') { windL.repaint(); wxUI(); legend(); hud(); }
  planDaysUI(); upUI(); if (S.mode === 'temps' && D) dayUI(); rdFresh();
  if (SP.ports[S.port] && SP.ports[S.port].mx) loadForecast(true);   // Mexico's forecast strip comes from this map
  return true;
}
// ---------- upwelling outlook (wind.json "up", from pipeline/wind.py) ----------
// NW wind along this coast pushes the surface water offshore and colder water comes up near the beach. Two years of buoys showed
// it happens within the same days as the wind (not after), so this reads the NWS forecast for the next 3 days. Shown only when
// that wind is mild or strong upwelling wind, and only while most of the 3 days are still ahead.
function upNow() {
  const u = W && W.up;
  return u && u.level && Date.now() < Date.parse(u.t1) - 24 * 3600e3 ? u : null;
}
function upDays(u) {
  const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const hit = u.days.filter(d => d[1] >= u.mild && Date.parse(d[0] + 'T23:59:00-08:00') > Date.now()).map(d => DOW[new Date(d[0] + 'T12:00:00').getDay()]);
  return !hit.length ? 'the next 3 days' : hit.length > 2 ? `${hit[0]}–${hit[hit.length - 1]}` : hit.join(' and ');
}
function upUI() {
  const hb = SP.ports[S.port], u = hb && !hb.mx && hb.lat < 34 ? upNow() : null; $('#upBox').hidden = !u; if (!u) return;   // its record is the coast south of Point Dume
  const dir = COMPASS[Math.round(u.from / 22.5) % 16], when = upDays(u);
  $('#upNote').textContent = u.level === 'strong'
    ? `${dir} winds around ${u.kn} kn offshore ${when} push the surface water away from the coast, and colder water comes up near the beach. When ${u.at} saw 3 days of wind like this in 2025–26, the coast cooled about 1.5°F (by more than 1°F about half the time).`
    : `Steady ${dir} winds around ${u.kn} kn offshore ${when}: mild upwelling. In 2025–26, 3 days of wind like this cooled the coast about 0.5°F on average.`;
  $('#upFine').textContent = `NWS wind forecast at ${u.at}, ${fmtStamp.format(new Date(u.t0))} to ${fmtStamp.format(new Date(u.t1))}. Upwelling index ${u.ui.toFixed(2)} (mild from ${u.mild}, strong from ${u.strong}).`;
}
function setWxF(i) {
  if (!W) return; i = Math.max(0, Math.min(W.t.length - 1, i));
  const was = wxLiveOn(); wxF = i === wxNowIdx() ? null : i;
  windL.repaint(); wxUI(); legend(); wxRO(); hud();
  if (wxLiveOn() !== was) { if (wxLiveOn()) { wxL.addTo(map); drawWx(); loadLive(); } else map.removeLayer(wxL); }
}
function wxStop() { if (wxPlayT) { clearInterval(wxPlayT); wxPlayT = null; } }
function wxUI() {
  const bar = $('#wxBar'), show = S.mode === 'wind' && !!W && !navTo && !measuring && $('#readout').hidden;
  bar.hidden = !show; if (!show) { wxStop(); return; }
  const f = wxFrame(), n = W.t.length, now = wxNowIdx(), sl = $('#wxSlider'), hrs = Math.round((W.T[f] - Date.now()) / 36e5);
  sl.max = n - 1; sl.value = f;
  const old = W.T[n - 1] < Date.now();
  $('#wxLabel').textContent = `${wxWhen(W.T[f])}${f === now ? (old ? ' · old forecast' : ' · now') : hrs > 0 ? ` · in ${hrs < 48 ? hrs + ' h' : Math.round(hrs / 24) + ' days'}` : ` · ${-hrs} h ago`}`;
  setIc($('#wxPlay'), wxPlayT ? '⏸' : '▶'); $('#wxPlay').setAttribute('aria-label', wxPlayT ? 'Pause' : 'Play the forecast');
  $('#wxNow').disabled = $('#wxNow').hidden = f === now;   // only there when there's somewhere to go back to
  $$('#wxView button').forEach(b => b.classList.toggle('on', b.dataset.v === S.wxv));
  const wpx = $('#wxDays').clientWidth;
  if (W.daysFor !== `${W.built}|${wpx}` && wpx) {   // day names under the slider at each day's first frame: full where there's room, else two letters
    const st = []; let last = '';
    W.T.forEach((t, i) => { const p = laParts(new Date(t)); if (p.day !== last) { last = p.day; st.push({ x: i / (n - 1) * wpx, d: WEEKDAY[new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 12)).getUTCDay()] }); } });
    if (st.length > 1 && st[1].x - st[0].x < 20) st.shift();   // a sliver of today: start with tomorrow
    $('#wxDays').innerHTML = st.map((o, k) => { const room = (k + 1 < st.length ? st[k + 1].x : wpx) - o.x;
      return room >= 30 ? `<span style="left:${o.x.toFixed(0)}px">${o.d}</span>` : room >= 19 ? `<span style="left:${o.x.toFixed(0)}px">${o.d.slice(0, 2)}</span>` : ''; }).join('');
    W.daysFor = `${W.built}|${wpx}`;
  }
  foldUI();
}
function wxLegend() {
  const V = WXV[S.wxv] || WXV.wind;
  return `<div class="sc"><div class="lt">${esc(V.title)}</div><div class="bar" style="background:${V.css}"></div><div class="ticks">${V.ticks.map(([v, l]) => `<span style="left:${(v / V.top * 100).toFixed(1)}%">${l}</span>`).join('')}</div></div>`
    + (V.k === 'r' ? wxRainNote() : '') + (V.k === 'w' && W && W.p ? '<div class="fine">4′ 9s = 4 ft at 9 seconds apart. Arrows: the way the waves are heading.</div>' : '')
    + `<div class="fine">${V.k === 's' || V.k === 'g' ? 'Arrows point where the wind blows. ' : ''}NWS forecast${wxAge()} · tap the water, then More, for that spot’s next 5 days</div>`;
}
function wxAge() { const h = (Date.now() - Date.parse(W.built)) / 36e5; return h > 4 ? ` from ${fmtStamp.format(Date.parse(W.built))}` : ''; }
function wxRainNote() {   // an empty rain map looks broken: say there's none, and when the next chance is
  const top = f => { let m = 0; const a = wF('r', f); for (let i = 0; i < a.length; i++) if (W.wet[i] && a[i] !== 255 && a[i] > m) m = a[i]; return m * WSC.r; };   // over water only
  const f = wxFrame(); if (top(f) >= 10) return '';
  for (let i = f + 1; i < W.t.length; i++) { const m = top(i); if (m >= 20) return `<div class="lg">No rain expected now. Next chance: ${esc(wxWhen(W.T[i]))}, up to ${Math.round(m / 10) * 10}%.</div>`; }
  return '<div class="lg">No rain over the water in the 5-day forecast.</div>';
}
$('#wxView').onclick = e => { const b = e.target.closest('button[data-v]'); if (!b) return; S.wxv = b.dataset.v; save(); windL.repaint(); wxUI(); legend(); hud(); };
$('#wxSlider').addEventListener('input', e => { wxStop(); setWxF(+e.target.value); });
$('#wxNow').onclick = () => { wxStop(); setWxF(wxNowIdx()); };
$('#wxPlay').onclick = () => {
  if (wxPlayT) { wxStop(); wxUI(); return; }
  let f = wxFrame(); if (f >= W.t.length - 1) f = wxNowIdx() - 1;
  wxPlayT = setInterval(() => { f++; if (f >= W.t.length) { wxStop(); wxUI(); return; } setWxF(f); }, 800);
  setWxF(f + 1); f++;
};
new MutationObserver(() => wxUI()).observe($('#readout'), { attributes: true, attributeFilter: ['hidden'] });
new MutationObserver(() => wxUI()).observe($('#routebar'), { attributes: true, attributeFilter: ['hidden'] });
// the tap readout: this spot's forecast at the chosen time, and in Wind mode every frame from now on (tap one to show it on the map)
let wxLL = null;
// a tapped spot's temperature says its day before More is tapped: the satellite day picked, Baja's own map, or the chart's (tempsLook)
const tapDay = ll => (dayIdx != null && HIST ? lab(HIST.days[dayIdx].day) : bajaTempHere(ll.lat, ll.lng) ? `${lab(BT.day)}, ${daysOld(Math.max(0, daysSince(BT.day)))}` : (tempsLook() || { words: '' }).words);
function wxRow(ll) {
  if (!W) return '';
  const f = wxFrame(), p = wxPoint(ll, f); if (!p) return '';
  const fogTxt = ['', 'patchy fog', 'areas of fog', 'widespread fog'][p.fog];
  return `<span class="wxfor">Forecast ${esc(wxWhen(W.T[f]))}:</span> ${p.kt < 1 ? '<strong>Calm</strong>' : `<b class="${wcls(p.kt)} wxbig">${windArrow(p.dir)}${Math.round(p.kt)} kn</b> from ${fromDir(p.dir)}`}${p.gust != null && p.gust > p.kt + 2 ? `, gusts ${Math.round(p.gust)}` : ''}`
    + `${p.seas != null ? ` · seas ${seasTxt(p)}` : ''}${p.rain != null && p.rain >= 20 ? ` · <i class="ic ic-rain" aria-hidden="true"></i> ${p.rain}% rain` : ''}${fogTxt ? ` · <i class="ic ic-fog" aria-hidden="true"></i> ${fogTxt}` : ''}${p.storm ? ' · <i class="ic ic-zap" aria-hidden="true"></i> thunderstorms possible' : ''}`
    + `<br><span class="fine">${p.far ? 'NWS offshore forecast (the National Hurricane Center’s, south of the border; every 15 nm)' : 'NWS forecast'} for ${esc(wxWhen(W.T[f]))}${f === wxNowIdx() && Math.abs(W.T[f] - Date.now()) < 3 * 36e5 ? ' (now)' : ''}${p.per != null ? '; wave period and direction from NOAA’s WaveWatch III model' : ''}</span>`;
}
function wxHud(ll) {   // the crosshair box in Wind view: the forecast you picked, big, then the rest of the weather there
  if (!W) return null;
  const p = wxPoint(ll, wxFrame()); if (!p) return null;
  const wind = p.kt < 1 ? 'calm' : `${Math.round(p.kt)} kn from ${fromDir(p.dir)}`, gust = p.gust != null && p.gust > p.kt + 2 ? Math.round(p.gust) : null;
  const seas = seasTxt(p, false), sp = p.seas == null ? '' : seasTxt(p).replace(/^[^ ]+ ft/, '');   // sp: " at 9 s from W"
  const extra = [S.wxv !== 'rain' && p.rain != null && p.rain >= 20 ? `${p.rain}% rain` : '', p.storm ? `${icon('zap')} thunderstorms possible` : '', ['', 'patchy fog', 'fog', 'thick fog'][p.fog] || ''];
  let big, sub;
  if (S.wxv === 'seas') { big = seas != null ? `${p.seas < 1 ? 'under 1' : p.seas.toFixed(p.seas < 3 ? 1 : 0)} ft <small>seas${sp}</small>` : '<small>No seas forecast here</small>'; sub = [`wind ${wind}${gust ? `, gusts ${gust}` : ''}`]; }
  else if (S.wxv === 'gust') { big = p.gust != null ? `${Math.round(p.gust)} kn <small>gusts</small>` : '<small>No gust forecast here</small>'; sub = [`wind ${wind}`, seas != null ? `seas ${seasTxt(p)}` : '']; }
  else if (S.wxv === 'rain') { big = p.rain != null ? `${p.rain}% <small>chance of rain</small>` : '<small>No rain forecast here</small>'; sub = [`wind ${wind}${gust ? `, gusts ${gust}` : ''}`, seas != null ? `seas ${seasTxt(p)}` : '']; }
  else { big = p.kt < 1 ? 'Calm' : `<span class="${wcls(p.kt)}">${windArrow(p.dir)}${Math.round(p.kt)} kn</span> <small>from ${fromDir(p.dir)}</small>`; sub = [gust ? `gusts ${gust} kn` : '', seas != null ? `seas ${seasTxt(p)}` : '']; }
  let line = [...sub, ...extra].filter(Boolean).join(' · ');
  line = line.charAt(0).toUpperCase() + line.slice(1);
  if (wxF != null) line = `${wxWhen(W.T[wxFrame()])}: ${line}`;   // scrubbed ahead: the weather lines are for that time, not now
  return { big, sub: line };
}
function wxStrip(ll) {
  const from = Math.max(0, wxNowIdx() - (wxFrame() < wxNowIdx() ? wxNowIdx() - wxFrame() : 0)), cols = []; let last = '';
  for (let i = from; i < W.t.length; i++) {
    const p = wxPoint(ll, i); if (!p) continue;
    const lp = laParts(new Date(W.T[i])), h = +lp.hour % 24, day = lp.day !== last ? WEEKDAY[new Date(Date.UTC(+lp.year, +lp.month - 1, +lp.day, 12)).getUTCDay()] : ''; last = lp.day;
    cols.push(`<button type="button" class="fc${day && cols.length ? ' day' : ''}${i === wxFrame() ? ' sel' : ''}" data-wxf="${i}" aria-label="${esc(wxWhen(W.T[i]))}: ${Math.round(p.kt)} knots${p.seas != null ? `, seas ${Math.round(p.seas)} feet` : ''}">`
      + `<div class="fd">${day || '&nbsp;'}</div><div class="ft">${(h % 12) || 12}${h < 12 ? 'a' : 'p'}</div><div class="fw ${wcls(p.kt)}">${p.kt >= 1 ? windArrow(p.dir) : ''}${Math.round(p.kt)}</div>`
      + `<div class="fg">${p.gust != null ? 'g' + Math.round(p.gust) : '&nbsp;'}</div><div class="fv">${p.seas != null ? Math.round(p.seas) + '′' : '–'}</div>`
      + `<div class="fp">${p.storm ? '<i class="ic ic-zap" aria-hidden="true"></i>' : p.rain != null && p.rain >= 20 ? `${p.rain}%` : p.fog ? '<i class="ic ic-fog" aria-hidden="true"></i>' : '&nbsp;'}</div></button>`);
  }
  return cols.length ? `<div class="fcstrip wxstrip"><div class="fc keycol"><div class="fd">&nbsp;</div><div class="ft">&nbsp;</div><div class="fw">kn</div><div class="fg">gust</div><div class="fv">seas</div><div class="fp">rain</div></div>${cols.join('')}</div>` : '';
}
function wxRO() {   // refresh the wind part of an open readout after the time changes
  const el = $('#rdWx'); if (!el || !wxLL) return;
  const row = $('#rdWxNow'); if (row) row.innerHTML = wxRow(wxLL);
  $$('#rdWx .fc[data-wxf]').forEach(b => b.classList.toggle('sel', +b.dataset.wxf === wxFrame()));
  rdFresh();
}
function wxReadout(ll) {   // HTML for the readout (empty when there's no forecast here)
  wxLL = ll; if (!W) return '';
  const row = wxRow(ll); if (!row) return '';
  if (S.mode !== 'wind') return `<dt>Wind</dt><dd id="rdWxNow">${row}</dd>`;
  return `<div class="wxro" id="rdWx"><div id="rdWxNow">${row}</div>${wxStrip(ll)}</div>`;
}
function wxReadoutWire(r) {
  r.querySelectorAll('#rdWx .fc[data-wxf]').forEach(b => b.onclick = () => { if (S.mode !== 'wind') { toast('Open Wind to look ahead by the hour.'); return; } wxStop(); setWxF(+b.dataset.wxf); });
  const sel = r.querySelector('#rdWx .fc.sel'), strip = r.querySelector('#rdWx .wxstrip');
  if (sel && strip) strip.scrollLeft = Math.max(0, sel.offsetLeft - strip.offsetLeft - 60);
}
function wxAsForecast(ll) {   // the plan's fallback when the phone has no saved NWS point forecast (out of signal), and Mexico's forecast strip
  if (!W || !ll) return null; const wind = [], wave = [], gust = [], dir = [], per = [];   // in the NWS API's units: km/h, degrees from, m, s
  for (let i = 0; i < W.t.length; i++) { const p = wxPoint(ll, i); if (!p) continue; const dur = (W.T[i + 1] || W.T[i] + 108e5) - W.T[i], at = W.T[i];
    wind.push([at, dur, p.kt * 1.852]); dir.push([at, dur, p.dir]); if (p.gust != null) gust.push([at, dur, p.gust * 1.852]);
    if (p.seas != null) wave.push([at, dur, p.seas / 3.28084]); if (p.per != null) per.push([at, dur, p.per]); }
  return wind.length ? { wind, wave, gust, dir, per } : null;
}

// ---------- live bait at the bait barges (data/bait.json: Everingham Bros. Bait Co.'s report, read every 2 hours) ----------
let BAIT = null;
const baitL = L.layerGroup();
async function loadBait() {
  try { BAIT = await fetch('data/bait.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); } catch (e) { return; }
  renderBait(); drawBait();
}
const baitTxt = b => b.bait && b.bait.length ? b.bait.map(s => s.replace(/(\d)\s*-\s*(\d)/g, '$1–$2').replace(/\b(Sardines?|Anchov(y|ies)|Squid|Mackerel|Smelt|Queenfish|Herring)\b/gi, w => w.toLowerCase())).join(', ') : 'nothing listed';
// a report's time with its day whenever it isn't from today in harbor time (Dec 15 review: "as of 3:53 PM" at 8:40 AM was yesterday's):
// "3:53 PM" today, "yesterday 3:53 PM", "Sat 3:53 PM" within a week, else the date alone ("Dec 9")
const fmtMonDay = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: TZ });
function dayClock(t) {
  const d = new Date(t), k = laDay(d), today = laDay(new Date());
  if (k === today) return fmtClock.format(d);
  const days = Math.round((Date.parse(`${today}T12:00:00Z`) - Date.parse(`${k}T12:00:00Z`)) / 864e5);
  return days === 1 ? `yesterday ${fmtClock.format(d)}` : days > 1 && days < 7 ? `${fmtWkd.format(d)} ${fmtClock.format(d)}` : days >= 7 ? fmtMonDay.format(d) : `${fmtMonDay.format(d)}, ${fmtClock.format(d)}`;
}
function baitWhen(b) {
  const t = b.asofIso ? Date.parse(b.asofIso) : NaN; if (!Number.isFinite(t)) return b.asof || 'unknown time';
  return `${dayClock(t)}${Date.now() - t > 48 * 3600e3 ? ' (old report: call first)' : ''}`;
}
const baitFor = port => BAIT && port ? (BAIT.barges || []).find(b => b.port === port.n) || null : null;
// Plan's Live bait card (pages.js): this harbor's barge, its bait in the report's words, and when it was posted; null = no report loaded
function baitHead() {
  if (!BAIT) return null; const b = baitFor(SP && SP.ports[S.port]); if (!b) return { none: true };
  const t = b.asofIso ? Date.parse(b.asofIso) : NaN; return { name: b.name, txt: baitTxt(b), when: baitWhen(b), at: Number.isFinite(t) ? t : null };
}
function renderBait() {
  const box = $('#baitBox'); if (!BAIT || !(BAIT.barges || []).length) { box.hidden = true; return; }
  const port = SP.ports[S.port], here = baitFor(port), rest = BAIT.barges.filter(b => b !== here);
  const far = !here && !baitAll && !(port && BAIT.barges.some(b => nmBetween(L.latLng(port.lat, port.lon), L.latLng(b.lat, b.lon)) <= 40));   // none within a run
  if (far) { $('#baitList').innerHTML = `<p class="fine">${esc(port ? port.n : 'This harbor')} doesn’t post its bait online, and no bait barge within a run of it does.</p>`; $('#baitNote').hidden = true; box.hidden = false; return; }   // Kyle, Dec 14: say so, never a missing bait list
  const row = (b, big) => `<div class="bait${big ? ' here' : ''}"><strong>${esc(b.name)}</strong>${big ? '<br>' : ': '}<span class="${big ? 'baitlist' : ''}">${esc(baitTxt(b))}</span> <span class="fine">as of ${esc(baitWhen(b))}</span></div>`;
  $('#baitList').innerHTML = (here ? row(here, true) : `<p class="fine">${esc(port ? port.n : 'This harbor')} doesn’t post its bait online. The barges that do:</p>`) + rest.map(b => row(b, false)).join('');
  $('#baitNote').hidden = false; $('#baitNote').innerHTML = `Bait can change many times a day, so what’s at the barge may differ from the report. From ${esc(BAIT.source)}; the barges are open around the clock, by boat only. `
    + `<a href="${esc(BAIT.url)}" target="_blank" rel="noopener noreferrer">Bait report</a> · <a href="${esc(BAIT.insta)}" target="_blank" rel="noopener noreferrer">Instagram</a> · <a href="tel:+1${esc(BAIT.phone.replace(/\D/g, ''))}">Call ${esc(BAIT.phone)}</a>`;
  box.hidden = false;
}
function drawBait() {
  baitL.clearLayers(); if (!BAIT) return;
  for (const b of BAIT.barges || []) {
    const m = L.marker([b.lat, b.lon], { pane: 'tags', icon: L.divIcon({ className: 'baiticon', html: `<div class="bm">${BAIT_ICON}</div>`, iconSize: [34, 34], iconAnchor: [17, 17] }), keyboard: false, title: b.name });
    m.on('click', e => { L.DomEvent.stopPropagation(e); baitOpen(b); });
    baitL.addLayer(m);
  }
}
// The bait card (a tap on a bait boat): the report in big type, kept until closed. "5-7 inch Sardine" -> "Sardine · 5–7 inch";
// anything else the report says about that bait (a squid note) goes under it.
function baitLine(s) {
  const m = /^\s*(\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?\s*(?:inch(?:es)?|in\b|")?)?\s*(.*)$/i.exec(String(s)), size = (m[1] || '').replace(/\s*[-–]\s*/, '–').replace(/\s+/g, ' ').replace(/^(\d[\d.–]*)(in|")$/i, '$1 inch').trim();
  const k = /\b(sardines?|anchov(?:y|ies)|squid|mackerel|smelt|queenfish|herring)\b/i.exec(m[2]), end = k ? k.index + k[0].length : 0, kind = k ? m[2].slice(0, end).trim() : m[2].trim(), note = k ? m[2].slice(end).replace(/^[\s,;:()\-–]+|[\s,;:()\-–]+$/g, '') : '';   // "Live Squid (ask first)" -> "Live Squid", the rest under it
  return { name: kind.charAt(0).toUpperCase() + kind.slice(1), size, note };
}
function baitAsof(b) {   // { txt, old, ago }: old = from an earlier day or more than 6 hours ago
  const t = b.asofIso ? Date.parse(b.asofIso) : NaN; if (!Number.isFinite(t)) return { txt: b.asof ? `As of ${b.asof}` : 'Time of the report unknown', old: false, ago: '' };
  const h = (Date.now() - t) / 36e5, old = laDay(new Date(t)) !== laDay(new Date()) || h > 6;
  return { txt: `As of ${dayClock(t)}`, old,
    ago: old ? (h >= 48 ? `${Math.round(h / 24)} days old. Call first` : h >= 1.5 ? `${Math.round(h)} hours old` : '') : '' };
}
let baitAll = false;   // "All bait reports" was tapped: the Today panel lists every barge even when none is near the home port
function baitClose() { $('#baitCard').hidden = true; }
function baitOpen(b) {
  const el = $('#baitCard'), a = baitAsof(b), lines = (b.bait || []).filter(x => typeof x === 'string' && x.trim()).map(baitLine);
  const miss = !lines.length && !b.asofIso && BAIT.built ? Date.parse(BAIT.built) : NaN;
  $('#readout').hidden = true; if (tapMarker) { map.removeLayer(tapMarker); tapMarker = null; } $('#landCard').hidden = true; landPort = null; $('#toast').hidden = true;
  el.innerHTML = `<div class="lf-head"><strong><span class="baitsvg" aria-hidden="true">${BAIT_ICON}</span> ${esc(b.name)}</strong><button class="x" type="button" data-bx aria-label="Close bait report">×</button></div>
    ${lines.length ? `<ul class="bcbait">${lines.map(x => `<li>${esc(x.name)}${x.size ? ` · ${esc(x.size)}` : ''}${x.note ? `<small>${esc(x.note)}</small>` : ''}</li>`).join('')}</ul>` : '<p class="bcbait none">No bait report right now</p>'}
    <p class="bcwhen${a.old ? ' old' : ''}">${Number.isFinite(miss) ? `Last read ${esc(fmtClock.format(miss))}` : esc(a.txt)}${a.ago ? ` · ${esc(a.ago)}` : ''}</p>
    <p class="bcnote">Bait can change during the day. Boat access only.${typeof b.hours === 'string' && b.hours ? ` Hours: ${esc(b.hours)}.` : ''}${typeof b.note === 'string' && b.note ? ` ${esc(b.note)}` : ''}</p>
    <p class="fine bcsrc">${httpsUrl(BAIT.url) ? `<a href="${esc(httpsUrl(BAIT.url))}" target="_blank" rel="noopener noreferrer">${esc(BAIT.source)} report</a>` : `${esc(BAIT.source)} report`}</p>
    <div class="bcbtns"><button class="btn big go" type="button" data-bgo><i class="ic ic-go" aria-hidden="true"></i> Go to</button><button class="btn big ghost" type="button" data-ball>All bait reports</button></div>`;
  el.hidden = false; el.scrollTop = 0;
  el.querySelector('[data-bx]').onclick = baitClose;
  el.querySelector('[data-bgo]').onclick = () => { baitClose(); startNav([b.lat, b.lon], b.name); };
  el.querySelector('[data-ball]').onclick = () => { baitClose(); baitAll = true; renderBait(); tab('today'); sheet(true); homeHook('reveal', 'baitBox');   // (Plan as a page: its bait card opens)
    const see = () => { const x = $('#baitBox'); if (x && !x.hidden) x.scrollIntoView({ block: 'start' }); }; see(); setTimeout(see, 120); setTimeout(see, 450); };
}

// ---------- party-boat fish counts at the landings (data/landings.json: the Fish Reports Network's dock totals, read every 2 hours) ----------
// A sportfishing boat (hull, cabin, bridge and mast), drawn for this app
const LAND_ICON = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="1.4 0.6 30 21" aria-hidden="true"><path d="M18.6 6.4V2M16.9 3.2h3.4" stroke="#0b2239" stroke-width="1.1" stroke-linecap="round"/><rect x="16.7" y="1" width="3.8" height="1" rx=".5" fill="#0b2239"/><path d="M14.8 9.5V6.2h6.4l2.1 3.3z" fill="#fff" stroke="#0b2239" stroke-width="1" stroke-linejoin="round"/><path d="M15.9 7.1h1.5v1.4h-1.5zM18.1 7.1h1.5v1.4h-1.5zM20.3 7.1h.9l.9 1.4h-1.8z" fill="#0b2239"/><path d="M10.6 13.8V9.5h13.1l2.6 3.4z" fill="#fff" stroke="#0b2239" stroke-width="1" stroke-linejoin="round"/><path d="M11.8 10.6h1.6v1.5h-1.6zM14.2 10.6h1.6v1.5h-1.6zM16.6 10.6h1.6v1.5h-1.6zM19 10.6h1.6v1.5h-1.6zM21.4 10.6h1.4l1 1.5h-2.4z" fill="#0b2239"/><path d="M2.8 12.5L10.6 12M4.7 12.4v1.6M6.7 12.3v1.7M8.7 12.1v1.8" stroke="#0b2239" stroke-width=".8" stroke-linecap="round"/><path d="M2 14.2L30.8 12.6Q29.8 18 27.4 20.6Q16 21.7 4.6 20.6Z" fill="#0b2239"/><path d="M4.2 17.4L28.8 15.8" stroke="#fff" stroke-width="1" stroke-linecap="round"/></svg>';
for (const el of document.querySelectorAll('.landsvg')) el.innerHTML = LAND_ICON;
let LAND = null, landPort = null, landDay = null, landPre;
const countsL = L.layerGroup();
// the big game, in the order worth a headline; the first LAND_HEAD make one even when a single fish was caught
const LAND_STARS = ['Bluefin tuna', 'Yellowfin tuna', 'Albacore', 'Dorado', 'Yellowtail', 'White seabass', 'Swordfish', 'Striped marlin', 'Wahoo', 'Opah',
  'Halibut', 'Lingcod', 'Black sea bass', 'Barracuda', 'Bonito', 'Calico bass', 'Sand bass', 'Sheephead', 'Vermilion rockfish', 'Bocaccio', 'Lobster'];
const LAND_HEAD = 13;
// Layers › Target species -> the counts' names
const PRESET_SP = { yellowtail: 'Yellowtail', wsb: 'White seabass', calico: 'Calico bass', sandbass: 'Sand bass', halibut: 'Halibut', sheephead: 'Sheephead',
  rockfish: 'Rockfish', vermilion: 'Vermilion rockfish', bocaccio: 'Bocaccio', lingcod: 'Lingcod', blackseabass: 'Black sea bass', whitefish: 'Whitefish',
  triggerfish: 'Triggerfish', spottedbass: 'Spotted bay bass', bonefish: 'Bonefish', stripedbass: 'Striped bass', lobster: 'Lobster', swordfish: 'Swordfish',
  barracuda: 'Barracuda', opah: 'Opah', chinook: 'Chinook salmon', coho: 'Coho salmon', bluefin: 'Bluefin tuna', yellowfin: 'Yellowfin tuna', albacore: 'Albacore',
  marlin: 'Striped marlin', wahoo: 'Wahoo' };
const landTarget = () => PRESET_SP[S.preset] || null;
const httpsUrl = u => typeof u === 'string' && /^https:\/\/[^\s"'<>]+$/.test(u) ? u : '';   // links from the data file: plain https addresses only
async function loadLandings() {
  try { LAND = await fetch('data/landings.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); } catch (e) { return; }
  LAND.readAt = Date.now();
  LAND.byId = {}; for (const l of Array.isArray(LAND.landings) ? LAND.landings : []) if (l && typeof l.id === 'string') LAND.byId[l.id] = l;
  LAND.ports = (Array.isArray(LAND.ports) ? LAND.ports : []).filter(p => p && typeof p.id === 'string' && okNum(p.lat, -90, 90) && okNum(p.lon, -180, 180));
  LAND.trips = (Array.isArray(LAND.trips) ? LAND.trips : []).filter(t => t && LAND.byId[t.l] && Array.isArray(t.f) && /^\d{4}-\d{2}-\d{2}$/.test(t.d))   // only well-formed rows get in
    .map(t => ({ ...t, invalidForPlan: !validCountRow(t), b: String(t.b || ''), t: String(t.t || ''), a: Math.max(0, +t.a || 0), f: t.f.filter(x => Array.isArray(x) && typeof x[0] === 'string').map(x => [x[0], Math.max(0, +x[1] || 0), Math.max(0, +x[2] || 0), typeof x[3] === 'string' ? x[3] : '']) }));
  landPre = S.preset; drawLandings(); renderLand();
  if (landPort && !$('#landCard').hidden) landOpen(landPort, landDay);
}
const landOf = t => LAND.byId[t.l];
const landPortTrips = (pid, day) => LAND.trips.filter(t => landOf(t).port === pid && (!day || t.d === day));
const landDays = pid => [...new Set(landPortTrips(pid).map(t => t.d))].sort().reverse();
const spLow = n => n.toLowerCase();
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
function landSum(trips) {   // { f: { fish: [kept, released] }, a: anglers, boats }
  const f = {}; let a = 0;
  for (const t of trips) { a += t.a || 0; for (const [n, k, r] of t.f) { const e = f[n] || (f[n] = [0, 0, '']); e[0] += k; e[1] += r; } }
  return { f, a, boats: trips.length };
}
function landOrder(f) {   // the target fish, then the big game, then the rest by how many were kept
  const key = n => { const i = LAND_STARS.indexOf(n); return i >= 0 && i < LAND_HEAD ? [0, i, 0] : [1, -f[n][0], -f[n][1]]; }, tg = landTarget();
  const names = Object.keys(f).filter(n => f[n][0] + f[n][1] > 0).sort((a, b) => { const x = key(a), y = key(b); return x[0] - y[0] || x[1] - y[1] || x[2] - y[2]; });
  return tg && f[tg] && names.includes(tg) ? [tg, ...names.filter(n => n !== tg)] : names;
}
// Kyle, Dec 14, 9:35 AM: "I think we can get rid of these fish per angler data. Don't need it and doesn't help much." The counts show
// raw counts only (no rate, no 7-day trend); the Trip plan still weighs fish per angler internally (biteFor), unseen.
function landList(f, max = 99, rows = false) {   // rows: each fish on its own row (the landing card and Plan's box); else one line joined by " · "
  const names = landOrder(f), out = names.slice(0, max).map(n => { const [k, r, up] = f[n];
    return (rows ? '<span class="cntrow">' : '') + `<span class="cntfish">${fishImg(n, 34, 'cnt')}` + (k ? `${k} ${esc(spLow(n))}` : `${r} ${esc(spLow(n))} <span class="mut">released</span>`) + '</span>' + (up ? ` <span class="mut">to ${esc(up)}</span>` : '') + (k && r ? ` <span class="mut">(+${r} released)</span>` : '')
      + (rows ? '</span>' : ''); });
  if (names.length > max) out.push(rows ? `<span class="cntrow mut">+${names.length - max} more</span>` : `<span class="mut">+${names.length - max} more</span>`);
  return out.join(rows ? '' : ' · ');
}
// how much a catch says about the day: the big game counts most (61 yellowtail beat 1 dorado), then the bass and bonito,
// then the rest (120 sculpin beat 1 halibut)
const landPts = (n, k) => { const i = LAND_STARS.indexOf(n); return k * (i < 0 ? .04 : i < LAND_HEAD ? 1 / (1 + .15 * i) : .1); };
function landHeadline(f) {   // what to put on the map: their target fish if it was caught, else the catch that says most about the day
  const tg = landTarget(); if (tg && f[tg] && f[tg][0] + f[tg][1]) return tg;
  return Object.keys(f).filter(n => f[n][0] > 0).sort((a, b) => landPts(b, f[b][0]) - landPts(a, f[a][0]))[0] || null;
}
function landDayName(d, short) {
  if (d === laDay(new Date())) return 'Today'; if (d === laDay(new Date(Date.now() - 864e5))) return 'Yesterday';
  return new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', short ? { weekday: 'short', timeZone: 'UTC' } : { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' });
}
const tripTxt = s => (s || '').replace(/\b1\/2\b/g, '½').replace(/\b3\/4\b/g, '¾').replace(/\bDay\b/g, 'day');
function drawLandings() {
  countsL.clearLayers(); if (!LAND) return;
  for (const p of LAND.ports || []) {
    const days = landDays(p.id); if (!days.length) continue;
    const s = landSum(landPortTrips(p.id, days[0])), h = landHeadline(s.f), old = days[0] < laDay(new Date(Date.now() - 864e5));
    const lab = (h ? (s.f[h][0] ? `${s.f[h][0]} ${spLow(h)}` : `${s.f[h][1]} ${spLow(h)} released`) : 'no count yet') + (old ? ` · ${landDayName(days[0], true)}` : '');
    const m = L.marker([p.lat, p.lon], { pane: 'tags', zIndexOffset: 300, keyboard: false, title: `${p.n} landings: fish counts`,
      icon: L.divIcon({ className: 'landicon', html: `<div class="lm${old ? ' old' : ''}"><div class="lmc">${LAND_ICON}</div><span class="lml">${h ? fishImg(h, 26, 'lmart') : ''}${esc(lab)}</span></div>`, iconSize: null, iconAnchor: [17, 44] }) });
    m.on('click', e => { L.DomEvent.stopPropagation(e); landOpen(p.id); });
    countsL.addLayer(m);
  }
}
function landOpen(pid, day) {
  if (!LAND) return; const p = (LAND.ports || []).find(x => x.id === pid); if (!p) return;
  const days = landDays(pid); if (!days.length) return; if (!day || !days.includes(day)) day = days[0];
  landPort = pid; landDay = day;
  const trips = landPortTrips(pid, day), s = landSum(trips), h = landHeadline(s.f), byLand = {};
  for (const t of trips) (byLand[t.l] || (byLand[t.l] = [])).push(t);
  const ports = (LAND.ports || []).filter(x => landDays(x.id).length), used = new Set(Object.keys(byLand).map(id => LAND.byId[id].src));
  const srcs = (LAND.srcs || []).filter(x => used.has(x.id)), kept = t => (t.f.find(x => x[0] === h) || [0, 0])[1];
  const best = h && s.f[h][0] ? trips.filter(t => kept(t) > 0).sort((x, y) => kept(y) - kept(x))[0] : null;   // the boat to look at for the headline fish
  const el = $('#landCard'); baitClose();
  el.innerHTML = `<div class="lf-head"><strong><span class="landsvg" aria-hidden="true">${LAND_ICON}</span> ${esc(p.n)} landings</strong><button class="x" type="button" data-lx aria-label="Close">×</button></div>
    <div class="chips small" id="ldDays" role="group" aria-label="Day">${days.map(d => `<button type="button" data-d="${d}"${d === day ? ' class="on"' : ''}>${esc(landDayName(d))}</button>`).join('')}</div>
    <div class="ldsum"><b>${plural(s.boats, 'boat')} · ${plural(s.a, 'angler')}</b>${landList(s.f, 6, true) || '<br>No fish counted yet.'}${best ? `<br><span class="mut">Top boat for ${esc(spLow(h))}:</span> <b>${esc(best.b)}</b> <span class="mut">(${esc(LAND.byId[best.l].n)})</span>, ${kept(best)} ${best.a ? `for ${plural(best.a, 'angler')}` : ''}` : ''}</div>
    ${Object.entries(byLand).map(([id, ts]) => { const l = LAND.byId[id];
      return `<h3 class="ldland">${esc(l.n)}${httpsUrl(l.url) ? ` <a href="${esc(httpsUrl(l.url))}" target="_blank" rel="noopener noreferrer">counts ↗</a>` : ''}</h3><ul class="ldboats">${ts.map(t => `<li><b>${esc(t.b)}</b> <span class="mut">· ${esc(tripTxt(t.t))}${t.a ? ` · ${plural(t.a, 'angler')}` : ''}</span><br>${t.f.length ? landList(Object.fromEntries(t.f.map(x => [x[0], [x[1], x[2], x[3] || '']])), 99, true) : '<span class="mut">No count posted yet.</span>'}</li>`).join('')}</ul>`; }).join('')}
    ${ports.length > 1 ? `<label class="lf">Another harbor <select id="ldPort">${ports.map(x => `<option value="${esc(x.id)}"${x.id === pid ? ' selected' : ''}>${esc(x.n)}</option>`).join('')}</select></label>` : ''}
    <p class="fine">Dock totals as the landings post them${srcs.length ? ` on ${srcs.map(x => httpsUrl(x.url) ? `<a href="${esc(httpsUrl(x.url))}" target="_blank" rel="noopener noreferrer">${esc(x.name)}</a>` : esc(x.name)).join(' and ')}` : ''} (Fish Reports Network): fish kept, with released fish in brackets. Checked every couple of hours${srcs.some(x => x.stale) ? '; the last check couldn’t reach the site, so these may be behind' : ''}.</p>`;
  el.hidden = false; el.scrollTop = 0;
  el.querySelector('[data-lx]').onclick = () => { el.hidden = true; landPort = null; };
  el.querySelector('#ldDays').onclick = e => { const b = e.target.closest('[data-d]'); if (b) landOpen(pid, b.dataset.d); };
  const sel = el.querySelector('#ldPort'); if (sel) sel.onchange = () => { const q = LAND.ports.find(x => x.id === sel.value); if (q) map.panTo([q.lat, q.lon]); landOpen(sel.value); };
}
// Plan's Fish counts card (pages.js): the nearest landing's latest day, its boats and its headline catch; null = no counts loaded
function landHead() {
  if (!LAND || !LAND.trips.length) return null; if (S.counts === false) return { off: true };
  const near = landNear(SP && SP.ports[S.port]); if (!near) return { none: true };
  const days = landDays(near.id); if (!days.length) return { none: true };
  const tr = landPortTrips(near.id, days[0]), s = landSum(tr), top = landOrder(s.f)[0];
  return { n: near.n, day: landDayName(days[0]), boats: s.boats, topN: top || null, top: top ? (s.f[top][0] ? `${s.f[top][0]} ${spLow(top)}` : `${s.f[top][1]} ${spLow(top)} released`) : null };
}
function landNear(port) {   // the landings' harbor for the app's home port, if there's one within 15 km (Point Loma's is in the bay, 6 nm in)
  if (!LAND || !port) return null; let b = null;
  for (const p of LAND.ports || []) { const d = map.distance([port.lat, port.lon], [p.lat, p.lon]); if (d < 15000 && (!b || d < b.d)) b = { p, d }; }
  return b && b.p;
}
function renderLand() {
  const box = $('#landBox'); if (!box) return;
  if (!LAND || !LAND.trips.length || S.counts === false) { box.hidden = true; return; }
  const near = landNear(SP && SP.ports[S.port]); let html = '';
  if (near) { const days = landDays(near.id); if (days.length) { const tr = landPortTrips(near.id, days[0]), s = landSum(tr);
    html += `<div class="ldhere"><strong>${esc(near.n)}</strong> · ${esc(landDayName(days[0]))}: ${plural(s.boats, 'boat')}, ${plural(s.a, 'angler')}${landList(s.f, 6, true) || '<br>No fish counted yet.'}
      <div><button type="button" class="btn ghost" data-lp="${esc(near.id)}">Every boat ›</button></div></div>`; } }
  // around the Bight: the latest day most harbors have counts for, its best catches and where
  const dayN = {}; for (const t of LAND.trips) { const l = landOf(t); if (l.port) (dayN[t.d] || (dayN[t.d] = new Set())).add(l.port); }
  const ds = Object.keys(dayN).sort().reverse(), D = ds.find(d => dayN[d].size >= 3) || ds[0], tot = {};
  for (const t of LAND.trips) { const l = landOf(t); if (t.d !== D || !l.port) continue;
    for (const [n, k] of t.f) if (k) { const e = tot[n] || (tot[n] = { k: 0, at: {} }); e.k += k; e.at[l.port] = (e.at[l.port] || 0) + k; } }
  const tg = landTarget(); let top = LAND_STARS.slice(0, LAND_HEAD).filter(n => tot[n]).sort((a, b) => landPts(b, tot[b].k) - landPts(a, tot[a].k));
  if (tg && tot[tg]) top = [tg, ...top.filter(n => n !== tg)];
  const pn = id => (LAND.ports.find(x => x.id === id) || {}).n || id;
  if (top.length) html += `<div class="ldbight"><b>Around the Bight</b> · ${esc(landDayName(D))}${top.slice(0, 3).map(n => { const at = Object.entries(tot[n].at).sort((a, b) => b[1] - a[1]).slice(0, 3);
    return `<div><span class="cntfish">${fishImg(n, 34, 'cnt')}${tot[n].k} ${esc(spLow(n))}</span>: ${at.map(([id, k]) => `<button type="button" class="linkbtn" data-lp="${esc(id)}">${esc(pn(id))}</button> ${k}`).join(', ')}</div>`; }).join('')}</div>`;
  $('#landList').innerHTML = html;
  $('#landNote').textContent = 'Party-boat dock totals, as the landings post them on the Fish Reports Network. Tap a landing’s boat on the map for every boat’s count.';
  box.hidden = !html;
}
$('#landList').onclick = e => { const b = e.target.closest('[data-lp]'); if (b) landOpen(b.dataset.lp); };

// ---------- tides at any station and time (NOAA CO-OPS, GMT) ----------
const TIDE_ST = [['9410580', 'Newport Bay Entrance', 33.6033, -117.883], ['TWC0419', 'San Clemente', 33.4167, -117.6167], ['9410230', 'La Jolla', 32.8669, -117.2571],
  ['TWC0413', 'Quivira Basin, Mission Bay', 32.7667, -117.2333], ['TWC0405', 'Point Loma', 32.6667, -117.2333], ['9410120', 'Imperial Beach', 32.5783, -117.135],
  ['9410079', 'Avalon, Catalina', 33.345, -118.325], ['9410092', 'Catalina Harbor', 33.4317, -118.503], ['9410032', 'Wilson Cove, San Clemente Island', 33.005, -118.557],
  ['TWC0463', 'Santa Barbara Island', 33.4833, -119.0333], ['9410068', 'San Nicolas Island', 33.2667, -119.497], ['9410660', 'Los Angeles Outer Harbor', 33.72, -118.272],
  // the wider chart (v0.18): Santa Monica Bay, the Santa Barbara Channel and the northern islands
  ['9410840', 'Santa Monica', 34.0083, -118.5], ['9411065', 'Port Hueneme', 34.1483, -119.203], ['9411340', 'Santa Barbara', 34.4046, -119.6925],
  ['9410971', 'Prisoners Harbor, Santa Cruz Island', 34.02, -119.683], ['9410962', 'Bechers Bay, Santa Rosa Island', 34.0083, -120.047], ['9410988', 'Cuyler Harbor, San Miguel Island', 34.0567, -120.355],
  ['TWC0403', 'Ensenada, Todos Santos Bay', 31.85, -116.6333],
  // Baja (v0.16): NOAA's prediction stations down there. None at Cabo, Cedros or Turtle Bay: a catch over 75 nm from every station gets no tide
  ['TWC0401', 'Isla Guadalupe', 28.8833, -116.3], ['TWC0399', 'San Carlos, Bahía Magdalena', 24.7833, -112.1167], ['TWC0397', 'La Paz', 24.167, -110.35],
  ['TWC0389', 'Puerto Peñasco', 31.3, -113.55], ['9507601', 'Guaymas', 27.9217, -110.9083], ['TWC0387', 'Topolobampo', 25.6, -109.05]];
const nearestTide = (lat, lon) => { let b = null; for (const s of TIDE_ST) { const d = map.distance([lat, lon], [s[2], s[3]]); if (!b || d < b.d) b = { id: s[0], name: s[1], d }; } return b; };
const tideMem = {}, tideBusy = {};
async function tideEvents(id, when) {   // hi/lo events [utc ms, ft, isHigh] from the day before `when` through about 3 days after
  const p = laParts(new Date(when - 864e5)), begin = `${p.year}${p.month}${p.day}`, key = `tg.${id}.${begin}`;
  if (tideMem[key]) return tideMem[key];
  if (tideBusy[key]) return tideBusy[key];   // already on its way: share that one download
  return (tideBusy[key] = tideLoad(id, when, begin, key).finally(() => { delete tideBusy[key]; }));
}
// data manners (Kyle, Dec 13: "Don't want to bug them if we don't have to"): requests counted per host this visit (sfcT.net), and a 403 or 429 from
// NOAA's tide service pauses the requests that can wait (the tables saved ahead, the Log book's fill-in) for a day
const NET = {}, netCount = u => { try { const h = new URL(u).host; NET[h] = (NET[h] || 0) + 1; } catch (e) { /* not a URL */ } };
const TIDE_PAUSE_MS = 864e5, tidePaused = () => Date.now() < store.get('tgPause', 0);
async function tideLoad(id, when, begin, key) {
  let ev = store.get(key, null);
  if (!ev) {
    let j;
    const url = `${CFG.tideApi}?product=predictions&application=SoCalFishCharts&begin_date=${begin}&range=96&datum=MLLW&station=${id}&time_zone=gmt&units=english&interval=hilo&format=json`;
    try { netCount(url); j = await fetch(url).then(r => { if (!r.ok) { const er = new Error(`tide predictions: HTTP ${r.status}`); er.status = r.status; if (r.status === 403 || r.status === 429) store.set('tgPause', Date.now() + TIDE_PAUSE_MS); throw er; } return r.json(); }); }
    catch (e) {   // no signal offshore (or the service said no): any saved table for this station that covers the time will do (each covers 4 days)
      for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (!k || !k.startsWith(`sfc.tg.${id}.`)) continue;
        const c = store.get(k.slice(4), null); if (c && c.length > 1 && c[0][0] <= when && when <= c[c.length - 1][0]) return (tideMem[key] = c); }
      throw e;
    }
    if (!j.predictions) throw new Error('no tide predictions');
    ev = j.predictions.map(q => [Date.UTC(+q.t.slice(0, 4), +q.t.slice(5, 7) - 1, +q.t.slice(8, 10), +q.t.slice(11, 13), +q.t.slice(14, 16)), +q.v, q.type === 'H' ? 1 : 0]);
    const ks = []; for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (k && k.startsWith('sfc.tg.')) ks.push(k); }
    ks.sort((a, b) => a.slice(-8).localeCompare(b.slice(-8))); while (ks.length > 45) localStorage.removeItem(ks.shift());   // about 3 days of every station
    store.set(key, ev);
  }
  return (tideMem[key] = ev);
}
async function tideAt(lat, lon, when) {
  const st = nearestTide(lat, lon); if (!st || st.d > 75 * 1852) return null;   // (another coast's tide would be wrong, not rough)
  // privacy: if this station's table isn't saved yet, load every station's table at once, so no request points at where you are
  const p = laParts(new Date(when - 864e5)), key = `tg.${st.id}.${p.year}${p.month}${p.day}`;
  if (!tideMem[key] && !store.get(key, null)) await Promise.all(TIDE_ST.map(s => tideEvents(s[0], when).catch(() => null)));
  return tideFrom(st, await tideEvents(st.id, when), when);
}
function tideFrom(st, ev, when) {   // the tide at `when` from a station's hi/lo table
  for (let k = 0; k < ev.length - 1; k++) if (ev[k][0] <= when && when <= ev[k + 1][0]) {
    const a = ev[k], b = ev[k + 1], f = (when - a[0]) / (b[0] - a[0]), h = a[1] + (b[1] - a[1]) * (1 - Math.cos(Math.PI * f)) / 2;
    return { station: st.name, id: st.id, ft: +h.toFixed(1), rising: b[2] === 1, since: a[2] ? 'high' : 'low', sinceMin: Math.round((when - a[0]) / 6e4), next: { type: b[2] ? 'high' : 'low', t: b[0], ft: b[1] },
      swing: +Math.abs(b[1] - a[1]).toFixed(1) };   // feet between this low and high: big swings run more current
  }
  return null;
}
// v0.36.0, the Log book's fill-in: the tide from a table already saved on this phone for the nearest station, never a request
function tideSaved(lat, lon, when) {
  const st = nearestTide(lat, lon); if (!st || st.d > 75 * 1852) return null;
  for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); if (!k || !k.startsWith(`sfc.tg.${st.id}.`)) continue;
    const c = store.get(k.slice(4), null); if (Array.isArray(c) && c.length > 1 && c[0][0] <= when && when <= c[c.length - 1][0]) { const td = tideFrom(st, c, when); if (td) return td; } }
  return null;
}
const fmtHrs = m => m < 60 ? `${m} min` : `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`;
const tideWord = td => td.rising ? 'incoming' : 'outgoing';
const tideText = td => !td ? '—' : `${tideWord(td)}, ${fmtHrs(td.sinceMin)} after ${td.since} (${td.ft.toFixed(1)} ft${td.swing != null ? `, ${td.swing} ft swing` : ''})`;
const MOON_ICON = { 'New moon': '🌑', 'Waxing crescent': '🌒', 'First quarter': '🌓', 'Waxing gibbous': '🌔', 'Full moon': '🌕', 'Waning gibbous': '🌖', 'Last quarter': '🌗', 'Waning crescent': '🌘' };
// save the day's tide tables for every station while there's signal, so catches logged offshore still get their tide
function tidePrefetch() {
  const today = laDay(new Date()); if (navigator.onLine === false || store.get('tgDay', '') === today || tidePaused()) return;
  let left = TIDE_ST.length, ok = 0;
  TIDE_ST.forEach((st, i) => setTimeout(() => tideEvents(st[0], Date.now()).then(() => ok++, () => {}).finally(() => { if (!--left && ok === TIDE_ST.length) store.set('tgDay', today); }), 300 * i));
}
function sunPhase(lat, lon, when) {
  const d = new Date(when), p = laParts(d), s = sunTimes(new Date(Date.UTC(+p.year, +p.month - 1, +p.day, 20)), lat, lon), t = +d, mn = x => Math.round(x / 6e4);
  if (t < s.dawn) return { phase: 'night', txt: 'before first light' };
  if (t < s.rise) return { phase: 'dawn', txt: `${fmtHrs(mn(s.rise - t))} before sunrise` };
  if (t < s.set) { const a = mn(t - s.rise), b = mn(s.set - t); return { phase: 'day', txt: a <= b ? `${fmtHrs(a)} after sunrise` : `${fmtHrs(b)} before sunset` }; }
  if (t < s.dusk) return { phase: 'dusk', txt: `${fmtHrs(mn(t - s.set))} after sunset` };
  return { phase: 'night', txt: 'after dark' };
}

// ---------- catch log (IndexedDB: entries and photos stay on this phone) ----------
const DB = (() => {
  let dbp = null;
  const open = () => dbp || (dbp = new Promise((res, rej) => { const r = indexedDB.open('sfc', 1);
    r.onupgradeneeded = () => { const db = r.result; if (!db.objectStoreNames.contains('log')) db.createObjectStore('log', { keyPath: 'id' }); if (!db.objectStoreNames.contains('photos')) db.createObjectStore('photos'); };
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }));
  const run = async (name, mode, fn) => { const db = await open(); return new Promise((res, rej) => { const tx = db.transaction(name, mode), rq = fn(tx.objectStore(name)); tx.oncomplete = () => res(rq ? rq.result : undefined); tx.onerror = () => rej(tx.error); tx.onabort = () => rej(tx.error); }); };
  return { all: () => run('log', 'readonly', s => s.getAll()), put: e => run('log', 'readwrite', s => s.put(e)), del: id => run('log', 'readwrite', s => s.delete(id)),
    mend: (id, fn) => run('log', 'readwrite', s => { const q = s.get(id); q.onsuccess = () => { const e = q.result && fn(q.result); if (e) s.put(e); }; }),   // read and written in one step, so an edit made meanwhile is never undone; fn returns the changed entry, or nothing
    photo: id => run('photos', 'readonly', s => s.get(id)), putPhoto: (id, b) => run('photos', 'readwrite', s => s.put(b, id)), delPhoto: id => run('photos', 'readwrite', s => s.delete(id)) };
})();
// ---------- iPhone app: a saved copy of everything personal, in the app's own files ----------
// iOS can clear an app's web storage when the phone runs low on space. So the iPhone app also keeps marks, routes, tracks, the catch
// log and its photos as files inside the app (they ride along in the iPhone's own backup; nobody else can see them), and brings them
// back by itself if the web storage ever comes up empty. On the website none of this runs.
const MIRROR = 'mine/backup.json', MIRROR_PH = 'mine/photos';
let mirrorReady = false, mirrorT = null, mirrorBusy = false, mirrorLast = 0, mirrorPhotos = false;
function mirrorSoon(ms = 2500) { if (!NATIVE) return; clearTimeout(mirrorT); mirrorT = setTimeout(mirrorNow, ms); }
async function mirrorNow() {
  clearTimeout(mirrorT); mirrorT = null;
  if (!NATIVE || !mirrorReady || mirrorBusy) { if (NATIVE) mirrorSoon(); return; }
  mirrorBusy = true;
  try {
    const log = await DB.all().catch(() => null); if (!log) return;   // never replace the copy with nothing because the database didn't open
    const any = log.some(e => e.photo);   // the photos folder is only looked at when there are (or just were) photos: a missing folder logs an error
    const have = new Set(any || mirrorPhotos ? await SFCN.list(MIRROR_PH).catch(() => []) : []), need = new Set(); mirrorPhotos = any || have.size > 0;
    for (const e of log) {
      if (!e.photo) continue; const f = e.photo + '.txt'; need.add(f); if (have.has(f)) continue;
      const b = await DB.photo(e.photo).catch(() => null); if (b) await SFCN.write(`${MIRROR_PH}/${f}`, await blobToData(b));
    }
    for (const f of have) if (!need.has(f)) SFCN.remove(`${MIRROR_PH}/${f}`).catch(() => {});
    const n = marks.length + routes.length + tracks.length + log.length;
    if (mirrorLast >= 3 && n < mirrorLast / 2) await SFCN.remove(MIRROR + '.prev').catch(() => {}).then(() => SFCN.rename(MIRROR, MIRROR + '.prev')).catch(() => {});   // big drop: keep the previous copy too
    await SFCN.write(MIRROR, JSON.stringify({ app: 'socal-fish-charts', v: 1, exported: new Date().toISOString(), marks, routes, tracks, log, ...groupsOut() }));
    mirrorLast = n; store.set('mirrorT', Date.now());
  } catch (e) { console.warn('saved copy', e); mirrorSoon(30000); }
  finally { mirrorBusy = false; }
}
async function mirrorCheck() {   // at start-up, before anything is written over the copy
  if (!NATIVE || mirrorReady) return;
  try {
    const txt = store.get('mirrorT', 0) ? null : await SFCN.read(MIRROR).catch(() => null);   // no marker: first run, or iOS cleared web storage
    const d = txt ? JSON.parse(txt) : null, has = k => Array.isArray(d && d[k]) && d[k].length;
    if (d && (has('marks') || has('routes') || has('tracks') || has('log'))) {
      const photos = {};
      for (const e of Array.isArray(d.log) ? d.log : []) if (e && typeof e.photo === 'string') { const ph = await SFCN.read(`${MIRROR_PH}/${e.photo}.txt`).catch(() => null); if (ph) photos[e.photo] = ph; }
      d.photos = photos;
      await restoreFile(new File([JSON.stringify(d)], 'saved-copy.json', { type: 'application/json' }));
      toast('Your spots and catch log came back from the copy saved inside the app.', 6000);
    }
    const log = await DB.all().catch(() => []); mirrorLast = marks.length + routes.length + tracks.length + log.length;
  } catch (e) { console.warn('saved copy check', e); }
  mirrorReady = true; mirrorSoon(500);
}
if (NATIVE) {   // anything that changes marks, routes, tracks or the log schedules a fresh copy
  const set0 = store.set; store.set = (k, v) => { const ok = set0.call(store, k, v); if (k === 'marks' || k === 'routes' || k === 'tracks' || k === 'crews') mirrorSoon(); return ok; };
  for (const k of ['put', 'del', 'putPhoto', 'delPhoto']) { const f = DB[k]; DB[k] = (...a) => f(...a).then(r => { mirrorSoon(); return r; }); }
  document.addEventListener('visibilitychange', () => { if (document.hidden && mirrorT) mirrorNow(); });   // leaving the app: write now
}
const SPECIES = ['Yellowtail', 'Calico bass', 'Sand bass', 'Spotted bay bass', 'White seabass', 'Halibut', 'Sheephead', 'Rockfish', 'Vermilion rockfish', 'Bocaccio', 'Lingcod',
  'Sculpin', 'Whitefish', 'Triggerfish', 'Bonito', 'Barracuda', 'Black sea bass', 'Bonefish', 'Striped bass',
  'Bluefin tuna', 'Yellowfin tuna', 'Skipjack', 'Albacore', 'Dorado', 'Striped marlin', 'Swordfish', 'Opah', 'Wahoo', 'Chinook salmon', 'Coho salmon', 'Lobster',
  'Sardine', 'Mackerel', 'Squid', 'Leopard shark', 'Thresher shark', 'Mako shark'];   // (v0.36: bait and the sharks, for Log a catch's groups)
// v0.36: Log a catch's fish picker, in Kyle's four groups (Dec 13, 11:59 AM; the fish in each, 11:18 PM). Only Log a catch uses these;
// Layers › Target species and the Trip plan keep their own groups.
const LOG_GROUPS = [
  ['pelagic', 'Pelagic', ['Yellowtail', 'Bluefin tuna', 'Yellowfin tuna', 'Skipjack', 'Albacore', 'Dorado', 'Wahoo', 'Bonito', 'Barracuda', 'White seabass',
    'Chinook salmon', 'Coho salmon', 'Striped marlin', 'Swordfish', 'Opah', 'Thresher shark', 'Mako shark']],
  ['inshore', 'Inshore', ['Calico bass', 'Sand bass', 'Spotted bay bass', 'Halibut', 'Sheephead', 'Black sea bass', 'Triggerfish', 'Striped bass', 'Bonefish', 'Leopard shark', 'Lobster']],
  ['deepwater', 'Deepwater', ['Rockfish', 'Vermilion rockfish', 'Bocaccio', 'Lingcod', 'Sculpin', 'Whitefish']],
  ['bait', 'Bait', ['Sardine', 'Mackerel', 'Squid']]];
const LOG_RECENT = 5;
// a typed fish that matches a known one (any capitalization) becomes that one, so "bonito" and "Bonito" count together in Patterns
const canonSpecies = v => { const t = String(v || '').trim().replace(/\s+/g, ' ').slice(0, 40); if (!t) return '';
  return [...SPECIES, ...store.get('logSpecies', [])].find(s => s.toLowerCase() === t.toLowerCase()) || t.charAt(0).toUpperCase() + t.slice(1); };
const BAITS = ['Live squid', 'Sardine', 'Anchovy', 'Mackerel', 'Yo-yo iron', 'Surface iron', 'Swimbait', 'Plastic', 'Bucktail', 'Flylined bait', 'Dropper loop', 'Knife jig'];
const METHODS = ['Drift', 'Anchored', 'Slow troll', 'Kelp line', 'Yo-yo', 'Fly-line', 'Dropper loop', 'Trap', 'Hoop net'];
// Kyle, Dec 22, 4:24 PM: a catch without GPS saves as "No position" (lat and lon null) and is placed later. Whatever measures from a catch asks hasPos first.
const hasPos = e => !!e && okNum(e.lat, -90, 90) && okNum(e.lon, -180, 180), posOf = e => hasPos(e) ? L.latLng(e.lat, e.lon) : null;
let catches = [], lastFix = null, logFilter = 'All', openEntry = null, openAsk = 0;   // openAsk: catches tapped on the map, counted (the Log book page opens the details on each tap)
const catchesL = L.layerGroup();
const curSimple = w => !w ? null : /uphill/i.test(w) ? 'uphill' : /downhill/i.test(w) ? 'downhill' : 'slack or cross';
const soon = (p, ms = 5000) => Promise.race([p, new Promise(r => setTimeout(() => r(undefined), ms))]);   // v0.18.4: on a weak signal a catch is saved without the slow extras, not held up by them
async function captureConditions(ll, when) {
  const live = Math.abs(Date.now() - when) < 6 * 3600e3, c = { live };
  if (!ll) { const mo = moon(new Date(when)); c.moon = { name: mo.name, lit: Math.round(mo.lit * 100) }; return c; }   // no position: the moon is the same everywhere, nothing else is
  const port = SP.ports[S.port];
  if (port) { const pp = L.latLng(port.lat, port.lon); c.port = { n: port.n, nm: +nmBetween(pp, ll).toFixed(1), brg: Math.round(bearing(pp, ll)) }; }
  const sp = visibleSpots().map(s => ({ s, d: nmBetween(L.latLng(s.lat, s.lon), ll) })).sort((a, b) => a.d - b.d)[0];
  if (sp && sp.d < 3) c.spot = { n: sp.s.n, nm: +sp.d.toFixed(1) };
  await soon(loadBlocks().catch(() => {})); const bk = blockAt(ll); if (bk) c.block = bk.id;
  c.sun = sunPhase(ll.lat, ll.lng, when); const mo = moon(new Date(when)); c.moon = { name: mo.name, lit: Math.round(mo.lit * 100) };
  if (live) {   // satellite, radar and buoy readings only describe "now", so they're saved for catches logged within 6 hours
    const tt = todayTemp(), t = tt ? tt(ll.lat, ll.lng) : null; if (t != null) c.sst = { f: +t.toFixed(1), day: tempsDay(), ...(tempsBlend() ? { src: 'blend' } : {}) };   // src: a chart without the sharp map (review, Dec 13)
    const ch = chlNow ? chlNow(ll.lat, ll.lng) : null; if (ch != null) c.chl = { mg: +(10 ** ch).toFixed(2) };
    const c0 = (C || BC) && !bayAt(ll.lat, ll.lng) ? curAt(ll.lat, ll.lng, 'now') : null, cn = curDesc(c0); if (cn) { const cg = curGrid(c0); c.cur = { kn: +cn.kn.toFixed(2), dir: Math.round(cn.dir), word: cn.word, comp: cn.comp, at: cn.baja || !C ? new Date(Math.round(Date.now() / 36e5) * 36e5).toISOString().slice(0, 16) + 'Z' : (cg || C.G[0]).nowEnd }; if (cn.model) c.cur.model = true; if (cn.baja) c.cur.src = 'navy'; }   // (fixes-data: at, the hour of the grid it came from)
    const wv = nearestObs(ll, 'waveFt'); if (wv) c.waves = { ft: wv.waveFt, s: wv.waveS, dir: wv.waveDir, at: wv.name, nm: +wv.nm.toFixed(0) };
    const wd = nearestObs(ll, 'windKn'); if (wd) c.wind = { kn: Math.round(wd.windKn), dir: wd.windDir, gust: wd.gustKn != null ? Math.round(wd.gustKn) : null, at: wd.name, nm: +wd.nm.toFixed(0) };
    const bw = nearestObs(ll, 'waterF'); if (bw) c.buoy = { f: bw.waterF, at: bw.name, nm: +bw.nm.toFixed(0) };
  }
  let ft = depthAt(ll); if (ft === undefined) { try { ft = await soon(fetchDepth(ll, true)); } catch (e) { ft = undefined; } }
  if (ft != null) c.depthFt = Math.round(ft);
  try { const td = await soon(tideAt(ll.lat, ll.lng, when)); if (td !== undefined) c.tide = td; } catch (e) { /* offline: no tide */ }
  return c;
}
// what you saw yourself (current, gauge temperature, water color): saved with an entry, beside the app's readings
const SEEN_CUR = { uphill: 'uphill', downhill: 'downhill', slack: 'slack', cross: 'sideways' }, SEEN_STR = { light: 'light', medium: 'medium', strong: 'ripping' },
  SEEN_COLOR = { blue: 'blue', 'blue-green': 'blue-green', green: 'green', off: 'off-color' };
const seenCurBucket = v => v === 'uphill' || v === 'downhill' ? v : 'slack or cross';   // same buckets as curSimple
function seenText(x) {
  if (!x) return ''; const a = [];
  if (x.cur || x.str) a.push(`current ${[SEEN_CUR[x.cur], SEEN_STR[x.str]].filter(Boolean).join(', ')}`);
  if (x.f != null) a.push(`${x.f.toFixed(1)}°F on the gauge`); if (x.color) a.push(`${SEEN_COLOR[x.color]} water`);
  return a.join(' · ');
}
const sanitizeSeen = x => { if (!x || typeof x !== 'object') return null; const o = {};
  if (SEEN_CUR[x.cur]) o.cur = x.cur; if (SEEN_STR[x.str]) o.str = x.str; if (okNum(x.f, 30, 100)) o.f = +x.f.toFixed(1); if (SEEN_COLOR[x.color]) o.color = x.color;
  return Object.keys(o).length ? o : null; };
// The readings a catch had before its place or time was changed (cond.was): shown in words with how far off they are, never counted for the new place.
function wasText(w) {
  const got = condRows({ ...w, was: undefined, live: true }).map(([a, b]) => `${a} ${b}`).join(' · ');
  return `${got}. Read ${w.nm >= .1 ? `${w.nm.toFixed(1)} nm from here` : 'here'}${w.t ? `, ${fmtStamp.format(new Date(w.t))}` : ''}, before you changed this catch. Not counted for this place and time.`;
}
function condRows(c) {
  if (!c) return [];
  const r = [];
  if (c.depthFt != null) r.push(['Depth', c.depthFt > 0 ? `${c.depthFt} ft · ${(c.depthFt / 6).toFixed(c.depthFt < 60 ? 1 : 0)} fm` : 'land or dry']);
  if (c.sst) r.push(['Water', `${c.sst.f.toFixed(1)}°F${c.sst.src === 'blend' ? ' (NASA’s blend: no sharp map that day)' : ''}${c.buoy ? ` (buoy ${c.buoy.at}: ${c.buoy.f.toFixed(1)}°F)` : ''}`]);
  if (c.cur) r.push(['Current', `${c.cur.word === 'Slack' ? 'Slack' : `${c.cur.word} · ${c.cur.kn.toFixed(1)} kn toward ${c.cur.comp || fromDir(c.cur.dir)}`}`]);
  if (c.tide) r.push(['Tide', `${tideText(c.tide)} · ${c.tide.station}`]);
  if (c.sun) r.push(['Light', c.sun.txt]);
  if (c.moon) r.push(['Moon', `${MOON_ICON[c.moon.name] || ''} ${c.moon.name}, ${c.moon.lit}% lit`.trim()]);
  if (c.waves) r.push(['Waves', `${c.waves.ft.toFixed(1)} ft${c.waves.s ? ` @ ${c.waves.s} s` : ''}${c.waves.dir != null ? ` from ${fromDir(c.waves.dir)}` : ''} (${c.waves.at})`]);
  if (c.wind) r.push(['Wind', `${c.wind.kn} kn${c.wind.dir != null ? ` from ${fromDir(c.wind.dir)}` : ''}${c.wind.gust != null ? `, gusts ${c.wind.gust}` : ''} (${c.wind.at})`]);
  if (c.chl) r.push(['Water color', `${c.chl.mg.toFixed(2)} mg/m³`]);
  if (c.spot) r.push(['Near', `${c.spot.n} (${c.spot.nm.toFixed(1)} nm)`]);
  if (c.port) r.push(['From', `${c.port.nm.toFixed(1)} nm at ${brg3(c.port.brg)}°T from ${c.port.n}`]);
  if (c.block) r.push(['CDFW block', String(c.block)]);
  if (c.was && !Object.keys(readsOf(c)).length) r.push(['First readings', wasText(c.was)]);   // (a catch with its own readings doesn't show the ones set aside)
  else if (!c.live) r.push(['Note', 'Logged later: water temp, current, waves and wind are only saved for catches logged within 6 hours.']);
  return r;
}
// v0.36.0 (Log book slice 6): a catch missing its moon or light gets them worked out from its time and position, and a missing tide from
// a table already saved on the phone (no request). Saved into the record and marked in cond.filled; a saved reading is never replaced.
let fillBusy = false;
async function logFill() {
  if (fillBusy || logFailed) return 0; fillBusy = true; let n = 0;
  try {
    const missing = e => {   // what can be worked out for this catch; null = nothing
      const when = Date.parse(e.t); if (!okNum(e.lat, -90, 90) || !okNum(e.lon, -180, 180) || !Number.isFinite(when)) return null;
      const c = e.cond && typeof e.cond === 'object' ? e.cond : {}, add = {};
      if (!c.moon) { const mo = moon(new Date(when)); add.moon = { name: mo.name, lit: Math.round(mo.lit * 100) }; }
      if (!c.sun) add.sun = sunPhase(e.lat, e.lon, when);
      if (!c.tide) { const td = tideSaved(e.lat, e.lon, when); if (td) add.tide = td; }
      return Object.keys(add).length ? add : null;
    };
    for (const { id } of (await DB.all()).filter(missing)) {
      let did = false;
      try {
        await DB.mend(id, e => { const add = missing(e); if (!add) return null; did = true;
          const c = e.cond && typeof e.cond === 'object' ? e.cond : {}, filled = Object.assign({}, c.filled); for (const k of Object.keys(add)) filled[k] = true;
          e.cond = Object.assign(c, add, { filled }); return e; });
        if (did) n++;
      } catch (err) { console.warn('fill-in', err); }
    }
    n += await tideFillOld();
  } catch (err) { console.warn('fill-in', err); }
  finally { fillBusy = false; }
  if (n) await loadCatches();
  return n;
}
// Kyle, Dec 14, 7:42 AM: the tide for older catches (no table on the phone covers them) from NOAA's predictions for those dates: the same request the
// app already makes (hi/lo, 4 days from the day before, every station at once, so no request points at a catch), one set for each 4-day window the
// catches need (a catch inside a window already asked for uses it), at most FILL_WINDOWS sets a visit, one request at a time. Saved on the phone like
// every table; the first failed request stops the asking for this visit, and a 403 or 429 pauses it a day (tideLoad). A saved reading is never replaced.
const FILL_WINDOWS = 3;
async function tideFillOld() {
  if (navigator.onLine === false || tidePaused()) return 0;
  const need = [];
  for (const e of await DB.all()) {
    const when = Date.parse(e.t); if (e.obs || (e.cond && e.cond.tide) || !okNum(e.lat, -90, 90) || !okNum(e.lon, -180, 180) || !Number.isFinite(when)) continue;
    const st = nearestTide(e.lat, e.lon); if (st && st.d <= 75 * 1852) need.push({ id: e.id, when, st, at: `${e.t}|${e.lat}|${e.lon}` });
  }
  if (!need.length) return 0;
  need.sort((a, b) => a.when - b.when); const wins = [];
  for (const x of need) {   // a window runs 96 hours from 00:00 GMT of the day before its first catch (San Diego date), as tideEvents asks
    const w = wins.find(q => x.when >= q.t0 + 6 * 36e5 && x.when <= q.t0 + 88 * 36e5); if (w) { w.es.push(x); continue; }
    if (wins.length >= FILL_WINDOWS) continue;
    const p = laParts(new Date(x.when - 864e5)); wins.push({ when: x.when, t0: Date.UTC(+p.year, +p.month - 1, +p.day), es: [x] });
  }
  const got = new Map(); let stop = false;
  for (const w of wins) {
    const evs = {};
    for (const s of TIDE_ST) { try { evs[s[0]] = await tideEvents(s[0], w.when); } catch (err) { stop = true; break; } }
    for (const x of w.es) { const ev = evs[x.st.id], td = ev ? tideFrom(x.st, ev, x.when) : null; if (td) got.set(x.id, { td, at: x.at }); }
    if (stop) break;
  }
  let n = 0;
  for (const [id, g] of got) {   // read again: an edit made meanwhile is kept, and only a tide still missing is filled
    let did = false;
    try {
      await DB.mend(id, e => { if ((e.cond && e.cond.tide) || g.at !== `${e.t}|${e.lat}|${e.lon}`) return null; did = true;   // (moved or re-timed meanwhile: that tide was for the old place)
        const c = e.cond && typeof e.cond === 'object' ? e.cond : {}; e.cond = Object.assign(c, { tide: g.td, filled: Object.assign({}, c.filled, { tide: true }) }); return e; });
      if (did) n++;
    } catch (err) { console.warn('fill-in', err); }
  }
  return n;
}
let logFailed = false; const logSubs = [];   // logFailed: the log couldn't be read (storage blocked); logSubs: the Log book page (logpage.js), told of every change
async function loadCatches() { try { catches = (await DB.all()).sort((a, b) => b.t.localeCompare(a.t)); logFailed = false; } catch (e) { catches = []; logFailed = true; } drawCatches(); renderLog(); planInit();
  for (const f of logSubs) try { f(); } catch (e) { console.error(e); } }   // the plan's fish list puts the fisherman's own fish first
function drawCatches() {
  catchesL.clearLayers();
  for (const e of catches) {
    if (!hasPos(e)) continue;
    const m = L.marker([e.lat, e.lon], { pane: 'marks', icon: L.divIcon({ className: '', html: `<div class="ck">${e.obs ? '👁' : '🎣'}</div>`, iconSize: [28, 28], iconAnchor: [14, 14] }) });
    m.bindTooltip(esc(e.obs ? `Conditions${e.seen && e.seen.cur ? ': current ' + SEEN_CUR[e.seen.cur] : ''}` : `${e.species}${e.count > 1 ? ' ×' + e.count : ''}`), { className: 'lbl', direction: 'right', offset: [12, 0] });
    m.on('click', ev => { L.DomEvent.stopPropagation(ev); if (measuring) { addRoutePt(L.latLng(e.lat, e.lon)); return; } showEntry(e.id); });
    catchesL.addLayer(m);
  }
}
// --- form ---
let form = null;
const pad2 = n => String(n).padStart(2, '0');
// v0.18.4: the catch form's time box is in Pacific time, like every other time in the app. It used to follow the phone's own zone.
const toLocalInput = ms => { const p = laParts(new Date(ms)); return `${p.year}-${p.month}-${p.day}T${pad2(+p.hour % 24)}:${p.minute}`; };
const laInputMs = v => { const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(v || ''); if (!m) return NaN; const want = Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]); let t = want;
  for (let k = 0; k < 2; k++) { const p = laParts(new Date(t)); t += want - Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour % 24, +p.minute); } return t; };
function openForm(ll, src, entry = null, finding = false) {   // ll null: no position (yet); finding: GPS has been asked
  if (placing) placing.end();
  const last = store.get('logLast', {});
  form = { ll, src, entry, cond: entry ? entry.cond : null, photo: entry ? entry.photo : null, newPhoto: null, species: entry && !entry.obs ? entry.species : (last.species || 'Calico bass'),
    obs: !!(entry && entry.obs), seen: entry && entry.seen ? { ...entry.seen } : {},
    count: entry ? entry.count : 1, kept: entry ? entry.kept : (last.kept || 'kept'), unit: entry && entry.size ? entry.size.u : (last.unit || 'lb') };
  // v0.36: Recent (the last five different fish logged, newest first), then Kyle's groups, then "Your fish" (typed ones), Other… and No fish
  const recent = []; for (const e of catches) if (!e.obs && e.species && !recent.includes(e.species)) { recent.push(e.species); if (recent.length >= LOG_RECENT) break; }
  const grouped = new Set(LOG_GROUPS.flatMap(g => g[2])), yours = [...new Set(store.get('logSpecies', []))].filter(x => x && !grouped.has(x));
  if (form.species && !grouped.has(form.species) && !yours.includes(form.species)) yours.push(form.species);   // an old catch's own name stays
  const chip = s => `<button type="button" data-s="${esc(s)}">${fishImg(s, 30, 'lfart')}${esc(s)}</button>`;
  const grp = (k, h, list) => list.length ? `<div class="lfgrp" data-g="${k}" role="group" aria-label="${esc(h)}"><div class="lfgh">${esc(h)}</div><div class="chips small">${list.map(chip).join('')}</div></div>` : '';
  $('#lfSpecies').innerHTML = grp('recent', 'Recent', recent) + LOG_GROUPS.map(([k, h, list]) => grp(k, h, list)).join('') + grp('yours', 'Your fish', yours)
    + '<button type="button" class="other" data-other="1">Other…</button><button type="button" class="obs" data-obs="1"><i class="ic ic-eye" aria-hidden="true"></i> No fish, just conditions</button>';
  $('#lfSpecies').scrollTop = 0;
  form.other = false; $('#lfOther').value = ''; $('#lfOther').hidden = true;
  $('#lfBaitList').innerHTML = [...new Set([...store.get('logBaits', []), ...BAITS])].map(b => `<option value="${esc(b)}">`).join('');
  $('#methodList').innerHTML = [...new Set([...store.get('logMethods', []), ...METHODS])].map(b => `<option value="${esc(b)}">`).join('');
  $('#lfBait').value = entry ? (entry.bait || '') : (last.bait || ''); $('#lfMethod').value = entry ? (entry.method || '') : (last.method || '');
  $('#lfSize').value = entry && entry.size ? entry.size.v : ''; $('#lfNotes').value = entry ? (entry.notes || '') : '';
  $('#lfTime').value = toLocalInput(entry ? Date.parse(entry.t) : Date.now());
  $('#lfPhoto').value = ''; $('#lfLL').value = ''; $('#lfThumb').hidden = true; $('#lfSeenF').value = form.seen.f != null ? form.seen.f : '';
  if (form.photo) DB.photo(form.photo).then(b => { if (b && form) { $('#lfThumb').src = URL.createObjectURL(b); $('#lfThumb').hidden = false; } }).catch(() => {});
  $('#lfDelete').hidden = !entry;
  form.src = src; form.ways = !ll && !finding;
  formUI(); $('#logForm').hidden = false; $('#lfSave').disabled = false;
  // v0.36: one tap logs 1 of the last fish, kept or released as last time, here (Kyle, Dec 13, 11:27 AM). A new catch only, after a first
  // one, with the log readable; any change in the form hides it (Save then saves what's on screen).
  const q = $('#lfQuick'), one = !entry && !logFailed && !!last.species && !!form.species;
  q.hidden = !one;
  if (one) form.quick = true;
  $('#logForm .lf-body').scrollTop = 0;
  if (finding) findMe(); else drawWhere();
  if (entry) renderCond(entry.cond); else refreshCond();
}
// ---------- where a catch was (Kyle, Dec 22: "Either use location, input cordinates, use existing spots, or drag and drop a pin on the map") ----------
// The same for a new catch and a saved one. Everything here stays on the phone, like the rest of the log.
const PLACE_FROM = { gps: 'your GPS position', edit: 'saved position', spot: 'the spot (from Spot match)', tap: 'the spot you tapped', mark: 'from My spots', typed: 'coordinates you typed', pin: 'the pin you placed' };
const inBajaLand = (la, lo) => !!(BT && BT.rings && BT.rings.some(o => ringLL(o.r, la, lo)));
const placeOnLand = ll => onLand(ll.lat, ll.lng) || inBajaLand(ll.lat, ll.lng);
const homePort = () => (SP.ports || [])[S.port] || null;
function placeDoubt(ll) {   // a place worth asking about before it's used; '' = nothing odd
  if (!inBox(ll.lat, ll.lng)) return 'That’s outside the water this app covers.';
  if (placeOnLand(ll)) return 'That’s on land on the chart.';
  const p = homePort(), nm = p ? nmBetween(L.latLng(p.lat, p.lon), ll) : 0;
  return nm > 150 ? `That’s ${Math.round(nm)} nm from ${p.n}.` : '';
}
// One typed position, read by the same reader as Add spots and the plotter photos. It assumes north and west, so a typed S or E, or a minus sign on the latitude, is refused, never flipped.
function typedPlace(text) {
  const t = String(text || '').trim(); if (!t || /\b(south|east)\b/i.test(t) || /^\D*[-−]\s*\d/.test(t) || /\d[\s°º˚'’′"”″]*[SE](?![a-z])/i.test(t) || /(^|[^a-z])[SE]\s*\d/i.test(t)) return null;
  const hit = parseLine(t) || parseLine(ocrFix(t)); return hit ? L.latLng(hit.lat, hit.lon) : null;
}
function setPlace(ll, src, name = '', acc = null) {
  if (!form) return; stopSave(); $('#lfLL').value = ''; Object.assign(form, { ll, src, place: name, acc, finding: null, ways: false, way: '', gpsMiss: false });
  drawWhere(); refreshCond();
}
function findMe() {   // GPS: a fix that comes after the place was chosen another way, or after the form closed, changes nothing
  const f = form; if (!f) return;
  f.gpsMiss = false; f.way = ''; const typed0 = $('#lfLL').value;
  const job = f.finding = soon(gpsFix().catch(() => null), 12000);   // (a phone waiting on its own permission box may never answer)
  drawWhere();
  job.then(p => {
    if (form !== f || f.finding !== job) return; f.finding = null;
    const ll = p && Number.isFinite(p.coords.latitude) && Number.isFinite(p.coords.longitude) ? L.latLng(p.coords.latitude, p.coords.longitude) : null;
    if (ll) { if ($('#lfLL').value === typed0) $('#lfLL').value = ''; lastFix = { ll, t: Date.now() }; Object.assign(f, { ll, src: 'gps', place: '', acc: p.coords.accuracy, ways: f.ways && (!!f.way || !!placing) }); drawWhere(); refreshCond(); }   // (a list, the coordinates or the pin that's open stays open)
    else { f.gpsMiss = true; f.ways = true; drawWhere(); }
  });
}
function drawWhere() {
  const f = form; if (!f) return; const ll = f.ll, mine = ll && !f.entry && f.src !== 'mark' ? myMarkNear(ll) : null, box = $('#lfPos'), had = $('.lfwhere').contains(document.activeElement);
  const rough = f.src === 'gps' && f.acc > 100 ? `, within about ${f.acc < 900 ? `${Math.round(f.acc * 3.28084 / 50) * 50} ft` : `${(f.acc / 1852).toFixed(1)} nm`}` : '';
  const under = f.finding ? (ll ? 'Finding your position…' : 'You can fill in the rest while it looks.')
    : f.gpsMiss ? (ll ? 'GPS isn’t available. The place hasn’t changed.' : 'GPS isn’t available. Save now and add the place later. Water and wind are only saved if you add it within 6 hours.')
    : !ll ? (f.entry ? 'Set the place to add its water, wind and tide.' : 'Save now and add the place later, or set it here.')
    : f.src === 'gps' && placeOnLand(ll) ? `${PLACE_FROM.gps}${rough}. That’s on land: if you caught it somewhere else, change the place.` : (f.place ? `${f.place}, ` : '') + (PLACE_FROM[f.src] || 'saved position') + rough;
  box.innerHTML = `<strong>${ll ? esc(gps(ll)) : f.finding ? 'Finding your position…' : 'No position yet'}</strong> <span class="fine">${esc(under)}</span>${mine ? `<br><span class="lfat">At ${esc(mine.name)}</span>` : ''}`;
  $('#lfMove').hidden = !!f.ways; $('#lfMove').textContent = ll ? 'Change' : 'Set the place';
  $('#lfWays').hidden = !f.ways; $$('#lfWays button').forEach(b => { const on = b.dataset.way === f.way; b.classList.toggle('on', on); if (b.dataset.way === 'spots' || b.dataset.way === 'type') b.setAttribute('aria-expanded', String(on)); });
  $('#lfMine').hidden = f.way !== 'spots'; $('#lfType').hidden = f.way !== 'type';
  if (had && !f.ways) $('#lfMove').focus({ preventScroll: true });   // the button they used is gone: the keyboard stays here
  if (f.quick) $('#lfQuick').textContent = `Log 1 ${spLow(f.species)}, ${f.kept === 'released' ? 'released' : 'kept'}, ${f.src === 'spot' ? 'at the spot' : f.src === 'tap' ? 'where you tapped' : ll || f.finding ? 'here' : 'no position yet'}`;
}
const stopSave = () => { if (form && form.saving && !form.writing) { form.saving = null; $('#lfSave').disabled = false; formUI(); } };   // a Save still waiting for GPS or the readings
$('#lfMove').onclick = () => { if (!form) return; stopSave(); form.ways = true; drawWhere(); $('#lfWays button').focus({ preventScroll: true }); };
$('#lfWays').onclick = e => {
  const b = e.target.closest('button[data-way]'), f = form; if (!b || !f) return; const w = b.dataset.way; stopSave();
  if (w === 'gps') { findMe(); return; }
  f.gpsMiss = false;   // (only looking: GPS still counts until a place is chosen)
  if (w === 'map') { f.way = ''; drawWhere();
    placeOnMap({ from: f.ll || (lastFix && Date.now() - lastFix.t < 36e5 ? lastFix.ll : null), say: 'Drag the pin, or tap the map', snaps: true, done: (ll, n) => { if (form === f) setPlace(ll, n ? 'mark' : 'pin', n); },
      after: () => { if (form === f) $('#lfWays button[data-way="map"]').focus({ preventScroll: true }); } }); return; }
  f.way = f.way === w ? '' : w; drawWhere();
  if (f.way === 'spots') { $('#lfMineQ').value = ''; drawMine(); }
  if (f.way === 'type') { readTyped(); $('#lfLL').focus(); }
};
function drawMine() {   // My spots, the nearest first
  const from = (form && form.ll) || (lastFix && lastFix.ll) || (homePort() ? L.latLng(homePort().lat, homePort().lon) : null), q = $('#lfMineQ').value.trim().toLowerCase();
  $('#lfMineQ').hidden = S.hide || marks.length <= 8;
  const rows = S.hide ? [] : marks.map((m, i) => ({ m, i, d: from ? nmBetween(from, L.latLng(m.lat, m.lon)) : null })).filter(x => !q || String(x.m.name || '').toLowerCase().includes(q)).sort((a, b) => a.d - b.d);
  $('#lfMineL').innerHTML = rows.map(x => `<button type="button" data-mine="${x.i}"><b>${esc(x.m.name || 'Spot')}</b><small>${x.d == null ? '' : `${x.d < 10 ? x.d.toFixed(1) : Math.round(x.d)} nm`}</small></button>`).join('')
    || `<p class="fine">${S.hide ? 'Your spots are hidden because Hide my stuff is on.' : marks.length ? 'No spot has that name.' : 'No saved spots yet.'}</p>`;
}
$('#lfMineQ').addEventListener('input', drawMine);
$('#lfMineL').onclick = e => { const b = e.target.closest('button[data-mine]'), m = b && marks[+b.dataset.mine]; if (m) setPlace(L.latLng(m.lat, m.lon), 'mark', m.name || 'Spot'); };
function readTyped() {   // what the app read, before it's used: a slip in one digit shows up as a wrong distance
  const v = $('#lfLL').value, ll = typedPlace(v), use = $('#lfLLUse'), out = $('#lfLLRead'); let doubt = '';
  if (!v.trim()) out.textContent = 'Like 33 22.100, 118 31.200 or 33.3683, -118.5200';
  else if (!ll) out.textContent = 'Can’t read that as a position off Southern California or Baja. Latitude first, then longitude.';
  else { const p = homePort(), at = p ? L.latLng(p.lat, p.lon) : null; doubt = placeDoubt(ll);
    out.innerHTML = `<b>${esc(gps(ll))}</b>${at ? `<br>${Math.round(nmBetween(at, ll))} nm at ${brg3(bearing(at, ll))}°T from ${esc(p.n)}` : ''}${doubt ? `<br><strong>${esc(doubt)} Use it anyway?</strong>` : ''}`; }
  use.disabled = !ll; use.textContent = doubt ? 'Use it anyway' : 'Use this place'; return ll;
}
$('#lfLL').addEventListener('input', () => { stopSave(); readTyped(); });
$('#lfLL').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); const u = $('#lfLLUse'); if (u.disabled) return; if (u.textContent === 'Use this place') u.click(); else u.focus(); } });   // a question is never answered by Enter
$('#lfLLUse').onclick = () => { const ll = readTyped(); if (ll) setPlace(ll, 'typed'); };
// The pin on the app's own map, with whatever map and saved tiles are showing. The form waits underneath, untouched.
let placing = null;
function placeOnMap({ from, say, snaps, done, after }) {   // done(place, the saved spot's name if it's exactly one of yours); after() runs however it ends
  if (placing) return;
  const was = [map.getCenter(), map.getZoom()], card = $('#placeCard'); $('#placeBar').textContent = say; card.setAttribute('aria-label', say);
  // a page over the map (the Log book, Home) puts the map out of reach: it's let go while the pin is placed, and put back after, unless Back changed the page
  const sec = document.body.dataset.sec, held = [$('#map'), card].map(el => [el, el.inert, el.getAttribute('aria-hidden')]);
  let at = null, name = '', pin = null;
  const show = () => {
    const d = placeDoubt(at), ft = depthAt(at);
    $('#plAt').innerHTML = `<strong>${esc(gps(at))}</strong>${name ? `<br>${esc(name)}, from My spots` : ''}${!d && ft > 0 ? `<br>${ftText(ft)}` : ''}${d ? `<br><strong>${esc(d)} Use it anyway?</strong>` : ''}`;
    $('#plUse').textContent = d ? 'Use it anyway' : 'Use this place';
  };
  const move = (ll, snap = true) => {
    at = L.latLng(ll.lat, ll.lng); name = '';
    if (snap && snaps && !S.hide) { const p = map.latLngToContainerPoint(at); let best = 22;   // on or beside one of your spots: exactly that spot
      for (const m of marks) { const d = map.latLngToContainerPoint([m.lat, m.lon]).distanceTo(p); if (d < best) { best = d; at = L.latLng(m.lat, m.lon); name = m.name || 'Spot'; } } }
    if (pin) pin.setLatLng(at); show();
  };
  const end = () => {
    if (!placing) return; placing = null; depthL.off('load', show); pin.remove(); card.hidden = true; document.body.classList.remove('placing'); map.setView(was[0], was[1], { animate: false });
    removeEventListener('popstate', end); document.removeEventListener('keydown', esc1);
    if (document.body.dataset.sec === sec) for (const [el, off, hid] of held) { el.inert = off; if (hid != null) el.setAttribute('aria-hidden', hid); }
    if (after) after();
  };
  const esc1 = e => { if (e.key === 'Escape') end(); };
  placing = { move, end };
  for (const [el] of held) { el.inert = false; el.removeAttribute('aria-hidden'); }
  document.body.classList.add('placing'); card.hidden = false; map.invalidateSize({ animate: false });
  if (from) map.setView(from, Math.max(map.getZoom(), 12), { animate: false });
  const start = map.getCenter();
  pin = L.marker(start, { pane: 'popupPane', draggable: true, autoPan: true, autoPanPadding: [40, 90], title: say, icon: L.divIcon({ className: 'placepin', html: '<i></i>', iconSize: [44, 56], iconAnchor: [22, 50] }) }).addTo(map);
  pin.on('drag', () => move(pin.getLatLng(), false)); pin.on('dragend', () => move(pin.getLatLng())); pin.on('click', e => L.DomEvent.stop(e));   // touching the pin isn't a tap on the map under it
  move(from || start, false); map.panBy([0, Math.round(card.offsetHeight / 2)], { animate: false });   // the pin sits in the middle of the map that shows above the card
  $('#plCancel').onclick = end; $('#plUse').onclick = () => { const ll = at, n = name; end(); done(ll, n); };
  depthL.on('load', show); addEventListener('popstate', end); document.addEventListener('keydown', esc1); $('#plUse').focus({ preventScroll: true });
}
// The readings that belong to one place and moment. A saved catch moved more than a quarter mile, or by more than an hour, never keeps them as its own:
// they're set aside in cond.was with how far off they are (and come back if it's moved back). Within 6 hours of the catch the new place is read as well.
const READ_KEYS = ['sst', 'chl', 'cur', 'waves', 'wind', 'buoy'], NEAR_NM = .25, NEAR_MS = 36e5;
const readsOf = c => Object.fromEntries(READ_KEYS.filter(k => c && c[k]).map(k => [k, c[k]]));
const HERE_KEYS = ['depthFt', 'block', 'spot', 'port'];   // what belongs to the place alone, whatever the time
const readAt = (x, r) => x && okNum(x.lat, -90, 90) && okNum(x.lon, -180, 180) && Number.isFinite(Date.parse(x.t)) ? { lat: +(+x.lat).toFixed(6), lon: +(+x.lon).toFixed(6), t: x.t, r: readsOf(r), filled: Object.fromEntries(Object.entries((r && r.filled) || {}).filter(([k]) => r[k])) } : null;   // where and when some readings were taken
async function condFor(e, ll, when) {
  if (!e) return captureConditions(ll, when);
  const old = e.cond && typeof e.cond === 'object' ? e.cond : {}, p0 = posOf(e), stay = p0 && ll ? nmBetween(p0, ll) < .001 : !p0 && !ll, same = when === Date.parse(e.t);
  if (e.cond && stay && same) return e.cond;
  const c = await captureConditions(ll, when).catch(err => { console.error(err); return captureConditions(null, when); });   // (a mistake while reading never costs a catch the readings it has)
  if (!ll || !p0) return c;
  // own: the readings it has now, measured from where they were taken (cond.from), so small steps never add up. was: the ones it came with, set aside earlier.
  const own = readAt(old.from, old) || readAt(e, old), was = readAt(old.was, old.was), has = x => !!x && Object.keys(x.r).length > 0, marks0 = o => Object.keys(o).length ? { filled: o } : {};
  const off = x => nmBetween(L.latLng(x.lat, x.lon), ll), late = x => Math.abs(when - Date.parse(x.t)), near = x => has(x) && off(x) <= NEAR_NM && late(x) <= NEAR_MS;
  const from = x => off(x) > .001 || late(x) ? { from: { lat: x.lat, lon: x.lon, t: x.t } } : {}, aside = x => has(x) ? { was: { lat: x.lat, lon: x.lon, t: x.t, nm: +off(x).toFixed(1), ...marks0(x.filled), ...x.r } } : {};
  // no signal: the same place's depth, and at the same moment its tide, still hold, each measured from where it was read (cond.held)
  const held = {}, readPlace = k => (old.held && readAt({ ...old.held[k], t: e.t }, null)) || { lat: p0.lat, lon: p0.lng };
  if (stay) for (const k of HERE_KEYS) if (old[k] != null) { c[k] = old[k]; if (k === 'depthFt' && old.held && old.held.depthFt) held.depthFt = old.held.depthFt; }
  for (const k of ['depthFt', 'tide']) if (c[k] == null && old[k] != null && (k === 'depthFt' || same)) {
    const x = readPlace(k), d = off(x); if (d > NEAR_NM) continue;
    c[k] = old[k]; if (d > .001) held[k] = { lat: +x.lat.toFixed(6), lon: +x.lon.toFixed(6) }; if (k === 'tide' && old.filled && old.filled.tide) c.filled = { tide: true };
  }
  if (Object.keys(held).length) c.held = held;
  const stand = x => { for (const k of READ_KEYS) delete c[k]; return Object.assign(c, x.r, { live: true }, marks0({ ...c.filled, ...x.filled }), from(x)); };   // the same water: the readings taken then stand
  if (near(own)) return Object.assign(stand(own), aside(was));
  if (near(was)) return stand(was);   // moved back
  const first = has(was) ? was : own; if (!has(first)) return c;
  if (c.live && late(first) <= NEAR_MS) for (const k of ['waves', 'wind', 'buoy']) if (first.r[k] && c[k] && first.r[k].at === c[k].at) c[k] = { ...first.r[k], nm: c[k].nm };   // the same buoy: its reading from then, not from now
  return Object.assign(c, aside(first));   // the ones it came with are never lost, and never counted here
}
function formWhen(f) {   // the time box, in ms; NaN = not a time. A saved catch whose box wasn't touched keeps its exact moment
  const v = $('#lfTime').value; return f.entry && v && v === toLocalInput(Date.parse(f.entry.t)) ? Date.parse(f.entry.t) : laInputMs(v);
}
const myMarkNear = ll => { let b = null; for (const m of marks) { const d = nmBetween(ll, L.latLng(m.lat, m.lon)); if (d <= .25 && (!b || d < b.d)) b = { name: m.name, d }; } return b; };   // My spots only, never friends'
const quickOff = () => { if (form && form.quick) { form.quick = false; $('#lfQuick').hidden = true; } };
function formUI() {
  const chips = $$('#lfSpecies button[data-s]'), known = chips.some(b => b.dataset.s === form.species);
  chips.forEach(b => b.classList.toggle('on', !form.obs && b.dataset.s === form.species));
  const oth = $('#lfSpecies button[data-other]'); if (oth) oth.classList.toggle('on', !form.obs && !!form.other && !known);
  const ob = $('#lfSpecies button[data-obs]'); if (ob) ob.classList.toggle('on', !!form.obs);
  for (const el of [$('#lfStep').closest('.lf-row'), $('#lfSize').closest('.lf-row')]) el.hidden = !!form.obs;   // no fish: no count, kept or size
  $('#lfTitle').textContent = form.entry ? (form.obs ? 'Edit conditions' : 'Edit catch') : (form.obs ? 'Log conditions' : 'Log a catch');
  $('#lfSave').textContent = form.obs ? 'Save conditions' : 'Save catch';
  for (const [id, k] of [['#lfSeenCur', 'cur'], ['#lfSeenStr', 'str'], ['#lfSeenColor', 'color']]) $$(id + ' button').forEach(b => b.classList.toggle('on', form.seen[k] === b.dataset.v));
  $$('#lfKept button').forEach(b => b.classList.toggle('on', b.dataset.k === form.kept));
  const nk = !form.obs && NO_KEEP[form.species], nkEl = $('#lfNoKeep');   // the two that can't be kept say so, louder if marked kept
  nkEl.hidden = !nk; if (nk) { setIc(nkEl, (form.kept === 'released' ? '🚫 ' : '⚠️ ') + nk); nkEl.classList.toggle('warn', form.kept !== 'released'); }
  $$('#lfUnit button').forEach(b => b.classList.toggle('on', b.dataset.u === form.unit));
  $('#lfCount').textContent = form.count;
}
async function refreshCond() {
  const f = form; if (!f) return; const when = formWhen(f), dl = $('#lfCond');
  if (!Number.isFinite(when)) { f.job = null; f.cond = null; dl.innerHTML = '<dt>—</dt><dd>Enter the date and time first.</dd>'; return; }
  dl.innerHTML = '<dt>…</dt><dd>reading the conditions</dd>';
  const job = f.job = condFor(f.entry, f.ll, when).catch(err => { console.error(err); return { live: false }; }), c = await job;
  if (f.job !== job) return; f.job = null; f.cond = c; if (form === f) renderCond(c);   // (a newer place or time is being read: this one is dropped)
}
const renderCond = c => { $('#lfCond').innerHTML = condRows(c).map(([a, b]) => `<dt>${esc(a)}</dt><dd>${emo(esc(b))}</dd>`).join('') || '<dt>—</dt><dd>no readings</dd>'; };
$('#lfSpecies').onclick = e => {
  if (!form) return;
  if (e.target.closest('button[data-obs]')) { form.obs = !form.obs; if (form.obs) { form.other = false; $('#lfOther').hidden = true; } formUI(); return; }
  form.obs = false;
  if (e.target.closest('button[data-other]')) {   // "Other…": type any fish; it gets its own button next time
    const inp = $('#lfOther'); form.other = true; inp.hidden = false; form.species = canonSpecies(inp.value); formUI(); inp.focus(); return; }
  const b = e.target.closest('button[data-s]'); if (!b) return;
  form.other = false; $('#lfOther').hidden = true; form.species = b.dataset.s; if (NO_KEEP[form.species]) form.kept = 'released'; formUI(); };
$('#logForm .lf-body').addEventListener('click', e => { const b = e.target.closest('button'); if (b && b.id !== 'lfQuick') quickOff(); }, true);
for (const ev of ['input', 'change']) $('#logForm .lf-body').addEventListener(ev, quickOff, true);
$('#lfQuick').onclick = () => { const f = form; if (!f || !f.quick) return; f.count = 1; if (f.kept === 'both') f.kept = 'kept'; saveForm(true); };
$('#lfOther').addEventListener('input', e => { if (!form) return; form.other = true; form.species = canonSpecies(e.target.value); formUI(); });
for (const [id, k] of [['#lfSeenCur', 'cur'], ['#lfSeenStr', 'str'], ['#lfSeenColor', 'color']])
  $(id).onclick = e => { const b = e.target.closest('button[data-v]'); if (!b || !form) return; form.seen[k] = form.seen[k] === b.dataset.v ? null : b.dataset.v; formUI(); };
$('#lfKept').onclick = e => { const b = e.target.closest('button[data-k]'); if (!b) return; form.kept = b.dataset.k; formUI(); };
$('#lfUnit').onclick = e => { const b = e.target.closest('button[data-u]'); if (!b) return; form.unit = b.dataset.u; formUI(); };
$('#lfStep').onclick = e => { const b = e.target.closest('button[data-d]'); if (!b) return; form.count = Math.max(1, Math.min(999, form.count + +b.dataset.d)); formUI(); };
$('#lfTime').addEventListener('change', () => { if (form) refreshCond(); });
$('#lfClose').onclick = () => { $('#logForm').hidden = true; form = null; };
$('#lfPhoto').addEventListener('change', async e => {
  const file = e.target.files && e.target.files[0]; if (!file || !form) return;
  if (file.size > 40e6) { toast('That photo is too big.'); return; }
  try { form.newPhoto = await shrinkPhoto(file); $('#lfThumb').src = URL.createObjectURL(form.newPhoto); $('#lfThumb').hidden = false; }
  catch (err) { toast('Couldn’t read that photo.'); }
});
// re-encode through a canvas: smaller files, and the camera's GPS position (EXIF) is dropped
async function shrinkPhoto(file) {
  const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = URL.createObjectURL(file); });
  const k = Math.min(1, 1400 / Math.max(img.naturalWidth, img.naturalHeight)), cv = document.createElement('canvas');
  cv.width = Math.round(img.naturalWidth * k); cv.height = Math.round(img.naturalHeight * k);
  cv.getContext('2d').drawImage(img, 0, 0, cv.width, cv.height); URL.revokeObjectURL(img.src);
  return new Promise((res, rej) => cv.toBlob(b => b ? res(b) : rej(new Error('encode')), 'image/jpeg', .82));
}
const remember = (key, v) => { if (!v) return; const a = store.get(key, []).filter(x => x !== v); a.unshift(v); store.set(key, a.slice(0, 20)); };
$('#lfSave').onclick = () => saveForm(false);
async function saveForm(quick) {
  const f = form; if (!f || f.saving) return;   // (saving: a second tap)
  if (!f.obs && !f.species) { toast('Type the fish under “Other…”, or tap one of the buttons.'); $('#lfOther').hidden = false; $('#lfOther').focus(); return; }
  if (!Number.isFinite(formWhen(f))) { toast('Enter the date and time first.'); $('#lfTime').focus(); return; }
  if ($('#lfLL').value.trim()) {   // typed but not used: never dropped without a word
    f.ways = true; f.way = 'type'; drawWhere(); readTyped();
    toast($('#lfLLUse').disabled ? 'Those coordinates can’t be read. Fix them or clear the box, then save.' : `The coordinates you typed aren’t used yet. Tap ${$('#lfLLUse').textContent}, or clear the box.`, 5000); $('#lfLL').scrollIntoView({ block: 'center' }); return; }
  $('#lfSave').disabled = true; const turn = f.saving = {}, asked = !!f.finding;
  try {
    // GPS still looking, or the place or time just changed: wait for it, so a catch is never saved with another place's water. Closing the form meanwhile saves nothing.
    while (f.finding || f.job) { $('#lfSave').textContent = f.finding ? 'Finding your position…' : 'Reading the conditions…'; await (f.finding || f.job); await null; if (form !== f || f.saving !== turn) return; }
    if (asked && f.gpsMiss && (f.entry || f.ll)) { stopSave(); toast('GPS isn’t available, so the place hasn’t changed. Save again to keep it.', 5000); return; }   // they asked for a new place: the old one is never saved without a word
    const when = formWhen(f); if (!Number.isFinite(when)) { stopSave(); toast('Enter the date and time first.'); return; }   // (cleared while it waited)
    if (!f.cond) f.cond = await condFor(f.entry, f.ll, when); if (form !== f || f.saving !== turn) return;
    const size = parseFloat($('#lfSize').value), id = f.entry ? f.entry.id : 'c' + Date.now().toString(36), gauge = parseFloat($('#lfSeenF').value);
    const seen = sanitizeSeen({ ...f.seen, f: Number.isFinite(gauge) && gauge >= 40 && gauge <= 90 ? gauge : null });
    const e = { id, v: 1, t: new Date(when).toISOString(), lat: f.ll ? +f.ll.lat.toFixed(6) : null, lon: f.ll ? +f.ll.lng.toFixed(6) : null, src: f.src === 'edit' ? (f.entry && f.entry.src) || 'map' : f.ll ? f.src : 'none',
      species: f.obs ? 'Conditions only' : f.species, count: f.obs ? 0 : f.count, kept: f.obs ? null : f.kept,
      size: !f.obs && Number.isFinite(size) && size > 0 ? { v: +size.toFixed(1), u: f.unit } : null,
      bait: $('#lfBait').value.trim().slice(0, 60), method: $('#lfMethod').value.trim().slice(0, 60), notes: $('#lfNotes').value.trim().slice(0, 2000), photo: f.photo, cond: f.cond };
    if (f.obs) e.obs = true; if (seen) e.seen = seen;
    f.writing = true;   // from here it's being saved: nothing starts it a second time
    if (f.newPhoto) { const pid = 'p' + Date.now().toString(36); await DB.putPhoto(pid, f.newPhoto); if (f.photo) DB.delPhoto(f.photo).catch(() => {}); e.photo = pid; }
    await DB.put(e);
    remember('logBaits', e.bait); remember('logMethods', e.method);
    if (!f.obs) { if (!SPECIES.includes(e.species)) remember('logSpecies', e.species); store.set('logLast', { species: e.species, kept: e.kept, bait: e.bait, method: e.method, unit: f.unit }); }
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
    $('#logForm').hidden = true; form = null; await loadCatches();
    const c = e.cond || {};
    const msg = e.obs ? `Saved your conditions report${seen ? ' · ' + seenText(seen) : ''}`
      : `Logged ${e.species}${e.count > 1 ? ' ×' + e.count : ''}${c.sst ? ` · ${c.sst.f.toFixed(1)}°F` : ''}${c.depthFt ? ` · ${c.depthFt} ft` : ''}${c.tide ? ` · ${tideWord(c.tide)} tide` : ''}${hasPos(e) ? '' : ' · no position yet'}`;
    if (f.entry) toast(msg, 4000);
    else toastUndo(msg, async () => { try { await DB.del(e.id); if (e.photo) DB.delPhoto(e.photo).catch(() => {}); await loadCatches(); toast(e.obs ? 'Removed that report' : `Removed that ${e.species.toLowerCase()}`); } catch (err) { toast('Couldn’t undo that on this phone.'); } });   // v0.36: a new entry can be taken back
  } catch (err) { console.error(err); toast('Couldn’t save the catch on this phone (storage blocked?).', 5000); $('#lfSave').disabled = false; f.writing = false; if (form === f) { f.saving = null; formUI(); } }
}
$('#lfDelete').onclick = async () => {
  const f = form; if (!f || !f.entry) return;
  if ($('#lfDelete').dataset.armed !== '1') { $('#lfDelete').dataset.armed = '1'; $('#lfDelete').textContent = 'Tap again to delete'; setTimeout(() => { $('#lfDelete').dataset.armed = ''; $('#lfDelete').textContent = 'Delete'; }, 3000); return; }
  await DB.del(f.entry.id); if (f.entry.photo) DB.delPhoto(f.entry.photo).catch(() => {});
  $('#lfDelete').dataset.armed = ''; $('#lfDelete').textContent = 'Delete'; $('#logForm').hidden = true; form = null; await loadCatches(); toast('Deleted');
};
function gpsFix(timeout = 9000) { return new Promise((res, rej) => { if (!('geolocation' in navigator)) { rej(new Error('no gps')); return; } navigator.geolocation.getCurrentPosition(res, rej, { enableHighAccuracy: true, maximumAge: 20000, timeout }); }); }
function logHere() {   // the form opens at once; GPS fills in the place when it answers (Kyle, Dec 22: without GPS the catch still saves, as No position)
  if (lastFix && Date.now() - lastFix.t < 30000) openForm(lastFix.ll, 'gps'); else openForm(null, 'gps', null, true);
}
$('#btnCatch').onclick = logHere;
// --- log tab ---
const moonBucket = lit => lit < 15 ? 'new' : lit < 45 ? 'crescent' : lit < 75 ? 'half' : lit < 95 ? 'gibbous' : 'full';
function patterns(list) {
  const fish = e => e.count || 1, n = list.reduce((s, e) => s + fish(e), 0);
  if (list.length < 3) return null;
  const vals = get => { const a = []; for (const e of list) { const v = get(e); if (v != null && Number.isFinite(v)) for (let k = 0; k < Math.min(fish(e), 20); k++) a.push(v); } return a.sort((x, y) => x - y); };
  const q = (a, f) => a[Math.min(a.length - 1, Math.max(0, Math.round(f * (a.length - 1))))];
  const tally = get => { const m = {}; for (const e of list) { const k = get(e); if (k) m[k] = (m[k] || 0) + fish(e); } return Object.entries(m).sort((a, b) => b[1] - a[1]); };
  const sst = vals(e => e.cond && e.cond.sst && e.cond.sst.f), dep = vals(e => e.cond && e.cond.depthFt);
  return { n, entries: list.length, sst: sst.length >= 3 ? [q(sst, .1), q(sst, .5), q(sst, .9)] : null, dep: dep.length >= 3 ? [q(dep, .1), q(dep, .5), q(dep, .9)] : null,
    tide: tally(e => e.cond && e.cond.tide && tideWord(e.cond.tide)), light: tally(e => e.cond && e.cond.sun && e.cond.sun.phase),
    cur: tally(e => e.cond && e.cond.cur && curSimple(e.cond.cur.word)), moon: tally(e => e.cond && e.cond.moon && moonBucket(e.cond.moon.lit)), bait: tally(e => e.bait) };
}
const bar = (rows, total) => rows.slice(0, 4).map(([k, v]) => `<div class="pb"><span>${esc(k)}</span><i style="width:${Math.max(6, Math.round(v / total * 100))}%"></i><b>${Math.round(v / total * 100)}%</b></div>`).join('');
async function todayVsPattern(list, pt) {
  const best = list.filter(hasPos).sort((a, b) => (b.count || 1) - (a.count || 1) || b.t.localeCompare(a.t))[0]; if (!best) return '';
  const ll = L.latLng(best.lat, best.lon), out = [];
  const t = temp ? temp(best.lat, best.lon) : null;
  if (t != null && pt.sst) { const ok = t >= pt.sst[0] - .3 && t <= pt.sst[2] + .3; out.push(`<li class="${ok ? 'ok' : 'no'}">Water ${t.toFixed(1)}°F <span class="fine">your range ${pt.sst[0].toFixed(1)}–${pt.sst[2].toFixed(1)}°F</span></li>`); }
  const cn = C ? curDesc(curAt(best.lat, best.lon, 'now')) : null;
  if (cn && pt.cur.length) { const ok = curSimple(cn.word) === pt.cur[0][0]; out.push(`<li class="${ok ? 'ok' : 'no'}">Current ${esc(curShort(cn))} <span class="fine">you do best ${esc(pt.cur[0][0])}</span></li>`); }
  try { const td = await tideAt(best.lat, best.lon, Date.now()); if (td && pt.tide.length) { const ok = tideWord(td) === pt.tide[0][0]; out.push(`<li class="${ok ? 'ok' : 'no'}">Tide ${esc(tideWord(td))} now <span class="fine">you do best ${esc(pt.tide[0][0])}</span></li>`); } } catch (e) { /* offline */ }
  return out.length ? `<div class="tvp"><div class="lbl2">Right now at your best spot (${esc(best.cond && best.cond.spot ? best.cond.spot.n : gpsC(ll))})</div><ul>${out.join('')}</ul></div>` : '';
}
async function renderLog() {
  if (S.hide) { $('#logStats').textContent = ''; $('#logFilter').innerHTML = ''; $('#logPatterns').innerHTML = ''; $('#logSpots').innerHTML = ''; $('#logList').innerHTML = '<li class="hiddenrow"><span class="t">Hidden. Tap <strong>Show my stuff</strong> to see your log.</span></li>'; return; }
  const fishOnly = catches.filter(e => !e.obs), obsN = catches.length - fishOnly.length;
  const fishN = fishOnly.reduce((s, e) => s + (e.count || 1), 0), days = new Set(catches.map(e => laDay(new Date(e.t)))).size;
  const bySp = {}; for (const e of fishOnly) bySp[e.species] = (bySp[e.species] || 0) + (e.count || 1);
  const sps = Object.entries(bySp).sort((a, b) => b[1] - a[1]);
  $('#logAbout').hidden = !catches.length;
  $('#logStats').innerHTML = catches.length ? `<strong>${fishN}</strong> fish · ${catches.length} entries${obsN ? ` (${obsN} conditions only)` : ''} · ${days} day${days === 1 ? '' : 's'}${sps.length ? ` · top: ${esc(sps[0][0])}` : ''}` : 'No catches logged yet.';
  if (logFilter !== 'All' && !bySp[logFilter]) logFilter = 'All';
  $('#logFilter').innerHTML = catches.length ? ['All', ...sps.map(s => s[0])].map(s => `<button type="button" data-f="${esc(s)}" class="${s === logFilter ? 'on' : ''}">${esc(s)}${s !== 'All' ? ` ${bySp[s]}` : ''}</button>`).join('') : '';
  const list = logFilter === 'All' ? catches : catches.filter(e => e.species === logFilter), fishList = list.filter(e => !e.obs), pt = patterns(fishList);
  let pat = '';
  if (pt) {
    pat = `<div class="patterns"><div class="lbl2">Your patterns${logFilter !== 'All' ? ` for ${esc(logFilter)}` : ''} · ${pt.n} fish</div>
      ${pt.sst ? `<div class="pr"><span>Water</span><strong>${pt.sst[0].toFixed(1)}–${pt.sst[2].toFixed(1)}°F</strong> <span class="fine">most often ${pt.sst[1].toFixed(1)}°F</span></div>` : ''}
      ${pt.dep ? `<div class="pr"><span>Depth</span><strong>${pt.dep[0]}–${pt.dep[2]} ft</strong> <span class="fine">most often ${pt.dep[1]} ft</span></div>` : ''}
      ${pt.tide.length ? `<div class="pr"><span>Tide</span>${bar(pt.tide, pt.n)}</div>` : ''}
      ${pt.cur.length ? `<div class="pr"><span>Current</span>${bar(pt.cur, pt.n)}</div>` : ''}
      ${pt.light.length ? `<div class="pr"><span>Light</span>${bar(pt.light, pt.n)}</div>` : ''}
      ${pt.moon.length ? `<div class="pr"><span>Moon</span>${bar(pt.moon, pt.n)}</div>` : ''}
      ${pt.bait.length ? `<div class="pr"><span>Bait</span>${bar(pt.bait, pt.n)}</div>` : ''}
      <div id="tvp"></div></div>`;
  } else if (list.length) pat = '<p class="fine">Log 3 or more catches to see your patterns: water temperature, depth, tide, current, light and moon.</p>';
  $('#logPatterns').innerHTML = pat + appVsSeen(catches); renderSpotMatch();
  if (pt) todayVsPattern(fishList, pt).then(h => { const el = $('#tvp'); if (el) el.innerHTML = h; });
  $('#logList').innerHTML = list.length ? list.map(e => { const c = e.cond || {}, d = new Date(e.t);
    return `<li class="le ${openEntry === e.id ? 'open' : ''}" data-id="${esc(e.id)}"><button type="button" class="lhead" data-open="${esc(e.id)}">
      <span class="t"><strong>${esc(e.species)}${e.count > 1 ? ' ×' + e.count : ''}</strong>${e.kept === 'released' ? ' · released' : e.kept === 'both' ? ' · some released' : ''}${e.size ? ` · ${e.size.v} ${e.size.u}` : ''}
      <small>${esc(fmtStamp.format(d))}${e.seen && e.seen.cur ? ` · <i class="ic ic-eye" aria-hidden="true"></i> current ${SEEN_CUR[e.seen.cur]}` : ''}${c.depthFt ? ` · ${c.depthFt} ft` : ''}${c.sst ? ` · ${c.sst.f.toFixed(1)}°F` : ''}${c.tide ? ` · ${tideWord(c.tide)}` : ''}${c.moon && MOON_ICON[c.moon.name] ? ` ${MOON_ICON[c.moon.name]}` : ''}${c.spot ? ` · ${esc(c.spot.n)}` : ''}</small></span>${e.photo ? '<span class="ph"><i class="ic ic-camera" aria-hidden="true"></i></span>' : ''}</button>
      ${openEntry === e.id ? `<div class="ldetail" id="ld-${esc(e.id)}"></div>` : ''}</li>`; }).join('') : (catches.length ? '' : '<li><span class="t">Tap the orange <strong><i class="ic ic-catch" aria-hidden="true"></i></strong> button on the map when a fish hits the deck. The app saves the spot and the conditions: water temp, depth, tide, current, waves, wind, light and moon.</span></li>');
  if (openEntry) renderDetail(openEntry);
}
// how the app's current and water temperature matched what you saw yourself, over every entry logged live with your own readings
function appVsSeen(all) {
  const cur = all.filter(e => e.seen && e.seen.cur && e.cond && e.cond.cur), wat = all.filter(e => e.seen && e.seen.f != null && e.cond && e.cond.sst);
  if (cur.length + wat.length < 2) return '';
  const rows = [];
  if (cur.length) { const hit = cur.filter(e => curSimple(e.cond.cur.word) === seenCurBucket(e.seen.cur)).length;
    rows.push(`<div class="pr"><span>Current</span><strong>${hit} of ${cur.length}</strong> <span class="fine">times the app's radar current matched what you saw</span></div>`); }
  if (wat.length) { const d = wat.map(e => e.seen.f - e.cond.sst.f), avg = d.reduce((a, b) => a + b, 0) / d.length, typ = Math.sqrt(d.reduce((a, b) => a + b * b, 0) / d.length);
    rows.push(`<div class="pr"><span>Water</span><strong>${Math.abs(avg) < .15 ? 'right on' : `gauge ${Math.abs(avg).toFixed(1)}°F ${avg > 0 ? 'warmer' : 'cooler'}`}</strong> <span class="fine">than the chart on average, ${typ.toFixed(1)}°F typical gap (${wat.length} reading${wat.length > 1 ? 's' : ''})</span></div>`); }
  return `<div class="patterns"><div class="lbl2">The app vs what you saw</div>${rows.join('')}</div>`;
}
// ---------- Spot match: each spot's own history (current, tide, water) against right now, to pick where to go ----------
// A spot is one of their marks (entries within SPOT_R of it), or else entries within SPOT_R of each other. Catches are the good
// days; "👁 No fish, just conditions" entries are the slow ones. What they saw (current, gauge) wins over the app's reading.
const SPOT_R = .35;   // nm
const strBucket = kn => kn < .3 ? 'light' : kn < .6 ? 'medium' : 'strong';   // the same words as what they saw (SEEN_STR)
let smSeq = 0;
function entryFacts(e) {
  const s = e.seen || {}, c = e.cond || {}, o = {};
  if (s.cur) o.dir = seenCurBucket(s.cur); else if (c.cur) o.dir = curSimple(c.cur.word);
  if (s.str) o.str = s.str; else if (c.cur) o.str = c.cur.word === 'Slack' ? 'light' : strBucket(c.cur.kn);
  if (c.tide) o.tide = tideWord(c.tide);
  const f = s.f != null ? s.f : c.sst ? c.sst.f : null; if (f != null) o.f = f;
  return o;
}
function spotGroups(entries) {
  const groups = [], byMark = new Map();
  for (const e of entries) {
    const ll = posOf(e); if (!ll) continue; let m = null, md = SPOT_R;
    for (const k of marks) { const d = nmBetween(ll, L.latLng(k.lat, k.lon)); if (d <= md) { md = d; m = k; } }
    if (m) { let g = byMark.get(m); if (!g) { g = { n: m.name, lat: m.lat, lon: m.lon, mark: true, es: [] }; byMark.set(m, g); groups.push(g); } g.es.push(e); continue; }
    let g = groups.find(x => !x.mark && x.es.some(y => nmBetween(ll, L.latLng(y.lat, y.lon)) <= SPOT_R));
    if (!g) { g = { es: [] }; groups.push(g); } g.es.push(e);
  }
  for (const g of groups) if (!g.mark) {   // no mark there: the middle of its entries, named for the nearest known spot
    g.lat = g.es.reduce((a, e) => a + e.lat, 0) / g.es.length; g.lon = g.es.reduce((a, e) => a + e.lon, 0) / g.es.length;
    const near = g.es.map(e => e.cond && e.cond.spot).find(x => x && x.nm <= 1);
    g.n = near ? `Near ${near.n}` : gpsC(L.latLng(g.lat, g.lon));
  }
  return groups;
}
function spotTally(g) {   // per bucket: [fish, no-fish logs, fish counted for the odds (10 at most per entry, so one limit-style day doesn't swamp the rest)]
  const t = { fish: 0, trips: 0, none: 0, dir: {}, str: {}, tide: {}, ff: [], nf: [], last: '' };
  for (const e of g.es) {
    const o = entryFacts(e), n = e.obs ? 0 : (e.count || 1);
    if (e.obs) t.none++; else { t.fish += n; t.trips++; }
    for (const k of ['dir', 'str', 'tide']) if (o[k]) { const b = t[k][o[k]] || (t[k][o[k]] = [0, 0, 0]); if (e.obs) b[1]++; else { b[0] += n; b[2] += Math.min(n, 10); } }
    if (o.f != null) (e.obs ? t.nf : t.ff).push(o.f);
    if (e.t > t.last) t.last = e.t;
  }
  return t;
}
async function spotNow(g) {   // right now at the spot: the radar's current (or the model's), the tide, today's water
  const n = {}, cd = C ? curDesc(curAt(g.lat, g.lon, 'now')) : null;
  if (cd) { n.dir = curSimple(cd.word); n.str = cd.word === 'Slack' ? 'light' : strBucket(cd.kn); n.cd = cd; }
  try { const td = await tideAt(g.lat, g.lon, Date.now()); if (td) n.tide = tideWord(td); } catch (e) { /* offline: no tide */ }
  const tt = todayTemp(), f = tt ? tt(g.lat, g.lon) : null; if (f != null) n.f = f;
  return n;
}
const SM_WORD = { dir: v => v, str: v => `${SEEN_STR[v] || v} current`, tide: v => `${v} tide` };
function spotJudge(t, n) {   // reasons [{ ok: true|false|null, txt }] and a score: current direction counts double
  const why = []; let score = 0, known = 0, dirOk = null;
  if (!n.dir && Object.values(t.dir).reduce((a, b) => a + b[0] + b[1], 0) >= 2) why.push({ ok: null, txt: 'No current reading here right now, and the current matters most' });
  for (const [k, wt] of [['dir', 2], ['str', 1], ['tide', 1]]) {
    const v = n[k], all = Object.entries(t[k]); if (!v || !all.length) continue;
    const fishT = all.reduce((a, [, b]) => a + b[0], 0), oddsT = all.reduce((a, [, b]) => a + b[2], 0), noneT = all.reduce((a, [, b]) => a + b[1], 0);
    if (fishT + noneT < 2) continue;
    const b = t[k][v] || [0, 0, 0], share = oddsT ? b[2] / oddsT : 0, top = all.slice().sort((x, y) => y[1][2] - x[1][2])[0][0];
    const ok = b[0] > 0 && (top === v || share >= .4) ? true : (b[0] === 0 && b[1] > 0) || (fishT >= 3 && share < .15) ? false : null;
    const nowTxt = k === 'dir' ? `${v === 'slack or cross' ? 'Slack or sideways' : v[0].toUpperCase() + v.slice(1)} now${n.cd && n.cd.word !== 'Slack' ? ` (${n.cd.kn.toFixed(1)} kn)` : ''}`
      : k === 'str' ? `${(SEEN_STR[v] || v)[0].toUpperCase() + (SEEN_STR[v] || v).slice(1)} current now` : `${v[0].toUpperCase() + v.slice(1)} tide now`;
    const none = !b[1] ? '' : b[1] < noneT ? `${b[1]} of ${noneT} no-bite stops here were too` : noneT === 1 ? 'your no-bite stop here was too' : noneT === 2 ? 'both no-bite stops here were too' : `all ${noneT} no-bite stops here were too`;
    const hist = [fishT ? `${b[0]} of ${fishT} fish here came on ${SM_WORD[k](v)}` : '', none].filter(Boolean).join('; ');
    why.push({ ok, txt: `${nowTxt} · ${hist || 'nothing logged here on it yet'}` }); known++; if (k === 'dir') dirOk = ok;
    if (ok === true) score += wt; else if (ok === false) score -= wt;
  }
  if (n.f != null && t.ff.length >= 2) {
    const lo = Math.min(...t.ff), hi = Math.max(...t.ff), ok = n.f >= lo - .5 && n.f <= hi + .5 ? true : t.ff.length >= 3 && (n.f < lo - 1.5 || n.f > hi + 1.5) ? false : null;   // two readings aren't enough to rule a temperature out
    why.push({ ok, txt: `${n.f.toFixed(1)}°F now · your fish here came at ${lo.toFixed(1)}${hi - lo >= .1 ? `–${hi.toFixed(1)}` : ''}°F` }); known++;
    if (ok === true) score += 1; else if (ok === false) score -= 1;
  }
  const blind = !n.dir && why.length && why[0].ok === null && /^No current reading/.test(why[0].txt);   // can't see the thing that matters most
  const verdict = !known ? 'unk' : dirOk === false || score <= -1 ? 'no' : score >= 2 && !blind ? 'go' : 'meh';
  return { why, score, verdict };
}
const SM_V = { go: ['➕', 'Matches your log'], meh: ['➖', 'Mixed'], no: ['⚠️', 'Differs from your log'], unk: ['❔', 'Not enough logged yet'] };
function smHistory(t) {   // the spot's record, bucket by bucket: what a fisherman would want to see before going
  const line = (k, label, word) => { const all = Object.entries(t[k]).sort((a, b) => b[1][0] - a[1][0] || b[1][1] - a[1][1]); if (!all.length) return '';
    return `<div class="smh"><span>${label}</span>${all.map(([v, b]) => `<em>${esc(word(v))}</em> ${b[0]} fish${b[1] ? ` · ${b[1]} no-bite` : ''}`).join('<i>|</i>')}</div>`; };
  return line('dir', 'Current', v => v) + line('str', 'Strength', v => SEEN_STR[v] || v) + line('tide', 'Tide', v => v)
    + (t.ff.length ? `<div class="smh"><span>Water</span>fish at ${Math.min(...t.ff).toFixed(1)}–${Math.max(...t.ff).toFixed(1)}°F${t.nf.length ? `<i>|</i>no-bite at ${Math.min(...t.nf).toFixed(1)}–${Math.max(...t.nf).toFixed(1)}°F` : ''}</div>` : '');
}
async function renderSpotMatch() {
  const box = $('#logSpots'); if (!box || $('#p-log').hidden) return;   // only while the Log tab is open (it reads the tide for every spot)
  if (S.hide) { box.innerHTML = ''; return; }
  const sp = logFilter === 'All' ? null : logFilter, es = catches.filter(e => e.obs || !sp || e.species === sp);
  const groups = spotGroups(es).map(g => ({ g, t: spotTally(g) })).filter(x => x.t.trips >= 1 && x.g.es.length >= 2);
  if (!groups.length) {
    box.innerHTML = catches.length ? `<div class="patterns smatch"><div class="lbl2"><i class="ic ic-mark" aria-hidden="true"></i> Spot match</div><p class="fine">Log two or more times at a spot (catches, and the stops with no bite: <i class="ic ic-eye" aria-hidden="true"></i> No fish, just conditions) and this ranks your spots against the current, tide and water right now. Current direction matters most: lots of spots only bite on one.</p></div>` : '';
    return;
  }
  const my = ++smSeq;
  const rows = await Promise.all(groups.map(async x => { const n = await spotNow(x.g); return { ...x, n, ...spotJudge(x.t, n) }; }));
  if (my !== smSeq || !$('#logSpots')) return;   // a newer render won
  const rank = { go: 0, meh: 1, unk: 2, no: 3 };
  rows.sort((a, b) => rank[a.verdict] - rank[b.verdict] || b.score - a.score || b.t.fish - a.t.fish || b.t.last.localeCompare(a.t.last));
  box.innerHTML = `<div class="patterns smatch"><div class="lbl2"><i class="ic ic-mark" aria-hidden="true"></i> Spot match${sp ? ` for ${esc(sp)}` : ''} · your spots against right now</div>
    <ol class="smlist">${rows.slice(0, 8).map((r, i) => `<li class="sm sm-${r.verdict}"><details${i < 3 ? ' open' : ''}><summary><span class="smv">${emo(SM_V[r.verdict][0])} ${SM_V[r.verdict][1]}</span> <b>${esc(r.g.n)}</b>
      <small>${r.t.fish} fish${r.t.none ? ` · ${r.t.none} no-bite` : ''}</small></summary>
      <ul class="smwhy">${r.why.map(w => `<li class="${w.ok === true ? 'ok' : w.ok === false ? 'no' : 'na'}">${esc(w.txt)}</li>`).join('') || '<li class="na">No current, tide or water reading here right now.</li>'}</ul>
      <div class="smhist">${smHistory(r.t)}</div>
      <div class="row"><button type="button" class="btn ghost" data-smshow="${i}">Show on chart</button><button type="button" class="btn ghost" data-smnone="${i}"><i class="ic ic-nobite" aria-hidden="true"></i> No bite here now</button></div></details></li>`).join('')}</ol>
    <p class="fine">From your own log: the fish you caught at each spot and the times it didn’t bite, against the radar current${curWhen() ? ` (to ${esc(curWhen())})` : ''}, the tide and today’s water. The current reading you log yourself wins over the app’s.</p></div>`;
  box._rows = rows;
}
async function spotMatchRows(sp) {   // the Log book page's My spots (logpage.js, v0.36.0): the panel's Spot match ranking, as plain words
  const es = catches.filter(e => e.obs || !sp || e.species === sp);
  const groups = spotGroups(es).map(g => ({ g, t: spotTally(g) })).filter(x => x.t.trips >= 1 && x.g.es.length >= 2);
  const rows = await Promise.all(groups.map(async x => { const n = await spotNow(x.g); return { ...x, n, ...spotJudge(x.t, n) }; }));
  const rank = { go: 0, meh: 1, unk: 2, no: 3 };
  rows.sort((a, b) => rank[a.verdict] - rank[b.verdict] || b.score - a.score || b.t.fish - a.t.fish || b.t.last.localeCompare(a.t.last));
  return { when: curWhen(), rows: rows.slice(0, 8).map(r => ({ n: r.g.n, lat: r.g.lat, lon: r.g.lon, verdict: r.verdict, word: SM_V[r.verdict][1], why: r.why.map(w => ({ ok: w.ok, txt: w.txt })), fish: r.t.fish, none: r.t.none })) };
}
$('#logSpots').onclick = e => {
  const b = e.target.closest('button'); if (!b) return; const rows = $('#logSpots')._rows || [], r = rows[+(b.dataset.smshow ?? b.dataset.smnone)]; if (!r) return;
  if (b.dataset.smshow != null) { map.setView([r.g.lat, r.g.lon], Math.max(map.getZoom(), 13)); sheet(false); }
  else { openForm(L.latLng(r.g.lat, r.g.lon), 'spot'); form.obs = true; formUI(); }   // a slow stop, logged where the spot is
};
async function thenVsNow(e) {
  const c = e.cond || {}, rows = [], now = Date.now(); if (!hasPos(e)) return rows;   // nowhere to compare
  const tNow = temp ? temp(e.lat, e.lon) : null; if (c.sst || tNow != null) rows.push(['Water', c.sst ? c.sst.f.toFixed(1) + '°F' : '—', tNow != null ? tNow.toFixed(1) + '°F' : '—', c.sst && tNow != null ? Math.abs(tNow - c.sst.f) <= 1 : null]);
  const cn = C ? curDesc(curAt(e.lat, e.lon, 'now')) : null;
  if (c.cur || cn) rows.push(['Current', c.cur ? curSimple(c.cur.word) : '—', cn ? curSimple(cn.word) : '—', c.cur && cn ? curSimple(c.cur.word) === curSimple(cn.word) : null]);
  let td = null; try { td = await tideAt(e.lat, e.lon, now); } catch (x) { /* offline */ }
  if (c.tide || td) rows.push(['Tide', c.tide ? tideWord(c.tide) : '—', td ? tideWord(td) : '—', c.tide && td ? c.tide.rising === td.rising : null]);
  const mo = moon(new Date()); rows.push(['Moon', c.moon ? `${c.moon.lit}% lit` : '—', `${Math.round(mo.lit * 100)}% lit`, c.moon ? Math.abs(c.moon.lit - mo.lit * 100) <= 25 : null]);
  const wv = nearestObs(L.latLng(e.lat, e.lon), 'waveFt'); if (c.waves || wv) rows.push(['Waves', c.waves ? c.waves.ft.toFixed(1) + ' ft' : '—', wv ? wv.waveFt.toFixed(1) + ' ft' : '—', c.waves && wv ? Math.abs(c.waves.ft - wv.waveFt) <= 1.5 : null]);
  return rows;
}
async function renderDetail(id) {
  const e = catches.find(x => x.id === id), el = $('#ld-' + id); if (!e || !el) return;
  el.innerHTML = `${e.photo ? '<img class="lphoto" alt="Catch photo">' : ''}
    <dl class="facts">${e.seen ? `<dt>You saw</dt><dd>${esc(seenText(e.seen))}</dd>` : ''}${condRows(e.cond).map(([a, b]) => `<dt>${esc(a)}</dt><dd>${emo(esc(b))}</dd>`).join('')}
    ${e.bait ? `<dt>Bait</dt><dd>${esc(e.bait)}</dd>` : ''}${e.method ? `<dt>How</dt><dd>${esc(e.method)}</dd>` : ''}${e.notes ? `<dt>Notes</dt><dd>${esc(e.notes)}</dd>` : ''}
    <dt>Position</dt><dd>${hasPos(e) ? esc(gps(posOf(e))) : 'No position yet'}</dd></dl>
    <div class="tvn"></div>
    <div class="row">${hasPos(e) ? `<button class="btn ghost" type="button" data-show="${esc(e.id)}">Show on chart</button><button class="btn ghost" type="button" data-route="${esc(e.id)}">Route here</button>` : `<button class="btn" type="button" data-edit="${esc(e.id)}">Set the place</button>`}<button class="btn ghost" type="button" data-edit="${esc(e.id)}">Edit</button></div>`;
  if (e.photo) DB.photo(e.photo).then(b => { const im = el.querySelector('.lphoto'); if (b && im) im.src = URL.createObjectURL(b); }).catch(() => {});
  const rows = await thenVsNow(e), scored = rows.filter(r => r[3] != null), hits = scored.filter(r => r[3]).length;
  const box = el.querySelector('.tvn'); if (!box || !rows.length) return;
  box.innerHTML = `<div class="lbl2">Then vs now at this spot${scored.length ? ` · ${hits} of ${scored.length} match` : ''}</div>
    <table class="tvt"><tr><th></th><th>Then</th><th>Now</th><th></th></tr>${rows.map(r => `<tr><td>${esc(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td><td>${r[3] == null ? '' : r[3] ? '✓' : '≠'}</td></tr>`).join('')}</table>`;
}
function showEntry(id) { openEntry = id; openAsk++; logFilter = 'All'; tab('log'); sheet(true); renderLog().then(() => { const li = document.querySelector(`li[data-id="${CSS.escape(id)}"]`); if (li) li.scrollIntoView({ block: 'start' }); }); }
$('#p-log').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const ds = b.dataset;
  if (ds.f) { logFilter = ds.f; openEntry = null; renderLog(); }
  if (ds.open) { openEntry = openEntry === ds.open ? null : ds.open; renderLog(); }
  if (ds.show) { const x = catches.find(c => c.id === ds.show); if (x) { map.setView([x.lat, x.lon], Math.max(map.getZoom(), 13)); sheet(false); } }
  if (ds.route) { const x = catches.find(c => c.id === ds.route); if (x) { sheet(false); startMeasure(); const port = SP.ports[S.port]; if (port) addRoutePt(L.latLng(port.lat, port.lon)); addRoutePt(L.latLng(x.lat, x.lon)); fitTo([[x.lat, x.lon], ...(port ? [[port.lat, port.lon]] : [])]); } }
  if (ds.edit) { const x = catches.find(c => c.id === ds.edit); if (x) openForm(posOf(x), 'edit', x); }
});
$('#logNew').onclick = logHere;
const csvCell = v => { const s = v == null ? '' : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
$('#logCsv').onclick = () => {
  if (!catches.length) { toast('No catches to export yet.'); return; }
  const btn = $('#logCsv');   // every catch's exact spot in one file: a deliberate two-tap choice, like sharing all spots
  if (btn.dataset.armed !== '1') {
    btn.dataset.armed = '1'; btn.textContent = 'Tap again to export';
    toast(`The spreadsheet has the exact spot of ${catches.length > 1 ? `all ${catches.length} log entries` : 'your log entry'}. Anyone you send it to can see them.`, 6000);
    clearTimeout(btn.armT); btn.armT = setTimeout(() => { btn.dataset.armed = ''; btn.textContent = 'Export spreadsheet (CSV)'; }, 6000); return;
  }
  clearTimeout(btn.armT); btn.dataset.armed = ''; btn.textContent = 'Export spreadsheet (CSV)';
  catchCsv();
};
function catchCsv() {   // every catch and its conditions, one row each (the panel's button and the Log book's Bring in, save out)
  const head = ['date', 'time', 'species', 'count', 'kept', 'size', 'size_unit', 'bait', 'technique', 'notes', 'lat', 'lon', 'depth_ft', 'water_f', 'buoy_water_f', 'chlorophyll_mg_m3', 'current_kn', 'current_toward_deg', 'current', 'tide_ft', 'tide', 'tide_since', 'tide_swing_ft', 'tide_station', 'light', 'moon', 'moon_lit_pct', 'waves_ft', 'waves_s', 'waves_from_deg', 'wind_kn', 'wind_from_deg', 'gust_kn', 'near_spot', 'from_harbor', 'harbor_nm', 'harbor_bearing_t', 'cdfw_block', 'seen_current', 'seen_strength', 'seen_water_f', 'seen_color'];
  const rows = catches.slice().reverse().map(e => { const c = e.cond || {}, d = new Date(e.t), p = laParts(d);
    return [`${p.year}-${p.month}-${p.day}`, `${p.hour}:${p.minute}`, e.species, e.count, e.kept, e.size && e.size.v, e.size && e.size.u, e.bait, e.method, e.notes, e.lat, e.lon, c.depthFt, c.sst && c.sst.f, c.buoy && c.buoy.f, c.chl && c.chl.mg,
      c.cur && c.cur.kn, c.cur && c.cur.dir, c.cur && c.cur.word, c.tide && c.tide.ft, c.tide && tideWord(c.tide), c.tide && `${fmtHrs(c.tide.sinceMin)} after ${c.tide.since}`, c.tide && c.tide.swing, c.tide && c.tide.station,
      c.sun && c.sun.phase, c.moon && c.moon.name, c.moon && c.moon.lit, c.waves && c.waves.ft, c.waves && c.waves.s, c.waves && c.waves.dir, c.wind && c.wind.kn, c.wind && c.wind.dir, c.wind && c.wind.gust,
      c.spot && c.spot.n, c.port && c.port.n, c.port && c.port.nm, c.port && c.port.brg, c.block,
      e.seen && e.seen.cur && SEEN_CUR[e.seen.cur], e.seen && e.seen.str && SEEN_STR[e.seen.str], e.seen && e.seen.f, e.seen && e.seen.color && SEEN_COLOR[e.seen.color]].map(csvCell).join(','); });
  download(`catch-log-${laDay(new Date())}.csv`, [head.join(','), ...rows].join('\n') + '\n', 'text/csv');
  toast('Spreadsheet saved. Keep it private: it has your exact catch spots.', 5000);
  toast('Exported. The file has exact positions: share it carefully.', 4000);
}

// ---------- backup, restore and GPX import ----------
const blobToData = b => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(b); });
// decoded here, not with fetch(data:…): the page's security policy only lets fetch reach the app's own servers, which made restoring a backup with photos fail
const dataToBlob = s => { const c = s.indexOf(','), type = (/^data:([^;,]+)/.exec(s) || [])[1] || 'application/octet-stream', bin = atob(s.slice(c + 1)), u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return new Blob([u], { type }); };
const nOf = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;   // "1 route", "2 routes"
async function backupAll() {
  toast('Building your backup…', 0);
  let log; const photos = {};
  try { log = await DB.all(); } catch (e) { toast('⚠️ Couldn’t read your catch log, so no backup was made. Close the app, open it again and try once more.', 9000); return; }   // v0.18.4: never a "saved" backup that's missing the log
  for (const e of log) if (e.photo) { const b = await DB.photo(e.photo).catch(() => null); if (b) photos[e.photo] = await blobToData(b); }
  const name = `saltwater-dashboard-backup-${laDay(new Date())}.json`, text = JSON.stringify({ app: 'socal-fish-charts', v: 1, exported: new Date().toISOString(), marks, routes, tracks, log, photos, ...groupsOut() });
  const counts = `${nOf(marks.length, 'mark')}, ${nOf(routes.length, 'route')}, ${nOf(tracks.length, 'track')}, ${nOf(log.length, 'catch', 'catches')}`;
  $('#toast').hidden = true;
  if (!NATIVE) {   // phones: the share menu (Save to Files for iCloud Drive or Google Drive, the Drive app, AirDrop) needs a fresh tap
    const file = new File([text], name, { type: 'application/json' });
    if (navigator.canShare && navigator.canShare({ files: [file] })) { bkOpen('ready', { file, counts }); return; }
  }
  if (await download(name, text, 'application/json')) bkDone(counts);
}
// ---------- backups to Google Drive, iCloud Drive or Files (the phone's share menu), or a download on a computer ----------
const BK_DAYS = NATIVE ? 30 : 14;   // the iPhone app also keeps its own saved copy, so it reminds less often
let bkState = null;
const agoTxt = t => { if (!t) return 'never'; const d = Math.floor((Date.now() - t) / 864e5);
  return d < 1 ? 'today' : d === 1 ? 'yesterday' : d < 14 ? `${d} days ago` : d < 60 ? `${Math.round(d / 7)} weeks ago` : `${Math.round(d / 30.4)} months ago`; };
const bkDue = () => marks.length + routes.length + tracks.length + catches.length > 0 && Date.now() - store.get('lastBackup', 0) >= BK_DAYS * 864e5;
function bkLast() {   // in Mine: when the last backup was, and a button when one is due
  const n = marks.length + routes.length + tracks.length + catches.length, el = $('#bkLast'); if (!el) return;
  el.parentElement.classList.toggle('bkdue', bkDue());
  el.innerHTML = !n ? '' : `${bkDue() ? '<i class="ic ic-save" aria-hidden="true"></i> ' : ''}Last backup: ${esc(agoTxt(store.get('lastBackup', 0)))}.${bkDue() ? ' <button type="button" class="btn small" id="bkNow">Back up now</button>' : ''}`;
  const b = $('#bkNow'); if (b) b.onclick = backupAll;
}
function bkDone(counts) { store.set('lastBackup', Date.now()); bkLast(); toast(`Backup saved (${counts}). Keep it somewhere private: it has your exact spots.`, 6000); }
function bkOpen(mode, o = {}) {   // the backup is ready: a fresh tap opens the share menu
  bkState = { mode, ...o };
  setIc($('#bkTitle'), '💾 Your backup is ready');
  $('#bkInfo').textContent = `${o.counts} · ${o.file.size < 1048576 ? Math.max(1, Math.round(o.file.size / 1024)) + ' KB' : (o.file.size / 1048576).toFixed(1) + ' MB'}. In the share menu, pick Save to Files (then iCloud Drive or Google Drive) or the Drive app. On a new phone or computer, open it with Settings › Restore a backup.`;
  $('#bkCard').hidden = false;
}
function bkClose() { $('#bkCard').hidden = true; bkState = null; }
$('#bkClose').onclick = bkClose;
$('#bkShare').onclick = async () => {
  const st = bkState; if (!st) return;
  try { await navigator.share({ files: [st.file], title: st.file.name }); bkClose(); bkDone(st.counts); }
  catch (e) {
    if (e && e.name === 'AbortError') return;   // the share menu was closed without saving: keep the card
    toast('The share menu didn’t open, so it’s downloading instead.', 4000); $('#bkDown').onclick();
  }
};
$('#bkDown').onclick = async () => {
  const st = bkState; if (!st) return;
  bkClose(); if (await download(st.file.name, await st.file.text(), st.file.type)) bkDone(st.counts);
};
function bkNudge() {   // once a week while a backup is due: a short note at the top, nothing that covers the map
  bkLast();
  if (!bkDue() || Date.now() - store.get('bkNudge', 0) < 7 * 864e5) return;
  store.set('bkNudge', Date.now());
  toast(`💾 Time for a backup (last one: ${agoTxt(store.get('lastBackup', 0))}). Settings › Back up everything saves it to Google Drive or Files.`, 7000);
}
const okNum = (v, lo, hi) => typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi;
const cleanStr = (v, n) => typeof v === 'string' ? v.slice(0, n) : '';
async function restoreFile(file) {
  if (file.size > 300e6) { toast('That file is too big to be a backup.'); return; }
  let d; try { d = JSON.parse(await file.text()); } catch (e) { toast('That isn’t a Saltwater Dashboard backup file.'); return; }
  if (!d || d.app !== 'socal-fish-charts') { toast('That isn’t a Saltwater Dashboard backup file.'); return; }   // the id inside stays the old one, so old backups still restore
  let nm = 0, nr = 0, nt = 0, nc = 0;
  for (const m of Array.isArray(d.marks) ? d.marks : []) {
    if (!m || !okNum(m.lat, -90, 90) || !okNum(m.lon, -180, 180) || marks.some(x => x.lat === m.lat && x.lon === m.lon)) continue;
    const note = cleanStr(m.note, 300), tags = btagList(m.bot);   // notes and bottom tags come back too
    marks.push({ name: cleanStr(m.name, 80) || `Mark ${marks.length + 1}`, lat: m.lat, lon: m.lon, type: TYPES[m.type] ? m.type : 'pin', t: cleanStr(m.t, 40), ...(note ? { note } : {}), ...(tags.length ? { bot: tags } : {}) }); nm++; }
  for (const r of Array.isArray(d.routes) ? d.routes : []) {
    if (!r || typeof r.id !== 'string' || routes.some(x => x.id === r.id) || !Array.isArray(r.pts)) continue;
    const pts = r.pts.filter(p => Array.isArray(p) && okNum(p[0], -90, 90) && okNum(p[1], -180, 180)).map(p => [p[0], p[1]]); if (pts.length < 2) continue;
    routes.push({ id: cleanStr(r.id, 40), name: cleanStr(r.name, 80) || 'Route', pts, t: cleanStr(r.t, 40) }); nr++; }
  for (const t of Array.isArray(d.tracks) ? d.tracks : []) {
    if (!t || typeof t.id !== 'string' || tracks.some(x => x.id === t.id) || !Array.isArray(t.pts)) continue;
    const pts = t.pts.filter(p => Array.isArray(p) && okNum(p[0], -90, 90) && okNum(p[1], -180, 180)).map(p => [p[0], p[1], okNum(p[2], 0, 1e7) ? p[2] : 0, okNum(p[3], 0, 200) ? p[3] : null]); if (pts.length < 2) continue;
    tracks.push({ id: cleanStr(t.id, 40), name: cleanStr(t.name, 80) || 'Track', start: okNum(t.start, 0, 1e14) ? t.start : Date.now(), pts, dist: okNum(t.dist, 0, 1e5) ? t.dist : 0, dur: okNum(t.dur, 0, 1e7) ? t.dur : 0 }); nt++; }
  // v0.18.4: spots, routes and tracks are saved before the catches go in. They used to be saved after, so one catch or photo that wouldn't store
  // stopped the restore with nothing saved and nothing said. Now each catch stands alone, the count of what failed is shown, and running the same
  // file again fills in what's missing (a catch that came back without its photo gets the photo then).
  keepFailed = false; keep('marks', marks); keep('routes', routes); keep('tracks', tracks);
  const stored = new Map((await DB.all().catch(() => catches)).map(c => [c.id, c])), have = stored;   // what's really stored, not what's on screen
  let bad = 0, noPhoto = 0; const photoIn = async src => { const pid = 'p' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6); await DB.putPhoto(pid, await dataToBlob(src)); return pid; };
  for (const e of Array.isArray(d.log) ? d.log : []) {
    const psrc = e && d.photos && typeof e.photo === 'string' && typeof d.photos[e.photo] === 'string' && d.photos[e.photo].startsWith('data:image/') ? d.photos[e.photo] : null;
    if (e && typeof e.id === 'string' && have.has(e.id)) {   // already here: only a missing photo is filled in
      const old = stored.get(e.id); if (psrc && old && !old.photo) { try { old.photo = await photoIn(psrc); await DB.put(old); } catch (err) { noPhoto++; } }
      continue; }
    const noPos = !!e && e.lat === null && e.lon === null;   // saved without a position: it comes back that way
    if (!e || typeof e.id !== 'string' || (!noPos && !hasPos(e)) || isNaN(Date.parse(e.t))) continue;
    const entry = { id: cleanStr(e.id, 40), v: 1, t: new Date(Date.parse(e.t)).toISOString(), lat: e.lat, lon: e.lon, src: cleanStr(e.src, 8), species: cleanStr(e.species, 40) || 'Fish',
      count: e.obs === true ? 0 : okNum(e.count, 1, 999) ? Math.round(e.count) : 1, kept: e.obs === true ? null : ['kept', 'released', 'both'].includes(e.kept) ? e.kept : 'kept',
      size: e.size && okNum(e.size.v, 0, 5000) ? { v: e.size.v, u: e.size.u === 'in' ? 'in' : 'lb' } : null, bait: cleanStr(e.bait, 60), method: cleanStr(e.method, 60), notes: cleanStr(e.notes, 2000),
      photo: null, cond: sanitizeCond(e.cond) };
    if (e.obs === true) entry.obs = true; const seen = sanitizeSeen(e.seen); if (seen) entry.seen = seen;
    if (psrc) { try { entry.photo = await photoIn(psrc); } catch (err) { noPhoto++; } }
    try { await DB.put(entry); nc++; } catch (err) { bad++; } }
  const ng = groupsIn(d);
  drawMarks(); drawSaved(); renderMine(); await loadCatches();
  const short = bad || noPhoto ? ` ⚠️ ${[bad ? nOf(bad, 'catch', 'catches') : '', noPhoto ? nOf(noPhoto, 'photo') : ''].filter(Boolean).join(' and ')} couldn’t be saved. This phone’s storage may be full: free some space and restore the same file again. What’s already here is skipped.` : '';
  if (!keepFailed) toast(`Restored ${nOf(nm, 'mark')}, ${nOf(nr, 'route')}, ${nOf(nt, 'track')} and ${nOf(nc, 'catch', 'catches')} (duplicates skipped).${ng ? ` ${nOf(ng, 'code group')} came back too.` : ''}${short}`, short ? 12000 : 5000);
}
function sanitizeCond(c) {   // keep only plain numbers and short strings from a backup file
  const walk = (v, depth) => { if (depth > 3) return undefined; if (typeof v === 'number') return Number.isFinite(v) ? v : undefined; if (typeof v === 'boolean') return v; if (typeof v === 'string') return v.slice(0, 120);
    if (v && typeof v === 'object' && !Array.isArray(v)) { const o = {}; for (const [k, x] of Object.entries(v).slice(0, 40)) { const y = walk(x, depth + 1); if (y !== undefined) o[k.slice(0, 20)] = y; } return o; } return undefined; };
  const o = walk(c, 0); return o && typeof o === 'object' ? o : {};
}
const samePath = (a, b) => a.length === b.length && a.every((p, i) => p[0] === b[i][0] && p[1] === b[i][1]);   // the same points in the same order
async function importGpx(file) {
  if (file.size > 20e6) { toast('That file is too big (20 MB max).'); return; }
  const doc = new DOMParser().parseFromString(await file.text(), 'application/xml');
  if (doc.querySelector('parsererror') || !doc.getElementsByTagName('gpx').length) { toast('That doesn’t look like a GPX file.'); return; }
  const num = v => { const x = parseFloat(/^\s*-?\d+,\d+\s*$/.test(v || '') ? String(v).replace(',', '.') : v); return Number.isFinite(x) ? x : null; },   // v0.18.4: "32,7157" used to read as 32
  txt = (el, tag) => { const n = el.getElementsByTagName(tag)[0]; return n ? n.textContent.trim().slice(0, 80) : ''; };
  const ok = (lat, lon) => lat != null && lon != null && Math.abs(lat) <= 90 && Math.abs(lon) <= 180;
  const txt2 = (el, tag) => { const n = [...el.children].find(c => c.localName === tag); return n ? n.textContent.trim().slice(0, 400) : ''; };   // the point's own note, not a link's
  const from = /navionics/i.test(doc.documentElement.getAttribute('creator') || '') ? 'Navionics' : file.name.replace(/\.gpx$/i, '').slice(0, 40);
  let nm = 0, nr = 0, nt = 0, far = 0, dup = 0;
  for (const w of [...doc.getElementsByTagName('wpt')].slice(0, 5000)) {
    const lat = num(w.getAttribute('lat')), lon = num(w.getAttribute('lon')); if (!ok(lat, lon)) continue;
    if (!inBox(lat, lon)) far++;
    const la = +lat.toFixed(6), lo = +lon.toFixed(6); if (marks.some(m => m.lat === la && m.lon === lo)) { dup++; continue; }
    const sym = `${txt(w, 'sym')} ${txt(w, 'type')}`.toLowerCase(), note = (txt2(w, 'desc') || txt2(w, 'cmt')).replace(/\s+/g, ' ');
    const type = /bottom note/.test(sym) ? 'bottom' : /wreck/.test(sym) ? 'wreck' : /danger|hazard|obstruct/.test(sym) ? 'hazard' : /reef|rock/.test(sym) ? 'reef' : /kelp/.test(sym) ? 'kelp' : /bait/.test(sym) ? 'bait' : /fish/.test(sym) ? 'fish' : 'pin';
    const tm = Date.parse(txt(w, 'time')), sb = splitBot(note);   // "Bottom: Mussels." from this app's own files comes back as tags
    marks.push({ name: txt(w, 'name') || `Imported ${marks.length + 1}`, lat: la, lon: lo, type, t: Number.isFinite(tm) ? new Date(tm).toISOString() : new Date().toISOString(), ...(sb.note ? { note: sb.note.slice(0, 300) } : {}), ...(sb.bot.length ? { bot: sb.bot } : {}) }); nm++;
  }
  for (const r of [...doc.getElementsByTagName('rte')].slice(0, 200)) {
    const pts = [...r.getElementsByTagName('rtept')].map(p => [num(p.getAttribute('lat')), num(p.getAttribute('lon'))]).filter(p => ok(p[0], p[1])).map(p => [+p[0].toFixed(6), +p[1].toFixed(6)]);
    if (pts.length < 2) continue;
    if (routes.some(x => samePath(x.pts, pts))) { dup++; continue; }   // v0.18.4: the same route again (a file imported twice) is skipped, as spots always were
    routes.push({ id: 'r' + Date.now().toString(36) + nr, name: txt(r, 'name') || `Imported route ${routes.length + 1}`, pts, t: new Date().toISOString() }); nr++;
  }
  for (const t of [...doc.getElementsByTagName('trk')].slice(0, 200)) {
    const raw = [...t.getElementsByTagName('trkpt')].slice(0, 50000).map(p => { const tm = txt(p, 'time'); return [num(p.getAttribute('lat')), num(p.getAttribute('lon')), tm ? Date.parse(tm) : NaN]; }).filter(p => ok(p[0], p[1]));
    if (raw.length < 2) continue;
    const start = Number.isFinite(raw[0][2]) ? raw[0][2] : Date.now(); let dist = 0;
    const pts = raw.map((p, i) => { if (i) dist += map.distance([raw[i - 1][0], raw[i - 1][1]], [p[0], p[1]]) / 1852; return [+p[0].toFixed(6), +p[1].toFixed(6), Number.isFinite(p[2]) ? Math.round((p[2] - start) / 1000) : 0, null]; });
    if (tracks.some(x => samePath(x.pts, pts))) { dup++; continue; }
    tracks.push({ id: 't' + Date.now().toString(36) + nt, name: txt(t, 'name') || `Imported track ${tracks.length + 1}`, start, pts, dist: +dist.toFixed(3), dur: pts[pts.length - 1][2] }); nt++;
  }
  keep('marks', marks); keep('routes', routes); keep('tracks', tracks);
  drawMarks(); drawSaved(); renderMine();
  const got = nm + nr + nt;
  toast(got ? `Added ${nOf(nm, 'spot', 'spots')}${nr ? `, ${nOf(nr, 'route', 'routes')}` : ''}${nt ? `, ${nOf(nt, 'track', 'tracks')}` : ''} from ${from}${dup ? ` (${dup} already here)` : ''}${far ? `. ${far} ${far === 1 ? 'is' : 'are'} outside the app’s area, saved anyway` : ''}.`
    : dup ? `Everything in that file is already here (${dup}).` : 'No spots, routes or tracks in that file.', 6000);
  if (nm) fitTo(marks.slice(-nm).filter(m => inBox(m.lat, m.lon)).map(m => [m.lat, m.lon]));
  return got;
}
const IOS = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
const pickFile = (accept, fn, many = false, always = false) => { const i = document.createElement('input'); i.type = 'file'; if (!IOS || always) i.accept = accept; i.multiple = many;   // iPhones: any file (the content decides), except pictures, where naming the kind brings up the photo library
  i.onchange = () => { if (i.files && i.files.length) (many ? fn([...i.files]) : fn(i.files[0])); }; i.click(); };
const IMPORT_TYPES = '.gpx,.kml,.kmz,.csv,.txt,.json,.geojson,application/gpx+xml,application/vnd.google-earth.kml+xml,application/vnd.google-earth.kmz,application/geo+json,application/json,text/csv,text/plain,application/xml,text/xml';
async function importMany(files) { for (const f of files) await importAny(f); }
$('#navImport').onclick = $('#otherImport').onclick = () => pickFile(IMPORT_TYPES, importMany, true);
$$('.tabs button[data-tab=marks]').forEach(b => b.addEventListener('click', bkLast));
// privacy screen: hide every personal layer and list (for screenshots or handing someone the phone)
function setHide(v) { S.hide = v; apply(); renderMine(); renderLog(); toast(v ? 'Your marks, routes, tracks and catches are hidden.' : 'Showing your stuff again.'); }
$('#hideBtn').onclick = () => setHide(!S.hide); $('#hideBtn2').onclick = () => setHide(!S.hide);

// ---------- the U.S.–Mexico line (NOAA, treaty boundary) and Mexican waters ----------
const borderL = L.layerGroup().addTo(map);
function drawBorder() {
  borderL.clearLayers(); const b = SP.boundary; if (!b || b.length < 2) return;
  borderL.addLayer(L.polyline(b, { pane: 'lines', color: '#ffffff', weight: 5, opacity: .75, interactive: false }));
  borderL.addLayer(L.polyline(b, { pane: 'lines', color: '#b45309', weight: 2.4, dashArray: '10 6', interactive: false }));
  const k = Math.min(b.length - 2, 4), p = [(b[k][0] + b[k + 1][0]) / 2, (b[k][1] + b[k + 1][1]) / 2];
  borderL.addLayer(L.marker(p, { pane: 'marks', interactive: false, keyboard: false, icon: L.divIcon({ className: '', html: '<div class="borderlbl">U.S. ▲ · ▼ Mexico</div>', iconSize: [130, 20], iconAnchor: [65, 24] }) }));
}
function inMexico(ll) {   // south of the treaty line, which runs east to west from the border at Tijuana
  const b = SP.boundary; if (!b || !b.length) return false;
  if (ll.lng >= b[0][1]) return ll.lat < b[0][0];
  for (let k = 0; k < b.length - 1; k++) { const [la1, lo1] = b[k], [la2, lo2] = b[k + 1];
    if (ll.lng <= lo1 && ll.lng >= lo2) return ll.lat < la1 + (ll.lng - lo1) / (lo2 - lo1) * (la2 - la1); }
  return ll.lat < b[b.length - 1][0];
}

// ---------- Baja to Cabo (data/baja.json, pipeline/baja.py): loaded the first time the map goes south of Ensenada ----------
// What's there: NASA's satellite temperature map (MUR, a day behind, no buoys to check it), its breaks, degree lines and
// coastline, and the Navy model's drift. Wind and seas ride in wind.json (W.far); hurricanes in storms.json (below).
const ringBox = r => { let s = 90, n = -90, w = 180, e = -180; for (const q of r) { if (q[1] < s) s = q[1]; if (q[1] > n) n = q[1]; if (q[0] < w) w = q[0]; if (q[0] > e) e = q[0]; } return [s, n, w, e]; };
function setBaja(b) {
  BJ = null; BT = null; BC = null; if (!b || b.v !== 1) return;
  try {
    if (b.t && typeof b.t.temp === 'string') { const t = b.t, arr = unpack(t.temp);
      if (arr.length === t.nx * t.ny) { BT = { ...t, top: t.lat0 + t.res * (t.ny - 1), east: t.lon0 + t.res * (t.nx - 1), rings: (t.land || []).map(r => ({ r, bb: ringBox(r) })) }; BT.f = sampler(arr, 100, -9000, BT); } }
    if (b.c && typeof b.c.u === 'string') { const c = b.c, U = unpack(c.u), V = unpack(c.v);
      if (c.n >= 2 && U.length === c.n * c.nx * c.ny && V.length === U.length) BC = { ...c, U, V }; }
    BJ = b;
  } catch (e) { BT = null; BC = null; }
  rdFresh();
}
const bajaWanted = () => { const b = map.getBounds(); return b.getSouth() < 31.3 || (b.getEast() > -115.6 && b.getSouth() < 32); };   // the screen reaches south of about Ensenada, or the Sea of Cortez
let bjFail = 0;
function loadBaja(force = false) {
  if (bjP && !force) return bjP;
  bjP = fetch('data/baja.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(b => { if (b && (!BJ || b.built !== BJ.built)) { setBaja(b); bajaRedraw(); } return BJ; })
    .catch(() => { bjP = null; bjFail = Date.now(); return BJ; });   // offline or not built: try again in a few minutes
  return bjP;
}
function bajaRedraw() {   // everything Baja adds to: temps, lines, the color scale, current arrows, the wind map's coastline
  wxMasks.clear(); if (D) { buildLines(); computeRange(); water.redraw(); if (S.mode === 'temps') dayUI(); }
  if (map.hasLayer(curL)) curL.redraw(); else if (curShown() !== 'off') apply();   // (with no radar file, the arrows' layer waits for Baja's)
  if (S.mode === 'wind' && W) windL.repaint(); legend();
}
// NOAA's charts and the U.S. aerial photos stop at the border: said once, the first time the map is well into Mexico in a view that uses them
let mxNoted = false;
function mexNote() {
  if (mxNoted || !(S.mode === 'chart' || (S.mode === 'sat' && !CFG.esriKey))) return;
  const c = map.getCenter(); if (c.lat > 31.9 || !inMexico(c)) return;
  mxNoted = true;
  toast(S.mode === 'sat' ? 'The aerial photos stop at the border: down here the Satellite view has the seafloor relief only.' : 'NOAA’s charts stop at the border: down here you see the seafloor relief, not a nautical chart. Navigate with your plotter’s Mexican charts.', 7000, 'under');
}
let tbBaja = false;
map.on('moveend', () => { if (!BJ && bajaWanted() && Date.now() - bjFail > 3e5) loadBaja(); mexNote(); if (STORMS.length) paintStamp();
  if (S.mode === 'temps' && bajaView() !== tbBaja) dayUI(); });   // the Temps bar's source line follows the map across the border

// ---------- hurricanes: the National Hurricane Center's active storms in the eastern Pacific (data/storms.json, pipeline/storms.py) ----------
// On the map whenever one is within about 900 nm of the app's waters: where it is, its forecast track and the cone of
// uncertainty. Within 400 nm of what's on screen it takes the header; Today lists each one with a link to NHC's advisory.
let STORMS = [];
const stormL = L.layerGroup().addTo(map);
const nmToArea = (lat, lon) => { const b = L.latLngBounds(CFG.bounds); return map.distance([lat, lon], [Math.max(b.getSouth(), Math.min(b.getNorth(), lat)), Math.max(b.getWest(), Math.min(b.getEast(), lon))]) / 1852; };
const stormPts = x => [[x.lat, x.lon], ...(x.track || []).map(q => [q.lat, q.lon])];
async function loadStorms() {
  let d;
  try { d = await fetch('data/storms.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null); } catch (e) { stormsState = 'none'; renderAlerts(); return; }   // offline: keep what's showing, and say it wasn't checked
  const built = d ? Date.parse(String(d.built).replace('Z', ':00Z')) : NaN;
  const fresh = d && d.v === 1 && Array.isArray(d.storms) && Date.now() - built < 12 * 36e5;   // an old warning isn't shown as if it were current
  stormsState = fresh ? '' : built ? 'old' : 'none'; stormsBuilt = built || 0;   // v0.18.4: "no storm" and "couldn't check" must not look the same
  STORMS = fresh ? d.storms.filter(x => Number.isFinite(x.lat) && Number.isFinite(x.lon) && Math.min(...stormPts(x).map(p => nmToArea(p[0], p[1]))) < 900) : [];
  drawStorms(); renderAlerts();
}
const stormTitle = x => `${x.kind || 'Tropical cyclone'} ${x.name || ''}`.trim();
const stormLine = x => `${stormTitle(x)}: ${x.kt != null ? `${x.kt} kt winds` : 'strength unknown'}${x.dir != null && x.mph != null ? `, moving ${compassTo(x.dir)} at ${Math.round(x.mph * .869)} kn` : ''}`;   // (NHC gives the way it's moving, in mph)
const compassTo = d => ['north', 'north-northeast', 'northeast', 'east-northeast', 'east', 'east-southeast', 'southeast', 'south-southeast', 'south', 'south-southwest', 'southwest', 'west-southwest', 'west', 'west-northwest', 'northwest', 'north-northwest'][Math.round(d / 22.5) % 16];
function drawStorms() {
  stormL.clearLayers();
  for (const x of STORMS) {
    if (Array.isArray(x.cone) && x.cone.length > 2) stormL.addLayer(L.polygon(x.cone, { pane: 'lines', color: '#ffffff', weight: 2, dashArray: '6 5', fillColor: '#ffffff', fillOpacity: .16, interactive: false }));
    const tr = stormPts(x);
    if (tr.length > 1) { stormL.addLayer(L.polyline(tr, { pane: 'lines', color: '#0b2239', weight: 5, opacity: .8, interactive: false })); stormL.addLayer(L.polyline(tr, { pane: 'lines', color: '#ff4d4d', weight: 2.4, dashArray: '8 6', interactive: false })); }
    for (const q of x.track || []) stormL.addLayer(L.circleMarker([q.lat, q.lon], { pane: 'marks', radius: 5, color: '#0b2239', weight: 2, fillColor: q.kt >= 64 ? '#ff4d4d' : '#ffb020', fillOpacity: 1 })
      .bindTooltip(esc(`${q.t || ''}${q.kt != null ? ` · ${q.kt} kt` : ''}`), { className: 'lbl', direction: 'right', offset: [7, 0] }));
    const m = L.marker([x.lat, x.lon], { pane: 'marks', keyboard: false, title: stormTitle(x), icon: L.divIcon({ className: '', html: `<div class="stormtag">🌀 ${esc(stormTitle(x))}${x.kt != null ? ` · ${x.kt} kt` : ''}</div>`, iconSize: [0, 0] }) });
    m.on('click', e => { L.DomEvent.stopPropagation(e); toast(`${stormLine(x)}. Dashed line: NHC's forecast track; white area: the cone its center will likely stay in. Plan › Today has the advisory link.`, 8000); });
    stormL.addLayer(m);
  }
}
function stormHit() {   // the nearest storm within 400 nm of the middle of the screen (where it is now or will be), or null
  const c = map.getCenter(); let best = null;
  for (const x of STORMS) { const d = Math.min(...stormPts(x).map(p => map.distance(c, p) / 1852)); if (d < 400 && (!best || d < best.d)) best = { x, d }; }
  return best && best.x;
}
const stormConeAt = ll => STORMS.find(   // (inRing: the MPA section's, [lat, lon] rings)
  x => Array.isArray(x.cone) && x.cone.length > 2 && inRing(x.cone, ll.lat, ll.lng));
function stormsHtml() {   // Today: each storm near the app's waters, with NHC's advisory
  return STORMS.map(x => `<div class="al warn"><strong><i class="ic ic-storm" aria-hidden="true"></i> ${esc(stormTitle(x))}</strong> <span class="when">${x.updated ? esc(fmtStamp.format(new Date(x.updated))) : ''}</span><br>${esc(stormLine(x))}, ${Math.round(nmToArea(x.lat, x.lon)) < 5 ? 'inside the map’s waters' : `${Math.round(nmToArea(x.lat, x.lon))} nm from the map’s waters`}.${x.mb ? ` Pressure ${x.mb} mb.` : ''}<br><a href="${esc(/^https:\/\/www\.nhc\.noaa\.gov\//.test(x.link || '') ? x.link : 'https://www.nhc.noaa.gov/')}" target="_blank" rel="noopener noreferrer">NHC’s advisory</a> · the map shows its forecast track and cone.</div>`).join('');
}

// ---------- charted structure (data/structure.json: wrecks, reefs, rocks, bottom samples) and MPAs (data/mpa.json) ----------
// Areas whose rule for boat anglers is simple enough to say, read on CDFW's page and in 14 CCR 632(b) (Dec 22, 2026: "The recreational take of finfish
// by hook and line or by spearfishing ... is allowed"). Kyle, Dec 22: say it plainly, and leave tidepool rules out. These are the areas a plan may
// stop in; the words are only for a reserve map that hasn't loaded. Once it has, the area's own rule in data/mpa.json is shown.
const HOOK_OK = 'a state conservation area where hook-and-line fishing and spearfishing for fish are allowed';
const MPA_KNOWN = { 'Dana Point SMCA': HOOK_OK, 'Crystal Cove SMCA': HOOK_OK, 'Cat Harbor SMCA': HOOK_OK };
let STRUCT = null, MPAS = null;   // MPAS stays null until the reserve map has loaded (v0.18.4: a failed load is never "no reserves")
// v0.25.0 (Kyle's request, Dec 11, 2026): pipes on NOAA's charts (data/pipes.json, pipeline/static_layers.py): sewer outfalls,
// intakes, oil and gas lines. They hold fish the way a reef does. v0.26.0 (Kyle, Dec 11): always on the Bottom view, labeled with
// the outfall's name; elsewhere (not Wind) with the wrecks-and-rocks switch. Big outfalls carry a record (name, operator, permit,
// how the position was found): several were redrawn on their ridges on the seafloor survey, where NOAA's chart was off.
let PIPES = null, pipeDrawn = [], pipeFail = 0, pipeTold = 0, pipeWas = null;
const pipeL = L.layerGroup();
const pipesWanted = () => S.mode !== 'wind' && (S.mode === 'gray' || !!S.struct);
const PWORD = { sewer: 'Sewer pipe', intake: 'Intake pipe', oil: 'Oil or gas line', pipe: 'Pipeline' };
// their own pane, above the canvases in 'lines' (the top one of those takes every tap, even where it draws nothing), as SVG whose
// blank space lets taps through (app.css), each with an invisible 20-pixel strip so a finger can find a 2-pixel line
const pipeSvg = L.svg({ pane: 'pipes', padding: .3 });
const structL = L.layerGroup(), mpaL = L.layerGroup(), structCv = L.canvas({ pane: 'lines', padding: .3 }), mpaCv = L.canvas({ pane: 'lines', padding: .3 });
const BLET = { 'b-rock': 'R', 'b-gravel': 'G', 'b-sand': 'S', 'b-mud': 'M' };
// words shown beside the symbols when zoomed in close
const SWORD = { wreck: 'Wreck', 'wreck!': 'Dangerous wreck', reef: 'Artificial reef' };
const RWORD = { 'rock awash': 'Rock awash', 'rock that covers and uncovers': 'Rock, dries at low tide', 'rock, always under water': 'Submerged rock',
  obstruction: 'Obstruction', 'snag/stump': 'Snag', 'foul area': 'Foul ground', 'foul ground': 'Foul ground' };
const capw = s => { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); };
let pipeLoading = null;
function loadPipes() {   // separate from the wrecks: either file can fail without hiding the other
  if (PIPES || pipeLoading || Date.now() - pipeFail < 6e4) return pipeLoading;
  pipeLoading = (async () => {
    try { const d = await fetch('data/pipes.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); if (!d || !Array.isArray(d.pipes)) throw new Error('shape');
      PIPES = d.pipes.map(([k, mi, ft, note, pts, m]) => ({ k, mi, ft, note, pts, m: m && typeof m === 'object' ? m : null, bb: L.latLngBounds(pts), own: pts.reduce((a, q, i) => i ? a + map.distance(pts[i - 1], q) : 0, 0) / 1609.344 })); }
    catch (e) { PIPES = null; pipeFail = Date.now(); if (pipesWanted()) pipeNotice(); return; }
    finally { pipeLoading = null; }
    drawPipeLayer();
  })();
  return pipeLoading;
}
function pipeNotice() { if (pipeTold !== pipeFail) { pipeTold = pipeFail; toast('⚠️ The pipe lines didn’t load, so none are showing. Saltwater Dashboard tries again in a minute.', 6500); } }
function drawPipeLayer() {   // v0.26.0: the pipes' own layer, drawn for the view
  pipeL.clearLayers(); pipeDrawn = [];
  if (!pipesWanted()) return;
  if (!PIPES) { if (pipeFail && Date.now() - pipeFail < 6e4) pipeNotice(); else loadPipes(); return; }
  const z = map.getZoom(); if (z < 9) return;
  drawPipes(z, map.getBounds().pad(.25), map.getBounds());
}
async function loadStruct() {   // v0.18.4: a failed load used to count as "no wrecks or rocks here" until the page was reloaded, with the switch still on and nothing said
  if (!PIPES) loadPipes(); else drawPipeLayer();
  if (STRUCT) { drawStruct(); return; }
  try { STRUCT = await fetch('data/structure.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }); if (!STRUCT || !Array.isArray(STRUCT.items)) throw new Error('shape'); }
  catch (e) { STRUCT = null; if (S.struct || S.preset === 'rocks') toast('⚠️ The wreck and rock marks didn’t load, so none are showing. Switch the layer off and on to try again.', 6500); return; }
  drawStruct();
}
async function loadMpa() { if (MPAS) { drawMpa(); return; } try { MPAS = await fetch('data/mpa.json').then(r => r.json()); } catch (e) { return; }
  for (const a of MPAS.areas) a.bb = L.latLngBounds(a.rings.flat()); drawMpa(); legend(); pinsForFish();
  if (lastPlan?.noMpa) planRun(); }   // a plan made before the reserves could be checked is made again
function drawPipes(z, b, view) {   // v0.25.0
  const mid = map.latLngToContainerPoint(view.getCenter()), placed = [], words = [];
  PIPES.forEach((p, i) => {
    if (!b.intersects(p.bb)) return;
    const miles = Math.max(.1, Math.round(p.mi * 10) / 10).toLocaleString('en-US');
    const word = (p.m && p.m.n) || PWORD[p.k] || 'Pipe';
    const tap = e => { L.DomEvent.stopPropagation(e); if (measuring) { addRoutePt(e.latlng); return; }
      toast(`${word}${p.m && p.m.o ? ` (${p.m.o})` : ''}: ${p.mi > p.own * 1.1 ? `part of about ${miles} miles of connected pipe` : `about ${miles} miles long`}${p.ft ? `, its far end in about ${p.ft} ft` : ''}.${p.note ? ` Chart note: ${p.note}${/[.!?]$/.test(p.note) ? '' : '.'}` : ''} ${p.m && p.m.h ? p.m.h : 'From NOAA’s nautical chart.'} Not for navigation.`, p.m ? 10000 : 7000); };
    for (const [color, weight, opacity] of [['#000', 20, 0], ['#fff', 5.2, .92], ['#14181d', 2.4, .92]])
      pipeL.addLayer(L.polyline(p.pts, { renderer: pipeSvg, color, weight, opacity, lineCap: 'round', lineJoin: 'round' }).on('click', tap));
    pipeDrawn.push({ i, k: p.k, mi: p.mi, ft: p.ft, n: p.m ? p.m.n : null });
    if (z < 13) return;
    let best = null;   // the words go where the line passes closest to the middle of the screen
    for (let j = 0; j + 1 < p.pts.length; j++) {
      const x = L.LineUtil.closestPointOnSegment(mid, map.latLngToContainerPoint(p.pts[j]), map.latLngToContainerPoint(p.pts[j + 1])), d = x.distanceTo(mid);
      if (!best || d < best[0]) best = [d, x];
    }
    if (best) words.push([p.m ? 0 : 1, best[0], best[1], word]);
  });
  // v0.26.0: a named outfall gets its words before an unnamed pipe nearby (off Dana Point, a short harbor pipe took the spot)
  words.sort((a, c) => a[0] - c[0] || a[1] - c[1]);
  for (const [, , x, word] of words) {
    const ll = map.containerPointToLatLng(x);
    if (!view.contains(ll) || placed.some(q => q.distanceTo(x) < 90)) continue;
    placed.push(x); const left = x.x > map.getSize().x * .55;   // words point away from the buttons on the right edge
    pipeL.addLayer(L.tooltip({ permanent: true, interactive: false, className: 'lbl sm', direction: left ? 'left' : 'right', offset: [left ? -8 : 8, 0] }).setLatLng(ll).setContent(esc(word)));
  }
}
function drawStruct() {
  structL.clearLayers(); if (!S.struct) return;
  const z = map.getZoom(), b = map.getBounds().pad(.25), view = map.getBounds();
  if (!STRUCT) return;
  let small = 0; const placed = [];   // labels on rocks and obstructions, capped so a crowded harbor stays readable
  for (const [t, la, lo, name, dft, info] of STRUCT.items) {
    if (!b.contains([la, lo])) continue;
    if (t in BLET) continue;   // bottom samples are drawn by the Bottom type layer now (bottom.json has more of them)
    if (t === 'rock' && z < 12) continue;
    if ((t === 'obstruction' || t === 'foul') && z < 11) continue;
    if (z < 10 && t !== 'reef') continue;
    const ft = dft != null && dft !== '' ? ` · ${Number(dft).toLocaleString('en-US')} ft` : '';
    let m;
    if (t === 'rock' || t === 'obstruction' || t === 'foul') {
      m = L.circleMarker([la, lo], { renderer: structCv, radius: t === 'rock' ? 3.6 : 4.6, color: '#fff', weight: 1.3, fillColor: t === 'rock' ? '#6b4a1f' : t === 'foul' ? '#9a7b2f' : '#3d2a12', fillOpacity: .95 });
      // rocks that dry at low tide line the beach by the dozen: their dots stay, but only named, charted-depth,
      // submerged rocks and obstructions get words, and the same words aren't repeated within ~110 px
      const intertidal = t === 'rock' && (info === 'rock that covers and uncovers' || info === 'rock awash');
      if (z >= 15 && small < 40 && view.contains([la, lo]) && (name || ft || !intertidal)) {
        const txt = (name || RWORD[info] || capw(info)) + ft, pt = map.latLngToContainerPoint([la, lo]);
        if (!placed.some(([q, s]) => s === txt && q.distanceTo(pt) < 110)) { placed.push([pt, txt]); small++;
          const left = pt.x > map.getSize().x * .55;   // words point away from the buttons on the right edge
          m.bindTooltip(esc(txt), { className: 'lbl sm', direction: left ? 'left' : 'right', offset: [left ? -6 : 6, 0], permanent: true }); }
      }
    } else {
      m = L.marker([la, lo], { pane: 'marks', keyboard: false, icon: L.divIcon({ className: '', html: `<div class="stk ${t === 'wreck!' ? 'dw' : t}">${t === 'reef' ? '◆' : '⚓'}</div>`, iconSize: [24, 24], iconAnchor: [12, 12] }) });
      const txt = z >= 13 ? (name || SWORD[t]) + ft : name;   // at 13+ every wreck and reef says what it is
      const left = z >= 13 && map.latLngToContainerPoint([la, lo]).x > map.getSize().x * .55;
      if (txt && z >= 12) m.bindTooltip(esc(txt), { className: 'lbl', direction: left ? 'left' : 'right', offset: [left ? -10 : 10, 0], permanent: true });
    }
    m.on('click', e => { L.DomEvent.stopPropagation(e); if (measuring) { addRoutePt(L.latLng(la, lo)); return; }
      toast(`${name ? `${name}: ` : ''}${info}${dft ? `, charted at ${dft} ft` : ''}. From NOAA charts.`, 5000); });
    structL.addLayer(m);
  }
}

// ---------- what's on the bottom (data/bottom.json; pipeline/bottom.py) ----------
// Words on the map from zoom 13: NOAA's chart bottom samples (sand, mud, gravel, rock, shells: single grabs, many decades old),
// the chart's kelp and near-shore rock ledges, eelgrass beds in the bays (the most ever mapped) and, in the state's mapped waters,
// its seafloor map: rock outlined and hatched, with "Rock" and "Sand or mud" written on the bigger patches. No public map has
// mussel or clam beds; the angler's own bottom notes on marks fill that in.
let BOT = null, botP = null, btTimer = null;
const BT_Z = 13;
const BT_COL = { sand: '#e0ae45', mud: '#7a5636', clay: '#a3683e', silt: '#8d6e52', gravel: '#8f969c', pebbles: '#8f969c', cobbles: '#7d858c', stone: '#5a5f63',
  rock: '#2b2f33', boulder: '#2b2f33', boulders: '#2b2f33', lava: '#2b2f33', shells: '#f0c4ae', coral: '#ff7f8f', weed: '#2f8f46' };
const BT_RANK = { shells: 0, gravel: 1, pebbles: 1, cobbles: 1, coral: 1, rock: 2, boulder: 2, boulders: 2, stone: 2, clay: 3, silt: 3, mud: 4, sand: 5 };   // rarer bottoms get their words first
const btMain = nat => nat.split(' ').pop().split(',')[0];
const btWord = nat => { const p = nat.split(' '), q = p.length > 1 ? p[0] + ' ' : '', w = p[p.length - 1].split(',');
  return capw(q + (w.length > 1 ? `${w.slice(0, -1).join(', ')} & ${w[w.length - 1]}` : w[0])); };
const decR = r => { const o = []; let a = 0, b = 0; for (let i = 0; i + 1 < r.length; i += 2) { a += r[i]; b += r[i + 1]; o.push([a / 1e5, b / 1e5]); } return o; };
const inPoly = (rings, ll) => { let c = false; for (const r of rings) if (inRing(r, ll.lat, ll.lng)) c = !c; return c; };
const btOn = () => !!S.btype && (S.mode === 'gray' || S.mode === 'sat') && map.getZoom() >= BT_Z;
const btL = L.layerGroup(), btPolyL = L.layerGroup(), btCv = L.canvas({ pane: 'lines', padding: .3 }), btDotCv = L.canvas({ pane: 'lines', padding: .2 });
const btSoon = () => { clearTimeout(btTimer); btTimer = setTimeout(drawBottom, 140); };
function loadBottom() {
  if (BOT || botP) return botP;
  botP = fetch('data/bottom.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
    const poly = rings => { const rr = rings.map(decR).filter(r => r.length > 2); return { rings: rr, bb: L.latLngBounds(rr[0]) }; };
    BOT = { pts: d.pts || [], kp: d.kp || [], rock: (d.rock || []).map(([r, t]) => ({ ...poly(r), t })), kelp: (d.kelp || []).map(poly), grass: (d.grass || []).map(g => ({ ...poly(g.r), n: g.n, y: g.y })) };
    btPolys(); btSync(); legend();
    const el = $('#rdBottom'); if (el && el.dataset.lat) botSet(el);
  }).catch(() => { botP = null; });
  return botP;
}
// grass and kelp are drawn as little pictures, not a green tint: with Fit colors, any depth can come out green
function patt(draw, n) {   // a small repeating picture to fill an area with, crisp on retina screens
  const cv = document.createElement('canvas'); cv.width = cv.height = n * DPR; const x = cv.getContext('2d'); x.scale(DPR, DPR); draw(x);
  const p = x.createPattern(cv, 'repeat'); try { p.setTransform(new DOMMatrix().scale(1 / DPR)); } catch (e) { /* older browsers: a little soft */ }
  return { p, url: cv.toDataURL(), px: x.getImageData(0, 0, n * DPR, n * DPR).data, n: n * DPR };
}
const GRASS = patt(x => { x.lineCap = 'round';   // tufts of grass
  const tuft = (cx, cy) => [[-2.3, 4], [0, 5.3], [2.3, 4]].forEach(([dx, h]) => { x.beginPath(); x.moveTo(cx, cy); x.lineTo(cx + dx, cy - h); x.stroke(); });
  for (const [w, c] of [[2.9, 'rgba(255,255,255,.85)'], [1.35, '#11591b']]) { x.lineWidth = w; x.strokeStyle = c; tuft(4.5, 7.5); tuft(13.5, 16.8); } }, 18);
const KELPP = patt(x => { x.lineCap = 'round';   // wavy fronds
  for (const [w, c] of [[2.8, 'rgba(255,255,255,.8)'], [1.3, '#0d4a21']]) { x.lineWidth = w; x.strokeStyle = c;
    for (const [ox, oy] of [[1.5, 5], [8.5, 12.5]]) { x.beginPath(); x.moveTo(ox, oy); x.bezierCurveTo(ox + 1.5, oy - 2.6, ox + 3, oy + 2.6, ox + 4.5, oy); x.stroke(); } } }, 14);
function btPolys() {   // kelp beds, eelgrass and charted rock ledges, so the relief still shows through
  btPolyL.clearLayers(); if (!BOT) return;
  for (const g of BOT.grass) btPolyL.addLayer(L.polygon(g.rings, { renderer: btCv, interactive: false, stroke: false, fillColor: GRASS.p, fillOpacity: 1 }));   // no outlines: a bay's beds run together
  for (const k of BOT.kelp) btPolyL.addLayer(L.polygon(k.rings, { renderer: btCv, interactive: false, color: '#0d4a21', weight: 1.5, dashArray: '5 3', fillColor: KELPP.p, fillOpacity: 1 }));
  for (const r of BOT.rock) btPolyL.addLayer(L.polygon(r.rings, { renderer: btCv, interactive: false, color: '#1c1610', weight: 1.2, fillColor: '#2b2f33', fillOpacity: .3 }));
}
// the state's rock, outlined and dotted (drawn from the same tiles as the orange rock layer, which it stands in for)
const rockImg = new Map();
function rockImage(z, x, y) {
  const k = `${z}/${x}/${y}`; let p = rockImg.get(k);
  if (!p) { p = new Promise(res => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = rockUrl(z, x, y); }); rockImg.set(k, p);
    if (rockImg.size > 96) rockImg.delete(rockImg.keys().next().value); }
  return p;
}
const RockHatch = L.GridLayer.extend({
  createTile(c, done) {
    const cv = document.createElement('canvas'), W = 256 * DPR; cv.width = cv.height = W;
    const dz = Math.max(0, c.z - 14), sx = c.x >> dz, sy = c.y >> dz, sz = c.z - dz;
    if (!ROCK || !ROCK.has.has(`${sz}/${sx}/${sy}`)) { setTimeout(() => done(null, cv), 0); return cv; }
    const part = 256 >> dz, ox = (c.x - (sx << dz)) * part, oy = (c.y - (sy << dz)) * part, gx0 = c.x * W, gy0 = c.y * W;
    const blur = `blur(${(W / part * (dz ? .45 : .6)).toFixed(1)}px)`;   // rounds off the survey's 10 m steps and closes pinholes (ignored where unsupported)
    const here = () => rockImage(sz, sx, sy).then(im => {   // on the page (no worker for pictures)
      if (!im) return;
      try {
        const tmp = document.createElement('canvas'); tmp.width = tmp.height = W; const tc = tmp.getContext('2d'); tc.imageSmoothingEnabled = true; tc.filter = blur;
        tc.drawImage(im, ox, oy, part, part, 0, 0, W, W);
        cv.getContext('2d').putImageData(new ImageData(SFCRelief.rockDots(tc.getImageData(0, 0, W, W).data, W, gx0, gy0, DPR), W, W), 0, 0);
      } catch (e) { /* leave the tile empty */ }
    });
    (DW.pics() ? DW.run({ kind: 'rock', url: rockUrl(sz, sx, sy), W, ox, oy, part, blur, gx0, gy0, dpr: DPR }, cv)
      .then(r => { if (r && r.px && cv.width) cv.getContext('2d').putImageData(new ImageData(r.px, W, W), 0, 0); }, e => { DW.picFailed(e); if (cv.width) return here(); })
      : here()).then(() => done(null, cv), () => done(null, cv));
    return cv;
  },
});
const btHatchL = new RockHatch({ pane: 'depth', zIndex: 6, minZoom: BT_Z, tileSize: 256, keepBuffer: 1 });
// ---------- this season's kelp canopy, seen by satellite (data/kelp.json, tiles/kelp; pipeline/kelp.py) ----------
// Sentinel-2 looks from the last ~4 months: a pixel is kelp where its near-infrared beat its red in at least 2 clear looks and a
// quarter of them. Drawn as fronds with a dark green edge; the tap says when the satellite saw it.
let KELP = null, kelpP = null; const kelpPx = new Map(), kelpImg = new Map();
function loadKelp() {
  if (KELP || kelpP) return kelpP;
  kelpP = fetch('data/kelp.json').then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(k => { k.has = new Set((k.tiles || []).map(([x, y]) => `${x}/${y}`)); KELP = k; btSync(); legend(); }).catch(() => {});   // none yet (or offline): not asked again this visit
  return kelpP;
}
const kelpWhen = () => KELP && KELP.from ? `${lab(KELP.from)}–${lab(KELP.to)}` : 'recent months';
function kelpImage(x, y) {
  const k = `${x}/${y}`; let p = kelpImg.get(k);
  if (!p) { p = new Promise(res => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = new URL(`tiles/kelp/14/${x}/${y}.png`, location.href).href; });
    kelpImg.set(k, p); if (kelpImg.size > 96) kelpImg.delete(kelpImg.keys().next().value); }
  return p;
}
const KelpLayer = L.GridLayer.extend({
  createTile(c, done) {
    const cv = document.createElement('canvas'), W = 256 * DPR, parts = []; cv.width = cv.height = W;
    if (KELP && c.z >= 14) { const dz = c.z - 14, sx = c.x >> dz, sy = c.y >> dz, part = 256 >> dz;
      if (KELP.has.has(`${sx}/${sy}`)) parts.push({ x: sx, y: sy, sx: (c.x - (sx << dz)) * part, sy: (c.y - (sy << dz)) * part, sw: part, dx: 0, dy: 0, dw: W }); }
    else if (KELP && c.z === 13) for (let j = 0; j < 2; j++) for (let i = 0; i < 2; i++) { const x = c.x * 2 + i, y = c.y * 2 + j;   // zoom 13: its four zoom-14 tiles
      if (KELP.has.has(`${x}/${y}`)) parts.push({ x, y, sx: 0, sy: 0, sw: 256, dx: i * W / 2, dy: j * W / 2, dw: W / 2 }); }
    if (!parts.length) { setTimeout(() => done(null, cv), 0); return cv; }
    // on a darkened olive mat (kelp canopy looks dark from above): it stands out on any depth color, which Fit colors can make anything
    const gx0 = c.x * W, gy0 = c.y * W, blur = c.z > 14 ? `blur(${(W / parts[0].sw * .45).toFixed(1)}px)` : '';   // softens the 20 m pixels zoomed in
    const here = () => Promise.all(parts.map(p => kelpImage(p.x, p.y))).then(ims => {   // on the page (no worker for pictures)
      try {
        const tmp = document.createElement('canvas'); tmp.width = tmp.height = W; const tc = tmp.getContext('2d'); tc.imageSmoothingEnabled = true; if (blur) tc.filter = blur;
        parts.forEach((p, i) => { if (ims[i]) tc.drawImage(ims[i], p.sx, p.sy, p.sw, p.sw, p.dx, p.dy, p.dw, p.dw); });
        cv.getContext('2d').putImageData(new ImageData(SFCRelief.kelpMat(tc.getImageData(0, 0, W, W).data, W, gx0, gy0, KELPP.px, KELPP.n), W, W), 0, 0);
      } catch (e) { /* leave the tile empty */ }
    });
    (DW.pics() ? DW.run({ kind: 'kelp', parts: parts.map(p => ({ ...p, url: new URL(`tiles/kelp/14/${p.x}/${p.y}.png`, location.href).href })), W, gx0, gy0, blur, P: KELPP.px, PN: KELPP.n }, cv)
      .then(r => { if (r && r.px && cv.width) cv.getContext('2d').putImageData(new ImageData(r.px, W, W), 0, 0); }, e => { DW.picFailed(e); if (cv.width) return here(); })
      : here()).then(() => done(null, cv), () => done(null, cv));
    return cv;
  },
});
const kelpL = new KelpLayer({ pane: 'depth', zIndex: 7, minZoom: BT_Z, tileSize: 256, keepBuffer: 1 });
for (const lyr of [btHatchL, kelpL]) lyr.on('tileunload', e => { const t = e.tile; if (t && t.getContext) t.width = t.height = 0; });   // free the canvas; a worker skips it if still waiting
function kelpAt(ll) {   // the share of clear satellite looks that saw kelp canopy here (0-1); undefined while its tile loads
  if (!KELP) return 0;
  const p = map.project(ll, 14), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256), k = `${tx}/${ty}`;
  if (!KELP.has.has(k)) return 0;
  const a = kelpPx.get(k);
  if (!a) {
    if (!kelpPx.has(k)) { kelpPx.set(k, null);
      kelpImage(tx, ty).then(im => { if (!im) { kelpPx.delete(k); return; }
        try { const cv = document.createElement('canvas'); cv.width = cv.height = 256; const cx = cv.getContext('2d'); cx.drawImage(im, 0, 0);
          const d = cx.getImageData(0, 0, 256, 256).data, al = new Uint8Array(65536); for (let i = 0; i < 65536; i++) al[i] = d[i * 4 + 3] > 127 ? Math.max(1, d[i * 4]) : 0; kelpPx.set(k, al); } catch (e) { kelpPx.delete(k); return; }   // the gray is the share
        const el = $('#rdBottom'); if (el && el.dataset.lat) botSet(el);
        if (BOT && btOn()) btSoon(); }); }
    return undefined;
  }
  const x = Math.floor(p.x - tx * 256), y = Math.floor(p.y - ty * 256); let best = 0;   // within ~10 m
  for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const xx = x + dx, yy = y + dy; if (xx >= 0 && xx < 256 && yy >= 0 && yy < 256) best = Math.max(best, a[yy * 256 + xx]); }
  return best / 255;
}
const kelpInView = () => { if (!KELP) return false; const b = map.getBounds(), a = map.project(b.getNorthWest(), 14), c = map.project(b.getSouthEast(), 14);
  for (let x = Math.floor(a.x / 256); x <= Math.floor(c.x / 256); x++) for (let y = Math.floor(a.y / 256); y <= Math.floor(c.y / 256); y++) if (KELP.has.has(`${x}/${y}`)) return true; return false; };
function btSync() {   // which pieces show, for the zoom and settings now
  const on = btOn(); if (on && !BOT) loadBottom(); if (on && !KELP) loadKelp();
  for (const [layer, want] of [[btPolyL, on && !!BOT], [btL, on && !!BOT], [btHatchL, on && !!ROCK && !S.hard], [kelpL, on && !!KELP]]) {
    if (want && !map.hasLayer(layer)) layer.addTo(map); if (!want && map.hasLayer(layer)) map.removeLayer(layer);
  }
  if (on && BOT) btSoon(); else btL.clearLayers();
}
function drawBottom() {
  btL.clearLayers(); if (!BOT || !btOn()) return;
  const sz = map.getSize(), view = map.getBounds(), b = view.pad(.1), boxes = [], mr = map.getContainer().getBoundingClientRect();
  for (const el of [$('#legend'), $('#modes'), $('#botBar'), $('#readout'), $('#sheet')]) {   // the panels over the map: no words under them
    if (!el || el.hidden) continue; const r = el.getBoundingClientRect(); if (r.width && r.height) boxes.push([r.left - mr.left, r.top - mr.top, r.right - mr.left, r.bottom - mr.top]); }
  const free = (x0, y0, x1, y1) => {   // room for a word here? (not under the round buttons on the right, not on another word)
    if (x0 < 2 || y0 < 2 || x1 > sz.x - 60 || y1 > sz.y - 2) return false;
    for (const q of boxes) if (x0 < q[2] + 3 && x1 > q[0] - 3 && y0 < q[3] + 2 && y1 > q[1] - 2) return false;
    boxes.push([x0, y0, x1, y1]); return true;
  };
  const tw = w => w.length * 6.9 + 4;
  const word = (ll, html) => btL.addLayer(L.marker(ll, { pane: 'marks', interactive: false, keyboard: false, icon: L.divIcon({ className: '', html, iconSize: [0, 0], iconAnchor: [0, 0] }) }));
  // 1. the samples (NOAA's charts, then USGS's): words where they fit, rarer bottoms first, and the same word not again within
  // ~110 px, so a sand flat says "Sand" a few times, not forty; dots for the rest unless the view is crowded with them
  const pts = BOT.pts.filter(p => b.contains([p[0], p[1]])).sort((a, c) => (BT_RANK[btMain(a[2])] ?? 3) - (BT_RANK[btMain(c[2])] ?? 3));
  const said = [], dots = pts.length <= 140;
  for (const [la, lo, nat] of pts) {
    const p = map.latLngToContainerPoint([la, lo]), w = btWord(nat), col = BT_COL[btMain(nat)] || '#888';
    if (said.length < 45 && !said.some(q => q[2] === w && Math.abs(q[0] - p.x) < 110 && Math.abs(q[1] - p.y) < 110) && free(p.x - 9, p.y - 10, p.x + 16 + tw(w), p.y + 10)) {
      said.push([p.x, p.y, w]); word([la, lo], `<span class="btw"><i style="background:${col}"></i>${esc(w)}</span>`); }
    else if (dots) btL.addLayer(L.circleMarker([la, lo], { renderer: btDotCv, interactive: false, radius: 3.6, color: '#fff', weight: 1.3, fillColor: col, fillOpacity: .95 }));
  }
  // 2. the chart's kelp symbols (old surveys; the satellite's kelp gets the words, step 4)
  for (const [la, lo] of BOT.kp) if (b.contains([la, lo])) word([la, lo], '<span class="kg old">🌿</span>');
  // 3. a word in the middle of each kelp bed and eelgrass bed big enough to hold one
  const areaWord = (a, w, cls) => {
    if (!b.intersects(a.bb)) return;
    const p0 = map.latLngToContainerPoint(a.bb.getNorthWest()), p1 = map.latLngToContainerPoint(a.bb.getSouthEast());
    if ((p1.x - p0.x) * (p1.y - p0.y) < 2600) return;
    const vb = L.latLngBounds([Math.max(a.bb.getSouth(), view.getSouth()), Math.max(a.bb.getWest(), view.getWest())], [Math.min(a.bb.getNorth(), view.getNorth()), Math.min(a.bb.getEast(), view.getEast())]);
    const m = vb.getCenter(); let c = inPoly(a.rings, m) ? m : null;
    if (!c) { let bd = Infinity; const sw = vb.getSouthWest(), ne = vb.getNorthEast();   // a bent bed: the inside point nearest the middle of what's on screen
      for (let i = 1; i < 8; i++) for (let j = 1; j < 8; j++) { const q = L.latLng(sw.lat + (ne.lat - sw.lat) * i / 8, sw.lng + (ne.lng - sw.lng) * j / 8), d = (q.lat - m.lat) ** 2 + (q.lng - m.lng) ** 2;
        if (d < bd && inPoly(a.rings, q)) { bd = d; c = q; } } }
    if (!c) return;
    const p = map.latLngToContainerPoint(c), h = (tw(w) + 8) / 2;
    if (free(p.x - h, p.y - 9, p.x + h, p.y + 9)) word(c, `<span class="bta ${cls}">${w}</span>`);
  };
  for (const g of BOT.grass) areaWord(g, 'Eelgrass', 'eel');
  for (const k of BOT.kelp) areaWord(k, 'Kelp', 'kelp');
  // 4. this season's kelp (satellite): a word on each patch big enough, found on a 26 px grid
  if (KELP && kelpInView()) {
    const C = 26, nx = Math.floor((sz.x - 60) / C), ny = Math.floor(sz.y / C), on = new Uint8Array(nx * ny), seen = new Uint8Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) { const v = kelpAt(map.containerPointToLatLng([i * C + C / 2, j * C + C / 2])); if (v >= .25) on[j * nx + i] = 1; }
    for (let s0 = 0; s0 < nx * ny; s0++) {
      if (!on[s0] || seen[s0]) continue; const q = [s0], cells = []; seen[s0] = 1;
      while (q.length) { const s1 = q.pop(); cells.push(s1); const i = s1 % nx, j = (s1 / nx) | 0;
        for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const ii = i + di, jj = j + dj, k = jj * nx + ii; if (ii >= 0 && jj >= 0 && ii < nx && jj < ny && !seen[k] && on[k]) { seen[k] = 1; q.push(k); } } }
      if (cells.length < 2) continue;
      const c = cells[(cells.length / 2) | 0], x = (c % nx) * C + C / 2, y = ((c / nx) | 0) * C + C / 2, h = (tw('Kelp') + 8) / 2;
      if (free(x - h, y - 9, x + h, y + 9)) word(map.containerPointToLatLng([x, y]), '<span class="bta kelp">Kelp</span>');
    }
  }
  // 5. the state's map: one word on each bigger patch of rock, or of sand and mud, found on a 26 px grid
  if (ROCK && ROCK.box.intersects(view)) {
    const C = 26, nx = Math.floor((sz.x - 60) / C), ny = Math.floor(sz.y / C), cls = new Int8Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
      const ll = map.containerPointToLatLng([i * C + C / 2, j * C + C / 2]); if (!rockCov(ll.lat, ll.lng)) continue;
      const a = rockPxAt(ll); if (a !== undefined) cls[j * nx + i] = a >= 100 ? 1 : 2;   // still loading: its tile's loader redraws the words
    }
    const seen = new Uint8Array(nx * ny);
    for (let s0 = 0; s0 < nx * ny; s0++) {
      const t = cls[s0]; if (!t || seen[s0]) continue;
      const q = [s0], cells = []; seen[s0] = 1;
      while (q.length) { const s1 = q.pop(); cells.push(s1); const i = s1 % nx, j = (s1 / nx) | 0;
        for (const [di, dj] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { const ii = i + di, jj = j + dj, k = jj * nx + ii; if (ii >= 0 && jj >= 0 && ii < nx && jj < ny && !seen[k] && cls[k] === t) { seen[k] = 1; q.push(k); } } }
      if (cells.length < (t === 1 ? 5 : 12)) continue;
      let mx = 0, my = 0; for (const c of cells) { mx += c % nx; my += (c / nx) | 0; } mx /= cells.length; my /= cells.length;
      let best = cells[0], bd = Infinity; for (const c of cells) { const d = (c % nx - mx) ** 2 + (((c / nx) | 0) - my) ** 2; if (d < bd) { bd = d; best = c; } }
      const x = (best % nx) * C + C / 2, y = ((best / nx) | 0) * C + C / 2, w = t === 1 ? 'Rock' : 'Sand or mud', h = (tw(w) + 8) / 2;
      if (free(x - h, y - 9, x + h, y + 9)) word(map.containerPointToLatLng([x, y]), `<span class="bta ${t === 1 ? 'rk' : 'soft'}">${w}</span>`);
    }
  }
}
map.on('zoomend', () => { if (S.btype) btSync(); });
map.on('moveend', () => { if (BOT && btOn()) btSoon(); });

function drawMpa() {
  mpaL.clearLayers(); if (!MPAS || !S.mpa) return;
  for (const a of MPAS.areas) mpaL.addLayer(L.polygon(a.rings, { renderer: mpaCv, interactive: false, color: a.noTake ? '#d61f45' : '#7b2ff7', weight: a.noTake ? 2.2 : 1.8,
    dashArray: a.noTake ? null : '6 5', fillColor: a.noTake ? '#d61f45' : '#7b2ff7', fillOpacity: a.noTake ? .17 : .07 }));
}
const inRing = (ring, la, lo) => { let c = false; for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) { const [ya, xa] = ring[i], [yb, xb] = ring[j];
  if ((ya > la) !== (yb > la) && lo < (xb - xa) * (la - ya) / (yb - ya) + xa) c = !c; } return c; };
const areasAt = ll => (MPAS ? MPAS.areas : []).filter(a => a.rings.reduce((c, r) => inRing(r, ll.lat, ll.lng) ? !c : c, false));   // even-odd over every ring, so holes stay open
function mpaAt(ll) {   // v0.18.4: where areas overlap (Anacapa, Judith Rock), the no-take reserve is the answer, not whichever comes first in the file
  const hits = areasAt(ll); return hits.find(a => a.noTake) || hits[0] || null;
}
function bottomAt(ll) {   // what's on the bottom here: the angler's own note, NOAA's nearest sample, kelp, eelgrass, then the state's map or the survey's texture
  const out = [];
  if (!S.hide) { const mine = marks.filter(m => btagList(m.bot).length).map(m => ({ m, d: nmBetween(ll, L.latLng(m.lat, m.lon)) })).filter(x => x.d < .06).sort((a, c) => a.d - c.d)[0];
    if (mine) out.push(`your note: ${btagTxt(mine.m).toLowerCase()}${mine.d > .012 ? ` (${Math.round(mine.d * 6076 / 10) * 10} ft away)` : ''}`); }
  if (!BOT) { loadBottom(); out.push('checking NOAA’s bottom samples…'); }
  else {
    let best = null;
    for (const p of BOT.pts) { if (Math.abs(p[0] - ll.lat) > .006 || Math.abs(p[1] - ll.lng) > .0072) continue; const d = nmBetween(ll, L.latLng(p[0], p[1])); if (d < .3 && (!best || d < best.d)) best = { d, p }; }
    if (best) out.push(`${btWord(best.p[2]).toLowerCase()} (${best.p[3] === 'u' ? 'USGS seafloor sample' : 'NOAA chart sample'}, ${best.d < .05 ? 'here' : best.d.toFixed(1) + ' nm away'})`);
    const g = BOT.grass.find(x => x.bb.contains(ll) && inPoly(x.rings, ll)); if (g) out.push(`eelgrass${g.n ? ` (${g.n}` : ''}${g.y ? `${g.n ? ', ' : ' ('}mapped as late as ${g.y}` : ''}${g.n || g.y ? ')' : ''}`);
    const kv = kelpAt(ll);
    if (kv === undefined) out.push('checking the satellite’s kelp…');
    else if (kv > 0) out.push(`kelp canopy now (satellite, ${kelpWhen()})`);
    else if (BOT.kelp.some(x => x.bb.contains(ll) && inPoly(x.rings, ll)) || BOT.kp.some(p => Math.abs(p[0] - ll.lat) < .0015 && Math.abs(p[1] - ll.lng) < .0018 && nmBetween(ll, L.latLng(p[0], p[1])) < .08))
      out.push(`kelp on NOAA’s chart (old surveys)${KELP ? `; none on the satellite ${kelpWhen()}` : ''}`);
    if (BOT.rock.some(x => x.bb.contains(ll) && inPoly(x.rings, ll))) out.push('charted rock ledge');
  }
  if (rockCov(ll.lat, ll.lng)) {   // the state's seafloor map covers this spot
    const r = rockAt(ll); out.push(r === undefined ? 'checking the state’s seafloor map…' : r ? 'rock or reef, on the state’s seafloor map' : 'sand or mud, on the state’s seafloor map');
    return out.join(' · ');
  }
  if (inHarbor(ll.lat, ll.lng)) return out.join(' · ');   // in a harbor the survey's texture is seawalls, docks and boats
  const z = Math.max(13, Math.min(16, Math.round(map.getZoom()))), p = map.project(ll, z), tx = Math.floor(p.x / 256), ty = Math.floor(p.y / 256), g = DL.peek(z, tx, ty);
  if (g) { const R = DL.roughness(g, z >= 16 ? 2 : 1), x = Math.floor(p.x - tx * 256), y = Math.floor(p.y - ty * 256); let a = 0, n = 0;
    for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) { const xx = x + dx, yy = y + dy; if (xx >= 0 && xx < 256 && yy >= 0 && yy < 256) { a = Math.max(a, R[yy * 256 + xx]); n++; } }
    const d = DL.sample(g, p.x - tx * 256, p.y - ty * 256);
    if (n && d != null && d > 0 && d <= 700 && a >= Math.max(.6, d * .0053)) out.push('rough texture: likely rock, reef or boulders'); }
  return out.join(' · ');
}
map.on('moveend', () => { if (S.struct && STRUCT) drawStruct(); if (pipesWanted()) drawPipeLayer(); if (S.mpa || S.hard || S.btype) legend(); });
$('#lStruct').onchange = e => { S.struct = e.target.checked; apply(); if (S.struct) loadStruct(); };
$('#lMpa').onchange = e => { S.mpa = e.target.checked; apply(); if (S.mpa) loadMpa(); };
// ---------- Screen: Auto, Day, Bright sun, Night (v0.10.0) ----------
// Auto keeps the phone's light or dark look by day and goes to Night after dark (civil dusk to first light where the map is),
// dimmed a little less than a chosen Night. The classes go on <html>; app.css does the rest.
const dimEl = L.DomUtil.create('div', '', map.getContainer()); dimEl.id = 'nightDim';
const redEl = document.createElement('div'); redEl.id = 'nightRed'; document.body.appendChild(redEl);
function screenNow() {
  if (S.screen === 'day' || S.screen === 'sun' || S.screen === 'night') return S.screen;
  const c = map.getCenter(); return sunPhase(c.lat, c.lng, Date.now()).phase === 'night' ? 'autonight' : 'auto';
}
// v0.34.0: the color style of Home, the pages and the bar (home.css, data-sd on <html>), from this same setting and rule, so the
// map and Home can never disagree: day and sun as chosen, Night (Night vision with Red at night) when the map is dark, else Auto by day.
const SD_OK = { day: 1, night: 1, sun: 1, nv: 1 };
function sdStyle(m = screenNow()) {
  if (m === 'day' || m === 'sun') return m;
  if (m === 'night' || m === 'autonight') return S.nightRed ? 'nv' : 'night';
  return CFG.stylesAutoDay === 'phone' && matchMedia('(prefers-color-scheme: dark)').matches ? 'night' : 'day';
}
// what boot.js needs for the next first paint: the style now, and in Auto the next few flips (first light, civil dusk at the map's
// center, the map's own test) with the style after each. boot.js keeps no rule of its own.
function sdPlan(now = Date.now(), asAuto = false) {   // (asAuto: what Auto would do, for the quick switch's Auto row)
  const fixed = S.screen === 'day' || S.screen === 'sun' || S.screen === 'night';
  if (fixed && !asAuto) return { s: [sdStyle()], t: [] };
  const c = map.getCenter(), p = laParts(new Date(now)), ev = [];
  const cur = sdStyle(sunPhase(c.lat, c.lng, now).phase === 'night' ? 'autonight' : 'auto');
  for (let k = -1; k <= 3; k++) { const st = sunTimes(new Date(Date.UTC(+p.year, +p.month - 1, +p.day + k, 20)), c.lat, c.lng); ev.push([+st.dawn, 'day'], [+st.dusk, 'night']); }
  const s = [cur], t = [];
  for (const [at, kind] of ev.filter(e => e[0] > now).sort((a, b) => a[0] - b[0]).slice(0, 6)) { t.push(at); s.push(sdStyle(kind === 'day' ? 'auto' : 'autonight')); }
  return { s, t };
}
// the browser's theme color, one place: the map's (night black, else the top bar's navy, as before) or, with Home or a page up, the style's page color
let sdCover = () => false;   // home.js says whether Home or a page covers the map
function screenTheme(cover = sdCover()) {
  const tc = document.querySelector('meta[name="theme-color"]'); if (!tc) return;
  const sd = document.documentElement.dataset.sd, m = screenNow();
  const top = sd && window.sfcSD && window.sfcSD.TOP && window.sfcSD.TOP[sd];   // v0.35.0: the printmaker look's top bar (boot.js); Night vision and no style: as before
  tc.content = cover ? (sd && window.sfcSD ? window.sfcSD.BAR[sd] : '#0A0B0C') : (top || (m === 'night' || m === 'autonight' ? '#000000' : '#0b2239'));
}
function sdApply() {
  const root = document.documentElement;
  if (!CFG.styles) { delete root.dataset.sd; store.set('sd', { off: 1 }); return; }
  const sd = sdStyle(); root.dataset.sd = SD_OK[sd] ? sd : 'night';
  const plan = JSON.stringify(sdPlan()); if (plan !== JSON.stringify(store.get('sd', null))) store.set('sd', JSON.parse(plan));
}
// the quick switch on Home (home.js): the same setting as Settings › Screen. Auto, Day and Bright sun leave Red at night alone.
function screenPick(v) {
  if (v === 'nv') { S.screen = 'night'; S.nightRed = true; } else if (v === 'night') { S.screen = 'night'; S.nightRed = false; } else if (v === 'auto' || v === 'day' || v === 'sun') S.screen = v; else return;
  save(); screenApply();
}
const screenChoice = () => (S.screen === 'day' || S.screen === 'sun' ? S.screen : S.screen === 'night' ? (S.nightRed ? 'nv' : 'night') : 'auto');
function screenApply() {
  const m = screenNow(), root = document.documentElement, night = m === 'night' || m === 'autonight';
  // v0.33.0 (Kyle: "Light by day, always"): Auto by day is the Day look for the map's panels too, whatever the phone is set to, by the
  // same constant as Home and the pages (CFG.stylesAutoDay; 'phone' brings back the phone's own look by day)
  const dayLook = m === 'day' || (m === 'auto' && CFG.stylesAutoDay !== 'phone');
  root.classList.toggle('day', dayLook); root.classList.toggle('sun', m === 'sun'); root.classList.toggle('night', night);
  root.classList.toggle('autonight', m === 'autonight'); root.classList.toggle('red', night && !!S.nightRed);
  try { sdApply(); } catch (e) { console.error(e); }
  screenTheme();
  $$('#screenMode button').forEach(b => { const on = b.dataset.screen === (S.screen || 'auto'); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); });
  $('#lRed').checked = !!S.nightRed;
  if (m === 'autonight' && !store.get('autoNightSeen', false)) { store.set('autoNightSeen', true); toast('Night screen: it’s dark out, so the app went dark. The map keeps its colors. ⚙️ Settings to change it.', 5200); }
  homeHook('screen');
}
$('#screenMode').onclick = e => { const b = e.target.closest('button[data-screen]'); if (!b) return; S.screen = b.dataset.screen; save(); screenApply();
  toast({ auto: CFG.stylesAutoDay === 'phone' ? 'Auto: the phone’s look by day, Night after dark.' : `Auto: Day until dark, then ${S.nightRed ? 'Night vision (Red at night is on)' : 'Night'}.`, day: 'Day: light panels, whatever the phone is set to.', sun: 'Bright sun: black text, firmer lines and stronger map colors for direct sun.', night: `Night: dark panels and a dimmed map${S.nightRed ? ', with red menus and panels' : ''}.` }[S.screen], 3600, 'under'); };
$('#lRed').onchange = e => { S.nightRed = e.target.checked; save(); screenApply(); if (S.nightRed && !document.documentElement.classList.contains('night')) toast('Red at night: menus and panels turn red when it’s on Night (or Auto after dark). The map keeps its real colors.', 3600, 'under'); };
screenApply(); setInterval(screenApply, 5 * 60e3); try { matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => screenApply()); } catch (e) { /* old Safari */ } document.addEventListener('visibilitychange', () => { if (!document.hidden) screenApply(); });
map.on('moveend', () => { if (S.screen === 'auto') { const was = document.documentElement.classList.contains('autonight'); if ((screenNow() === 'autonight') !== was) screenApply(); } });

$('#lCvd').onchange = e => { S.cvd = e.target.checked; apply();
  toast(S.cvd ? 'Color-blind safe colors: depth runs yellow to blue, water temperature dark blue to yellow, and wind light to dark. Lightness alone keeps the order.' : 'Classic colors back on.', 4200, 'under'); };
$('#lFit').onchange = e => { S.rfit = e.target.checked; apply();
  if (S.rfit && !reliefOn()) toast('Fit colors works with the Relief map.'); else if (S.rfit && map.getZoom() < 11) toast('Zoom in and the colors stretch to fit the depths on screen.'); };
$('#lBtype').onchange = e => { S.btype = e.target.checked; apply(); legend();
  if (S.btype && (S.mode === 'temps' || S.mode === 'wind' || S.mode === 'chart')) toast('Bottom type shows in the Bottom and Satellite views.'); else if (S.btype && map.getZoom() < BT_Z) toast('Zoom in close to see what’s on the bottom: sand, mud, gravel, rock, shells, kelp and eelgrass.', 4200); };
$('#dHard').onchange = e => { S.hard = e.target.checked; apply(); if (S.hard && S.mode === 'temps') toast('Rock and reef shading shows in Bottom and Chart views.'); else if (S.hard && map.getZoom() < 13) toast('Zoom in close to see rock and reef shading.'); };

// ---------- high spots: rock piles, pinnacles and humps found in NOAA's depth survey ----------
// The depth tiles covering the screen (plus a margin) are stitched into one grid and searched for tops that rise above the
// bottom around them (depth.js highSpots). The search scale follows the zoom: close in it finds rock piles a few feet high,
// zoomed out the bigger humps and bank tops. Everything is computed on the phone; nothing but map tiles is downloaded.
function pxMeters(z, lat) { return 40075016.686 * Math.cos(lat * Math.PI / 180) / 2 ** (z + 8); }
const highL = L.layerGroup();
let hsSig = '', hsJob = 0, hsT = null;
function scheduleHighSpots() { clearTimeout(hsT); hsT = setTimeout(findHighSpots, 300); }
async function findHighSpots() {
  if (!S.high || S.mode === 'temps' || S.mode === 'wind' || map.getZoom() < 11) { highL.clearLayers(); hsSig = ''; return; }
  let z = Math.max(11, Math.min(16, Math.round(map.getZoom()))), box;
  const view = map.getBounds().pad(.2);
  while (true) {   // the screen's tiles at the search zoom; step out a zoom on very big screens
    const a = map.project(view.getNorthWest(), z), c = map.project(view.getSouthEast(), z);
    box = [Math.floor(a.x / 256), Math.floor(a.y / 256), Math.floor(c.x / 256), Math.floor(c.y / 256)];
    if ((box[2] - box[0] + 1) * (box[3] - box[1] + 1) <= 36 || z === 11) break; z--;
  }
  const [tx0, ty0, tx1, ty1] = box, nx = tx1 - tx0 + 1, ny = ty1 - ty0 + 1; if (nx * ny > 48) return;
  const sig = [z, ...box].join(); if (sig === hsSig) return; hsSig = sig;
  const job = ++hsJob, tiles = [];
  for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) tiles.push([tx, ty]);
  const grids = await Promise.all(tiles.map(([tx, ty]) => DL.get(z, tx, ty).catch(() => null)));
  if (job !== hsJob || !S.high) return;   // the map moved on, or the layer was turned off
  const W = nx * 256, H = ny * 256, E = new Float32Array(W * H).fill(NaN), K = DL.FT / DL.SCALE, M = DL.M, P = DL.PAD;
  tiles.forEach(([tx, ty], i) => { const g = grids[i]; if (!g) return; const ox = (tx - tx0) * 256, oy = (ty - ty0) * 256;
    for (let j = 0; j < 256; j++) for (let x = 0; x < 256; x++) { const v = g[(j + P) * M + x + P]; if (v !== DL.NODATA && v < 0) E[(oy + j) * W + ox + x] = v * K; } });
  // smallest rise that counts, by zoom: zoomed out only big humps and bank tops, close in a few-foot rock pile
  const base = { 11: 40, 12: 20, 13: 10, 14: 6, 15: 4, 16: 3 }[z], ringM = pxMeters(z, map.getCenter().lat) * 20;
  const found = DL.highSpots(E, W, H, { ringPx: 20, minDepth: 8, maxDepth: 3000, minRise: d => Math.max(base, d * .03), max: 20 });
  highL.clearLayers();
  const near = ringM < 150 ? `${Math.round(ringM / 10) * 10} m` : ringM < 925 ? `${Math.round(ringM / 50) * 50} m` : `${(ringM / 1852).toFixed(1)} nm`;
  found.forEach((p, i) => {
    const ll = map.unproject(L.point(tx0 * 256 + p.x + .5, ty0 * 256 + p.y + .5), z), top = Math.round(p.depthFt), rise = Math.round(p.riseFt);
    const m = L.marker(ll, { pane: 'marks', zIndexOffset: -200, icon: L.divIcon({ className: '', html: '<div class="hs">▲</div>', iconSize: [20, 20], iconAnchor: [10, 13] }) });
    m.bindTooltip(`${top} ft ▲${rise}`, { className: 'lbl sm', direction: 'right', offset: [8, -2], permanent: z >= 14 && i < 8 });
    m.on('click', ev => { L.DomEvent.stopPropagation(ev); if (measuring) { addRoutePt(ll); return; }
      showReadout(ll, { n: 'High spot', found: true, s: `High spot ${top} ft`, dep: `tops out at ${top} ft`,
        note: `Rises about ${rise} ft above the bottom within ${near}. Found in NOAA’s depth survey, which can miss or soften small features: check it on your sounder.` }); });
    highL.addLayer(m); p.ll = ll;
  });
  window.dispatchEvent(new CustomEvent('sfc-highspots', { detail: { z, list: found.map(p => ({ lat: p.ll.lat, lon: p.ll.lng, top: p.depthFt, rise: p.riseFt })) } }));   // for the phone tests
}
map.on('moveend', scheduleHighSpots);
$('#lHigh').onchange = e => { S.high = e.target.checked; apply(); if (S.high) { if (S.mode === 'temps') toast('High spots show in Bottom and Chart views.'); else if (map.getZoom() < 11) toast('Zoom in to find high spots: rock piles, pinnacles and humps.', 4000); } };
$('#lSteep').onchange = e => { S.steep = e.target.checked; apply(); if (S.steep) { if (S.mode === 'temps') toast('Steep edges show in Bottom and Chart views.'); else if (map.getZoom() < 13) toast('Zoom in close to see steep edges and drop-offs.'); } };

// ---------- CDFW commercial fishing blocks (data/blocks.json): the numbers for logbooks and fish tickets ----------
let BLOCKS = null, blocksP = null;
const blockL = L.layerGroup(), blockCv = L.canvas({ pane: 'lines', padding: .3 });
function loadBlocks() {
  if (!blocksP) blocksP = fetch('data/blocks.json').then(r => r.json()).then(d => { for (const b of d.blocks) b.bb = L.latLngBounds(b.rings.flat()); BLOCKS = d; return d; })
    .catch(() => { blocksP = null; BLOCKS = BLOCKS || { blocks: [] }; return BLOCKS; });
  return blocksP;
}
function blockAt(ll) {
  if (!BLOCKS) return null;
  for (const b of BLOCKS.blocks) { if (!b.bb.contains(ll)) continue; let c = false; for (const r of b.rings) if (inRing(r, ll.lat, ll.lng)) c = !c; if (c) return b; }
  return null;
}
function drawBlocks() {
  blockL.clearLayers(); if (!BLOCKS || !S.blocks) return;
  const z = map.getZoom(), vb = map.getBounds().pad(.2);
  for (const b of BLOCKS.blocks) {
    if (!vb.intersects(b.bb)) continue;
    blockL.addLayer(L.polygon(b.rings, { renderer: blockCv, interactive: false, color: '#1e293b', weight: 1.1, opacity: .75, dashArray: '5 4', fill: false }));
    if (z >= 9) blockL.addLayer(L.marker(b.bb.getCenter(), { pane: 'marks', interactive: false, keyboard: false, icon: L.divIcon({ className: '', html: `<span class="blk">${b.id}</span>`, iconSize: [40, 18], iconAnchor: [20, 9] }) }));
  }
}
map.on('moveend', () => { if (S.blocks && BLOCKS) drawBlocks(); });
$('#lBlocks').onchange = e => { S.blocks = e.target.checked; apply(); if (S.blocks) loadBlocks().then(drawBlocks); };

// ---------- go-to navigation: bearing, distance and ETA to any spot, from the phone's GPS ----------
let navTo = store.get('navTo', null), navWatch = null, navFix = null, navLine = null, navTarget = null, navMe = null, navHead = null, navArrived = false, navFitted = false, navDenied = false;
function navWatchOn() {   // (a watch the phone refused is over: turning location on means starting a new one, which navRetry does)
  if (navWatch == null && 'geolocation' in navigator)
    navWatch = navigator.geolocation.watchPosition(onNavFix, e => { navDenied = e.code === 1; navHud(navDenied ? '' : 'Waiting for GPS…'); }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 30000 });
}
function navRetry() { if (!navTo) return; if (navWatch != null) { navigator.geolocation.clearWatch(navWatch); navWatch = null; } navDenied = false; navWatchOn(); navHud(); }
function startNav(ll, name) {
  ll = L.latLng(ll); navTo = { lat: +ll.lat.toFixed(6), lon: +ll.lng.toFixed(6), name: (name || '').trim() || gpsC(ll) }; store.set('navTo', navTo); navArrived = false;
  $('#readout').hidden = true; if (tapMarker) { map.removeLayer(tapMarker); tapMarker = null; } sheet(false);
  $('#navbar').hidden = false; document.body.classList.add('navigating');
  if (navTarget) map.removeLayer(navTarget);
  navTarget = L.circleMarker([navTo.lat, navTo.lon], { pane: 'marks', radius: 12, color: '#ff00c8', weight: 3.5, fillColor: '#fff', fillOpacity: .55, interactive: false }).addTo(map);
  navDenied = false; navWatchOn();
  wakeOn();
  const T = L.latLng(navTo.lat, navTo.lon);
  navFitted = false;
  if (lastFix && Date.now() - lastFix.t < 120000) { navFix = navFix || { ll: lastFix.ll, t: lastFix.t, sog: null, cog: null, acc: 50 }; navTo.from = [+lastFix.ll.lat.toFixed(6), +lastFix.ll.lng.toFixed(6)]; store.set('navTo', navTo); }
  else map.setView(T, Math.max(map.getZoom(), 11));
  navHud();
}
function stopNav() {
  navTo = null; navFix = null; navDenied = false; store.set('navTo', null);
  if (navWatch != null) { navigator.geolocation.clearWatch(navWatch); navWatch = null; }
  for (const l of [navLine, navTarget, navMe, navHead]) if (l) map.removeLayer(l); navLine = navTarget = navMe = navHead = null; boatDone('nav');
  $('#navbar').hidden = true; document.body.classList.remove('navigating', 'navdash'); wakeOff();
}
function onNavFix(p) {
  const ll = L.latLng(p.coords.latitude, p.coords.longitude), now = Date.now();
  let sog = p.coords.speed != null && p.coords.speed >= 0 ? p.coords.speed * 1.94384 : null, cog = p.coords.heading != null && !Number.isNaN(p.coords.heading) ? p.coords.heading : null;
  if (navFix && (sog == null || cog == null)) { const dts = (now - navFix.t) / 1000, d = map.distance(navFix.ll, ll);   // work it out from the last fix
    if (dts > 1 && d > 4) { if (sog == null) sog = d / dts * 1.94384; if (cog == null) cog = bearing(navFix.ll, ll); } }
  if (sog != null && sog > 60) { sog = navFix ? navFix.sog : null; cog = navFix ? navFix.cog : null; }   // a GPS jump, not a boat
  if (navFix && navFix.sog != null && sog != null) sog = .6 * navFix.sog + .4 * sog;                      // steady the numbers
  if (navFix && navFix.cog != null && cog != null) { const r = Math.PI / 180, x = .6 * Math.cos(navFix.cog * r) + .4 * Math.cos(cog * r), y = .6 * Math.sin(navFix.cog * r) + .4 * Math.sin(cog * r); cog = (Math.atan2(y, x) / r + 360) % 360; }
  navFix = { ll, t: now, sog, cog, acc: p.coords.accuracy }; navDenied = false;
  if (p.coords.accuracy < 100) lastFix = { ll, t: now };
  if (navTo && !navTo.from && p.coords.accuracy < 100) { navTo.from = [+ll.lat.toFixed(6), +ll.lng.toFixed(6)]; store.set('navTo', navTo); }   // the start of the line
  navHud();
}
function navHud(msg) {
  if (!navTo) return; const T = L.latLng(navTo.lat, navTo.lon);
  $('#navName').textContent = navTo.name; navDash(msg);
  if (!navFix || navDenied) { $('#navNums').innerHTML = '<span class="nb"><b>—</b><small>BEARING</small></span><span class="nb"><b>—</b><small>NM</small></span><span class="nb"><b>—</b><small>ETA</small></span>';
    if (navDenied) $('#navSub').innerHTML = `<i class="ic ic-mark" aria-hidden="true"></i> Location is off. ${locBtn('nav')}`; else $('#navSub').textContent = msg || 'Waiting for GPS…'; return; }
  const from = navFix.ll, nm = nmBetween(from, T), brg = bearing(from, T), moving = navFix.sog != null && navFix.sog > 2, spd = moving ? navFix.sog : S.speed;
  const rel = moving && navFix.cog != null ? ((brg - navFix.cog + 540) % 360) - 180 : null;
  $('#navNums').innerHTML = `<span class="nb"><b>${brg3(brg)}°</b><small>BEARING °T</small></span><span class="nb"><b>${nm < 10 ? nm.toFixed(2) : nm.toFixed(1)}</b><small>NM</small></span><span class="nb"><b>${nm < .1 ? 'Here' : nm / spd >= 48 ? `${(nm / spd / 24).toFixed(1)} days` : nm / spd >= 10 ? `${Math.round(nm / spd)} h` : fmtHM(nm / spd)}</b><small>${moving ? 'ETA' : `ETA AT ${S.speed} KN`}</small></span>`;
  $('#navSub').innerHTML = msg ? esc(msg) : rel == null ? `${navFix.sog != null ? `${navFix.sog.toFixed(1)} kn` : 'Stopped'} · GPS ±${Math.round(navFix.acc)} m`
    : `${Math.abs(rel) < 5 ? `${icon('ok')} On course` : `Steer <b>${Math.abs(Math.round(rel))}° ${rel > 0 ? 'right →' : '← left'}</b>`} · course ${brg3(navFix.cog)}° · ${navFix.sog.toFixed(1)} kn`;
  if (navLine) navLine.setLatLngs([from, T]); else navLine = L.polyline([from, T], { pane: 'trk', color: '#ff00c8', weight: 4, dashArray: '9 7', interactive: false }).addTo(map);
  boatFix('nav', from, navFix.acc, navFix.sog, navFix.cog, false);
  if (moving && navFix.cog != null) { const r = Math.PI / 180, k = .25 / 60, ahead = L.latLng(from.lat + k * Math.cos(navFix.cog * r), from.lng + k * Math.sin(navFix.cog * r) / Math.cos(from.lat * r));   // where you're heading, 0.25 nm
    if (navHead) navHead.setLatLngs([from, ahead]); else navHead = L.polyline([from, ahead], { pane: 'trk', color: '#e8112d', weight: 4, interactive: false }).addTo(map); }
  if (!navFitted) { navFitted = true; map.fitBounds(L.latLngBounds([from, T]), { paddingTopLeft: [40, Math.max(190, $('#navbar').offsetHeight + 70)], paddingBottomRight: [70, 100], maxZoom: 13 }); }
  if (nm < .1 && !navArrived) { navArrived = true; toast(`🎯 You’re at ${navTo.name}.`, 6000); try { if (navigator.vibrate) navigator.vibrate([200, 100, 200]); } catch (e) { /* no vibration */ } }
}
$('#navEnd').onclick = stopNav;
// the dashboard: big tiles for the helm (open or hidden with one tap, remembered); the thin bar is what's left when it's hidden
let navDep = null;   // { ll, ft, busy, t } the chart's depth under the boat
function navDepthFt(ll) {
  const d = depthAt(ll); if (d !== undefined) { navDep = { ll, ft: d, t: Date.now() }; return d; }
  if (!navDep || (!navDep.busy && (map.distance(navDep.ll, ll) > 150 || Date.now() - navDep.t > 20000))) {
    navDep = { ...(navDep || { ll, ft: null }), busy: true, t: Date.now() };
    fetchDepth(ll, true).then(ft => { navDep = { ll, ft: ft == null ? null : ft, t: Date.now() }; if (navTo) navDash(); }).catch(() => { navDep = { ll, ft: null, t: Date.now() }; });
  }
  return navDep && navDep.ft != null && map.distance(navDep.ll, ll) < 400 ? navDep.ft : null;
}
const hmTile = h => { const m = Math.round(h * 60); return m < 60 ? [String(m), 'min'] : [`${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`, 'hr:min']; };
const ND_TILES = ['HEADING', 'TO SPOT', 'SPEED', 'DISTANCE', 'TIME TO GO', 'ARRIVE', 'CLOSING', 'OFF LINE', 'DEPTH'];
function navDashBuild(box) {   // built once; every GPS fix then only changes the words, so the arrow turns smoothly and the phone does little work
  box.innerHTML = `<div class="nd-msg" hidden></div><div class="nd-steer idle"><svg class="nd-arrow" viewBox="0 0 40 40" aria-hidden="true"><path d="M20 2 L33 33 L20 25 L7 33 Z"/></svg><span class="nd-t"><span class="nd-big"></span><small></small></span>${locBtn('nav')}</div>
    <div class="nd-grid">${ND_TILES.map((k, i) => `<div class="nd${i === 1 ? ' go' : ''}"><small>${k}</small><b></b><i></i></div>`).join('')}</div><div class="nd-more"></div>`;
  box._el = { msg: box.querySelector('.nd-msg'), steer: box.querySelector('.nd-steer'), arrow: box.querySelector('.nd-arrow'), big: box.querySelector('.nd-big'), sub: box.querySelector('.nd-t small'),
    tiles: [...box.querySelectorAll('.nd')].map(d => ({ d, b: d.querySelector('b'), i: d.querySelector('i') })), more: box.querySelector('.nd-more'), rot: 0 };
}
function navDash(msg) {
  const on = S.navDash !== false, box = $('#navDash'), btn = $('#navDashBtn');
  box.hidden = !on; $('#navNums').hidden = on; $('#navSub').hidden = on; document.body.classList.toggle('navdash', on); btn.textContent = on ? 'Hide ▴' : 'Dash ▾'; btn.setAttribute('aria-expanded', String(on));
  if (!on || !navTo) return;
  if (!box._el) navDashBuild(box);
  const E = box._el, set = (el, v) => { if (el.textContent !== v) el.textContent = v; }, tiles = v => v.forEach(([b, i, bad], k) => { set(E.tiles[k].b, b); set(E.tiles[k].i, i || ' '); if (k === 6) E.tiles[k].d.classList.toggle('bad', !!bad); });
  E.msg.hidden = !msg; if (msg) set(E.msg, msg);
  if (!navFix || navDenied) { E.steer.className = navDenied ? 'nd-steer idle denied' : 'nd-steer idle'; set(E.big, navDenied ? 'Location is off' : msg || 'Waiting for GPS…'); set(E.sub, navDenied ? 'The app can’t see the boat.' : '');
    E.msg.hidden = true; tiles(ND_TILES.map(() => ['—', ''])); set(E.more, ''); return; }
  const T = L.latLng(navTo.lat, navTo.lon), from = navFix.ll, nm = nmBetween(from, T), brg = bearing(from, T), r = Math.PI / 180;
  const moving = navFix.sog != null && navFix.sog > 2, spd = moving ? navFix.sog : S.speed, hrs = nm / spd;
  const rel = moving && navFix.cog != null ? ((brg - navFix.cog + 540) % 360) - 180 : null;
  const vmg = rel == null ? null : navFix.sog * Math.cos(rel * r);   // how fast the distance is really closing
  let xte = null;   // off the straight line from where navigation started: + right of it, - left (nm)
  if (navTo.from) { const A = L.latLng(navTo.from[0], navTo.from[1]), R = 3440.065, d13 = nmBetween(A, from) / R;
    if (d13 * R > .02 && nmBetween(A, T) > .05) xte = Math.asin(Math.sin(d13) * Math.sin((bearing(A, from) - bearing(A, T)) * r)) * R; }
  const dep = navDepthFt(from), tt = todayTemp(), wt = tt ? tt(from.lat, from.lng) : null, cd = C ? curDesc(curAt(from.lat, from.lng, 'now')) : null;
  E.steer.className = `nd-steer ${nm < .1 || rel == null ? 'idle' : Math.abs(rel) < 5 ? 'ok' : Math.abs(rel) < 30 ? 'near' : 'off'}`;
  if (rel != null) { E.rot += ((rel - E.rot + 540) % 360) - 180; E.arrow.style.transform = `rotate(${Math.round(E.rot)}deg)`; }   // the short way round, never a spin through 360
  set(E.big, nm < .1 ? 'You’re there' : rel == null ? `Steer ${brg3(brg)}°` : Math.abs(rel) < 5 ? 'On course' : `${Math.abs(Math.round(rel))}° ${rel > 0 ? 'right' : 'left'}`);
  set(E.sub, nm < .1 || rel != null ? '' : moving ? 'waiting for your course' : 'get moving to see left or right');
  const [tv, tu] = nm < .1 ? ['Here', ''] : hmTile(hrs), eta = nm < .1 ? null : fmtClock.format(new Date(Date.now() + hrs * 3600e3));
  tiles([[moving && navFix.cog != null ? `${brg3(navFix.cog)}°` : '—', moving ? 'your course' : 'not moving'],
    [`${brg3(brg)}°`, 'steer for this'],
    [navFix.sog != null ? navFix.sog.toFixed(1) : '—', 'kn'],
    [nm < 10 ? nm.toFixed(2) : nm.toFixed(1), 'nm'],
    [tv, moving || !tu ? tu : `${tu} at ${S.speed} kn`],
    [eta ? eta.replace(/\s?[AP]M$/, '') : 'Now', eta ? eta.slice(-2) : ''],
    [vmg == null ? '—' : vmg.toFixed(1), vmg == null ? 'speed to spot' : vmg < 0 ? 'kn · going away' : 'kn toward it', vmg != null && vmg < 0],
    [xte == null ? '—' : Math.abs(xte).toFixed(2), xte == null ? 'from your start' : Math.abs(xte) < .01 ? 'nm · on it' : `nm ${xte > 0 ? 'right' : 'left'}`],
    [dep == null ? '…' : dep > 0 ? String(Math.round(dep)) : 'Land', dep != null && dep > 0 ? `ft · ${(dep / 6).toFixed(dep < 60 ? 1 : 0)} fm` : 'under you']]);
  set(E.more, [wt != null ? `Water ${wt.toFixed(1)}°F` : '', cd ? `Current ${curShort(cd)}` : '', `GPS ±${Math.round(navFix.acc)} m`].filter(Boolean).join(' · '));
}
$('#navDashBtn').onclick = () => { S.navDash = S.navDash === false; save(); navHud(); };

// ---------- temperature history: the last six days (data/history.json, loaded the first time you use the slider) ----------
let HIST = null, histP = null, dayIdx = null, NOWD = null, playT = null;
function loadHist() {
  if (!histP) histP = fetch('data/history.json', { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); })
    .then(h => { HIST = h; return h; }).catch(() => { histP = null; return null; });
  return histP;
}
const todayTemp = () => NOWD ? NOWD.temp : temp;   // the catch log and spot list always use today's best guess
async function setDay(k) {   // k = index into HIST.days, or null for today's best guess
  if (!D) return;
  if (!NOWD) NOWD = { temp, brk: D.brk, iso: D.iso };
  if (k != null) { const h = HIST || await loadHist(); if (!h || !h.days[k]) { toast('The 6-day history isn’t available right now.'); k = null; } }
  dayIdx = k;
  if (k == null) { temp = NOWD.temp; D.brk = NOWD.brk; D.iso = NOWD.iso; }
  else { const d = HIST.days[k]; temp = sampler(unpack(d.t16 || d.t), 100); D.brk = d.brk || []; D.iso = []; }
  buildLines(); computeRange(); water.redraw(); legend(); dayUI();
}
// the Temps bar: temperature or water color, and for temperature, today's best guess or what the satellite saw on a day
// (the newest first), with a line saying where the map comes from
function dayUI() {
  const bar = $('#dayBar'), show = !!D && S.mode === 'temps' && S.ov !== 'none' && !navTo && $('#readout').hidden;
  bar.hidden = !show; if (!show) { if (playT) { clearInterval(playT); playT = null; } return; }
  const chl = S.ov === 'chl', sat = !chl && dayIdx != null && HIST;
  $$('#ovPick button').forEach(b => b.classList.toggle('on', b.dataset.ov === S.ov));
  $$('#srcPick button').forEach(b => b.classList.toggle('on', b.dataset.src === (sat ? 'sat' : 'best')));
  $('#tbSrc').hidden = chl; $('#tbDays').hidden = !sat; $('#tbOpts').hidden = chl;
  const st = D.stats || {}, h = D.headline || {};
  if (chl) {
    const days = (D.chl && D.chl.days) || [], c = colorLook();   // its days first and whole, then their age: a 320 px phone shows only the start of this line
    $('#tbNote').textContent = `${c ? `${days.length > 1 ? `${days[0]}–` : ''}${chlDay(days.length - 1)}${c.old ? `, ${daysOld(c.days)}` : ''}. ` : ''}Each spot’s newest clear look: ${D.chl && D.chl.pm ? `Sentinel-3 (morning) + ${D.chl.pmBy || 'NOAA-20/21'} (afternoon)` : 'Copernicus Sentinel-3'} satellites. Greener = more plankton (bait often follows).`;
  } else if (sat) {
    const n = HIST.days.length, d = HIST.days[dayIdx], sl = $('#daySlider'); sl.max = n - 1; sl.value = dayIdx;
    $('#dayLabel').textContent = `${lab(d.day)}${d.clear != null ? ` · ${d.clear}% clear` : ''}`;
    setIc($('#dayPlay'), playT ? '⏸' : '▶'); $('#dayPlay').setAttribute('aria-label', playT ? 'Pause' : 'Play the last six days');
    $('#tbNote').textContent = `NOAA and NASA satellites on ${lab(d.day)}${dayIdx === n - 1 ? ' (newest)' : ''}${d.clear != null ? `: ${d.clear}% clear, clouds filled with that day's blend` : ''}.${bajaView() ? ' Baja has today’s map only: tap Best guess.' : ''}`;
  } else {
    const u = upNow(), upS = !!u && u.level === 'strong';   // a strong upwelling outlook leads the line (tap: Today explains it)
    setIc($('#tbNote'), `${upS ? `🌬️ Upwelling ${upDays(u)}: coast may cool ~1.5°F. ` : ''}${tempsBlend() ? `NASA’s gap-free blend${st.blendDay ? ` (${tempsLook().words})` : ''}, no sharp map or breaks this build,` : `Temperatures from ${tempsLook().words}: satellites`} tuned to ${st.nbuoy || 'the'} buoys through ${(h.buoyEnd || '').replace(/ PST| PDT/, '') || 'the latest reading'}${st.loo != null ? `; near shore, at the buoys, it’s usually within ${(+st.loo).toFixed(1)}°F, less sure offshore` : ''}.`);
    tbBaja = bajaView();   // (the map's moveend asks again, so the line follows the map across the border)
    if (tbBaja) $('#tbNote').textContent = `Baja: ${bajaSrc()} for ${lab(BT.day)}, a day behind, with no buoys down here to check it${BT.tie ? '; near the border it’s eased to meet the chart' : ''}.`;
    $('#tbNote').classList.toggle('upw', upS && !bajaView());
  }
  const hd = headsList(), warn = chl ? !!(colorLook() && colorLook().late) : hd.length > 0;   // something is older than it should be: say that first, in full
  if (chl || sat || warn) $('#tbNote').classList.remove('upw');
  $('#tbNote').classList.toggle('warn', warn);
  if (warn && chl) setIc($('#tbNote'), `⚠️ ${$('#tbNote').textContent}`);
  else if (warn) setIc($('#tbNote'), `⚠️ ${tempsLook().late ? `Temps ${tempsLook().words}. ${tempsLook().why}`.trim() : hd[0]}${hd.length > 1 ? ` (${hd.length - 1} more in Plan)` : ''}`);
  foldUI();
}
$('#ovPick').onclick = e => { const b = e.target.closest('button[data-ov]'); if (b) setOv(b.dataset.ov); };
$('#srcPick').onclick = async e => {
  const b = e.target.closest('button[data-src]'); if (!b) return; if (playT) { clearInterval(playT); playT = null; }
  if (b.dataset.src === 'best') { setDay(null); return; }
  const h = HIST || await loadHist(); if (!h || !h.days.length) { toast(tempsBlend() ? 'No sharp satellite days in this build: NOAA’s sharp map hasn’t downloaded.' : 'The satellite days aren’t available right now.'); return; }
  setDay(h.days.length - 1);
};
$('#daySlider').addEventListener('input', e => { if (playT) { clearInterval(playT); playT = null; } setDay(+e.target.value); });
$('#dayPlay').onclick = async () => {
  if (playT) { clearInterval(playT); playT = null; dayUI(); return; }
  const h = HIST || await loadHist(); if (!h) { toast('The 6-day history isn’t available right now.'); return; }
  let k = dayIdx == null || dayIdx >= h.days.length - 1 ? 0 : dayIdx + 1; await setDay(k);
  playT = setInterval(() => { k++; if (k >= h.days.length) { clearInterval(playT); playT = null; dayUI(); return; } setDay(k); }, 1400);   // stops on the newest satellite day
  dayUI();
};
new MutationObserver(() => dayUI()).observe($('#readout'), { attributes: true, attributeFilter: ['hidden'] });

// ---------- spots: one-tap save, paste or import, share by link ----------
const inBox = (la, lo) => la >= 21.5 && la <= 35.5 && lo >= -123.5 && lo <= -108.5;   // southern California and Baja, to Cabo and the East Cape
let spotLL = null, spotType = 'pin', pendingShare = null;
async function saveSpotHere() {
  let ll, how;
  if (S.cross) { ll = map.getCenter(); how = 'at the crosshair'; }
  else if (lastFix && Date.now() - lastFix.t < 30000) { ll = lastFix.ll; how = 'your GPS position'; }
  else {
    toast('Getting your position…', 0);
    const p = await soon(gpsFix().catch(() => null), 12000); $('#toast').hidden = true;
    if (p) { ll = L.latLng(p.coords.latitude, p.coords.longitude); lastFix = { ll, t: Date.now() }; how = 'your GPS position'; }
    else {   // Kyle, Dec 22: without GPS a spot is placed first; the middle of the map is never saved as a place by itself
      if (placing || form || !$('#spotForm').hidden) return;   // (something else was opened while it looked)
      placeOnMap({ from: null, say: 'No GPS. Put the pin on your spot', snaps: false, done: at => openSpotForm(at, 'the pin you placed') }); return;
    }
  }
  openSpotForm(ll, how);
}
function openSpotForm(ll, how, name = '', type = 'pin') {
  spotLL = L.latLng(ll); spotType = TYPES[type] ? type : 'pin';
  $$('#sfBot button').forEach(b => { b.classList.remove('on'); b.setAttribute('aria-pressed', 'false'); });
  $('#sfPos').textContent = `${gps(spotLL)} · ${how}`;
  $('#sfName').value = name || '';
  $$('#sfType button').forEach(b => b.classList.toggle('on', b.dataset.t === spotType));
  $('#spotForm').hidden = false;
}
$('#sfType').innerHTML = Object.entries(TYPES).map(([k, v]) => `<button type="button" data-t="${k}">${emo(v[0])}<small>${esc(v[1].split(' ')[0])}</small></button>`).join('');
$('#sfType').onclick = e => { const b = e.target.closest('button[data-t]'); if (!b) return; spotType = b.dataset.t; $$('#sfType button').forEach(x => x.classList.toggle('on', x === b)); };
$('#sfBot').innerHTML = Object.entries(BTAGS).map(([k, v]) => `<button type="button" data-b="${k}" aria-pressed="false">${v}</button>`).join('');
$('#sfBot').onclick = e => { const b = e.target.closest('button[data-b]'); if (!b) return; b.classList.toggle('on'); b.setAttribute('aria-pressed', b.classList.contains('on'));
  if (spotType === 'pin' && $$('#sfBot button.on').length) { spotType = 'bottom'; $$('#sfType button').forEach(x => x.classList.toggle('on', x.dataset.t === 'bottom')); } };   // a plain pin with a bottom picked becomes a bottom note
$('#sfSave').onclick = () => { if (!spotLL) return; addMark(spotLL, $('#sfName').value.trim().slice(0, 80), spotType, $$('#sfBot button.on').map(b => b.dataset.b)); $('#spotForm').hidden = true; spotLL = null; if (BOT && btOn()) btSoon(); };
$('#sfClose').onclick = () => { $('#spotForm').hidden = true; spotLL = null; };
$('#btnSpot').onclick = saveSpotHere;
$('#mineSave').onclick = () => { sheet(false); saveSpotHere(); };

// paste parser: one spot per line, any common format; words around the numbers become the name
const LATR = v => v >= 21 && v < 36, LONR = v => v >= 108 && v < 124, MIN = v => v >= 0 && v < 60;
function parseLine(line, asIs = false) {
  // v0.18.4: decimal commas ("32,45 -117,20"). Read as written, that line was taken for degrees and minutes and landed 18 nm away. A line with no
  // decimal point and a comma between digits is tried with the commas as decimal points first; if that gives no position it's read as written.
  if (!asIs && !/\d\.\d/.test(line) && /\d,\d/.test(line)) { const hit = parseLine(line.replace(/(\d),(?=\d)/g, '$1.'), true); if (hit) return hit; }
  const nums = [...line.matchAll(/[-+]?\d+(?:\.\d+)?/g)].map(m => ({ v: Math.abs(parseFloat(m[0])), dec: m[0].includes('.'), i: m.index, j: m.index + m[0].length }));
  const isInt = n => !n.dec;
  for (let k = 0; k < nums.length; k++) {
    const a = nums.slice(k, k + 6); let lat = null, lon = null, used = 0;
    if (a.length >= 6 && isInt(a[0]) && LATR(a[0].v) && isInt(a[1]) && MIN(a[1].v) && MIN(a[2].v) && isInt(a[3]) && LONR(a[3].v) && isInt(a[4]) && MIN(a[4].v) && MIN(a[5].v)) {
      lat = a[0].v + a[1].v / 60 + a[2].v / 3600; lon = a[3].v + a[4].v / 60 + a[5].v / 3600; used = 6;               // degrees minutes seconds
    } else if (a.length >= 4 && isInt(a[0]) && LATR(a[0].v) && MIN(a[1].v) && isInt(a[2]) && LONR(a[2].v) && MIN(a[3].v)) {
      lat = a[0].v + a[1].v / 60; lon = a[2].v + a[3].v / 60; used = 4;                                                 // degrees and decimal minutes
    } else if (a.length >= 2 && a[0].dec && a[1].dec && LATR(a[0].v) && LONR(a[1].v)) { lat = a[0].v; lon = a[1].v; used = 2;   // decimal degrees
    } else if (a.length >= 2 && a[0].dec && a[1].dec && LONR(a[0].v) && LATR(a[1].v)) { lat = a[1].v; lon = a[0].v; used = 2;   // longitude first
    }
    if (lat == null) continue;
    const i0 = a[0].i, j0 = a[used - 1].j;   // (before the numbers only N and W count as hemisphere letters: on this coast a lone S or E there is the end of a name, like "Kelp edge S")
    const pre = line.slice(0, i0).replace(/(^|[^A-Za-z])[NW][\s°º˚′’'″”"]*$/i, '$1'), post = line.slice(j0).replace(/^[\s°º˚′’'″”"]*[NSEW](?![A-Za-z])/i, '');   // hemisphere letters
    const name = (pre + ' ' + post).replace(/[°º˚′’'″”"]/g, ' ').replace(/^[\s,;:|\-–—]+|[\s,;:|\-–—]+$/g, '').replace(/\s{2,}/g, ' ').slice(0, 60);
    return { name, lat: +lat.toFixed(6), lon: -+lon.toFixed(6) };   // this coast is north and west
  }
  return null;
}
// Lists copied from another app, and text read from a screenshot, often put the name on the line above the numbers and the
// latitude and longitude on separate lines. parseBlock handles those, tidies what a text reader commonly gets wrong inside a
// number (a letter O for a zero, a comma for the decimal point, odd degree and minute marks), and passes along how sure the
// reader was (c, 0-100) so doubtful ones can be flagged.
const ocrFix = t => String(t).replace(/[º˚*]/g, '°').replace(/[’‘`´′]/g, '\'').replace(/[”“″]/g, '"')
  .replace(/(\d)[oO](?=[\d.°'])/g, '$10').replace(/(\d)[lI|](?=[\d.°'])/g, '$11')
  .replace(/(\d{1,3})\s*°\s*(\d{1,2}),(\d{2,4})(?!\d)/g, '$1°$2.$3')            // 32°45,123 → 32°45.123
  .replace(/\b(\d{2,3})\s*°?\s*(\d{2})\s*[.,]\s+(\d{2,4})(?!\d)/g, '$1 $2.$3');  // 45. 123 → 45.123
const NOT_NAME = /^(markers?|waypoints?|way ?points|routes?|tracks?|archive|favou?rites|edit|done|search|cancel|back|sort|select( all)?|share|export|import|name|position|coordinates?|latitude|longitude|lat|lon|long|depth|distance|bearing|icon|symbol|notes?|details|today|yesterday|menu|map|chart|delete|ok|close)$/i;
const nameLike = t => { const x = t.replace(/[^\p{L}\p{N} '&#./()-]/gu, ' ').replace(/\s{2,}/g, ' ').trim(); return x.length >= 2 && x.length <= 60 && (x.match(/\p{L}/gu) || []).length >= 2 && !NOT_NAME.test(x) && !/^\d[\d\s:%.]*$/.test(x) ? x : ''; };
function parseBlock(lines) {   // lines: [{ t, c }] → { spots: [{ name, lat, lon, c, raw }], bad }
  const spots = [], bad = []; let pend = '';
  for (let i = 0; i < lines.length; i++) {
    const L = ocrFix(lines[i].t).trim(); if (!L) { pend = ''; continue; }
    let r = parseLine(L), c = lines[i].c, raw = L;
    if (!r && i + 1 < lines.length) {   // latitude on this line, longitude on the next
      const N = ocrFix(lines[i + 1].t).trim(), two = N && !parseLine(N) ? parseLine(`${L} ${N}`) : null;
      if (two) { r = two; raw = `${L} ${N}`; c = c == null || lines[i + 1].c == null ? c ?? lines[i + 1].c : Math.min(c, lines[i + 1].c); i++; }
    }
    if (r && inBox(r.lat, r.lon)) {
      let name = nameLike(r.name); if (!name && pend) { name = pend; raw = `${pend}, ${raw}`; }   // (the comma keeps a name ending in N or W from being read as a hemisphere)
      spots.push({ name: name.slice(0, 60), lat: r.lat, lon: r.lon, c: c ?? null, raw }); pend = '';
    } else { const nm = r ? '' : nameLike(L); if (nm) pend = nm; else { pend = ''; if (/\d{2}/.test(L)) bad.push(L); } }
  }
  // an icon beside every name reads as the same stray letters ("PY Box Canyon", "PY Kelp edge"): drop them
  const firsts = spots.map(x => (x.name.match(/^(\S{1,3})\s+\S/) || [])[1]);
  if (spots.length >= 3 && firsts[0] && firsts.every(f => f === firsts[0])) for (const x of spots) { x.raw = x.raw.replace(new RegExp(`^${firsts[0].replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s+`), ''); x.name = x.name.slice(firsts[0].length).trim(); }
  return { spots, bad };
}
const parseSpots = text => parseBlock(String(text).split(/\r?\n|;/).map(t => ({ t, c: null })));
// files other apps make: Google Maps saved places and anything else in GeoJSON; a spreadsheet saved as CSV with named columns; KMZ
function parseGeo(text) {
  let j; try { j = JSON.parse(text); } catch (e) { return null; }
  const feats = j && j.type === 'FeatureCollection' && Array.isArray(j.features) ? j.features : j && j.type === 'Feature' ? [j] : null; if (!feats) return null;
  const out = [], str = v => typeof v === 'string' ? v.trim() : '';
  for (const f of feats.slice(0, 5000)) {
    const g = f && f.geometry, p = (f && f.properties) || {}, loc = p.Location || p.location || {}, gc = loc['Geo Coordinates'] || {}; let lo = NaN, la = NaN;
    if (g && g.type === 'Point' && Array.isArray(g.coordinates)) { lo = +g.coordinates[0]; la = +g.coordinates[1]; }
    if (!(Number.isFinite(la) && Number.isFinite(lo)) || (la === 0 && lo === 0)) { la = parseFloat(gc.Latitude); lo = parseFloat(gc.Longitude); }   // Google Takeout keeps them here
    if (!Number.isFinite(la) || !Number.isFinite(lo) || !inBox(la, lo)) continue;
    const name = (str(p.name) || str(p.Name) || str(p.Title) || str(p.title) || str(loc['Business Name'])).slice(0, 60), note = (str(p.description) || str(p.desc) || str(p.Comment) || str(p.note) || str(loc.Address)).replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').slice(0, 300);
    out.push({ name, lat: +la.toFixed(6), lon: +lo.toFixed(6), ...(note ? { note } : {}) });
  }
  return out;
}
function parseTable(text) {   // CSV (or tab-separated) with a header row naming the latitude and longitude columns; null if it isn't one
  const rows = String(text).replace(/^﻿/, '').split(/\r?\n/).filter(l => l.trim()); if (rows.length < 2) return null;
  const sep = (rows[0].match(/\t/g) || []).length ? '\t' : (rows[0].match(/;/g) || []).length > (rows[0].match(/,/g) || []).length ? ';' : ',';
  const cut = l => { const out = []; let cur = '', q = false; for (let i = 0; i < l.length; i++) { const ch = l[i]; if (q) { if (ch === '"' && l[i + 1] === '"') { cur += '"'; i++; } else if (ch === '"') q = false; else cur += ch; } else if (ch === '"') q = true; else if (ch === sep) { out.push(cur); cur = ''; } else cur += ch; } out.push(cur); return out.map(x => x.trim()); };
  const head = cut(rows[0]).map(h => h.toLowerCase()), col = re => head.findIndex(h => re.test(h));
  const iLa = col(/^(lat|latitude|y)(\s*\(.*\))?$/), iLo = col(/^(lon|lng|long|longitude|x)(\s*\(.*\))?$/); if (iLa < 0 || iLo < 0) return null;
  const iN = col(/^(name|title|waypoint|label|spot|mark)$/), iD = col(/^(desc|description|notes?|comments?)$/), out = [];
  const deg = (v, isLon) => { v = String(v).trim(); if (/^-?\d+,\d+$/.test(v)) v = v.replace(',', '.');   // v0.18.4: a decimal comma, not degrees and minutes
    const m = v.match(/-?\d+(?:\.\d+)?/g); if (!m) return NaN; let x = Math.abs(parseFloat(m[0])) + (m[1] ? parseFloat(m[1]) / 60 : 0) + (m[2] ? parseFloat(m[2]) / 3600 : 0); if (isLon) x = -x; return x; };   // this coast: north and west
  for (const l of rows.slice(1, 5001)) { const c = cut(l), la = deg(c[iLa], false), lo = deg(c[iLo], true); if (!Number.isFinite(la) || !Number.isFinite(lo) || !inBox(la, lo)) continue;
    const note = iD >= 0 ? (c[iD] || '').slice(0, 300) : ''; out.push({ name: iN >= 0 ? (c[iN] || '').slice(0, 60) : '', lat: +la.toFixed(6), lon: +lo.toFixed(6), ...(note ? { note } : {}) }); }
  return out;
}
async function unzipKml(buf) {   // KMZ is a zipped KML: find the first .kml inside and unpack it with the browser's own unzipper
  const dv = new DataView(buf), n8 = buf.byteLength; let e = -1; for (let i = n8 - 22; i >= Math.max(0, n8 - 66000); i--) if (dv.getUint32(i, true) === 0x06054b50) { e = i; break; }
  if (e < 0) return null; let p = dv.getUint32(e + 16, true); const count = dv.getUint16(e + 10, true);
  for (let k = 0; k < count && p + 46 <= n8; k++) {
    if (dv.getUint32(p, true) !== 0x02014b50) break;
    const method = dv.getUint16(p + 10, true), csize = dv.getUint32(p + 20, true), usize = dv.getUint32(p + 24, true), nl = dv.getUint16(p + 28, true), xl = dv.getUint16(p + 30, true), cl = dv.getUint16(p + 32, true), off = dv.getUint32(p + 42, true);
    const name = new TextDecoder().decode(new Uint8Array(buf, p + 46, nl));
    if (/\.kml$/i.test(name) && off + 30 <= n8 && usize <= 60e6) {
      const start = off + 30 + dv.getUint16(off + 26, true) + dv.getUint16(off + 28, true); if (start + csize > n8) return null; const data = new Uint8Array(buf, start, csize);
      if (method === 0) return new TextDecoder().decode(data);
      if (method === 8 && typeof DecompressionStream === 'function') { try { return await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).text(); } catch (err) { return null; } }
      return null;
    }
    p += 46 + nl + xl + cl;
  }
  return null;
}
function parseKml(text) {
  const doc = new DOMParser().parseFromString(text, 'application/xml'), out = [];
  for (const pm of doc.getElementsByTagName('Placemark')) {
    const pt = pm.getElementsByTagName('Point')[0], c = pt && pt.getElementsByTagName('coordinates')[0]; if (!c) continue;
    const [lo, la] = c.textContent.trim().split(/[\s,]+/).map(Number), nm = pm.getElementsByTagName('name')[0], ds = pm.getElementsByTagName('description')[0];
    const note = ds ? ds.textContent.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 300) : '';
    if (Number.isFinite(la) && Number.isFinite(lo) && inBox(la, lo)) out.push({ name: nm ? nm.textContent.trim().slice(0, 60) : '', lat: +la.toFixed(6), lon: +lo.toFixed(6), ...(note ? { note } : {}) });
  }
  return out;
}
function addSpots(list, from) {   // skips any spot already saved within about 15 m
  let n = 0, dup = 0;
  for (const x of list) {
    if (marks.some(m => Math.abs(m.lat - x.lat) < 1.4e-4 && Math.abs(m.lon - x.lon) < 1.6e-4)) { dup++; continue; }
    const sb = splitBot(x.note), tags = btagList([...btagList(x.bot), ...sb.bot]);
    marks.push({ name: x.name || `Spot ${marks.length + 1}`, lat: x.lat, lon: x.lon, type: TYPES[x.type] ? x.type : 'pin', t: new Date().toISOString(), ...(sb.note ? { note: sb.note } : {}), ...(tags.length ? { bot: tags } : {}) }); n++;
  }
  keep('marks', marks); drawMarks();
  if (n) fitTo(list.map(x => [x.lat, x.lon]));
  toast(n ? `Added ${n} spot${n === 1 ? '' : 's'}${from ? ` from ${from}` : ''}${dup ? ` (${dup} already saved)` : ''}.` : dup ? 'You already have those spots.' : 'No spots found.', 4500);
  return n;
}
const asL = L.layerGroup(); let asRead = new Map(), asFit = '';   // asRead: how sure the reader was, for spots that came from a picture
const asKey = x => `${x.lat.toFixed(5)},${x.lon.toFixed(5)}`;
function asCount() {
  const r = parseSpots($('#asText').value), n = r.spots.length;
  $('#asFound').textContent = n ? `Found ${n} spot${n === 1 ? '' : 's'}${r.bad.length ? `; ${r.bad.length} line${r.bad.length === 1 ? '' : 's'} didn’t look like a position in this area` : ''}.` : r.bad.length ? 'No positions recognized yet. Try 32 45.123 N 117 22.456 W.' : '';
  const doubt = x => { const c = asRead.get(asKey(x)); return c != null && c < 60; };
  $('#asList').innerHTML = r.spots.slice(0, 80).map((x, i) => `<li data-i="${i}"${doubt(x) ? ' class="doubt"' : ''}><b>${esc(x.name || `Spot ${i + 1}`)}</b><small>${esc(gps(L.latLng(x.lat, x.lon)))}${doubt(x) ? ' · <i class="ic ic-alert" aria-hidden="true"></i> hard to read: check it' : ''}</small></li>`).join('') + (n > 80 ? `<li class="more">and ${n - 80} more</li>` : '');
  $('#asCheck').hidden = !(n && r.spots.some(x => asRead.has(asKey(x)))); $('#addSpots').classList.toggle('has', n > 0);   // with spots found the card shrinks so the map and its pins show above it
  // numbered pins where they'd land, and the map moved to show them above this card
  asL.clearLayers(); if (!$('#addSpots').hidden && n) {
    r.spots.slice(0, 200).forEach((x, i) => asL.addLayer(L.marker([x.lat, x.lon], { pane: 'marks', interactive: false, keyboard: false, icon: L.divIcon({ className: '', html: `<span class="aspin${doubt(x) ? ' doubt' : ''}">${i + 1}</span>`, iconSize: [24, 24], iconAnchor: [12, 12] }) })));
    if (!map.hasLayer(asL)) asL.addTo(map);
    const sig = r.spots.map(asKey).join('|'); if (sig !== asFit) { asFit = sig; const h = $('#addSpots').offsetHeight || 0;
      map.fitBounds(L.latLngBounds(r.spots.map(x => [x.lat, x.lon])).pad(.06), { paddingTopLeft: [24, 64], paddingBottomRight: [24, Math.min(h + 24, innerHeight * .62)], maxZoom: 13, animate: false }); }
  } else { asFit = ''; if (map.hasLayer(asL)) map.removeLayer(asL); }
  return r;
}
function asShut() { $('#addSpots').hidden = true; asL.clearLayers(); if (map.hasLayer(asL)) map.removeLayer(asL); asFit = ''; }
$('#asText').addEventListener('input', asCount);
$('#asList').onclick = e => { const li = e.target.closest('li[data-i]'); if (!li) return; const x = parseSpots($('#asText').value).spots[+li.dataset.i]; if (!x) return;
  // zoom to that pin, placed in the strip of map that shows above this card
  const z = Math.max(map.getZoom(), 13), size = map.getSize(), mid = (64 + Math.max(120, size.y - ($('#addSpots').offsetHeight || 0) - 24)) / 2;
  map.setView(map.unproject(map.project([x.lat, x.lon], z).add([0, size.y / 2 - mid]), z), z, { animate: false }); };
$('#mineAdd').onclick = () => { $('#asText').value = ''; asRead = new Map(); $('#asFound').textContent = ''; $('#asNoOcr').hidden = true; $('#asBusy').hidden = true; $('#addSpots').hidden = false; sheet(false); asCount(); };
$('#asClose').onclick = asShut;
$('#asAdd').onclick = () => { const r = asCount(); if (!r.spots.length) { toast('No positions recognized. Put one spot per line.'); return; } const shots = r.spots.some(x => asRead.has(asKey(x))); if (addSpots(r.spots, shots ? 'your screenshot' : 'your paste')) { asShut(); sheet(false); } };

// ---------- spots from a screenshot: the picture is read on this phone, never uploaded ----------
// The reader is Tesseract compiled to WebAssembly, hosted with the app (web/vendor/ocr, put there by the build: see
// pipeline/vendor_ocr.py) and fetched the first time it's used, about 5 MB. It runs in its own worker.
const OCR_BASE = new URL('vendor/ocr/', location.href).href; let ocrLib = null;
function ocrLoad() {
  if (!ocrLib) ocrLib = (async () => {
    const ok = await fetch(OCR_BASE + 'ok.json').then(r => r.ok ? r.json() : null).catch(() => null); if (!ok || !ok.v) throw new Error('not here');
    if (!window.Tesseract) await new Promise((res, rej) => { const el = document.createElement('script'); el.src = OCR_BASE + 'tesseract.min.js'; el.onload = res; el.onerror = () => rej(new Error('script')); document.head.appendChild(el); });
    if (!window.Tesseract || !window.Tesseract.createWorker) throw new Error('script'); return window.Tesseract;
  })().catch(e => { ocrLib = null; throw e; });
  return ocrLib;
}
async function shotCanvas(file) {   // the picture sized for reading, and turned dark-on-light (dark-mode screenshots read worse)
  let bm = null; try { bm = await createImageBitmap(file); } catch (e) { /* some browsers: through an <img> */ }
  if (!bm) bm = await new Promise(res => { const im = new Image(), u = URL.createObjectURL(file); im.onload = () => { URL.revokeObjectURL(u); res(im); }; im.onerror = () => { URL.revokeObjectURL(u); res(null); }; im.src = u; });
  if (!bm || !bm.width) return null;
  const long = Math.max(bm.width, bm.height), k = long > 2600 ? 2600 / long : long < 1100 ? Math.min(2.2, 1700 / long) : 1;
  const c = document.createElement('canvas'); c.width = Math.round(bm.width * k); c.height = Math.round(bm.height * k); const x = c.getContext('2d', { willReadFrequently: true });
  x.imageSmoothingQuality = 'high'; x.drawImage(bm, 0, 0, c.width, c.height); if (bm.close) bm.close();
  const t = document.createElement('canvas'); t.width = t.height = 48; const tx = t.getContext('2d', { willReadFrequently: true }); tx.drawImage(c, 0, 0, 48, 48);
  const d = tx.getImageData(0, 0, 48, 48).data; let lum = 0; for (let i = 0; i < d.length; i += 4) lum += .299 * d[i] + .587 * d[i + 1] + .114 * d[i + 2];
  const inverted = lum / (48 * 48) < 110;
  if (inverted) { x.globalCompositeOperation = 'difference'; x.fillStyle = '#fff'; x.fillRect(0, 0, c.width, c.height); x.globalCompositeOperation = 'source-over'; }
  return { canvas: c, inverted };
}
// A plotter readout can be two small rows of white type on a dark panel,
// surrounded by tracks, soundings and waypoint numbers. Group bright strokes
// horizontally, then look for aligned rows. Never infer a spot from an icon.
function plotterPanels(canvas, inverted) {
  const { width, height } = canvas, step = Math.max(6, Math.ceil(Math.min(width, height) / 85));
  const pixels = canvas.getContext('2d').getImageData(0, 0, width, height).data;
  const white = i => inverted ? 255 - Math.max(pixels[i], pixels[i+1], pixels[i+2]) : Math.min(pixels[i], pixels[i+1], pixels[i+2]);
  const cols = Math.ceil(width / step), grid = new Uint8Array(cols * height);
  for (let y = 0, i = 0; y < height; y++) for (let x = 0; x < width; x++, i += 4) {
    if (white(i) > 145) grid[y * cols + Math.floor(x / step)] = 1;
  }
  const rows = [], stack = [];
  for (let start = 0; start < grid.length; start++) {
    if (!grid[start]) continue;
    grid[start] = 0; stack.push(start);
    let l = cols, r = 0, top = Math.floor(start / cols), bottom = top;
    while (stack.length) {
      const p = stack.pop(), x = p % cols, y = Math.floor(p / cols);
      l = Math.min(l, x); r = Math.max(r, x); bottom = Math.max(bottom, y);
      for (let j = Math.max(0, y - 1); j <= Math.min(y + 1, height - 1); j++) {
        for (let k = Math.max(0, x - 2); k <= Math.min(x + 2, cols - 1); k++) {
          const n = j * cols + k;
          if (grid[n]) { grid[n] = 0; stack.push(n); }
        }
      }
    }
    const h = bottom - top + 1, w = (r + 1 - l) * step;
    if (h >= 8 && w >= 5 * h && w <= 14 * h) rows.push({ x: l * step, top, bottom, w, h });
    if (rows.length > 160) return [];
  }
  const panels = [];
  for (let i = 0; i < rows.length; i++) {
    const a = rows[i];
    for (const b of rows.slice(i + 1)) {
      if (b.top - a.bottom > a.h) break;
      if (b.top <= a.bottom || Math.abs(b.h - a.h) > a.h * .45 || Math.abs(a.w - b.w) > a.w * .35 ||
          Math.abs(a.x - b.x) > a.h * 1.5 || Math.abs(a.x + a.w - b.x - b.w) > a.h * 1.5) continue;
      const left = Math.max(0, Math.min(a.x, b.x) - 1), right = Math.min(width, Math.max(a.x + a.w, b.x + b.w) + 1);
      const w = right - left, h = b.bottom - a.top + 1;
      const tile = document.createElement('canvas'); tile.width = w; tile.height = h;
      const ctx = tile.getContext('2d'), im = ctx.createImageData(w, h);
      let dark = 0;
      for (let y = a.top, j = 0; y <= b.bottom; y++) for (let x = left; x < right; x++, j += 4) {
        const v = white(4 * (y * width + x));
        if (v < 95) dark++;
        im.data[j] = im.data[j+1] = im.data[j+2] = (210 - v) * 1.75;
        im.data[j+3] = 255;
      }
      if (dark < w * h * .45) continue;
      ctx.putImageData(im, 0, 0);
      const crop = document.createElement('canvas'), scale = Math.min(6, 900 / w, 56 / a.h);
      crop.width = Math.round(w * scale) + 48; crop.height = Math.round(h * scale) + 48;
      const out = crop.getContext('2d'); out.fillStyle = 'white'; out.fillRect(0, 0, crop.width, crop.height);
      out.drawImage(tile, 24, 24, crop.width - 48, crop.height - 48);
      panels.push(crop);
      if (panels.length === 3) return panels;
    }
  }
  return panels;
}

// Require both hemisphere letters and every digit. Missing degree separators
// are recoverable only with fixed-width degrees and minutes. Always flag for review.
function plotterPosition(text) {
  const m = /^N\s*(\d{2})\s*[°º˚*]?\s*([0-5]\d\.\d{3})\s*['′’]?\s*W\s*(\d{3})\s*[°º˚*]?\s*([0-5]\d\.\d{3})\s*['′’]?$/i.exec(text.trim());
  if (!m) return null;
  const raw = 'N ' + m[1] + '°' + m[2] + ' W ' + m[3] + '°' + m[4], hit = parseLine(raw);
  return hit && inBox(hit.lat, hit.lon) ? { ...hit, raw, c: 0 } : null;
}

async function plotterSpot(lines, canvas, inverted, worker) {
  const hits = new Map();
  function take(text) {
    const hit = plotterPosition(text);
    if (hit) hits.set(asKey(hit), hit);
  }
  for (let i = 0; i < lines.length; i++) {
    take(lines[i].t);
    if (lines[i + 1]) take(lines[i].t + ' ' + lines[i + 1].t);
  }
  for (const crop of plotterPanels(canvas, inverted)) {
    const { data } = await worker.recognize(crop, { tessedit_pageseg_mode: '6', tessedit_char_whitelist: "NSEW0123456789.°'" });
    take(data.text || '');
  }
  return hits.size === 1 ? [...hits.values()] : [];
}

async function readShots(files) {
  files = files.filter(f => /^image\//.test(f.type) || /\.(png|jpe?g|heic|heif|webp|gif|bmp)$/i.test(f.name)).slice(0, 12);
  if (!files.length) { toast('Choose a screenshot or a photo of the list.'); return; }
  const busy = $('#asBusy'), say = t => { busy.hidden = !t; busy.textContent = t || ''; }; $('#asNoOcr').hidden = true;
  say('Getting the reader ready (about 5 MB the first time)…');
  let T; try { T = await ocrLoad(); } catch (e) { say(''); $('#asNoOcr').hidden = false; return; }
  let w = null, k = 0; const got = [];
  try {
    w = await T.createWorker('eng', 1, { workerPath: OCR_BASE + 'worker.min.js', corePath: OCR_BASE, langPath: OCR_BASE, workerBlobURL: false, gzip: true,
      logger: m => { if (m && m.status === 'recognizing text') say(`Reading ${files.length > 1 ? `picture ${k + 1} of ${files.length}` : 'the picture'}… ${Math.round((m.progress || 0) * 100)}%`); } });
    for (k = 0; k < files.length; k++) {
      say(`Reading ${files.length > 1 ? `picture ${k + 1} of ${files.length}` : 'the picture'}…`);
      const shot = await shotCanvas(files[k]); if (!shot) continue;
      const { canvas: c, inverted } = shot, lines = [];
      const r = await w.recognize(c, {}, { text: true, blocks: true }), D = (r && r.data) || {};
      if (Array.isArray(D.blocks) && D.blocks.length) { for (const b of D.blocks) for (const pg of b.paragraphs || []) for (const l of pg.lines || []) lines.push({ t: l.text || '', c: Math.min(...(l.words || []).filter(x => /\d/.test(x.text || '')).map(x => x.confidence), 100) }); }
      else for (const t of String(D.text || '').split('\n')) lines.push({ t, c: null });
      const usual = parseBlock(lines).spots;
      if (usual.length) got.push(...usual);
      else {
        say('Looking for a small coordinate readout…');
        got.push(...await plotterSpot(lines, c, inverted, w));
      }
    }
  } catch (e) { say(''); toast('Couldn’t read that picture. Try a sharper screenshot, or paste the text instead.', 5000); if (w) w.terminate().catch(() => {}); return; }
  w.terminate().catch(() => {}); say('');
  if (!got.length) { toast('No positions found. Crop to just the two coordinate lines and try again, or paste the numbers below.', 6000); return; }
  for (const x of got) asRead.set(asKey(x), x.c == null ? 100 : x.c);
  const box = $('#asText'); box.value = (box.value.trim() ? box.value.trim() + '\n' : '') + got.map(x => x.raw).join('\n'); asFit = ''; asCount();
  toast(`Read ${nOf(got.length, 'spot', 'spots')} from ${files.length > 1 ? `${files.length} pictures` : 'the picture'}. Check the numbers, then Add.`, 5000);
}
$('#asShot').onclick = () => pickFile('image/*', readShots, true, true);
async function importAny(file) {
  if (file.size > 20e6) { toast('That file is too big (20 MB max).'); return; }
  if (/^image\//.test(file.type)) { $('#addSpots').hidden = false; sheet(false); await readShots([file]); return; }   // a picture picked as a file: read it
  const head = new Uint8Array(await file.slice(0, 4).arrayBuffer()), zip = head[0] === 0x50 && head[1] === 0x4b;
  let text;
  if (zip) { text = await unzipKml(await file.arrayBuffer()); if (text == null) { toast(`Couldn’t open ${file.name}. If it’s from Google Earth, save it as KML instead of KMZ and try again.`, 6000); return; } }
  else text = await file.text();
  if (/<gpx[\s>]/i.test(text)) { if (await importGpx(zip ? new File([text], file.name.replace(/\.\w+$/, '.gpx')) : file)) asShut(); return; }
  const kml = /<kml[\s>]/i.test(text), geo = !kml && /^\s*\{/.test(text) ? parseGeo(text) : null, table = !kml && !geo ? parseTable(text) : null;
  if (!kml && !geo && !table && !/-?\d{1,3}[.°]\d*/.test(text)) { toast(`${file.name} isn’t a file of spots this app reads (GPX, KML, KMZ, CSV or Google Maps saved places).`, 6000); return; }
  const list = kml ? parseKml(text) : geo || table || parseSpots(text).spots;
  if (addSpots(list, file.name.slice(0, 40))) { asShut(); sheet(false); }
}
$('#asFile').onclick = () => pickFile(IMPORT_TYPES, importMany, true);
if (marks.length < 5) $('#navBox').open = true;   // new here: the Navionics steps start open

// sharing: the spots ride inside the link (after #, which browsers never send to a server)
const b64u = str => { let bin = ''; for (const x of new TextEncoder().encode(str)) bin += String.fromCharCode(x); return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
const unb64u = str => new TextDecoder().decode(Uint8Array.from(atob(str.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0)));
function shareSpots(list, label) {
  if (!list.length) { toast('No spots to share yet.'); return; }
  const url = `${NATIVE ? SFCN.site : location.origin + location.pathname}#spots=${b64u(JSON.stringify({ v: 1, s: list.slice(0, 300).map(m => { const a = [String(m.name || '').slice(0, 60), +(+m.lat).toFixed(5), +(+m.lon).toFixed(5), m.type || 'pin'], t = btagList(m.bot); return t.length ? [...a, t.join(',')] : a; }) }))}`;
  const text = `${list.length === 1 ? `Fishing spot: ${label}` : `${list.length} fishing spots`} (Saltwater Dashboard). Open the link to add ${list.length === 1 ? 'it' : 'them'} to your map:`;
  const title = list.length === 1 ? label : `${list.length} fishing spots`;
  if (NATIVE) SFCN.share({ title, text, url }).catch(() => copy(`${text} ${url}`));
  else if (navigator.share) navigator.share({ title, text, url }).catch(() => {});
  else copy(`${text} ${url}`);
}
$('#mineShare').onclick = () => {   // every spot in one link: make it a deliberate two-tap choice
  const b = $('#mineShare'); if (!marks.length) { toast('No spots to share yet.'); return; }
  if (b.dataset.armed !== '1') {
    b.dataset.armed = '1'; b.textContent = marks.length > 1 ? `Tap again to share all ${marks.length} spots` : 'Tap again to share your spot';
    toast(`Anyone you send the link to will see ${marks.length > 1 ? `all ${marks.length} spots` : 'this spot'}. To share just one, tap it on the map or in the list and use its Share button.`, 6000);
    clearTimeout(b.armT); b.armT = setTimeout(() => { b.dataset.armed = ''; setIc(b, '📤 Share all my spots'); }, 6000); return;
  }
  clearTimeout(b.armT); b.dataset.armed = ''; setIc(b, '📤 Share all my spots'); shareSpots(marks, 'My spots');
};
function checkShared() {
  const m = /^#spots=([\w-]+)$/.exec(location.hash); if (!m) return;
  history.replaceState(history.state, '', location.pathname + location.search);
  let list = [];
  try { const d = JSON.parse(unb64u(m[1]));
    list = (Array.isArray(d.s) ? d.s : []).slice(0, 300).map(a => ({ name: cleanStr(a[0], 60), lat: +a[1], lon: +a[2], type: TYPES[a[3]] ? a[3] : 'pin', bot: btagList(cleanStr(a[4], 120)) })).filter(x => Number.isFinite(x.lat) && Number.isFinite(x.lon) && inBox(x.lat, x.lon)); } catch (e) { list = []; }
  if (!list.length) { toast('That spot link was empty or damaged.'); return; }
  pendingShare = list; homeHook('show', 'map');   // (Home: the map, where the card and the spots show)
  $('#siTitle').textContent = `${list.length} spot${list.length === 1 ? '' : 's'} shared with you`;
  $('#siList').innerHTML = list.slice(0, 8).map(x => `<li>${emo((TYPES[x.type] || TYPES.pin)[0])} ${esc(x.name || 'Spot')}<small>${esc(gps(L.latLng(x.lat, x.lon)))}</small></li>`).join('') + (list.length > 8 ? `<li>…and ${list.length - 8} more</li>` : '');
  $('#siIos').hidden = NATIVE || !(navigator.standalone === false && /iPhone|iPad/.test(navigator.userAgent));
  $('#shareIn').hidden = false;
  fitTo(list.map(x => [x.lat, x.lon]));
}
$('#siAdd').onclick = () => { if (pendingShare) addSpots(pendingShare, 'the link'); pendingShare = null; $('#shareIn').hidden = true; };
$('#siCopy').onclick = () => { if (pendingShare) copy(pendingShare.map(x => `${x.name || 'Spot'}: ${x.lat.toFixed(5)}, ${x.lon.toFixed(5)}`).join('\n')); };
$('#siNo').onclick = () => { pendingShare = null; $('#shareIn').hidden = true; };
window.addEventListener('hashchange', checkShared);

// ---------- code groups (crews in the code): private groups that share spots and hot bites (server/: a Cloudflare Worker) ----------
// A group's secret key lives only in its invite link, after the "#", which browsers never send anywhere. Each post, and each member's
// name, is scrambled on the phone with that key (AES-GCM, bound to the group's id) before it leaves; the server keeps the scrambled
// text, a random group id and hashes of the invite token and of each phone's own member token (none of which can unscramble
// anything), and drops posts after 30 days. Whoever makes a group leads it: they can remove a phone (its token stops working and the
// invite is replaced, so the old link can't get it back in; everyone still in it picks up the new link), delete any post, and hand
// the lead to someone else. Nothing goes to a group unless the fisherman sends it there.
const crewApi = () => String(store.get('crewApi', '') || CFG.crewApi || '').replace(/\/+$/, '');   // the setting is for tests
// [{ i: id, k: key, j: invite secret (none in groups made before v0.12: their invite token comes from the key), n: name,
//    at: joined, own: made on this phone, m: this phone's member token, mid: its member id, lead: the leader's member id }]
// v0.30 Friends (friends.js): a friendship is a pair, a group the server keeps to two phones, kept here in the same list marked
// pr: 1, with n: the friend's name ('' until they accept), fm: their member id (the maker's phone learns it, and the name, from the
// member list once they've joined) and nr: the group's change count when the name was last read (names follow name changes).
let crews = store.get('crews', []);
const crewsOn = () => (CFG.friends ? crews : crews.filter(c => !c.pr));   // what the app checks, shows and notifies about: with Friends off, pairs stay stored, untouched
const grps = () => crews.filter(c => !c.pr);                               // code groups only: a pair never shows as a group
const pals = () => (CFG.friends ? crews.filter(c => c.pr) : []);           // friends, waiting links and ended ones
const palOk = c => !!c.pr && !c.gone && (!c.own || !!c.fm);               // a friend who accepted, still a friend (you can chat)
const palSure = c => palOk(c) && (!c.own || !!c.kp);                       // and, on the phone that made the link, kept: "Is this who you sent it to?" (kp: Keep tapped)
const talks = () => crewsOn().filter(c => !c.pr || palOk(c));             // everyone you can talk to: groups and accepted friends (Home's one-tap chat)
const targets = () => [...pals().filter(palSure), ...grps()];             // where a post or your location can go: friends first, then groups
const crewLabel = c => (c.pr ? `👤 ${c.n}` : c.n);                        // a friend's chip says so
const toWords = cs => { const f = cs.filter(c => c.pr).length, g = cs.length - f;   // "Bennett", "“The boat”", "2 friends and 1 group"
  return cs.length === 1 ? (cs[0].pr ? cs[0].n : `“${cs[0].n}”`) : [f ? `${f} friend${f === 1 ? '' : 's'}` : '', g ? `${g} group${g === 1 ? '' : 's'}` : ''].filter(Boolean).join(' and '); };
let FR = null, frBoot = true;   // friends.js, once started (the end of this file; frBoot until then); a mistake in it never breaks the groups
const friendsCall = (k, ...a) => { try { return FR && typeof FR[k] === 'function' ? FR[k](...a) : undefined; } catch (e) { console.error(e); return undefined; } };
const crewRT = new Map();                  // group id -> { key: CryptoKey, inv: invite token, tok: the token this phone uses }
let crewPending = null, crewBusy = false, crewView = null;
const CREW_ID = /^[A-Za-z0-9_-]{22}$/, CREW_KEY = /^[A-Za-z0-9_-]{43}$/, CREW_DAYS = 30, CREW_BITE_H = 48;
const bytesB64u = a => { let s = ''; for (const x of a) s += String.fromCharCode(x); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); };
const b64uBytes = s => Uint8Array.from(atob(s.replace(/-/g, '+').replace(/_/g, '/')), c => c.charCodeAt(0));
const randB64u = n => bytesB64u(crypto.getRandomValues(new Uint8Array(n)));
const sha256 = async s => new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)));
const toHex = a => [...a].map(b => b.toString(16).padStart(2, '0')).join('');
async function crewKeys(c) {
  let rt = crewRT.get(c.i);
  if (!rt || rt.k !== c.k || rt.j !== c.j) {
    rt = { k: c.k, j: c.j, key: await crypto.subtle.importKey('raw', b64uBytes(c.k), 'AES-GCM', false, ['encrypt', 'decrypt']),
      inv: bytesB64u(await sha256(c.j ? 'sfc-join:' + c.j : 'sfc-crew-token:' + c.k)) };
    crewRT.set(c.i, rt);
  }
  rt.tok = c.mid && c.m ? c.m : rt.inv;   // this phone's own token once it has joined; the invite token only in an old group before that
  return rt;
}
async function crewFetch(path, opt = {}) {
  const r = await fetch(crewApi() + path, { ...opt, headers: { 'Content-Type': 'application/json', ...(opt.headers || {}) } });
  let j = null; try { j = await r.json(); } catch (e) { /* no body */ }
  if (!r.ok) { const e = new Error((j && j.error) || 'HTTP ' + r.status); e.status = r.status;
    if (r.status === 410 && j && j.error === 'ended') { const m = /^\/v1\/crews\/([\w-]{22})\//.exec(path); if (m) crewEnded.add(m[1]); e.status = 401; e.ended = true; }   // v0.30: a friendship that ended (the server's tombstone)
    throw e; }
  return j;
}
const crewEnded = new Set();   // v0.30: pair ids the server said ended (410 "ended"), as opposed to a bare 401 or a fault
const saveCrews = () => { keep('crews', crews.map(({ i, k, j, n, at, own, m, mid, lead, rn, gone, pr, fm, nr, kp, ls }) => ({ i, k, n, at, own, ...(j ? { j } : {}), ...(m ? { m } : {}), ...(mid ? { mid } : {}), ...(lead ? { lead } : {}), ...(rn ? { rn: 1 } : {}), ...(gone ? { gone } : {}),
  ...(pr ? { pr: 1 } : {}), ...(fm ? { fm } : {}), ...(nr != null ? { nr } : {}), ...(kp ? { kp: 1 } : {}), ...(ls ? { ls } : {}) }))); setTimeout(() => pushBook(), 0); };   // pr, fm, nr, kp, ls: a friendship (v0.30; ls: when it first couldn't be reached)   // (v0.23: the notifications' copy of the keys follows)
const crewMe = () => cleanStr(store.get('crewMe', ''), 30);
const crewPosts = id => (store.get('crewPosts', {})[id] || []);
function setCrewPosts(id, list) { const all = store.get('crewPosts', {}); if (list) all[id] = list; else delete all[id]; store.set('crewPosts', all); }
const crewMine = id => !!store.get('crewDel', {})[id];
const crewLeads = c => !!c.mid && c.lead === c.mid;
const crewTitle = p => p.t === 'bite' ? `${p.sp || 'Fish'}${p.c ? ' ×' + p.c : ''}` : (p.n || 'Spot');
const crewAgo = ts => { const m = Math.max(0, Math.round((Date.now() - ts) / 60000)); return m < 1 ? 'just now' : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`; };
const crewAgoShort = ts => { const m = Math.max(0, Math.round((Date.now() - ts) / 60000)); return m < 1 ? 'now' : m < 60 ? `${m}m` : m < 1440 ? `${Math.round(m / 60)}h` : `${Math.round(m / 1440)}d`; };
function cleanPost(d, p) {
  const la = +d.la, lo = +d.lo, ok = Number.isFinite(la) && Number.isFinite(lo) && inBox(la, lo);
  return { id: String(p.id), ts: +p.ts, t: d.t === 'spot' ? 'spot' : 'bite', by: cleanStr(d.by, 30) || 'Someone', n: cleanStr(d.n, 60), sp: cleanStr(d.sp, 40),
    c: Math.max(0, Math.min(999, Math.round(+d.c) || 0)), note: cleanStr(d.note, 300), ...(ok ? { la, lo } : {}) };
}
async function crewSeal(c, what, obj) {   // a member's name or the invite secret, scrambled for the group (the server keeps it, can't read it)
  const rt = await crewKeys(c), iv = crypto.getRandomValues(new Uint8Array(12));
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: new TextEncoder().encode(`${what}:${c.i}`) }, rt.key, new TextEncoder().encode(JSON.stringify(obj))));
  return { ct: bytesB64u(ct), iv: bytesB64u(iv) };
}
async function crewUnseal(c, what, b) {
  try { const rt = await crewKeys(c); return JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64uBytes(b.iv), additionalData: new TextEncoder().encode(`${what}:${c.i}`) }, rt.key, b64uBytes(b.ct)))); }
  catch (e) { return null; }
}
async function crewJoin(c) {   // this phone's own member token, made here (the server keeps only its hash); safe to repeat
  if (!c.m) { c.m = randB64u(32); saveCrews(); }
  const rt = await crewKeys(c);
  const r = await crewFetch(`/v1/crews/${c.i}/join`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.inv },
    body: JSON.stringify({ mtok: toHex(await sha256(c.m)), name: await crewSeal(c, 'name', { n: crewMe() || 'Member' }) }) });
  c.mid = r.mid; if (r.lead) c.lead = r.mid; saveCrews(); return r;
}
const crewReady = c => c.mid ? Promise.resolve() : crewJoin(c);   // phones in a group from before v0.12 (or that joined offline) join here, once
async function crewName(c) {   // this phone's name changed (Settings): tell the group, scrambled like the rest. c.rn marks a group still to be told
  if (!c.rn) return; await crewReady(c);
  await crewFetch(`/v1/crews/${c.i}/members/me/name`, { method: 'POST', headers: { Authorization: 'Bearer ' + c.m }, body: JSON.stringify({ name: await crewSeal(c, 'name', { n: crewMe() || 'Member' }) }) });
  delete c.rn; saveCrews(); crewMemMemo.delete(c.i);
}
async function crewRename(v) {
  v = cleanStr(String(v || '').trim(), 30); if (!v) { $('#setMe').value = crewMe(); toast('Your groups need a name to show next to what you send.', 3600); return; }
  if (v === crewMe()) return;
  store.set('crewMe', v); for (const c of crews) c.rn = 1; saveCrews(); toast('Saved. Your groups will see the new name.', 3200);
  for (const c of crewsOn().slice()) { try { await crewName(c); } catch (e) { /* offline, or the server is a step behind: it goes with the next check */ } }
  if (crewView && !$('#crewCard').hidden) crewOpen(crewView, false);
}
async function crewState(c, s) {   // who leads, and the current invite (the leader replaces it when they remove someone)
  let ch = false;
  if (typeof s.rev === 'number') c.rev = s.rev;   // counts the group's membership changes: the members list is fetched again only when it moves
  if ('lead' in s && (s.lead || null) !== (c.lead || null)) { c.lead = s.lead || null; ch = true; }
  if (s.inv) { const x = await crewUnseal(c, 'inv', s.inv); if (x && CREW_KEY.test(x.j || '') && x.j !== c.j) { c.j = x.j; ch = true; } }
  if (ch) saveCrews();
  if (c.own && !c.lead && c.mid) {   // the maker of a group from before leaders takes the lead
    try { const r = await crewFetch(`/v1/crews/${c.i}/claim`, { method: 'POST', headers: { Authorization: 'Bearer ' + c.m }, body: '{}' }); c.lead = r.lead; saveCrews(); }
    catch (e) { /* someone else got there first, or offline */ }
  }
}
async function crewSync(c, full = false) {   // new posts (all of them when full, which also drops deleted ones); returns those new here
  await crewReady(c); if (c.rn) await crewName(c).catch(() => {});
  const rt = await crewKeys(c), old = crewPosts(c.i), seen = new Set(old.map(p => p.id)), got = [], aad = new TextEncoder().encode(c.i);
  let since = full ? 0 : old.reduce((m, p) => Math.max(m, p.ts), 0), j = null;
  for (let page = 0; page < 12; page++) {
    j = await crewFetch(`/v1/crews/${c.i}/posts?since=${since}`, { headers: { Authorization: 'Bearer ' + rt.tok } });
    if (c.gone || c.ls) { delete c.gone; delete c.ls; saveCrews(); renderCrews(); }   // the server knows this phone here after all
    if (c.pr) c.mx = j.max || 0;   // v0.30: a pair says max: 2 (a server from before pairs doesn't: friends.js then takes it back)
    for (const p of j.posts || []) {
      since = Math.max(since, +p.ts || 0);
      try { const pt = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64uBytes(p.iv), additionalData: aad }, rt.key, b64uBytes(p.ct)); got.push(cleanPost(JSON.parse(new TextDecoder().decode(pt)), p)); }
      catch (e) { /* not made with this group's key: skipped */ }
    }
    if (!j.posts || j.posts.length < 200) break;
  }
  if (j) { await crewState(c, j); if (typeof j.live === 'number') liveCount.set(c.i, j.live); if (j.cl) chatCl.set(c.i, +j.cl); }   // (how many share their location there: v3 servers; when its newest chat message came: v4)
  const cut = Date.now() - CREW_DAYS * 864e5;
  const list = (full ? got : old.concat(got.filter(p => !seen.has(p.id)))).filter(p => p.ts >= cut).sort((a, b) => b.ts - a.ts).slice(0, 400);
  setCrewPosts(c.i, list);
  return got.filter(p => !seen.has(p.id));
}
async function crewSend(c, body) {
  await crewReady(c);
  const rt = await crewKeys(c), iv = crypto.getRandomValues(new Uint8Array(12)), del = randB64u(24);
  const pt = new TextEncoder().encode(JSON.stringify({ v: 1, ...body, by: crewMe() }));
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: 'AES-GCM', iv, additionalData: new TextEncoder().encode(c.i) }, rt.key, pt));
  const r = await crewFetch(`/v1/crews/${c.i}/posts`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.tok }, body: JSON.stringify({ ct: bytesB64u(ct), iv: bytesB64u(iv), del: toHex(await sha256(del)), ...(body.t === 'bite' ? { notify: true } : {}) }) });   // notify: the others' phones buzz (v0.23)
  const dels = store.get('crewDel', {}); dels[r.id] = del; store.set('crewDel', dels);
  const seen = store.get('crewSeen', {}); seen[c.i] = Math.max(seen[c.i] || 0, r.ts); store.set('crewSeen', seen);
  await crewSync(c);
}
async function crewDelete(c, pid) {   // their own post (its delete token), or any post when they lead the group
  const dels = store.get('crewDel', {}), del = dels[pid]; if (!del && !crewLeads(c)) return;
  const rt = await crewKeys(c);
  await crewFetch(`/v1/crews/${c.i}/posts/${pid}`, { method: 'DELETE', headers: { Authorization: 'Bearer ' + rt.tok, ...(del ? { 'X-Delete-Token': del } : {}) } });
  if (del) { delete dels[pid]; store.set('crewDel', dels); }
  setCrewPosts(c.i, crewPosts(c.i).filter(p => p.id !== pid));
}
async function crewCreate(name, pair = false) {   // the maker leads it. pair (v0.30): a friendship, which the server keeps to two phones
  const c = { i: randB64u(16), k: randB64u(32), j: randB64u(32), m: randB64u(32), n: name, at: Date.now(), own: true, ...(pair ? { pr: 1 } : {}) }, rt = await crewKeys(c);
  const r = await crewFetch('/v1/crews', { method: 'POST', body: JSON.stringify({ id: c.i, auth: toHex(await sha256(rt.inv)), mtok: toHex(await sha256(c.m)), name: await crewSeal(c, 'name', { n: crewMe() || 'Leader' }), ...(pair ? { max: 2 } : {}) }) });
  c.mid = r.mid; c.lead = r.mid;
  crews.push(c); saveCrews(); const seen = store.get('crewSeen', {}); seen[c.i] = Date.now(); store.set('crewSeen', seen);
  return c;
}
const crewMemMemo = new Map();   // group id -> { rev, t, ms }: the list as of the group's last change (the server counts changes in rev)
async function crewMembers(c) {   // [{ mid, ts, n, lead, me }], oldest first; names unscrambled here
  const hit = crewMemMemo.get(c.i); if (hit && c.rev != null && hit.rev === c.rev && Date.now() - hit.t < 10 * 60000) return hit.ms;
  await crewReady(c); const rt = await crewKeys(c);
  const r = await crewFetch(`/v1/crews/${c.i}/members`, { headers: { Authorization: 'Bearer ' + rt.tok } });
  if ((r.lead || null) !== (c.lead || null)) { c.lead = r.lead || null; saveCrews(); }
  const ms = await Promise.all((r.members || []).map(async m => { const x = m.name ? await crewUnseal(c, 'name', m.name) : null;
    return { mid: m.mid, ts: m.ts, n: cleanStr(x && x.n, 30) || 'Someone', lead: m.mid === r.lead, me: m.mid === r.me }; }));
  ms.leadAway = !!r.leadAway;   // the leader's phone hasn't checked the group in two weeks: a member can take over
  if (typeof r.rev === 'number') { c.rev = r.rev; crewMemMemo.set(c.i, { rev: r.rev, t: Date.now(), ms }); }
  return ms;
}
async function crewRemove(c, mid) {   // the leader: that phone's token stops working, and a new invite replaces the old link
  const j = randB64u(32), inv = bytesB64u(await sha256('sfc-join:' + j)), rt = await crewKeys(c);
  await crewFetch(`/v1/crews/${c.i}/members/${mid}/remove`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.tok },
    body: JSON.stringify({ auth: toHex(await sha256(inv)), inv: await crewSeal(c, 'inv', { j }) }) });
  c.j = j; saveCrews(); crewMemMemo.delete(c.i);
}
async function crewHandOff(c, mid) { const rt = await crewKeys(c); const r = await crewFetch(`/v1/crews/${c.i}/members/${mid}/lead`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.tok }, body: '{}' }); c.lead = r.lead; saveCrews(); crewMemMemo.delete(c.i); }
async function crewClaim(c) { await crewReady(c); const rt = await crewKeys(c); const r = await crewFetch(`/v1/crews/${c.i}/claim`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.tok }, body: '{}' }); c.lead = r.lead; saveCrews(); crewMemMemo.delete(c.i); }
const crewLink = c => `${NATIVE ? SFCN.site : location.origin + location.pathname}#crew=${b64u(JSON.stringify({ v: c.j ? 2 : 1, i: c.i, k: c.k, ...(c.j ? { j: c.j } : {}), n: c.n }))}`;
function crewInvite(c) {
  const url = crewLink(c), text = `Join my code group “${c.n}” on Saltwater Dashboard. We share spots and hot bites, private to the group. Open the link to join:`;
  if (NATIVE) SFCN.share({ title: c.n, text, url }).catch(() => copy(`${text} ${url}`));
  else if (navigator.share) navigator.share({ title: c.n, text, url }).catch(() => {});
  else copy(`${text} ${url}`);
}
function crewFromLink(s) {   // "#crew=…" or a pasted message with the link in it -> { i, k, j, n }, or null
  const m = /#crew=([\w-]+)/.exec(s || ''); if (!m) return null;
  try { const d = JSON.parse(unb64u(m[1])); if (CREW_ID.test(d.i) && CREW_KEY.test(d.k) && (d.j == null || CREW_KEY.test(d.j))) return { i: d.i, k: d.k, ...(d.j ? { j: d.j } : {}), n: cleanStr(d.n, 40) || 'Fishing group' }; } catch (e) { /* damaged */ }
  return null;
}
// backups: the groups' keys and this phone's place in them (its member token), so a restored phone is still in its groups
// v0.23.1: and the chat messages kept on this phone, and the tokens that let it delete its own posts and messages
// v0.30: friends too (pr: 1, and fm: the friend's member id), so a restored phone is still friends with them
const groupsOut = () => crews.length ? { groups: crews.map(({ i, k, j, n, at, own, m, mid, pr, fm, kp }) => ({ i, k, n, at, own, ...(j ? { j } : {}), ...(m ? { m } : {}), ...(mid ? { mid } : {}), ...(pr ? { pr: 1 } : {}), ...(pr && fm ? { fm } : {}), ...(pr && kp ? { kp: 1 } : {}) })), me: crewMe(), kept: store.get('crewKept', {}), dels: store.get('crewDel', {}) } : {};
function groupsIn(d) {   // from a backup file: the groups this phone isn't already in; returns how many
  let n = 0;
  for (const g of Array.isArray(d.groups) ? d.groups.slice(0, 400) : []) {   // (v0.30: 400, was 50: up to 100 friends come along too)
    if (!g || !CREW_ID.test(g.i || '') || !CREW_KEY.test(g.k || '') || crews.some(x => x.i === g.i)) continue;
    const m = CREW_KEY.test(g.m || '') ? g.m : null, pr = g.pr === 1;   // pr: a friend (its name may be '' while the link waits)
    crews.push({ i: g.i, k: g.k, n: pr ? cleanStr(g.n, 30) : cleanStr(g.n, 40) || 'Fishing group', at: okNum(g.at, 0, 1e14) ? g.at : Date.now(), own: g.own === true,
      ...(CREW_KEY.test(g.j || '') ? { j: g.j } : {}), ...(m ? { m } : {}), ...(m && /^[\w-]{16}$/.test(g.mid || '') ? { mid: g.mid } : {}),
      ...(pr ? { pr: 1 } : {}), ...(pr && /^[\w-]{16}$/.test(g.fm || '') ? { fm: g.fm } : {}), ...(pr && g.kp === 1 ? { kp: 1 } : {}) }); n++;
  }
  const kept = d.kept && typeof d.kept === 'object' ? d.kept : {}, all = store.get('crewKept', {});   // kept messages, for groups this phone is in
  for (const [gi, list] of Object.entries(kept)) if (CREW_ID.test(gi) && crews.some(x => x.i === gi) && Array.isArray(list)) {
    const have = new Set((all[gi] || []).map(k => k.id));
    all[gi] = (all[gi] || []).concat(list.slice(0, 200).filter(k => k && typeof k.id === 'string' && !have.has(k.id) && typeof k.x === 'string')
      .map(k => ({ id: cleanStr(k.id, 40), ts: okNum(k.ts, 0, 1e14) ? k.ts : 0, by: cleanStr(k.by, 30) || 'Someone', x: cleanStr(k.x, 500), at: okNum(k.at, 0, 1e14) ? k.at : Date.now() }))).slice(-200);
  }
  if (Object.keys(kept).length) keep('crewKept', all);
  const dels = d.dels && typeof d.dels === 'object' ? d.dels : {}, mine = store.get('crewDel', {}); let nd = 0;
  for (const [id, tok] of Object.entries(dels).slice(0, 5000)) if (/^[\w-]{1,40}$/.test(id) && /^[\w-]{16,64}$/.test(String(tok)) && !mine[id]) { mine[id] = String(tok); nd++; }
  if (nd) keep('crewDel', mine);
  if (n) { saveCrews(); if (!crewMe() && cleanStr(d.me, 30)) store.set('crewMe', cleanStr(d.me, 30)); renderCrews(); drawCrew(); crewPoll(true); }
  return n;
}
const GONE_DAYS = 3;
function crewGone(c) {   // the server says this phone isn't in the group: removed by its leader, the link was replaced, or the server is wrong
  // v0.18.4: one such answer used to wipe the group and its key from the phone at once, so a server fault would have emptied every phone for good.
  // Now the group stays, marked, and is dropped only if the server still says so three days later. A good answer in between clears the mark.
  if (c.pr && friendsCall('gone', c)) return;   // v0.30: a friendship that ended (friends.js says so in its own words, and keeps the saved chat 14 days)
  if (!c.gone) { c.gone = Date.now(); saveCrews(); renderCrews();
    toast(`The server says this phone is no longer in “${c.n}”. It stays here for ${GONE_DAYS} days in case that’s a mistake. If you were removed, ask someone in it for the new invite link.`, 8000); return; }
  if (Date.now() - c.gone < GONE_DAYS * 864e5) return;
  crewLeave(c, true); if (crewView === c.i) { $('#crewCard').hidden = true; crewView = null; }
  toast(`“${c.n}” was taken off this phone: the server hasn’t known this phone in it for ${GONE_DAYS} days.`, 6500);
}
// ----- the group card: join, a group's posts and members, a new group, telling the group -----
const cwHead = t => `<div class="lf-head"><strong>${t}</strong><button class="x" type="button" data-cx aria-label="Close">×</button></div>`;
const PRIV = 'Only phones with the group’s invite link can read it. Posts and chat messages are scrambled on the phone with a key that’s only in the link, so our server can’t read them (it sees when things are sent and how big they are). Anyone who ever had the link holds the key, including someone later removed. Posts are gone after 30 days, messages after 14. Whoever made the group leads it and can remove people.';
function crewCard(html, wire, kind = '') {
  const el = $('#crewCard'); el.innerHTML = html; el.hidden = false; el.scrollTop = 0; el.dataset.kind = kind; el.onclick = null;   // kind: 'live' for the 📡 card, which refreshes itself; 'chat' (v0.23), whose taps it handles itself
  el.querySelectorAll('[data-cx]').forEach(b => b.onclick = () => { el.hidden = true; crewView = null; crewPending = null; });
  if (wire) wire(el);
}
const meField = (what = 'Your name in the group') => crewMe() ? '' : `<label class="lf">${what} <input class="txt" id="cwMe" maxlength="30" autocomplete="nickname" placeholder="like Kyle"></label>`;
function takeMe(el, ask = 'Add your name so the group knows who posted.') {
  const f = el.querySelector('#cwMe'); if (!f) return true;
  const v = f.value.trim().slice(0, 30); if (!v) { toast(ask); f.focus(); return false; }
  store.set('crewMe', v); return true;
}
function crewJoinCard(c) {
  crewPending = c;
  crewCard(`${cwHead(`<i class="ic ic-groups" aria-hidden="true"></i> Join “${esc(c.n)}”?`)}<p>A private code group: its members share spots and hot bites. ${PRIV}</p>${meField()}
    <div class="row"><button type="button" class="btn big" id="cwJoin">Join the group</button><button type="button" class="btn ghost" data-cx>Not now</button></div>`, el => {
    el.querySelector('#cwJoin').onclick = async () => {
      if (!takeMe(el)) return;
      const j = crewPending; crewPending = null; if (!j) return;
      await crewJoinGo(j);
    };
  });
}
async function crewJoinGo(j) {   // join a group from its link's { i, k, j, n } (v0.30: also an invite a friend sent, from its Join button)
  if (!crews.some(x => x.i === j.i)) { crews.push({ i: j.i, k: j.k, ...(j.j ? { j: j.j } : {}), n: j.n, at: Date.now(), own: false }); saveCrews(); }
  const seen = store.get('crewSeen', {}); seen[j.i] = Date.now(); store.set('crewSeen', seen);
  const c = crews.find(x => x.i === j.i);
  try { await crewSync(c, true); toast(`You’re in “${c.n}”. Its posts show in Groups and on the map.`, 4500); crewOpen(c.i); }
  catch (e) { if (e.status === 401) { crewLeave(c, true); toast('That invite link doesn’t work: the group isn’t on the server, or its leader replaced the link. Ask for a new one.', 6000); $('#crewCard').hidden = true; } else { toast('Joined. Can’t reach the group right now; you’ll be added when you’re back online.', 5000); crewOpen(c.i); } }
  renderCrews(); drawCrew();
}
function crewAsk(c) { if (crews.some(x => x.i === c.i)) { toast(`You’re already in “${c.n}”.`); crewOpen(c.i); } else crewJoinCard(c); }
function checkCrewLink(e) {
  if (/^#friend=/.test(location.hash)) {   // v0.30: a friend link (friends.js reads it; with Friends off, or friends.js not running, a plain note)
    if (frBoot) return;   // at start-up: read once friends.js has started (the end of this file)
    const h = location.hash; history.replaceState(history.state, '', location.pathname + location.search);
    if (!crewApi() || !CFG.friends || !FR) { toast('Friends aren’t switched on in this version of Saltwater Dashboard yet.', 5000); return; }
    // Home (v0.29.1): a link tapped while the app is open brings Groups up first, so the Accept card shows where it can be seen.
    // Opened cold (e is undefined: the start-up read below), Home already put the map on top with Home one step back, as for #crew=
    if (e) homeHook('show', 'groups');
    friendsCall('link', h); return;
  }
  if (!/^#crew=/.test(location.hash)) return;
  const c = crewFromLink(location.hash); history.replaceState(history.state, '', location.pathname + location.search);
  if (!crewApi()) { toast('Code groups aren’t switched on in this version yet.'); return; }
  if (!c) { toast('That group link was damaged. Ask for a new one.'); return; }
  homeHook('show', 'groups'); crewAsk(c);
}
function crewPostHtml(c, p) {
  return `<li data-p="${esc(p.id)}"><span class="cwi">${p.t === 'bite' ? '<i class="ic ic-hotbite" aria-hidden="true"></i>' : '<i class="ic ic-mark" aria-hidden="true"></i>'}</span><div class="cwt"><b>${esc(crewTitle(p))}</b> <small>${esc(p.by)} · ${crewAgo(p.ts)}</small>
    ${p.note ? `<p>${esc(p.note)}</p>` : ''}<div class="cwb">${p.la != null ? '<button type="button" class="btn ghost" data-show>Show</button>' : ''}${p.t === 'spot' && p.la != null ? '<button type="button" class="btn ghost" data-save>Save to my spots</button>' : ''}${crewMine(p.id) || (crewLeads(c) && !c.pr) ? '<button type="button" class="btn ghost" data-del>Delete</button>' : ''}</div></div></li>`;
}
function crewMemHtml(c, ms) {   // everyone in the group; the leader gets Make leader and Remove beside the others
  const L = crewLeads(c), take = c.mid ? ' <button type="button" class="btn ghost" data-claim><i class="ic ic-crown" aria-hidden="true"></i> Lead it</button>' : '';
  return (!ms.some(m => m.lead) ? `<li class="cwnone">Nobody leads this group yet.${take}</li>` : ms.leadAway && !L ? `<li class="cwnone">Its leader hasn’t opened the group in two weeks, so someone else can take over.${take}</li>` : '')
    + ms.map(m => `<li data-m="${esc(m.mid)}"><span class="cwmn"><b>${esc(m.n)}</b>${m.me ? ' (you)' : ''}${m.lead ? ' · <i class="ic ic-crown" aria-hidden="true"></i> leader' : ''} <small>joined ${crewAgo(m.ts)}</small></span>
      ${L && !m.me ? '<span class="cwmb"><button type="button" class="btn ghost" data-handoff><i class="ic ic-crown" aria-hidden="true"></i> Make leader</button><button type="button" class="btn ghost cwrm" data-rm>Remove</button></span>' : ''}</li>`).join('');
}
function crewOpen(id, refresh = true) {
  const c = crews.find(x => x.i === id); if (!c) return;
  if (c.pr) { if (CFG.friends) friendsCall('open', id, refresh); return; }   // v0.30: a friend has their own card (friends.js), never the group card
  crewView = id; const ps = crewPosts(id);
  const cn = chatNew(c);
  crewCard(`${cwHead(`<i class="ic ic-groups" aria-hidden="true"></i> ${esc(c.n)}`)}${NATIVE ? '<p class="fine"><i class="ic ic-chat" aria-hidden="true"></i> The group chat is on the Saltwater Dashboard website for now; it comes to the iPhone app with Report and Block.</p>' : `<div class="row"><button type="button" class="btn big cwchat" id="cwChat"><i class="ic ic-chat" aria-hidden="true"></i> Chat${cn ? ` <em class="cwnew">${cn} new</em>` : ''}</button></div>`}<p class="cwlead"${crewLeads(c) ? '' : ' hidden'}><i class="ic ic-crown" aria-hidden="true"></i> You lead this group: you can remove people and delete any post or message.</p>
    <ul class="cwlist">${ps.length ? ps.map(p => crewPostHtml(c, p)).join('') : `<li class="cwnone">No posts yet. Tap the map and use <i class="ic ic-groups" aria-hidden="true"></i> ${TELL} to post a hot bite or a spot.</li>`}</ul>
    <p class="fine">${ps.length} post${ps.length === 1 ? '' : 's'} in the last 30 days. ${PRIV}</p>
    <details class="cwmem" id="cwMem"><summary><i class="ic ic-groups" aria-hidden="true"></i> Members<span id="cwMemN"></span></summary><ul class="cwmlist" id="cwMemList"><li class="cwnone">${crewApi() ? 'Loading…' : 'Not available.'}</li></ul></details>
    <div class="row"><button type="button" class="btn" id="cwInv"><i class="ic ic-mail" aria-hidden="true"></i> Invite someone</button><button type="button" class="btn ghost" id="cwRe">↻ Refresh</button><button type="button" class="btn ghost" id="cwLeave">Leave</button></div>
    <details class="cwlink"><summary>Invite link</summary><input class="txt" readonly id="cwLink" value="${esc(crewLink(c))}" aria-label="Invite link"></details>`, el => {
    el.querySelector('#cwInv').onclick = () => crewInvite(c);
    if (el.querySelector('#cwChat')) el.querySelector('#cwChat').onclick = () => crewChatOpen(id);
    el.querySelector('#cwRe').onclick = async () => { try { await crewSync(c, true); crewOpen(id, false); renderCrews(); drawCrew(); } catch (e) { if (e.status === 401) crewGone(c); else toast('Can’t reach the group right now.'); } };
    el.querySelector('#cwLink').onfocus = e => e.target.select();
    const lv = el.querySelector('#cwLeave');
    lv.onclick = () => { if (lv.dataset.armed !== '1') { lv.dataset.armed = '1'; const kn = crewKept(c.i).length; lv.textContent = `Tap again to leave${crewLeads(c) ? ' (the longest-standing member leads)' : ''}${kn ? ` · your ${kn} kept message${kn === 1 ? '' : 's'} go too` : ''}`; setTimeout(() => { lv.dataset.armed = ''; lv.textContent = 'Leave'; }, 5000); return; }
      crewLeave(c); el.hidden = true; toast(`You left “${c.n}”.`); };
    el.querySelector('.cwlist').onclick = async e => {
      const li = e.target.closest('li[data-p]'); if (!li) return; const p = crewPosts(id).find(x => x.id === li.dataset.p); if (!p) return;
      if (e.target.closest('[data-show]')) { el.hidden = true; map.setView([p.la, p.lo], Math.max(map.getZoom(), 13)); showReadout(L.latLng(p.la, p.lo), crewSpot(c, p)); }
      else if (e.target.closest('[data-save]')) addSpots([{ name: p.n || `${p.by}’s spot`, lat: p.la, lon: p.lo, type: 'fish' }], c.n);
      else if (e.target.closest('[data-del]')) { const b = e.target.closest('[data-del]');
        if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = 'Tap again to delete'; return; }
        try { await crewDelete(c, p.id); crewOpen(id, false); renderCrews(); drawCrew(); toast('Deleted for the whole group.'); } catch (err) { toast('Couldn’t delete it right now.'); } }
    };
    const list = el.querySelector('#cwMemList');
    if (crewApi()) crewMembers(c).then(ms => {
      if (crewView !== id || !list.isConnected) return;
      el.querySelector('#cwMemN').textContent = ` (${ms.length})`; list.innerHTML = crewMemHtml(c, ms); el.querySelector('.cwlead').hidden = !crewLeads(c);
      if (crewLeads(c) || !ms.some(m => m.lead) || ms.leadAway) el.querySelector('#cwMem').open = true;   // the leader sees it open; so does a group that needs one
      el.querySelector('#cwLink').value = crewLink(c);
    }).catch(err => { if (err.status === 401) crewGone(c); else if (list.isConnected) list.innerHTML = '<li class="cwnone">Can’t reach the group right now.</li>'; });
    list.onclick = async e => {
      const b = e.target.closest('button'); if (!b) return;
      if (b.dataset.claim != null) { try { await crewClaim(c); toast(`You lead “${c.n}” now.`); } catch (err) { toast(err.status === 409 ? 'Its leader is back, or someone else just took over.' : 'Couldn’t reach the group.'); } crewOpen(id, false); renderCrews(); return; }
      const li = b.closest('[data-m]'); if (!li) return; const mid = li.dataset.m, name = li.querySelector('b').textContent;
      if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = b.dataset.rm != null ? `Tap again to remove ${name}` : `Tap again: ${name} leads`; return; }
      b.disabled = true;
      try {
        if (b.dataset.rm != null) { await crewRemove(c, mid); toast(`Removed ${name}. The old invite link no longer works; everyone still in “${c.n}” gets the new one.`, 6500); }
        else { await crewHandOff(c, mid); toast(`${name} leads “${c.n}” now.`); }
      } catch (err) { toast(err.status === 403 ? 'Only the group’s leader can do that.' : 'Couldn’t reach the group. Try again.'); }
      crewOpen(id, false); renderCrews();
    };
  });
  if (refresh) crewSync(c, true).then(() => { if (crewView === id && !$('#crewCard').hidden) crewOpen(id, false); renderCrews(); drawCrew(); }).catch(e => { if (e.status === 401) crewGone(c); });
}
function crewLeave(c, quiet) {   // quiet: the server already doesn't know this phone in it (removed), so there's nothing to tell it
  // -> a promise of 'sent' (the server has it, or already didn't know this phone), 'queued' (it failed: tried again with each check) or 'none' (nothing to send)
  let how = Promise.resolve('none');
  if (!quiet && c.mid && c.m && crewApi()) how = crewFetch(`/v1/crews/${c.i}/members/me`, { method: 'DELETE', headers: { Authorization: 'Bearer ' + c.m } }).then(() => 'sent', e => {
    if (e.status === 401 || e.status === 404) return 'sent';   // already out
    const l = store.get('crewLeaving', []); l.push({ i: c.i, m: c.m, at: Date.now() }); store.set('crewLeaving', l.slice(-20));   // v0.23.1: no signal: tried again with each check
    return 'queued';
  });
  liveDrop(c); LIVEPOS.delete(c.i); liveCount.delete(c.i);
  crews = crews.filter(x => x.i !== c.i); saveCrews(); setCrewPosts(c.i, null); crewRT.delete(c.i); crewMemMemo.delete(c.i);
  setCrewChat(c.i, null); setCrewKept(c.i, null); chatCl.delete(c.i); if (chatView === c.i) chatStop();   // v0.23: its chat and kept messages go too (the server drops this phone's push address)
  { const r = store.get('pushReg', {}); delete r[c.i]; store.set('pushReg', r); const mu = store.get('pushMute', {}); delete mu[c.i]; store.set('pushMute', mu); }
  renderCrews(); drawCrew(); drawLive();
  return how;
}
async function leaveRetry() {   // leaves sent with no signal: tried again until the server has them (and drops that phone's push address)
  const l = store.get('crewLeaving', []); if (!l.length || !crewApi() || !navigator.onLine) return;
  const left = [];
  for (const x of l) {
    try { await crewFetch(`/v1/crews/${x.i}/members/me`, { method: 'DELETE', headers: { Authorization: 'Bearer ' + x.m } }); }
    catch (e) { if (e.status !== 401 && e.status !== 404 && Date.now() - x.at < 30 * 864e5) left.push(x); }
  }
  store.set('crewLeaving', left);
}
function crewNewCard() {
  crewCard(`${cwHead('<i class="ic ic-groups" aria-hidden="true"></i> New code group')}<p>A private group for your fishing buddies to share spots and hot bites. ${PRIV}</p>
    <label class="lf">Group name <input class="txt" id="cwName" maxlength="40" placeholder="like Dana Point boys"></label>${friendsCall('pickHtml') || ''}${meField()}
    <div class="row"><button type="button" class="btn big" id="cwMake">Make it and invite</button></div>`, el => {
    friendsCall('pickWire', el);   // v0.30: Add friends, a checklist of your friends; each one picked gets the invite inside your chat with them
    el.querySelector('#cwMake').onclick = async e => {
      const n = el.querySelector('#cwName').value.trim().slice(0, 40); if (!n) { toast('Give the group a name.'); return; }
      if (!takeMe(el)) return; const b = e.target; b.disabled = true; b.textContent = 'Making it…';
      const fr = friendsCall('picked', el) || [];   // (read before the group's card takes this one's place)
      try { const c = await crewCreate(n); renderCrews(); crewOpen(c.i, false); if (!fr.length || !(await friendsCall('pickSend', fr, c))) crewInvite(c); }
      catch (err) { b.disabled = false; b.textContent = 'Make it and invite'; toast(err.status === 429 ? 'Too many new groups from here today. Try tomorrow.' : 'Couldn’t reach the group server. Try again in a minute.', 4500); }
    };
  });
}
function crewTellCard(ll) {
  const to0 = targets();   // v0.30: friends first, then groups
  if (!to0.length) { crewNewCard(); return; }
  let last = store.get('crewLast', []).filter(i => to0.some(c => c.i === i)); if (!last.length) last = [to0[0].i];   // the groups that got your last post
  crewCard(`${cwHead(`<i class="ic ic-groups" aria-hidden="true"></i> ${TELL}`)}<p class="fine">${esc(gps(ll))}</p>
    ${to0.length > 1 ? `<p class="lf">Send to</p><div class="chips" id="cwWhich" role="group" aria-label="Send to">${to0.map(c => `<button type="button" data-g="${esc(c.i)}" aria-pressed="${last.includes(c.i)}"${last.includes(c.i) ? ' class="on"' : ''}>${emo(esc(crewLabel(c)))}</button>`).join('')}</div>` : `<p><b>${emo(esc(crewLabel(to0[0])))}</b></p>`}
    <div class="chips" id="cwKind" role="group" aria-label="What to send"><button type="button" data-k="bite" class="on"><i class="ic ic-hotbite" aria-hidden="true"></i> Hot bite here</button><button type="button" data-k="spot"><i class="ic ic-mark" aria-hidden="true"></i> A spot</button></div>
    <label class="lf" data-k="bite">Fish <select id="cwSp">${SPECIES.map(s => `<option>${esc(s)}</option>`).join('')}</select></label>
    <label class="lf" data-k="bite">How many (optional) <input class="txt" id="cwN" type="number" min="0" max="999" inputmode="numeric"></label>
    <label class="lf" data-k="spot" hidden>Spot name <input class="txt" id="cwSpot" maxlength="60" placeholder="like Kelp edge"></label>
    <label class="lf">Note (optional) <input class="txt" id="cwNote" maxlength="200" placeholder="bait, depth, what’s working"></label>${meField()}
    <div class="row"><button type="button" class="btn big" id="cwSend">Send to the group</button></div><p class="fine">Only ${CFG.friends ? 'the friends and groups you pick see' : 'the group sees'} it. It’s scrambled before it leaves your phone.</p>`, el => {
    let kind = 'bite';
    const which = el.querySelector('#cwWhich'), picked = () => which ? [...which.querySelectorAll('button.on')].map(b => crews.find(c => c.i === b.dataset.g)).filter(Boolean) : [to0[0]];
    const sendLbl = () => { const p = picked(), n = p.length; el.querySelector('#cwSend').textContent = !n || (!p.some(c => c.pr) && n === 1) ? 'Send to the group' : !p.some(c => c.pr) ? `Send to ${n} groups` : `Send to ${toWords(p)}`; };
    if (which) which.onclick = e => { const b = e.target.closest('button[data-g]'); if (!b) return; const on = !b.classList.contains('on'); b.classList.toggle('on', on); b.setAttribute('aria-pressed', on); sendLbl(); };
    sendLbl();
    el.querySelector('#cwKind').onclick = e => { const b = e.target.closest('button[data-k]'); if (!b) return; kind = b.dataset.k;
      el.querySelectorAll('#cwKind button').forEach(x => x.classList.toggle('on', x === b)); el.querySelectorAll('label[data-k]').forEach(l => { l.hidden = l.dataset.k !== kind; }); };
    el.querySelector('#cwSend').onclick = async e => {
      if (!takeMe(el)) return;
      const to = picked(), b = e.target, note = el.querySelector('#cwNote').value.trim().slice(0, 200);
      if (!to.length) { toast(to0.some(c => c.pr) ? 'Pick at least one friend or group to send it to.' : 'Pick at least one group to send it to.'); return; }
      const body = kind === 'bite' ? { t: 'bite', sp: el.querySelector('#cwSp').value, c: Math.max(0, Math.min(999, Math.round(+el.querySelector('#cwN').value) || 0)) }
        : { t: 'spot', n: el.querySelector('#cwSpot').value.trim().slice(0, 60) || 'Spot' };
      b.disabled = true; b.textContent = 'Sending…'; const sent = [], failed = [];
      for (const c of to) { try { await crewSend(c, { ...body, note, la: +ll.lat.toFixed(5), lo: +ll.lng.toFixed(5) }); sent.push(c); } catch (err) { failed.push([c, err]); } }
      if (sent.length) store.set('crewLast', sent.map(c => c.i));
      renderCrews(); drawCrew();
      if (!failed.length) { toast(`Sent to ${sent.length > 1 && !sent.some(c => c.pr) ? `${sent.length} groups` : toWords(sent)}.`); if (sent.length === 1) crewOpen(sent[0].i, false); else { $('#crewCard').hidden = true; crewView = null; } return; }
      b.disabled = false; sendLbl();
      if (which) for (const x of which.querySelectorAll('button')) { const ok = sent.some(c => c.i === x.dataset.g); if (ok) { x.classList.remove('on'); x.setAttribute('aria-pressed', 'false'); } }   // only the ones that didn't go stay picked
      sendLbl();
      toast(`${sent.length ? `Sent to ${sent.map(c => toWords([c])).join(', ')}. ` : ''}${failed.some(([, e2]) => e2.status === 429) ? 'A group is busy: try it again in a few minutes.' : `Couldn’t reach ${failed.length > 1 ? 'the others' : sent.length ? toWords([failed[0][0]]) : failed[0][0].pr ? failed[0][0].n : 'the group'}. Check your signal and try again.`}`, 5500);
    };
  });
}
const crewSpot = (c, p) => ({ n: `${p.t === 'bite' ? '🔥' : '📍'} ${crewTitle(p)}`, s: crewTitle(p), note: `${p.by} · ${c.pr ? 'friend' : c.n} · ${crewAgo(p.ts)}${p.note ? ` · ${p.note}` : ''}` });
// ----- the Groups tab: your groups, the newest posts from all of them, and joining one -----
const grpNew = () => { const seen = store.get('crewSeen', {}); return crewsOn().filter(c => !(c.pr && c.gone)).reduce((n, c) => n + crewPosts(c.i).filter(p => p.ts > (seen[c.i] || 0) && !crewMine(p.id)).length + chatNew(c), 0); };   // v0.32: an ended friendship (its saved chat) never counts as new
function renderCrews() {
  const sec = $('#crewSec'); if (!sec) return; const on = !!crewApi(); sec.hidden = !on; $('#tabGroups').hidden = !on; $('#grpMoved').hidden = !on; if (!on) return;
  // (v0.30: only code groups here; friends are listed above them, by friends.js)
  const seen = store.get('crewSeen', {}), mark = (!$('#p-groups').hidden && grpMark) || seen, isNew = (c, p) => p.ts > (mark[c.i] || 0) && !crewMine(p.id);   // while the tab stays open, what was new when it opened stays marked
  $('#crewList').innerHTML = grps().map(c => { const ps = crewPosts(c.i), nw = ps.filter(p => isNew(c, p)).length, cn = chatNew(c);
    const lm = NATIVE ? null : crewChat(c.i).reduce((a, m) => (!a || m.ts > a.ts ? m : a), null);   // v0.29: the newest message, and a Chat button that opens the chat directly
    const last = lm ? `<small class="cwlast"><i class="ic ic-chat" aria-hidden="true"></i> ${crewAgo(lm.ts)} · ${esc(lm.by)}: ${esc(lm.x)}</small>` : '';   // (when first: a long message is cut at the end)
    const chatBtn = NATIVE || c.gone ? '' : `<button type="button" class="btn ghost cwgo" data-chat="${esc(c.i)}" aria-label="Chat with ${esc(c.n)}"><i class="ic ic-chat" aria-hidden="true"></i> Chat</button>`;
    return `<li><button type="button" class="cwrow" data-crew="${esc(c.i)}"><span>${crewLeads(c) ? '<i class="ic ic-crown" aria-hidden="true"></i>' : '<i class="ic ic-groups" aria-hidden="true"></i>'} <b>${esc(c.n)}</b>${nw ? ` <em class="cwnew">${nw} new</em>` : ''}${cn ? ` <em class="cwnew"><i class="ic ic-chat" aria-hidden="true"></i> ${cn}</em>` : ''}</span><small>${c.gone ? `<i class="ic ic-alert" aria-hidden="true"></i> The server doesn’t know this phone here. Kept until ${fmtWkd.format(new Date(c.gone + GONE_DAYS * 864e5))}.` : ps.length ? `${ps.length} post${ps.length === 1 ? '' : 's'}, newest ${crewAgo(ps[0].ts)}` : 'no posts yet'}</small>${last}</button>${chatBtn}</li>`; }).join('')
    || '<li class="cwnone">No code groups yet. Make one and send the invite link to your fishing buddies.</li>';
  // every group's newest posts in one list, so being in several is as easy as being in one
  const feed = grps().flatMap(c => crewPosts(c.i).map(p => [c, p])).sort((a, b) => b[1].ts - a[1].ts).slice(0, 12);
  $('#grpFeedBox').hidden = !feed.length;
  $('#grpFeed').innerHTML = feed.map(([c, p]) => `<li data-g="${esc(c.i)}" data-p="${esc(p.id)}"><span class="cwi">${p.t === 'bite' ? '<i class="ic ic-hotbite" aria-hidden="true"></i>' : '<i class="ic ic-mark" aria-hidden="true"></i>'}</span><div class="cwt"><b>${esc(crewTitle(p))}</b>${isNew(c, p) ? ' <em class="cwnew">new</em>' : ''} <small>${esc(p.by)} · <button type="button" data-open>${esc(c.n)}</button> · ${crewAgo(p.ts)}</small>
    ${p.note ? `<p>${esc(p.note)}</p>` : ''}<div class="cwb">${p.la != null ? '<button type="button" class="btn ghost" data-show>Show</button>' : ''}${p.t === 'spot' && p.la != null ? '<button type="button" class="btn ghost" data-save>Save to my spots</button>' : ''}</div></div></li>`).join('');
  const looking = (!$('#p-groups').hidden && sheetEl.dataset.state !== 'closed') || !!(window.sfcGrpUp && window.sfcGrpUp());   // (or the Groups page, pages.js)   // on screen right now: what's new has been seen (its marks stay until the next look)
  if (looking) { const now = Date.now(); for (const c of crewsOn()) seen[c.i] = now; store.set('crewSeen', seen); }
  friendsCall('render', mark);   // v0.30: the Friends list (friends.js), with what's new as of the same moment
  const n = looking ? 0 : grpNew(), dot = $('#grpDot'); dot.hidden = !n; dot.textContent = n > 9 ? '9+' : String(n); $('#tabGroups').setAttribute('aria-label', n ? `Groups, ${n} new` : 'Groups');
  liveUI(); homeHook('draw');
}
function grpTab() { grpMark = { ...store.get('crewSeen', {}) }; renderCrews(); setTimeout(() => { renderCrews(); crewPoll(); livePoll(true); }, 0); }   // opening the tab: what's here now (again once the panel is up, so what's new counts as seen), then a check for more
$('#grpFeed').onclick = e => {
  const li = e.target.closest('li[data-p]'); if (!li) return; const c = crews.find(x => x.i === li.dataset.g), p = c && crewPosts(c.i).find(x => x.id === li.dataset.p); if (!p) return;
  if (e.target.closest('[data-open]')) crewOpen(c.i);
  else if (e.target.closest('[data-show]')) { sheet(false); map.setView([p.la, p.lo], Math.max(map.getZoom(), 13)); showReadout(L.latLng(p.la, p.lo), crewSpot(c, p)); }
  else if (e.target.closest('[data-save]')) addSpots([{ name: p.n || `${p.by}’s spot`, lat: p.la, lon: p.lo, type: 'fish' }], c.n);
};
$$('[data-grp]').forEach(b => b.onclick = () => { tab('groups'); sheet(true); });
$('#crewList').onclick = e => { const ch = e.target.closest('[data-chat]'); if (ch) { crewChatOpen(ch.dataset.chat); return; }
  const b = e.target.closest('[data-crew]'); if (!b) return; const seen = store.get('crewSeen', {}); seen[b.dataset.crew] = Date.now(); store.set('crewSeen', seen); crewOpen(b.dataset.crew); };
$('#crewNew').onclick = () => crewNewCard();
{ const t = $('#grpTell'); if (t) setIc(t, `👥 ${TELL}`); }   // v0.30: its name with Friends on
$('#crewPasteGo').onclick = () => {
  const v = $('#crewPaste').value;
  if (/#friend=/.test(v)) {   // v0.30: a friend link pasted (how it gets into the Home Screen app or the iPhone app from a message)
    if (!CFG.friends || !FR) { toast('Friends aren’t switched on in this version of Saltwater Dashboard yet.', 5000); return; }
    $('#crewPaste').value = ''; friendsCall('link', v); return;
  }
  const c = crewFromLink(v); if (!c) { toast(`Paste the whole invite link (it has #crew=${CFG.friends ? ' or #friend=' : ''} in it).`); return; } $('#crewPaste').value = ''; crewAsk(c); };
if (CFG.friends) $('#crewPaste').placeholder = 'Paste a group or friend link';
// ----- on the map: hot bites from the last 2 days and shared spots -----
const crewL = L.layerGroup();
function drawCrew() {
  crewL.clearLayers(); if (!crewApi() || S.crew === false || !crewsOn().length) { if (map.hasLayer(crewL)) map.removeLayer(crewL); return; }
  if (!map.hasLayer(crewL)) crewL.addTo(map);
  const cut = Date.now() - CREW_BITE_H * 3600e3;
  for (const c of crewsOn()) for (const p of crewPosts(c.i)) {
    if (p.la == null || (p.t === 'bite' && p.ts < cut)) continue;
    const icon = L.divIcon({ className: 'cwm', html: `<b>${p.t === 'bite' ? '🔥' : '📍'}</b><span>${esc(p.by)} ${crewAgoShort(p.ts)}</span>`, iconSize: null, iconAnchor: [12, 12] });
    L.marker([p.la, p.lo], { icon, pane: 'marks', title: `${crewTitle(p)} · ${p.by}`, keyboard: false }).on('click', () => showReadout(L.latLng(p.la, p.lo), crewSpot(c, p))).addTo(crewL);
  }
}
async function crewPoll(full = false) {
  leaveRetry().catch(() => {});
  if (crewBusy || !crewApi() || !crewsOn().length || !navigator.onLine) return; crewBusy = true; const fresh = [], freshChat = [];
  try {
    for (const c of crewsOn().slice()) {
      try { const seen = store.get('crewSeen', {})[c.i] || 0; for (const p of await crewSync(c, full)) if (!crewMine(p.id) && p.ts > seen) fresh.push([c, p]);
        if ((chatCl.get(c.i) || 0) > chatNewest(c.i)) for (const m of await chatSync(c)) if (!crewMine(m.id) && m.ts > chatSeenAt(c.i) && chatView !== c.i) freshChat.push([c, m]); }
      catch (e) { if (e.status === 401) crewGone(c); }
    }
  } finally { crewBusy = false; }
  if (CFG.friends) await friendsCall('synced');   // v0.30: friends' names (and a waiting link that's been accepted), from their member lists when they changed
  renderCrews(); drawCrew();
  if ([...liveCount.entries()].some(([i, k]) => k - (liveOn() && liveShare.to.includes(i) ? 1 : 0) > 0) || liveAll().length) { livePoll(); liveTimerOn(); }
  if (crewView && !$('#crewCard').hidden) crewOpen(crewView, false);
  if (chatOn()) { const c = crews.find(x => x.i === chatView); if (c) { chatSeenNow(c.i); chatPaint(c); renderCrews(); } }
  crewToast(fresh, freshChat);
  pushCheck();
}
// the toast for what's new in a group (v0.31.1, review): it shows over Home too, so with either "Newest message on Home" or the
// notifications' words off it says only what came and in which group: never the words, who wrote them, or a spot's name
const crewWords = () => store.get('homeWords', true) !== false && store.get('pushWords', true) !== false;
function crewToastText(fresh, freshChat) {
  const words = crewWords();
  const at = c => (c.pr ? '' : ` · ${c.n}`), inn = c => (c.pr ? `from ${c.n || 'your friend'}` : `in ${c.n}`);   // v0.32: a friend's own name says who; with the words off, a friend is named as a group is
  if (fresh.length) { const [c, p] = fresh[0], more = fresh.length > 1 ? ` (and ${fresh.length - 1} more in Groups)` : '';
    return words ? `${p.t === 'bite' ? '🔥' : '📍'} ${p.by}${at(c)}: ${crewTitle(p)}${more}` : `${p.t === 'bite' ? '🔥 New hot bite' : '📍 New spot'} ${inn(c)}${more}`; }
  if (freshChat.length) { const [c, m] = freshChat[freshChat.length - 1], more = freshChat.length > 1 ? ` (and ${freshChat.length - 1} more)` : '';
    const mx = m.g ? `📨 Invite to “${m.g.n}”` : m.x;   // v0.32: a friend's group invite reads as one, never as its link (which holds the group's key)
    return words ? `💬 ${m.by}${at(c)}: ${mx.length > 90 ? mx.slice(0, 88) + '…' : mx}${more}` : `💬 New message ${inn(c)}${more}`; }
  return '';
}
function crewToast(fresh, freshChat) { const t = crewToastText(fresh, freshChat); if (t) toast(t, 6000); }
setInterval(() => { if (document.visibilityState === 'visible') crewPoll(); }, 5 * 60000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') crewPoll(); });

// ----- live location: your groups' boats on the map while they share where they are (v0.17; server/src/index.js "live") -----
// You switch it on for the groups you pick and for a set time (1 h, 4 h or the day: 12 h at most, so it never runs on for days).
// While this app is open on screen it sends where you are every minute (sooner after you move 200 m), scrambled on the phone with
// each group's key like a post; the server keeps only your newest one, in memory, for 20 minutes. Buddies who share show on your
// map: an arrow the way they're heading, their name and how old the fix is (gray past 10 minutes, gone at 20). A web page can't
// send while the phone is locked or the app is in the background, so their buddies see the age grow until it's back on screen.
const LIVE_EVERY = 60e3, LIVE_SOONER = 20e3, LIVE_MOVE = 200, LIVE_FADE = 10 * 60e3, LIVE_GONE = 20 * 60e3, LIVE_POLL = 45e3;
let liveShare = store.get('liveShare', null);   // { to: [group ids], until: ms, at: ms } while sharing
let liveWatch = null, liveFix = null, liveSent = 0, liveSentLL = null, liveDenied = false, liveTimer = null, livePolling = false, livePolled = 0;
const liveCount = new Map(), LIVEPOS = new Map();   // group id -> how many share there (from the posts check); group id -> [{ mid, ts, la, lo, s, c, n }]
const liveL = L.layerGroup();
const liveOn = () => !!liveShare && Date.now() < liveShare.until && liveShare.to.some(i => crewsOn().some(c => c.i === i));
const liveGroups = () => liveShare ? crewsOn().filter(c => liveShare.to.includes(c.i) && !(c.pr && c.ls)) : [];   // v0.30: paused to a friend whose row says "Can't reach …" (every send would fail)
const livePaused = () => liveShare ? crewsOn().filter(c => liveShare.to.includes(c.i) && c.pr && c.ls) : [];
const liveAll = () => {   // everyone sharing in any of your groups, newest first; a buddy who shares with two of your groups shows once
  const now = Date.now(), seen = new Set(), out = [];
  for (const c of crewsOn()) for (const x of LIVEPOS.get(c.i) || []) if (now - x.ts < LIVE_GONE) out.push([c, x]);
  out.sort((a, b) => b[1].ts - a[1].ts);
  return out.filter(([, x]) => { const k = `${x.n}|${x.la.toFixed(3)}|${x.lo.toFixed(3)}`; if (seen.has(k)) return false; seen.add(k); return true; });
};
const liveSpot = (c, x) => ({ n: `📡 ${x.n}`, s: x.n, note: `${c.pr ? 'Friend' : c.n} · ${crewAgo(x.ts)}${x.s != null ? ` · ${x.s < 1 || x.c == null ? 'stopped or drifting' : `${x.s.toFixed(1)} kn toward ${COMPASS[Math.round(x.c / 22.5) % 16]}`}` : ''}` });
function liveOnFix(p) {   // a GPS fix while sharing: your own boat on the map, and maybe a send
  const c = p.coords; liveDenied = false; if (!(c.accuracy <= 500)) return;
  const ll = L.latLng(c.latitude, c.longitude), sog = c.speed != null && c.speed >= 0 ? c.speed * 1.94384 : null, cog = c.heading != null && !Number.isNaN(c.heading) && c.speed > .4 ? c.heading : null;
  liveFix = { ll, sog, cog, acc: c.accuracy, t: Date.now() }; if (c.accuracy < 100) lastFix = { ll, t: Date.now() };
  boatFix('live', ll, c.accuracy, sog, cog, false); liveSend();
}
const liveErr = e => { if (e && e.code === 1) { liveDenied = true; liveWatchOff(); liveUI(); } };
function liveWatchOn() {
  if (liveWatch != null || !liveOn() || document.visibilityState !== 'visible' || !('geolocation' in navigator)) return;
  liveWatch = navigator.geolocation.watchPosition(liveOnFix, liveErr, { enableHighAccuracy: true, maximumAge: 10000, timeout: 60000 });
}
function liveWatchOff() { if (liveWatch != null) { navigator.geolocation.clearWatch(liveWatch); liveWatch = null; } boatDone('live'); }
async function liveSend(force = false) {   // to each group you picked: every minute, or sooner (20 s at the least) after you move 200 m
  if (!liveOn() || !liveFix || document.visibilityState !== 'visible') return;
  const now = Date.now(), f = liveFix;
  if (now - f.t > 5 * 60e3) return;   // an old fix isn't sent as if it were new
  if (!force && (now - liveSent < LIVE_SOONER || (now - liveSent < LIVE_EVERY && liveSentLL && map.distance(liveSentLL, f.ll) < LIVE_MOVE))) return;
  liveSent = now; liveSentLL = f.ll;
  const body = { v: 1, la: +f.ll.lat.toFixed(5), lo: +f.ll.lng.toFixed(5), s: f.sog != null ? +f.sog.toFixed(1) : null, c: f.cog != null ? Math.round(f.cog) : null, a: Math.round(f.acc), n: crewMe() || 'Member' };
  for (const c of liveGroups()) {
    try { await crewReady(c); await crewFetch(`/v1/crews/${c.i}/live`, { method: 'POST', headers: { Authorization: 'Bearer ' + c.m }, body: JSON.stringify(await crewSeal(c, 'live', body)) }); }
    catch (e) {
      if (e.status === 404) { liveStop(true); toast('Live location isn’t on the group server yet. Try again later today.', 5000); return; }
      if (e.status === 401) crewGone(c);   // (429, or no signal: the next fix goes instead)
    }
  }
  liveUI();
}
async function livePoll(all = false) {   // the boats of everyone sharing, for each group whose posts check says someone is (all: every group, when you look)
  if (livePolling || !crewApi() || document.visibilityState !== 'visible' || navigator.onLine === false) return;
  livePolling = true; livePolled = Date.now();
  try {
    for (const c of crewsOn().filter(x => !x.pr || palOk(x))) {
      const mine = liveOn() && liveShare.to.includes(c.i) ? 1 : 0;
      if (!all && (liveCount.get(c.i) || 0) - mine <= 0 && !(LIVEPOS.get(c.i) || []).length) continue;
      try {
        await crewReady(c);
        const r = await crewFetch(`/v1/crews/${c.i}/live`, { headers: { Authorization: 'Bearer ' + c.m } }), out = [], now = +r.now || Date.now();
        for (const x of r.live || []) {
          if (x.mid === c.mid) continue; const d = await crewUnseal(c, 'live', x); if (!d) continue;   // (not made with this group's key: skipped)
          const la = +d.la, lo = +d.lo; if (!Number.isFinite(la) || !Number.isFinite(lo) || Math.abs(la) > 90 || Math.abs(lo) > 180) continue;
          const num = v => v != null && Number.isFinite(+v) ? +v : null;
          out.push({ mid: x.mid, ts: Date.now() - Math.max(0, now - (+x.ts || 0)), la, lo, s: num(d.s), c: num(d.c), n: cleanStr(d.n, 30) || 'Someone' });   // (ages by the server's clock: phones' clocks differ)
        }
        LIVEPOS.set(c.i, out); liveCount.set(c.i, out.length + mine);
      } catch (e) { if (e.status === 401) crewGone(c); else if (e.status === 404) { LIVEPOS.delete(c.i); liveCount.set(c.i, 0); } }
    }
  } finally { livePolling = false; }
  drawLive(); liveUI(); if (liveAll().length) liveTimerOn();
  const cc = $('#crewCard'); if (!cc.hidden && cc.dataset.kind === 'live') liveCard(false);   // the 📡 card on screen: its list too
}
function drawLive() {
  liveL.clearLayers(); const all = liveAll();
  if (!crewApi() || S.crew === false || !all.length) { if (map.hasLayer(liveL)) map.removeLayer(liveL); return; }
  if (!map.hasLayer(liveL)) liveL.addTo(map);
  for (const [c, x] of all) {
    const moving = x.s != null && x.s >= 1 && x.c != null, old = Date.now() - x.ts > LIVE_FADE;
    const icon = L.divIcon({ className: 'livem' + (old ? ' old' : ''), iconSize: null, iconAnchor: [15, 15],
      html: `<svg viewBox="-15 -15 30 30" aria-hidden="true">${moving ? `<path d="M0-12 8 9 0 4-8 9Z" transform="rotate(${Math.round(x.c)})"/>` : '<circle r="6.5"/>'}</svg><span>${esc(x.n)} · ${crewAgoShort(x.ts)}</span>` });
    L.marker([x.la, x.lo], { icon, pane: 'marks', zIndexOffset: 1500, keyboard: false, title: `${x.n} (${c.n}), live` })
      .on('click', e => { L.DomEvent.stopPropagation(e); showReadout(L.latLng(x.la, x.lo), liveSpot(c, x)); }).addTo(liveL);
  }
}
function liveListHtml(withSelf) {   // who's sharing, with distance and bearing from you (from your harbor when the phone has no fix yet)
  const port = SP.ports[S.port], fix = lastFix && Date.now() - lastFix.t < 5 * 60e3, me = fix ? lastFix.ll : port ? L.latLng(port.lat, port.lon) : null, all = liveAll();
  const rows = all.map(([c, x], i) => { const ll = L.latLng(x.la, x.lo);
    return `<li data-li="${i}"><b><i class="ic ic-live" aria-hidden="true"></i> ${esc(x.n)}</b><small>${esc(c.pr ? 'Friend' : c.n)} · ${esc(crewAgo(x.ts))}${me ? ` · ${nmBetween(me, ll).toFixed(1)} nm at ${brg3(bearing(me, ll))}°T${fix ? '' : ` from ${esc(port.n)}`}` : ''}</small><button type="button" class="btn ghost" data-show>Show</button></li>`; });
  if (withSelf && liveOn()) rows.unshift(`<li><b><i class="ic ic-live" aria-hidden="true"></i> You</b><small>to ${esc(liveGroups().map(c => c.n).join(', '))} until ${esc(fmtClock.format(liveShare.until))}</small></li>`);
  return rows.join('');
}
function liveShow(i) { const x = liveAll()[i]; if (!x) return; $('#crewCard').hidden = true; crewView = null; sheet(false); map.setView([x[1].la, x[1].lo], Math.max(map.getZoom(), 12)); showReadout(L.latLng(x[1].la, x[1].lo), liveSpot(x[0], x[1])); }
function liveUI() {   // the 📡 button (out while you share, or while a buddy does, with how many) and the Groups tab's live list
  const b = $('#btnLive'); if (!b) return;
  const can = !!crewApi() && targets().length > 0, on = liveOn(), n = liveAll().length;
  b.hidden = !can; b.classList.toggle('live', on); b.classList.toggle('buddies', !on && n > 0); b.querySelector('em').textContent = n ? String(n) : '';
  b.setAttribute('aria-label', on ? `Sharing your location with ${liveGroups().map(c => c.n).join(', ')}. Tap to see it or stop.` : n ? `${n} from your ${CFG.friends ? 'friends and groups' : 'groups'} sharing where they are. Tap to see them.` : `Share my location with my ${CFG.friends ? 'friends or groups' : 'group'}`);
  $('#liveRow').hidden = !can; const ps = on ? livePaused() : []; setIc($('#liveOpen'), on ? `📡 Sharing until ${fmtClock.format(liveShare.until)}${ps.length ? ` · Paused for ${ps.map(c => c.n).join(', ')}: can’t reach them right now` : ''} · Stop or change` : '📡 Share my location');
  $('#grpLiveBox').hidden = !n && !on; $('#grpLive').innerHTML = liveListHtml(true);
}
function liveCard(ask = true, only = null) {   // ask: also check every group for anyone sharing (you're looking), and redraw when that's back. only: a friend's card's button picks just them (v0.30)
  const to0 = targets();   // v0.30: friends first, then groups
  if (!to0.length) { crewNewCard(); return; }
  if (ask) setTimeout(() => livePoll(true), 0);
  const on = liveOn(), n = liveAll().length, list = `<h3>Live now</h3>${n ? `<ul class="livelist" id="lvList">${liveListHtml(false)}</ul>` : `<p class="fine">Nobody else in your ${CFG.friends ? 'friends and groups' : 'groups'} is sharing right now.</p>`}`;
  let pick = (only ? [only] : (liveShare && liveShare.to) || store.get('crewLast', [])).filter(i => to0.some(c => c.i === i)); if (!pick.length) pick = [to0[0].i];
  const html = on
    ? `${cwHead('<i class="ic ic-live" aria-hidden="true"></i> Sharing your location')}<p>With <b>${esc(liveGroups().map(c => c.n).join(', '))}</b> until <b>${esc(fmtClock.format(liveShare.until))}</b> (${esc(fmtHM((liveShare.until - Date.now()) / 36e5))} left).${liveSent ? ` Last sent ${esc(crewAgo(liveSent))}.` : ' Waiting for GPS…'}</p>
      ${liveDenied ? `<p class="mxrow"><i class="ic ic-mark" aria-hidden="true"></i> Location is off for this app, so nothing is being sent. ${locBtn('live')}</p>` : ''}
      <div class="row"><button type="button" class="btn big" id="lvStop">Stop sharing</button></div>
      <p class="fine">Sent only while this app is open on your screen. It’s scrambled on your phone like a post, and the server keeps only your newest position, in memory, for 20 minutes.</p>${list}`
    : `${cwHead('<i class="ic ic-live" aria-hidden="true"></i> Share my location')}<p>Your buddies see your boat on their map, with your name and the way you’re heading, while this app is open on your screen.</p>
      ${to0.length > 1 ? `<p class="lf">Share with</p><div class="chips" id="lvWhich" role="group" aria-label="Share with">${to0.map(c => `<button type="button" data-g="${esc(c.i)}" aria-pressed="${pick.includes(c.i)}"${pick.includes(c.i) ? ' class="on"' : ''}>${emo(esc(crewLabel(c)))}</button>`).join('')}</div>` : `<p>With <b>${emo(esc(crewLabel(to0[0])))}</b></p>`}
      <p class="lf">For</p><div class="chips" id="lvFor" role="group" aria-label="For how long"><button type="button" data-h="1" aria-pressed="false">1 hour</button><button type="button" data-h="4" class="on" aria-pressed="true">4 hours</button><button type="button" data-h="12" aria-pressed="false">All day (12 h)</button></div>${meField()}
      <div class="row"><button type="button" class="btn big" id="lvGo">Start sharing</button></div>
      <p class="fine">Only ${CFG.friends ? 'the friends and groups you pick see' : 'phones in the groups you pick see'} it. It’s scrambled on your phone before it leaves, like a post, and the server keeps only your newest position, in memory, for 20 minutes. It stops by itself when the time’s up; <i class="ic ic-live" aria-hidden="true"></i> on the map stops it sooner.</p>${list}`;
  crewCard(html, el => {
    const which = el.querySelector('#lvWhich'), fr = el.querySelector('#lvFor');
    if (which) which.onclick = e => { const b = e.target.closest('button[data-g]'); if (!b) return; const v = !b.classList.contains('on'); b.classList.toggle('on', v); b.setAttribute('aria-pressed', v); };
    if (fr) fr.onclick = e => { const b = e.target.closest('button[data-h]'); if (!b) return; fr.querySelectorAll('button').forEach(x => { x.classList.toggle('on', x === b); x.setAttribute('aria-pressed', x === b); }); };
    const go = el.querySelector('#lvGo');
    if (go) go.onclick = () => {
      if (!takeMe(el)) return;
      const to = which ? [...which.querySelectorAll('button.on')].map(b => crews.find(c => c.i === b.dataset.g)).filter(Boolean) : [to0[0]];
      if (!to.length) { toast(to0.some(c => c.pr) ? 'Pick at least one friend or group to share with.' : 'Pick at least one group to share with.'); return; }
      liveStart(to, +(fr.querySelector('button.on') || { dataset: { h: 4 } }).dataset.h || 4); liveCard(false);
    };
    const st = el.querySelector('#lvStop'); if (st) st.onclick = () => { liveStop(); toast('📡 Stopped sharing your location.'); liveCard(false); };
    const ls = el.querySelector('#lvList'); if (ls) ls.onclick = e => { const li = e.target.closest('li[data-li]'); if (li && e.target.closest('[data-show]')) liveShow(+li.dataset.li); };
  }, 'live');
}
function liveStart(to, hours) {
  if (!('geolocation' in navigator)) { toast('This browser can’t share its position.'); return; }
  liveShare = { to: to.map(c => c.i), until: Date.now() + Math.min(12, Math.max(.25, hours)) * 36e5, at: Date.now() }; store.set('liveShare', liveShare);
  liveSent = 0; liveSentLL = null; liveDenied = false; liveFix = null; liveWatchOn(); liveTimerOn(); liveUI();
  toast(`📡 Sharing your location with ${to.length > 1 && !to.some(c => c.pr) ? `${to.length} groups` : toWords(to)} until ${fmtClock.format(liveShare.until)}.`, 5000);
}
function liveStop(quiet) {   // quiet: nothing to tell the server (it doesn't know this phone any more, or doesn't do live location)
  const gs = liveGroups(); liveShare = null; store.set('liveShare', null); liveWatchOff(); liveSent = 0; liveSentLL = null; liveFix = null; liveUI();
  if (!quiet) for (const c of gs) if (c.m) crewFetch(`/v1/crews/${c.i}/live`, { method: 'POST', headers: { Authorization: 'Bearer ' + c.m }, body: JSON.stringify({ stop: true }) }).catch(() => {});
}
function liveDrop(c) { if (!liveShare || !liveShare.to.includes(c.i)) return; liveShare.to = liveShare.to.filter(i => i !== c.i); if (!liveShare.to.length) liveStop(true); else { store.set('liveShare', liveShare); liveUI(); } }   // left or removed from a group you share with
const liveTimerOn = () => { if (!liveTimer) liveTimer = setInterval(liveTick, 15e3); };
function liveTick() {   // every 15 s while you share or someone in your groups does: the time limit, a send when standing still, their boats
  const vis = document.visibilityState === 'visible';
  if (liveShare && Date.now() >= liveShare.until) { liveStop(); toast('📡 Stopped sharing your location: the time you picked is up.', 5000); }
  else if (liveOn() && vis) {
    if (liveWatch == null && !liveDenied) liveWatchOn();
    if (!liveFix || Date.now() - liveFix.t > 50e3) navigator.geolocation.getCurrentPosition(liveOnFix, liveErr, { enableHighAccuracy: true, maximumAge: 20000, timeout: 20000 });   // standing still: some phones stop reporting
    else if (Date.now() - liveSent >= LIVE_EVERY) liveSend(true);
  }
  const others = [...liveCount.entries()].some(([i, k]) => k - (liveOn() && liveShare.to.includes(i) ? 1 : 0) > 0) || liveAll().length > 0;
  if (vis && others && Date.now() - livePolled >= LIVE_POLL) livePoll(); else { drawLive(); liveUI(); }   // (ages move on and old fixes fade)
  if (!liveShare && !others) { clearInterval(liveTimer); liveTimer = null; }
}
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState !== 'visible') { liveWatchOff(); return; }   // a page in the background can't send: the watch starts again when it's back
  if (liveShare) { if (Date.now() >= liveShare.until) liveTick(); else { liveWatchOn(); liveTimerOn(); } }
});
$('#btnLive').onclick = () => liveCard();
$('#liveOpen').onclick = () => liveCard();
$('#grpLive').onclick = e => { const li = e.target.closest('li[data-li]'); if (li && e.target.closest('[data-show]')) liveShow(+li.dataset.li); };
window.addEventListener('hashchange', checkCrewLink);

// ---------- group chat (v0.23): text messages in each code group, scrambled like posts, deleted after 14 days ----------
// A message is scrambled on the phone with the group's key (bound to "chat:" and the group's id, so a post can't pass for one);
// the server keeps it 14 days, apart from the posts (server/src/index.js "chat"). With 2 days left a message shows ⏳ and the day
// it goes; Keep puts a copy on this phone that no deletion touches. Notifications (below) bring new ones while the app is closed.
const CHAT_DAYS = 14, CHAT_WARN_DAYS = 2, CHAT_LEN = 500, CHAT_POLL = 15e3, CHAT_QUIET = 60e3, CHAT_KEEP = 200;   // v0.23.1: 200 a group (was 600), every 60 s when quiet
const chatCl = new Map();   // group id -> when its newest message came (the posts check says), so chat is fetched only when there's news
let chatSkew = 0;   // the server's clock minus this phone's (each chat check says), so ⏳ and the 14 days follow the server, not a wrong phone clock
const srvNow = () => Date.now() + chatSkew;
const crewChat = id => (store.get('crewChat', {})[id] || []);
function setCrewChat(id, list) { const all = store.get('crewChat', {}); if (list) all[id] = list; else delete all[id]; return store.set('crewChat', all); }
const crewKept = id => (store.get('crewKept', {})[id] || []);
function setCrewKept(id, list) { const all = store.get('crewKept', {}); if (list && list.length) all[id] = list; else delete all[id]; return keep('crewKept', all); }   // keep(): a full phone says so
const chatSeenAt = id => store.get('chatSeen', {})[id] || 0;
function chatSeenNow(id) { const s = store.get('chatSeen', {}); s[id] = Math.max(s[id] || 0, chatNewest(id)); store.set('chatSeen', s); }   // the newest message seen, in the server's time (v0.23.1)
const chatNew = c => crewChat(c.i).filter(m => m.ts > chatSeenAt(c.i) && !crewMine(m.id)).length;
const chatNewest = id => crewChat(id).reduce((m, x) => Math.max(m, x.ts), 0);
// v0.30: g, a code group's invite a friend sent inside your chat with them ("start a group from friends"): { i, k, j, n } as in its link.
// Its x is the invite in words with the link, so a phone from before v0.30 (which keeps only x) shows a message it can read and copy.
const cleanInvite = g => (g && typeof g === 'object' && CREW_ID.test(g.i || '') && CREW_KEY.test(g.k || '') && (g.j == null || CREW_KEY.test(g.j)) ? { i: g.i, k: g.k, ...(g.j ? { j: g.j } : {}), n: cleanStr(g.n, 40) || 'Fishing group' } : null);
const cleanChat = (d, p) => ({ id: String(p.id), ts: +p.ts, by: cleanStr(d.by, 30) || 'Someone', x: cleanStr(d.x, CHAT_LEN), ...(/^[\w-]{16}$/.test(p.m || '') ? { m: p.m } : {}), ...(cleanInvite(d.g) ? { g: cleanInvite(d.g) } : {}) });   // m: who sent it, as the server knows them
const chatEnd = m => m.ts + CHAT_DAYS * 864e5, chatGoing = (m, now = srvNow()) => chatEnd(m) - now < CHAT_WARN_DAYS * 864e5;
// the sender's name as the group's member list has it (the server says which member sent each message), so nobody can write under
// someone else's name; the name inside the message only stands in until the list has loaded
const chatNames = new Map();   // group id -> Map(member id -> name)
const chatName = (c, m) => (m.m && chatNames.get(c.i) && chatNames.get(c.i).get(m.m)) || m.by;
async function chatNamesLoad(c, fresh) { try { if (fresh) crewMemMemo.delete(c.i); const ms = await crewMembers(c); chatNames.set(c.i, new Map(ms.map(x => [x.mid, x.n || 'Someone']))); return true; } catch (e) { return false; } }   // fresh: someone not on the list we had
const fmtYMD = new Intl.DateTimeFormat('en-CA', { timeZone: TZ }), fmtMDay = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: TZ });
const dayGap = ts => Math.round((Date.parse(fmtYMD.format(ts)) - Date.parse(fmtYMD.format(Date.now()))) / 864e5);   // 0 today, 1 tomorrow, -1 yesterday
const chatWhen = ts => { const d = dayGap(ts); return `${d === 0 ? '' : d === -1 ? 'Yesterday ' : d > -7 ? fmtWkd.format(ts) + ' ' : fmtMDay.format(ts) + ', '}${fmtClock.format(ts)}`; };
const chatDay = ts => { const d = dayGap(ts - chatSkew); return d <= 0 ? 'today' : d === 1 ? 'tomorrow' : fmtWkd.format(ts - chatSkew); };
async function chatSync(c, full = false) {   // new messages, and the deleted ones dropped (every check lists them: v0.23.1); returns those new here
  await crewReady(c);
  const rt = await crewKeys(c), old = crewChat(c.i), seen = new Set(old.map(m => m.id)), got = [], gone = new Set();
  let since = full ? 0 : chatNewest(c.i), j = null;
  for (let page = 0; page < 12; page++) {
    j = await crewFetch(`/v1/crews/${c.i}/chat?since=${since}`, { headers: { Authorization: 'Bearer ' + rt.tok } });
    if (typeof j.now === 'number') chatSkew = j.now - Date.now();
    for (const id of Array.isArray(j.gone) ? j.gone : []) gone.add(String(id));
    for (const p of j.chat || []) { since = Math.max(since, +p.ts || 0); const d = await crewUnseal(c, 'chat', p); if (d && typeof d.x === 'string') got.push(cleanChat(d, p)); }   // not made with this group's key: skipped
    if (!j.chat || j.chat.length < 200) break;
  }
  if (got.some(m => m.m && !(chatNames.get(c.i) || new Map()).has(m.m))) await chatNamesLoad(c, true);   // someone new: the member list, fresh
  const cut = srvNow() - CHAT_DAYS * 864e5;
  setCrewChat(c.i, (full ? got : old.concat(got.filter(m => !seen.has(m.id)))).filter(m => m.ts >= cut && !gone.has(m.id)).sort((a, b) => a.ts - b.ts).slice(-CHAT_KEEP));
  return got.filter(m => !seen.has(m.id) && !gone.has(m.id));
}
async function chatSend(c, x, g = null) {   // g (v0.30): a group's invite, sent to a friend
  await crewReady(c);
  const rt = await crewKeys(c), del = randB64u(24), sealed = await crewSeal(c, 'chat', { v: 1, x, by: crewMe(), ...(g ? { g } : {}) });
  const r = await crewFetch(`/v1/crews/${c.i}/chat`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.tok }, body: JSON.stringify({ ...sealed, del: toHex(await sha256(del)) }) });
  const dels = store.get('crewDel', {}); dels[r.id] = del; store.set('crewDel', dels);
  setCrewChat(c.i, crewChat(c.i).concat([{ id: r.id, ts: r.ts, by: crewMe() || 'Me', x, ...(g ? { g } : {}) }]).sort((a, b) => a.ts - b.ts).slice(-CHAT_KEEP));
  chatCl.set(c.i, Math.max(chatCl.get(c.i) || 0, r.ts));
}
async function chatDelete(c, id) {   // their own message (its delete token), or any message when they lead the group
  const dels = store.get('crewDel', {}), del = dels[id]; if (!del && !crewLeads(c)) return;
  const rt = await crewKeys(c);
  await crewFetch(`/v1/crews/${c.i}/chat/${id}`, { method: 'DELETE', headers: { Authorization: 'Bearer ' + rt.tok, ...(del ? { 'X-Delete-Token': del } : {}) } });
  if (del) { delete dels[id]; store.set('crewDel', dels); }
  setCrewChat(c.i, crewChat(c.i).filter(m => m.id !== id));
}
// ----- the chat card -----
let chatView = null, chatTimer = null;
const chatOn = () => !!chatView && !$('#crewCard').hidden && $('#crewCard').dataset.kind === 'chat';
function chatLi(c, m, keptIds, now) {
  const mine = crewMine(m.id), going = chatGoing(m, now);
  const inv = m.g ? `<p><i class="ic ic-mail" aria-hidden="true"></i> ${mine ? 'You invited them to' : 'An invite to'} the code group “${esc(m.g.n)}”</p>${mine ? '' : crews.some(x => x.i === m.g.i) ? '<p class="fine">✓ You’re in it</p>' : '<div class="cwb"><button type="button" class="btn" data-gjoin>Join</button></div>'}` : '';   // v0.30
  return `<li data-c="${esc(m.id)}" class="${mine ? 'me' : ''}${going ? ' going' : ''}"><div class="chm"><b>${esc(mine ? 'You' : chatName(c, m))}</b> <small>${esc(chatWhen(m.ts - chatSkew))}</small></div>${inv || `<p>${esc(m.x)}</p>`}
    <div class="chb">${going ? `<span class="chgo"><i class="ic ic-hourglass" aria-hidden="true"></i> goes ${esc(chatDay(chatEnd(m)))}</span>` : ''}${keptIds.has(m.id) ? '<span class="chkd"><i class="ic ic-keep" aria-hidden="true"></i> Kept</span>' : '<button type="button" class="linkbtn" data-keep><i class="ic ic-keep" aria-hidden="true"></i> Keep</button>'}${mine || (crewLeads(c) && !c.pr) ? '<button type="button" class="linkbtn" data-cdel>Delete</button>' : ''}</div></li>`;
}
const chatScroller = () => { const el = $('#crewCard'); return (el && el.closest('#hgrp')) || el; };   // review, Dec 14: inside the Groups page the page scrolls, not the card
function chatPaint(c) {   // the messages and the kept ones; the box you type in is left alone
  const el = $('#crewCard'); if (!chatOn() || chatView !== c.i) return;
  const now = srvNow(), list = crewChat(c.i).filter(m => chatEnd(m) > now), kept = crewKept(c.i), keptIds = new Set(kept.map(k => k.id)), going = list.filter(m => chatGoing(m, now)).length;
  const box = el.querySelector('#chList'), sc = chatScroller(), atEnd = sc.scrollHeight - sc.scrollTop - sc.clientHeight < 80;
  el.querySelector('#chGoing').innerHTML = going ? `<i class="ic ic-hourglass" aria-hidden="true"></i> <b>${going} message${going === 1 ? '' : 's'}</b> ${going === 1 ? 'goes' : 'go'} in the next 2 days. Tap <i class="ic ic-keep" aria-hidden="true"></i> Keep on any you want to save.` : '';
  el.querySelector('#chGoing').hidden = !going;
  box.innerHTML = list.length ? list.map(m => chatLi(c, m, keptIds, now)).join('') : `<li class="cwnone">No messages yet. ${c.pr ? `Say hi to ${esc(c.n || 'your friend')}.` : 'Say something to the group.'}</li>`;
  const kb = el.querySelector('#chKept'); kb.hidden = !kept.length;
  if (kept.length) { el.querySelector('#chKeptN').textContent = ` (${kept.length})`; el.querySelector('#chKeptList').innerHTML = kept.slice().sort((a, b) => a.ts - b.ts).map(k => `<li data-k="${esc(k.id)}"><div class="chm"><b>${esc(k.by)}</b> <small>${esc(chatWhen(k.ts - chatSkew))}</small></div><p>${esc(k.x)}</p><div class="chb"><button type="button" class="linkbtn" data-unkeep>Remove from this phone</button></div></li>`).join(''); }
  el.querySelector('#chPush').innerHTML = pushRowHtml(c);
  if (atEnd) sc.scrollTop = sc.scrollHeight;
}
function crewChatOpen(id) {
  const c = crews.find(x => x.i === id); if (!c || (c.pr && !CFG.friends)) return;
  crewView = null; chatView = id; chatSeenNow(id);
  const ended = c.pr && c.gone;   // v0.30: a friendship that ended: its saved chat, to read, until it's cleared
  crewCard(`<div class="lf-head chhead"><button type="button" class="linkbtn chback" id="chBack" aria-label="${c.pr ? 'Back to your friend' : 'Back to the group'}">‹ ${c.pr ? 'Friend' : 'Group'}</button><strong><i class="ic ic-chat" aria-hidden="true"></i> ${esc(c.n || 'Friend')}</strong><button class="x" type="button" data-cx aria-label="Close">×</button></div>
    <p class="fine chnote">Messages are deleted after 14 days. <i class="ic ic-hourglass" aria-hidden="true"></i> marks the ones with 2 days left; <i class="ic ic-keep" aria-hidden="true"></i> Keep saves a copy on this phone. Scrambled on your phone before they leave it, like posts.</p>
    <p class="chgoing" id="chGoing" hidden></p><ul class="chlist" id="chList"></ul>
    <details class="chkept" id="chKept" hidden><summary><i class="ic ic-keep" aria-hidden="true"></i> Kept on this phone<span id="chKeptN"></span></summary><ul class="chlist" id="chKeptList"></ul></details>
    <div id="chPush"></div>${ended ? `<p class="chsend chended">${esc(friendsCall('endedNote', c) || 'No longer friends.')}</p>` : `${meField()}
    <div class="chsend"><input class="txt" id="chText" maxlength="${CHAT_LEN}" enterkeyhint="send" autocomplete="off" placeholder="Message ${esc(c.n)}" aria-label="Message"><button type="button" class="btn" id="chGo">Send</button></div>`}`, el => {
    el.querySelector('#chBack').onclick = () => { chatStop(); crewOpen(id); };
    const send = async () => {
      const f = el.querySelector('#chText'), x = f.value.trim().slice(0, CHAT_LEN), b = el.querySelector('#chGo'); if (!x || b.disabled) return;
      if (!takeMe(el)) return; const nm = el.querySelector('#cwMe'); if (nm) nm.closest('label').remove();
      b.disabled = true; b.textContent = 'Sending…';
      try { await chatSend(c, x); f.value = ''; chatSeenNow(id); chatPaint(c); const sc = chatScroller(); sc.scrollTop = sc.scrollHeight; renderCrews(); }
      catch (e) {
        if (e.status === 401) { crewGone(c); if (c.pr && c.gone) { if (chatView === id) crewChatOpen(id); return; } }   // v0.30: the friendship ended: friends.js said so; the chat shows it ended (no Send)
        toast(e.status === 429 ? 'The group is busy: try again in a few minutes.' : 'Couldn’t send. Check your signal and try again: your message is still there.', 5000); }
      finally { b.disabled = false; b.textContent = 'Send'; }
    };
    if (!ended) el.querySelector('#chGo').onclick = send;
    if (!ended) el.querySelector('#chText').onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } };
    el.onclick = async e => {
      if (!chatOn()) return;
      const pb = e.target.closest('[data-push]');
      if (pb) { const v = pb.dataset.push; pb.disabled = true; if (v === 'on') await pushTurnOn(); else await pushMute(c, v === 'mute'); chatPaint(c); return; }
      const li = e.target.closest('li[data-c]'), m = li && crewChat(id).find(x => x.id === li.dataset.c);
      if (m && m.g && e.target.closest('[data-gjoin]')) { if (crewMe()) crewJoinGo(m.g); else crewJoinCard(m.g); return; }   // v0.30: an invite from a friend
      if (m && e.target.closest('[data-keep]')) { if (setCrewKept(id, crewKept(id).filter(k => k.id !== m.id).concat([{ id: m.id, ts: m.ts, by: crewMine(m.id) ? (crewMe() || 'Me') : chatName(c, m), x: m.x, at: Date.now() }]).slice(-200))) { chatPaint(c); toast('📌 Kept on this phone, and in your backups. It stays after the chat deletes the message.', 4500); } return; }
      if (m && e.target.closest('[data-cdel]')) { const b = e.target.closest('[data-cdel]');
        if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = 'Tap again to delete for everyone'; setTimeout(() => { if (b.isConnected) { b.dataset.armed = ''; b.textContent = 'Delete'; } }, 5000); return; }
        try { await chatDelete(c, m.id); chatPaint(c); renderCrews(); toast('Deleted from the chat. Anyone who already saw it, got a notification or kept it may still have it.', 6000); } catch (err) { toast('Couldn’t delete it right now.'); } return; }
      const k = e.target.closest('li[data-k]');
      if (k && e.target.closest('[data-unkeep]')) { setCrewKept(id, crewKept(id).filter(x => x.id !== k.dataset.k)); chatPaint(c); }
    };
  }, 'chat');
  chatPaint(c); const sc = chatScroller(); sc.scrollTop = sc.scrollHeight;
  Promise.all([chatSync(c), chatNamesLoad(c)]).then(() => { if (chatView === id) { chatSeenNow(id); chatPaint(c); renderCrews(); } }).catch(e => { if (e.status === 401) crewGone(c); });
  chatLastNew = Date.now(); clearTimeout(chatTimer); chatTimer = setTimeout(chatTick, CHAT_POLL);
}
let chatLastNew = 0;
function chatStop() { clearTimeout(chatTimer); chatTimer = null; chatView = null; }
async function chatTick() {   // while a chat is open on screen: every 15 s while messages are coming in, every 60 s when it's been quiet 2 minutes
  if (!chatOn()) { chatStop(); return; }
  const c = crews.find(x => x.i === chatView); if (!c) { chatStop(); return; }
  if (document.visibilityState === 'visible' && navigator.onLine) {
    try { const before = crewChat(c.i).length, got = await chatSync(c); if (got.length) chatLastNew = Date.now(); if (got.length || crewChat(c.i).length !== before) { chatSeenNow(c.i); chatPaint(c); renderCrews(); } }
    catch (e) { if (e.status === 401) crewGone(c); }
  }
  if (chatOn()) { clearTimeout(chatTimer); chatTimer = setTimeout(chatTick, Date.now() - chatLastNew < 120e3 ? CHAT_POLL : CHAT_QUIET); }
}

// ---------- notifications (v0.23): a buzz for new chat messages and hot bites, with Saltwater Dashboard closed ----------
// Turned on once per phone (a tap: browsers only ask from one). The phone's push address goes to each of its groups, except the
// ones it mutes; the server pushes the group's message still scrambled, and the service worker (sw.js) unscrambles it with the
// group's key, which this page leaves for it in the "sfc-push" cache (same phone, same site). On an iPhone, web pages can do this
// only once added to the Home Screen (iOS 16.4 or later); inside the App Store wrapper it's not offered (that needs Apple's own).
const pushCan = () => !NATIVE && !!crewApi() && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window;
const iosTab = () => !NATIVE && IOS && !HOME_APP && !('PushManager' in window);   // Safari: notifications only from the Home Screen app
const iosOld = () => !NATIVE && IOS && HOME_APP && !('PushManager' in window);    // a Home Screen app on iOS before 16.4
const IOS_STEPS = 'On an iPhone, notifications come only from the Home Screen copy of Saltwater Dashboard, which starts empty. 1) Here in Safari: <i class="ic ic-settings" aria-hidden="true"></i> › <b>Back up everything</b>. 2) Tap Share › <b>Add to Home Screen</b>. 3) Open Saltwater Dashboard from that icon: <i class="ic ic-settings" aria-hidden="true"></i> › <b>Restore a backup</b>, then turn on notifications there (iOS 16.4 or later).';
const pushIsOn = () => pushCan() && store.get('pushOn', false) === true && Notification.permission === 'granted';
const b64Url = s => String(s || '').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const subOut = s => { const j = s.toJSON(); return { endpoint: j.endpoint, p: b64Url(j.keys && j.keys.p256dh), a: b64Url(j.keys && j.keys.auth) }; };
const subHash = async ep => toHex(await sha256(ep)).slice(0, 16);   // this device's address, as each group knows it (v0.23.1: a member may have 3 devices)
const swReg = () => Promise.race([navigator.serviceWorker.ready, new Promise((ok, no) => setTimeout(() => no(new Error('no service worker')), 8000))]);
let pushKeyMem = null, pushPrepP = null;
// The server's key and the service worker, fetched before the tap that turns notifications on: Safari on an iPhone lets a page
// subscribe only right after a tap, so nothing slow may sit between the tap and the subscribe. Started when a chat or Settings opens.
function pushPrep() {
  if (!pushCan()) return Promise.reject(new Error('no push'));
  if (!pushPrepP) pushPrepP = Promise.all([swReg(), pushKeyMem || crewFetch('/v1/push/key').then(j => j.key)]).then(([reg, key]) => { pushKeyMem = key; return reg; });
  pushPrepP.catch(() => { pushPrepP = null; });   // offline: try again next time
  return pushPrepP;
}
async function pushSub(make) {   // this phone's push subscription, made with the server's key (an old one made with another key is dropped)
  const reg = await pushPrep();
  let sub = await reg.pushManager.getSubscription();
  const k = sub && sub.options && sub.options.applicationServerKey;
  if (sub && k && bytesB64u(new Uint8Array(k)) !== pushKeyMem) { await sub.unsubscribe().catch(() => {}); sub = null; }
  if (!sub && make) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64uBytes(pushKeyMem) });
  return sub;
}
async function pushSync(sub) {   // each group learns this device's address, or that it's off or muted here; only what changed is sent.
  // Returns the groups that couldn't be told (no signal): they're tried again with the next check, and the app says so.
  const reg = store.get('pushReg', {}), mute = store.get('pushMute', {}), want = sub ? subOut(sub) : null, failed = [];
  for (const c of crewsOn().slice()) {   // (v0.30: with Friends off, pairs are left as they are)
    const on = !!want && !mute[c.i] && !c.gone;
    try {
      if (on && reg[c.i] !== want.endpoint) { await crewReady(c); const rt = await crewKeys(c); await crewFetch(`/v1/crews/${c.i}/push`, { method: 'POST', headers: { Authorization: 'Bearer ' + rt.tok }, body: JSON.stringify({ sub: want }) }); reg[c.i] = want.endpoint; }
      else if (!on && reg[c.i]) { const rt = await crewKeys(c); await crewFetch(`/v1/crews/${c.i}/push?h=${await subHash(reg[c.i])}`, { method: 'DELETE', headers: { Authorization: 'Bearer ' + rt.tok } }); delete reg[c.i]; }   // just this device's
    } catch (e) { if (e.status === 401) crewGone(c); else failed.push(c); }
    store.set('pushReg', reg);
  }
  for (const i of Object.keys(reg)) if (!crews.some(c => c.i === i)) delete reg[i];
  store.set('pushReg', reg);
  return failed;
}
async function pushBook() {   // for the service worker to show who said what: each group's key, name and members' names; only groups that notify
  // here (not muted, not gone), and whether to show the words at all; gone when notifications are off. sw.js never serves it to a page.
  if (!('caches' in window)) return;
  try {
    const cache = await caches.open('sfc-push'), mute = store.get('pushMute', {});
    if (!pushIsOn()) { await cache.delete('push.json'); return; }
    // v0.30: f: 1 marks a friend (n is then their name), so the notification reads "Bennett: …" and not as a group's
    const g = Object.fromEntries(crewsOn().filter(c => !mute[c.i] && !c.gone).map(c => [c.i, { k: c.k, n: c.n, ...(c.pr ? { f: 1 } : {}), ...(chatNames.get(c.i) ? { ms: Object.fromEntries(chatNames.get(c.i)) } : {}) }]));
    await cache.put('push.json', new Response(JSON.stringify({ v: 2, w: store.get('pushWords', true) !== false, g }), { headers: { 'Content-Type': 'application/json' } }));
  } catch (e) { /* storage blocked: notifications say "New message" without the words */ }
}
async function pushTurnOn() {
  if (!pushCan()) { toast(iosOld() ? 'Notifications need iOS 16.4 or later: update this iPhone, then turn them on here.' : iosTab() ? 'On an iPhone, notifications come only from the Home Screen copy of Saltwater Dashboard: back up here first, add Saltwater Dashboard to your Home Screen, restore the backup there, then turn them on.' : 'This browser can’t show notifications.', 8000); return false; }
  const ready = pushPrep(); ready.catch(() => {});   // normally done already (the chat or Settings started it)
  let perm = Notification.permission;
  if (perm === 'default') perm = await Notification.requestPermission();   // first thing after the tap
  if (perm !== 'granted') { toast(perm === 'denied' ? 'Notifications are blocked for Saltwater Dashboard in this phone’s settings. Allow them there, then turn them on here.' : 'Notifications are still off.', 7000); return false; }
  try { await ready; const sub = await pushSub(true); store.set('pushOn', true); store.set('pushLost', false); store.set('pushRegAt', Date.now()); const failed = await pushSync(sub); await pushBook();
    toast(failed.length ? `🔔 Notifications on. ${failed.length === 1 ? `“${failed[0].n}” finds` : `${failed.length} groups find`} out when you have signal.` : crews.length ? '🔔 Notifications on: new messages and hot bites from your groups.' : '🔔 Notifications on. Join or restore your groups and they’ll come from them.', 5500); return true; }
  catch (e) { store.set('pushOn', false); toast('Couldn’t turn on notifications right now. Check your signal and try again.', 5000); return false; }
}
async function pushTurnOff() {
  store.set('pushOn', false);
  try { await pushSync(null); const reg = await swReg(), sub = await reg.pushManager.getSubscription(); if (sub) await sub.unsubscribe(); } catch (e) { /* offline: each group drops it when the push service says it's gone */ }
  await pushBook(); toast('🔕 Notifications off on this phone.');
}
async function pushMute(c, mute) {
  const m = store.get('pushMute', {}); if (mute) m[c.i] = 1; else delete m[c.i]; store.set('pushMute', m);
  let failed = [c]; try { failed = await pushSync(await pushSub(false)); await pushBook(); } catch (e) { /* no signal: below */ }
  const here = !failed.some(x => x.i === c.i);
  toast(mute ? (here ? `🔕 No notifications from “${c.n}” on this phone.` : `🔕 Muted here. “${c.n}” finds out when you have signal, so a buzz may still come until then.`)
    : (here ? `🔔 Notifications from “${c.n}” are on.` : `🔔 On here. “${c.n}” finds out when you have signal.`), 6000);
}
function pushLost(why) {   // notifications stopped without anyone choosing it: said once, and the switch says so until they're back on
  store.set('pushOn', false); if (store.get('pushLost', false)) return; store.set('pushLost', true);
  toast(`🔕 Notifications stopped on this phone${why ? ` (${why})` : ''}. Turn them back on in a group’s chat or ⚙️ Settings.`, 9000);
}
async function pushCheck() {   // with each check of the groups: still allowed, same address, every group told
  if (!store.get('pushOn', false) || !pushCan()) return;
  try {
    if (Notification.permission !== 'granted') { pushLost('turned off in the phone’s settings'); await pushSync(null); await pushBook(); return; }
    if (Date.now() - store.get('pushRegAt', 0) > 7 * 864e5) { store.set('pushReg', {}); store.set('pushRegAt', Date.now()); }   // a weekly refresh, in case a group lost it
    const sub = await pushSub(false);
    if (!sub) { pushLost(''); await pushSync(null); await pushBook(); return; }   // the phone or browser dropped it: a tap turns them back on
    await pushSync(sub); await pushBook();
  } catch (e) { /* offline: next time */ }
}
function pushRowHtml(c) {
  if (!crewApi()) return '';
  if (!pushCan()) return iosOld() ? '<p class="fine chpush"><i class="ic ic-alerts" aria-hidden="true"></i> Notifications need iOS 16.4 or later: update this iPhone.</p>' : iosTab() ? `<p class="fine chpush"><i class="ic ic-alerts" aria-hidden="true"></i> ${IOS_STEPS}</p>` : '';
  if (!pushIsOn()) { pushPrep().catch(() => {}); const lost = store.get('pushLost', false);
    return `<div class="row chpush"><button type="button" class="btn ghost" data-push="on">${lost ? '<i class="ic ic-mute" aria-hidden="true"></i> Notifications stopped · Turn back on' : '<i class="ic ic-alerts" aria-hidden="true"></i> Turn on notifications'}</button></div><p class="fine">A buzz for new messages and hot bites from your ${c.pr ? 'friends and groups' : 'groups'}, even with Saltwater Dashboard closed.</p>`; }
  const muted = !!store.get('pushMute', {})[c.i];
  return `<div class="row chpush"><button type="button" class="btn ghost" data-push="${muted ? 'unmute' : 'mute'}">${muted ? '<i class="ic ic-mute" aria-hidden="true"></i> Muted on this phone · Unmute' : `<i class="ic ic-alerts" aria-hidden="true"></i> Notifications on · Mute this ${c.pr ? 'friend' : 'group'}`}</button></div>`;
}
function setPushUI() {   // Settings › Code groups
  const b = $('#setPush'), n = $('#setPushNote'), w = $('#setPushWords'); if (!b) return;
  w.hidden = !pushIsOn(); w.textContent = store.get('pushWords', true) !== false ? 'On' : 'Off';
  $('#setPushWordsRow').hidden = !pushIsOn();
  if (!pushCan()) { b.hidden = true; n.innerHTML = iosOld() ? 'Notifications need iOS 16.4 or later: update this iPhone, then turn them on here.' : iosTab() ? IOS_STEPS : NATIVE ? 'Notifications come with a later version of the iPhone app.' : 'This browser can’t show notifications.'; return; }
  b.hidden = false; b.disabled = false; const on = pushIsOn(), lost = !on && store.get('pushLost', false); if (!on) pushPrep().catch(() => {});
  setIc(b, on ? '🔕 Turn off' : lost ? '🔔 Turn back on' : '🔔 Turn on'); b.dataset.on = on ? '1' : '';
  n.innerHTML = on ? 'On: a buzz for new messages and hot bites from your groups, even with Saltwater Dashboard closed. Mute a group in its chat.'
    : lost ? 'Notifications stopped on this phone (the phone or browser dropped them). Tap to turn them back on.'
    : !crews.length && HOME_APP ? 'Bring your groups and spots from Safari first: in Safari, <i class="ic ic-settings" aria-hidden="true"></i> › <b>Back up everything</b>; then here, <i class="ic ic-settings" aria-hidden="true"></i> › <b>Restore a backup</b>. Then turn notifications on.'
    : 'A buzz for new messages and hot bites from your groups, even with Saltwater Dashboard closed.';
}
$('#setPushWords').onclick = () => { store.set('pushWords', store.get('pushWords', true) === false); pushBook(); setPushUI(); toast(store.get('pushWords', true) !== false ? 'Notifications show who wrote and what.' : 'Notifications say only “New message” and the group: the words stay in the app.', 5000); };
$('#setPush').onclick = async e => { const b = e.target; b.disabled = true; if (b.dataset.on) await pushTurnOff(); else await pushTurnOn(); setPushUI(); };
// a notification tapped: "#chat=<group>" opens its chat, "#bite=<group>:<post>" the hot bite on the map
async function checkPushLink(h = location.hash) {
  const m = /^#(chat|bite)=([\w-]{22})(?::([\w-]{1,40}))?$/.exec(h || ''); if (!m) return;
  if (location.hash === h) history.replaceState(history.state, '', location.pathname + location.search);
  const c = crewsOn().find(x => x.i === m[2]); if (!c) return;
  // Home (v0.29.1): the section first, so the chat or the bite opens where it can be seen (and counts as read only then)
  // the Groups page (v0.36.8): a notification's chat or card adds no step of its own when it opens the page, so Back returns where you were (v0.29.1);
  // already on the Groups list, it does, so Back is the list again. Stamped right before it opens (review, Dec 14: not before a sync)
  const note = () => { window.sfcNote = { at: Date.now(), wasUp: !!(window.sfcGrpUp && window.sfcGrpUp()) }; };
  if (m[1] === 'chat') { note(); homeHook('show', 'groups'); crewChatOpen(c.i); return; }
  try { await crewSync(c); } catch (e) { /* offline: what's here */ }
  const p = crewPosts(c.i).find(x => x.id === m[3]);
  if (p && p.la != null) { homeHook('show', 'map'); sheet(false); map.setView([p.la, p.lo], Math.max(map.getZoom(), 12)); showReadout(L.latLng(p.la, p.lo), crewSpot(c, p)); } else { note(); homeHook('show', 'groups'); crewOpen(c.i); }
}
window.addEventListener('hashchange', () => checkPushLink());
if ('serviceWorker' in navigator) navigator.serviceWorker.addEventListener('message', e => {   // from sw.js: a push came in (check now), or a notification was tapped
  const d = e.data || {};
  if (d.sfc === 'open' && typeof d.url === 'string') { try { checkPushLink(new URL(d.url).hash); } catch (err) { /* not ours */ } }
  else if (d.sfc === 'push') { crewPoll(); if (chatView) chatTick(); }
  else if (d.sfc === 'subchange') pushCheck();
});

// ---------- load ----------
async function load() {
  try {
    const [a, b] = await Promise.all([fetch('data/app.json', { cache: 'no-cache' }).then(chartFrom), fetch('data/spots.json').then(r => r.json())]);
    D = a; SP = b; G = D.grid; creditWater();
    temp = withBaja(sampler(unpack(D.temp15 || D.temp), 100)); depth = sampler(unpack(D.depth), 1, -1);
    if (D.chl) { chlNow = sampler(unpack(D.chl.now), 1000); chlAge = unpack(D.chl.age); } else if (S.ov === 'chl') S.ov = 'temp';   // v0.18.4: no water colour in this build: a saved Water color view falls back to temperature
    if (S.port >= SP.ports.length) S.port = 0;
    // north to south; each option's value stays its place in spots.json, so a harbor saved before v0.18.2 keeps its meaning
    const opts = SP.ports.map((p, i) => i).sort((a, b) => SP.ports[b].lat - SP.ports[a].lat).map(i => `<option value="${i}">${esc(SP.ports[i].n)}</option>`).join('');
    $('#port').innerHTML = opts; $('#port2').innerHTML = opts;
    $('#planPort').innerHTML = opts; $('#planPort').value = S.port;
    $('#port').value = $('#port2').value = S.port;
    buildLines(); buildMarkers(); buildBuoyTags(); drawMarks(); drawSaved(); renderSpots(); renderToday(); computeRange(); apply(); water.redraw(); drawBorder();
    loadTides(); loadCurrents(); loadNow(); loadForecast(); loadAlerts(); loadCatches(); loadWind(); loadBait(); loadLandings(); loadStorms(); if (bajaWanted()) loadBaja(); if (wxLiveOn()) loadLive(); loadMpa(); loadStruct(); loadPipes(); loadBlocks().then(drawBlocks); loadPlaces(); loadRock(); loadUsgs();
    document.body.dataset.ready = '1'; homeHook('ready');
  } catch (e) {
    console.error(e); $('#stamp').textContent = 'Couldn’t load today’s data';
    toast('Couldn’t load today’s data. The chart and bottom relief still work.', 5000); apply(); drawMarks(); homeHook('ready');
  }
  if (NATIVE) mirrorCheck();
  planInit();
  setTimeout(() => { bkLast(); bkNudge(); }, 9000);   // after the log has loaded
}
// fresh data while the app stays open (NOAA data is rebuilt every 2 hours)
let lastRefresh = Date.now();
async function refreshData() {
  if (!D) { await load(); return { fresh: !!D, ok: !!D }; }   // v0.18.4: the first load failed: try it again (this used to answer "Up to date")
  lastRefresh = Date.now(); let fresh = false, ok = true;
  try {
    const r = await fetch('data/app.json', { cache: 'no-cache' });
    if (r.headers.get('X-SFC-Saved') != null) ok = false;   // the offline copy answered (no signal, or too slow): don't call it up to date
    const a = await chartFrom(r);
    if (a && D && a.built !== D.built) {
      if (playT) { clearInterval(playT); playT = null; } NOWD = null; dayIdx = null; HIST = null; histP = null;   // a new build: back to today, history reloads on demand
      D = a; G = D.grid; creditWater(); temp = withBaja(sampler(unpack(D.temp15 || D.temp), 100)); depth = sampler(unpack(D.depth), 1, -1);
      chlNow = null; chlAge = null; if (D.chl) { chlNow = sampler(unpack(D.chl.now), 1000); chlAge = unpack(D.chl.age); } else if (S.ov === 'chl') S.ov = 'temp';   // v0.18.4: no water colour in this build: a saved Water color view falls back to temperature
      buildLines(); buildMarkers(); buildBuoyTags(); renderSpots(); renderToday(); computeRange(); water.redraw(); legend(); fresh = true;
    }
    dayUI(); spotsNote();   // also with the same chart: once it's checked, the lines that said it couldn't be are written again
  } catch (e) { ok = false; /* offline: keep what we have */ }
  await Promise.all([loadNow(), loadCurrents(), loadAlerts(), loadWind(), loadBait(), loadLandings(), loadStorms(), BJ ? loadBaja(true) : null]);
  return { fresh, ok };
}
// ↻ Refresh: everything new, right now. Home-screen apps have no reload button, and boats come back into signal after hours away.
// Gets the newest temps, buoys, currents, warnings, forecasts and live wind, sends saved feedback, and installs a newer app if there is one.
let refreshing = null;
function refreshAll() {
  if (refreshing) return refreshing;
  const btns = $$('[data-refresh]'); btns.forEach(b => b.classList.add('spin'));
  refreshing = (async () => {
    if (navigator.onLine === false) { toast('No signal. Showing what’s saved on your phone.', 4000); return; }
    toast('Refreshing…', 0); const t0 = Date.now();
    const [{ fresh, ok }, newApp] = await Promise.all([refreshData(), swCheck(), loadMarine(true), loadLive(true), loadForecast(true), loadTides()]);
    if (!ok) { toast('Couldn’t reach the server. Showing what’s saved on your phone. Try again in a minute.', 5000); return; }
    fbFlush(); tidePrefetch(); crewPoll(true);
    if (newApp) { toast('Getting the newest version of the app…', 6000); return; }   // it reloads itself when ready
    // fixes-data (Dec 14): the build names its day when it isn't today's, and only what loaded this time is "checked just now"
    // (loadAlerts, loadForecast and loadWind keep what they had when they fail, so each records when it last got through)
    const bt = D ? new Date(D.built.replace(/(T\d\d:\d\d)Z$/, '$1:00Z')) : null, cur = curWhen();
    const built = bt && Number.isFinite(+bt) ? (laDay(bt) !== laDay(new Date()) ? fmtWkd.format(bt) + ' ' : '') + fmtClock.format(bt) : '';
    const did = [], miss = [], and = a => a.length < 2 ? a.join('') : `${a.slice(0, -1).join(', ')} and ${a[a.length - 1]}`;
    (alertsAt >= t0 && !alertsFailed ? did : miss).push('warnings'); (fcOkAt >= t0 ? did : miss).push('forecasts'); (windOkAt >= t0 ? did : miss).push('wind');
    const chk = (did.length ? ` ${and(did).replace(/^./, x => x.toUpperCase())} checked just now.` : '') + (miss.length ? ` Couldn’t check ${and(miss)} just now.` : '');
    toast(`${fresh ? 'Updated ✓ New temps' : 'Temps'} from the ${built} update${fresh ? '' : ' (new ones about every hour)'}`
      + `${cur ? `. Radar grids · ${cur}` : ''}.${chk}`, 7000);
  })().catch(() => toast('Couldn’t refresh everything. Try again in a minute.', 4000)).finally(() => { refreshing = null; btns.forEach(b => b.classList.remove('spin')); });
  return refreshing;
}
$$('[data-refresh]').forEach(b => b.onclick = () => refreshAll());
// warnings every 10 minutes; live wind too when it's on screen
// Local redraw only. A cached grid can expire on an open screen without another download.
let displayedRadar = '';
function refreshRadarAge() {
  if (document.hidden || !D) return;
  const signature = radarSignature() + (fcAhead() ? frameTime(fcAhead()) : '');
  if (signature !== displayedRadar) {
    displayedRadar = signature;
    renderCurrent(); homeHook('draw'); renderSpots(); refreshTappedCurrent();
    if (map.hasLayer(curL)) curL.redraw();
    curPickUI(); legend();
  }
  const look = tempsLook(), said = look ? look.words + look.why + (colorLook() || {}).days : '';   // midnight, or a signal lost or back: every screen says the new age at once
  if (said !== displayedLook) { displayedLook = said; paintStamp(); dayUI(); spotsNote(); }
  refreshPlanWarnings();
  const change = ALERTS.map(a=>[endUnverified(a,Date.now()),warningOld(a,Date.now())]);
  const state = JSON.stringify(change);
  if (state!==displayedAlertState) {
    displayedAlertState=state;
    renderAlerts();
    homeHook('draw');
  }
}
let displayedAlertState = '', displayedLook = '';
for (const e of ['online', 'offline']) window.addEventListener(e, () => refreshRadarAge());
setInterval(refreshRadarAge, 30000);
document.addEventListener('visibilitychange', refreshRadarAge);
setInterval(() => { if (document.visibilityState !== 'visible') return; loadAlerts(); if (wxLiveOn() || !$('#p-today').hidden) loadLive(true); }, 10 * 60000);
setInterval(() => { if (document.visibilityState === 'visible' && D) refreshData(); }, 30 * 60000);
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible' && D && Date.now() - lastRefresh > 20 * 60000) refreshData(); });
// a track that was recording when the app closed is saved, not lost
const live = store.get('trackLive', null);
if (live && live.pts && live.pts.length >= 2) { saveTrack({ start: live.start, pts: live.pts, dist: live.dist || 0 }); if (!keepFailed) { store.set('trackLive', null); setTimeout(() => toast('Saved an unfinished track to Mine.', 4000), 1500); } }   // v0.18.4: kept for next time if the phone was too full
// ---------- feedback: ideas and bug reports, straight to the developer ----------
// Sent through Web3Forms (CFG.feedbackKey). With no key, Send hands the message to the phone's share menu instead.
// Out past the signal, a message waits on the phone and sends itself when there's a connection again.
const FB_URL = 'https://api.web3forms.com/submit';
const FB_KINDS = { bug: 'Something’s wrong', idea: 'Idea', fish: 'Fishing tip or missing spot', like: 'I like it' };
let fbKind = null, fbFlushing = false;
function fbDevice() {
  const ua = navigator.userAgent, touchMac = /Macintosh/.test(ua) && navigator.maxTouchPoints > 1;
  const dev = /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) || touchMac ? 'iPad' : /Android/.test(ua) ? 'Android' : /Mac OS X/.test(ua) ? 'Mac' : /Windows/.test(ua) ? 'Windows' : /Linux|CrOS/.test(ua) ? 'Linux' : 'other';
  const ver = (ua.match(/OS (\d+)_(\d+)/) || []).slice(1).join('.') || (ua.match(/Android ([\d.]+)/) || [])[1] || '';
  const how = NATIVE ? 'iPhone app' : matchMedia('(display-mode: standalone)').matches || navigator.standalone ? 'home-screen app'
    : /Edg\//.test(ua) ? 'Edge' : /CriOS|Chrome\//.test(ua) ? 'Chrome' : /FxiOS|Firefox\//.test(ua) ? 'Firefox' : /Safari\//.test(ua) ? 'Safari' : 'browser';
  return `${dev}${ver ? ' ' + ver : ''}, ${how}`;
}
function fbContext() {
  const mode = { chart: 'Chart', gray: 'Bottom', sat: 'Satellite', temps: 'Temps', wind: 'Wind' }[S.mode] || S.mode, onTab = ($('.tabs button.on') || {}).textContent;
  return { app_version: VERSION, device: `${fbDevice()}, ${innerWidth}×${innerHeight}`,
    screen: `${mode} map${sheetEl.dataset.state !== 'closed' && onTab ? `, ${onTab} tab open` : ''}`,
    data: (D ? `built ${D.built}` : 'not loaded') + (navigator.onLine === false ? ', offline' : '') };
}
function fbInfo() {
  const waiting = store.get('fbQueue', []).length;
  $('#fbInfo').innerHTML = esc(`Sent with it: app version ${VERSION}, your phone (${fbDevice()}) and which screen you were on`
      + '. Never your position, where your map is, your spots or your catches.')
    + (CFG.feedbackKey ? '' : '<br>Send opens your share menu: text or email it to whoever sent you the app.')
    + (waiting ? `<br>${waiting} earlier message${waiting > 1 ? 's are' : ' is'} waiting for a connection.` : '');
}
function fbOpen() {
  fbKind = null; $$('#fbKind button').forEach(b => b.classList.remove('on'));
  $('#fbText').value = (store.get('fbDraft', null) || {}).text || ''; $('#fbWho').value = store.get('fbWho', '');
  $('#fbSend').disabled = false; fbInfo(); $('#fbForm').hidden = false;
}
function fbClose(sent) { if (sent) { store.set('fbDraft', null); $('#fbText').value = ''; } $('#fbForm').hidden = true; $('#fbSend').disabled = false; }
async function fbPost(item) {
  if (navigator.onLine === false) return 'offline';
  const { id, ...fields } = item, ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 15000);
  const body = { access_key: CFG.feedbackKey, subject: `Saltwater Dashboard: ${item.kind}${item.from ? ' from ' + item.from : ''}`, from_name: 'Saltwater Dashboard app', ...fields };
  if (/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(item.from)) body.replyto = item.from;   // an email address: reply straight from the inbox
  try {
    const r = await fetch(FB_URL, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, body: JSON.stringify(body), signal: ctl.signal });
    const j = await r.json().catch(() => ({}));
    return r.ok && j.success !== false ? 'sent' : 'failed';
  } catch (e) { return navigator.onLine === false ? 'offline' : 'failed'; } finally { clearTimeout(t); }
}
async function fbFlush() {   // send messages saved while offline
  if (fbFlushing || !CFG.feedbackKey || navigator.onLine === false || !store.get('fbQueue', []).length) return;
  fbFlushing = true; const sent = new Set();
  for (const it of store.get('fbQueue', [])) if (await fbPost(it) === 'sent') sent.add(it.id);
  const left = store.get('fbQueue', []).filter(it => !sent.has(it.id)); store.set('fbQueue', left.length ? left : null); fbFlushing = false;
  if (sent.size) toast(`Sent ${sent.size} saved feedback message${sent.size > 1 ? 's' : ''}. Thanks!`);
}
async function fbSend() {
  const text = $('#fbText').value.trim();
  if (!text) { toast('Type a few words first'); return; }
  const who = $('#fbWho').value.trim(); store.set('fbWho', who || null);
  const kind = FB_KINDS[fbKind] || 'Feedback';
  const item = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), kind, message: text, from: who, ...fbContext(), written: new Date().toISOString() };
  if (!CFG.feedbackKey) {   // no inbox connected: hand it to the phone's share menu
    const msg = `Saltwater Dashboard: ${kind}\n\n${text}\n\n${who ? 'From ' + who + '\n' : ''}App ${VERSION} · ${item.device} · ${item.screen}`;
    try {
      if (NATIVE) { if (!await SFCN.share({ title: 'Saltwater Dashboard feedback', text: msg })) return; }
      else if (navigator.share) await navigator.share({ title: 'Saltwater Dashboard feedback', text: msg });
      else { await navigator.clipboard.writeText(msg); toast('Copied. Paste it in a text or email to whoever sent you the app.', 6000); }
      fbClose(true);
    } catch (e) { /* share menu closed without sending: keep the message */ }
    return;
  }
  $('#fbSend').disabled = true;
  const r = await fbPost(item);
  if (r === 'sent') toast('Thanks! Sent to the developer. 🎣', 4000);
  else { const q = store.get('fbQueue', []); q.push(item); store.set('fbQueue', q.slice(-20));
    toast(r === 'offline' ? 'No signal, so it’s saved. It sends by itself when you’re back in range.' : 'Couldn’t send right now, so it’s saved. It retries by itself.', 6000); }
  fbClose(true);
}
$$('[data-fb]').forEach(b => b.onclick = fbOpen);

// ---------- settings (the ⚙️ up top): everything that isn't a map layer ----------
function setOpen() {
  $('#setKn').value = S.speed || 20; $('#setDash').checked = S.navDash !== false;
  $('#setGroup').hidden = !crewApi(); $('#setMe').value = crewMe(); setPushUI();   // v0.23.1: even with no groups (a new Home Screen app)
  $('#setVer').textContent = `Saltwater Dashboard ${VERSION}${NATIVE ? ' · iPhone app' : HOME_APP ? ' · Home Screen app' : ''}`;
  const c = $('#setCard'); c.hidden = false; c.scrollTop = 0; $('#btnSet').setAttribute('aria-expanded', 'true');
}
function setClose() { $('#setCard').hidden = true; $('#btnSet').setAttribute('aria-expanded', 'false'); homeHook('setClosed'); }
$('#btnSet').onclick = () => { if ($('#setCard').hidden) setOpen(); else setClose(); };
$('#setClose').onclick = setClose;
$$('[data-set]').forEach(b => b.onclick = () => { sheet(false); setOpen(); });
$('#setKn').addEventListener('change', e => { if (!setSpeed(parseFloat(e.target.value))) { e.target.value = S.speed || 20; toast('Cruising speed: 3 to 60 knots.'); } else { if (lastPlan || planStatus === 'Working it out…') planRun(); if (navTo) navHud(); } });
$('#setDash').onchange = e => { S.navDash = e.target.checked; save(); if (navTo) navHud(); };
$('#setLoc').onclick = () => { setClose(); locHelp(''); };
$('#setBackup').onclick = () => { setClose(); backupAll(); };
$('#setRestore').onclick = () => { setClose(); pickFile('.json,application/json', restoreFile); };
$('#setNews').onclick = () => { setClose(); newsShow(); };
// ---------- 📏 How accurate is Saltwater Dashboard? (v0.24.0) ----------
// Every 3 hours tools/accuracy_log.py (accuracy.yml) opens the live app, saves what it shows (the temperature map at the buoys,
// the current forecast at 30 fixed radar spots, the NWS wind and seas at the stations) and scores it once the buoys and the
// radar catch up. data/accuracy.json is its summary. Under it, the checks each build runs on itself, which are there from day one.
let ACC = null;
async function accLoad() {
  try { const d = await fetch('data/accuracy.json', { cache: 'no-cache' }).then(r => r.ok ? r.json() : null); if (d && d.v === 1 && d.w) ACC = d; }
  catch (e) { /* offline with no saved copy: keep what this visit already had */ }
  return ACC;
}
const accNum = (x, d) => x != null && Number.isFinite(+x) ? (+x).toFixed(d) : null;
const accDay = t => { const d = new Date(t); return isNaN(d) ? '' : new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: 'America/Los_Angeles' }).format(d); };
function accFc24() {   // the build's own score of the current forecast (re-made for the last 14 days), a day ahead, all zones together
  const sc = FC && FC.score; let n = 0, a = 0;
  if (sc) for (const z of ['near', 'mid', 'outer']) { const c = sc[z] && sc[z]['24']; if (c && Number.isFinite(+c.dir) && +c.n > 0) { n += +c.n; a += +c.dir * +c.n; } }
  return n ? a / n : null;
}
// One percentage per measure, no tables or charts (Kyle, Dec 10): within 1°F / 5 kn / 1 ft, and the current's direction right.
function accHtml(A, loading) {
  const show = Object.assign({ temp: 20, cur: 30, wind: 10, seas: 10 }, A && A.show), tol = Object.assign({ temp: 1, wind: 5, seas: 1 }, A && A.tol), w = A && A.w && A.w['30'];
  const days = A && A.since ? (Date.now() - Date.parse(A.since)) / 864e5 : 0, out = [];
  const got = (x, k, f) => x && +x.n >= show[k] && Number.isFinite(+x[f]) ? +x[f] : null;
  const t = null, cl = got(w && w.cur && w.cur.all && w.cur.all['24'], 'cur', 'dir'), fc = cl == null ? accFc24() : null;
  const v = got(w && w.wind && w.wind.buoy && w.wind.buoy['24'], 'wind', 'in'), s = got(w && w.seas && w.seas['24'], 'seas', 'in');
  const wait = soon => !A ? 'Not available right now' : days < soon ? (soon < 1 ? 'First score in a few hours' : 'First score in about a day') : 'Not enough checks yet';
  const tiles = [['🌡️', 'Water temperature map, near shore', t, `within ${tol.temp}°F at the buoys and shore stations`, 'Accuracy checks are running; results will show here later.'],
    ['🌀', 'Current direction', cl ?? fc, `right a day ahead (uphill or downhill)${cl == null ? ' · from the forecast re-run over the last 2 weeks' : ''}`, wait(1.5)],
    ['💨', 'Wind', v, `within ${tol.wind} kn a day ahead, at the offshore buoys`, wait(1.5)],
    ['🌊', 'Seas', s, `within ${tol.seas} ft a day ahead, at the buoys`, wait(1.5)]];
  if (loading) out.push('<p class="fine">Loading the accuracy log…</p>');
  else if (!A) out.push(`<p class="fine">${navigator.onLine === false ? 'You’re offline, and this phone has no saved copy of the accuracy log yet.' : 'The accuracy log isn’t available right now. Try again in a little while.'}</p>`);
  else if (A.built && Date.now() - Date.parse(A.built) > 2 * 864e5) out.push(`<p class="fine">⚠️ These scores are from ${accDay(A.built)}: the log hasn’t updated since.</p>`);
  const tb = w && w.tempBlend && +w.tempBlend.n > 0 ? w.tempBlend : null;   // checks made while the chart was the blend alone: kept out of the score above
  out.push(`<div class="accg">${tiles.map(([ic, name, p, what, none]) => `<div class="accr"><div class="accp">${p == null ? '—' : Math.round(p) + '%'}</div><div><div class="accn">${ic} ${name}</div><div class="accs">${p == null ? none : what}</div></div></div>`).join('')}</div>`);
  if (tb) out.push(`<p class="fine" id="accBlend">🌡️ Left out of the water temperature checks: ${+tb.n} made while the chart was NASA’s blend alone (NOAA’s sharp map hadn’t downloaded).</p>`);
  out.push(`<p class="fine">Saltwater Dashboard checks itself every 3 hours against the buoys and the radar${A && A.since ? `: ${days >= 29 ? 'these are the last 30 days' : `these are the checks since ${accDay(A.since)}`}` : ''}. Nothing about you is in it.</p>`);
  return out.join('');
}
async function accOpen() {
  const card = $('#accCard'), body = $('#accBody'); body.innerHTML = emo(accHtml(ACC, !ACC)); card.hidden = false; card.scrollTop = 0;
  await accLoad(); if (!card.hidden) body.innerHTML = emo(accHtml(ACC, false));
}
$('#setAcc').onclick = () => { setClose(); accOpen(); };
$('#accClose').onclick = () => { $('#accCard').hidden = true; };
$('#setCard [data-fb]').onclick = () => { setClose(); fbOpen(); };   // (the feedback form opens under Settings otherwise)
$('#setMe').addEventListener('change', e => crewRename(e.target.value));
$('#fbClose').onclick = () => fbClose(false);
$('#fbSend').onclick = fbSend;
$('#fbText').oninput = () => store.set('fbDraft', { text: $('#fbText').value });
$$('#fbKind button').forEach(b => b.onclick = () => { fbKind = fbKind === b.dataset.k ? null : b.dataset.k; $$('#fbKind button').forEach(x => x.classList.toggle('on', x.dataset.k === fbKind)); });
window.addEventListener('online', () => setTimeout(fbFlush, 3000));
document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') fbFlush(); });
setTimeout(fbFlush, 8000); setTimeout(tidePrefetch, 12000);

$('#ver').textContent = VERSION;
if (NATIVE) {   // the iPhone app keeps its own saved copy, so the website's "add to home screen and back up" advice changes
  document.documentElement.classList.add('native');
  $('#backupNote').textContent = 'The iPhone app also keeps a copy of your spots and log in its own files, so they survive iOS clearing storage and come along in your iPhone backup. Backup files are for moving to another phone or a computer. They contain your exact spots, so keep them private.';
}
for (const el of document.querySelectorAll('#cyear, #cyear2')) el.textContent = new Date().getFullYear();   // Copernicus asks for the year of the data in its credit (water color, kelp)
checkShared(); checkCrewLink(); renderCrews(); drawCrew(); setTimeout(() => crewPoll(), 2500); setTimeout(() => checkPushLink(), 1200);
if (liveShare) {   // sharing when the app was last closed: carry on until the time picked, and say so; past it, it's over
  if (liveOn()) { liveWatchOn(); liveTimerOn(); setTimeout(() => toast(`📡 Still sharing your location with ${liveGroups().map(c => `“${c.n}”`).join(', ')} until ${fmtClock.format(liveShare.until)}. Tap 📡 to stop.`, 6000), 3000); }
  else liveStop(true);
}
liveUI();
if (navTo) setTimeout(() => { homeHook('show', 'map'); startNav(L.latLng(navTo.lat, navTo.lon), navTo.name); }, 900);   // keep navigating after the app reopens
window.addEventListener('sfc-test-view', e => map.setView([e.detail.lat, e.detail.lon], e.detail.z, { animate: false }));
try { if (localStorage.getItem('sfc.test') === '1') window.sfcT = { net: () => ({ ...NET }), get PIPES() { return PIPES; }, get pipeDrawn() { return pipeDrawn; }, get STRUCT() { return STRUCT; }, structShown: () => map.hasLayer(structL), pipesShown: () => map.hasLayer(pipeL) && pipeDrawn.length > 0, parseSpots, parseBlock, parseGeo, parseTable, unzipKml, readShots, importAny, fcAt, fcSure, fcGrids, get FC() { return FC; }, curAt, curDesc, kelpL, landL, countsL, DB, loadCatches, renderSpotMatch, landOpen, spotNow: (lat, lon) => spotNow({ lat, lon }), get catches() { return catches; }, screenApply, screenNow, dw: () => DW.stats(), map, depthL, relief, curL, chart, rockL, btHatchL, get S() { return S; }, get marks() { return marks; }, get RFIT() { return RFIT; }, get BOT() { return BOT; },
  plotterFile, splitBot, bottomAt: (la, lo) => bottomAt(L.latLng(la, lo)),
  liveSend, livePoll, liveTick, liveStart: (h = 1) => liveStart(crews, h), get liveShare() { return liveShare; }, set liveUntil(t) { if (liveShare) liveShare.until = t; }, get LIVEPOS() { return LIVEPOS; },
  tellAt: (la, lo) => crewTellCard(L.latLng(la, lo)),
  chat: { open: i => crewChatOpen(i || crews[0].i), list: i => crewChat(i || crews[0].i), kept: i => crewKept(i || crews[0].i), sync: () => crewPoll(), tick: () => chatTick(), pushCheck, pushBook, out: () => groupsOut(), into: d => groupsIn(d), get crews() { return crews; } },
  temp: (la, lo) => (temp ? temp(la, lo) : null), get C() { return C; }, get D() { return D; }, get NOW() { return NOW; }, ver: VERSION, accOpen: () => accOpen(), get BT() { return BT; }, get BC() { return BC; }, bcAt, loadBaja, wxPoint: (la, lo, f) => wxPoint(L.latLng(la, lo), f == null ? wxFrame() : f), get W() { return W; },
  get STORMS() { return STORMS; }, loadStorms, stormHit, get range() { return range; }, bajaTempHere, fetchDepth, keep, dmStr,
  // the numbers a user reads, for tools/test_numbers.py (v0.18.4). Keep these names working when the code is split into modules.
  imp: { parseLine, parseTable, gpx: text => importGpx(new File([text], 'x.gpx', { type: 'application/gpx+xml' })), restore: text => restoreFile(new File([text], 'b.json', { type: 'application/json' })) },
  plan: { pinOff: id => pinsOff.get(id)?.k || '', routeTap: id => { startMeasure(); pinRoute(SP.spots.find(s => s.id === id)); const n = rpts.length; stopMeasure(); return n; }, geaAt: (lat, lon) => inGroundfishArea(L.latLng(lat, lon)), waterAt: (lat, lon) => fishingWater({ll:L.latLng(lat, lon)}), chartWater: id => { const spot = visibleSpots().find(s => s.id === id); return spot && fishingWater({spot, ll:L.latLng(spot.lat, spot.lon)}); }, stamp: () => planStamp, bottom: (la, lo) => { const ll = L.latLng(la, lo); let b = null; try { b = bottomAt(ll); } catch (e) { b = String(e); } return { rock: rockAt(ll), at: b }; }, inBay: (la, lo) => planInBay({ lat: la, lon: lo }), zoneFor: async (la, lo) => { await loadZones(); return planZone(L.latLng(la, lo), portZones()); }, mex: (la, lo) => inMexico(L.latLng(la, lo)), look: () => tempsLook(), fix: o => { planFix = o || null; }, zoneAt: async (la, lo) => { await loadZones(); const k = zoneAt(L.latLng(la, lo)); return k === undefined ? 'not loaded' : k; }, last: () => lastPlan ? { departure: lastPlan.port.n, offshore: lastPlan.searchOffshore, baitLine: lastPlan.baitLine || null, bay: !!lastPlan.bayOnly, lead: lastPlan.lead ? { kind: lastPlan.lead.kind, why: lastPlan.lead.why } : null, pick: lastPlan.pick, with: lastPlan.withFish || '', bite: lastPlan.bite ? { cls: lastPlan.bite.cls, anglers: lastPlan.bite.anglers, trips: lastPlan.bite.trips, days: lastPlan.bite.days } : null, biteWhy: lastPlan.biteWhy || '', backups: (lastPlan.backups || []).map(b => ({ k: b.k, fish: b.s ? b.s.fish : null, n: b.s ? b.s.n : null, lat: b.s ? b.s.lat : null, lon: b.s ? b.s.lon : null })), advs: (lastPlan.advs || []).map(a => ({ event: a.event, covers: a.covers, where: a.where, when: a.when })), adv: (lastPlan.advs || [])[0] ? (a => ({ event: a.event, covers: a.covers, where: a.where, when: a.when }))(lastPlan.advs[0]) : null, verdict: lastPlan.wx ? { cls: lastPlan.wx.cls, txt: lastPlan.wx.txt, nogo: !!lastPlan.wx.nogo } : null, alts: lastPlan.alts, spots: lastPlan.spots.map(s => ({ lf: s.lf || null, yfg: !!s.kb, exc: !!s.kx, str: s.str == null ? null : s.str, bank: s.bank || null, inBay: !!s.inBay, overLand: !!s.overLand, ground: planGround(lastPlan.ctx.F, s), n: s.n, lat: s.lat, lon: s.lon, nm: s.nm, brk: !!s.brk, mine: !!s.mine, known: !!s.kg, art: !!s.art, bk: !!s.bk, sc: s.sc, t: s.t, why: s.why })), miss: lastPlan.miss || [], all: (lastPlan.all || []).map(s => ({ lf: s.lf || null, yfg: !!s.kb, exc: !!s.kx, n: s.n, lat: s.lat, lon: s.lon, str: s.str == null ? null : s.str, bank: s.bank || null, rk: s.rk ? +s.rk.sc.toFixed(3) : null, nm: s.nm, sc: s.sc, t: s.t, brk: !!s.brk, known: !!s.kg, art: !!s.art, bk: !!s.bk, why: s.why })) } : null, landDist: (la, lo) => landDist(L.latLng(la, lo)), fits: (fish, la, lo, txt, mine) => fishHere(FISH[fish], L.latLng(la, lo), txt || '', !!mine), fishWhere: () => Object.fromEntries(Object.entries(FISH).map(([n, F]) => [n, { off: F.off || null, near: F.near || null, need: !!F.need, min: F.min || null, max: F.max || null, floor: F.floor || null }])), rules: { bankF, brkWord, tierF, curLift, curCoast, colorBreak: (a, b) => cbrkOf(a, b), floorFt: (la, lo, txt) => floorFt({ lat: la, lon: lo, txt: txt || '' }), isBank: txt => BANK_RE.test(txt || ''), countFish: () => [...PLAN_COUNT_FISH], on: () => !!CFG.planRules },  charted: async () => { await loadStruct(); return planCharted([]).map(c => ({ n: c.n, lat: c.lat, lon: c.lon, dep: c.dep })); }, struct: () => STRUCT ? STRUCT.items.length : null, fcKey: () => { const p = harborPoint(3); return p ? `fc.${p.lat},${p.lng}` : null; } },
  crew: { poll: () => crewPoll(true), list: () => crews.map(c => ({ i: c.i, n: c.n, gone: c.gone || null })), toast: (fresh, chat) => crewToast(fresh || [], chat || []) },
  num: { formTime: ms => toLocalInput(ms), formMs: v => laInputMs(v), curDesc, ftText, sunTimes, inRing, inSeason2026, fishRule: (name, iso) => { const F = FISH[name]; return F && F.rule ? F.rule(new Date(iso)) : null; }, lobsterRule, tideAt, planWeather, tempF: (la, lo) => temp ? temp(la, lo) : null, tap: (la, lo) => showReadout(L.latLng(la, lo)), cond: (la, lo) => captureConditions(L.latLng(la, lo), Date.now()), tip: k => tipText(k), accHtml: A => accHtml(A, false), depthM: (la, lo) => depth ? depth(la, lo) : null, mpaAt: (la, lo) => { const a = mpaAt(L.latLng(la, lo)); return a ? { name: a.name, noTake: !!a.noTake } : null; },
    fishClosed: (name, iso) => { const F = FISH[name]; return !!(F && F.closed && F.closed(new Date(iso))); }, fish: () => Object.keys(FISH) }, mpaAtT: (la, lo) => mpaAt(L.latLng(la, lo)), get tracksNow() { return tracks; }, mapNow: map, depthLoader: DL }; } catch (e) { /* private mode */ }   // tests only: a look inside
apply(); load();
// ---------- Home (home.js, v0.29): it gets exactly these pieces of the app, and the app hears from it only through homeHook ----------
if (typeof window.sfcHomeStart === 'function') try {
  window.sfcHomeStart({ $, $$, esc, store, CFG, VER_BEFORE, HASH_AT_START, verLess, tab, setSheet, sheetEl, setOpen, setClose, setPort, screenApply, crewApi, grpNew,
    harborAlert, areaBanners, harborWindAlert, stormHit, stormTitle, nearestObs, obsAgeH, fromDir, harborPoint, curAt, curDesc, laDay, laParts, fmtWkd, fmtClock,
    NATIVE, crewChat, crewPosts, crewTitle, crewAgo, crewChatOpen, talks, screenPick, screenChoice, screenTheme, sdStyle, sdPlan, setCover: f => { sdCover = f; }, refreshData, fitRange, curAgeH, CUR_OLD_H, radarGap, observationLabel, tempsDay, tempsLabel, tempsLook, daysOld, tempsBlend, tempsNote: () => !!(D && Array.isArray(D.heads) && D.heads.some(x => /temperature/i.test(String(x)))), lab, planInit, baitHead, landHead, whenTxt, get lastPlan() { return lastPlan; }, get tideData() { return tideData; }, get tideSaved() { return harborTideCached; },
    get S() { return S; }, get SP() { return SP; }, get D() { return D; }, get NOW() { return NOW; }, get C() { return C; }, get temp() { return temp; },
    get SST() { return SST; }, get palNow() { return palNow; }, get crews() { return crews; }, get STORMS() { return STORMS; },
    get alertsAt() { return alertsAt; }, get alertsTried() { return alertsTried; }, get alertsPartial() { return alertDamage || partialAlerts; }, get alertsFailed() { return alertsFailed || alertDamage || partialAlerts; }, harborOthers, fmtStamp,
    // the Log book page (logpage.js, v0.33.0): the catch log read-only, and the app's own ways to log, edit, show and restore
    log: { get catches() { return catches; }, get failed() { return logFailed; }, get hidden() { return !!S.hide; }, get openEntry() { return openEntry; }, get openAsk() { return openAsk; }, on: f => logSubs.push(f),
      photo: id => DB.photo(id), condRows, tideWord, moonBucket, MOON_ICON, fmtStamp, logHere, gps: e => hasPos(e) ? gps(posOf(e)) : '', hasPos,
      edit: id => { const x = catches.find(c => c.id === id); if (x) openForm(posOf(x), 'edit', x); },
      chart: id => { const x = catches.find(c => c.id === id); if (hasPos(x)) { map.setView([x.lat, x.lon], Math.max(map.getZoom(), 13)); sheet(false); } },
      restore: () => pickFile('.json,application/json', restoreFile),
      backupDue: () => bkDue(), lastBackup: () => agoTxt(store.get('lastBackup', 0)), backup: () => backupAll(),
      // v0.36.0, slices 2 to 6: the details' Route, Bring in save out, My spots with Spot match, and the fill-in
      route: id => { const x = catches.find(c => c.id === id); if (!hasPos(x)) return false; sheet(false); startMeasure(); const port = SP.ports[S.port]; if (port) addRoutePt(L.latLng(port.lat, port.lon)); addRoutePt(L.latLng(x.lat, x.lon)); fitTo([[x.lat, x.lon], ...(port ? [[port.lat, port.lon]] : [])]); return true; },
      lastBackupAt: () => store.get('lastBackup', 0), get marks() { return marks; }, get nRoutes() { return routes.length; }, get nTracks() { return tracks.length; },
      csv: () => catchCsv(), gpx: () => plotterSend('gpx'), addSpots: () => $('#mineAdd').onclick(), saveSpot: () => { sheet(false); saveSpotHere(); },
      chartAt: (lat, lon) => { map.setView([lat, lon], Math.max(map.getZoom(), 13)); sheet(false); },
      noBite: (lat, lon) => { openForm(L.latLng(lat, lon), 'spot'); form.obs = true; formUI(); },
      spotMatch: sp => spotMatchRows(sp), SPOT_R, nm: (a, b) => nmBetween(L.latLng(a[0], a[1]), L.latLng(b[0], b[1])),
      fill: () => logFill(), seenText, fmtDay: t => fmtStamp.format(new Date(t)) } });
} catch (e) { console.error(e); try { if (typeof window.sfcHomeOff === 'function') window.sfcHomeOff(); } catch (e2) { console.error(e2); } document.body.classList.remove('homeon'); delete document.body.dataset.sec; for (const el of document.body.children) { el.inert = false; if (el.dataset.atHid) { el.removeAttribute('aria-hidden'); delete el.dataset.atHid; } } $('#home').hidden = $('#ports').hidden = true; window.sfcHome = null; }   // a mistake in Home: the app as it was (the map, the tab bar)
else $('#home').hidden = true;   // home.js didn't load: the same
// ---------- Friends (friends.js, v0.30): it gets exactly these pieces of the app; the app asks it things through friendsCall ----------
// Its own piece (Bennett's rule): CFG.friends = false shows no Friends at all, and a mistake in friends.js leaves the groups working.
if (CFG.friends && crewApi() && typeof window.sfcFriendsStart === 'function') try {
  FR = window.sfcFriendsStart({ $, esc, store, CFG, NATIVE, toast, copy, b64u, unb64u, cleanStr, okNum, CREW_ID, CREW_KEY, PRIV, fmtWkd,
    crewApi, crewCreate, crewJoin, crewSync, crewMembers, crewLeave, crewCard, cwHead, meField, takeMe, crewMe, crewPosts, crewPostHtml, crewMine, crewLeads, crewDelete,
    crewChat, crewKept, setCrewChat, setCrewKept, chatNew, chatSend, crewAgo, crewChatOpen, crewJoinGo, crewJoinCard, crewLink, liveCard, renderCrews, drawCrew, saveCrews, crewSpot,
    pals, palOk, palSure, crewFetch, liveDrop, iosTab, crewEnded, GONE_DAYS, grpTab: () => tab('groups'),
    show: (c, p) => { $('#crewCard').hidden = true; crewView = null; sheet(false); map.setView([p.la, p.lo], Math.max(map.getZoom(), 13)); showReadout(L.latLng(p.la, p.lo), crewSpot(c, p)); },
    save: (c, p) => addSpots([{ name: p.n || `${p.by}’s spot`, lat: p.la, lon: p.lo, type: 'fish' }], c.n || 'your friend'),
    get crews() { return crews; }, set crews(v) { crews = v; }, get crewView() { return crewView; }, set crewView(v) { crewView = v; } });
  renderCrews();
  if (window.sfcT) window.sfcT.friends = FR.test;
} catch (e) { console.error(e); FR = null; const f = $('#friendSec'); if (f) f.hidden = true; }   // a mistake in Friends: the groups as they were
if (window.sfcT) window.sfcT.lr = { baitWhen, baitAsof: b => baitAsof(b).txt, issued: issuedMs, capture: captureConditions, setCur: setCurrents, noCur: () => { C = null; BC = null; } };   // the Dec 15 live review's checks (tools/test_live_review.py)
if (window.sfcT) window.sfcT.v036 = { presetFish: () => ({ ...PRESET_SP }), edit: id => { const e = catches.find(x => x.id === id); if (e) openForm(posOf(e), 'edit', e); }, failLog: v => { logFailed = !!v; },
  windRange, windAlert: () => harborWindAlert(), upcoast };
if (window.sfcT) window.sfcT.short = { at: () => { const b = tapMarker && !$('#readout').hidden && tapMarker.getElement() && tapMarker.getElement().getBoundingClientRect(); return b ? { x: b.left + b.width / 2, y: b.top + b.height / 2 } : null; }, spots: () => SP.spots, open: s => { map.setView([s.lat, s.lon], 10, { animate: false }); showReadout(L.latLng(s.lat, s.lon), s); },
  again: () => rdArgs && showReadout(...rdArgs), fix: (la, lo, ago) => { lastFix = { ll: L.latLng(la, lo), t: Date.now() - ago }; }, dist: () => rdDist(), fresh: () => rdFresh(), mark: m => markSpot(m), tap: (la, lo, spot, buoy) => showReadout(L.latLng(la, lo), spot || null, buoy || null), buoys: () => D.buoys, boat: (la, lo) => boatFix('locate', L.latLng(la, lo), 10, null, null, true), wind: () => W, scrub: i => { wxF = i; } };   // tools/test_short_panel.py
if (window.sfcT) window.sfcT.catchPlace = { reload: loadCatches, fill: () => logFill() };   // tools/test_catch_place.py
frBoot = false; checkCrewLink();   // a friend link the app was opened with
})();
