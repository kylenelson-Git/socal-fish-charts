/* The color style before the first paint (v0.34.0; spec: "Color styles: the requirement"). Loaded first, in <head>, before any style
   sheet: the page's security policy blocks inline scripts, so this is a file. It only reads what app.js stored the last time it applied a
   style (sfc.sd: the style then, and the times it flips next with the style after each), so it holds no rule of its own: the Screen
   setting and its Auto rule live in app.js (screenNow, sdStyle). Missing, unreadable or blocked: Night, the fixed fallback (today's dark
   look), until app.js decides a moment later. It sets data-sd on <html> (home.css colors Home, the pages and the bar from it) and the
   theme color. ON = false here and CFG.styles = false in app.js switch the styles off: then nothing is set and the app is as in v0.33.0. */
(function () {
  'use strict';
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
  // Dec 15: Larger text (app.js textApply stores the scale it last set as sfc.ts), before the first paint
  try { var ts = parseFloat(JSON.parse(localStorage.getItem('sfc.ts'))); if (ts > 0 && ts <= 2) document.documentElement.style.setProperty('--ts', String(ts)); } catch (e) { /* Normal */ }
  window.sfcSD = { ON: ON, BAR: BAR, TOP: TOP, STYLES: STYLES, pick: pick, apply: apply };
  if (!ON) return;
  var rec = null;
  try { rec = JSON.parse(localStorage.getItem('sfc.sd')); } catch (e) { rec = null; }
  try { apply(pick(rec, Date.now())); } catch (e) { apply('night'); }
})();
