/* Rockfish depth limit overlay (plans/rockfish-layer.md): the 50-fathom line south of Point Conception, drawn only while a
   verified California rule uses it, with short ticks toward the side where boat-based take is prohibited.
   window.sfcRockfish: pure helpers (pacificDay, status, ticks) and start(kit), which app.js calls once with
   { L, map, inMexico, off }; the controller it returns owns the pane, the line, the chip and the data file. app.js keeps the
   switch (S.rf) and calls ctl.set(S.rf) from apply(). Rules are Pacific calendar days (America/Los_Angeles), never UTC, and a
   day with no rule in data/rockfish.json is "not verified": nothing is carried over from an earlier year. So is every day of a
   file that fails problem() (an unknown mode, a bad side or date, a missing line). sw.js loads this file for problem() and never
   lets an older or broken copy, from the network or not, replace the highest good `revision` it has kept; when it serves that kept
   copy the chip says "saved copy, verified <date>". */
(function () {
  'use strict';
  const TZ = 'America/Los_Angeles';
  const CDFW = 'https://wildlife.ca.gov/Fishing/Ocean/Regulations/Groundfish-Summary';
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const dayFmt = new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' });

  function pacificDay(t) {   // 'YYYY-MM-DD', the calendar day in California at instant t (ms)
    const p = {}; for (const x of dayFmt.formatToParts(new Date(t))) p[x.type] = x.value;
    return `${p.year}-${p.month}-${p.day}`;
  }
  const md = d => `${MON[+d.slice(5, 7) - 1]} ${+d.slice(8, 10)}`;
  const long = d => `${md(d)}, ${d.slice(0, 4)}`;
  const span = (a, b) => a.slice(0, 4) === b.slice(0, 4) ? `${md(a)} – ${long(b)}` : `${long(a)} – ${long(b)}`;
  const dayNo = d => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10)) / 864e5;

  // What is wrong with a rules file ('' when nothing): every rule's mode, side, line, group and dates, the lines, the coverage
  // and the revision. Anything this doesn't know (a new mode, a typo) is "not verified", never read as "no depth limit".
  const isDay = d => { const t = typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) ? Date.parse(d + 'T00:00:00Z') : NaN; return isFinite(t) && new Date(t).toISOString().slice(0, 10) === d; };
  const num = x => typeof x === 'number' && isFinite(x);
  const obj = x => !!x && typeof x === 'object' && !Array.isArray(x);
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  function problem(d) {
    if (!obj(d)) return 'not a rules file';
    if (!Number.isInteger(d.revision) || d.revision < 1) return 'revision';
    const c = d.coverage, G = d.groups;
    if (!obj(c) || ![c.north, c.south, c.west, c.east].every(num) || !(c.south < c.north && c.west < c.east)) return 'coverage';
    if (!obj(G) || !Object.keys(G).length || !Object.values(G).every(v => typeof v === 'string' && v)) return 'groups';
    if (!Array.isArray(d.lines) || !Array.isArray(d.rules) || !d.rules.length) return 'lines or rules';
    const ids = new Set(), pt = q => Array.isArray(q) && q.length === 2 && num(q[0]) && num(q[1]) && Math.abs(q[0]) <= 90 && Math.abs(q[1]) <= 180;
    for (const ln of d.lines) {
      if (!obj(ln) || typeof ln.id !== 'string' || ids.has(ln.id) || !Array.isArray(ln.pieces) || !ln.pieces.length || !obj(ln.source) || !isDay(ln.source.verifiedOn)) return 'line';
      for (const pc of ln.pieces) if (!obj(pc) || typeof pc.closed !== 'boolean' || (pc.shoreward !== 'left' && pc.shoreward !== 'right') || !Array.isArray(pc.pts) || pc.pts.length < 2 || !pc.pts.every(pt)) return 'line piece';
      ids.add(ln.id);
    }
    for (const r of d.rules) {
      if (!obj(r) || typeof r.speciesGroup !== 'string' || !has(G, r.speciesGroup)) return 'rule group';
      if (!isDay(r.effectiveFrom) || !isDay(r.effectiveTo) || r.effectiveFrom > r.effectiveTo || !isDay(r.verifiedOn)) return 'rule dates';
      if (r.mode === 'line') { if (!ids.has(r.lineId) || (r.prohibitedSide !== 'seaward' && r.prohibitedSide !== 'shoreward')) return 'line rule'; }
      else if (r.mode === 'closed' || r.mode === 'allDepths') { if (r.lineId != null || r.prohibitedSide != null) return 'rule without a line'; }
      else return 'rule mode';
    }
    for (const g of Object.keys(G)) {
      const rs = d.rules.filter(r => r.speciesGroup === g).sort((a, b) => a.effectiveFrom < b.effectiveFrom ? -1 : 1);
      for (let i = 1; i < rs.length; i++) if (rs[i].effectiveFrom <= rs[i - 1].effectiveTo) return 'rules overlap';
    }
    return '';
  }

  function covered(data, ll, inMexico) {
    const c = data.coverage;
    if (!c || !ll) return true;
    if (ll.lat > c.north || ll.lat < c.south || ll.lng < c.west || ll.lng > c.east) return false;
    try { return !(inMexico && inMexico(ll)); } catch (e) { return true; }
  }

  // The state for instant t (and, given where = {lat, lng}, whether that point is in the coverage). o.saved: the copy came from
  // this phone's caches, not the network, and the chip says so ("saved copy, verified <date>").
  // { state: 'line' | 'noLine' | 'unverified' | 'outside', dateState, sides: ['seaward'|'shoreward'], day, text, short }
  function status(data, t, where, inMexico, o) {
    const day = pacificDay(t), saved = !!(o && o.saved), bad = problem(data);
    const unverified = text => ({ state: 'unverified', sides: [], short: `Rockfish rules not verified · no line${saved ? ' · saved copy' : ''}`, text });
    let s;
    const groups = bad ? [] : Object.keys(data.groups);
    const on = bad ? [] : data.rules.filter(r => r.effectiveFrom <= day && day <= r.effectiveTo);
    const per = groups.map(g => on.filter(r => r.speciesGroup === g));
    if (bad) s = unverified('The rockfish depth rules in the app are not verified (the rules file didn’t pass its checks), so no line is shown. Check CDFW before fishing.');
    else if (per.some(x => x.length !== 1)) s = unverified(`Rockfish depth rules for ${long(day)} are not verified in the app yet, so no line is shown. Check CDFW before fishing.`);
    else {
      const parts = [];
      for (const [r] of per) {
        const k = [r.mode, r.prohibitedSide, r.effectiveFrom, r.effectiveTo].join('|');
        let p = parts.find(x => x.k === k); if (!p) parts.push(p = { k, r, g: [] }); p.g.push(r.speciesGroup);
      }
      parts.sort((a, b) => (b.r.mode === 'line') - (a.r.mode === 'line'));
      const who = p => p.g.length === groups.length && data.allGroups ? data.allGroups : p.g.map(g => data.groups[g]).join(' and ');
      const nick = g => (obj(data.groupsShort) && typeof data.groupsShort[g] === 'string' && data.groupsShort[g]) || data.groups[g];
      const what = p => p.r.mode === 'line' ? `boat take prohibited ${p.r.prohibitedSide}` : p.r.mode === 'closed' ? 'boat take closed' : 'no depth limit';
      const said = parts.map(p => {   // every mode by name: anything else (problem() lets none through) is not verified
        const when = span(p.r.effectiveFrom, p.r.effectiveTo);
        if (p.r.mode === 'line') return `Boat-based take of ${who(p)} prohibited ${p.r.prohibitedSide} of this line, ${when}.`;
        if (p.r.mode === 'closed') return `Boat-based take of ${who(p)} closed in all waters, ${when}.`;
        if (p.r.mode === 'allDepths') return `No depth limit for boat-based take of ${who(p)}, ${when}.`;
        return null;
      });
      if (said.includes(null)) s = unverified(`Rockfish depth rules for ${long(day)} are not verified in the app yet, so no line is shown. Check CDFW before fishing.`);
      else {
        const sides = [...new Set(parts.filter(p => p.r.mode === 'line').map(p => p.r.prohibitedSide))];
        const dates = per.map(x => x[0].verifiedOn);
        if (sides.length) for (const ln of data.lines) dates.push(ln.source.verifiedOn);
        const verified = dates.sort()[0], ago = dayNo(day) - dayNo(verified), old = ago > 7 ? ` (${ago} days ago)` : '';
        // the collapsed chip names every group's rule at once (Oct-Dec: the shelf line and the nearshore closure)
        const short = parts.length === 1 ? (sides.length ? `Rockfish 50 fm line · ${what(parts[0])}` : `Rockfish: ${what(parts[0])} · no line`)
          : `${sides.length ? 'Rockfish 50 fm line' : 'Rockfish, no line'} · ${parts.map(p => `${p.g.map(nick).join(' and ')}: ${what(p)}`).join(' · ')}`;
        s = { state: sides.length ? 'line' : 'noLine', sides, verified, short: short + (saved ? ` · saved copy, verified ${long(verified)}` : ''),
          text: `${said.join(' ')}${sides.length ? '' : ' No depth line applies.'} ${data.exempt || 'Shore anglers and spear divers are exempt.'} Exclusion areas and reserves still apply. ${saved ? 'Saved copy, verified' : 'Verified'} ${long(verified)}${old}. Check CDFW before fishing.` };
      }
    }
    s.day = day; s.dateState = s.state;
    if (where && !bad && !covered(data, where, inMexico)) {
      s.state = 'outside'; s.short = 'Rockfish line: Southern California only';
      s.text = `The rockfish depth line covers ${data.coverage.name || 'Southern California U.S. waters'} only. Check CDFW before fishing.`;
    }
    return s;
  }

  // Short ticks along every segment, toward the prohibited side, at one zoom: proj(latlng) -> {x, y} pixels (y down) and
  // unproj back. Each: { piece, seg, side, base: [lat, lng], tip: [lat, lng] }. A piece's `shoreward` names the side of its
  // listed order ('left' or 'right') that is shoreward: a ring's inside, the mainland's land side.
  function inRing(P, x, y) {
    let c = false;
    for (let i = 0, j = P.length - 1; i < P.length; j = i++)
      if ((P[i].y > y) !== (P[j].y > y) && x < (P[j].x - P[i].x) * (y - P[i].y) / (P[j].y - P[i].y) + P[i].x) c = !c;
    return c;
  }

  function ticks(data, sides, proj, unproj, o) {
    o = o || {};
    const gap = o.gap || 90, len = o.len || 8, min = o.min || 14, out = [];
    const ll = p => { const q = unproj(p); return [q.lat, q.lng]; };
    for (const ln of (data && data.lines) || []) for (const pc of ln.pieces) {
      const P = pc.pts.map(q => proj(q)), segs = [];
      for (let i = 0; i + 1 < P.length; i++) {
        const a = P[i], b = P[i + 1], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy);
        if (d < min) { if (d > 0) segs.push({ i, a, dx, dy, d }); continue; }
        segs.push({ i, a, dx, dy, d, n: Math.max(1, Math.floor(d / gap)) });
      }
      // zoomed far out a ring has no segment worth a tick: its longest few get one each, shorter, so it still reads as the line
      const few = segs.filter(g => !g.n).sort((p, q) => q.d - p.d).slice(0, Math.max(0, 3 - segs.filter(g => g.n).reduce((t, g) => t + g.n, 0)));
      for (const g of few) { g.n = 1; g.len = Math.min(len, g.d * .6); }
      for (const g of segs) {
        if (!g.n) continue;
        const l = g.len || len;
        for (const side of sides) {
          const left = (side === 'shoreward') === (pc.shoreward === 'left');   // left of travel on screen is (dy, -dx)
          const nx = (left ? g.dy : -g.dy) / g.d * l, ny = (left ? -g.dx : g.dx) / g.d * l;
          for (let k = 0; k < g.n; k++) {
            const f = (k + .5) / g.n, x = g.a.x + g.dx * f, y = g.a.y + g.dy * f;
            let m = 1;   // a ring smaller than its tick (zoomed far out): shorten it until the tip is on the prohibited side
            while (pc.closed && m > .05 && inRing(P, x + nx * m, y + ny * m) !== (side === 'shoreward')) m /= 2;
            out.push({ piece: pc.id, seg: g.i, side, base: ll({ x, y }), tip: ll({ x: x + nx * m, y: y + ny * m }) });
          }
        }
      }
    }
    return out;
  }

  function start(k) {
    const L = k.L, map = k.map;
    map.createPane('rockfish');
    const pane = map.getPane('rockfish'); pane.style.zIndex = 422; pane.style.pointerEvents = 'none';   // above the reserves ('lines', 420), under pipes, tags and names
    const svg = L.svg({ pane: 'rockfish', padding: .3 }), layer = L.layerGroup();
    let data = null, savedCopy = false, loading = null, failed = false, on = false, fixed = null, open = false, dayWas = null, last = null, nLines = 0, nTicks = 0;

    const chip = L.DomUtil.create('div', 'rfchip leaflet-control');
    chip.id = 'rfChip'; chip.hidden = true; chip.setAttribute('role', 'status');
    chip.innerHTML = '<div class="rfrow"><button type="button" id="rfMore" class="rfmore" aria-expanded="false" aria-controls="rfText"><i class="rfkey" aria-hidden="true"></i><span id="rfShort"></span></button>'
      + '<button type="button" id="rfOff" class="rfoff" aria-label="Turn off the rockfish depth line" title="Turn off the rockfish depth line">✕</button></div><div id="rfText" class="rftext" hidden></div>';
    L.DomEvent.disableClickPropagation(chip); L.DomEvent.disableScrollPropagation(chip);
    const Chip = L.Control.extend({ options: { position: 'bottomleft' }, onAdd: () => chip });
    new Chip().addTo(map);
    const $ = s => chip.querySelector(s), more = $('#rfMore'), txt = $('#rfText');
    more.onclick = () => { open = !open; txt.hidden = !open; more.setAttribute('aria-expanded', String(open)); place(); };
    $('#rfOff').onclick = () => { open = false; txt.hidden = true; more.setAttribute('aria-expanded', 'false'); k.off(); const lc = document.getElementById('btnLayers'); if (lc) lc.focus(); };

    // the map's credits (bottom right) grow to four lines on some views: the chip lifts clear of them instead of hiding under them
    function place() {
      chip.style.marginBottom = '';
      const a = map.getContainer().querySelector('.leaflet-control-attribution');
      if (!a || chip.hidden) return;
      const r = a.getBoundingClientRect(), c = chip.getBoundingClientRect();
      if (r.width && c.right > r.left && c.bottom > r.top) chip.style.marginBottom = `${Math.ceil(c.bottom - r.top) + 6}px`;
    }
    if (window.ResizeObserver) { const a = map.getContainer().querySelector('.leaflet-control-attribution'); if (a) new ResizeObserver(() => place()).observe(a); }
    addEventListener('resize', () => place());
    function show(s) {
      chip.dataset.state = s.state;
      $('#rfShort').textContent = s.short;
      txt.textContent = s.text ? s.text + ' ' : '';
      if (s.text) { const a = document.createElement('a'); a.href = CDFW; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.textContent = 'CDFW’s groundfish rules'; txt.appendChild(a); }
      place();
    }
    const now = () => fixed != null ? fixed : Date.now();
    const line = (o, extra) => Object.assign({ renderer: svg, interactive: false, fill: false, lineCap: 'round', lineJoin: 'round' }, o, extra);

    function lineInView() {   // does any segment's box touch the view?
      const v = map.getBounds();
      for (const ln of data.lines) for (const pc of ln.pieces) for (let i = 0; i + 1 < pc.pts.length; i++) {
        const a = pc.pts[i], b = pc.pts[i + 1];
        if (v.intersects([[Math.min(a[0], b[0]), Math.min(a[1], b[1])], [Math.max(a[0], b[0]), Math.max(a[1], b[1])]])) return true;
      }
      return false;
    }
    function draw() {
      layer.clearLayers(); nLines = nTicks = 0; last = null;
      chip.hidden = !on;
      if (!on) return;
      if (!data) {
        show(failed ? { state: 'failed', short: 'Rockfish line didn’t load', text: 'The rockfish depth line didn’t load, so none is showing. Turn the switch off and on to try again. Check CDFW before fishing.' }
          : { state: 'loading', short: 'Loading the rockfish line…', text: '' });
        return;
      }
      if (dayWas != null && !loading && pacificDay(now()) !== dayWas) load();   // a running session picks up in-season edits at the next Pacific day
      const c = map.getCenter(), s = status(data, now(), !problem(data) && lineInView() ? null : { lat: c.lat, lng: c.lng }, k.inMexico, { saved: savedCopy });   // the rule shows wherever a piece of the line is on screen
      last = s; dayWas = s.day;
      if (s.sides.length) {
        const ids = new Set(data.rules.filter(r => r.mode === 'line' && r.effectiveFrom <= s.day && s.day <= r.effectiveTo).map(r => r.lineId));
        const lines = { lines: data.lines.filter(ln => ids.has(ln.id)) };
        for (const ln of lines.lines) for (const pc of ln.pieces) {   // never a polygon: a ring is drawn as its listed points, the mainland stays open
          layer.addLayer(L.polyline(pc.pts, line({ color: '#111', weight: 6, opacity: .85 })));
          layer.addLayer(L.polyline(pc.pts, line({ color: '#ffd60a', weight: 2.6, opacity: 1, dashArray: '10 7', lineCap: 'butt' })));
          nLines++;
        }
        const z = map.getZoom(), view = map.getBounds().pad(.3);
        const T = ticks(lines, s.sides, q => map.project(q, z), p => map.unproject(p, z)).filter(t => view.contains(t.base));
        if (T.length) {
          const segs = T.map(t => [t.base, t.tip]);
          layer.addLayer(L.polyline(segs, line({ color: '#111', weight: 5, opacity: .85 })));
          layer.addLayer(L.polyline(segs, line({ color: '#ffd60a', weight: 2, opacity: 1 })));
        }
        nTicks = T.length;
      }
      show(s);
    }
    function load() {
      // a copy the service worker answered from this phone's caches (offline, or a server error) is marked as such; a file that
      // arrives but doesn't read (bad JSON, an unknown mode) is kept as is and status() calls it not verified
      loading = fetch(k.url || 'data/rockfish.json', { cache: 'no-cache' }).then(r => {
        if (!r.ok) throw new Error(r.status);
        const sv = r.headers.get('X-SFC-Saved') === '1';
        return r.json().catch(() => ({})).then(d => {
          d = obj(d) ? d : {};
          if (data && !problem(data) && !problem(d) && d.revision < data.revision) return;   // a late answer never steps back to older rules
          data = d; savedCopy = sv;
        });
      })
        .catch(() => { if (!data) failed = true; })   // a refetch that fails keeps the rules already loaded
        .then(() => { loading = null; draw(); });
    }
    map.on('moveend', () => { if (on) draw(); });
    setInterval(() => { if (on && data && pacificDay(now()) !== dayWas) draw(); }, 6e4);   // the rules change at midnight in California
    document.addEventListener('visibilitychange', () => { if (!document.hidden && on && data && pacificDay(now()) !== dayWas) draw(); });

    const ctl = {
      set(v) {
        v = !!v; if (v === on) return; on = v;
        if (on) { layer.addTo(map); if (!data && !loading) { failed = false; load(); } }
        else map.removeLayer(layer);
        draw();
      },
      redraw: draw,
      at(t) { fixed = t == null ? null : +t; draw(); },   // tests: evaluate at instant t instead of now
      drawn: () => ({ on, state: last ? last.state : (on ? (failed ? 'failed' : 'loading') : 'off'), side: last ? last.sides.slice() : [], day: last ? last.day : null,
        lines: nLines, ticks: nTicks, text: last ? last.text : '' }),
    };
    window.sfcRockfish.ctl = ctl;
    return ctl;
  }

  (typeof window !== 'undefined' ? window : self).sfcRockfish = { pacificDay, problem, status, ticks, start };   // self: sw.js loads it for problem()
})();
