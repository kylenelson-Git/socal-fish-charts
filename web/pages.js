/* The section pages (spec: "Section dashboards: the requirement", Kyle Dec 12; v0.31.0, slice 1). Plan, and later Log book, Groups
   and Settings, open as full pages in the Home look (Round 8 board D), made of cards a thumb can tap; each card shows today's
   numbers and opens, in place, the detail the app already has (the same boxes, moved, never changed). A bar along the bottom of
   Home and the pages (board A) moves between sections; the map keeps its own look, with a Home button and a chat bubble in its top bar.
   Its own piece: home.js starts it (window.sfcPagesStart) and asks it to draw a section; each part has its own
   switch in app.js (CFG.pages: frame, plan, trip), and a part switched off is exactly as in v0.29.1. A mistake in here takes the
   pages out (everything moved goes back) and Home shows that section the old way. Only finished sections are pages: Log book,
   Groups and Settings open as before until their slices are built. Tests: tools/test_pages.py. */
window.sfcPagesStart = (A, H) => {
  'use strict';
  const { $, $$, esc, store, CFG, tab, setSheet, sheetEl, laDay, fmtWkd, fmtClock, lab } = A;
  const ON = Object.assign({ frame: false, plan: false, trip: false, log: false }, CFG.pages || {});
  ON.trip = ON.trip && ON.plan;   // Trip plan is a tab of the Plan page
  ON.spots = !!ON.spots && ON.plan;   // and so is Spots (Dec 23; app.js draws its rows)
  ON.log = ON.log && ON.frame;   // the Log book page (logpage.js, v0.33.0) lives with the bottom bar
  ON.settings = ON.settings && ON.frame;   // the Settings page (Dec 14) lives with the bottom bar too
  ON.groups = ON.groups && ON.frame;   // the Groups page (Dec 14, layout A) too
  // v0.34.0: app.css's Night rules apply under the page only in the dark styles (see darkRules)
  const DARK = ':where(html:not([data-sd="day"]):not([data-sd="sun"]) #hpage)', DARK_ID = 'html:not([data-sd="day"]):not([data-sd="sun"]) #hpage';
  if (!ON.frame && !ON.plan) return null;

  // ---------- the own-piece rule: everything changed outside this file is put back by uninstall() ----------
  let dead = false;
  const undo = [];
  function uninstall() {
    if (dead) return; dead = true;
    while (undo.length) { const f = undo.pop(); try { f(); } catch (e) { console.error(e); } }
    if (window.sfcT) delete window.sfcT.pages;
  }
  const fail = e => { console.error('the section pages stopped', e); uninstall(); try { H.onDead(); } catch (e2) { console.error(e2); } };
  const guard = f => function (...a) { if (dead) return undefined; try { return f.apply(this, a); } catch (e) { fail(e); return undefined; } };
  const make = (tag, props, parent) => { const el = Object.assign(document.createElement(tag), props || {}); if (parent) parent.appendChild(el); undo.push(() => el.remove()); return el; };
  const moveInto = (el, parent, before) => {   // moved for the page, put back where it was
    if (!el) return; const was = el.parentNode, next = el.nextSibling;
    parent.insertBefore(el, before || null); undo.push(() => { if (was) was.insertBefore(el, next && next.parentNode === was ? next : null); });
  };
  const svg = (d, w = 24) => `<svg viewBox="0 0 24 24" width="${w}" height="${w}" aria-hidden="true">${d}</svg>`;
  const ic = n => `<i class="ic ic-${n}" aria-hidden="true"></i>`;   // Kyle's printmaker icons, in the look's ink (home.css)
  const ICONS = Object.assign({}, H.ICON, {
    home: '<path d="M4 11 12 4l8 7"/><path d="M6 10v10h4v-6h4v6h4V10"/>',
    map: '<path d="M3 6.5 9 4l6 2.5L21 4v13.5L15 20l-6-2.5L3 20z"/><path d="M9 4v13.5M15 6.5V20"/>',
    chat: '<path d="M4 5h16v11H9l-5 4z"/>',
    chev: '<path d="m6 9 6 6 6-6"/>', right: '<path d="m9 6 6 6-6 6"/>',
    flag: '<path d="M5 3v18"/><path d="M6 4h13L6 9.5z" fill="currentColor"/>',
  });
  document.body.classList.add('pgon'); undo.push(() => document.body.classList.remove('pgon'));
  try { // (starting: a mistake puts everything back, and home.js carries on without pages)

  // ---------- the frame: the bottom bar, and the map's Home button and chat bubble ----------
  const unread = () => { try { return A.crews.length ? A.grpNew() : 0; } catch (e) { return 0; } };
  const groupsOn = () => H.tileOn('groups');
  let bar = null, chat = null;
  if (ON.frame) {
    document.body.classList.add('pgframe'); undo.push(() => document.body.classList.remove('pgframe'));
    bar = make('nav', { id: 'hbar', className: 'hbar' }, document.body);
    bar.setAttribute('aria-label', 'Sections'); bar.hidden = true;
    const ITEMS = [['home', 'Home'], ['map', 'Map'], ['plan', 'Plan'], ['log', 'Log book'], ['groups', 'Groups']];
    const BAR_IC = { map: 'chart', plan: 'tripplan', log: 'fishing', groups: 'groups' };   // Kyle's printmaker icons (Home keeps its house)
    bar.innerHTML = ITEMS.map(([k, t]) => `<button type="button" data-bar="${k}"><span class="hbi">${BAR_IC[k] ? ic(BAR_IC[k]) : svg(ICONS[k])}<span class="hbadge" hidden></span></span><span class="hbt">${t}</span></button>`).join('');
    bar.onclick = guard(e => {
      const b = e.target.closest('[data-bar]'); if (!b) return; const s = b.dataset.bar;
      if (s === H.cur) { if (s !== 'home' && covers()) (LOG && LOG.covers() ? LOG.el : GRP && GRP.covers() ? GRP.el : SET && SET.covers() ? SET.el : $('#hpage')).scrollTo({ top: 0 }); return; }
      if (s === 'home' && H.depth > 0 && H.trail[H.depth - 1] === 'home') { history.back(); return; }   // Home is one step back: the back gesture's way, so the history doesn't grow
      H.go(s);
    });
    // the map's Home button: the SD mark becomes a house and the word Home (the name shows on Home itself)
    const brand = $('#brandHome'), lbl = brand.getAttribute('aria-label');
    const hb = make('span', { className: 'phome' }, brand); hb.setAttribute('aria-hidden', 'true'); hb.innerHTML = `${svg(ICONS.home, 24)}`;
    brand.setAttribute('aria-label', 'Home'); undo.push(() => brand.setAttribute('aria-label', lbl || 'Saltwater Dashboard Home'));
    // the chat bubble: Groups, with the unread count Home's Groups tile shows; hidden with no groups
    chat = make('button', { id: 'hchat', type: 'button', className: 'hchat' });
    brand.parentNode.after(chat); chat.hidden = true;
    chat.innerHTML = `${ic('chat')}<span class="hbadge" hidden></span>`;
    chat.onclick = guard(() => H.go('groups'));
  }
  function drawFrame() {
    if (!ON.frame) return;
    const n = unread(), gon = groupsOn();
    const label = n > 9 ? '9+' : String(n);
    for (const b of $$('#hbar [data-bar]')) {
      const s = b.dataset.bar, on = s === H.cur && covers();
      b.hidden = (s === 'plan' || s === 'log' || s === 'groups') && !H.tileOn(s);
      b.classList.toggle('on', on); if (on) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
      const d = b.querySelector('.hbadge');
      if (s === 'groups') { d.hidden = !(n > 0); d.textContent = label; b.setAttribute('aria-label', n > 0 ? `Groups, ${n} new` : 'Groups'); }
    }
    chat.hidden = !(gon && A.crews.length > 0);
    const cb = chat.querySelector('.hbadge'); cb.hidden = !(n > 0); cb.textContent = label;
    chat.setAttribute('aria-label', n > 0 ? `Group chats, ${n} new` : 'Group chats');
  }
  function showBar(on) { if (bar) { bar.hidden = !on; document.body.classList.toggle('hbarup', on); } }
  undo.push(() => document.body.classList.remove('hbarup'));

  // ---------- the Plan page ----------
  let page = null, mode = null, cardsWere = null;   // mode: 'page' (the page shows), 'panel' (a part that isn't a page: the old panel), null
  let LOG = null;   // the Log book page (logpage.js): its own file, started below
  let SET = null;   // the Settings page (below): null when it's off or a mistake took it out, and then Settings is the old card
  let GRP = null;   // the Groups page (below): null when it's off or a mistake took it out, and then Groups is the old sheet
  const owns = s => (s === 'plan' && ON.plan && !!page) || (s === 'log' && !!LOG) || (s === 'settings' && !!SET) || (s === 'groups' && !!GRP);
  const covers = () => (!!page && !page.hidden) || !!(LOG && LOG.covers()) || !!(SET && SET.covers()) || !!(GRP && GRP.covers());
  const open = {};   // which cards are open, for this visit
  const UNDER = ['top', 'map', 'modes', 'tools', 'legend', 'sheet', 'readout', 'lowLeft', 'low', 'optPanel', 'credCard', 'routebar', 'navbar', 'ndAct', 'navAsk', 'navBack', 'anchorBar', 'cross', 'recPill', 'driftBack', 'tempWarning', 'tempColors'];   // the map, out of reach while a page covers it
  if (ON.plan) buildPlan();
  function buildPlan() {
    const pt = $('#p-today'); if (!pt) return;
    page = make('section', { id: 'hpage', className: 'hpg' }, document.body);
    page.hidden = true; page.setAttribute('aria-labelledby', 'hpgTitle');
    const trip = ON.trip || !!$('#p-trip');   // the Trip plan tab: the page's, or v0.29.1's panel
    page.innerHTML = `<header class="hpghead"><h1 id="hpgTitle" tabindex="-1"><img class="planIcon" width="36" height="36" src="icons/apple-touch-icon.png" alt="">Plan</h1>
      ${ON.frame ? '' : `<button type="button" class="hpgbtn" id="hpgHome" aria-label="Home">${svg(ICONS.home, 22)}</button>`}
      <button type="button" class="hpgbtn" id="hpgSet" aria-label="Settings">${ic('settings')}</button></header>
      <div class="hpgtabs" role="group" aria-label="Plan">
        <button type="button" data-pt="today">Today</button>${trip ? '<button type="button" data-pt="trip">Trip plan</button>' : ''}<button type="button" data-pt="spots">Spots</button></div>
      <div class="hpgpanes" id="hpgPanes"></div>`;
    const panes = $('#hpgPanes');
    page.querySelector('.hpgtabs').onclick = guard(e => { const b = e.target.closest('[data-pt]'); if (b) tab(b.dataset.pt); });   // app.js's own tab(): Home hears it and shows that part
    $('#hpgSet').onclick = guard(() => H.go('settings'));
    if ($('#hpgHome')) $('#hpgHome').onclick = guard(() => H.back());
    // Today: v0.29.1's panel itself, moved onto the page, its parts wrapped in cards
    moveInto(pt, panes);
    const was = [...pt.children]; undo.push(() => { for (const el of was) pt.appendChild(el); });   // (its own order back, cards gone)
    const grid = make('div', { className: 'hcards' }); const head = pt.querySelector('.todayhead');
    if (head) head.after(grid); else pt.prepend(grid);
    const bodyOf = {};
    const CARDS = [
      ['warn', 'Warnings', ['#headsBox', '#alertBox']], ['now', 'Now', ['#nowBox']], ['wind', 'Wind and seas · next 48 h', ['#fcBox', '#upBox']],
      ['tides', 'Tides', ['#p-today .tidebox']], ['cur', 'Current', ['#curBox'], 1], ['bait', 'Live bait', ['#baitBox'], 1],
      ['counts', 'Fish counts', ['#landBox'], 1], ['offline', 'Offline', ['#boatBox', '#anchorBox'], 1], ['chart', 'Water temperature chart', null],
    ];
    for (const [k, title, sels, half] of CARDS) {
      const c = document.createElement('div'); c.className = `hcard${half ? ' half' : ''}`; c.dataset.card = k; grid.appendChild(c);
      c.innerHTML = `<button type="button" class="hcbtn" id="hch-${k}" aria-expanded="false" aria-controls="hcb-${k}"><span class="hcin">
          <span class="hctop"><span class="hclab">${esc(title)}</span><span class="hcaside"></span>${svg(ICONS.chev, 20)}</span><span class="hcsum"></span></span></button>
        <div class="hcbody" id="hcb-${k}" role="region" aria-labelledby="hch-${k}" hidden><p class="hcnone" hidden></p></div>`;
      const body = c.querySelector('.hcbody'); bodyOf[k] = body;
      const boxes = sels ? sels.map(s => pt.querySelector(s)) : (() => {   // the chart card: what the panel says of today's temperature chart, and the buoys
        const tbl = $('#buoyTable'), h2 = tbl && tbl.previousElementSibling; return [$('#h1'), $('#lede'), $('#facts'), h2 && h2.tagName === 'H2' ? h2 : null, tbl];
      })();
      for (const b of boxes) if (b) body.appendChild(b);
      c.querySelector('.hcbtn').onclick = guard(() => toggle(k));
    }
    // Trip plan: the planner (#planBox), on its own pane
    if (ON.trip) {
      let tp = $('#p-trip');
      if (!tp) { tp = make('div', { className: 'panel', id: 'p-trip' }); tp.hidden = true; moveInto($('#planBox'), tp); }   // (Home's plan order off: the planner was in Today)
      moveInto(tp, panes);
    }
    if (ON.spots) moveInto($('#p-spots'), panes);   // Spots: app.js's own list, on its own pane
    cardsWere = bodyOf;
    darkRules();
  }
  if (ON.log && typeof window.sfcLogPage === 'function') {   // a mistake starting it leaves Log book the old way; the rest of the pages go on
    try { LOG = window.sfcLogPage(A, H, { make, guard, svg, ICONS, undo, setUnder: on => setUnder(on), showBar: on => showBar(on) }) || null; }
    catch (e) { console.error('the Log book page couldn’t start', e); LOG = null; }
  }
  if (ON.settings) SET = buildSettings();
  if (ON.groups) GRP = buildGroups();

  // ---------- the Settings page (spec: "Groups and Settings pages: the requirement", 5 to 12; Kyle Dec 14, 9:52 AM; mockup approved 11:46 AM) ----------
  // The ship's wheel (the map's and the Plan page's), Home's Settings tile, #settings and every [data-set] button open Settings as a page in
  // the Log book page's look: a big title with the accent mark, Back at the header's right (the old card's own close button, #setClose,
  // moved: home.js steps back with it as before), the bottom bar with no section marked, and one card per section of the old card. The
  // controls are the old card's own elements, moved, so every handler in app.js and home.js keeps working and saves at once; app.js's
  // setOpen() still fills them in and its setClose() still says where to go back to (home.js, 'setClosed'). The emptied card is kept out of
  // sight while the page is in (body.hseton). Its own switch (CFG.pages.settings, needs frame): off is the old card exactly as before. Its own
  // undo (the own-piece rule): a mistake in here puts every part back in the old card in its order and takes only this page out; the other
  // pages go on, and Settings opens the old way. Tests: tools/test_settings_page.py.
  function buildSettings() {
    const sundo = []; let gone = false;
    function off(e) {
      if (gone) return; gone = true;
      if (e) console.error('the Settings page stopped; Settings opens the old way', e);
      const was = (() => { const g = document.getElementById('hset'); return !!g && !g.hidden; })();   // review, Dec 14: taken out while it showed
      while (sundo.length) { const f = sundo.pop(); try { f(); } catch (e2) { console.error(e2); } }
      if (SET && SET.off === off) SET = null;
      if (window.sfcT) delete window.sfcT.setpage;
      if (was && e) { setUnder(false); try { if (H.reshow) H.reshow(); } catch (e2) { console.error(e2); } }   // Settings again, the old way, with the map in reach
    }
    undo.push(() => off(null));   // the pages taken out: this goes too
    const sg = f => function (...a) { if (gone || dead) return undefined; try { return f.apply(this, a); } catch (e) { off(e); return undefined; } };
    try {
      const card = $('#setCard'), head = card && card.querySelector('.lf-head'), x = $('#setClose');
      if (!card || !head || !x) return null;
      const el = document.createElement('section'); el.id = 'hset'; el.className = 'hset'; el.hidden = true; el.setAttribute('aria-labelledby', 'hsetTitle');
      el.innerHTML = '<header class="hsethead"><h1 id="hsetTitle" tabindex="-1"><i class="hsetmark" aria-hidden="true"></i>Settings</h1></header><div class="hsetcards" id="hsetCards"></div>';
      document.body.appendChild(el); sundo.push(() => el.remove());
      const kids = [...card.children];   // the old card's own order, put back as it was
      sundo.push(() => { for (const k of kids) card.appendChild(k); });
      document.body.classList.add('hseton'); sundo.push(() => document.body.classList.remove('hseton'));
      // Back: the old card's close button, in the header's right where Log book has Backup
      const xWas = { cls: x.className, html: x.innerHTML, label: x.getAttribute('aria-label') };
      el.querySelector('.hsethead').appendChild(x);
      sundo.push(() => { head.appendChild(x); x.className = xWas.cls; x.innerHTML = xWas.html; if (xWas.label == null) x.removeAttribute('aria-label'); else x.setAttribute('aria-label', xWas.label); });
      x.className = 'hsetbtn'; x.innerHTML = `${svg('<path d="m15 18-6-6 6-6"/>', 20)}<span>Back</span>`; x.setAttribute('aria-label', 'Back');
      // the words on the page (spec 12): no "safe", and the section is Groups (the old card keeps its words)
      const reword = (node, from, to) => {
        if (!node) return;
        const w = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
        for (let t = w.nextNode(); t; t = w.nextNode()) if (t.nodeValue.includes(from)) { const was = t.nodeValue, tn = t; tn.nodeValue = was.replace(from, to); sundo.push(() => { tn.nodeValue = was; }); }
      };
      const relabel = (node, to) => { if (!node) return; const was = node.getAttribute('aria-label'); node.setAttribute('aria-label', to); sundo.push(() => { if (was == null) node.removeAttribute('aria-label'); else node.setAttribute('aria-label', was); }); };
      const grp = $('#setGroup');
      reword(grp && grp.querySelector('h2'), 'Code groups', 'Groups');
      reword(grp, 'your code groups', 'your groups');
      relabel($('#setMe'), 'Your name in groups');
      reword($('#lCvd') && $('#lCvd').closest('label'), 'Color-blind safe colors', 'Color-blind friendly colors');
      reword($('#setBkNote'), 'A backup is how you keep them safe and move them to a new phone.', 'A backup keeps a copy of them, and is how you move them to a new phone.');
      // one card per section, in the old card's order: a heading starts one; Code groups (#setGroup) is a card of its own, shown only when it is
      const cards = $('#hsetCards'), secs = []; let cur = null;
      for (const k of kids) {
        if (k === head) continue;
        if (k.id === 'setTop') { cards.appendChild(k); continue; }   // another site's card: first, with cards of its own (app.js)
        if (k.tagName === 'H2') { cur = { els: [k] }; secs.push(cur); continue; }
        if (k.id === 'setGroup') { cur = { els: [k] }; secs.push(cur); continue; }
        if (cur) cur.els.push(k); else { cur = { els: [k] }; secs.push(cur); }
      }
      for (const sec of secs) {
        const c = document.createElement('div'), inner = document.createElement('div'); c.className = 'hsetcard'; c.appendChild(inner); cards.appendChild(c);
        for (const k of sec.els) inner.appendChild(k);
        if (sec.els[0].id === 'setGroup') c.classList.add('hsetgrp');
      }
      // Your data: one link to Log book's Backup (bring in, save out); only when that screen is there
      const bkNote = $('#setBkNote');
      if (bkNote && LOG && typeof LOG.io === 'function') {
        const io = document.createElement('button'); io.type = 'button'; io.id = 'hsetIO'; io.className = 'btn ghost hsetlink';
        io.innerHTML = '<i class="ic ic-import" aria-hidden="true"></i> More in Log book › Backup: import, export, share spots';
        bkNote.after(io);
        io.onclick = sg(() => { H.go('log'); if (H.cur === 'log' && LOG) LOG.io(); });
      }
      // About: the licenses and data credits (licenses.html, as the map's own credits link to)
      const ver = $('#setVer');
      if (ver) {
        const row = document.createElement('div'); row.className = 'row';
        row.innerHTML = '<a class="btn ghost" id="hsetLic" href="licenses.html" target="_blank" rel="noopener"><i class="ic ic-scroll" aria-hidden="true"></i> Licenses and data credits</a>';
        ver.before(row);
      }
      // ---------- a button's card over the page (spec: Tester fixes 2, point 3) ----------
      // Back up, What's new, Send feedback, Location not working and How accurate open their card over Settings, as a step in the phone's history
      // (home.js step, as a Groups chat does): the card's own close button and Back both return to Settings where it was.
      const OVER = [['locCard', '[data-lx]'], ['bkCard', '#bkClose'], ['newsCard', '#newsOk'], ['accCard', '#accClose'], ['fbForm', '#fbClose']].map(([id, x]) => [document.getElementById(id), x]).filter(([c]) => c);
      const over = () => (OVER.find(([c]) => !c.hidden) || [])[0] || null, onStep = () => { const s = history.state; return !!(s && s.sfc === 'settings' && s.sub === 'card'); };
      const closeOver = () => { for (const [c, x] of OVER) if (!c.hidden) { const b = c.querySelector(x); if (b) b.click(); else c.hidden = true; } };   // its own button, so a half-written note is kept
      let opener = null, up = false, closing = false, tap = null, calm = null;   // up: a card shows; closing: its step back is on the way; tap: the last tap; calm: the one that closed a card, so a second tap on the same spot does nothing
      el.addEventListener('click', e => { const b = e.target.closest('button'); if (b) opener = b; }, true);
      const once = e => {
        if (e.isTrusted && calm && e.timeStamp - calm.t < 350 && Math.hypot(e.clientX - calm.x, e.clientY - calm.y) < 30 && e.target.closest('#hset, #hbar')) { e.preventDefault(); e.stopPropagation(); return; }
        tap = e.isTrusted ? { x: e.clientX, y: e.clientY, t: e.timeStamp } : null; };
      document.addEventListener('click', once, true); sundo.push(() => document.removeEventListener('click', once, true));
      const overMo = new MutationObserver(sg(() => {
        const was = up; up = !!over(); if (el.hidden) return;
        if (up) { if (!onStep() && H.step) H.step('card'); return; }
        if (!was) return;   // hidden again, not closed (a send that finishes after Back)
        if (opener && el.contains(opener)) opener.focus({ preventScroll: true });   // back on the button that opened it
        if (onStep() && !closing) { closing = true; calm = tap; history.back(); }   // closed by its own button: the step goes too
      }));
      for (const [c] of OVER) overMo.observe(c, { attributes: true, attributeFilter: ['hidden'] });
      sundo.push(() => overMo.disconnect());
      // ---------- another site's own page (app.js, PAGES: none here): in place of the cards, under the same title bar and Back ----------
      const h1 = $('#hsetTitle'), word = h1.lastChild; let pg = null, pgName = null, listAt = 0;
      const title = t => { if (pg) word.nodeValue = t; };
      const closePage = again => {
        if (!pg) return; const n = pgName; pg.remove(); pg = pgName = null; word.nodeValue = 'Settings'; el.classList.remove('hsetsub'); A.leftPage(n);
        if (again) { A.drawTop(); el.scrollTop = listAt; h1.focus({ preventScroll: true }); }
      };
      const openPage = name => {
        if (!A.PAGES.has(name)) { closePage(true); return !!A.SITE.edition; }   // (its script may still come: home.js, 'pages')
        if (pgName === name) return true;
        if (!pg) listAt = el.scrollTop; closePage(false); closeOver();
        pg = document.createElement('div'); pg.id = 'hsetPage'; pg.dataset.page = pgName = name; cards.appendChild(pg); el.classList.add('hsetsub'); el.scrollTop = 0;
        title(name[0].toUpperCase() + name.slice(1)); A.drawPage(name, pg); h1.focus({ preventScroll: true }); return true;
      };
      sundo.push(() => closePage(false));
      const step = sg((sub, id) => {
        if (sub === 'card') return !!over();
        if (closing) { closing = false; if (over()) { H.step('card'); return true; } return sub === 'page' ? openPage(id) : (closePage(true), !sub); }   // another card opened before the step back landed: it stays, with a step of its own
        closeOver(); if (sub === 'page') return openPage(id); closePage(true); return !sub; });
      window.sfcSetUp = () => !gone && !el.hidden; sundo.push(() => { window.sfcSetUp = null; });
      // ---------- showing (pages.js's show asks, inside home.js's router) ----------
      const show = sg(from => {
        const was = !el.hidden;
        if (sheetEl.dataset.state !== 'closed') setSheet('closed');
        el.hidden = false; setUnder(true); showBar(!!bar);
        if (!was) { el.scrollTop = 0; if (from && from !== 'settings') $('#hsetTitle').focus({ preventScroll: true }); }   // a screen reader starts at the page's title
        setTimeout(sg(() => { up = !!over(); if (up && !el.hidden && !onStep()) H.step('card'); }), 0);   // a card that was open before (What's new after an update) gets its step too, once the router is done
        return true;
      });
      const hide = sg(() => { if (!el.hidden) { el.hidden = true; closing = false; setUnder(false); closeOver(); closePage(false); } });   // (hidden first: a card closed by leaving takes no step back)
      if (window.sfcT) window.sfcT.setpage = { uninstall: () => off(new Error('test: the Settings page taken out')), get up() { return !gone && !el.hidden; } };
      return { show, hide, step, title: sg(title), covers: () => !gone && !el.hidden, el, off };
    } catch (e) { off(e); return null; }
  }
  // ---------- the Groups page (spec: "Groups and Settings pages: the requirement", Groups 1 to 4 and 8 to 12; Kyle Dec 14, 9:52 AM; layout A, 11:46 AM) ----------
  // The bottom bar's Groups, Home's Groups tile, the map's chat bubble, #groups, [data-grp] buttons and a notification tap open Groups as a
  // page in the Settings page's look: the big title with the accent mark, + New group (today's #crewNew, moved) at the header's right, and
  // the old sheet's parts, moved, as cards in layout A's order: Your groups, Friends, Newest, Live now, Join a group. Every handler in app.js
  // and friends.js keeps working because the elements are their own. A group's card or chat (#crewCard) shows as a view inside the page
  // while the page is up (a step in the phone's history, so the back swipe returns to the list), and goes back to its own place under
  // <body> when the page hides, so a card opened from the map still shows there. No groups and no friends: one card says what a group is,
  // with New group, Add a friend and Join a group. Its own switch (CFG.pages.groups, needs frame): off is the old sheet exactly. Its own
  // undo (the own-piece rule): a mistake in here puts every part back in #crewSec in its order and takes only this page out. Tests:
  // tools/test_groups_page.py.
  function buildGroups() {
    const gundo = []; let gone = false;
    function off(e) {
      if (gone) return; gone = true;
      if (e) console.error('the Groups page stopped; Groups opens the old way', e);
      const was = (() => { const g = document.getElementById('hgrp'); return !!g && !g.hidden; })();   // review, Dec 14: taken out while it showed
      while (gundo.length) { const f = gundo.pop(); try { f(); } catch (e2) { console.error(e2); } }
      if (GRP && GRP.off === off) GRP = null;
      window.sfcGrpUp = null;
      if (window.sfcT) delete window.sfcT.grppage;
      if (was && e) { setUnder(false); try { if (H.reshow) H.reshow(); } catch (e2) { console.error(e2); } }   // Groups again, the old way, with the map in reach
    }
    undo.push(() => off(null));   // the pages taken out: this goes too
    const sg = f => function (...a) { if (gone || dead) return undefined; try { return f.apply(this, a); } catch (e) { off(e); return undefined; } };
    try {
      const sec = $('#crewSec'), cc = $('#crewCard'), nb = $('#crewNew');
      if (!sec || !cc || !nb || !$('#crewList')) return null;
      const el = document.createElement('section'); el.id = 'hgrp'; el.className = 'hgrp'; el.hidden = true; el.setAttribute('aria-labelledby', 'hgrpTitle');
      el.innerHTML = `<header class="hgrphead"><h1 id="hgrpTitle" tabindex="-1"><i class="hgrpmark" aria-hidden="true"></i>Groups</h1></header>
        <div class="hgrpcards" id="hgrpCards"></div>
        <div class="hgrpview"><button type="button" class="hgrpbtn" id="hgrpBack">${svg('<path d="m15 18-6-6 6-6"/>', 20)}<span>Groups</span></button></div>`;
      document.body.appendChild(el); gundo.push(() => el.remove());
      const kids = [...sec.children];   // the old sheet's own order, put back as it was
      gundo.push(() => { for (const k of kids) sec.appendChild(k); });
      document.body.classList.add('hgrpon'); gundo.push(() => document.body.classList.remove('hgrpon'));
      // + New group: in the header's right, as in mockup A (put back in its old row)
      const nbWas = { parent: nb.parentNode, next: nb.nextSibling, html: nb.innerHTML, cls: nb.className };
      el.querySelector('.hgrphead').appendChild(nb);
      gundo.push(() => { nbWas.parent.insertBefore(nb, nbWas.next && nbWas.next.parentNode === nbWas.parent ? nbWas.next : null); nb.innerHTML = nbWas.html; nb.className = nbWas.cls; });
      nb.className = 'hgrpbtn'; nb.innerHTML = '<i class="ic ic-plus" aria-hidden="true"></i><span>New group</span>';
      // the cards, in layout A's order; each takes today's parts (moved), with a title where today's part had none of its own
      const cards = $('#hgrpCards'), byId = id => kids.find(k => k.id === id), join = [];
      let how = null;
      for (const k of kids) { if (k.classList.contains('grphow')) how = k; }
      const hJoin = kids.find(k => k.tagName === 'H2' && /Join a group/.test(k.textContent)), paste = kids.find(k => k.classList.contains('cwpaste')), priv = kids.find(k => k.tagName === 'P' && k.classList.contains('fine'));
      join.push(how, hJoin, paste, priv);   // (the hot-bite how-to line goes with them into the empty card: nothing of today's help is lost)
      const card = (key, title, parts) => {
        const c = document.createElement('div'), inner = document.createElement('div'); c.className = 'hgrpcard'; c.dataset.gc = key; c.appendChild(inner); cards.appendChild(c);
        if (title) { const h = document.createElement('h2'); h.textContent = title; inner.appendChild(h); }
        for (const p of parts) if (p) inner.appendChild(p);
        return c;
      };
      card('empty', 'No groups yet', []);
      card('groups', 'Your groups', [$('#crewList')]);
      card('friends', null, [byId('friendSec')]);
      card('newest', 'Newest', [byId('grpFeedBox'), how]);
      card('live', 'Live now', [byId('liveRow'), byId('grpLiveBox')]);
      const joinCard = card('join', null, join);
      // the empty card: what a group is, and its three ways in (New group, Add a friend, the paste box and Join, moved here while it shows)
      const empty = cards.querySelector('[data-gc="empty"] > div');
      empty.insertAdjacentHTML('beforeend', `<p class="hgrpwhat">A group is a private chat for your fishing buddies (the boat, the club, the family): share a hot bite or a spot in two taps.</p>
        <div class="hgrpways"><button type="button" class="btn hgrpmain" id="hgrpNewGroup"><i class="ic ic-plus" aria-hidden="true"></i> New group</button>${CFG.friends ? '<button type="button" class="btn" id="hgrpAddFriend"><i class="ic ic-friends" aria-hidden="true"></i> Add a friend</button>' : ''}</div>`);
      $('#hgrpNewGroup').onclick = sg(() => nb.click());
      if ($('#hgrpAddFriend')) $('#hgrpAddFriend').onclick = sg(() => { const f = $('#friendAdd'); if (f && !f.disabled) f.click(); });
      // the "＋" on Add a friend (friends.js writes it on each draw) is the plus icon on the page
      const plus = () => { const f = $('#friendAdd'); if (f && /^＋\s*/.test(f.textContent)) { const t = f.textContent.replace(/^＋\s*/, ''); f.innerHTML = '<i class="ic ic-plus" aria-hidden="true"></i> '; f.appendChild(document.createTextNode(t)); } };
      gundo.push(() => { const f = $('#friendAdd'); if (f && f.querySelector('.ic-plus')) f.textContent = '＋ ' + f.textContent.trim(); });
      const talks = () => (A.crews || []).filter(c => CFG.friends || !c.pr);
      let wasEmpty = null;
      const sync = sg(() => {
        plus();
        const isEmpty = !talks().length;
        if (isEmpty !== wasEmpty) {
          wasEmpty = isEmpty; el.toggleAttribute('data-empty', isEmpty);
          const newest = cards.querySelector('[data-gc="newest"] > div');
          for (const p of join) if (p) (p === how && !isEmpty ? newest : isEmpty ? empty : joinCard.firstElementChild).appendChild(p);
        }
      });
      gundo.push(() => { el.removeAttribute('data-empty'); });
      const mo = new MutationObserver(() => sync());
      for (const id of ['crewList', 'friendList', 'friendAdd']) { const n = $('#' + id); if (n) mo.observe(n, { childList: true, characterData: true, subtree: true }); }
      gundo.push(() => mo.disconnect());
      sync();
      // ---------- a group's card or chat, as a view inside the page ----------
      const ccWas = { parent: cc.parentNode, next: cc.nextSibling };
      const ccHome = () => { if (cc.parentNode !== ccWas.parent) ccWas.parent.insertBefore(cc, ccWas.next && ccWas.next.parentNode === ccWas.parent ? ccWas.next : null); };
      gundo.push(ccHome);
      const inView = () => !cc.hidden && cc.parentNode === el;
      const noteJust = () => { const n = window.sfcNote; return !!n && Date.now() - n.at < 1500; }, noteOpened = () => noteJust() && !window.sfcNote.wasUp;   // a notification's link, just now; and it opened the page
      const onStep = () => { const s = history.state; return !!(s && s.sfc === 'groups' && s.sub === 'card'); };
      const viewMo = new MutationObserver(sg(() => {
        if (el.hidden || cc.parentNode !== el) return;
        el.classList.toggle('carding', !cc.hidden);
        if (!cc.hidden) { if (!onStep() && H.step && !noteOpened()) H.step('card'); }   // a notification that opened the page: no step (Back goes where you were)
        else if (onStep()) history.back();   // closed by its own button: the step goes too, so no extra one is left behind
      }));
      viewMo.observe(cc, { attributes: true, attributeFilter: ['hidden'] }); gundo.push(() => viewMo.disconnect());
      gundo.push(() => el.classList.remove('carding'));
      const closeCard = () => { const x = cc.querySelector('[data-cx]'); if (x) x.click(); else cc.hidden = true; };
      $('#hgrpBack').onclick = sg(() => { if (onStep()) history.back(); else closeCard(); });
      const step = sg((sub) => { if (sub === 'card') return inView(); if (!sub && inView() && !noteJust()) closeCard(); return true; });   // fixes-nav: a card step with no card open says so (home.js skips it)   // (a notification's link lands as a step too: it doesn't close the chat it opens)   // a back step landed on the list: the card closes
      // ---------- showing (pages.js's show asks, inside home.js's router) ----------
      const show = sg(from => {
        const was = !el.hidden;
        if (sheetEl.dataset.state !== 'closed') setSheet('closed');
        el.appendChild(cc);   // the card, if one opens (or is open), shows inside the page
        el.hidden = false; setUnder(true); showBar(!!bar);
        if (from !== 'groups') tab('groups');   // app.js's own: what's new as of now, and a check for more
        el.classList.toggle('carding', !cc.hidden);
        if (!cc.hidden && !onStep() && H.step && !noteOpened()) H.step('card');
        sync();
        if (!was) { el.scrollTop = 0; if (from && from !== 'groups' && cc.hidden) $('#hgrpTitle').focus({ preventScroll: true }); }   // a screen reader starts at the page's title
        return true;
      });
      const hide = sg(() => { if (!el.hidden) { el.hidden = true; setUnder(false); } el.classList.remove('carding'); ccHome(); });
      window.sfcGrpUp = () => !gone && !el.hidden;   // app.js's renderCrews: what's new counts as seen while the page shows
      if (window.sfcT) window.sfcT.grppage = { uninstall: () => off(new Error('test: the Groups page taken out')), get up() { return !gone && !el.hidden; } };
      return { show, hide, step, covers: () => !gone && !el.hidden, el, off };
    } catch (e) { off(e); return null; }
  }
  function toggle(k, force) {
    const c = page.querySelector(`[data-card="${k}"]`); if (!c) return;
    const on = force != null ? force : !open[k]; open[k] = on;
    c.classList.toggle('open', on); c.querySelector('.hcbtn').setAttribute('aria-expanded', String(on)); c.querySelector('.hcbody').hidden = !on;
    if (on) drawNone(k);
    if (k === 'wind') {
      drawWind();
      if (on) A.freshWind(true);   // "Tap to load a new one" does, when it's an hour old (W1)
    }
  }
  function drawNone(k) {   // a card opened on a part that has nothing to show right now says so, in its words
    const body = cardsWere && cardsWere[k]; if (!body) return;
    const none = body.querySelector('.hcnone'), any = [...body.children].some(el => el !== none && !el.hidden);
    none.hidden = any; if (!any) none.textContent = (k === 'now' && A.noSea()) || body.closest('.hcard').querySelector('.hcsum').textContent || 'Nothing to show right now.';
  }
  // the old panel's colors for a dark page: app.css's Night rules, read from the page's own stylesheet and applied under the page
  // (same order and weight as the originals), so every part keeps its contrast without a second copy of app.css to keep in step
  // v0.34.0: only in the dark styles (Night, Night vision, or no style at all, as in v0.31.0); in Day and Bright sun the old parts keep
  // app.css's own light colors, which the page's light tokens (--ink, --panel...) fit. Night vision draws them through its red filter (home.css).
  function darkRules() {
    const out = [];
    for (const sh of document.styleSheets) {
      let rules; try { rules = sh.cssRules; } catch (e) { continue; }
      const walk = list => { for (const r of list) { if (r.cssRules && !r.selectorText) { walk(r.cssRules); continue; } if (r.selectorText && /html\.night/.test(r.selectorText)) out.push(r.cssText.replace(/:where\(html\.night\)/g, DARK).replace(/html\.night/g, DARK_ID)); } };
      if (rules) walk(rules);
    }
    const st = make('style', { id: 'hpgDark' }, document.head); st.textContent = out.join('\n');
  }

  // ---------- drawing the cards: today's numbers, their age when old, and plain words when there are none ----------
  const BAD = 'Couldn’t load today’s data';
  function state() { return !H.dataReady ? (H.failed ? 'failed' : 'loading') : !H.portSet() ? 'noport' : 'ok'; }
  const WAIT = { loading: 'Loading…', failed: BAD, noport: 'Pick your home port on Home first' };
  const cell = c => `<span class="hcc"><span class="hccl">${esc(c.label)}</span><b class="hccv">${esc(c.value)}</b><span class="hccs${c.old ? ' old' : ''}">${esc(c.sub)}</span></span>`;
  function setCard(k, html, aside, opts = {}) {
    const c = page.querySelector(`[data-card="${k}"]`); if (!c) return;
    const sum = c.querySelector('.hcsum'); if (sum.innerHTML !== html) sum.innerHTML = html;
    c.querySelector('.hcaside').textContent = aside || '';
    c.hidden = !!opts.hide; c.classList.toggle('red', !!opts.red); c.classList.toggle('flagged', !!opts.flag);
    if (opts.lab) c.querySelector('.hclab').textContent = opts.lab;
    if (open[k]) drawNone(k);
  }
  const line = (big, rest, cls) => `<span class="hcline${cls ? ' ' + cls : ''}">${big ? `<b>${esc(big)}</b> ` : ''}${rest ? esc(rest) : ''}</span>`;
  function drawWarn() {
    const regional = !H.portSet();
    let hw = null, storms = []; try { hw = A.harborAlert(regional); storms = A.stormHits(); } catch (e) { /* not loaded */ }
    const hs = storms[0], boxes = !$('#alertBox').hidden || !$('#headsBox').hidden, p = regional ? null : H.port(), now = Date.now();
    // Dec 14 review (item 1): the folded card names the harbor's warning and when it ends, or says plainly there are none for this harbor.
    // Never "none" when the warnings couldn't be read (the last fetch failed, or it's over 30 minutes old), or for Mexican waters (no NWS zones).
    const unread = A.watersLost || !A.alertsCurrent(now), mx = A.homeMx;
    const more = A.harborOthers(hw, now, regional);
    const later = !hw && !hs ? more.shift() : null;
    if (!hw && !hs && !later && !boxes && (!p || (unread && !A.alertsTried))) { setCard('warn', '', '', { hide: true }); return; }
    const S = A.fmtStamp || fmtClock, red = !!((hw && hw.rank > 2) || hs || later?.rank > 2 || more.some(a=>a.rank>2));
    const title = hw ? hw.label : hs ? A.stormTitle(hs) : later ? `${later.prefix}${later.event} from ${S.format(later.onset)}` : 'Notices for today';
    const active = hw || later;
    const ends = !active ? '' : [Number.isFinite(active.onset)?'':'Start time unknown', active.overdue?`Was due to end ${S.format(active.ends)} PT · End unconfirmed · Check NWS for updates`:Number.isFinite(active.ends)?`Scheduled to end ${S.format(active.ends)} PT`:'End time unknown',active.limitedArea?'Exact area not checked':''].filter(Boolean).join(' · ');
    const none = hw || later ? '' : mx ? 'The Weather Service writes no warnings for Mexican waters' : unread ? 'Warnings not checked. Check the National Weather Service before leaving.' : hs || !p ? '' : `No marine warnings for ${p.n}’s waters`;
    const checked = A.alertsAt && A.alertsAt<=now && !mx && !A.watersLost ? (A.alertUpdateFailed ? 'Update failed · Last successful update ' : unread ? 'Last complete check ' : 'Checked ') + S.format(A.alertsAt)+' PT' : '';
    const rows = [[active?.waters, ends || none].filter(Boolean).join(' · ')];
    for (const x of hw ? storms : storms.slice(1)) rows.push(`${A.stormTitle(x)} · Storm track`);
    if(more[0]) rows.push([more[0].label.slice(more[0].prefix.length),more[0].status].filter(Boolean).join(' · '));
    rows.push([checked,more.length>1?'+'+(more.length-1)+' more':'',boxes?'Tap for the details':''].filter(Boolean).join('. '));
    setCard('warn', rows.filter(Boolean).map(row=>line('',row)).join('<br>'), '', { red, lab: title, flag: !red && (!!hw || !!later || (unread && !mx)) });
  }
  function drawNow() {
    const st = state(); if (st !== 'ok') { setCard('now', line('', WAIT[st]), ''); return; }
    const l = H.lineCells(); if (!l) { setCard('now', line('', 'No harbor picked'), ''); return; }
    const p = H.port();
    setCard('now', `<span class="hccells">${l.cells.slice(0, 3).map(cell).join('<i class="hcrule" aria-hidden="true"></i>')}</span>`, p ? `Near ${p.n}` : '');
    const c = page.querySelector('[data-card="now"] .hcbtn'); c.setAttribute('aria-label', `Now. ${l.sentence}`);
  }
  function drawCur() {
    const st = state(); if (st !== 'ok') { setCard('cur', line('', WAIT[st]), ''); return; }
    const l = H.lineCells(), c = l && l.cells.find(x => x.label === 'Current');
    setCard('cur', c ? (c.value === '—' ? line('', c.sub) : line(c.value[0] + c.value.slice(1).toLowerCase(), c.est ? `${c.sub} · estimated` : c.sub, c.old ? 'old' : '')) : line('', 'No harbor picked'), '');   // (fixes-data: an old reading in the old style)
  }
  const windClock = new Intl.DateTimeFormat('en-US', {
    timeZone: fmtClock.resolvedOptions().timeZone, hour: 'numeric', minute: '2-digit', timeZoneName: 'short'
  });
  let windTimer;
  document.addEventListener('visibilitychange', drawWind);
  undo.push(() => { clearTimeout(windTimer); document.removeEventListener('visibilitychange', drawWind); });
  function windGraph(f, now, t0, bars, top) {
    const columns = bars.map(kn => {
      const n = kn == null ? null : Math.round(kn);
      const height = n == null ? 2 : Math.max(6, Math.round(kn / top * 100));
      return `<i class="${n >= 15 ? 'hi' : ''}" style="height:${height}%"${n == null ? ' data-empty' : ''}><b>${n ?? '—'}</b></i>`;
    });
    // A bar is three elapsed hours. Find the local clock boundaries rather than adding 24 h for each day.
    const ticks = ['<span>Now</span>'], days = [];
    const left = i => `left:${100 * i / 48}%`;
    for (let i = 0; i < 48; i++) {
      const t = new Date(t0 + i * 36e5), hour = +A.laParts(t).hour % 24;
      if (!i || !hour) days.push({ start: i, midnight: !hour, name: fmtWkd.format(t).toUpperCase() });
      if (i < 8 || i > 45 || hour % 6) continue;   // leave room for Now and the last half-label
      const label = hour === 12 ? 'Noon' : fmtClock.format(t).replace(':00', '');
      ticks.push(`<span style="${left(i)}">${esc(label)}</span>`);
    }
    const dates = days.map(({ start, midnight, name }, j) => (days[j + 1]?.start ?? 48) - start < 10 ? ''
      : `<span style="${left(start)}"${midnight ? ' data-midnight' : ''}>${esc(name)}</span>`);
    const seas = [];
    for (let i = 0; i < 8; i++) {
      const t = t0 + i * 6 * 36e5, from = i ? t : now;
      let ft = null;
      for (const [start, duration, height] of f.wave || []) {
        if (height == null || !(duration > 0 && start < t + 6 * 36e5 && start + duration > from)) continue;
        ft = Math.max(ft ?? 0, height * 3.28084);
      }
      seas.push(ft == null ? null : Math.round(ft));
    }
    const waves = seas.some(n => n != null) ? `<span class="hcseaslab">Seas, feet</span>
      <span class="hcseas">${seas.map(n => `<span>${n ?? '—'}</span>`).join('')}</span>` : '';
    return `<span class="hcgraph" aria-hidden="true">
      <span class="hclegend"><b>Wind, knots</b><span>15 kn or more</span></span>
      <span class="hcbars">${columns.join('')}</span>
      <span class="hcaxis">${ticks.join('')}</span>
      <span class="hcdays">${dates.join('')}</span>${waves}</span>`;
  }
  function drawWind() {
    clearTimeout(windTimer);
    if (dead || !page || page.hidden || $('#p-today').hidden || document.hidden) return;
    const st = state(); if (st !== 'ok') { setCard('wind', line('', WAIT[st]), ''); return; }
    const key = H.fcKey(), snapshot = A.windSnapshot(key ? A.fcSaved(key) : null);
    const { f, now, current, hours: h, expires } = snapshot, age = Number.isFinite(h) ? H.ageSaid(h) : '';
    const detail = open.wind && f && Array.isArray(f.wind) ? A.paintForecast(snapshot) : Infinity;
    if (!current) {
      setCard('wind', line('', !f || !Array.isArray(f.wind) ? 'Forecast not loaded yet. Tap to load it.' : !age ? 'The forecast doesn’t say when it was made, so it isn’t shown here.' : A.fcNewest(f) ? `The newest forecast is ${age}.` : `The saved forecast is ${A.fcKept(f) ? 'over 12 hours old' : age}. Tap to load a new one.`), ''); return;
    }
    const m = H.nextMorning(f, now), t0 = Math.ceil(now / 36e5) * 36e5;
    // At exactly h:00 the column for that hour is still valid. It moves on the next millisecond.
    let next = Math.min(detail, expires, now === t0 ? t0 + 1 : t0);
    const bars = []; let hi = null;
    for (let i = 0, t = t0; i < 16; i++, t += 3 * 36e5) {
      const from = i === 0 ? now : t;   // extend only the first bar back to now, keeping the three-hour boundaries
      let kn = null;
      for (const [start, duration, speed] of f.wind) {
        if (speed == null || !(duration > 0 && start < t + 3 * 36e5 && start + duration > from)) continue;
        const value = speed / 1.852, when = Math.max(start, from);
        if (!i) next = Math.min(next, start + duration);
        if (kn == null || value > kn) kn = value;
        if (!hi || value > hi.kn || (value === hi.kn && when < hi.t)) hi = { kn: value, t: when };
      }
      bars.push(kn);
    }
    const top = Math.max(20, ...bars.filter(x => x != null));
    const hrs = t => `${fmtWkd.format(t)} ${fmtClock.format(t)}`;
    let peakTime = 'now';
    if (hi && hi.t > now) {
      next = Math.min(next, hi.t);
      const t = hi.t, label = hrs(t);
      peakTime = label === hrs(t - 36e5) || label === hrs(t + 36e5)
        ? `${fmtWkd.format(t)} ${windClock.format(t)}` : label;
    }
    const chart = windGraph(f, now, t0, bars, top);
    const lead = m ? `<span class="hcmorning">${esc(m.hours)}</span>` + line('', m.text) : line('', 'No morning wind in the forecast yet');
    setCard('wind', lead + (h > A.FC_SAY_H ? `<span class="hcsub old">Forecast, ${esc(H.ageWords(h))}</span>` : '') + chart
      + (hi ? `<span class="hcnote">Strongest: ${Math.round(hi.kn)} kn, ${esc(peakTime)}.</span>` : ''), '');
    windTimer = setTimeout(drawWind, Math.max(0, next - Date.now()));
  }
  function reportWait(key) {
    if (key === 'tides' && A.tideLoading && A.baitLoading && A.countsLoading) return 'Checking tides, bait and fish counts…';
    if (key === 'tides' && A.tideLoading) return 'Checking tides…';
    if (key === 'bait' && A.baitLoading) return 'Checking bait…';
    if (key === 'counts' && A.countsLoading) return 'Checking fish counts…';
    return '';
  }
  function drawTides() {
    const st = state(); if (st === 'loading' || st === 'noport') { setCard('tides', line('', WAIT[st]), ''); return; }
    const t = H.nextTide();
    setCard('tides', t ? line('Next', t) : line('', Array.isArray(A.tideData) ? 'No more tides in the saved predictions' : reportWait('tides') || 'Tides didn’t load'), '');
  }
  function drawBait() {
    const b = A.baitHead();
    if (!b) { setCard('bait', line('', state() === 'loading' ? 'Loading…' : reportWait('bait') || A.noSea('bait') || 'Bait report didn’t load'), ''); return; }
    if (b.none) { setCard('bait', line('', 'No bait report near this harbor'), ''); return; }
    const old = b.at != null && Date.now() - b.at > 18 * 36e5;
    setCard('bait', line('', b.txt[0].toUpperCase() + b.txt.slice(1)) + `<span class="hcsub${old ? ' old' : ''}">${esc(b.name)}, as of ${esc(b.when)}</span>`, '');
  }
  function drawCounts() {
    const c = A.landHead();
    if (!c) { setCard('counts', line('', state() === 'loading' ? 'Loading…' : reportWait('counts') || A.noSea('landings') || 'Counts didn’t load'), ''); return; }
    if (c.off) { setCard('counts', line('', 'Counts are off in Layers'), ''); return; }
    if (c.pausedOnly) { setCard('counts', line('', 'Fish counts are paused'), ''); return; }   // the switch is off, and there were no last counts to keep
    if (c.none) { setCard('counts', line('', 'No landing near this harbor'), ''); return; }
    const recent = c.day === 'Today' || c.day === 'Yesterday';
    setCard('counts', (c.top && c.topN && window.sfcFish ? `<span class="hcline">${window.sfcFish.img(c.topN, 40, 'hcart')}${esc(c.top)}</span>` : line('', c.top || 'No fish counted yet')) + `<span class="hcsub${recent ? '' : ' old'}">${esc(c.n)}, ${esc(c.day)}, ${c.boats} boat${c.boats === 1 ? '' : 's'}</span>` + (c.paused ? `<span class="hcsub">${esc(c.paused)}</span>` : ''), '');   // the fish counts switch is off: the last counts, and one line
  }
  function drawOffline() {
    const { rec, wm, whole, mapOk, unknown, part, count } = A.boatStatus();
    const summary = whole && !part && !unknown ? line('', 'Whole map saved') + `<span class="hcsub">${esc(A.whenTxt(wm.at))}</span>`
      : whole ? line('', 'Whole map saved') + `<span class="hcsub old">${unknown ? 'Couldn’t verify the harbor map' : 'Harbor map partly saved'}</span>`
      : unknown ? line('', 'Couldn’t verify the saved map', 'old')
      : part ? `<span class="hcline old">Map partly saved</span><span class="hcsub">${(rec.n - rec.failed).toLocaleString('en-US')} of ${rec.n.toLocaleString('en-US')} map tiles, ${esc(A.whenTxt(rec.at))}</span>`
      : mapOk ? line('', `${rec.nm} nm around ${rec.port} saved`) + `<span class="hcsub">${esc(A.whenTxt(rec.at))}${rec.mb ? ` · About ${rec.mb} MB` : ''}</span>`
      : `<span class="hcline old">Map not saved</span><span class="hcsub">Save it on Wi-Fi before a trip</span>`;
    setCard('offline', summary + (count ? `<span class="hcsub boat-outside">${esc(count)}</span>` : ''), '');
  }
  function drawChart() {
    if (!A.D) { setCard('chart', line('', state() === 'loading' ? 'Loading…' : A.noSea() || BAD), ''); return; }
    const t = A.tempsLook();
    setCard('chart', line('', t?.day ? `Temps ${A.lab(t.day)}${A.tempsBlend() ? ' · blend' : ''}` : 'Temperatures') + `<span class="hcsub${t && t.stale ? ' old' : ''}">${t?.day ? A.daysOld(t.days).replace(/^t/, 'T') : t?.words || 'Buoys and satellites'}</span>`, '');
  }
  const PARTS = [['warn', drawWarn], ['now', drawNow], ['wind', drawWind], ['tides', drawTides], ['cur', drawCur], ['bait', drawBait], ['counts', drawCounts], ['offline', drawOffline], ['chart', drawChart]];
  function draw() {
    if (dead) return;
    try { drawFrame(); } catch (e) { console.error('the bottom bar couldn’t be drawn', e); }
    if (!page || page.hidden) return;
    for (const [k, f] of PARTS) try { f(); } catch (e) { console.error(`the ${k} card couldn’t be drawn`, e); try { setCard(k, line('', 'Couldn’t show this right now'), ''); } catch (e2) { /* left */ } }   // one card's mistake leaves that card plain, never the page
  }
  let drawT = 0;
  const drawSoon = guard(() => { if (drawT || dead) return; drawT = setTimeout(() => { drawT = 0; draw(); }, 60); });
  const tick = setInterval(guard(() => { if (document.visibilityState === 'visible') draw(); }), 60e3);   // ages keep up
  undo.push(() => { clearInterval(tick); clearTimeout(drawT); });

  // ---------- showing a section (home.js asks, inside its router) ----------
  const inert = [];
  function setUnder(on) {
    for (const id of UNDER) { const el = document.getElementById(id); if (!el) continue; if (on) { if (!el.inert) { el.inert = true; inert.push(el); } if (!el.hasAttribute('aria-hidden')) { el.setAttribute('aria-hidden', 'true'); el.dataset.pgHid = '1'; } } }
    if (!on) { while (inert.length) inert.pop().inert = false; for (const id of UNDER) { const el = document.getElementById(id); if (el && el.dataset.pgHid) { el.removeAttribute('aria-hidden'); delete el.dataset.pgHid; } } }   // Dec 14 review, item 5: aria-hidden too
  }
  undo.push(() => setUnder(false));
  let shownSub = null, spotsTop = 0, spotsFocus, spotsAt = 0;
  const keepTop = () => {
    if (!page || page.hidden || shownSub !== 'spots') return;
    spotsTop = page.scrollTop;
    const b = document.activeElement?.closest('#spotList button'); spotsFocus = b?.id; if (b) spotsAt = b.getBoundingClientRect().top;
  };
  const show = guard(function show(s, sub, from) {
    clearTimeout(windTimer);
    keepTop();   // (before anything hides the page: hidden, it forgets)
    if (LOG && s !== 'log') LOG.hide();
    if (SET && s !== 'settings') SET.hide();
    if (GRP && s !== 'groups') GRP.hide();
    if (s === 'groups' && GRP) {   // Groups: its own page (a mistake in it takes it out, and below it is the old sheet again)
      if (page) page.hidden = true;
      if (GRP && GRP.show(from)) { mode = 'page'; drawFrame(); return true; }
    }
    if (s === 'settings' && SET) {   // Settings: its own page (a mistake in it takes it out, and below it is the old card again)
      if (page) page.hidden = true;
      if (SET && SET.show(from)) { mode = 'page'; drawFrame(); return true; }
    }
    if (s === 'log' && LOG) { if (page) page.hidden = true; const r = LOG.show(sub, from); mode = LOG.mode(); drawFrame(); return !!r; }   // Log book: its own page
    const was = covers(), fresh = !page || page.hidden;
    if (!owns(s)) {   // Home has its own tiles. The map and panels keep their own controls.
      if (page) page.hidden = true; setUnder(false); mode = null;
      showBar(false); drawFrame(); return false;
    }
    const isPage = sub === 'today' || (sub === 'trip' && ON.trip) || (sub === 'spots' && ON.spots);
    if (!isPage) {   // a part that isn't a page yet (Spots or Trip plan with its switch off): v0.29.1's panel over the map
      page.hidden = true; setUnder(false); mode = 'panel'; showBar(false);
      if (from !== s) tab(sub); setSheet('full'); drawFrame(); return true;
    }
    if (sheetEl.dataset.state !== 'closed') setSheet('closed');
    if (from !== s) tab(sub);   // app.js's own: shows that part's panel (now on the page) and fetches what it needs (asked by a tab of its own, it already has)
    page.hidden = false; mode = 'page'; setUnder(true); showBar(!!bar);
    for (const b of page.querySelectorAll('.hpgtabs [data-pt]')) { const on = b.dataset.pt === sub; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); }
    draw();
    const backToSpots = sub === 'spots' && sub === shownSub && from === 'map';
    if (sub !== shownSub || fresh) page.scrollTop = backToSpots ? spotsTop : 0;   // another part starts at its top; the list, back from a spot on the map, where it was
    shownSub = sub;
    if (!was && from && from !== s) {
      // A closure can remove Go to while the chart is open. Keep focus on the same spot.
      const opener = backToSpots && spotsFocus && (document.getElementById(spotsFocus) ||
        (spotsFocus.startsWith('spot-go-') && document.getElementById('spot-view-' + spotsFocus.slice('spot-go-'.length))));
      if (backToSpots && spotsFocus && !opener) page.scrollTop = 0;
      if (opener) {   // keep the same position unless the window got shorter or a new note made the row taller
        const r = opener.getBoundingClientRect(), bar = $('#hbar'), view = page.getBoundingClientRect();
        const bottom = Math.min(view.bottom, bar && !bar.hidden ? bar.getBoundingClientRect().top : innerHeight);
        page.scrollTop += r.top - Math.max(view.top, Math.min(spotsAt, bottom - r.height));
      }
      (opener || $('#hpgTitle')).focus({ preventScroll: true });
    }
    return true;
  });
  undo.push(() => { if (page) page.hidden = true; showBar(false); });
  const reveal = guard(id => {   // app.js is about to scroll to this part: its card opens
    if (!covers()) return; const el = document.getElementById(id), c = el && el.closest('.hcard[data-card]'); if (c) toggle(c.dataset.card, true);
  });

  if (window.sfcT) window.sfcT.pages = { get mode() { return mode; }, draw, toggle: (k, on) => toggle(k, on), uninstall: () => fail(new Error('test: pages taken out')), on: ON };
  const step = guard((s, sub, id) => { if (s === 'log' && LOG && LOG.step) return LOG.step(sub, id); if (s === 'groups' && GRP) return GRP.step(sub, id); if (s === 'settings' && SET) return SET.step(sub, id); return !sub; });   // a back or forward step inside the Log book page (home.js); false: that step's screen can't be shown
  return { owns, covers, show, reveal, drawSoon, uninstall, sub: () => mode, step, title: t => { if (SET) SET.title(t); } };

  } catch (e) { uninstall(); throw e; }   // (home.js logs it and goes on without pages)
};
