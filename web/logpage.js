/* The Log book page (spec: "Log book page: the requirement", Kyle Dec 12, option A; v0.33.0, slice 1). Log book opens as a page in the
   Plan page's look: the newest catches first, grouped by trip (a day at a spot), each trip headed with the water temperature, tide and
   moon saved that day (only what was saved: never a made-up value), with search and filters and a count of what matches. Read-only:
   the catch log stays in app.js (IndexedDB, on this phone); this page only reads it (A.log) and uses the app's own ways to log, edit,
   show on the chart and restore. Patterns and My spots open the old panel until their slices are built.
   pages.js starts it (CFG.pages.log) and hands it its kit; a mistake in here takes the pages out and Log book opens the old way.
   Tests: tools/test_logbook.py. Nothing here sends anything anywhere. */
window.sfcLogPage = (A, H, K) => {
  'use strict';
  const { $, esc, setSheet, sheetEl, tab } = A, LG = A.log;
  if (!LG) return null;
  const { make, guard, svg, ICONS } = K;
  const TZ = 'America/Los_Angeles';
  const fDay = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: TZ });
  const fKey = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: '2-digit', day: '2-digit', timeZone: TZ });
  const fTime = new Intl.DateTimeFormat('en-US', { hour: 'numeric', minute: '2-digit', timeZone: TZ });
  // Lucide icons (lucide-static 1.91.0, ISC; the notice is in licenses.html and vendor/LUCIDE-LICENSE.txt), drawn in the text color
  const IC = Object.assign({}, ICONS, {
    save: '<path d="M15.2 3a2 2 0 0 1 1.4.6l3.8 3.8a2 2 0 0 1 .6 1.4V19a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/><path d="M17 21v-7a1 1 0 0 0-1-1H8a1 1 0 0 0-1 1v7"/><path d="M7 3v4a1 1 0 0 0 1 1h7"/>',   // save
    search: '<path d="m21 21-4.34-4.34"/><circle cx="11" cy="11" r="8"/>',   // search
    filter: '<path d="M2 5h20"/><path d="M6 12h12"/><path d="M9 19h6"/>',   // list-filter
    plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',   // plus
    restore: '<path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/>',   // rotate-ccw
    chev: '<path d="m6 9 6 6 6-6"/>',   // chevron-down
    check: '<path d="M20 6 9 17l-5-5"/>',   // check
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',   // x
    fish: '<path d="M6.5 12c.94-3.46 4.94-6 8.5-6s6.06 2.54 7 6c-.94 3.47-3.44 6-7 6s-7.56-2.53-8.5-6"/><path d="M18 12v.5"/><path d="M16 17.93a9.77 9.77 0 0 1 0-11.86"/><path d="M7 10.67C7 8 5.58 5.97 2.73 5.5c-1 1.5-1 5 .23 6.5-1.24 1.5-1.24 5-.23 6.5C5.58 18.03 7 16 7 13.33"/><path d="M10.46 7.26C10.2 5.88 9.17 4.24 8 3h5.8a2 2 0 0 1 1.98 1.67l.23 1.4"/><path d="m16.01 17.93-.23 1.4A2 2 0 0 1 13.8 21H9.5a5.96 5.96 0 0 0 1.49-3.98"/>',   // fish
  });
  // a catch with no photo: that fish's drawing (fish.js, v0.35.0; a fish with no drawing gets the plain fish); without fish.js, one neutral fish
  const FA = window.sfcFish || null;
  const noEmoji = t => String(t).replace(/[\p{Extended_Pictographic}\uFE0F]/gu, '').replace(/\s{2,}/g, ' ').trim();   // the old screens' symbols stay there, not on this page

  const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
  // Slack: a catch within SLACK_MIN minutes of the turn of the tide, before or after, is "slack (high)" or "slack (low)", not incoming or
  // outgoing. Around the turn the tidal current is at its weakest; half an hour either side (an hour in all, about a sixth of each
  // ~6-hour tide) is the stretch anglers mean by "the slack", narrow enough that most of the tide still counts as moving water.
  // A catch saves the minutes since the last turn (tide.sinceMin) and the next turn (tide.next, since v0.3); with no next turn
  // saved only the after-the-turn side can be told, and the rest of that catch reads incoming or outgoing.
  const SLACK_MIN = 30;
  function stage(td, t) {
    if (!td) return null;
    const since = typeof td.sinceMin === 'number' ? td.sinceMin : null, nx = td.next && typeof td.next.t === 'number' ? (td.next.t - Date.parse(t)) / 6e4 : null;
    if (since != null && since >= 0 && since <= SLACK_MIN && (td.since === 'high' || td.since === 'low')) return 'slack-' + td.since;
    if (nx != null && nx >= 0 && nx <= SLACK_MIN && (td.next.type === 'high' || td.next.type === 'low')) return 'slack-' + td.next.type;
    return td.rising ? 'incoming' : 'outgoing';
  }
  const STAGE_WORD = { incoming: 'incoming', outgoing: 'outgoing', 'slack-high': 'slack (high)', 'slack-low': 'slack (low)' };

  // ---------- the page ----------
  const el = make('section', { id: 'hlog', className: 'hlog' }, document.body);
  el.hidden = true; el.setAttribute('aria-labelledby', 'hlogTitle');
  el.innerHTML = `<header class="hloghead"><h1 id="hlogTitle" tabindex="-1"><i class="hlogmark" aria-hidden="true"></i>Log book</h1>
      <button type="button" class="hlogbtn" id="hlogBackup" aria-label="Backup: back up, restore, import and export">${svg(IC.save, 20)}<span>Backup</span></button></header>
    <p class="hlogdue" id="hlogDue" role="status" hidden><span id="hlogDueTxt"></span><button type="button" class="hlogbtn" id="hlogBkNow">${svg(IC.save, 20)}<span>Back up now</span></button></p>
    <div class="hlogtabs" role="group" aria-label="Log book">
      <button type="button" data-lt="catches">Catches</button><button type="button" data-lt="patterns">Patterns</button><button type="button" data-lt="spots">My spots</button></div>
    <div id="hlogMain">
      <button type="button" class="hlogcta" id="hlogNew">${svg(IC.plus, 22)}<span>Log a catch</span></button>
      <div class="hlogfind" id="hlogFind">
        <label class="hlogq">${svg(IC.search, 20)}<input id="hlogQ" type="search" autocomplete="off" enterkeyhint="search" placeholder="Search catches" aria-label="Search your catches"></label>
        <button type="button" class="hlogbtn" id="hlogFilt" aria-expanded="false" aria-controls="hlogPanel">${svg(IC.filter, 20)}<span>Filters</span></button></div>
      <div class="hlogpanel" id="hlogPanel" hidden></div>
      <div class="hlogactive" id="hlogActive"></div>
      <p class="hlogcount"><span id="hlogCount" aria-live="polite"></span> <button type="button" class="hloglink" id="hlogClear" hidden>Clear all</button></p>
      <div id="hlogList"></div>
      <button type="button" class="hlogbtn wide" id="hlogMore" hidden></button>
    </div>
    <div class="hlogcard" id="hlogEmpty" hidden><div>
      <span class="hlogph none big" aria-hidden="true">${svg(IC.fish, 30)}</span>
      <h2>Your log is empty</h2>
      <p>Log a catch on the water and the app saves the spot and that moment’s water temperature, tide, moon, wind and depth. Back home, find any catch here and see what your fish came on.</p>
      <button type="button" class="hlogcta" data-act="new">${svg(IC.plus, 22)}<span>Log a catch</span></button>
      <button type="button" class="hlogbtn wide" data-act="restore">${svg(IC.restore, 20)}<span>Restore a backup</span></button>
      <p class="hlogsub">New phone? Restore the backup file from your old one.</p></div></div>
    <p class="hlogmsg" id="hlogMsg" role="status" hidden></p>
    <p class="hlognote">Your log stays on this phone. Nobody else can see it, not even the developer.</p>`;
  const list = $('#hlogList'), panel = $('#hlogPanel');

  // ---------- trips: a day at a spot; a catch with no spot name joins a trip that day within about a mile, else stands alone ----------
  let built = null;   // { trips, info: Map(id -> { trip, spot, hay }) } for the catches as they were
  function build() {
    const es = (LG.catches || []).filter(e => e && !e.obs && typeof e.t === 'string');
    const byKey = new Map(), loose = [], info = new Map();
    const dayOf = e => fKey.format(new Date(e.t));
    for (const e of es) {
      const sp = e.cond && e.cond.spot && e.cond.spot.n;
      if (!sp) { loose.push(e); continue; }
      const k = dayOf(e) + '|' + sp;
      if (!byKey.has(k)) byKey.set(k, { key: k, day: dayOf(e), spot: sp, es: [] });
      byKey.get(k).es.push(e);
    }
    for (const e of loose) {
      const d = dayOf(e);
      let t = [...byKey.values()].find(t => t.day === d && t.es.some(o => Math.abs(o.lat - e.lat) < 1 / 60 && Math.abs(o.lon - e.lon) < 1 / 50));
      if (!t) { t = { key: d + '|' + e.id, day: d, spot: null, es: [] }; byKey.set(t.key, t); }
      t.es.push(e);
    }
    const trips = [...byKey.values()];
    for (const t of trips) {
      t.es.sort((a, b) => b.t.localeCompare(a.t)); t.newest = t.es[0].t;
      t.fish = t.es.reduce((s, e) => s + (e.count || 1), 0); t.cond = tripCond(t.es);
      for (const e of t.es) info.set(e.id, { trip: t, spot: t.spot, hay: [e.species, t.spot, e.bait, e.method, e.notes].filter(Boolean).join(' ').toLowerCase() });
    }
    trips.sort((a, b) => b.newest.localeCompare(a.newest));
    built = { trips, info, n: es.length };
  }
  function tripCond(es) {   // only what was saved: a missing reading is left out, never filled in
    const out = [], c = es.map(e => e.cond).filter(Boolean);
    const f = c.map(x => x.sst && x.sst.f).filter(v => typeof v === 'number' && isFinite(v));
    if (f.length) { const lo = Math.min(...f), hi = Math.max(...f); out.push(`Water ${hi - lo >= 0.05 ? `${lo.toFixed(1)}–${hi.toFixed(1)}` : lo.toFixed(1)}°F`); }
    const tw = [...new Set(es.filter(e => e.cond && e.cond.tide).map(e => STAGE_WORD[stage(e.cond.tide, e.t)]))];
    if (tw.length) out.push(`${tw.join(' and ')} tide`);
    const m = c.find(x => x.moon && x.moon.name);
    if (m) out.push(`${m.moon.name.toLowerCase()}, ${m.moon.lit}% lit`);
    return out.length ? out.join(' · ') : 'No conditions saved';
  }

  // ---------- search and filters ----------
  const F = { fish: new Set(), spot: new Set(), when: null, water: new Set(), tide: new Set(), moon: new Set() };
  let q = '', limit = 40, want = null, mode = null, seenOpen = LG.openEntry;
  const opened = new Set();
  const WATER = [['lt63', 'Under 63°F', f => f < 63], ['63-66', '63–66°F', f => f >= 63 && f < 66], ['66-69', '66–69°F', f => f >= 66 && f < 69], ['69+', '69°F and up', f => f >= 69]];
  const WHEN = [['last', 'Last trip'], ['d30', 'Last 30 days'], ['season', 'This year']];
  const MOON = [['new', 'New moon'], ['crescent', 'Crescent'], ['half', 'Half moon'], ['gibbous', 'Gibbous'], ['full', 'Full moon']];
  const TIDE = [['incoming', 'Incoming'], ['outgoing', 'Outgoing'], ['slack-high', 'Slack (high)'], ['slack-low', 'Slack (low)']];
  const TIDE_LABEL = { incoming: 'Incoming tide', outgoing: 'Outgoing tide', 'slack-high': 'Slack (high)', 'slack-low': 'Slack (low)' };
  const nOn = () => F.fish.size + F.spot.size + (F.when ? 1 : 0) + F.water.size + F.tide.size + F.moon.size;
  function passes(e, i) {
    const c = e.cond || {};
    if (q && !q.split(/\s+/).every(w => i.hay.includes(w))) return false;
    if (F.fish.size && !F.fish.has(e.species)) return false;
    if (F.spot.size && !F.spot.has(i.spot)) return false;
    if (F.when) {
      const t = Date.parse(e.t);
      if (F.when === 'last' && i.trip !== built.trips[0]) return false;
      if (F.when === 'd30' && !(Date.now() - t < 30 * 864e5)) return false;
      if (F.when === 'season' && fKey.format(new Date(t)).slice(0, 4) !== fKey.format(new Date()).slice(0, 4)) return false;
    }
    if (F.water.size) { const f = c.sst && c.sst.f; if (typeof f !== 'number' || !WATER.some(([k, , ok]) => F.water.has(k) && ok(f))) return false; }
    if (F.tide.size && !(c.tide && F.tide.has(stage(c.tide, e.t)))) return false;
    if (F.moon.size && !(c.moon && F.moon.has(LG.moonBucket(c.moon.lit)))) return false;
    return true;
  }
  function drawPanel() {
    const tally = get => { const m = new Map(); for (const t of built.trips) for (const e of t.es) { const k = get(e, t); if (k) m.set(k, (m.get(k) || 0) + 1); } return [...m].sort((a, b) => b[1] - a[1]); };
    const chip = (k, v, label, on) => `<button type="button" class="hlogchip" data-fv="${esc(v)}" aria-pressed="${on}">${on ? svg(IC.check, 18) : ''}${esc(label)}</button>`;
    const group = (k, title, items) => items.length ? `<div class="hloggroup" data-fk="${k}" role="group" aria-label="${esc(title)}"><h3>${esc(title)}</h3><div class="hlogchips">${items.join('')}</div></div>` : '';
    const set = k => F[k];
    panel.innerHTML = group('fish', 'Fish', tally(e => e.species).slice(0, 12).map(([v, n]) => chip('fish', v, `${v} ${n}`, set('fish').has(v))))
      + group('spot', 'Spot', tally((e, t) => t.spot).slice(0, 12).map(([v, n]) => chip('spot', v, `${v} ${n}`, set('spot').has(v))))
      + group('when', 'When', WHEN.map(([v, l]) => chip('when', v, l, F.when === v)))
      + group('water', 'Water temperature', WATER.map(([v, l]) => chip('water', v, l, F.water.has(v))))
      + group('tide', 'Tide', TIDE.map(([v, l]) => chip('tide', v, l, F.tide.has(v))))
      + group('moon', 'Moon', MOON.map(([v, l]) => chip('moon', v, l, F.moon.has(v))));
  }
  const LABEL = { when: Object.fromEntries(WHEN), water: Object.fromEntries(WATER.map(w => [w[0], w[1]])), tide: TIDE_LABEL, moon: Object.fromEntries(MOON) };
  function drawActive() {
    const a = [];
    for (const k of ['fish', 'spot', 'water', 'tide', 'moon']) for (const v of F[k]) a.push([k, v, LABEL[k] ? LABEL[k][v] : v]);
    if (F.when) a.push(['when', F.when, LABEL.when[F.when]]);
    $('#hlogActive').innerHTML = a.map(([k, v, l]) => `<button type="button" class="hlogchip on" data-rk="${k}" data-rv="${esc(v)}" aria-label="${esc(l)}, remove filter">${esc(l)} ${svg(IC.x, 18)}</button>`).join('');
    const n = nOn(), fb = $('#hlogFilt');
    fb.querySelector('span').textContent = n ? `Filters · ${n}` : 'Filters';
    fb.classList.toggle('on', n > 0);
  }

  // ---------- drawing the list ----------
  const urls = new Map();   // photo id -> object URL, for this visit
  const io = 'IntersectionObserver' in window ? new IntersectionObserver(guard(ents => { for (const x of ents) if (x.isIntersecting) { io.unobserve(x.target); loadPhoto(x.target); } }), { root: el, rootMargin: '300px' }) : null;
  K.undo.push(() => { if (io) io.disconnect(); for (const u of urls.values()) URL.revokeObjectURL(u); urls.clear(); });
  function loadPhoto(span) {
    const pid = span.dataset.pid; if (!pid) return;
    const put = u => { if (!u || !span.isConnected) return; const im = document.createElement('img'); im.alt = ''; im.src = u; span.textContent = ''; span.appendChild(im); };
    if (urls.has(pid)) { put(urls.get(pid)); return; }
    Promise.resolve(LG.photo(pid)).then(b => { if (b instanceof Blob) { const u = URL.createObjectURL(b); urls.set(pid, u); put(u); } }).catch(() => { /* placeholder stays */ });
  }
  const sizeTxt = e => e.size && e.size.v ? `${e.size.v} ${e.size.u}` : '';
  function rowHtml(e) {
    const id = esc(e.id), kept = e.kept === 'released' ? 'released' : e.kept === 'both' ? 'some released' : '';
    const sub = [fTime.format(new Date(e.t)), sizeTxt(e), kept, e.bait].filter(Boolean).map(esc).join(' · ');
    const ph = e.photo || !FA ? `<span class="hlph hlogph${e.photo ? '' : ' none'}"${e.photo ? ` data-pid="${esc(e.photo)}"` : ''} aria-hidden="true">${svg(IC.fish, 28)}</span>`
      : `<span class="hlph hlogph none art">${FA.img(e.species, 64)}</span>`;
    const on = opened.has(e.id);
    return `<div class="hlogitem"><button type="button" class="hlrow" data-id="${id}" aria-expanded="${on}" aria-controls="hld-${id}">${ph}
      <span class="hlt"><b>${esc(e.species)}${e.count > 1 ? ' ×' + e.count : ''}</b><small>${sub}</small></span>${svg(IC.chev, 20)}</button>
      <div class="hldet" id="hld-${id}" ${on ? '' : 'hidden'}>${on ? detHtml(e) : ''}</div></div>`;
  }
  function detHtml(e) {
    const rows = LG.condRows(e.cond).filter(r => r[0] !== 'Note');
    const extra = [e.bait ? ['Bait', e.bait] : null, e.method ? ['How', e.method] : null, e.notes ? ['Notes', e.notes] : null].filter(Boolean);
    const miss = !e.cond ? '<p class="hlogsub">No conditions were saved with this catch.</p>' : e.cond.live === false ? '<p class="hlogsub">Logged later: water temperature, current, waves and wind are only saved for catches logged within 6 hours.</p>' : '';
    return `<dl class="hlogdl">${[...rows, ...extra].map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(noEmoji(b))}</dd>`).join('')}</dl>${miss}
      <div class="hlogacts"><button type="button" class="hlogbtn" data-act="edit" data-id="${esc(e.id)}">Edit</button><button type="button" class="hlogbtn" data-act="chart" data-id="${esc(e.id)}">Show on chart</button></div>`;
  }
  // a backup that's due (the app's own rule, 14 days; 30 in the iPhone app): the reminder sits beside the Backup button
  function drawDue() {
    const n = $('#hlogDue'); let due = false; try { due = !!(LG.backupDue && LG.backupDue()); } catch (e) { due = false; }
    n.hidden = !due || LG.hidden; if (due) $('#hlogDueTxt').textContent = `Time for a backup. Last one: ${LG.lastBackup()}.`;
  }
  $('#hlogBkNow').onclick = guard(() => { Promise.resolve(LG.backup()).then(guard(drawDue), guard(drawDue)); });
  const bkCard = $('#bkCard');
  if (bkCard) { const mo = new MutationObserver(guard(drawDue)); mo.observe(bkCard, { attributes: true, attributeFilter: ['hidden'] }); K.undo.push(() => mo.disconnect()); }   // the share menu's backup finishes when its card closes
  let drawMs = -1;
  function draw() {
    drawDue();
    const t0 = performance.now();
    const msg = $('#hlogMsg'), empty = $('#hlogEmpty'), main = $('#hlogMain');
    if (LG.failed || LG.hidden) {
      msg.hidden = false; empty.hidden = true; main.hidden = true;
      msg.textContent = LG.failed ? 'Can’t read your catch log on this phone: the browser is blocking its storage (private browsing, or the phone is out of space). Nothing was changed. Close the app and open it again; if this stays, check the phone’s storage.'
        : 'Your log is hidden because Hide my stuff is on. Turn it off in My spots to see your catches.';
      drawMs = performance.now() - t0; return;
    }
    msg.hidden = true;
    if (!built) build();
    if (!built.n) { empty.hidden = false; main.hidden = true; drawMs = performance.now() - t0; return; }
    empty.hidden = true; main.hidden = false;
    let nE = 0, nT = 0, shown = 0; const html = [];
    for (const t of built.trips) {
      const es = t.es.filter(e => passes(e, built.info.get(e.id))); if (!es.length) continue;
      nE += es.length; nT++;
      if (shown >= limit) continue; shown++;
      const head = `${fDay.format(new Date(t.newest))}${t.spot ? ' · ' + t.spot : ''}`;
      html.push(`<section class="hltrip" aria-label="${esc(head)}"><h2 class="hlthead"><b>${esc(head)}</b><span>${plural(t.fish, 'fish', 'fish')}</span></h2>
        <p class="hltcond">${esc(t.cond)}</p>${es.map(rowHtml).join('')}</section>`);
    }
    const filtered = !!q || nOn() > 0;
    list.innerHTML = html.join('') || '<p class="hlognone">No catches match. Clear all to see every catch.</p>';
    $('#hlogCount').textContent = `${plural(nE, 'catch', 'catches')} on ${plural(nT, 'trip')}${filtered ? ` (of ${built.n})` : ''}`;
    $('#hlogClear').hidden = !filtered;
    const more = $('#hlogMore'); more.hidden = nT <= limit; more.textContent = `Show ${Math.min(40, nT - limit)} more trips`;
    if (io) for (const s of list.querySelectorAll('.hlogph[data-pid]')) io.observe(s); else for (const s of list.querySelectorAll('.hlogph[data-pid]')) loadPhoto(s);
    drawActive(); if (!panel.hidden) drawPanel();
    drawMs = performance.now() - t0;
  }
  LG.on(guard(() => { built = null; if (mode === 'page') draw(); }));

  // ---------- taps ----------
  const redraw = () => { limit = 40; draw(); };
  let qT = 0;
  $('#hlogQ').addEventListener('input', guard(() => { clearTimeout(qT); qT = setTimeout(guard(() => { q = $('#hlogQ').value.trim().toLowerCase(); redraw(); }), 120); }));
  K.undo.push(() => clearTimeout(qT));
  $('#hlogFilt').onclick = guard(() => { const on = panel.hidden; panel.hidden = !on; $('#hlogFilt').setAttribute('aria-expanded', String(on)); if (on) drawPanel(); });
  panel.onclick = guard(e => {
    const b = e.target.closest('[data-fv]'); if (!b) return; const k = b.closest('[data-fk]').dataset.fk, v = b.dataset.fv;
    if (k === 'when') F.when = F.when === v ? null : v; else if (F[k].has(v)) F[k].delete(v); else F[k].add(v);
    redraw(); drawPanel(); const again = panel.querySelector(`[data-fk="${k}"] [data-fv="${CSS.escape(v)}"]`); if (again) again.focus({ preventScroll: true });
  });
  $('#hlogActive').onclick = guard(e => { const b = e.target.closest('[data-rk]'); if (!b) return; const k = b.dataset.rk, v = b.dataset.rv; if (k === 'when') F.when = null; else F[k].delete(v); redraw(); });
  $('#hlogClear').onclick = guard(() => { q = ''; $('#hlogQ').value = ''; for (const k of ['fish', 'spot', 'water', 'tide', 'moon']) F[k].clear(); F.when = null; redraw(); });
  $('#hlogMore').onclick = guard(() => { limit += 40; draw(); });
  $('#hlogNew').onclick = guard(() => LG.logHere());
  $('#hlogBackup').onclick = guard(() => { H.go('settings'); setTimeout(() => { const b = $('#setBackup'); if (b) b.scrollIntoView({ block: 'center' }); }, 60); });   // Back up everything and Restore a backup live in Settings until the Bring in, save out screen (slice 3)
  $('#hlogEmpty').onclick = guard(e => { const b = e.target.closest('[data-act]'); if (!b) return; if (b.dataset.act === 'new') LG.logHere(); else LG.restore(); });
  list.onclick = guard(e => {
    const act = e.target.closest('[data-act]');
    if (act) { const id = act.dataset.id; if (act.dataset.act === 'edit') LG.edit(id); else { LG.chart(id); if (H.cur === 'log') H.go('map'); } return; }
    const r = e.target.closest('.hlrow'); if (!r) return; toggleRow(r.dataset.id);
  });
  function toggleRow(id, force) {
    const r = list.querySelector(`.hlrow[data-id="${CSS.escape(id)}"]`); if (!r) return;
    const on = force != null ? force : !opened.has(id); if (on) opened.add(id); else opened.delete(id);
    const d = document.getElementById('hld-' + id), e = (LG.catches || []).find(x => x.id === id);
    r.setAttribute('aria-expanded', String(on)); d.hidden = !on; d.innerHTML = on && e ? detHtml(e) : '';
  }
  el.querySelector('.hlogtabs').onclick = guard(e => {
    const b = e.target.closest('[data-lt]'); if (!b) return; const lt = b.dataset.lt;
    if (lt === 'catches') { el.scrollTo({ top: 0 }); return; }
    want = lt; tab(lt === 'patterns' ? 'log' : 'marks');   // the old panel, until Patterns and My spots are pages (slices 4 and 5)
  });

  // an old Mine or Log tab button (on the map's panel) asks for that part: Mine opens as before; the bar, Home's tile and a catch on the map open the page
  let asked = null, lastPanel = null; const hook = window.sfcHome;
  if (typeof hook === 'function') { window.sfcHome = function (k, v) { if (k === 'tab' && (v === 'marks' || v === 'log')) asked = v; return hook.call(this, k, v); };
    K.undo.push(() => { if (window.sfcHome !== hook && window.sfcHome) window.sfcHome = hook; }); }
  // ---------- showing (pages.js asks, inside home.js's router) ----------
  function show(sub, from) {
    const inPanel = mode === 'panel' && from === 'log' && asked;   // the old panel's own Mine and Log tabs keep it, as before
    const w = want || (inPanel ? (asked === 'marks' ? 'spots' : 'patterns') : null) || (from !== 'log' && asked === 'marks' ? 'spots' : null) || (from === 'settings' ? lastPanel : null); want = null; asked = null;   // (back from Settings: where it was opened)
    if (w === 'patterns' || w === 'spots') {
      lastPanel = w;   // the old panel over the map, as Plan's Spots
      el.hidden = true; K.setUnder(false); K.showBar(false); mode = 'panel'; setSheet('full');
      if (w === 'patterns') setTimeout(() => { const p = $('#logPatterns'); if (p && p.offsetParent) p.scrollIntoView({ block: 'start' }); }, 80);
      return true;
    }
    const was = !el.hidden; lastPanel = null;
    if (sheetEl.dataset.state !== 'closed') setSheet('closed');
    el.hidden = false; mode = 'page'; K.setUnder(true); K.showBar(true);
    for (const b of el.querySelectorAll('.hlogtabs [data-lt]')) { const on = b.dataset.lt === 'catches'; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); }
    draw();
    if (LG.openEntry && LG.openEntry !== seenOpen) {   // a catch tapped on the map: its row, open
      seenOpen = LG.openEntry; const id = seenOpen;
      if (!list.querySelector(`.hlrow[data-id="${CSS.escape(id)}"]`)) { $('#hlogClear').click(); limit = 1e6; draw(); }
      toggleRow(id, true); const r = list.querySelector(`.hlrow[data-id="${CSS.escape(id)}"]`); if (r) r.scrollIntoView({ block: 'start' });
    } else if (!was) { el.scrollTop = 0; if (from && from !== 'log') $('#hlogTitle').focus({ preventScroll: true }); }
    return true;
  }
  function hide() { if (!el.hidden) { el.hidden = true; K.setUnder(false); } mode = null; }
  if (window.sfcT) window.sfcT.logpage = { SLACK_MIN, stage, get drawMs() { return Math.round(drawMs * 10) / 10; }, get mode() { return mode; } };
  return { show: guard(show), hide: guard(hide), covers: () => !el.hidden, mode: () => mode, el };
};
