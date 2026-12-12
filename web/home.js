/* Home (spec: Home screen, approved by Kyle Dec 12; "In the live app (v0.29.0)"). The first screen of every fresh start: the
   name and the home-port button, the big Map tile (today's water temperatures around the port, any marine warning, and the
   one line: wind, waves, water, current, as in Plan's Today), then a tile for each section: Groups, Plan, Log book, Settings.
   Its own piece (Bennett's rule): it talks to app.js only through homeHook() there and a few of app.js's own functions, a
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
window.addEventListener('error', () => { if (!window.sfcHomeUp) { const h = document.getElementById('home'); if (h) h.hidden = true; } });
window.sfcHomeStart = A => {
  'use strict';
  // what Home uses of app.js: its helpers and functions as they are, and its changing data through getters (A.S, A.SP, ...)
  const { $, $$, esc, store, CFG, VER_BEFORE, HASH_AT_START, verLess, tab, setSheet, sheetEl, setOpen, setClose, setPort, screenApply, crewApi, grpNew,
    harborAlert, stormHit, stormTitle, nearestObs, obsAgeH, fromDir, harborPoint, curAt, curDesc, laDay, laParts, fmtWkd, fmtClock,
    NATIVE, crewChat, crewPosts, crewTitle, crewAgo, crewChatOpen } = A;
  const brand = $('#brandHome');
  if (!CFG.homeScreen) { $('#home').hidden = true; return; }   // switched off: the SD mark stays the name (a disabled button), the tab bar stays, nothing below runs
  const TILES_ON = Object.assign({ groups: true, plan: true, log: true }, CFG.homeTiles || {});
  document.body.classList.add('homeon');
  brand.disabled = false; brand.setAttribute('aria-label', 'Saltwater Dashboard Home');

  // ---------- the home port: asked once, on a phone that never ran the app; phones from before v0.29 keep theirs ----------
  if (store.get('portSet', null) == null && VER_BEFORE && verLess(VER_BEFORE, '0.29.0')) store.set('portSet', 1);
  const portSet = () => !!store.get('portSet', 0);
  for (const s of ['#port', '#port2']) $(s).addEventListener('change', () => store.set('portSet', 1));   // Settings or Plan picks it too
  let dataReady = !!(A.SP.ports && A.SP.ports.length);
  const port = () => (dataReady ? A.SP.ports[A.S.port] || null : null);

  // ---------- the screens ----------
  const SECS = ['home', 'map', 'plan', 'log', 'groups', 'settings'];
  const SEC_OF_TAB = { today: 'plan', spots: 'plan', marks: 'log', log: 'log', groups: 'groups', layers: 'map' };
  const PANEL = { plan: 1, log: 1, groups: 1 };          // sections that are the bottom panel
  const lastTab = { plan: 'today', log: 'marks', groups: 'groups' };
  const isLink = h => /=/.test(h || '');                 // #spots=, #crew=, #chat=, #bite=
  const tileOn = s => !(s in TILES_ON) || (TILES_ON[s] && (s !== 'groups' || !!crewApi()));
  const secOf = h => { const k = String(h || '').replace(/^#/, ''); if (!k) return 'home'; return SECS.includes(k) ? (tileOn(k) ? k : 'home') : 'map'; };
  const addr = s => (s === 'home' ? location.pathname + location.search : '#' + s);
  let cur = null, depth = 0, routing = false;
  const trail = [];   // the screen at each step of this visit's history (trail[depth] is now's), so leaving a section can step back to the map

  function show(s) {
    const from = cur; cur = s; routing = true;
    try {
      document.body.dataset.sec = s;
      $('#home').hidden = s !== 'home';
      under(s === 'home');
      if (s !== 'home') closePicker();
      if (from === 'groups' && s !== 'groups') { const c = $('#crewCard'), x = c.querySelector('[data-cx]'); if (!c.hidden && x) x.click(); }   // leaving Groups closes its chat
      if (s !== 'settings' && !$('#setCard').hidden) setClose();
      if (PANEL[s]) { tab(lastTab[s]); setSheet('full'); }
      else if (sheetEl.dataset.state !== 'closed') setSheet('closed');
      if (s === 'settings') setOpen();
      theme(s === 'home');
      if (s === 'home') { homeShown(); if (from) $('#home .hname').focus({ preventScroll: true }); }   // a screen reader starts at the top of Home
      else if (from === 'home') brand.focus({ preventScroll: true });
    } finally { routing = false; }
  }
  // While Home is up, the map and everything else under it is out of reach of the keyboard and screen readers (notes, the
  // what's-new card and the night-red tint stay: they show over Home).
  const OVER = new Set(['home', 'ports', 'toast', 'newsCard', 'nightRed']);
  function under(off) { for (const el of document.body.children) if (!OVER.has(el.id) && el.tagName !== 'SCRIPT') el.inert = off; }
  function go(s) {
    if (s === cur) return;
    history.pushState({ sfc: s, d: ++depth }, '', addr(s)); trail.length = depth; trail[depth] = s;
    show(s);
  }
  function replace(s) { history.replaceState({ sfc: s, d: depth }, '', addr(s)); trail[depth] = s; show(s); }
  /** a section's panel or Settings closed on its own: back to the map if that's where it was opened from, else the map in its place */
  let afterPop = null;   // what to do once that step back has landed (the browser steps back a moment later)
  function toMap(then) {
    if (depth > 0 && trail[depth - 1] === 'map') { afterPop = then || null; history.back(); }
    else { replace('map'); if (then) then(); }
  }
  /** a close button: back where the person came from, or Home when there's nothing to go back to */
  function back() { const st = history.state; if (st && st.sfc && st.d > 0) history.back(); else go('home'); }
  function popped(hash = location.hash) {
    let st = history.state;
    if (!st || !SECS.includes(st.sfc) || typeof st.d !== 'number') {   // a new step, from a typed or tapped #address or a link: name it, so the back gesture knows it
      st = { sfc: secOf(hash), d: depth + 1 }; history.replaceState(st, '', location.href); trail.length = st.d;
    }
    depth = st.d; trail[depth] = st.sfc;
    if (st.sfc !== cur) show(st.sfc);
    if (afterPop) { const f = afterPop; afterPop = null; if (cur === 'map') f(); }
  }
  addEventListener('popstate', () => popped());
  addEventListener('hashchange', e => popped(new URL(e.newURL).hash));   // (after a link's own code has cleared the address: the step is named by then, or by the address it came with)

  // what app.js tells Home (homeHook): fresh data, a new port, and the panel, tab and Settings changes it makes on its own
  window.sfcHome = (k, v) => {
    if (k === 'ready') { dataReady = !!(A.SP.ports && A.SP.ports.length); if (closeOpen) { const first = $('#portsClose').hidden; closeOpen(); pickPort(first); } if (cur === 'home') { draw(); askIfNoPort(); } return; }
    if (k === 'draw' || k === 'port') { drawSoon(); return; }
    if (routing) return;
    if (k === 'tab') {
      const sec = SEC_OF_TAB[v]; if (!sec) return;
      if (sec === 'map') { if (cur !== 'map') go('map'); return; }   // Layers: a panel on the map
      lastTab[sec] = v;
      if (cur !== sec) go(sec);    // the stamp, a catch, a group's message: that section, a step the back gesture undoes
      return;
    }
    if (k === 'sheet' && v === 'closed' && PANEL[cur]) { toMap(); return; }   // closed, or it showed a place: the map
    if (k === 'setClosed' && cur === 'settings') {   // a Settings button that does something: back where Settings was opened, or the map
      if (depth > 0 && trail[depth - 1] && trail[depth - 1] !== 'home') history.back(); else replace('map');   // (not Home: the card it opened shows over the map)
    }
  };

  // the map's own doors
  brand.onclick = () => go('home');
  $('#btnLayers').onclick = () => {
    if (cur === 'map' && sheetEl.dataset.state !== 'closed' && !$('#p-layers').hidden) { setSheet('closed'); return; }
    const open = () => { routing = true; try { tab('layers'); setSheet('half'); } finally { routing = false; } };
    if (cur !== 'map') toMap(open); else open();   // from a section whose panel is up: the map first, then its Layers
  };
  $('#stamp').onclick = () => { lastTab.plan = 'today'; if (cur === 'plan') tab('today'); else go('plan'); };
  $('#btnSet').onclick = () => { if (cur === 'settings') back(); else go('settings'); };
  $('#setClose').onclick = () => back();
  $$('[data-set]').forEach(b => { b.onclick = () => go('settings'); });
  $$('[data-grp]').forEach(b => { b.onclick = () => go('groups'); });

  // ---------- Plan reads in the order a trip is planned, with jump buttons that stay on top (Kyle, Dec 12) ----------
  // The parts are app.js's own, moved, never changed; with Home off the Today tab keeps the order it had.
  const PARTS = [['Now', '#nowBox'], ['Wind', '#fcBox'], ['Tides', '#p-today .tidebox'], ['Current', '#curBox'], ['Best bet', '#planBox'], ['Bait', '#baitBox'], ['Counts', '#landBox'], ['Offline', '#boatBox']];
  const SMART = Object.assign({ planOrder: true, chatFirst: true, tileNews: true }, CFG.homeSmart || {});
  if (SMART.planOrder) try { arrangePlan(); } catch (e) { console.error(e); }
  function arrangePlan() {
    const pt = $('#p-today'), head = pt && pt.querySelector('.todayhead'); if (!head) return;
    const nav = document.createElement('nav'); nav.id = 'planJump'; nav.setAttribute('aria-label', 'Jump to a part of Plan');
    nav.innerHTML = PARTS.map(([label, to]) => `<button type="button" data-to="${to}">${label}</button>`).join('');
    head.after(nav);
    let after = nav;
    for (const sel of ['#headsBox', '#alertBox', '#nowBox', '#fcBox', '#upBox', '.tidebox', '#curBox', '#planBox', '#baitBox', '#landBox', '#boatBox', '#anchorBox']) {
      const el = pt.querySelector(sel); if (el) { after.after(el); after = el; }
    }
    const btns = [...nav.querySelectorAll('button')], part = b => $(b.dataset.to);
    const sync = () => btns.forEach(b => { const el = part(b); b.hidden = !el || el.hidden || getComputedStyle(el).display === 'none'; });   // a button only for a part with something to show
    const mo = new MutationObserver(sync); btns.forEach(b => { const el = part(b); if (el) mo.observe(el, { attributes: true, attributeFilter: ['hidden'] }); });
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

  // the address bar's color: Home's near-black, else the app's own (screenApply)
  function theme(home) {
    const tc = document.querySelector('meta[name="theme-color"]'); if (!tc) return;
    if (home) tc.content = '#0A0B0C'; else screenApply();
  }

  // ---------- Home ----------
  const ICON = {
    groups: '<circle cx="9" cy="8" r="3.2"/><path d="M3 19c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5"/><circle cx="17" cy="9" r="2.6"/><path d="M16 13.6c2.9.2 5 2.2 5 5"/>',
    plan: '<circle cx="12" cy="12" r="9"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    log: '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 8h6M9 12h6M9 16h3"/>',
    settings: '<path d="M4 7h10M18 7h2M4 17h4M12 17h8"/><circle cx="16" cy="7" r="2"/><circle cx="10" cy="17" r="2"/>',
  };
  // Kyle's sketch: Map on top, then Groups and Plan, then Log book and Settings; numbered in the order they show
  // Groups says what's waiting: the newest message or post of all the groups (its words only while notifications show words too)
  function groupsLine() {
    if (!A.crews.length) return 'Start a group with your fishing buddies';
    let best = null;
    for (const c of A.crews) {
      if (!NATIVE) for (const m of crewChat(c.i)) if (!best || m.ts > best.ts) best = { ts: m.ts, by: m.by, words: m.x };
      for (const q of crewPosts(c.i)) if (!best || q.ts > best.ts) best = { ts: q.ts, by: q.by, words: `${q.t === 'bite' ? 'hot bite, ' : 'spot, '}${crewTitle(q)}` };
    }
    if (!best) return 'No messages yet';
    return `${best.by}, ${crewAgo(best.ts)}${store.get('pushWords', true) !== false ? `: ${best.words}` : ''}`;
  }
  // Plan says what to plan around: the pick once a plan is made, the next tide, and the next morning's wind and seas
  const fcKey = () => { const hp = harborPoint(3); return hp ? `fc.${hp.lat},${hp.lng}` : null; };   // where the app keeps the NWS forecast for this harbor
  function nextTide() {
    const d = A.tideData; if (!Array.isArray(d)) return null;
    const now = new Date(), today = laDay(now), pn = laParts(now), nowMin = (+pn.hour % 24) * 60 + +pn.minute;
    for (const q of d) {
      const day = String(q.t).slice(0, 10), [h, m] = String(q.t).slice(11).split(':').map(Number);
      if (day > today || (day === today && h * 60 + m > nowMin)) return `${q.h ? 'High' : 'Low'} ${(+q.v).toFixed(1)} ft ${(h % 12) || 12}:${String(m).padStart(2, '0')} ${h < 12 ? 'AM' : 'PM'}`;
    }
    return null;
  }
  function nextMorning() {   // 6 to 11 AM, today's until 9 AM and tomorrow's after: the strongest wind and the biggest seas in it
    const key = fcKey(), f = key ? store.get(key, null) : null, now = Date.now();
    if (!f || !Array.isArray(f.wind) || !(now - (f.at || 0) < 12 * 36e5)) return null;   // (a forecast saved over 12 hours ago isn't one to plan on)
    const at = (ser, t) => { for (const v of ser || []) if (t >= v[0] && t < v[0] + v[1]) return v[2]; return null; };
    const today = laDay(new Date(now)), late = (+laParts(new Date(now)).hour % 24) >= 9;
    let day = null, kn = null, dir = null, ft = null;
    for (let t = Math.ceil(now / 36e5) * 36e5; t < now + 48 * 36e5; t += 36e5) {
      const d = new Date(t), h = +laParts(d).hour % 24, k = laDay(d);
      if (h < 6 || h > 11 || (k === today && late)) continue;
      if (day && k !== day) break;
      const w = at(f.wind, t); if (w == null) continue;
      day = k; if (kn == null || w / 1.852 > kn) { kn = w / 1.852; dir = at(f.dir, t); }
      const wv = at(f.wave, t); if (wv != null) ft = Math.max(ft == null ? 0 : ft, wv * 3.28084);
    }
    if (day == null) return null;
    return `${day === today ? 'This' : fmtWkd.format(new Date(day + 'T20:00:00Z'))} AM: ${dir != null ? fromDir(dir) + ' ' : ''}${Math.round(kn)} kn${ft != null ? `, ${Math.round(ft)} ft` : ''}`;
  }
  function planLine() {
    const parts = [], P = A.lastPlan, p = port();
    try {
      if (P && P.pick && p && P.port && P.port.n === p.n && laDay(P.day) >= laDay(new Date())) parts.push(`${P.best ? 'Best bet' : 'Plan'} ${fmtWkd.format(P.day)}: ${P.pick}`);
      const t = portSet() && nextTide(); if (t) parts.push(t);
      const m = portSet() && nextMorning(); if (m) parts.push(m);
    } catch (e) { console.error(e); }
    return parts.slice(0, 2);   // each on its own line of the tile
  }
  function tiles() {
    let n = 0, g = 'Group chats, hot bites, live spots'; try { n = A.crews.length ? grpNew() : 0; if (SMART.tileNews) g = groupsLine(); } catch (e) { n = 0; }
    return [
      { id: 'groups', title: 'Groups', sub: g, dot: n },
      { id: 'plan', title: 'Plan', sub: 'Today’s details for your port, and spots', lines: SMART.tileNews ? planLine() : [] },
      { id: 'log', title: 'Log book', sub: 'Your marks and catches' },
      { id: 'settings', title: 'Settings', sub: 'Home port, boat, backups' },
    ].filter(t => tileOn(t.id));
  }
  function drawTiles() {
    const list = tiles(), el = $('#tiles');
    const html = list.map((t, i) => `<button type="button" class="htile${list.length % 2 && i === list.length - 1 ? ' wide' : ''}" data-go="${t.id}">
      <span class="hinner"><span class="htop"><b class="hnum">${i + 2}</b>${t.dot ? `<span class="hdot" aria-label="${t.dot} new">${t.dot > 9 ? '9+' : t.dot}</span>` : ''}<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">${ICON[t.id]}</svg></span>
      <b class="htname">${esc(t.title)}</b><span class="htsub">${t.lines && t.lines.length ? t.lines.map(l => `<span class="hl">${esc(l)}</span>`).join('<span class="hsep"> · </span>') : esc(t.sub)}</span></span></button>`).join('');
    if (html !== tilesWas) { el.innerHTML = html; tilesWas = html; }   // redrawn only when it changed, so a focused tile keeps its focus
  }
  let tilesWas = '';
  $('#tiles').onclick = e => {
    const b = e.target.closest('[data-go]'); if (!b) return;
    go(b.dataset.go);
    // in exactly one group, Groups opens its chat at once (the website: the iPhone app has no chat yet); closing it leaves the Groups list
    if (SMART.chatFirst && b.dataset.go === 'groups' && cur === 'groups' && !NATIVE && A.crews.length === 1 && !A.crews[0].gone) { try { crewChatOpen(A.crews[0].i); } catch (err) { console.error(err); } }
  };
  $('#mapTile').onclick = e => { e.preventDefault(); go('map'); };
  $('#portBtn').onclick = () => pickPort(false);

  function drawPort() {
    const p = port(), b = $('#portBtn'), set = p && portSet();
    b.querySelector('.hpn').textContent = set ? p.n : dataReady ? 'Pick a port' : 'Loading…';
    b.setAttribute('aria-label', set ? `Home port: ${p.n}. Change it` : 'Pick your home port');
  }

  // the one line (F8's, on Home): the same buoys and current as Plan's Today, read just outside the harbor
  const OLD_H = 1.5;
  const ageWords = h => (h < 48 ? `${Math.round(h)} h old` : `${Math.round(h / 24)} days old`);
  const windWord = kn => (kn < 1 ? 'Calm' : kn < 10 ? 'Light' : kn < 15 ? 'Moderate' : kn < 20 ? 'Fresh' : 'Strong');
  // the nearest buoy's reading within 25 nm, unless it's over 12 hours old (Plan's Today drops those too: then { stale })
  function young(key, tkey) {
    const o = nearestObs(harborPoint(), key, 25); if (!o) return null;
    const h = obsAgeH(o[tkey]); return h > 12 ? { stale: true } : { o, h };
  }
  const why = r => (!A.NOW ? 'Didn’t load' : r && r.stale ? 'Over 12 h old' : 'None nearby');   // short: a cell is a quarter of a phone
  function lineCells() {
    const p = port(), hp = harborPoint(); if (!p || !hp) return null;
    const cells = [], words = [], none = (label, sub) => cells.push({ label, value: '—', sub, old: true });
    const wd = A.NOW && young('windKn', 'windT');
    if (wd && wd.o) {
      const kn = Math.round(wd.o.windKn), dir = fromDir(wd.o.windDir), old = wd.h > OLD_H;
      cells.push({ label: 'Wind', value: kn < 1 ? 'CALM' : `${dir ? dir + ' ' : ''}${kn} KN`, sub: old ? ageWords(wd.h) : windWord(wd.o.windKn), old });
      words.push(kn < 1 ? 'calm wind' : `${windWord(wd.o.windKn).toLowerCase()} ${dir ? dir + ' ' : ''}wind ${kn} knots`);
    } else none('Wind', why(wd));
    const wv = A.NOW && young('waveFt', 'waveT');
    if (wv && wv.o) {
      const old = wv.h > OLD_H;
      cells.push({ label: 'Waves', value: `${wv.o.waveFt.toFixed(1)} FT`, sub: old ? ageWords(wv.h) : wv.o.waveS ? `${Math.round(wv.o.waveS)} s period` : 'Height', old });
      words.push(`waves ${wv.o.waveFt.toFixed(1)} feet${wv.o.waveS ? ` at ${Math.round(wv.o.waveS)} seconds` : ''}`);
    } else none('Waves', why(wv));
    const wt = A.NOW && young('waterF', 'waterT'), sat = !(wt && wt.o) && A.temp ? A.temp(hp.lat, hp.lng) : null;
    if (wt && wt.o) {
      const old = wt.h > OLD_H;
      cells.push({ label: 'Water', value: `${wt.o.waterF.toFixed(1)}°`, sub: old ? ageWords(wt.h) : 'Surface', old });
      words.push(`water ${wt.o.waterF.toFixed(1)} degrees`);
    } else if (sat != null && Number.isFinite(sat)) {   // no buoy near: the temperature map at the same point
      cells.push({ label: 'Water', value: `${sat.toFixed(1)}°`, sub: 'Satellite map', old: false });
      words.push(`water ${sat.toFixed(1)} degrees on the satellite map`);
    } else none('Water', why(wt));
    const c = curAt(hp.lat, hp.lng), d = c ? curDesc(c) : null;
    if (d) {
      const bound = d.word === 'Slack' ? 'Under 0.1 kn' : d.word === 'Cross-current' ? 'Across the coast' : d.along > 0 ? 'Northbound' : 'Southbound';
      cells.push({ label: 'Current', value: d.word.toUpperCase(), sub: bound, old: false });
      words.push(`current ${d.word.toLowerCase()}`);
    } else none('Current', A.C || p.mx ? 'None here' : 'Didn’t load');
    const s = words.length ? words.join(', ') : 'no readings near the harbor right now';
    return { cells, sentence: `At ${p.n}: ${s[0].toUpperCase()}${s.slice(1)}.` };
  }
  function drawLine() {
    const el = $('#line'), l = dataReady && portSet() ? lineCells() : null;
    if (!l) { el.innerHTML = `<span class="hwait">${dataReady ? (portSet() ? 'No harbor picked' : 'Pick your home port to see the wind, waves, water and current outside it.') : 'Loading today’s readings…'}</span>`; el.setAttribute('aria-label', ''); return; }
    el.setAttribute('aria-label', l.sentence);
    el.innerHTML = l.cells.map(c => `<span class="hcell"><span class="hlab">${esc(c.label)}</span><b class="hval">${esc(c.value)}</b><span class="hsub${c.old ? ' old' : ''}">${esc(c.sub)}</span></span>`)
      .join('<span class="hrule" aria-hidden="true"></span>');
  }

  // the chip: the same order as the stamp up top (a warning for the harbor, a storm near, an advisory, warnings not checked)
  function drawAlert() {
    const chip = $('#warnChip'), t = chip.querySelector('.ht'), now = Date.now();
    let hw = null, hs = null; try { hw = harborAlert(); hs = A.STORMS.length && !(hw && hw.rank > 2) ? stormHit() : null; } catch (e) { /* not loaded */ }
    const unchecked = !hw && !hs && A.alertsTried && now - A.alertsAt > 30 * 60e3;
    chip.hidden = !(hw || hs || unchecked) || !portSet();
    if (chip.hidden) return;
    if (hw && hw.rank > 2) { chip.className = 'hchip warn'; t.textContent = hw.label; }
    else if (hs) { chip.className = 'hchip warn'; t.textContent = stormTitle(hs); }
    else if (hw) { chip.className = 'hchip adv'; t.textContent = hw.label; }
    else { chip.className = 'hchip unchecked'; t.textContent = A.alertsAt ? `Warnings not checked since ${when(A.alertsAt)}` : 'Warnings couldn’t be checked'; }
  }
  const when = ms => `${laDay(new Date(ms)) === laDay(new Date()) ? '' : fmtWkd.format(ms) + ' '}${fmtClock.format(ms)}`;

  // the picture: today's temperatures about 20 miles across, centered a little offshore of the port, on its own color scale
  function drawPicture() {
    const cv = $('#homePic'), ctx = cv.getContext('2d'), age = $('#ageChip'), p = port();
    if (!ctx || !p || !A.temp || !A.D || !portSet()) { age.hidden = true; picKey = ''; if (ctx) { cv.width = cv.clientWidth || 358; cv.height = cv.clientHeight || 226; } return; }
    const W = Math.round(cv.clientWidth || 358), H = Math.round(cv.clientHeight || 226), key = `${A.D.built}|${A.S.port}|${W}x${H}|${A.palNow}`;
    const asof = Date.parse(A.D.asof || A.D.built), h = (Date.now() - asof) / 36e5;
    age.hidden = !Number.isFinite(asof); age.classList.toggle('old', !(h <= 24));
    age.querySelector('.ht').textContent = `Temps ${when(asof)}`;
    if (key === picKey) return;   // the picture only changes with the data, the port, the size or the color-blind colors
    picKey = key; cv.width = W; cv.height = H;
    const c = harborPoint(4), lonSpan = 0.72, latSpan = lonSpan * Math.cos(c.lat * Math.PI / 180) * H / W;
    const lon0 = c.lng - lonSpan / 2, lat1 = c.lat + latSpan / 2, X = lon => (lon - lon0) / lonSpan * W, Y = lat => (lat1 - lat) / latSpan * H;
    // land first, from the chart's own coastline and islands (the temperature grid runs on over land, smoothed), then the water under it
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, W, H); ctx.fillStyle = '#1E2125';
    for (const r of [A.D.land, ...(A.D.rings || [])]) {
      if (!Array.isArray(r) || r.length < 3) continue;
      ctx.beginPath(); r.forEach(([lo, la], k) => (k ? ctx.lineTo(X(lo), Y(la)) : ctx.moveTo(X(lo), Y(la)))); ctx.closePath(); ctx.fill();
    }
    const img = ctx.getImageData(0, 0, W, H), land = k => img.data[k] > 15;   // (a coastline pixel counts as land when it's more than half covered)
    const at = (x, y) => A.temp(lat1 - y / H * latSpan, lon0 + x / W * lonSpan);
    const vals = [];
    for (let y = 0; y < H; y += 6) for (let x = 0; x < W; x += 6) { if (land((y * W + x) * 4)) continue; const v = at(x, y); if (v != null && Number.isFinite(v)) vals.push(v); }
    vals.sort((a, b) => a - b);
    const lo = vals.length ? vals[Math.floor(vals.length * 0.02)] : 60, hi = vals.length ? Math.max(lo + 2, vals[Math.ceil(vals.length * 0.98) - 1]) : 75, lut = A.SST;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const k = (y * W + x) * 4;
      if (land(k)) { img.data[k] = 30; img.data[k + 1] = 33; img.data[k + 2] = 37; img.data[k + 3] = 255; continue; }   // land, #1E2125
      const v = at(x, y);
      if (v == null || !Number.isFinite(v)) { img.data[k] = 21; img.data[k + 1] = 23; img.data[k + 2] = 26; }   // no temperature here
      else { const n = Math.max(0, Math.min(255, Math.round((v - lo) / (hi - lo) * 255))) * 3; img.data[k] = lut[n]; img.data[k + 1] = lut[n + 1]; img.data[k + 2] = lut[n + 2]; }
      img.data[k + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    const hx = X(p.lon), hy = Y(p.lat);   // the harbor: an orange dot
    ctx.beginPath(); ctx.arc(hx, hy, 6, 0, 2 * Math.PI); ctx.fillStyle = '#FF5A1F'; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = '#0A0B0C'; ctx.stroke();
    cv.setAttribute('aria-label', `Water temperatures around ${p.n}, ${lo.toFixed(0)} to ${hi.toFixed(0)}°F`);
  }
  let picKey = '';

  function draw() { drawPort(); drawTiles(); drawLine(); drawAlert(); drawPicture(); }
  let drawT = 0;   // fresh data often comes in bursts: one redraw for each burst
  function drawSoon() { if (drawT) return; drawT = setTimeout(() => { drawT = 0; if (cur === 'home') draw(); }, 60); }
  let picked = 0;
  function homeShown() { draw(); askIfNoPort(); }
  setInterval(() => { if (cur === 'home' && document.visibilityState === 'visible') draw(); }, 60e3);   // ages and the warning keep up

  // ---------- the port picker: the one-time question, the port button's, and Settings' select stays as it was ----------
  let closeOpen = null;
  function askIfNoPort() { if (cur === 'home' && dataReady && !portSet() && !closeOpen) pickPort(true); }
  function pickPort(first) {
    const el = $('#ports'), list = $('#portList');
    $('#portsIntro').textContent = first ? 'Pick the harbor you fish out of. Home shows the wind, waves, water and current just outside it, and distances and tides start there. You can change it any time.'
      : 'Home shows the wind, waves, water and current just outside the harbor you pick.';
    $('#portsClose').hidden = first;
    const order = A.SP.ports.map((p, i) => i).sort((a, b) => A.SP.ports[b].lat - A.SP.ports[a].lat);   // north to south, as in Settings
    list.innerHTML = dataReady ? order.map(i => `<li><button type="button" data-i="${i}" aria-pressed="${portSet() && i === A.S.port}">${esc(A.SP.ports[i].n)}${A.SP.ports[i].mx ? ' <small>Mexico</small>' : ''}</button></li>`).join('')
      : '<li class="hwait">Loading the harbors…</li>';
    el.hidden = false; $('#home').inert = true;   // the question is all there is until it's answered or closed
    const finish = () => { el.hidden = true; $('#home').inert = false; closeOpen = null; if (cur === 'home') $('#portBtn').focus({ preventScroll: true }); };
    closeOpen = finish;
    list.onclick = e => {
      const b = e.target.closest('button[data-i]'); if (!b) return;
      store.set('portSet', 1); picked++; finish();
      if (+b.dataset.i !== A.S.port) setPort(b.dataset.i); else draw();   // setPort tells everything (and Home, through homeHook)
    };
    $('#portsClose').onclick = finish;
    el.onkeydown = e => { if (e.key === 'Escape' && !first) finish(); };
    $('#portsTitle').focus();
  }
  function closePicker() { if (closeOpen) closeOpen(); }

  // ---------- go ----------
  function start() {
    const h = HASH_AT_START;
    if (isLink(h)) { history.replaceState({ sfc: 'map', d: 0 }, '', location.href); trail[0] = 'map'; show('map'); return; }   // a share or notification link: the map, as always; its own code reads the link
    const s = secOf(h), was = history.state;
    if (was && was.sfc === s && typeof was.d === 'number') { depth = was.d; trail[depth] = s; show(s); return; }   // a reload: the same step of the same visit
    if (s !== 'home') { history.replaceState({ sfc: 'home', d: 0 }, '', addr('home')); history.pushState({ sfc: s, d: 1 }, '', addr(s)); depth = 1; trail.push('home', s); }
    else { history.replaceState({ sfc: 'home', d: 0 }, '', addr('home')); depth = 0; trail.push('home'); }
    show(s);
  }
  start(); window.sfcHomeUp = true;
  if (window.sfcT) window.sfcT.home = { get cur() { return cur; }, go, back, lineCells, portSet, fcKey, planLine, groupsLine, get picked() { return picked; }, tiles: () => tiles().map(t => t.id) };
};
