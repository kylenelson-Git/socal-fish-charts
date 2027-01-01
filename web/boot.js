/* The color style before the first paint (v0.34.0; spec: "Color styles: the requirement"). Loaded first, in <head>, before any style
   sheet: the page's security policy blocks inline scripts, so this is a file. It only reads what app.js stored the last time it applied a
   style (sfc.sd: the style then, and the times it flips next with the style after each), so it holds no rule of its own: the Screen
   setting and its Auto rule live in app.js (screenNow, sdStyle). Missing, unreadable or blocked: Night, the fixed fallback (today's dark
   look), until app.js decides a moment later. It sets data-sd on <html> (home.css colors Home, the pages and the bar from it) and the
   theme color. ON = false here and CFG.styles = false in app.js switch the styles off: then nothing is set and the app is as in v0.33.0. */
(function () {
  'use strict';
  // opened from the icon on an iPhone's Home Screen: app.css gives that page the whole screen and a dark color behind the clock, from the first paint
  if (navigator.standalone === true) document.documentElement.classList.add('iosicon');
  var ON = true;
  var STYLES = { day: 1, night: 1, sun: 1, nv: 1 };
  // the page color of each style: the browser's theme color on Home and the pages (app.js's screenTheme reads this same table)
  var BAR = { day: '#FAF6EE', night: '#0E1519', sun: '#FFFFFF', nv: '#000000' };
  // v0.35.0 (the printmaker look): the map's top bar in each look, the theme color on the map (Night vision: the map's own black, as before)
  var TOP = { day: '#111D22', night: '#0E1519', sun: '#0A0F12' };
  function pick(rec, now) {
    if (!rec || rec.off || !rec.s || !rec.s.length) return rec && rec.off ? null : 'night';
    var s = rec.s[0], t = rec.t || [];
    for (var i = 0; i < t.length; i++) if (now >= t[i] && rec.s[i + 1]) s = rec.s[i + 1];
    return STYLES[s] ? s : 'night';
  }
  function apply(s) {
    var de = document.documentElement;
    if (!s) { de.removeAttribute('data-sd'); return; }
    de.setAttribute('data-sd', s);
    var tc = document.querySelector('meta[name="theme-color"]');
    if (tc && !/=/.test(location.hash)) tc.content = BAR[s];   // (a share link opens the map, which sets its own)
  }
  window.sfcSD = { ON: ON, BAR: BAR, TOP: TOP, STYLES: STYLES, pick: pick, apply: apply };
  if (!ON) return;
  var rec = null;
  try { rec = JSON.parse(localStorage.getItem('sfc.sd')); } catch (e) { rec = null; }
  try { apply(pick(rec, Date.now())); } catch (e) { apply('night'); }
})();
// Right after the first paint: the app's code, every file at once, and the day's chart (data/app.json, the biggest download) beside it. Without this the
// browser asked for the code one file after another, each with its own wait on the signal, and for the chart only once all of it had run.
// CODE is index.html's list of scripts (tools/test_open_fast.py compares them). app.js takes the chart's answer (chartFirst); if it got there first, it asks itself.
// Not in the iPhone app: the code is on the phone, and native.js asks for the chart.
(function () {
  'use strict';
  if (window.Capacitor || !window.requestAnimationFrame || !window.fetch) return;
  var CODE = ['fish.js', 'home.js', 'logpage.js', 'pages.js', 'friends.js', 'native.js', 'vendor/leaflet.js', 'depth.js', 'relief.js', 'drift.js', 'app.js'];
  requestAnimationFrame(function () { requestAnimationFrame(function () {
    if (window.sfcChart !== undefined) return;   // app.js is already running
    try {
      CODE.forEach(function (f) { var l = document.createElement('link'); l.rel = 'preload'; l.as = 'script'; l.href = f; document.head.appendChild(l); });
      var ctl = window.AbortController && new AbortController(), o = { cache: 'no-cache', priority: 'low' }; if (ctl) o.signal = ctl.signal;
      window.sfcChart = fetch('data/app.json', o); window.sfcChart.catch(function () {}); if (ctl) window.sfcChart.stop = function () { ctl.abort(); };   // stop: app.js ends one that has gone quiet (pullWhole)
    } catch (e) { window.sfcChart = undefined; }
    // The first map also waits for public harbors. Match readHarbors' same-origin
    // fetch so the browser can reuse it, with the normal fetch as fallback.
    var ports = document.createElement('link');
    ports.rel = 'preload'; ports.as = 'fetch'; ports.crossOrigin = 'anonymous';
    ports.href = 'data/spots.json'; document.head.appendChild(ports);
  }); });
})();
/* Requirement O6: a part of the app that didn't arrive. This file is the first script and needs no other, so it watches the rest: a script or a style sheet that fails is
   asked for once more by itself, and if it comes, the page opens again with it. If it doesn't, the screen says so, and a tap asks again. The page is only opened again
   once the missing file has come, so a lost signal never swaps the app for the browser's own error page, and by itself only once (sessionStorage), so it can't go round
   and round. An app that broke off half way (files of two releases, left by an older version) counts as a part that didn't load. */
