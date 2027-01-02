/* The Log book page (spec: "Log book page: the requirement", Kyle Dec 12, option A; v0.33.0, slice 1). Log book opens as a page in the
   Plan page's look: the newest catches first, grouped by trip (a day at a spot), each trip headed with the water temperature, tide and
   moon saved that day (only what was saved: never a made-up value), with search and filters and a count of what matches. Read-only:
   the catch log stays in app.js (IndexedDB, on this phone); this page only reads it (A.log) and uses the app's own ways to log, edit,
   show on the chart and restore.
   v0.36.0, slices 2 to 6 (each its own switch in CFG.pages; off = exactly as v0.34.0): a catch opens its own details page (logDetail);
   Backup opens Bring in, save out (logIO); Patterns with counts (logPatterns) and My spots with Spot match (logSpots) are on the page;
   a catch missing its moon, light or tide gets them worked out once a visit (logFill: app.js's logFill, no requests), and its water temperature, current, wind and waves filled in from past records
   (logPast, Dec 22, 2026: app.js's pastFill; one file for each date from the app's own site, so no request holds a place).
   pages.js starts it (CFG.pages.log) and hands it its kit; a mistake in here takes the pages out and Log book opens the old way.
   Tests: tools/test_logbook.py. Nothing here sends anything anywhere. */
