/* Home (spec: Home screen, approved by Kyle Dec 12; "In the live app (v0.29.0)"). The first screen of every fresh start: the
   name and the home-port button, the big Map tile (today's water temperatures around the port, any marine warning, and the
   one line: wind, waves, water, current, as in Plan's Today), then a tile for each section: Groups, Plan, Log book, Settings.
   Its own piece: it talks to app.js only through homeHook() there and a few of app.js's own functions, a
   mistake here never breaks the map, and CFG.homeScreen = false puts the app back exactly as in v0.28. Each section's tile has its
   own switch too (CFG.homeTiles).

   Addresses: #map, #plan, #log, #groups and #settings (GitHub Pages serves one page). Every fresh start opens Home; a section's
   address opens that section with Home under it, so the back gesture goes Home. Share and notification links (#spots=,
   #crew=, #chat=, #bite=) open the map, as they always have, and their own code reads them.
   The sections live in the bottom panel over the map, each with only its own tabs: Plan = Today and Spots, Log book = Mine
   and Log, Groups alone. Closing a section's panel, or anything that shows a place on the map, leaves the map (Home under it).
   The map has no tab bar: Layers has its own button. Settings is the settings card. Tests: tools/test_home.py. */
// Home is in the page itself (index.html), so it's the first thing painted, before the map's code has even loaded. If that
// code then fails before it can start Home, Home gets out of the way: the app is never stuck behind it.
// (v0.29.1: and nothing under it stays out of reach either)
window.addEventListener('error', () => {
  if (window.sfcHomeUp) return;
  const h = document.getElementById('home'), p = document.getElementById('ports');
  if (h) { h.hidden = true; h.inert = false; } if (p) p.hidden = true;
  if (document.body) for (const el of document.body.children) { el.inert = false; if (el.dataset.atHid) { el.removeAttribute('aria-hidden'); delete el.dataset.atHid; } }
});
window.sfcHomeStart = A => {
  'use strict';
  // what Home uses of app.js: its helpers and functions as they are, and its changing data through getters (A.S, A.SP, ...)
  const { $, $$, esc, store, CFG, VER_BEFORE, HASH_AT_START, verLess, tab, setSheet, sheetEl, setOpen, setClose, setPort, portSet, portKeep, toast, screenApply, crewApi, grpNew,
    harborWindAlert, stormHits, stormTitle, nearestObs, obsAgeH, fromDir, harborPoint, curNow, curDesc, laDay, laParts, fmtWkd, fmtClock,
    NATIVE, crewChat, crewPosts, crewTitle, crewAgo, crewChatOpen, screenPick, screenChoice, screenTheme, sdPlan } = A;
  const convos = () => (A.talks ? A.talks() : A.crews);   // v0.30: the groups and accepted friends (a friend link still waiting isn't one; Friends off: groups only)
  // Keep an existing pre-Home harbor even if Home itself is switched off.
  if (store.get('portSet', null) == null && VER_BEFORE && verLess(VER_BEFORE, '0.29.0')) store.set('portSet', 1);
  const brand = $('#brandHome');
  if (!CFG.homeScreen) { $('#home').hidden = true; return; }   // switched off: the SD mark stays the name (a disabled button), the tab bar stays, nothing below runs

  // ---------- the own-piece rule (v0.29.1, after the red-team review): a mistake in Home puts the app back as it was without Home ----------
  // Everything Home changes outside itself is undone by uninstall(): its listeners go, the buttons it took over get their own
  // handlers back, nothing stays out of reach, and the map with the old tab bar is what's left. Every way into the router runs
  // through guard(), so an exception there uninstalls Home instead of leaving a page that can't be used. app.js calls it too
  // (window.sfcHomeOff) if starting Home throws.
  let dead = false;
  const undo = [];   // what to put back, in the order it was changed
  const brandLabel = brand.getAttribute('aria-label');
  function uninstall() {
    if (dead) return; dead = true;
    const step = f => { try { f(); } catch (e) { console.error(e); } };
    while (undo.length) step(undo.pop());
    step(() => { document.body.classList.remove('homeon'); delete document.body.dataset.sec; });
    step(() => { for (const el of document.body.children) { el.inert = false; if (el.dataset.atHid) { el.removeAttribute('aria-hidden'); delete el.dataset.atHid; } } });   // (Dec 14 review: and the aria-hidden Home gave)
    step(() => { const h = $('#home'); h.hidden = true; h.inert = false; $('#ports').hidden = true; });
    step(() => { brand.disabled = true; brand.setAttribute('aria-label', brandLabel || 'Saltwater Dashboard'); });
    step(() => { window.sfcHome = null; window.sfcHomeUp = false; });
    step(() => screenApply());
  }
  window.sfcHomeOff = uninstall;
  const guard = f => function (...a) { if (dead) return undefined; try { return f.apply(this, a); } catch (e) { console.error(e); uninstall(); return undefined; } };
  const onClick = (el, f) => { if (!el) return; const was = el.onclick; el.onclick = guard(f); undo.push(() => { el.onclick = was; }); };   // (the button's own handler comes back)
  const listen = (t, ev, f) => { const g = guard(f); t.addEventListener(ev, g); undo.push(() => t.removeEventListener(ev, g)); };
  try {   // (starting: a mistake uninstalls, and app.js hears of it)

  const TILES_ON = Object.assign({ groups: true, plan: true, log: true }, CFG.homeTiles || {});
  document.body.classList.add('homeon');
  brand.disabled = false; brand.setAttribute('aria-label', 'Saltwater Dashboard Home');

  // ---------- the home port: asked once, on a phone that never ran the app; phones from before v0.29 keep theirs ----------
  for (const s of ['#port', '#port2']) listen($(s), 'change', e => portKeep(+e.target.value));   // Settings or Plan picks it too
  let dataReady = !!(A.SP && A.SP.ports && A.SP.ports.length), failed = false;   // failed: today's data didn't load (app.js said 'ready' without it)
  let earlyPorts = null;
  const choices = () => dataReady ? A.SP.ports : earlyPorts;
  const port = () => (dataReady ? A.SP.ports[A.S.port] || null : null);

  // ---------- the screens ----------
  const SECS = ['home', 'map', 'plan', 'log', 'groups', 'settings'];
  const SEC_OF_TAB = { today: 'plan', trip: 'plan', spots: 'plan', marks: 'log', log: 'log', groups: 'groups', layers: 'map' };
  const PANEL = { plan: 1, log: 1, groups: 1 };          // sections that are the bottom panel
  const lastTab = { plan: 'today', log: 'marks', groups: 'groups' };
  const isLink = h => /=/.test(h || '');                 // #spots=, #crew=, #chat=, #bite=
  const tileOn = s => !(s in TILES_ON) || (TILES_ON[s] && (s !== 'groups' || !!crewApi()));
  // another site's own pages (app.js, PAGES: none here) are steps inside Settings, each with an address; without them #account and #subscribe are Settings
  const PAGES = A.PAGES || new Map(), named = h => (/^#[a-z]{1,20}$/.test(h || '') && !SECS.includes(h.slice(1)) ? h.slice(1) : null);
  const secOf = h => { const k = String(h || '').replace(/^#/, ''); if (!k) return 'home'; if (named(h) && (PAGES.has(k) || k === 'account' || k === 'subscribe' || (A.SITE && A.SITE.edition))) return 'settings'; return SECS.includes(k) ? (tileOn(k) ? k : 'home') : 'map'; };
  const addr = s => (s === 'home' ? location.pathname + location.search : '#' + s);
  let cur = null, depth = 0, routing = false;
  let PG = null;   // the section pages (pages.js, v0.31.0): null when they're off or a mistake took them out, and then every section is as in v0.29.1
  const quiet = f => { const was = routing; routing = true; try { return f(); } finally { routing = was; } };   // a change the router itself makes, so homeHook doesn't answer it
  const trail = [];   // the screen at each step of this visit's history (trail[depth] is now's), so leaving a section can step back to the map

  const show = guard(function show(s) {
    const from = cur; cur = s; routing = true;
    try {
      if (from === 'map' && s !== 'map') A.pauseMapPlay?.();
      document.body.dataset.sec = s;
      $('#home').hidden = s !== 'home';
      if (s !== 'home') under(false);   // leaving Home: lift its hiding before a page puts its own
      if (s !== 'home') { closePicker(); if (styleMenu && !styleMenu.hidden) styleOpen(false, false); }
      { const c = $('#crewCard'), x = c.querySelector('[data-cx]'); if (((from === 'groups' && s !== 'groups') || (s === 'home' && c.dataset.kind === 'chat')) && !c.hidden && x) x.click(); }   // leaving Groups closes its chat, and Home one that's over the map (from an invite link): it would lie under Home, where nobody reads it and a share would go out with its Stop out of sight. An unanswered invite stays
      if (s !== 'settings' && !$('#setCard').hidden) setClose();
      let paged = false; try { paged = !!(PG && PG.show(s, lastTab[s], from)); } catch (e) { console.error(e); paged = false; }   // a section that is a page draws itself (pages.js); a mistake there leaves the old way
      if (paged) { /* the page, or the old panel for a part that isn't a page yet */ }
      else if (PANEL[s]) { tab(lastTab[s]); setSheet('full'); }
      else if (sheetEl.dataset.state !== 'closed') setSheet('closed');
      if (s === 'settings') setOpen();
      if (s === 'home') under(true);   // after the page's own show (Dec 14 review): leaving a page lifts its hiding, then Home hides what's under it
      const page = !!(PG && PG.covers());
      theme(s === 'home' || page);
      if (s === 'home') { homeShown(); if (from) $('#home .hname').focus({ preventScroll: true }); }   // a screen reader starts at the top of Home
      else if (from === 'home' && !page) brand.focus({ preventScroll: true });
      band();
    } finally { routing = false; }
  });
  // The root's color, set inline (owner's tracker, Dec 12; plans/status/ios-root-band.md): an iPhone Home Screen app paints the strip it
  // leaves under the page (iosGap in app.js) from the root's own color and never sees home.css's html:has() rules, so the same answer
  // is put on <html> itself, from the look's own tokens. The :has() rules stay as the fallback; uninstall() clears it.
  const de = document.documentElement, up = id => { const el = document.getElementById(id); return !!el && !el.hidden; };
  function band() {
    if (dead) return;
    // t: which token, the rule that wins in home.css (most specific first; equal ones, the later rule first), app.css's html { --panel } last.
    // With a style on: the panel up over the map (not Night vision, no page or Home showing; specificity 2,5,3) over the bar (1,3,2),
    // over a page (1,1,2, #hpage/#hlog after #home/#ports), over Night vision or homeon (0,2,2). With none: the map's navy (1,4,2) over a page.
    const b = document.body, sd = de.dataset.sd, on = b.classList.contains('homeon'), sheetUp = sheetEl.dataset.state !== 'closed';
    const pageUp = up('hpage') || up('hlog'), homeUp = up('home') || up('ports'), t = sd
      ? (sd !== 'nv' && on && sheetUp && !pageUp && !homeUp ? '--panel' : b.classList.contains('hbarup') && up('hbar') ? '--pg-bar'
        : pageUp ? '--pg-page' : homeUp ? '--hbg' : sd === 'nv' || on ? '--pg-page' : '--panel')
      : on && (b.dataset.sec === 'map' || b.dataset.sec === 'settings') && !sheetUp ? '--navy'
        : pageUp ? '--pg-page' : homeUp ? '--hbg' : '--panel';
    const c = getComputedStyle(de).getPropertyValue(t).trim();
    de.style.backgroundColor = c;   // ('' if a token is missing: the style sheet's color)
  }
  // a look change (data-sd, the classes on <html>), the panel up or down, the bar, a page or Home showing: whatever changes it, it follows
  // (only <html>, <body> and the elements band() reads, never the whole page: the map's tiles and markers change their classes all the time.
  // #hpage, #hlog and #hbar come later (pages.js, logpage.js): body's own children are watched for them, and each is watched as it comes)
  const BAND_IDS = ['sheet', 'home', 'ports', 'hpage', 'hlog', 'hbar'];
  const bandWatch = () => { for (const id of BAND_IDS) { const el = document.getElementById(id); if (el && el.parentElement === document.body) bandMo.observe(el, { attributes: true, attributeFilter: ['hidden', 'data-state'] }); } };
  const bandMo = new MutationObserver(guard(recs => { if (recs.some(r => r.type === 'childList')) bandWatch(); band(); }));
  bandMo.observe(de, { attributes: true, attributeFilter: ['data-sd', 'class'] });
  bandMo.observe(document.body, { attributes: true, attributeFilter: ['class', 'data-sec'], childList: true });
  bandWatch();
  undo.push(() => { bandMo.disconnect(); de.style.backgroundColor = ''; });
  // While Home is up, the map and everything else under it is out of reach of the keyboard and screen readers (notes, the
  // what's-new card and the night-red tint stay: they show over Home). Only while Home really shows: never anything out of reach otherwise.
  const OVER = new Set(['home', 'ports', 'toast', 'newsCard', 'nightRed', 'hbar', 'hpage', 'logForm', 'savedCard']);   // (hbar and hpage are hidden on Home by the page router; savedCard: Undo for the fish just tapped; logForm: a catch being logged or edited stays on top, so Back never leaves it half typed behind Home)
  // Dec 14 review, item 5: aria-hidden as well as inert, so no screen reader or reading tool can reach the map behind Home
  // (only on elements that didn't already carry their own aria-hidden, and only those are given it back)
  const atHide = (el, on) => { if (on) { if (!el.hasAttribute('aria-hidden')) { el.setAttribute('aria-hidden', 'true'); el.dataset.atHid = '1'; } } else if (el.dataset.atHid) { el.removeAttribute('aria-hidden'); delete el.dataset.atHid; } };
  function under() {
    const off = !dead && cur === 'home' && !$('#home').hidden && document.body.classList.contains('homeon');
    for (const el of document.body.children) if (!OVER.has(el.id) && el.tagName !== 'SCRIPT') { el.inert = off; atHide(el, off); }
  }
  const go = guard(function go(s) {
    if (s === cur) return;
    if (s === 'map' && mapPending()) return;   // fixes-nav: toMap's step back to the map is on its way; a second step would land on the page again
    history.pushState({ sfc: s, d: depth + 1 }, '', addr(s)); depth++; trail.length = depth; trail[depth] = s;
    show(s);
  });
  const replace = guard(function replace(s) { history.replaceState({ sfc: s, d: depth }, '', addr(s)); trail[depth] = s; show(s); });
  /** Kyle, Dec 14, 7:42 AM ("back swipe returns to the list"): a screen inside a section's page (a catch's details, Bring in, save out) is a step of its own,
      so the back gesture closes it and lands on the page's list; the page's own Back button steps back through it the same way (pages.js, logpage.js) */
  const step = guard(function step(sub, id, at) {   // at: an address of its own
    if (!cur || cur === 'home') return false;
    history.pushState({ sfc: cur, d: depth + 1, sub, id: id == null ? null : String(id) }, '', at || addr(cur)); depth++; trail.length = depth; trail[depth] = cur; return true;
  });
  /** a section's panel or Settings closed on its own: back to the map if that's where it was opened from, else the map in its place */
  let afterPop = null;   // what to do once that step back has landed (the browser steps back a moment later)
  let toMapAt = 0;   // fixes-nav (Dec 14): when toMap stepped back to the map; until that step lands, go('map') and toMap do nothing more (one navigation)
  const mapPending = () => !!toMapAt && Date.now() - toMapAt < 2000;   // (2 s: never stuck if the step back never lands)
  const toMap = guard(function toMap(then) {
    if (mapPending()) { if (then) afterPop = then; return; }   // (a second history.back() would step past the map)
    if (depth > 0 && trail[depth - 1] === 'map') { afterPop = then || null; toMapAt = Date.now(); history.back(); }
    else { replace('map'); if (then && !dead) then(); }
  });
  /** a close button: back where the person came from, or Home when there's nothing to go back to */
  const back = guard(function back() { const st = history.state; if (st && st.sfc && st.d > 0) history.back(); else go('home'); });
  // opens one of those pages: over Settings, or over the page it was opened from; one with another place for Back gets that step first
  let want = null;   // the page an address asked for at the start, before the other site's script named its pages
  const onPage = () => { const s = history.state; return cur === 'settings' && s && s.sub === 'page' ? s.id : null; };
  const openPage = guard(function openPage(name) {
    want = null; if (onPage() === name) return; if (cur !== 'settings') go('settings');
    if (!PAGES.has(name) || !(PG && PG.step && PG.owns('settings'))) return;
    if (!onPage()) { const up = []; for (let p = PAGES.get(name); PAGES.has(p) && p !== name && !up.includes(p); p = PAGES.get(p)) up.unshift(p); for (const p of up) step('page', p, '#' + p); }
    step('page', name, '#' + name); PG.step('settings', 'page', name);
  });
  const popped = guard(function popped(hash = location.hash) {
    toMapAt = 0; want = null;
    let st = history.state;
    if (!st || !SECS.includes(st.sfc) || typeof st.d !== 'number') {   // a new step, from a typed or tapped #address or a link: name it, so the back gesture knows it
      st = { sfc: secOf(hash), d: depth + 1, ...(PAGES.has(named(hash)) ? { sub: 'page', id: named(hash) } : {}) }; history.replaceState(st, '', location.href); trail.length = st.d;
    }
    const dir = st.d < depth ? -1 : st.d > depth ? 1 : 0;   // which way this step went
    depth = st.d; trail[depth] = st.sfc;
    if (st.sfc !== cur) show(st.sfc);
    let shown = false;
    if (PG && PG.step && cur === st.sfc) try { shown = !!PG.step(st.sfc, st.sub || null, st.id || null); } catch (e) { console.error(e); }   // the page's own screen for this step (or its list)
    // fixes-nav (Dec 14): a step to a page's screen that can't come back (a Groups chat closed when you left Groups, a catch deleted) is
    // skipped the same way, so Back always shows something new (never the same list twice)
    // Back: one more step back. Forward: there may be nothing beyond (history.go(1) at the end does nothing, and that can't be known),
    // so this step becomes the page's own (its list): what shows is what it says, and Back from it works (review, Dec 15)
    if (st.sub && !shown && dir && cur === st.sfc && !dead) {
      if (dir < 0) { history.go(-1); return; }
      history.replaceState({ sfc: st.sfc, d: st.d }, '', location.href);
      if (PG && PG.step) try { PG.step(st.sfc, null, null); } catch (e) { console.error(e); }
    }
    if (afterPop && !dead) { const f = afterPop; afterPop = null; if (cur === 'map') f(); }
  });
  listen(window, 'popstate', () => popped());
  listen(window, 'hashchange', e => popped(new URL(e.newURL).hash));   // (after a link's own code has cleared the address: the step is named by then, or by the address it came with)

  // what app.js tells Home (homeHook): fresh data, a new port, the panel, tab and Settings changes it makes on its own, and
  // 'show' (v0.29.1): something that didn't start with a tap on Home (a notification, a link) is about to open a card or show a
  // place, so Home brings that section up first ('groups' for a group's chat or card, 'map' for a place on the map)
  window.sfcHome = guard((k, v) => {
    if (k === 'ports' && !dataReady) {
      earlyPorts = v; drawSoon(); askIfNoPort(); return;
    }
    if (k === 'ready') {
      dataReady = !!(A.SP && A.SP.ports && A.SP.ports.length); failed = !dataReady || !A.D;
      if (closeOpen && earlyPorts !== A.SP.ports) { const first = $('#portsClose').hidden; closeOpen(); if (dataReady) pickPort(first); }
      if (cur === 'home') { if (fingerOn()) drawSoon(); else drawStill(); askIfNoPort(); } if (PG) PG.drawSoon(); return;
    }
    if (k === 'draw' || k === 'port') { drawSoon(); if (PG) PG.drawSoon(); return; }
    if (k === 'pages') {   // the other site's script named its pages: the one the address asked for
      const s = history.state, n = want || onPage(); if (cur !== 'settings' || !PAGES.has(n)) return;
      if (want) openPage(n); else if (PG && PG.step) PG.step('settings', 'page', s.id); return;
    }
    if (k === 'open') {
      if (v === 'settings') { if (cur !== 'settings') go('settings'); else if (onPage()) { step(null); if (PG && PG.step) PG.step('settings', null, null); } }
      else if (v === 'map') go('map'); else if (PAGES.has(v)) openPage(v); return;
    }
    if (k === 'title') { if (PG && PG.title) PG.title(v); return; }
    if (k === 'reveal') { if (PG) PG.reveal(v); return; }   // app.js is about to scroll to a part of Plan (All bait reports): a page opens that part's card first
    if (k === 'screen') { paintStyle(); drawSoon(); return; }   // the Screen setting or the hour changed the style (v0.34.0): the switch, and the picture's colors
    if (k === 'tab' && v === 'trip') A.planInit();   // the Trip plan tab: its day buttons, trip length and fish drawn fresh each time it opens (app.js's tab() does this only for Today)
    if (routing) return;
    if (k === 'show') { const s = v === 'groups' && tileOn('groups') ? 'groups' : 'map'; if (cur !== s) go(s); return; }
    if (k === 'tab') {
      const sec = SEC_OF_TAB[v]; if (!sec) return;
      if (sec === 'map') { if (cur !== 'map') go('map'); return; }   // Layers: a panel on the map
      lastTab[sec] = v;
      if (cur !== sec) go(sec);    // the stamp, a catch, a group's message: that section, a step the back gesture undoes
      else if (PG && PG.owns(sec)) quiet(() => PG.show(sec, v, sec));   // a page's own tab (Today, Trip plan, Spots)
      return;
    }
    if (k === 'sheet' && PG && PG.owns(cur)) {   // a section that is a page (pages.js)
      if (v === 'closed') toMap();   // the panel closed, or something showed a place: the map, as with the panel
      else if (PG.covers()) quiet(() => setSheet('closed'));   // an old tab button opened the panel: the page shows that part instead
      return;
    }
    if (k === 'sheet' && v === 'closed' && PANEL[cur]) { toMap(); return; }   // closed, or it showed a place: the map
    if (k === 'setClosed' && cur === 'settings') {   // a Settings button that does something: back where Settings was opened, or the map
      if (depth > 0 && trail[depth - 1] && trail[depth - 1] !== 'home') history.back(); else replace('map');   // (not Home: the card it opened shows over the map)
    }
  });
  undo.push(() => { window.sfcHome = null; });

  // the safety net (v0.29.1): if a card or the readout opens while Home is the screen by any way that didn't ask Home first, Home
  // steps aside to where it shows (Groups for a group's card, Settings for its card, else the map), so nothing is ever open
  // unseen behind Home. The first-visit tips wait on purpose: they're about the map, and show when it's first opened.
  const NET = el => el.id !== 'newsCard' && el.matches('section.card, #readout, #navbar, #anAlarm, #logForm, #fbForm');
  const ONMAP = el => el.matches('#readout, #navbar, #anAlarm');   // what only shows on the map (cards show over a section's page)
  const net = new MutationObserver(guard(recs => {
    const page = !!(PG && PG.covers());
    if (routing || (cur !== 'home' && !page) || (cur === 'home' && $('#home').hidden)) return;
    const el = recs.map(r => r.target).find(t => !t.hidden && (page ? ONMAP(t) : NET(t))); if (!el) return;
    if (page) { go('map'); return; }   // a place shown from a page: the map, where it is
    go(el.id === 'crewCard' && tileOn('groups') ? 'groups' : el.id === 'setCard' ? 'settings' : 'map');
  }));
  for (const el of document.body.children) if (NET(el)) net.observe(el, { attributes: true, attributeFilter: ['hidden'] });
  undo.push(() => net.disconnect());

  // the map's own doors
  onClick(brand, () => go('home'));
  onClick($('#btnAll'), () => {
    $('#optClose').click();
    const open = () => { routing = true; try { tab('layers'); setSheet('half'); } finally { routing = false; } };
    if (cur !== 'map') toMap(open); else open();   // from a section whose panel is up: the map first, then its Layers
  });
  function openToday() { lastTab.plan = 'today'; if (cur === 'plan') tab('today'); else go('plan'); }
  onClick($('#stamp'), e => {
    // Only the warning, storm or unchecked stamp has a headline. A chart date still opens Today.
    if (A.stormTrackNotice?.() || e.currentTarget.querySelector('.sl > b')) openNotices(e);
    else openToday();
  });
  onClick($('#btnSet'), () => { if (cur === 'settings') back(); else go('settings'); });
  onClick($('#setClose'), () => back());
  $$('[data-set]').forEach(b => onClick(b, () => go('settings')));
  $$('[data-grp]').forEach(b => onClick(b, () => go('groups')));

  // Settings › Code groups: the newest message's words on Home's Groups tile, a switch of its own (shown with or without notifications)
  const hwRow = $('#setHomeWordsRow'), hwBtn = $('#setHomeWords');
  const homeWords = () => store.get('homeWords', true) !== false;
  if (hwRow && hwBtn) {
    const paint = () => { hwBtn.textContent = homeWords() ? 'On' : 'Off'; hwBtn.setAttribute('aria-pressed', String(homeWords())); };
    hwRow.hidden = false; paint(); undo.push(() => { hwRow.hidden = true; });
    onClick(hwBtn, () => { store.set('homeWords', !homeWords()); paint(); tilesWas = null; });
  }

  // ---------- Plan reads in the order a trip is planned, with jump buttons that stay on top (Kyle, Dec 12) ----------
  // The parts are app.js's own, moved, never changed; with Home off the Today tab keeps the order it had.
  // v0.29.1 (Kyle): the planner (#planBox, all of it) has its own tab in Plan, Trip plan, between Today and Spots. Not "AI": it
  // works from seasons, rules, the day's water and the forecast. Off with Home or with homeSmart.planOrder: it stays in Today.
  const PARTS = [['Now', '#nowBox'], ['Wind', '#fcBox'], ['Tides', '#p-today .tidebox'], ['Current', '#curBox'], ['Bait', '#baitBox'], ['Counts', '#landBox'], ['Offline', '#boatBox']];
  const SMART = Object.assign({ planOrder: true, chatFirst: true, tileNews: true }, CFG.homeSmart || {});
  if (SMART.planOrder) try { arrangePlan(); } catch (e) { console.error(e); }
  function arrangePlan() {
    const pt = $('#p-today'), head = pt && pt.querySelector('.todayhead'); if (!head) return;
    const was = [...pt.children];   // Today's own order, put back if Home uninstalls
    const nav = document.createElement('nav');
    undo.push(() => { nav.remove(); for (const el of was) pt.appendChild(el); });
    const box = $('#planBox'), todayBtn = $('.tabs [data-tab="today"]');
    if (box && todayBtn) {   // the Trip plan tab: a panel of its own, and its button between Today and Spots
      const panel = document.createElement('div'); panel.className = 'panel'; panel.id = 'p-trip'; panel.hidden = true; pt.after(panel); panel.appendChild(box);
      const b = document.createElement('button'); b.type = 'button'; b.dataset.tab = 'trip'; b.textContent = 'Trip plan'; todayBtn.after(b);
      onClick(b, () => { tab('trip'); if (sheetEl.dataset.state === 'closed') setSheet('half'); });
      undo.push(() => { const on = !panel.hidden; b.remove(); panel.remove(); if (on) tab('today'); });   // (before Today's order comes back, with the planner in it)
    } nav.id = 'planJump'; nav.setAttribute('aria-label', 'Jump to a part of Plan');
    nav.innerHTML = PARTS.map(([label, to]) => `<button type="button" data-to="${to}">${label}</button>`).join('');
    head.after(nav);
    let after = nav;
    for (const sel of ['#headsBox', '#alertBox', '#nowBox', '#fcBox', '#upBox', '.tidebox', '#curBox', '#planBox', '#baitBox', '#landBox', '#boatBox', '#anchorBox']) {
      const el = pt.querySelector(sel); if (el) { after.after(el); after = el; }
    }
    const btns = [...nav.querySelectorAll('button')], part = b => $(b.dataset.to);
    const sync = () => btns.forEach(b => { const el = part(b); b.hidden = !el || el.hidden || getComputedStyle(el).display === 'none'; });   // a button only for a part with something to show
    const mo = new MutationObserver(sync); btns.forEach(b => { const el = part(b); if (el) mo.observe(el, { attributes: true, attributeFilter: ['hidden'] }); }); undo.push(() => mo.disconnect());
    sync();
    const line = () => nav.getBoundingClientRect().bottom + 14;   // a part counts as reached once its top is under the buttons
    const mark = () => { let on = null; for (const b of btns) { if (b.hidden) continue; if (part(b).getBoundingClientRect().top <= line()) on = b; } btns.forEach(b => b.classList.toggle('on', b === on)); };
    let raf = 0; pt.addEventListener('scroll', () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; mark(); }); }, { passive: true });
    nav.onclick = e => {
      const b = e.target.closest('button'), el = b && part(b); if (!el) return;
      const top = el.getBoundingClientRect().top - pt.getBoundingClientRect().top + pt.scrollTop - nav.offsetHeight - 2;
      pt.scrollTo({ top, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
      const br = b.getBoundingClientRect(), nr = nav.getBoundingClientRect();   // keep the tapped button in view in its own row (scrollIntoView would stop the panel's scroll)
      if (br.left < nr.left + 14) nav.scrollLeft -= nr.left + 14 - br.left; else if (br.right > nr.right - 14) nav.scrollLeft += br.right - (nr.right - 14);
    };
  }

  // the address bar's color: app.js decides it in one place (screenTheme), Home only says whether it covers the map (v0.34.0)
  function theme(home) { try { if (screenTheme) screenTheme(!!home); else screenApply(); } catch (e) { console.error(e); } }
  if (A.setCover) { A.setCover(() => !dead && (cur === 'home' || !!(PG && PG.covers()))); undo.push(() => A.setCover(() => false)); }

  // ---------- the color styles' quick switch (v0.34.0; spec: Color styles: the requirement): one tap opens five rows, one more picks.
  // It never cycles (Night vision without a bright flash on the way), and it changes the app's one Screen setting, so the map changes too.
  const styleBtn = $('#styleBtn'), styleMenu = $('#styleMenu'), SDN = { auto: 'Auto', day: 'Day', sun: 'Bright sun', night: 'Night', nv: 'Night vision' };
  const styleOn = () => !!(CFG.styles && styleBtn && styleMenu && screenPick && document.documentElement.dataset.sd);
  function paintStyle() {
    if (!styleOn()) return;
    const c = screenChoice(), now = document.documentElement.dataset.sd, icon = styleMenu.querySelector(`[data-sd-pick="${c}"] svg`);
    if (icon) styleBtn.querySelector('svg').innerHTML = icon.innerHTML;
    styleBtn.setAttribute('aria-label', `Screen style: ${SDN[c]}${c === 'auto' ? `, ${SDN[now] || ''} now` : ''}. Change it`);
    for (const b of styleMenu.querySelectorAll('[data-sd-pick]')) b.setAttribute('aria-pressed', String(b.dataset.sdPick === c));
    let words = `Day until dark, then ${A.S && A.S.nightRed ? 'Night vision' : 'Night'}`;   // what Auto means right now, in words, so nobody is surprised at dusk
    try { const pl = sdPlan(Date.now(), true); if (pl.s[1]) words = `${SDN[pl.s[0]]} now, ${SDN[pl.s[1]]} ${pl.s[1] === 'day' ? 'at first light' : 'after dark'}`; } catch (e) { /* the plain words */ }
    const d = styleMenu.querySelector('[data-sd-pick="auto"] .hsmd'); if (d && d.textContent !== words) d.textContent = words;
  }
  function styleOpen(on, back) {
    if (!styleMenu) return;
    styleMenu.hidden = !on; if (styleBtn) styleBtn.setAttribute('aria-expanded', String(on));
    if (on) { paintStyle(); const b = styleMenu.querySelector('[aria-pressed="true"]'); if (b && matchMedia('(hover: none)').matches === false) b.focus({ preventScroll: true }); }
    else if (back && styleBtn) styleBtn.focus({ preventScroll: true });
  }
  if (styleOn()) {
    paintStyle();
    onClick(styleBtn, () => styleOpen(styleMenu.hidden, true));
    onClick(styleMenu, e => { const b = e.target.closest('[data-sd-pick]'); if (!b) return; styleOpen(false, true); screenPick(b.dataset.sdPick); paintStyle(); });
    listen(document, 'keydown', e => { if (e.key === 'Escape' && !styleMenu.hidden) { e.preventDefault(); styleOpen(false, true); } });
    listen(document, 'pointerdown', e => { if (!styleMenu.hidden && !styleMenu.contains(e.target) && !styleBtn.contains(e.target)) styleOpen(false, false); });
    undo.push(() => { styleMenu.hidden = true; });
  }

  // ---------- Home ----------
  const ICON = {
    groups: '<circle cx="9" cy="8" r="3.2"/><path d="M3 19c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><circle cx="17" cy="9" r="2.6"/><path d="M16 13.6c2.9.2 5 2.2 5 5"/>',
    plan: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    log: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    settings: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  };
  // Kyle's sketch: Map on top, then Groups and Plan, then Log book and Settings
  // Groups says what's waiting: the newest message or post of all the groups (its words only while Settings' "Newest message on
  // Home" is on and notifications show words too)
  function groupsLine() {
    if (!convos().length) return 'Your fishing buddies';
    let best = null;
    for (const c of convos()) {
      if (!NATIVE) for (const m of crewChat(c.i)) if (!best || m.ts > best.ts) best = { ts: m.ts, by: A.crewWho(c, m), words: m.g ? `📨 Invite to “${m.g.n}”` : m.x };   // (v0.30: a group invite from a friend, never its link)
      for (const q of crewPosts(c.i)) if (!best || q.ts > best.ts) best = { ts: q.ts, by: A.crewWho(c, q), words: `${q.t === 'bite' ? 'hot bite, ' : 'spot, '}${crewTitle(q)}` };
    }
    if (!best) return 'No messages yet';
    return `${best.by}, ${crewAgo(best.ts)}${homeWords() && store.get('pushWords', true) !== false ? `: ${best.words}` : ''}`;   // the words: only with both switches on
  }
  // Plan says what to plan around: the pick once a plan is made and the next tide (the wind and seas ahead are in the next days' box)
  const fcKey = () => { const hp = harborPoint(3); return hp ? `fc.${hp.lat},${hp.lng}` : null; };   // where the app keeps the NWS forecast for this harbor
  function upcomingTide() {
    const d=A.tideData;
    if(!Array.isArray(d))return null;
    const now=new Date(), today=laDay(now), pn=laParts(now);
    const minutes=(Number(pn.hour)%24)*60+Number(pn.minute);
    let best=null;
    for(const q of d) {
      if(!q||!Number.isFinite(q.v)||typeof q.h!=='boolean'||typeof q.t!=='string')continue;
      const m=/^(\d{4}-\d\d-\d\d)[ T](\d\d):(\d\d)(?::\d\d)?$/.exec(q.t);
      if(!m)continue;
      const [,day,hh,mm]=m,h=+hh,min=+mm;
      if(h>23||min>59||day<today)continue;
      if(Number.isFinite(q.utc) ? q.utc<=+now : day===today&&h*60+min<=minutes)continue;
      const midday=new Date(day+'T12:00:00Z');
      if(!Number.isFinite(+midday)||midday.toISOString().slice(0,10)!==day)continue;
      const key=day+hh+mm;
      if(best&&best.key<=key)continue;
      best={key,kind:q.h?'High':'Low',height:q.v.toFixed(1)+' ft',
        clock:((h%12)||12)+':'+mm+(h<12?' AM':' PM'),
        weekday:day!==today?fmtWkd.format(midday):''};
    }
    return best;
  }
  function nextTide() {
    const t=upcomingTide(); if(!t)return null;
    return t.weekday ? [t.weekday,t.clock,t.kind,t.height].join(' ') : [t.kind,t.height,t.clock].join(' ');
  }
  function nextMorning(f, now) {   // Plan's wind card passes the same current forecast and clock as the detail.
    const at = (ser, t) => (ser || []).find(v => t >= v[0] && t < v[0] + v[1]);
    const today = laDay(new Date(now)), late = (+laParts(new Date(now)).hour % 24) >= 9;
    const spans = [];
    let day = null, kn = null, dir = null, ft = null;
    for (let t = Math.ceil(now / 36e5) * 36e5; t < now + 48 * 36e5; t += 36e5) {
      const d = new Date(t), h = +laParts(d).hour % 24, k = laDay(d);
      if (h < 6 || h > 11 || (k === today && late)) continue;
      if (day && k !== day) break;
      const wind = at(f.wind, t);
      if (wind?.[2] == null) continue;
      // Only name hours actually sampled. Never bridge a missing hour or round a short interval up.
      const end = Math.min(t + 36e5, wind[0] + wind[1]), last = spans[spans.length - 1];
      if (last && last[1] === t) last[1] = end;
      else spans.push([t, end]);
      day = k;
      if (kn == null || wind[2] / 1.852 > kn) { kn = wind[2] / 1.852; dir = at(f.dir, t)?.[2]; }
      const wv = at(f.wave, t)?.[2]; if (wv != null) ft = Math.max(ft == null ? 0 : ft, wv * 3.28084);
    }
    if (day == null) return null;
    const clock = t => fmtClock.format(t).replace(':00', '').replace('12 PM', 'NOON');
    const hours = fmtWkd.format(spans[0][0]).toUpperCase() + ', ' + spans.map(([a, b]) => clock(a) + ' TO ' + clock(b)).join(', ');
    return { hours, text: 'Wind up to ' + Math.round(kn) + ' kn' + (dir != null ? ' from the ' + fromDir(dir) : '')
      + (ft != null ? ', seas ' + Math.round(ft) + ' ft' : '') };
  }
  // A trip can leave from a different harbor. Keep Home observations tied to Home.
  const planMade = () => { const P = A.lastPlan; return !!(P && P.pick && P.port && laDay(P.day) >= laDay(new Date())); };
  function planLine() {
    const parts = [], P = A.lastPlan;
    try {
      if (planMade()) {   // the tile repeats the plan's own warning or restriction: it's the plan as seen without opening it
        const flags = [P.flagName, P.season ? P.season.short : P.gea ? 'No groundfish aboard at one stop' : ''].filter(Boolean);
        parts.push(...flags, ...(P.news ? [P.news.short] : []), `${P.best && !P.cautionFirst && !P.unsure ? 'Best bet' : 'Plan'} ${fmtWkd.format(P.day)}: ${P.pick}`);
        if (P.fcOld) parts.push(`Forecast ${P.fcOld}`);
        if (flags.length || P.news) return P.port.n !== port()?.n ? [...parts, `From ${P.port.n}`] : parts;
      }
      if (parts.length && P.port.n !== port()?.n) return [...parts, `From ${P.port.n}`];
      const t = portSet() && nextTide(); if (t) parts.push(t);
    } catch (e) { console.error(e); }
    return parts.slice(0, 2);   // each on its own line of the tile
  }
  function tiles() {
    let n = 0, g = 'Group chats, hot bites, live spots'; try { n = A.crews.length ? grpNew() : 0; if (SMART.tileNews) g = groupsLine(); } catch (e) { n = 0; }
    return [
      { id: 'groups', title: 'Groups', sub: g, dot: n },
      { id: 'plan', title: 'Plan', sub: 'Today’s details for your port, and spots', lines: SMART.tileNews ? planLine() : [] },
      { id: 'log', title: 'Log book', sub: 'Your marks and catches' },
      { id: 'settings', title: 'Settings', sub: 'Port, boat, backups' },
    ].filter(t => tileOn(t.id));
  }
  // the tiles' icons: Kyle's printmaker drawings (home.css draws them in the look's ink; tools/make_ui_icons.py)
  const TILE_IC = { groups: 'groups', plan: 'tripplan', log: 'fishing', settings: 'settings' };
  const emo = h => (window.sfcIc ? window.sfcIc.emo(h) : h);   // a group message's emoji as the app's icons (app.js)
  function drawTiles() {
    const list = tiles(), el = $('#tiles');
    const inside = t => `<span class="hinner"><b class="htname">${esc(t.title)}</b>
      <span class="htop"><i class="ic ic-${TILE_IC[t.id]}" aria-hidden="true"></i>${t.dot ? `<span class="hdot" role="img" aria-label="${t.dot} new">${t.dot > 9 ? '9+' : t.dot}</span>` : ''}</span>
      <span class="htsub">${t.lines && t.lines.length ? t.lines.map(l => `<span class="hl">${esc(l)}</span>`).join('<span class="hsep"> · </span>') : emo(esc(t.sub))}</span></span>`;
    const now = list.map(inside), had = [...el.children];
    // only what changed is redrawn, inside its own button: the tides and the wind come in the first seconds, and a button swapped under a finger lost its tap
    // (home.css: the button itself is what's pressed, never the words in it)
    if (tilesWas && had.length === list.length && list.every((t, i) => had[i].dataset.go === t.id)) now.forEach((h, i) => { if (h !== tilesWas[i]) had[i].innerHTML = h; });
    else el.innerHTML = list.map((t, i) => `<button type="button" class="htile${list.length % 2 && i === list.length - 1 ? ' wide' : ''}" data-go="${t.id}">
      ${now[i]}</button>`).join('');
    tilesWas = now;
  }
  let tilesWas = null;
  const tripTab = () => { if ($('#p-trip')) { let made = false; try { made = planMade(); } catch (err) { /* no plan */ } if (made) lastTab.plan = 'trip'; } };   // a plan made: Plan opens on it
  onClick($('#nextDays .hdgo'), () => {
    lastTab.plan = 'today';
    go('plan');
    // Start at the top so opening the forecast never skips a warning.
    if (PG) { PG.reveal('alertBox'); PG.reveal('fcBox'); }
  });
  onClick($('#tiles'), e => {
    const b = e.target.closest('[data-go]'); if (!b) return;
    if (b.dataset.go === 'plan') tripTab();
    go(b.dataset.go);
    // in exactly one group, Groups opens its chat at once (the website: the iPhone app has no chat yet); closing it leaves the Groups list
    if (SMART.chatFirst && b.dataset.go === 'groups' && cur === 'groups' && !NATIVE && convos().length === 1 && !convos()[0].gone) { try { crewChatOpen(convos()[0].i); } catch (err) { console.error(err); } }
  });
  onClick($('#mapTile'), e => {
    e.preventDefault();
    const cell = e.target.closest('.hcell');
    go('map');
    if (cell?.querySelector('.hsub')?.textContent === 'Satellite blend')
      toast('Water temperature estimated from combined satellite readings.', 5000);
  });
  onClick($('#warnChip'), openNotices);
  function openNotices(e) {
    e.preventDefault();
    openToday();
    if (PG) PG.reveal('alertBox');
    const box = $('#alertBox');
    if (box && !box.hidden) {
      box.tabIndex = -1;
      box.focus({ preventScroll: true });
      box.scrollIntoView({ block: 'nearest' });
    }
  }
  onClick($('#portBtn'), () => { if (choices()?.length) pickPort(false); else toast(!A.harborLoading ? 'The harbors haven’t loaded, so there’s no list to pick from yet. Tap Try again when you have a signal.' : 'Loading harbors… Stay on Home to choose yours.', 5000); });   // (no harbors to pick from until their list is in)

  // ---------- the next days (Kyle, Dec 23): wind and seas for the next three half-days not yet started, near port and 20 nm out ----------
  // Near port: the forecast Plan's card shows. 20 nm out: the wind map at a point fixed for each harbor, each checked to be 20 nm from the harbor,
  // 5 nm or more from land, in US waters, outside protected areas and in a warning zone that harbor's banners cover (a harbor without one, as in Mexico, has only its own row).
  // Nothing is asked for here. A half-day the forecast doesn't cover from end to end has no numbers, and neither has a forecast over 48 hours old.
  const OUT20 = { 'Dana Point Harbor': [33.291, -118.039], 'Oceanside Harbor': [33.039, -117.75], 'Mission Bay': [32.673, -117.639], 'Point Loma': [32.68, -117.635], 'Santa Barbara': [34.168, -119.974],
    'Ventura': [34.214, -119.671], 'Channel Islands Harbor': [34.247, -119.617], 'Marina del Rey': [33.797, -118.804], 'Redondo Beach': [33.678, -118.743], 'San Pedro': [33.402, -118.118], 'Long Beach': [33.41, -118.1], 'Newport Beach': [33.28, -118.018] };
  const DAYL = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  function halfDays(now) {   // 6 AM to noon and noon to 6 PM on the harbor's clock, whatever the phone's (and on the two days the clocks change)
    const out = [];
    for (let i = 0, d = Date.parse(laDay(new Date(now)) + 'T12:00:00Z'); i < 3; i++, d += 864e5) for (const h of ['06', '12']) {
      const a = A.laInputMs(`${new Date(d).toISOString().slice(0, 10)}T${h}:00`), am = h === '06';
      if (a > now && out.length < 3) out.push({ a, b: a + 6 * 36e5, day: DAYL[new Date(d).getUTCDay()], hours: am ? '6 AM–noon' : 'Noon–6', said: am ? '6 AM to noon' : 'noon to 6 PM' });
    }
    return out;
  }
  function through(ser, s, longest) {   // the values that hold during the half-day, or null if any of it has none (longest: how long one can stand for)
    const end = v => v[0] + Math.min(v[1], longest), hit = (Array.isArray(ser) ? ser : []).filter(v => v && v[1] > 0 && v[0] < s.b && end(v) > s.a).sort((x, y) => x[0] - y[0]);
    let t = s.a; for (const v of hit) { if (v[0] > t || !Number.isFinite(v[2])) return null; t = Math.max(t, end(v)); }
    return t >= s.b ? hit : null;
  }
  function edge(ser, t) {   // the wind map's hours are moments: between two of them its value is on the way from one to the other
    const v = ser.filter(x => x && Number.isFinite(x[2])).sort((a, b) => a[0] - b[0]), j = v.findIndex(x => x[0] > t), a = v[(j < 0 ? v.length : j) - 1], b = v[j]; if (!a) return [];
    return [[t, 0, b && b[0] - a[0] <= 6 * 36e5 ? a[2] + (b[2] - a[2]) * (t - a[0]) / (b[0] - a[0]) : a[2], b && t - a[0] > b[0] - t ? b[0] : a[0]]];
  }
  function dayCell(f, s) {
    const longest = f.src === 'grid' ? 6 * 36e5 : Infinity;   // the wind map's hours are 3 apart, then 6: a wider gap is hours it doesn't have
    let w = through(f.wind, s, longest), v = through(f.wave, s, longest); if (!w || !v) return null;
    if (f.src === 'grid') [w, v] = [[f.wind, w], [f.wave, v]].map(([all, x]) => [...edge(all, s.a), ...x.filter(y => y[0] > s.a), ...edge(all, s.b)]);   // (so wind still building when the half-day ends counts)
    const kn = w.map(x => x[2] / 1.852), lo = Math.min(...kn), hi = Math.max(...kn), top1 = w[kn.indexOf(hi)], t = top1[3] ?? Math.max(top1[0], s.a), d = (Array.isArray(f.dir) ? f.dir : []).find(x => t >= x[0] && t < x[0] + x[1]);
    const ft = v.map(x => x[2] * 3.28084), top = Math.max(...ft), dir = d && Number.isFinite(d[2]) ? fromDir(d[2]) : '';   // the direction at the strongest hour
    // gusts are said when they are strong: 20 kn or more and at least 5 over the strongest wind shown (Dec 24). Any hour known counts; a missing one hides nothing
    let g = (Array.isArray(f.gust) ? f.gust : []).filter(x => x && Number.isFinite(x[2]) && x[0] < s.b && x[0] + Math.min(x[1], longest) > s.a);
    if (f.src === 'grid' && g.length) g = [...edge(f.gust, s.a), ...g.filter(y => y[0] > s.a), ...edge(f.gust, s.b)];
    const top2 = Math.round(Math.max(0, ...g.map(x => x[2])) / 1.852), gust = top2 >= 20 && top2 >= Math.round(hi) + 5 ? top2 : 0;
    const span = (a, b, j) => (a === b ? `${b}` : `${a}${j}${b}`), one = x => (Math.round(x) < 1 ? '<1' : `${Math.round(x)}`);
    const seas = j => (top < 1 ? '<1' : span(one(Math.min(...ft)), one(top), j)), wind = j => span(Math.round(lo), Math.round(hi), j), calm = hi < 1;
    return { html: calm ? `<b>Calm${gust ? ` <span class="hdgust">gusts ${gust}</span>` : ''}</b> ${gust ? 'kn · ' : ''}${esc(seas('–'))} ft` : `<b>${dir ? `<span class="hddir${dir.length > 2 ? ' long' : ''}">${dir}</span> ` : ''}<span>${wind('–')}</span>${gust ? ` <span class="hdgust">gusts ${gust}</span>` : ''}</b> kn · ${esc(seas('–'))} ft`,
      said: `${calm ? 'Calm wind' : `Wind ${dir ? `from the ${dirLong(dir)}, ` : ''}${wind(' to ')} ${wind('') === '1' ? 'knot' : 'knots'}`}${gust ? `, gusts to ${gust} knots` : ''}, seas ${seas(' to ').replace('<1', 'under 1')} ${/^<?1$/.test(seas('')) ? 'foot' : 'feet'}` };
  }
  function drawDays() {
    const box = $('#nextDays'), p = port(), mx = p ? !!p.mx : A.homeMx; box.hidden = !portSet(); if (box.hidden) return;
    const now = Date.now(), S3 = halfDays(now), key = p && fcKey(), nf = key ? A.fcSaved(key) : null, rows = [];
    // each row's own time: when the Weather Service made its forecast (never when the phone fetched it), when the wind map was put together from it (said as the wind map's time; its wbuilt is only the waves')
    rows.push({ k: 'near', name: 'Near port', f: nf, made: A.fcMade(nf), tried: failed || !!nf || (mx ? A.windTried : !!key && A.fcTried === key) });
    const at = p ? OUT20[p.n] : null, W = A.W;
    if (at || (!p && !mx)) { const f = at && W ? A.wxAsForecast({ lat: at[0], lng: at[1] }, S3[0].a, S3[2].b) : null; rows.push({ k: 'out', name: '20 nm out', f: f && { ...f, src: 'grid' }, made: W ? Date.parse(W.built) : 0, tried: failed || A.windTried }); }
    let made = Infinity, by = '';
    const body = rows.map(r => {
      const has = r.f && Array.isArray(r.f.wind) && r.made > 0, h = (now - r.made) / 36e5, wide = t => `<td colspan="3" class="hdno">${t}</td>`;
      const cells = has && h <= 48 ? S3.map(s => dayCell(r.f, s)) : null;
      if (cells && cells.some(Boolean)) if (r.made < made) { made = r.made; by = r.f.src === 'grid' ? 'Wind map' : 'Forecast'; }
      return `<tr data-row="${r.k}"><th scope="row">${r.name}${cells && h > 12 ? ` <small>${ageWords(h)}</small>` : ''}</th>${cells ? cells.map(c => (c ? `<td aria-label="${esc(c.said)}">${c.html}</td>` : '<td class="hdno">No forecast</td>')).join('')
        : wide(has ? `The last forecast is ${ageWords(h)}` : (r.k === 'out' && notIn('wind')) || (r.tried ? 'No forecast' : 'Loading…'))}</tr>`;
    }).join('');
    const html = `<colgroup><col><col><col><col></colgroup><thead><tr><td></td>${S3.map(s => `<th scope="col" aria-label="${s.day}, ${s.said}"><b>${s.day.slice(0, 3)}</b> ${s.hours}</th>`).join('')}</tr></thead><tbody>${body}</tbody>`;
    box.querySelector('.hdmade').textContent = made < Infinity ? `${by}, ${when(made).replace(/:00(?=\s)/, '')}` : '';   // the older of the times behind the numbers shown
    const w = $('#fcOut'), hp = at && p; w.hidden = !hp; if (hp) w.textContent = `On Home, “20 nm out” is the wind map at a point 20 nm ${dirLong(fromDir((Math.atan2((at[1] - p.lon) * Math.cos(at[0] * Math.PI / 180), at[0] - p.lat) * 180 / Math.PI + 360) % 360))} of ${p.n}.`;
    if (html !== daysWas) { box.querySelector('table').innerHTML = html; daysWas = html; }
  }
  let daysWas = '';

  // the home port's name, kept for a start when today's data doesn't load (v0.29.1)
  function drawPort() {
    const ports = choices(), p = ports?.[A.S.port], b = $('#portBtn'), set = p && portSet();
    if (set && store.get('homePortName', null) !== p.n) store.set('homePortName', p.n);
    const kept = store.get('homePortName', null);
    b.querySelector('.hpn').textContent = set ? p.n : ports?.length ? 'Pick a port' : kept || (failed ? 'Home port' : 'Loading…');
    b.setAttribute('aria-label', set ? `Home port: ${p.n}. Change it` : ports?.length ? 'Pick your home port' : `Home port${kept ? `: ${kept}` : ''}. The harbors haven’t loaded yet`);
  }

  // the one line (F8's, on Home): the same buoys and current as Plan's Today, read just outside the harbor
  const OLD_H = 1.5;
  const ageWords = h => (h < 48 ? `${Math.round(h)} h old` : `${Math.round(h / 24)} days old`), ageSaid = h => ageWords(h).replace(' h ', ' hours ');
  const windWord = kn => (kn < 1 ? 'Calm' : kn < 10 ? 'Light' : kn < 15 ? 'Moderate' : kn < 20 ? 'Fresh' : 'Strong');
  const knots = n => `${n} knot${n === 1 ? '' : 's'}`;
  // whether the temperatures are marked old: by age only, the same on every screen (app.js tempsLook; Kyle, Dec 23)
  const tempsOld = () => { const t = A.tempsLook(); return !!t && t.stale; };
  // the nearest buoy's reading within 25 nm, unless it's over 12 hours old (Plan's Today drops those too: then { stale })
  function young(key, tkey) {
    const o = nearestObs(harborPoint(), key, 25); if (!o) return null;
    const h = obsAgeH(o[tkey]); return h > 12 ? { stale: true } : { o, h };
  }
  const DIRL = { N: 'north', NNE: 'north-northeast', NE: 'northeast', ENE: 'east-northeast', E: 'east', ESE: 'east-southeast', SE: 'southeast', SSE: 'south-southeast',
    S: 'south', SSW: 'south-southwest', SW: 'southwest', WSW: 'west-southwest', W: 'west', WNW: 'west-northwest', NW: 'northwest', NNW: 'north-northwest' };
  const dirLong = d => DIRL[d] || d;
  // the saved forecast (Weather Service point forecast 3 nm off the harbor; in Mexico the wind map's copy) for this hour, unless it's too old or of unknown age (app.js fcNow); over 12 hours old it says so
  function fcWind() {
    const key = fcKey(), f = key ? A.fcSaved(key) : null, now = Date.now(); if (!A.fcNow(f)) return null;
    const at = ser => { for (const v of ser || []) if (now >= v[0] && now < v[0] + v[1]) return v[2]; return null; };
    const kmh = at(f.wind); if (kmh == null || !Number.isFinite(+kmh)) return null;
    return { kn: kmh / 1.852, dir: at(f.dir), grid: f.src === 'grid', h: A.fcMadeH(f) };
  }
  // the same saved forecast's waves for this hour, by the same rules (Kyle, Dec 29): only where no buoy near has them, and always called a forecast
  function fcWaves() {
    const key = fcKey(), f = key ? A.fcSaved(key) : null, now = Date.now(); if (!A.fcNow(f)) return null;
    const v = (Array.isArray(f.wave) ? f.wave : []).find(x => x && now >= x[0] && now < x[0] + x[1]); if (!v || !Number.isFinite(v[2]) || v[2] < 0) return null;
    return { ft: v[2] * 3.28084, grid: f.src === 'grid', h: A.fcMadeH(f) };
  }
  const NOT_IN = { signin: 'Sign in', plan: 'Not included', signal: 'Connect' }, notIn = f => NOT_IN[A.seaNo && A.seaNo[f]] || '';   // the other site said no to this file (app.js, sea)
  const fcWhy = () => { const key = fcKey(), f = key ? A.fcSaved(key) : null, h = f && Array.isArray(f.wind) ? A.fcMadeH(f) : 0; return h === Infinity ? 'Age unknown' : h > 18 ? 'Over 18 h old' : h && A.fcKept(f) ? 'Over 12 h old' : ''; };   // no station near, and why its forecast isn't shown
  const why = r => (!A.NOW ? notIn('now') || 'Didn’t load' : r && r.stale ? 'Over 12 h old' : 'None nearby');   // short: a cell is a quarter of a phone
  const obsAge = (h, old, saved) => old || saved ? (h < 1 ? `${Math.max(0, Math.floor(h * 60))} min old` : ageWords(h)) : '';
  const obsAgeSaid = age => {
    if (!age) return '';
    const one = age.startsWith('1 ');
    return ', ' + age.replace(' h ', one ? ' hour ' : ' hours ').replace(' min ', one ? ' minute ' : ' minutes ');
  };
  function lineCells(home=false) {
    const p = port(), hp = harborPoint(); if (!p || !hp) return null;
    const cells = [], words = [], none = (label, sub) => cells.push({ label, value: '—', sub, old: !Object.values(NOT_IN).includes(sub) });
    const offline = home && navigator.onLine === false, saved = home && (offline || A.nowSaved);
    const noObs = (label, r, forecastWhy) => {
      const status = !home || A.NOW ? why(r) : notIn('now') || (offline ? 'No signal' : A.nowFailed ? 'Didn’t load' : 'Loading…');
      const sub = (status === 'None nearby' && forecastWhy?.()) || status;
      none(label, sub);
      if (home) words.push(`${label.toLowerCase()}, ${sub.toLowerCase()}`);
    };
    // Wind: the nearest station; else (v0.36, Kyle Dec 13, 11:59 AM) the saved forecast for this hour, labeled; and when a warning or
    // advisory for the inshore zone is in effect now, its own wind range leads and the reading moves to a second line
    const wd = A.NOW && young('windKn', 'windT'); let w = null;
    if (wd && wd.o) {
      const kn = Math.round(wd.o.windKn), dir = fromDir(wd.o.windDir), old = wd.h > OLD_H, age = obsAge(wd.h, old, saved);
      w = { value: kn < 1 ? 'CALM' : `${dir ? dir + ' ' : ''}${kn} KN`, sub: age || windWord(kn), old, two: `Station ${kn < 1 ? 'calm' : `${dir ? dir + ' ' : ''}${kn} KN`}${age ? `, ${age}` : ''}`,   // (fixes-data: the word goes with the rounded number shown)
        words: (kn < 1 ? 'calm wind' : `${windWord(kn).toLowerCase()} ${dir ? dir + ' ' : ''}wind ${knots(kn)}`) + obsAgeSaid(age) };
    } else { const f = fcWind(); if (f) { const kn = Math.round(f.kn), dir = fromDir(f.dir), v = kn < 1 ? 'CALM' : `${dir ? dir + ' ' : ''}${kn} KN`;
      const old = f.h > A.FC_SAY_H, aged = old ? `, ${ageWords(f.h)}` : '';
      w = { value: v, sub: old ? `${f.grid ? 'Wind map' : 'Forecast'}${aged}` : f.grid ? 'Forecast, wind map' : 'Forecast', old, two: `Forecast ${kn < 1 ? 'calm' : v}${aged}`, words: `${kn < 1 ? 'forecast wind calm' : `forecast wind ${dir ? dirLong(dir) + ' ' : ''}${knots(kn)}`}${old ? `, ${ageSaid(f.h)}` : ''}` }; } }
    let wa = null; try { wa = harborWindAlert ? harborWindAlert() : null; } catch (e) { wa = null; }
    if (wa) {
      cells.push({ label: 'Wind', value: `${wa.dir ? wa.dir + ' ' : ''}${wa.lo}–${wa.hi} KN`, gust: wa.gust ? `G${wa.gust}` : '', sub: wa.event, sub2: w ? w.two : '', old: false, warn: true });
      words.push(`${wa.event.toLowerCase()}, ${wa.dir ? wa.dir.split('-').map(dirLong).join(' to ') + ' ' : ''}winds ${wa.lo} to ${wa.hi} knots${wa.gust ? `, gusts to ${wa.gust} knots` : ''}`);
      if (w) words.push(w.words);
    } else if (w) { cells.push({ label: 'Wind', value: w.value, sub: w.sub, old: w.old }); words.push(w.words); }
    else noObs('Wind', wd, fcWhy);
    const wv = A.NOW && young('waveFt', 'waveT');
    if (wv && wv.o) {
      const old = wv.h > OLD_H, age = obsAge(wv.h, old, saved);
      cells.push({ label: 'Waves', value: `${wv.o.waveFt.toFixed(1)} FT`, sub: age || (wv.o.waveS ? `${Math.round(wv.o.waveS)} s period` : 'Height'), old });
      words.push(`waves ${wv.o.waveFt.toFixed(1)} feet${wv.o.waveS ? ` at ${Math.round(wv.o.waveS)} seconds` : ''}${obsAgeSaid(age)}`);
    } else {
      const f = fcWaves();
      if (f) {
        const n = Math.round(f.ft), old = f.h > A.FC_SAY_H;   // whole feet, as the next days give them: a buoy's tenth would look measured
        cells.push({ label: 'Waves', value: `${n < 1 ? '<1' : n} FT`, sub: (f.grid ? 'Forecast, wind map' : 'Forecast') + (old ? `, ${ageWords(f.h)}` : ''), old });
        words.push(`forecast waves ${n < 1 ? 'under 1 foot' : `${n} ${n === 1 ? 'foot' : 'feet'}`}${old ? `, ${ageSaid(f.h)}` : ''}`);
      } else noObs('Waves', wv, fcWhy);
    }
    const wt = A.NOW && young('waterF', 'waterT'), sat = !(wt && wt.o) && A.temp ? A.temp(hp.lat, hp.lng) : null;
    if (wt && wt.o) {
      const old = wt.h > OLD_H, age = obsAge(wt.h, old, saved);
      cells.push({ label: 'Water', value: `${wt.o.waterF.toFixed(1)}°`, sub: age || 'Surface', old });
      words.push(`water ${wt.o.waterF.toFixed(1)} degrees` + obsAgeSaid(age));
    } else if (sat != null && Number.isFinite(sat)) {   // no buoy near: the temperature map at the same point, and its day
      const day = A.tempsDay();
      const blend = !!(A.tempsBlend && A.tempsBlend());
      cells.push({ label: 'Water', value: `${A.chartDegrees(sat)}°`, sub: blend ? 'Satellite blend' : day ? `Satellite, ${A.lab(day)}` : 'Temperature date unknown', sub2: blend ? (day ? A.lab(day) : 'Temperature date unknown') : '', old: tempsOld() });
      words.push(`water ${A.chartDegrees(sat)} degrees on the ${blend ? 'satellite blend' : 'satellite map'}${day ? ` of ${A.lab(day)}` : ', temperature date unknown'}`);
    } else none('Water', why(wt));
    if(home){
      const t=upcomingTide();
      if(t){
        const when=(t.weekday?t.weekday+' ':'')+t.clock;
        cells.push({label:'Next tide',value:t.kind.toUpperCase(),sub:t.height,sub2:when});
        const spokenHeight=t.height.replace(/^-/, 'minus ').replace(/ ft$/, ' feet');
        words.push((A.tideSaved?'saved prediction, ':'prediction, ')+'next tide '+t.kind.toLowerCase()+', '+spokenHeight+' at '+when+' Pacific time');
      }else{
        none('Tide', A.tideLoading ? 'Checking the next tide…' : 'No data');
        words.push(A.tideLoading ? 'Checking the next tide…' : 'next tide unavailable');
      }
    }else{
      const c = curNow(hp.lat, hp.lng), d = c ? curDesc(c) : null;
      if (d) {
        const bound = d.word === 'Slack' ? (d.kn === 0 ? 'No direction' : 'Under 0.1 kn') : `Toward ${d.comp}`;   // (v0.36: the way the water moves; north and south were wrong where the coast runs east-west)
        // fixes-data (Dec 14): the radar reading's own age, from its grid's newest hour; past the app's 6 hours (CUR_OLD_H: the radar runs a few
        // hours late as a rule) the cell says how old it is, in the old style. Baja's Navy drift is a forecast for this hour (no age)
        const ch = A.curAgeH ? A.curAgeH(c) : null, old = ch != null && ch > (A.CUR_OLD_H || 6);   // (app.js's own, through its exports: home.js can't see inside app.js)
        cells.push({ label: 'Current', value: c.allZero && !c.baja && !c.model && !c.near ? '0 KN' : d.word.toUpperCase(), est: !!c.est, sub: c.baja || c.model ? 'Model' : old ? ageWords(ch) : c.near ? 'Nearby' : bound, ...(c.est ? { sub2: 'Estimated' } : {}), old });
        words.push(`current ${c.allZero && !c.baja && !c.model && !c.near ? 'measured zero knots, no direction' : d.word.toLowerCase()}${c.est ? `, ${A.observationLabel(c).replace(/^E/, 'e')}` : A.observationLabel ? `, ${A.observationLabel(c)}` : old ? `, ${ageWords(ch)}` : ''}`);
      } else {
        const why = A.C && A.radarGap ? A.radarGap(hp.lat, hp.lng) : notIn('currents') || (p.mx ? 'None here' : 'Didn’t load');
        none('Current', why);
        words.push(`current unavailable, ${why}`);
      }
    }
    const s = words.length ? words.join(', ') : 'no readings near the harbor right now';
    return { cells, sentence: `At ${p.n}: ${s[0].toUpperCase()}${s.slice(1).replace(/\.$/, '')}.` };
  }
  function drawLine() {
    const el = $('#line'), l = dataReady && portSet() ? lineCells(true) : null;
    const no = dataReady && A.noSea ? A.noSea() : '';   // today's ocean data isn't included: the picture's place says why, and the button leads to where that changes
    if (no) { const b = retryBtn(); b.hidden = false; if (!retrying) b.textContent = { signin: 'Sign in', plan: 'See plans' }[A.seaNo.app] || 'Open Account'; }
    else if (failed || (!dataReady && !choices()?.length && A.harborLoading === false)) { retryBtn().hidden = false; if (!retrying) retryBtn().textContent = 'Try again'; } else if ($('#homeRetry')) $('#homeRetry').hidden = true;
    if (failed && !no) { el.innerHTML = `<span class="hwait hfail">${esc(!choices()?.length && !A.harborLoading ? 'Harbors didn’t load.' : A.chartFailureText())}</span>`; el.setAttribute('aria-label', ''); return; }
    if (!l) { el.innerHTML = `<span class="hwait">${dataReady ? (portSet() ? 'No harbor picked' : 'Pick your home port to see the wind, waves, water and next tide.') : !choices()?.length && !portSet() ? (A.harborLoading ? 'Loading harbors… Stay on Home to choose yours.' : 'Harbors didn’t load.') : 'Loading today’s readings…'}</span>`; el.setAttribute('aria-label', ''); return; }
    el.setAttribute('aria-label', l.sentence);
    el.innerHTML = l.cells.map(c => `<span class="hcell${c.warn ? ' hwarnc' : ''}"><span class="hlab">${esc(c.label)}</span><b class="hval">${c.gust ? `<span class="hrange">${esc(c.value)}</span> <small class="hgust">${esc(c.gust)}</small>` : esc(c.value)}</b><span class="hsub${c.old ? ' old' : ''}">${esc(c.sub)}</span>${c.sub2 ? `<span class="hsub hsub2">${esc(c.sub2)}</span>` : ''}</span>`)
      .join('<span class="hrule" aria-hidden="true"></span>');
  }

  // Try again, under the Map tile when today's data didn't load: the app's own retry (refreshData), then Home again
  let retrying = false;
  function retryBtn() {
    let b = $('#homeRetry'); if (b) return b;
    b = document.createElement('button'); b.type = 'button'; b.id = 'homeRetry'; b.className = 'hretry'; b.textContent = 'Try again'; b.hidden = true;
    $('#mapTile').after(b); undo.push(() => b.remove());
    onClick(b, () => {
      if (dataReady && A.noSea && A.noSea()) { const p = A.seaNo.app === 'plan' ? 'subscribe' : 'account'; if (PAGES.has(p)) openPage(p); else go('settings'); return; }
      if (retrying) return; retrying = true; b.disabled = true; b.textContent = 'Trying…';
      const done = () => { retrying = false; b.disabled = false; b.textContent = 'Try again'; if (!dead) { dataReady = !!(A.SP && A.SP.ports && A.SP.ports.length); failed = !dataReady || !A.D; if (cur === 'home') { if (fingerOn()) drawSoon(); else drawStill(); askIfNoPort(); } } };
      Promise.resolve().then(() => A.refreshData()).then(done, done);
    });
    return b;
  }

  // Summary only. The button opens the complete area notices.
  function drawAlert() {
    const chip = $('#warnChip'), t = chip.querySelector('.ht'), now = Date.now();
    if (!portSet()) { chip.hidden = true; return; }   // the harbor question comes first: a notice behind it moves the tiles just as it's answered
    let storms = [], rows = [], failed = false;
    try { storms = stormHits().map(x => ({ warn: true, title: stormTitle(x), detail: 'Storm track. Open Plan for the advisory' })); } catch (e) { console.error('Home: the storms couldn’t be read', e); }
    try { rows = A.homeNotices(now); } catch (e) { failed = !rows.length; console.error('Home: the warnings couldn’t be read', e); }
    const unchecked = failed || (A.alertsTried && !A.homeMx && (A.watersLost || !A.alertsCurrent(now)));   // v0.31.1: never "no warnings" when they weren't read
    if (storms.length) {
      const first = r => r.warn && r.soon;   // the harbor's red warnings in effect or due within 12 hours, then the storm, then the rest
      const never = !rows.length && !A.alertsTried;
      rows = [...rows.filter(first), ...storms, ...rows.filter(r => !first(r))];
      if (never && !unchecked) rows.push({ warn: false, title: 'Checking marine warnings', detail: 'Open Plan and check NWS' });
    }
    const track = A.stormTrackNotice?.();
    if (track) rows.push({ warn: false, title: track, trackNotice: true });
    if (unchecked) {
      const saved = A.alertsAt && !A.watersLost && !failed;
      if (!rows.length) {
        if (!saved || (A.alertsPartial && !A.alertsFailed)) { alertFailed(); return; }
        chip.hidden = false;
        chip.className = 'hchip unchecked'; t.textContent = `Warnings not checked since ${when(A.alertsAt)}`;
        chip.title = `${t.textContent}. Open Plan for details`; chip.setAttribute('aria-label', chip.title); return;
      }
      const first = track && rows[0]?.warn ? 1 : 0;
      rows.splice(first, 0, { warn: false, title: 'Warnings couldn’t be checked',
        detail: saved ? `Saved ${when(A.alertsAt)} PT · Check NWS` : 'Open Plan and check NWS' });
    }
    chip.hidden = !rows.length;
    if (chip.hidden) return;
    if (A.alertsPartial) rows.splice(rows.length - (track ? 1 : 0), 0, { warn: false, title: 'Some warnings couldn’t be read', detail: 'There may be more. Open Plan and check NWS' });
    chip.className = `hchip multiple ${rows.some(r => r.warn) ? 'warn' : 'adv'}`;
    t.replaceChildren(...rows.map(r => {   // (home.css draws them as one box, whatever there is: the strongest first)
      const row = document.createElement('span');
      if (r.trackNotice) {
        row.className = 'trackNotice';
        row.textContent = r.title + ' ›';
        return row;
      }
      const name = document.createElement('b'), detail = document.createElement('small');
      row.className = (r.warn ? 'warning' : 'advisory') + (r.unsure ? ' unsure' : ''); name.textContent = r.title; detail.textContent = r.detail; row.append(name, detail); return row;
    }));
    chip.title = `${rows.map(r => r.trackNotice ? r.title : `${r.title}. ${r.detail}`).join('. ')}. Open Plan for details`;
    chip.setAttribute('aria-label', chip.title);
  }
  // v0.31.1 (review): warnings that couldn't be checked or drawn keep the chip up, saying so (a caution, never the "no warnings" look),
  // and a tap opens Plan's Today, where the warnings are. Plain DOM only, so it still works when the drawing above broke.
  function alertFailed() {
    const chip = document.getElementById('warnChip'), t = chip.getElementsByClassName('ht')[0], words = 'Couldn’t check warnings. Open Plan.';
    chip.setAttribute('aria-label', words); chip.title = words;
    chip.className = 'hchip unchecked failed'; if (t) t.textContent = words; else chip.textContent = words; chip.hidden = false;
  }
  const when = ms => `${laDay(new Date(ms)) === laDay(new Date()) ? '' : `${fmtWkd.format(ms)} ${Date.now() - ms > 6 * 864e5 ? `${A.lab(laDay(new Date(ms)))}, ` : ''}`}${fmtClock.format(ms)}`;   // (more than 6 days ago: its date too, W7)

  // the picture: today's temperatures about 20 miles across, centered a little offshore of the port. Its colors are fit to what's
  // in it by the Temps map's own rule (app.js fitRange: the 2nd to 98th percentile, to the half degree, at least 2°F) and a scale
  // on it says what they span. Drawn at the phone's pixels (up to 2x) so the coast is sharp; the temperatures are read on a grid
  // every PIC_STEP CSS pixels and smoothly scaled up (a few thousand reads, not one per pixel). Redrawn only when the data, the
  // port, the size or the color-blind colors change; the chip's day is checked on every draw.
  const PIC_STEP = 4, PIC_H = 118;
  let picKey = '', picCalls = 0, picRange = null;
  function drawPicture() {
    const cv = $('#homePic'), age = $('#ageChip'), sc = $('#picScale'), p = port();
    const no = A.D ? '' : A.noSea ? A.noSea() : ''; picMissing(!!no, no || undefined);
    const ok = !!(p && A.temp && A.D && portSet()), day = ok ? A.tempsDay() : null;
    age.hidden = !ok || !A.tempsLabel();
    if (!age.hidden) { const label = A.tempsLabel(); age.querySelector('.ht').textContent = label; age.classList.toggle('old', tempsOld()); age.classList.toggle('aged', / old$/.test(label)); }
    if (!ok) { sc.hidden = true; picKey = ''; delete cv.dataset.dot; const ctx = cv.getContext('2d'); if (ctx) { cv.width = cv.clientWidth || 358; cv.height = cv.clientHeight || PIC_H; } return; }
    const dpr = Math.min(2, window.devicePixelRatio || 1), W = Math.round(cv.clientWidth || 358), H = Math.round(cv.clientHeight || PIC_H);
    const pc = picColors();
    const key = `${A.D.built}|${A.S.port}|${W}x${H}@${dpr}|${A.palNow}|${pc.key}`;
    if (key === picKey) return;   // the picture only changes with the data, the port, the size, the color-blind colors or the style
    const ctx = cv.getContext('2d'); if (!ctx) return;
    picKey = key; cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    const lonSpan = 0.72, nmPx = W / (lonSpan * 60 * Math.cos(p.lat * Math.PI / 180));   // (4 nm offshore, or less on a wide, low picture, so the harbor's dot stays on it)
    const c = harborPoint(Math.min(4, (H / 2 - 18) / nmPx)), latSpan = lonSpan * Math.cos(c.lat * Math.PI / 180) * H / W;
    const lon0 = c.lng - lonSpan / 2, lat1 = c.lat + latSpan / 2, X = lon => (lon - lon0) / lonSpan * W, Y = lat => (lat1 - lat) / latSpan * H;   // CSS pixels
    const land = new Path2D();   // the chart's own coastline and islands
    for (const r of [A.D.land, ...(A.D.rings || [])]) {
      if (!Array.isArray(r) || r.length < 3) continue;
      r.forEach(([lo, la], k) => (k ? land.lineTo(X(lo), Y(la)) : land.moveTo(X(lo), Y(la)))); land.closePath();
    }
    // which grid points are land (a mask at CSS pixels: a coastline point counts as land when it's more than half covered)
    const mk = document.createElement('canvas'); mk.width = W; mk.height = H;
    const mc = mk.getContext('2d'); mc.fillStyle = '#000'; mc.fillRect(0, 0, W, H); mc.fillStyle = '#fff'; mc.fill(land);
    const mask = mc.getImageData(0, 0, W, H).data, isLand = (x, y) => mask[(Math.min(H - 1, y) * W + Math.min(W - 1, x)) * 4] > 127;
    // the temperatures on the grid (the grid runs on over land, smoothed, so the coast blends; land is drawn over it)
    const gw = Math.ceil(W / PIC_STEP) + 1, gh = Math.ceil(H / PIC_STEP) + 1, tv = new Float32Array(gw * gh), vals = [];
    picCalls = 0;
    for (let j = 0; j < gh; j++) for (let i = 0; i < gw; i++) {
      const x = i * PIC_STEP, y = j * PIC_STEP, v = A.temp(lat1 - y / H * latSpan, lon0 + x / W * lonSpan); picCalls++;
      const ok2 = v != null && Number.isFinite(v); tv[j * gw + i] = ok2 ? v : NaN;
      if (ok2 && x < W && y < H && !isLand(x, y)) vals.push(v);
    }
    const r = A.fitRange(vals.slice()) || [Math.floor(A.D.range[0]), Math.ceil(A.D.range[1])], [lo, hi] = r, lut = pc.ramp || A.SST; picRange = r;
    const sm = document.createElement('canvas'); sm.width = gw; sm.height = gh;
    const sc2 = sm.getContext('2d'), img = sc2.createImageData(gw, gh);
    for (let k = 0; k < gw * gh; k++) {
      const v = tv[k], o = k * 4;
      if (Number.isNaN(v)) { img.data[o] = pc.none[0]; img.data[o + 1] = pc.none[1]; img.data[o + 2] = pc.none[2]; }   // no temperature here
      else { const n = Math.max(0, Math.min(255, Math.round((v - lo) / (hi - lo) * 255))) * 3; img.data[o] = lut[n]; img.data[o + 1] = lut[n + 1]; img.data[o + 2] = lut[n + 2]; }
      img.data[o + 3] = 255;
    }
    sc2.putImageData(img, 0, 0);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
    ctx.fillStyle = pc.land; ctx.fillRect(0, 0, W, H);
    ctx.drawImage(sm, -PIC_STEP / 2, -PIC_STEP / 2, gw * PIC_STEP, gh * PIC_STEP);   // each grid point's color centered on its point
    ctx.fillStyle = pc.land; ctx.fill(land);   // land, sharp
    if (pc.coast) { ctx.lineWidth = 1.2; ctx.strokeStyle = pc.coast; ctx.stroke(land); }   // the light styles' coastline
    const hx = X(p.lon), hy = Y(p.lat);   // the harbor: an orange dot
    ctx.beginPath(); ctx.arc(hx, hy, 6, 0, 2 * Math.PI); ctx.fillStyle = pc.dot; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = pc.ring; ctx.stroke();
    cv.dataset.dot = `${hx.toFixed(1)},${hy.toFixed(1)}`;
    cv.setAttribute('aria-label', `Water temperatures around ${p.n}, ${lo.toFixed(1)} to ${hi.toFixed(1)}°F`);
    // the scale: the colors' ends in °F (the same ramp as the Temps map's key)
    const stops = []; for (let q = 0; q <= 8; q++) { const n = Math.round(q * 255 / 8) * 3; stops.push(`rgb(${lut[n]},${lut[n + 1]},${lut[n + 2]}) ${q * 12.5}%`); }
    sc.querySelector('.hsbar').style.background = `linear-gradient(90deg, ${stops.join(', ')})`;
    sc.querySelector('.hslo').textContent = `${lo.toFixed(1)}°F`; sc.querySelector('.hshi').textContent = `${hi.toFixed(1)}°F`;
    sc.hidden = false;
  }

  // v0.31.1 (review): a picture that didn't draw is cleared (never an old one with no day on it) and says so in its place
  function picMissing(on, words = 'Temperature picture didn’t load') {
    const m = document.getElementById('picMiss'); if (m) { m.hidden = !on; if (on) m.textContent = words; }
    if (on) { const cv = document.getElementById('homePic'); cv.width = cv.width; delete cv.dataset.dot; cv.setAttribute('aria-label', words); }   // a new width clears it, no drawing needed
  }

  // the picture's colors in the style in force (home.css --hpic-*; v0.31.0's own with no style): land, coast, no data, the harbor's dot,
  // and in Night vision a red-to-amber ramp in place of the data colors (the scale then shows that ramp)
  function rgbOf(c, d) {
    const m = String(c || '').trim(), h = /^#([0-9a-f]{6})$/i.exec(m); if (h) return [0, 2, 4].map(i => parseInt(h[1].slice(i, i + 2), 16));
    const r = /rgba?\(([^)]+)\)/.exec(m); return r ? r[1].split(',').slice(0, 3).map(v => Math.round(+v)) : d;
  }
  function picColors() {
    const cs = getComputedStyle(document.documentElement), g = n => cs.getPropertyValue(n).trim(), hex = a => `rgb(${a.join(',')})`;
    const land = rgbOf(g('--hpic-land'), [30, 33, 37]), none = rgbOf(g('--hpic-nodata'), [21, 23, 26]), dot = rgbOf(g('--hpic-dot'), [255, 90, 31]), ring = rgbOf(g('--hpic-ring'), [10, 11, 12]);
    const coast = g('--hpic-coast'), cold = g('--hpic-cold'), warm = g('--hpic-warm');
    let ramp = null;
    if (cold && warm && cold !== 'none' && warm !== 'none') {
      const a = rgbOf(cold, [42, 0, 0]), b = rgbOf(warm, [180, 50, 0]); ramp = new Uint8Array(256 * 3);
      for (let n = 0; n < 256; n++) for (let k = 0; k < 3; k++) ramp[n * 3 + k] = Math.round(a[k] + (b[k] - a[k]) * n / 255);
    }
    return { land: hex(land), none, dot: hex(dot), ring: hex(ring), coast: coast && coast !== 'none' ? hex(rgbOf(coast, [0, 0, 0])) : null, ramp,
      key: [land, none, dot, ring, coast, cold, warm].join('/') };
  }

  // the chips and the scale sit where they don't cover the harbor's dot (or each other): each tries its places in turn (the warnings, and that they weren't checked, are above the picture)
  function placeChips() {
    const cv = $('#homePic'), W = cv.clientWidth, H = cv.clientHeight, [dx, dy] = String(cv.dataset.dot || '').split(',').map(Number), R = 6 + 1.25 + 4;
    const hitsDot = (x, y, w, h) => Number.isFinite(dx) && Number.isFinite(dy) && Math.hypot(Math.max(x, Math.min(dx, x + w)) - dx, Math.max(y, Math.min(dy, y + h)) - dy) < R;
    const placed = [], clear = (x, y, w, h) => x >= 0 && y >= 0 && x + w <= W && y + h <= H && !hitsDot(x, y, w, h) && !placed.some(b => x < b[0] + b[2] + 6 && b[0] < x + w + 6 && y < b[1] + b[3] + 4 && b[1] < y + h + 4);
    const PLACES = [
      ['#ageChip', (w, h) => [[W - 8 - w, H - 8 - h], [W - 22 - w, 16], [W - 22 - w, 52], [W - 22 - w, H - 14 - h], [22, 16], [22, 52], [22, H - 14 - h]]],
      ['#picScale', (w, h) => [[8, H - 10 - h], [8, H - 44 - h], [W - 12 - w, H - 10 - h], [(W - w) / 2, H - 10 - h], [22, 88], [W - 22 - w, 88]]],
    ];
    for (const [sel, places] of PLACES) {
      const el = $(sel); if (el.hidden) continue;
      el.style.right = 'auto'; el.style.left = '0px'; el.style.top = '0px';
      const w = el.offsetWidth, h = el.offsetHeight, all = places(w, h), at = all.find(([x, y]) => clear(x, y, w, h)) || all[0];
      el.style.left = `${Math.round(at[0])}px`; el.style.top = `${Math.round(at[1])}px`; placed.push([at[0], at[1], w, h]);
    }
  }

  // each part on its own: a mistake in one leaves that part empty, never Home (and never the app)
  const EMPTY = {
    tiles: () => { tilesWas = null; $('#tiles').innerHTML = ''; },
    days: () => { $('#nextDays').hidden = true; },   // (never old numbers left standing)
    line: () => { $('#line').innerHTML = ''; },
    alert: () => { alertFailed(); },
    picture: () => { picKey = ''; $('#ageChip').hidden = true; $('#picScale').hidden = true; picMissing(true); },
  };
  function draw() {
    if (dead) return;
    for (const [name, f] of [['port', drawPort], ['tiles', drawTiles], ['days', drawDays], ['line', drawLine], ['alert', drawAlert], ['picture', drawPicture], ['places', placeChips]]) {
      try { f(); } catch (e) { console.error(`Home: the ${name} couldn’t be drawn`, e); try { if (EMPTY[name]) EMPTY[name](); } catch (e2) { /* left as it was */ } }
    }
  }
  let drawT = 0;   // fresh data often comes in bursts: one redraw for each burst
  function drawSoon() { if (drawT || dead) return; const due = () => { drawT = 0; if (cur !== 'home') { heldAt = 0; return; } if (fingerOn()) { drawT = setTimeout(due, 50); return; } drawStill(); }; drawT = setTimeout(due, 60); }
  // A finger on Home (requirement W8): a warning that comes in moves the tiles down, so what's new is drawn 0.4 s after the finger lifts, and never
  // more than 2 s late. A tap already on its way when the tiles move (they moved under the finger, or it landed within 0.3 s) opens the tile it was aimed at.
  // After a scroll the old positions no longer apply. Open the tile under the finger.
  const TAPS = '#mapTile, #tiles [data-go], #nextDays .hdgo, #warnChip', tapKey = el => { const t = el && el.closest ? el.closest(TAPS) : null; return t ? t.dataset.go || t.id || 'days' : ''; };
  const tapSpots = () => [...document.querySelectorAll(TAPS)].map(el => { const r = el.getBoundingClientRect(); return { k: tapKey(el), l: r.left, t: r.top, r: r.right, b: r.bottom }; });
  let downAt = 0, upAt = -1e9, heldAt = 0, moves = 0, movedAt = -1e9, movedTop = 0, spotsWere = [], aim = null;
  function fingerOn() {
    const now = performance.now(), on = (downAt && now - downAt < 2000) || now - upAt < 400;
    if (on && !heldAt) heldAt = now;
    return !!on && now - heldAt < 2000;
  }
  function drawStill() {   // draw, and remember where everything was if it moved
    heldAt = 0; const was = tapSpots(); draw();
    const is = new Map(tapSpots().map(s => [s.k, s])); if (was.some(s => s.b > s.t && (!is.has(s.k) || Math.abs(is.get(s.k).t - s.t) > 4))) { spotsWere = was; moves++; movedAt = performance.now(); movedTop = $('#home').scrollTop; }
  }
  const onHome = (ev, f) => { const h = $('#home'), g = guard(f), o = { capture: true, passive: ev !== 'click' }; h.addEventListener(ev, g, o); undo.push(() => h.removeEventListener(ev, g, o)); };
  // Warnings may redraw after two seconds, but the first question must never take over a tap.
  const fingers = new Set();
  // Scrolling cancels the pointer, not the finger still resting on the screen.
  let touches = 0;
  const askAfterLift = () => {
    if (!touches && !fingers.size && cur === 'home' && !portSet()) setTimeout(askIfNoPort, 400);
  };
  const countTouches = guard(e => { touches = e.touches.length; if (!touches) askAfterLift(); });
  for (const ev of ['touchstart', 'touchend', 'touchcancel']) {
    window.addEventListener(ev, countTouches, { capture: true, passive: true });
    undo.push(() => window.removeEventListener(ev, countTouches, true));
  }
  onHome('pointerdown', e => {
    fingers.add(e.pointerId);
    if (e.target.closest('.hhead, #styleMenu')) return;   // (the top row stays where it is, and a picked style shows at once)
    downAt = performance.now(); const late = downAt - movedAt < 300 && Math.abs($('#home').scrollTop - movedTop) < 4;
    // A press on a visible warning belongs to Notices, even over the former Map tile.
    // Keep the original target if a redraw happens during the press.
    const s = late && tapKey(e.target) !== 'warnChip' ? spotsWere.find(q => e.clientX >= q.l && e.clientX <= q.r && e.clientY >= q.t && e.clientY <= q.b) : null;
    aim = { k: s ? s.k : tapKey(e.target), moves: s ? -1 : moves };
  });
  for (const ev of ['pointerup', 'pointercancel']) listen(window, ev, e => {
    if (downAt) { downAt = 0; upAt = performance.now(); }
    if (fingers.delete(e.pointerId)) askAfterLift();
  });
  onHome('click', e => {
    const a = aim; aim = null; if (!a || !a.k || a.moves === moves || performance.now() - upAt > 1000 || tapKey(e.target) === a.k) return;
    const el = [...document.querySelectorAll(TAPS)].find(x => tapKey(x) === a.k); if (!el || !el.offsetParent) return;
    e.preventDefault(); e.stopImmediatePropagation(); el.click();
  });
  let picked = 0;
  function homeShown() { draw(); askIfNoPort(); }
  if (typeof ResizeObserver === 'function') {
    const resizeHome = new ResizeObserver(() => { if (cur === 'home') drawSoon(); });
    for (const id of ['#homePic','#ageChip','#warnChip','#picScale']) resizeHome.observe($(id));
    undo.push(() => resizeHome.disconnect());
  }
  const tick = setInterval(() => { if (cur !== 'home' || document.visibilityState !== 'visible') return; if (fingerOn()) drawSoon(); else drawStill(); }, 60e3);   // ages and the warning keep up
  undo.push(() => { clearInterval(tick); clearTimeout(drawT); });
  for (const ev of ['online', 'offline']) listen(window, ev, () => drawSoon());
  listen(document, 'visibilitychange', () => { if (cur === 'home' && document.visibilityState === 'visible') drawSoon(); });   // back after hours away: the half-days and every age are now's at once

  // ---------- the port picker: the one-time question, the port button's, and Settings' select stays as it was ----------
  let closeOpen = null;
  function askIfNoPort() { if (!dead && cur === 'home' && !touches && !fingers.size && performance.now() - upAt >= 400 && choices()?.length && !portSet() && !closeOpen) pickPort(true); }
  function pickPort(first) {
    const ports = choices(); if (!ports?.length || dead) return;   // never an empty list
    const el = $('#ports'), list = $('#portList');
    $('#portsIntro').textContent = first ? 'Pick the harbor you fish out of. Home shows the wind, waves and water temperature just outside it and its next tide, and distances start there. You can change it any time.'
      : 'Home shows the wind, waves and water temperature just outside the harbor you pick, and its next tide.';
    $('#portsClose').hidden = first;
    const order = ports.map((p, i) => i).sort((a, b) => ports[b].lat - ports[a].lat);   // north to south, as in Settings
    list.innerHTML = order.map(i => `<li><button type="button" data-i="${i}" aria-pressed="${portSet() && i === A.S.port}">${esc(ports[i].n)}${ports[i].mx ? ' <small>Mexico</small>' : ''}</button></li>`).join('');
    el.hidden = false; $('#home').inert = true;   // the question is all there is until it's answered or closed
    const finish = () => { el.hidden = true; $('#home').inert = false; closeOpen = null; if (cur === 'home' && !dead) $('#portBtn').focus({ preventScroll: true }); };
    closeOpen = finish;
    list.onclick = guard(e => {
      const b = e.target.closest('button[data-i]'); if (!b) return;
      portKeep(+b.dataset.i); picked++; finish();
      if (!dataReady || +b.dataset.i !== A.S.port) setPort(b.dataset.i, ports[b.dataset.i]); else { if (A.mapToPort) A.mapToPort(); draw(); }   // setPort tells everything (and Home, through homeHook)
    });
    $('#portsClose').onclick = guard(finish);
    el.onkeydown = guard(e => { if (e.key === 'Escape' && !first) finish(); });
    $('#portsTitle').focus();
  }
  function closePicker() { if (closeOpen) closeOpen(); }

  // ---------- go ----------
  function start() {
    const h = HASH_AT_START;
    if (isLink(h)) {   // a share or notification link: the map, as always, with Home one step back (v0.29.1). Its own code reads the link:
      // #spots= and #crew= are read (and cleared) by now; a #chat= or #bite= is read a moment later, so it stays on the map's step
      const top = location.hash ? location.href : addr('map');
      history.replaceState({ sfc: 'home', d: 0 }, '', addr('home')); history.pushState({ sfc: 'map', d: 1 }, '', top);
      depth = 1; trail.push('home', 'map'); show('map'); return;
    }
    const s = secOf(h), was = history.state;
    if (was && was.sfc === s && typeof was.d === 'number') {   // a reload: the same step of the same visit
      depth = was.d; trail[depth] = s; show(s);
      if (was.sub && !dead) {   // fixes-nav (Dec 14): and that step's own screen (a catch's details, Bring in, save out); one that can't come back (a chat) is stepped off, so Back works
        let shown = false; if (PG && PG.step && cur === s) try { shown = !!PG.step(s, was.sub, was.id || null); } catch (e) { console.error(e); }
        if (!shown && !dead) history.back();
      }
      return;
    }
    if (s === 'settings') want = named(h);
    if (s !== 'home') { history.replaceState({ sfc: 'home', d: 0 }, '', addr('home')); history.pushState({ sfc: s, d: 1 }, '', addr(s)); depth = 1; trail.push('home', s); }
    else { history.replaceState({ sfc: 'home', d: 0 }, '', addr('home')); depth = 0; trail.push('home'); }
    show(s);
  }
  // the section pages (pages.js, v0.31.0): their own piece, with their own switches (CFG.pages). They draw a section that is a page and
  // the bottom bar; everything else stays Home's. A mistake in them takes them out (PG = null) and the section is shown the old way.
  if (typeof window.sfcPagesStart === 'function') try {
    PG = window.sfcPagesStart(A, { go, back, step, quiet, toMap, tileOn, lineCells, nextTide, nextMorning, port, portSet, fcKey, ageWords, ageSaid, ICON,
      get cur() { return cur; }, get depth() { return depth; }, get trail() { return trail; }, get dataReady() { return dataReady; }, get failed() { return failed; },
      onDead: () => { PG = null; if (dead) return; const s = cur; cur = null; show(s); },
      reshow: () => { if (dead) return; const s = cur; cur = null; show(s); } }) || null;   // review, Dec 14: one page taken out while it shows: its section again, the old way
    if (PG) undo.push(() => { const p = PG; PG = null; if (p) p.uninstall(); });
  } catch (e) { console.error('the section pages couldn’t start', e); PG = null; }
  start(); if (dead) return; window.sfcHomeUp = true;
  if (window.sfcT) window.sfcT.home = { get cur() { return cur; }, go, back, lineCells, portSet, fcKey, planLine, groupsLine, get picked() { return picked; }, tiles: () => tiles().map(t => t.id),
    get picCalls() { return picCalls; }, get picRange() { return picRange; }, OUT20, knots, uninstall };

  } catch (e) { uninstall(); throw e; }   // (app.js logs it; the app is as it was without Home)
};