(function () {
  'use strict';
  var ONCE = 'sfc.again', TEXT = 'Part of the app didn\u2019t load. Check your signal and tap to try again.', WAIT = 'Still loading. The signal is weak.';
  var LOOK = { day: ['#FAF6EE', '#111D22', '#9A3F20'], night: ['#1D2B34', '#E8E1D3', '#E58A66'], sun: ['#FFFFFF', '#0A0F12', '#0A0F12'], nv: ['#120400', '#FF2A00', '#E05A00'] };   // home.css's own colors: this must read when home.css is what was lost
  var lost = [], done = false, asking = false, box = null, doc = document;
  function mine(u) { return !!u && u.indexOf(location.origin + '/') === 0; }
  function up() { var v = doc.getElementById('ver'); return !!v && !!v.textContent; }   // app.js ran: it writes its version near its end
  function say(text, tap) {
    if (!box) {
      box = doc.createElement('button'); box.id = 'partLost'; box.type = 'button'; box.setAttribute('role', 'alert'); box.onclick = function () { if (box.getAttribute('data-tap')) ask(true); };
      doc.documentElement.appendChild(box);   // (left of the map's buttons once the map is up; beside <body>: the app makes what is in it untouchable while Home is up)
    }
    var c = LOOK[doc.documentElement.getAttribute('data-sd')] || LOOK.night;
    box.style.cssText = 'position:fixed;z-index:2147483000;left:12px;right:' + (up() ? 76 : 12) + 'px;bottom:calc(84px + env(safe-area-inset-bottom, 0px));margin:0 auto;max-width:480px;min-height:56px;padding:14px 16px;border-radius:10px;'
      + 'font:600 17px/1.35 Barlow,-apple-system,system-ui,sans-serif;text-align:left;-webkit-appearance:none;appearance:none;cursor:' + (tap ? 'pointer' : 'default') + ';background:' + c[0] + ';color:' + c[1] + ';border:2px solid ' + c[2];
    if (tap) box.setAttribute('data-tap', '1'); else box.removeAttribute('data-tap');
    box.textContent = text;
  }
  function hide() { if (box) { box.remove(); box = null; } }
  function flag(v) { try { if (v === undefined) return sessionStorage.getItem(ONCE); if (v) sessionStorage.setItem(ONCE, v); else sessionStorage.removeItem(ONCE); return sessionStorage.getItem(ONCE) === (v || null); } catch (e) { return v === undefined ? '1' : false; } }   // no storage: never by itself, only on a tap
  function pending() {   // the last script the parser reached, never boot.js itself
    var l = doc.scripts, s = l[l.length - 1];
    return s && doc.body && doc.body.contains(s) && mine(s.src) ? s : null;
  }
  function ask(tapped) {   // the missing files once more, whole; then the page again
    if (asking) return; asking = true;
    if (!tapped && !flag('1')) { asking = false; say(TEXT, true); return; }
    if (tapped) say('Trying again\u2026');
    var script = !lost.length && pending(), want = lost.length ? lost.slice() : [script ? script.src : new URL('app.js', location.href).href];
    var ctl = window.AbortController && new AbortController(), options = { cache: 'reload' }, ended = false;
    if (ctl) options.signal = ctl.signal;
    function arrived() { end(false, true); }   // the original ran while the second request was in flight
    function end(ok, original) {
      if (ended) return;
      ended = true; clearTimeout(t); asking = false;
      if (script) script.removeEventListener('load', arrived);
      if (!ok && ctl) ctl.abort();
      if (original || (done && !lost.length && up())) return;
      if (ok) location.reload(); else say(TEXT, true);
    }
    if (!done && script) script.addEventListener('load', arrived);
    var t = setTimeout(function () { end(false); }, 30000);
    Promise.all(want.map(function (u) { return fetch(u, options).then(function (r) { if (!r.ok || (/^text\/html/i.test(r.headers.get('Content-Type') || ''))) throw new Error(r.status); return r.arrayBuffer(); }); })).then(function () { end(true); }, function () { end(false); });
  }
  addEventListener('error', function (e) {
    var t = e.target; if (done || !t || !t.tagName) return;
    var u = t.tagName === 'SCRIPT' ? t.src : t.tagName === 'LINK' && /stylesheet/.test(t.rel) ? t.href : '';
    if (mine(u)) lost.push(u);
  }, true);
  // every script of the page has run or failed: the time to say what is missing
  doc.addEventListener('DOMContentLoaded', function () {
    done = true; clearTimeout(slow); clearTimeout(retry); clearTimeout(stuck);
    if (lost.length || !up()) {
      if (asking) return;   // the retry is still running; it will offer a tap when it can take one
      if (flag()) say(TEXT, true); else ask(false);
    } else { flag(''); hide(); }
  });
  // Without a controlling worker, give a stalled script one more chance before the one-minute offer.
  var retry = setTimeout(function () {
    if (!done && !lost.length && !window.Capacitor && !(sw && sw.controller) && navigator.onLine !== false && !flag() && pending()) ask(false);
  }, 30000);
  var slow = setTimeout(function () { if (!done && !box) say(WAIT); }, 20000), stuck = setTimeout(function () { if (!done && !asking) say(TEXT, true); }, 60000);
  // an update that takes over while this page's files are still coming: the page starts again, so all of them are from one release (app.js does this for a page that is up)
  try { var sw = navigator.serviceWorker; if (sw && sw.controller) sw.addEventListener('controllerchange', function () { if (!done) location.reload(); }); } catch (e) { /* no worker here */ }
})();