window.sfcLogPage = (A, H, K) => {
  'use strict';
  const { $, esc, setSheet, sheetEl, tab } = A, LG = A.log, OTHER = !!(A.SITE && A.SITE.edition);   // OTHER: another site may keep a copy it can't read, so "only on this phone" isn't said there
  if (!LG) return null;
  const { make, guard, svg, ICONS } = K;
  const SW = Object.assign({ logDetail: false, logIO: false, logPatterns: false, logSpots: false, logFill: false, logPast: false }, (A.CFG && A.CFG.pages) || {});
  const TZ = 'America/Los_Angeles';
  const fDay = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: TZ });
  const fYear = new Intl.DateTimeFormat('en-US', { year: 'numeric', timeZone: TZ }), withYear = (f, x) => { const d = new Date(x), y = fYear.format(d); return f.format(d) + (y === fYear.format(new Date()) ? '' : ', ' + y); }, fDayY = x => withYear(fDay, x);   // another year's catch says which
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
    left: '<path d="m15 18-6-6 6-6"/>',   // chevron-left
    right: '<path d="m9 18 6-6-6-6"/>',   // chevron-right
    pin: '<path d="M20 10c0 4.99-5.54 10.19-7.4 11.8a1 1 0 0 1-1.2 0C9.54 20.19 4 14.99 4 10a8 8 0 0 1 16 0"/><circle cx="12" cy="10" r="3"/>',   // map-pin
    download: '<path d="M12 15V3"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/>',   // download
    sheet: '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M3 9h18"/><path d="M3 15h18"/><path d="M9 3v18"/>',   // sheet
    share: '<path d="M12 2v13"/><path d="m16 6-4-4-4 4"/><path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8"/>',   // share
    route: '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',   // route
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
  el.innerHTML = `<header class="hloghead" id="hlogHead"><h1 id="hlogTitle" tabindex="-1"><i class="hlogmark" aria-hidden="true"></i>Log book</h1>
      <button type="button" class="hlogbtn" id="hlogBackup" aria-label="Backup: back up, restore, import and export">${svg(IC.save, 20)}<span>Backup</span></button></header>
    <p class="hlogdue" id="hlogDue" role="status" hidden><span id="hlogDueTxt"></span><button type="button" class="hlogbtn" id="hlogBkNow">${svg(IC.save, 20)}<span>Back up now</span></button></p>
    <div class="hlogtabs" id="hlogTabs" role="group" aria-label="Log book">
      <button type="button" data-lt="catches">Catches</button><button type="button" data-lt="patterns">Patterns</button><button type="button" data-lt="spots">My spots</button></div>
    <div id="hlogMain"><div class="hlogfill" id="hlogFill" role="status" hidden><span></span><button type="button" class="hlogbtn">OK</button></div>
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
      <i class="ic ic-rod icart" aria-hidden="true"></i>
      <h2>Your log is empty</h2>
      <p>Log a catch on the water and the app saves the spot and that moment’s water temperature, tide, moon, wind and depth. Back home, find any catch here and see what your fish came on.</p>
      <button type="button" class="hlogcta" data-act="new">${svg(IC.plus, 22)}<span>Log a catch</span></button>
      <button type="button" class="hlogbtn wide" data-act="restore">${svg(IC.restore, 20)}<span>Restore a backup</span></button>
      <p class="hlogsub">New phone? Restore the backup file from your old one.</p></div></div>
    <div id="hlogMsg" hidden></div>
    <div id="hlogDetail" class="hlogview" hidden></div><div id="hlogIO" class="hlogview" hidden></div>
    <div id="hlogPat" class="hlogview" hidden></div><div id="hlogSpots" class="hlogview" hidden></div>
    <p class="hlognote" id="hlogNote">${OTHER ? 'Nobody else can see your log, not even us.' : 'Your log stays on this phone. Nobody else can see it, not even the developer.'}</p>`;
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
      let t = [...byKey.values()].find(t => t.day === d && t.es.some(o => LG.hasPos(o) !== LG.hasPos(e) ? false : !LG.hasPos(e) || Math.abs(o.lat - e.lat) < 1 / 60 && Math.abs(o.lon - e.lon) < 1 / 50));
      if (!t) { t = { key: d + '|' + e.id, day: d, spot: null, es: [] }; byKey.set(t.key, t); }
      t.es.push(e);
    }
    const trips = [...byKey.values()];
    for (const t of trips) {
      t.es.sort((a, b) => b.t.localeCompare(a.t)); t.newest = t.es[0].t;
      t.fish = t.es.reduce((s, e) => s + (e.count || 1), 0); t.cond = tripCond(t.es);
      for (const e of t.es) info.set(e.id, { trip: t, spot: t.spot, hay: [e.species, t.spot, LG.hasPos(e) ? '' : 'no position', e.bait, e.method, e.notes].filter(Boolean).join(' ').toLowerCase() });
    }
    trips.sort((a, b) => b.newest.localeCompare(a.newest));
    built = { trips, info, n: es.length };
  }
  function tripCond(es) {   // only what was saved: a missing reading is left out, never filled in
    const out = [], c = es.map(e => e.cond).filter(Boolean);
    // Keep each range with its own chart, even when a trip spans a chart update.
    const water = new Map();
    for (const e of es) {
      const s = e.cond && e.cond.sst;
      if (!s || !Number.isFinite(s.f)) continue;
      const note = LG.sstChart(e.cond, Date.parse(e.t));
      const key = note && s.src === 'mur' ? 'about' + note : note;
      if (!water.has(key)) water.set(key, { note, lo: s.f, hi: s.f, about: false });
      const g = water.get(key);
      g.lo = Math.min(g.lo, s.f); g.hi = Math.max(g.hi, s.f);
      if (s.src === 'mur') g.about = true;
    }
    for (const { lo, hi, about, note } of water.values()) {
      const range = about ? `about ${Math.round(lo) === Math.round(hi) ? '' : Math.round(lo) + '–'}${Math.round(hi)}`
        : hi - lo >= 0.05 ? `${lo.toFixed(1)}–${hi.toFixed(1)}` : lo.toFixed(1);
      out.push(`Water ${range}°F${note}`);
    }
    const tw = [...new Set(es.filter(e => e.cond && e.cond.tide).map(e => STAGE_WORD[stage(e.cond.tide, e.t)]))];
    if (tw.length) out.push(`${tw.join(' and ')} tide`);
    const m = c.find(x => x.moon && x.moon.name);
    if (m) out.push(`${m.moon.name.toLowerCase()}, ${m.moon.lit}% lit`);
    return out.length ? out.join(' · ') : 'No conditions saved';
  }

  // ---------- search and filters ----------
  const F = { fish: new Set(), spot: new Set(), when: null, water: new Set(), tide: new Set(), moon: new Set(), position: new Set() };
  let q = '', limit = 40, want = null, mode = null, seenOpen = LG.openEntry, seenAsk = LG.openAsk;   // seenAsk: app.js counts each catch tapped on the map (fixes-nav: the same catch twice)
  const opened = new Set();
  const WATER = [['lt63', 'Under 63°F', f => f < 63], ['63-66', '63–66°F', f => f >= 63 && f < 66], ['66-69', '66–69°F', f => f >= 66 && f < 69], ['69+', '69°F and up', f => f >= 69]];
  const WHEN = [['last', 'Last trip'], ['d30', 'Last 30 days'], ['season', 'This year']];
  const MOON = [['new', 'New moon'], ['crescent', 'Crescent'], ['half', 'Half moon'], ['gibbous', 'Gibbous'], ['full', 'Full moon']];
  const TIDE = [['incoming', 'Incoming'], ['outgoing', 'Outgoing'], ['slack-high', 'Slack (high)'], ['slack-low', 'Slack (low)']];
  const TIDE_LABEL = { incoming: 'Incoming tide', outgoing: 'Outgoing tide', 'slack-high': 'Slack (high)', 'slack-low': 'Slack (low)' };
  const nOn = () => F.fish.size + F.spot.size + (F.when ? 1 : 0) + F.water.size + F.tide.size + F.moon.size + F.position.size;
  function passes(e, i) {
    const c = e.cond || {};
    if (q && !q.split(/\s+/).every(w => i.hay.includes(w))) return false;
    if (F.position.size && LG.hasPos(e)) return false;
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
    for (const k of ['fish', 'spot', 'water', 'tide', 'moon', 'position']) for (const v of F[k]) a.push([k, v, LABEL[k] ? LABEL[k][v] : v]);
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
  // a catch saved without a position: what's missing, and what can still be added (readings only describe "now", so for 6 hours; past records fill in the rest)
  const NOPOS = e => `No position yet. Set the place to add ${Date.now() - Date.parse(e.t) < 6 * 36e5 || (LG.pastOn() && Date.parse(e.t) >= Date.UTC(2022, 0, 1, 8)) ? 'its water, wind, tide and depth' : 'its tide, light and depth. Water temperature, current, waves and wind are only saved within 6 hours'}.`;
  const PAST = { Water: 'sst', Current: 'cur', Wind: 'wind', Waves: 'waves' }, srcHtml = src => src ? `<small class="hlpast">${esc(src)}</small>` : '';
  function lateHtml(e) {   // under a catch's conditions: what the filled-in lines are, or what happens next for one logged late
    const c = e.cond || {}, fl = c.filled || {}, sub = t => t ? `<p class="hlogsub">${esc(t)}</p>` : '';
    if (Object.values(PAST).some(k => c[k] && fl[k] && typeof fl[k] === 'object')) return sub('Lines marked “Filled in later” come from past records for that day and place, not from the moment you logged it.');
    return LG.hasPos(e) && c.live !== true && (!c.was || LG.pastOn()) && !(c.past && Object.keys(c.past).length) && Object.values(PAST).some(k => !c[k]) ? sub(LG.pastNote(Date.parse(e.t))) : '';
  }
  function detHtml(e) {
    const rows = LG.condRows(e.cond, Date.parse(e.t), e).filter(r => r[0] !== 'Note'), at = LG.hasPos(e);
    const extra = [e.bait ? ['Bait', e.bait] : null, e.method ? ['How', e.method] : null, e.notes ? ['Notes', e.notes] : null].filter(Boolean);
    const miss = e.cond && e.cond.pend && LG.hasPos(e) ? '<p class="hlogsub">Its readings are still coming. They’re added when the app has its data.</p>' : !e.cond ? '<p class="hlogsub">No conditions were saved with this catch.</p>' : !LG.hasPos(e) ? `<p class="hlogsub">${NOPOS(e)}</p>` : lateHtml(e);
    return `<dl class="hlogdl">${[...rows, ...extra].map(([a, b, src]) => `<dt>${esc(a)}</dt><dd>${esc(noEmoji(b))}${srcHtml(src)}</dd>`).join('')}</dl>${miss}
      <div class="hlogacts"><button type="button" class="hlogbtn" data-act="edit" data-id="${esc(e.id)}">${at ? 'Edit' : 'Set the place'}</button>${at ? `<button type="button" class="hlogbtn" data-act="chart" data-id="${esc(e.id)}">Show on chart</button>` : ''}</div>`;
  }
  // a backup that's due (the app's own rule, 14 days; 30 in the iPhone app): the reminder sits beside the Backup button
  function drawDue() {
    const n = $('#hlogDue'); let due = false; try { due = !!(LG.backupDue && LG.backupDue()); } catch (e) { due = false; }
    n.hidden = !due || LG.hidden || view === 'detail' || view === 'io'; if (due) $('#hlogDueTxt').textContent = `Time for a backup. Last one: ${LG.lastBackup()}.`;
  }
  $('#hlogBkNow').onclick = guard(() => { Promise.resolve(LG.backup()).then(guard(drawDue), guard(drawDue)); });
  const bkCard = $('#bkCard');
  if (bkCard) {
    const mo = new MutationObserver(guard(() => {
      drawDue();
      if (bkCard.hidden && view === 'io') drawIO();   // Share or a confirmed download can finish after the file was built
    }));
    mo.observe(bkCard, { attributes: true, attributeFilter: ['hidden'] }); K.undo.push(() => mo.disconnect());
  }
  let drawMs = -1;
  function drawFill() {   // app.js filled in past catches: said once, until OK
    const f = $('#hlogFill'), t = LG.pastDone && !LG.hidden ? LG.pastDone() : null; f.hidden = !t; if (t) f.querySelector('span').innerHTML = `<b>${esc(t.head)}</b>${esc(t.rest)}`;
  }
  $('#hlogFill button').onclick = guard(() => { LG.pastOk(); drawFill(); });
  function draw() {
    drawDue(); drawFill();
    const t0 = performance.now();
    const msg = $('#hlogMsg'), empty = $('#hlogEmpty'), main = $('#hlogMain');
    if (LG.failed || LG.hidden) {
      msg.hidden = false; empty.hidden = true; main.hidden = true;
      msg.innerHTML = said(LG.failed ? 'Can’t read your catch log on this phone: the browser is blocking its storage (private browsing, or the phone is out of space). Nothing was changed. Close the app and open it again; if this stays, check the phone’s storage.' : HID);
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
      const head = `${fDayY(t.newest)}${t.spot ? ' · ' + t.spot : ''}`;
      const missing = es.some(e => !LG.hasPos(e));
      const filter = missing ? `<button type="button" class="hlogchip" data-no-position aria-pressed="${!!F.position.size}">No position</button>` : '';
      html.push(`<section class="hltrip" aria-label="${esc(head)}"><h2 class="hlthead"><b>${esc(head)}</b>${filter}<span>${plural(t.fish, 'fish', 'fish')}</span></h2>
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
  let logHeard = LG.loaded || (LG.catches || []).length > 0 || !!LG.failed, waitDetail = null, waitT = 0;   // fixes-nav: a reload on a catch's details waits for the log to load
  K.undo.push(() => clearTimeout(waitT));
  LG.onWater(guard(() => { if (mode === 'page' && view === 'spots') drawSm(); }));   // a newer chart: the spot match says how it is right now
  LG.on(guard(() => {
    built = null;
    // Tracks and spots can notify us before the first catch read finishes.
    if (LG.loaded !== false) logHeard = true;
    if (waitDetail && logHeard && takeWait()) return;
    if (mode === 'page') redraw2();
  }));

  // left open past midnight, or opened again the next day: "This year", "Last 30 days" and the years on dates are now's at once (a catch's details and Bring in, save out stay still: someone may be in the middle of them)
  let drawnDay = '';
  const newDay = guard(() => { if (mode === 'page' && view !== 'detail' && view !== 'io' && document.visibilityState === 'visible' && drawnDay !== fKey.format(new Date())) redraw2(); });
  const dayT = setInterval(newDay, 60e3); document.addEventListener('visibilitychange', newDay);
  K.undo.push(() => { clearInterval(dayT); document.removeEventListener('visibilitychange', newDay); });

  // ---------- v0.36.0: the page's views (list; a catch's details and Bring in, save out over it; Patterns; My spots) ----------
  let view = 'list', listY = 0, detailId = null;
  const VIEWS = { detail: '#hlogDetail', io: '#hlogIO', pat: '#hlogPat', spots: '#hlogSpots' };
  function setView(v, id) {
    leaveRecent();
    if (view === 'list' && v !== 'list') listY = el.scrollTop;
    view = v; el.dataset.view = v; if (v === 'detail') detailId = id;
    const sub = v === 'detail' || v === 'io';
    $('#hlogHead').hidden = sub; $('#hlogTabs').hidden = sub; $('#hlogNote').hidden = v !== 'list';
    for (const [k, sel] of Object.entries(VIEWS)) $(sel).hidden = k !== v;
    if (v !== 'list') { $('#hlogMain').hidden = true; $('#hlogEmpty').hidden = true; $('#hlogMsg').hidden = true; }
    const tabOf = v === 'pat' ? 'patterns' : v === 'spots' ? 'spots' : 'catches';
    for (const b of el.querySelectorAll('.hlogtabs [data-lt]')) { const on = b.dataset.lt === tabOf; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); }
    redraw2();
    if (v === 'list') el.scrollTop = listY; else { el.scrollTop = 0; const h = el.querySelector(VIEWS[v] + ' [data-focus]'); if (h && sub) h.focus({ preventScroll: true }); }
  }
  // Kyle, Dec 14, 7:42 AM: "back swipe returns to the list". A catch's details and Bring in, save out are a step in the phone's history (home.js step), so
  // the back gesture closes them; the page's own Back button steps back the same way (no extra step is left behind)
  function openSub(v, id) { setView(v, id); if (H.step) H.step(v, id); }
  function closeSub() { const st = history.state; if (H.step && st && st.sfc === 'log' && st.sub) history.back(); else setView('list'); }
  function step(sub, id) {   // a back or forward step landed on the Log book, or a reload on one (home.js asks through pages.js); false: that screen can't be shown, home.js steps off it
    if (mode !== 'page') return !sub;
    if (!sub) { if (view === 'detail' || view === 'io') setView('list'); return true; }
    if (sub === 'detail' && SW.logDetail && id) {
      if ((LG.catches || []).some(e => e.id === id)) { if (!built) build(); setView('detail', id); return true; }
      if (!logHeard) {
        waitDetail = id;
        clearTimeout(waitT);
        // The log reports both success and failure. Only an older app
        // without that signal needs a separate timeout here.
        if (LG.loaded === undefined) waitT = setTimeout(guard(() => {
          if (waitDetail) { logHeard = true; takeWait(); }
        }), 4000);
        return true;
      }
      return false;   // (a catch no longer there)
    }
    if (sub === 'io' && SW.logIO) { setView('io'); return true; }
    return false;
  }
  function takeWait() {   // the log has loaded: the details a reload was waiting for, or off their step when the catch is gone
    const id = waitDetail, st = history.state; waitDetail = null; clearTimeout(waitT);
    if (mode !== 'page' || !st || st.sfc !== 'log' || st.sub !== 'detail' || st.id !== id) return false;
    if ((LG.catches || []).some(e => e.id === id)) { build(); setView('detail', id); } else { setView('list'); history.back(); }
    return true;
  }
  function redraw2() {
    drawnDay = fKey.format(new Date());
    if (view === 'list') { draw(); return; }
    drawDue();
    if (view === 'detail') drawDetail(); else if (view === 'io') drawIO(); else if (view === 'pat') drawPat(); else if (view === 'spots') drawSpots();
  }
  // Hide my stuff is kept through a restart, so every place that says things are hidden has the button that shows them again (a tester's fault, Dec 27: My spots left out the only way to it)
  const HID = 'Hide my stuff is on, so your spots, routes, tracks and catches don’t show. Nothing was deleted.';
  const said = t => `<p class="hlogmsg" role="status">${t}</p>${LG.hidden ? '<button type="button" class="hlogcta hlshow" data-act="show">Show my stuff</button>' : ''}`;
  el.addEventListener('click', guard(ev => { if (!ev.target.closest('[data-act="show"]')) return; LG.show(); built = null; redraw2(); const t = [el.querySelector('.hlogtabs .on'), el.querySelector('.hlogback'), el.querySelector('#hlogDetail .hlogback')].find(b => b && b.getClientRects().length); if (t) t.focus({ preventScroll: true }); }));
  const blocked = box => {   // the log can't be read, or Hide my stuff is on: Patterns and My spots say so (Bring in, save out still works)
    if (!(LG.failed || LG.hidden)) return false;
    box.innerHTML = said(LG.failed ? 'Can’t read your catch log on this phone: the browser is blocking its storage. Nothing was changed. Restore a backup from Backup if your log is gone.' : HID);
    return true;
  };
  const back = `<button type="button" class="hlogback" data-act="back">${svg(IC.left, 20)}<span>Log book</span></button>`;
  const cap = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : t;

  // ---------- slice 2: a catch's details ----------
  const COND_ORDER = ['Water', 'Tide', 'Moon', 'Light', 'Current', 'Wind', 'Waves', 'Depth'];
    function condTable(e) {
    const c = e.cond || null, all = LG.condRows(c, Date.parse(e.t), e).filter(r => r[0] !== 'Note'), got = new Map(all.map(([a, b]) => [a, noEmoji(b)])), src = new Map(all.map(r => [r[0], r[2]]));
    if (c && c.tide && got.has('Tide')) { const st = stage(c.tide, e.t); got.set('Tide', cap(got.get('Tide').replace(/^(incoming|outgoing)/, STAGE_WORD[st]))); }
    const rows = COND_ORDER.map(k => got.has(k) ? [k, got.get(k), src.get(k)] : [k, (PAST[k] && LG.gapText(c, PAST[k])) || (c && c.pend ? 'Still coming' : 'Not saved'), '', true]);   // the last: nothing there
    for (const [k, v] of got) if (!COND_ORDER.includes(k)) rows.push([k, v, src.get(k)]);
    return rows;
  }
  function drawDetail() {
    const box = $('#hlogDetail'), e = (LG.catches || []).find(x => x.id === detailId);
    if (!e) {   // gone (deleted from its form): the list, and off the details' step, so the next Back leaves the Log book (fixes-nav)
      const st = history.state, on = !!(H.step && st && st.sfc === 'log' && st.sub === 'detail');
      setView('list'); if (on) history.back(); return;
    }
    if (LG.hidden) { box.innerHTML = back + said(HID); return; }
    const t = new Date(e.t), info = built && built.info.get(e.id), spot = (info && info.spot) || (e.cond && e.cond.spot && e.cond.spot.n) || '';
    const at0 = LG.hasPos(e), kept = e.obs ? 'conditions only' : e.kept === 'released' ? 'released' : e.kept === 'both' ? 'some released' : 'kept';
    const sub = [fDayY(t), fTime.format(t), spot || (at0 ? '' : 'No position'), kept].filter(Boolean).map(esc).join(' · ');
    const hero = e.photo ? `<span class="hldhero hlogph" data-pid="${esc(e.photo)}" aria-hidden="true">${svg(IC.fish, 56)}</span>`
      : `<span class="hldhero hlogph none${FA ? ' art' : ''}">${FA ? FA.img(e.species, 240) : svg(IC.fish, 56)}</span>`;
    const c = e.cond, fl = (c && c.filled) || {}, saved = c ? Object.keys(c).filter(k => !['live', 'pend', 'filled', 'past', 'was', 'from', 'held'].includes(k) && !fl[k]) : [];
    const why = !at0 ? `<p class="hlogsub">${NOPOS(e)}</p>` : c && c.pend ? '<p class="hlogsub">Its readings are still coming. They’re added when the app has its data.</p>' : !c || (!saved.length && !c.was && !Object.values(PAST).some(k => c[k])) ? `<p class="hlogsub">No conditions were saved with this catch.${Object.keys(fl).length ? ' What is shown was worked out later from its time and place.' : ''}</p>${lateHtml(e)}`
      : lateHtml(e);
    const more = [at0 ? ['Place', LG.gps(e)] : null, e.seen && LG.seenText ? ['You saw', LG.seenText(e.seen)] : null, e.size && e.size.v ? ['Size', sizeTxt(e)] : null, e.bait ? ['Bait', e.bait] : null,
      e.method ? ['How', e.method] : null, e.notes ? ['Notes', e.notes] : null].filter(Boolean);
    box.innerHTML = `${back}${hero}<h2 class="hldtitle" tabindex="-1" data-focus>${esc(e.species)}${e.count > 1 ? ' ×' + e.count : ''}</h2><p class="hldsub">${sub}</p>
      <div class="hlogcard"><div><h3 class="hlsec">That day’s conditions</h3><dl class="hlogdl hlogcond">${condTable(e).map(([a, b, src, none]) => `<dt>${esc(a)}</dt><dd${none ? ' class="none"' : ''}>${esc(b)}${srcHtml(src)}</dd>`).join('')}</dl>${why}</div></div>
      ${more.length ? `<dl class="hlogdl hldmore">${more.map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(noEmoji(b))}</dd>`).join('')}</dl>` : ''}
      <div class="hlogacts${at0 ? ' three' : ''}">${at0 ? '' : '<button type="button" class="hlogcta" data-act="edit">Set the place</button>'}${at0 ? `<button type="button" class="hlogbtn" data-act="edit">Edit</button><button type="button" class="hlogbtn" data-act="chart">On chart</button><button type="button" class="hlogbtn" data-act="route">${svg(IC.route, 18)}<span>Route</span></button>` : ''}</div>`;
    const h = box.querySelector('.hldhero[data-pid]'); if (h) loadPhoto(h);
  }
  $('#hlogDetail').onclick = guard(ev => {
    const b = ev.target.closest('[data-act]'); if (!b) return; const a = b.dataset.act, id = detailId;
    if (a === 'back') closeSub();
    else if (a === 'edit') LG.edit(id);
    else if (a === 'chart') { LG.chart(id); setView('list'); if (H.cur === 'log') H.go('map'); }
    else if (a === 'route') { setView('list'); if (H.cur === 'log') H.go('map'); setTimeout(guard(() => LG.route(id)), 60); }
  });

  // ---------- slice 3: Bring in, save out ----------
  const fMon = new Intl.DateTimeFormat('en-US', { month: 'short', day: 'numeric', timeZone: TZ }), fMonth = x => withYear(fMon, x);
  const armed = { csv: 0, share: 0 }; let armT = 0;
  K.undo.push(() => clearTimeout(armT));
  function ioRow(k, icon, title, line) {
    return `<div class="hlio"><button type="button" class="hliorow" data-io="${k}">${svg(icon, 22)}<span class="hlt"><b>${esc(title)}</b><small>${esc(line)}</small></span>${svg(IC.right, 20)}</button></div>`;
  }
  function drawIO() {
    const es = LG.catches || [], ph = es.filter(e => e.photo).length, mk = (LG.marks || []).length, last = LG.lastBackupAt ? LG.lastBackupAt() : 0;
    let due = false; try { due = !!(LG.backupDue && LG.backupDue()); } catch (e) { due = false; }
    const csvLine = armed.csv ? `Tap again to export. The file has the exact spot of ${LG.hidden ? 'every catch, also while they’re hidden' : es.length > 1 ? `all ${es.length} catches` : 'your catch'}: anyone you send it to can see them.` : 'Every catch and its conditions, for Excel, Numbers or Google Sheets.';
    const shLine = armed.share ? `Tap again to make the file. Anyone you send it to will see all ${LG.hidden ? 'your spots' : plural(mk, 'spot')}, with your routes and tracks.` : 'Your spots, routes and tracks as a GPX file, for a chartplotter or another app.';
    $('#hlogIO').innerHTML = `${back}<h2 class="hlogbig" tabindex="-1" data-focus>Bring in, save out</h2>
      <div class="hlogcard hlogbk${due ? ' due' : ''}"><div><h3 class="hlsec">Backup</h3>
        <p class="hlbklast">${last ? `Last backup: ${esc(fMonth(last))}, ${esc(LG.lastBackup())}` : 'No backup yet'}</p>
        ${due ? '<p class="hlbkdue">Time for a backup.</p>' : ''}
        <p>${LG.hidden ? 'A backup holds everything, also what’s hidden.' : `A backup now holds ${plural(es.length, 'catch', 'catches')} with ${plural(ph, 'photo')}, ${plural(mk, 'spot')}, ${plural(LG.nRoutes || 0, 'route')} and ${plural(LG.nTracks || 0, 'track')}.`}</p>
        <div class="hlio"><button type="button" class="hlogcta" data-io="backup">${svg(IC.save, 22)}<span>Back up everything</span></button>
        <p class="hlogsub">One file with everything, photos too. Save it to Files or Google Drive.</p></div></div></div>
      <h3 class="hlsec">Bring in</h3>
      ${ioRow('restore', IC.restore, 'Restore a backup', 'Bring a backup file back. Nothing here is deleted.')}
      ${ioRow('add', IC.download, 'Add spots', 'From a GPX, KML or CSV file, or a screenshot of a plotter list. Read on this phone.')}
      <h3 class="hlsec">Save out</h3>
      ${ioRow('csv', IC.sheet, 'Export spreadsheet (CSV)', csvLine)}
      ${ioRow('share', IC.share, 'Share my spots', shLine)}
      <p class="hlognote">Backups and exports hold your exact spots. Keep them private: anyone with the file can see them.</p>`;
  }
  $('#hlogIO').onclick = guard(ev => {
    const b = ev.target.closest('[data-act=back], [data-io]'); if (!b) return;
    if (b.dataset.act === 'back') { closeSub(); return; }
    const k = b.dataset.io, refocus = () => { const n = $(`#hlogIO [data-io="${k}"]`); if (n) n.focus({ preventScroll: true }); };
    if (k === 'backup') Promise.resolve(LG.backup()).then(guard(() => { if (view === 'io') drawIO(); drawDue(); }), guard(() => { if (view === 'io') drawIO(); }));
    else if (k === 'restore') LG.restore();
    else if (k === 'add') LG.addSpots();
    else if (k === 'csv' || k === 'share') {   // exact positions in a file: a deliberate two-tap choice, as in the old panel
      const none = k === 'csv' ? !(LG.catches || []).length : !((LG.marks || []).length + (LG.nRoutes || 0) + (LG.nTracks || 0));
      if (none) { b.querySelector('small').textContent = k === 'csv' ? 'No catches to export yet.' : 'No spots to share yet.'; return; }
      if (!armed[k]) { armed.csv = armed.share = 0; armed[k] = 1; clearTimeout(armT); armT = setTimeout(guard(() => { armed.csv = armed.share = 0; if (view === 'io') drawIO(); }), 8000); drawIO(); refocus(); return; }
      armed[k] = 0; clearTimeout(armT); drawIO(); refocus();
      if (k === 'csv') LG.csv(); else LG.gpx();
    }
  });


  // ---------- slice 4: Patterns with counts (Kyle Dec 12: 5 fish from 3 trips; slack its own stage; sizes compared within one fish) ----------
  const MIN_FISH = 5, MIN_TRIPS = 3, CLEAR = 0.5;   // a pattern: at least MIN_FISH fish from MIN_TRIPS trips with it saved; clear when one bucket holds more than CLEAR of them
  const curB = w => !w ? null : /uphill/i.test(w) ? 'uphill' : /downhill/i.test(w) ? 'downhill' : 'slack';
  const depB = d => typeof d !== 'number' || !(d > 0) ? null : d < 30 ? 'lt30' : d < 60 ? '30-60' : d < 120 ? '60-120' : '120+';
  const waterB = f => typeof f !== 'number' || !isFinite(f) ? null : (WATER.find(([, , ok]) => ok(f)) || [null])[0];
  const CONDS = [   // key, heading, the saved condition ("have ... saved"), its bucket, buckets in order [key, label, "came ..."]
    ['water', 'Water temperature', 'a water temperature', e => waterB(e.cond && e.cond.sst && e.cond.sst.f),
      [['lt63', 'Under 63°F', 'came in under 63°F water'], ['63-66', '63–66°F', 'came in 63 to 66°F water'], ['66-69', '66–69°F', 'came in 66 to 69°F water'], ['69+', '69°F and up', 'came in 69°F and warmer water']]],
    ['tide', 'Tide', 'the tide', e => e.cond && e.cond.tide ? stage(e.cond.tide, e.t) : null,
      [['incoming', 'Incoming', 'came on an incoming tide'], ['outgoing', 'Outgoing', 'came on an outgoing tide'], ['slack-high', 'Slack (high)', 'came on the slack (high)'], ['slack-low', 'Slack (low)', 'came on the slack (low)']]],
    ['light', 'Light', 'the light', e => e.cond && e.cond.sun ? e.cond.sun.phase : null,
      [['dawn', 'Before sunrise', 'came before sunrise'], ['day', 'Daylight', 'came in daylight'], ['dusk', 'After sunset', 'came after sunset'], ['night', 'Night', 'came at night']]],
    ['moon', 'Moon', 'the moon', e => e.cond && e.cond.moon && typeof e.cond.moon.lit === 'number' ? LG.moonBucket(e.cond.moon.lit) : null,
      [['new', 'New moon', 'came on a new moon'], ['crescent', 'Crescent', 'came on a crescent moon'], ['half', 'Half moon', 'came on a half moon'], ['gibbous', 'Gibbous', 'came on a gibbous moon'], ['full', 'Full moon', 'came on a full moon']]],
    ['depth', 'Depth', 'a depth', e => depB(e.cond && e.cond.depthFt),
      [['lt30', 'Under 30 ft', 'came in under 30 ft of water'], ['30-60', '30–60 ft', 'came in 30 to 60 ft'], ['60-120', '60–120 ft', 'came in 60 to 120 ft'], ['120+', '120 ft and deeper', 'came in 120 ft or deeper']]],
    ['current', 'Current', 'the current', e => curB(e.cond && e.cond.cur && e.cond.cur.word),
      [['uphill', 'Uphill', 'came on an uphill current'], ['downhill', 'Downhill', 'came on a downhill current'], ['slack', 'Slack or sideways', 'came on a slack or sideways current']]],
    ['bait', 'Bait', 'the bait', e => e.bait || null, null],
  ];
  let patFish = null;
  const tripOf = e => { const i = built && built.info.get(e.id); return i ? i.trip.key : e.id; };
  const fishOf = e => e.count || 1;
  function needLine(name, n, t) {
    const f = Math.max(0, MIN_FISH - n), d = Math.max(0, MIN_TRIPS - t);
    return f && d ? `log ${f} more ${name} on ${d} more trips` : f ? `log ${f} more ${name}` : `log ${name} on ${plural(d, 'more trip')}`;
  }
  function condCard([k, head, noun, get, bks], es, name) {
    // late: fish whose reading was filled in later from past records
    const m = new Map(), pk = { water: 'sst', current: 'cur' }[k]; let n = 0, late = 0; const trips = new Set();
    for (const e of es) { const b = get(e); if (b == null) continue; const x = m.get(b) || { n: 0, trips: new Set() }; x.n += fishOf(e); x.trips.add(tripOf(e)); m.set(b, x); n += fishOf(e); trips.add(tripOf(e)); const fl = pk && e.cond.filled; if (fl && fl[pk] && typeof fl[pk] === 'object') late += fishOf(e); }
    const buckets = bks ? bks.map(([b, label, came]) => ({ b, label, came, n: (m.get(b) || { n: 0 }).n, trips: (m.get(b) || { trips: new Set() }).trips }))
      : [...m].sort((a, c) => c[1].n - a[1].n || String(a[0]).localeCompare(c[0])).slice(0, 5).map(([b, x]) => ({ b, label: b, came: `came on ${String(b).toLowerCase()}`, n: x.n, trips: x.trips }));
    let body;
    if (n < MIN_FISH || trips.size < MIN_TRIPS) {
      body = `<p class="hlphead">Not enough yet</p><p>${n ? `Only ${n} ${name} from ${plural(trips.size, 'trip')} have ${noun} saved.` : `None of your ${name} have ${noun} saved yet.`} A pattern needs ${MIN_FISH} fish from ${MIN_TRIPS} different trips: ${needLine(name, n, trips.size)}.</p>`;
    } else {
      const top = buckets.slice().sort((a, c) => c.n - a.n)[0];
      const head2 = top.n > n * CLEAR ? `${top.n} of your ${n} ${name} ${top.came}` : 'No clear pattern yet';
      const sub = top.n > n * CLEAR ? `Those ${top.n} came on ${top.trips.size === 1 ? 'one trip' : `${top.trips.size} different trips`}. ${n} ${name} have ${noun} saved, from ${plural(trips.size, 'trip')}.`
        : `Your ${n} ${name} are spread: ${buckets.filter(x => x.n).map(x => `${x.n} ${x.label.toLowerCase()}`).join(', ')}.`;
      body = `<p class="hlphead">${esc(head2)}</p><p>${esc(sub)}${late ? ` ${late} of them ${late === 1 ? 'uses' : 'use'} a reading filled in later from past records.` : ''}</p><div class="hlprs">${buckets.map(x => `<div class="hlpr${x === top && top.n > n * CLEAR ? ' top' : ''}"><span class="hlprl">${esc(x.label)}</span><span class="hlprb" aria-hidden="true"><i style="width:${Math.round(x.n / n * 100)}%"></i></span><b>${x.n} of ${n}</b></div>`).join('')}</div>`;
    }
    return `<section class="hlogcard hlpc" data-pc="${k}"><div><h3 class="hlsec">${esc(head)}</h3>${body}</div></section>`;
  }
  function sizeCard(es, name) {
    const units = new Map(); for (const e of es) if (e.size && e.size.v > 0) units.set(e.size.u, (units.get(e.size.u) || 0) + 1);
    const u = [...units].sort((a, b) => b[1] - a[1])[0], sz = u ? es.filter(e => e.size && e.size.v > 0 && e.size.u === u[0]) : [];
    const trips = new Set(sz.map(tripOf)); let body;
    if (sz.length < MIN_FISH || trips.size < MIN_TRIPS) {
      body = `<p class="hlphead">Not enough sizes yet</p><p>${sz.length ? `${plural(sz.length, name, name)} ${sz.length === 1 ? 'has' : 'have'} a size saved, from ${plural(trips.size, 'trip')}.` : `None of your ${name} have a size saved yet.`} Comparing sizes needs ${MIN_FISH} from ${MIN_TRIPS} different trips.</p>`;
    } else {
      const big = sz.slice().sort((a, b) => b.size.v - a.size.v).slice(0, Math.ceil(sz.length / 2)), lo = big[big.length - 1].size.v, hi = big[0].size.v;
      const pick = (get, list) => { const m = new Map(); for (const e of big) { const b = get(e); if (b) m.set(b, (m.get(b) || 0) + 1); } const best = [...m].sort((a, b) => b[1] - a[1] || list.findIndex(x => x[0] === a[0]) - list.findIndex(x => x[0] === b[0]))[0]; return best ? [best, list.find(x => x[0] === best[0])] : null; };
      const t = pick(CONDS[1][3], CONDS[1][4]) || pick(CONDS[0][3], CONDS[0][4]);
      body = `<p class="hlphead">Your ${big.length} biggest ${esc(name)} (${lo} to ${hi} ${esc(u[0])})${t ? `: ${t[0][1]} of ${big.length} ${esc(t[1][2])}` : ''}</p>
        <p>${t ? `Compared within your ${plural(sz.length, name, name)} with a size saved, from ${plural(trips.size, 'trip')}.` : 'No tide or water temperature was saved with them.'}</p>`;
    }
    return `<section class="hlogcard hlpc" data-pc="size"><div><h3 class="hlsec">Sizes</h3>${body}</div></section>`;
  }
  function drawPat() {
    const box = $('#hlogPat'); if (blocked(box)) return;
    if (!built) build();
    const fishEs = built.trips.flatMap(t => t.es);   // (catches only: build() leaves out the conditions-only entries)
    const tally = new Map(); for (const e of fishEs) tally.set(e.species, (tally.get(e.species) || 0) + fishOf(e));
    const kinds = [...tally].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(x => x[0]);
    if (patFish == null || (patFish !== '*' && !tally.has(patFish))) patFish = kinds[0] || '*';
    const es = patFish === '*' ? fishEs : fishEs.filter(e => e.species === patFish), name = patFish === '*' ? 'fish' : patFish.toLowerCase();
    const n = es.reduce((a, e) => a + fishOf(e), 0), trips = new Set(es.map(tripOf)).size;
    const chips = kinds.length ? `<div class="hlogchips hlpchips" role="group" aria-label="Fish">${[...kinds, '*'].map(k => `<button type="button" class="hlogchip" data-pf="${esc(k)}" aria-pressed="${k === patFish}">${k === patFish ? svg(IC.check, 18) : ''}${esc(k === '*' ? 'All fish' : k)}</button>`).join('')}</div>` : '';
    let cards;
    if (n < MIN_FISH || trips < MIN_TRIPS) {
      const have = [['Water', [...new Map(es.filter(e => e.cond && e.cond.sst && typeof e.cond.sst.f === 'number').map(e => [LG.sstTxt(e.cond), e.cond.sst.f]))].sort((a, b) => a[1] - b[1]).map(x => x[0])],
        ['Tide', [...new Set(es.map(e => e.cond && e.cond.tide ? STAGE_WORD[stage(e.cond.tide, e.t)] : null).filter(Boolean))]],
        ['Moon', [...new Set(es.map(e => e.cond && e.cond.moon ? MOON.find(m => m[0] === LG.moonBucket(e.cond.moon.lit))[1].toLowerCase() : null).filter(Boolean))]]].filter(r => r[1].length);
      const and = a => a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' and ' + a[a.length - 1];
      cards = `<section class="hlogcard hlpc"><div><h3 class="hlsec">${esc(patFish === '*' ? 'All fish' : patFish)}</h3><p class="hlphead">Not enough catches for a pattern yet</p>
        <p>${n ? `You have ${n} ${esc(name)}, from ${plural(trips, 'trip')}.` : `No ${esc(name)} logged yet.`} A pattern needs at least ${MIN_FISH} fish from ${MIN_TRIPS} different trips, so one lucky day doesn’t look like a rule.</p>
        ${have.length ? `<p class="hlogsub">What you have so far:</p><dl class="hlogdl">${have.map(([a, b]) => `<dt>${a}</dt><dd>${esc(and(b))}</dd>`).join('')}</dl>` : ''}
        <p>${esc(cap(needLine(name, n, trips)))} to see one.</p></div></section>`;
    } else cards = CONDS.map(c => condCard(c, es, name)).join('') + sizeCard(es, name);
    box.innerHTML = `${chips}${cards}<p class="hlognote">Counted from your own log on this phone. Nothing is sent anywhere.</p>`;
  }
  $('#hlogPat').onclick = guard(ev => { const b = ev.target.closest('[data-pf]'); if (!b) return; patFish = b.dataset.pf; drawPat(); const again = $(`#hlogPat [data-pf="${CSS.escape(patFish)}"]`); if (again) again.focus({ preventScroll: true }); });

  // ---------- slice 5: My spots, with Spot match moved here (Kyle Dec 12) ----------
  let spotQ = '', spotGo = 0, smSeq = 0, smRows = [], spMs = [];   // spMs: the spots as listed, so a tap opens the one it shows
  // My spots owns the view. The caller owns retention, writes and confirmation.
  const hasRecent = typeof A.recentItems === 'function' && typeof A.bringBack === 'function' && typeof A.purgeRecent === 'function';
  let recentOpen = false, recentBusy = false;
  // Another window can permanently remove a recovery copy without touching
  // any active list. Refresh this view even if no marks change notification fires.
  if (hasRecent) {
    let pending = false;
    const refreshRecent = guard(() => {
      pending = false;
      if (mode !== 'page' || view !== 'spots' || recentBusy) return;
      const onButton = document.activeElement?.id === 'hlogRecentButton';
      const focused = $('#hlogRecent')?.contains(document.activeElement);
      drawSpots();
      if (focused) $('#hlRecentTitle')?.focus({ preventScroll: true });
      else if (onButton) $('#hlogRecentButton')?.focus({ preventScroll: true });
    });
    window.addEventListener('storage', e => {
      if (pending || mode !== 'page' || view !== 'spots' ||
          (e.key !== null && !e.key.startsWith('sfc.recent.'))) return;
      pending = true;
      requestAnimationFrame(refreshRecent);
    });
    window.addEventListener('pageshow', refreshRecent);
  }
  function leaveRecent() {
    if (!hasRecent) return;
    clearTimeout(spT);
    recentOpen = false;
    $('#hlogRecent')?.remove();
    $('#hlogRecentButton')?.remove();
  }
  function drawRecent(box, items) {
    const labels = { spot: 'Spot', route: 'Route', track: 'Track', catch: 'Catch' };
    const targets = items.map(({ kind, id, token }) => ({ kind, id, token }));
    const rows = items.map((item, i) => {
      const kind = item.kind === 'catch' && item.photo ? 'Catch with photo' : labels[item.kind];
      const days = item.days === 1 ? '1 day left' : esc(String(item.days)) + ' days left';
      return `<div class="hlspot" role="listitem"><span class="hlspi" aria-hidden="true">${svg(IC.pin, 22)}</span>
        <span class="hlt" id="hlRecent-${i}"><b>${esc(item.name)}</b> <small>${esc(kind)} · ${days}</small></span>
        <button type="button" class="hlogbtn" aria-describedby="hlRecent-${i}" data-bring="${i}">Bring back</button></div>`;
    }).join('');
    box.innerHTML = `<section id="hlogRecent" aria-labelledby="hlRecentTitle">
      <h3 class="hlsec" id="hlRecentTitle" tabindex="-1">Recently deleted</h3>
      <p class="hlogsub">Normally kept on this phone for 30 days. If space runs out, a new save may remove the oldest items sooner.</p>
      ${rows ? `<div role="list">${rows}</div>
        <button type="button" class="hlogbtn wide" data-purge>Delete these for good now</button>
        <p class="hlognote">This asks first too. Nothing here is on the map, in Trip Plan or in anything you share.</p>`
        : '<p class="hlognone" role="status">Nothing recently deleted.</p>'}
      <p class="hlogmsg" role="status" hidden></p></section>`;
    const section = $('#hlogRecent'), purge = section.querySelector('[data-purge]');
    if (purge) purge.style.color = purge.style.borderColor = 'var(--pg-accent)';
    // Bind to the displayed snapshot, even if another window changes the order.
    section.onclick = guard(ev => {
      const b = ev.target.closest('button');
      if (!b || recentBusy || !section.isConnected || LG.hidden || LG.failed) return;
      if (b === purge) runRecent(() => A.purgeRecent(targets));
      else {
        const { kind, id, token } = targets[Number(b.dataset.bring)];
        runRecent(() => A.bringBack(kind, id, token));
      }
    });
  }
  async function runRecent(action) {
    recentBusy = true;
    let failed = false;
    try { await action(); } catch { failed = true; }
    finally { recentBusy = false; }
    if (!failed) recentOpen = false;
    if (mode !== 'page' || view !== 'spots') return;
    const focused = $('#hlogSpots').contains(document.activeElement);
    drawSpots();
    const section = $('#hlogRecent');
    if (!section) return;
    if (failed) {
      const msg = section.querySelector('[role="status"].hlogmsg');
      msg.textContent = 'Couldn’t finish that change. Please try again.';
      msg.hidden = false;
    }
    if (focused || document.activeElement === document.body) $('#hlRecentTitle').focus();
  }
  function drawSpots() {
    const box = $('#hlogSpots');
    if (blocked(box)) {
      if (hasRecent && LG.hidden) {
        recentOpen = false;
        box.querySelector('.hlogmsg').append(' Hide my stuff also hides Recently deleted and its count.');
      }
      return;
    }
    const items = hasRecent ? A.recentItems() : [];
    if (recentOpen) { drawRecent(box, items); return; }
    const recentButton = hasRecent ? `<button type="button" id="hlogRecentButton" class="hlogbtn wide" data-sa="recent">Recently deleted (${items.length})</button>` : '';
    const ms = LG.marks || [], es = (LG.catches || []).filter(e => !e.obs), R = LG.SPOT_R || 0.35;
    const acts = `<div class="hlspacts"><button type="button" class="hlogcta" data-sa="save">${svg(IC.pin, 22)}<span>Save a spot</span></button><button type="button" class="hlogbtn" data-sa="add">${svg(IC.download, 20)}<span>Add spots</span></button></div>`;
    if (!ms.length) {
      const intro = !OTHER && LG.safariHint
        ? '<h2>No spots saved here yet</h2><p>Saved some in Safari? They’re still there. To copy them:</p><p>1. In Safari, open Settings, Back up everything.</p><p>2. Here, open Settings, Restore a backup, and choose that file.</p>'
        : `<h2>No spots saved yet</h2><p>Save a spot where you are, or add spots from Navionics, a chartplotter file or a screenshot.${OTHER ? '' : ' They stay on this phone.'}</p>`;
      box.innerHTML = `<div class="hlogcard"><div>${intro}${acts}</div></div>
        <button type="button" class="hlogbtn wide" data-sa="more">Routes, tracks and more</button>${recentButton}`;
      return;
    }
    spMs = [...ms]; const stat = ms.map((m, i) => ({ m, i, n: 0, last: '' }));
    for (const e of es) {   // each catch counts at its nearest spot within SPOT_R
      let best = null, bd = R; if (!LG.hasPos(e)) continue; for (const x of stat) { const d = LG.nm([e.lat, e.lon], [x.m.lat, x.m.lon]); if (d <= bd) { bd = d; best = x; } }
      if (best) { best.n += e.count > 0 ? e.count : 1; if (e.t > best.last) best.last = e.t; }   // Kyle, Dec 14, 7:42 AM: "My spots counts total fish" (it counted entries)
    }
    stat.sort((a, b) => b.last.localeCompare(a.last) || String(b.m.t || '').localeCompare(String(a.m.t || '')));
    const q = spotQ.trim().toLowerCase(), shown = q ? stat.filter(x => String(x.m.name || '').toLowerCase().includes(q)) : stat;
    const rows = shown.map(x => { const nm = esc(x.m.name || 'Spot'), saved = Date.parse(x.m.t);
      return `<div class="hlspot"><span class="hlspi" aria-hidden="true">${svg(IC.pin, 22)}</span><span class="hlt"><b>${nm}</b><small>${x.n ? `${x.n} fish · last ${esc(fMonth(x.last))}` : `No catches yet${isFinite(saved) ? ` · saved ${esc(fMonth(saved))}` : ''}`}</small></span>
        <button type="button" class="hlogbtn" data-go="${x.i}" aria-label="Show ${nm} on the map">Map</button></div>`; }).join('') || '<p class="hlognone">No spot has that name.</p>';
    const keep = document.activeElement && document.activeElement.id === 'hlogSpQ';
    box.innerHTML = `${acts}${ms.length > 8 ? `<label class="hlogq">${svg(IC.search, 20)}<input id="hlogSpQ" type="search" autocomplete="off" enterkeyhint="search" placeholder="Search your ${ms.length} spots" aria-label="Search your spots" value="${esc(spotQ)}"></label>` : ''}
      <h3 class="hlsec">Sorted by last catch</h3><div class="hlspots">${rows}</div>
      <button type="button" class="hlogbtn wide" data-sa="more">Routes, tracks and more</button>${recentButton}
      <section id="hlogSm" class="hlsm" aria-label="Spot match"><h3 class="hlsec">Spot match</h3><p class="hlogsub">Working out your spots…</p></section>
      <p class="hlognote">${OTHER ? '' : 'Saved only on this phone. '}Nobody else can see your spots unless you share them.</p>`;
    if (keep) { const i = $('#hlogSpQ'); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
    drawSm();
  }
  function drawSm() {
    if (recentOpen) return;
    const my = ++smSeq;
    Promise.resolve(LG.spotMatch ? LG.spotMatch(null) : null).then(guard(r => {
      const box = $('#hlogSm'); if (my !== smSeq || !box || view !== 'spots') return;
      smRows = (r && r.rows) || [];
      if (!smRows.length) { box.innerHTML = `<h3 class="hlsec">Spot match</h3><p class="hlogsub">Log two or more times at a spot (catches, and the stops with no bite) and this ranks your spots against the current, tide and water. Current direction matters most: lots of spots only bite on one.</p>`; return; }
      const mark = ok => ok === true ? '<b class="hlok">Matches:</b> ' : ok === false ? '<b class="hlno">Differs:</b> ' : '';
      box.innerHTML = `<h3 class="hlsec">Spot match</h3><p class="hlogsub">Your spots against ${r.from}, tide and water, from your own log.</p>
        ${smRows.map((x, i) => `<div class="hlsmrow sm-${esc(x.verdict)}"><p class="hlsmv"><b>${esc(x.word)}</b> · ${esc(x.n)} <small>${plural(x.fish, 'fish', 'fish')}${x.none ? ` · ${x.none} no-bite` : ''}</small></p>
          <ul>${x.why.map(w => `<li>${mark(w.ok)}${esc(noEmoji(w.txt))}</li>`).join('') || '<li>No current, tide or water reading here right now.</li>'}</ul>
          <div class="hlogacts"><button type="button" class="hlogbtn" data-smshow="${i}">Show on chart</button><button type="button" class="hlogbtn" data-smnone="${i}">No bite here now</button></div></div>`).join('')}`;
    }), guard(() => { const box = $('#hlogSm'); if (box && my === smSeq) box.innerHTML = '<h3 class="hlsec">Spot match</h3><p class="hlogsub">Spot match couldn’t be worked out right now.</p>'; }));
  }
  let spT = 0; K.undo.push(() => clearTimeout(spT));
  $('#hlogSpots').addEventListener('input', guard(ev => { if (ev.target.id !== 'hlogSpQ') return; spotQ = ev.target.value; clearTimeout(spT); spT = setTimeout(guard(() => drawSpots()), 150); }));
  $('#hlogSpots').onclick = guard(ev => {
    const b = ev.target.closest('[data-sa], [data-go], [data-smshow], [data-smnone]'); if (!b) return; const d = b.dataset;
    if (d.sa === 'recent' && hasRecent) {
      if (LG.hidden || LG.failed) { drawSpots(); return; }
      clearTimeout(spT);
      smSeq++;
      recentOpen = true;
      drawSpots();
      el.scrollTop = 0;
      $('#hlRecentTitle')?.focus({ preventScroll: true });
      return;
    }
    if (d.sa === 'save') { H.go('map'); setTimeout(guard(() => LG.saveSpot()), 60); }
    else if (d.sa === 'add') LG.addSpots();
    else if (d.sa === 'more') { want = 'spots'; tab('marks'); }   // the old panel: routes, tracks, hide, rename and delete
    else if (d.go != null) {
      const m = spMs[+d.go];
      if (!m || LG.hidden || !LG.marks.includes(m)) return;
      const seq = ++spotGo, card = LG.reserveCard(m);
      LG.chartAt(m.lat, m.lon);
      // Closing the sheet can switch to the map immediately or start a history step.
      if (H.cur === 'log') { if (card) H.toMap(() => { if (seq === spotGo) card(); }); else H.go('map'); }
      else if (card && H.cur === 'map') card();
    }
    else if (d.smshow != null) { const r = smRows[+d.smshow]; if (r) { ++spotGo; LG.chartAt(r.lat, r.lon); if (H.cur === 'log') H.go('map'); } }
    else if (d.smnone != null) { const r = smRows[+d.smnone]; if (r) LG.noBite(r.lat, r.lon); }
  });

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
  $('#hlogClear').onclick = guard(() => { q = ''; $('#hlogQ').value = ''; for (const k of ['fish', 'spot', 'water', 'tide', 'moon', 'position']) F[k].clear(); F.when = null; redraw(); });
  $('#hlogMore').onclick = guard(() => { limit += 40; draw(); });
  $('#hlogNew').onclick = guard(() => LG.logHere());
  $('#hlogBackup').onclick = guard(() => { if (SW.logIO) { openSub('io'); return; } H.go('settings'); setTimeout(() => { const b = $('#setBackup'); if (b) b.scrollIntoView({ block: 'center' }); }, 60); });   // Back up everything and Restore a backup live in Settings until the Bring in, save out screen (slice 3)
  $('#hlogEmpty').onclick = guard(e => { const b = e.target.closest('[data-act]'); if (!b) return; if (b.dataset.act === 'new') LG.logHere(); else LG.restore(); });
  list.onclick = guard(e => {
    if (e.target.closest('[data-no-position]')) {
      if (F.position.size) F.position.clear(); else F.position.add('No position');
      redraw();
      ($('#hlogActive [data-rk="position"]') || $('#hlogFilt')).focus();
      return;
    }
    const act = e.target.closest('[data-act]');
    if (act) { const id = act.dataset.id; if (act.dataset.act === 'edit') LG.edit(id); else { LG.chart(id); if (H.cur === 'log') H.go('map'); } return; }
    const r = e.target.closest('.hlrow'); if (!r) return; if (SW.logDetail) openSub('detail', r.dataset.id); else toggleRow(r.dataset.id);
  });
  function toggleRow(id, force) {
    const r = list.querySelector(`.hlrow[data-id="${CSS.escape(id)}"]`); if (!r) return;
    const on = force != null ? force : !opened.has(id); if (on) opened.add(id); else opened.delete(id);
    const d = document.getElementById('hld-' + id), e = (LG.catches || []).find(x => x.id === id);
    r.setAttribute('aria-expanded', String(on)); d.hidden = !on; d.innerHTML = on && e ? detHtml(e) : '';
  }
  el.querySelector('.hlogtabs').onclick = guard(e => {
    const b = e.target.closest('[data-lt]'); if (!b) return; const lt = b.dataset.lt;
    if (lt === 'catches') { if (view !== 'list') { listY = 0; setView('list'); } el.scrollTo({ top: 0 }); return; }
    if (lt === 'patterns' && SW.logPatterns) { setView('pat'); return; }
    if (lt === 'spots' && SW.logSpots) { setView('spots'); return; }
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
      leaveRecent();
      el.hidden = true; K.setUnder(false); K.showBar(false); mode = 'panel'; setSheet('full');
      if (w === 'patterns') setTimeout(() => { const p = $('#logPatterns'); if (p && p.offsetParent) p.scrollIntoView({ block: 'start' }); }, 80);
      return true;
    }
    const was = !el.hidden; lastPanel = null;
    if (sheetEl.dataset.state !== 'closed') setSheet('closed');
    el.hidden = false; mode = 'page'; K.setUnder(true); K.showBar(true);
    if (!was) { listY = 0; setView('list'); if (SW.logFill && LG.fill) Promise.resolve(LG.fill()).catch(() => {}); }   // a fresh visit lands on Catches; old catches get their moon, light and tide filled in (once a visit)
    else redraw2();
    // a catch tapped on the map, each tap (the same catch again too: app.js counts the taps, LG.openAsk)
    const tapped = !!LG.openEntry && (LG.openAsk != null ? LG.openAsk !== seenAsk : LG.openEntry !== seenOpen);
    if (tapped) { seenAsk = LG.openAsk; seenOpen = LG.openEntry; }
    if (tapped && SW.logDetail) {   // its details
      if (!built) build(); openSub('detail', seenOpen);
    } else if (tapped) {   // its row, open
      const id = seenOpen;
      if (!list.querySelector(`.hlrow[data-id="${CSS.escape(id)}"]`)) { $('#hlogClear').click(); limit = 1e6; draw(); }
      toggleRow(id, true); const r = list.querySelector(`.hlrow[data-id="${CSS.escape(id)}"]`); if (r) r.scrollIntoView({ block: 'start' });
    } else if (!was) { el.scrollTop = 0; if (from && from !== 'log') $('#hlogTitle').focus({ preventScroll: true }); }
    return true;
  }
  function hide() { leaveRecent(); if (!el.hidden) { el.hidden = true; K.setUnder(false); } mode = null; smSeq++; }
  if (window.sfcT) window.sfcT.logpage = { SLACK_MIN, MIN_FISH, MIN_TRIPS, CLEAR, SW, get view() { return view; }, stage, get drawMs() { return Math.round(drawMs * 10) / 10; }, get mode() { return mode; } };
  // the Settings page's link to Backup (pages.js, Dec 14): Bring in, save out, as Backup opens it (a step the back gesture undoes); only with that screen on
  const openIO = SW.logIO ? guard(() => { if (mode === 'page') openSub('io'); }) : undefined;
  return { show: guard(show), hide: guard(hide), step: guard(step), covers: () => !el.hidden, mode: () => mode, el, io: openIO };
};
