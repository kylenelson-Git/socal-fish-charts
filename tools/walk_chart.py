"""Synthetic, seeded chart walk for the synchronous saved-data harness."""
from datetime import datetime, timezone
from time import monotonic, sleep
from xml.sax.saxutils import escape

_TAGS = ['sand', 'mud', 'rock', 'shells']


# Actions go through the chart, forms, lists and toast. Never write the stores.
_ACT = """([action, item]) => {
    const $ = s => document.querySelector(s);
    const click = s => $(s).click();
    const set = (el, value) => {
        el.value = value;
        for (const type of ['input','change']) el.dispatchEvent(new Event(type, {bubbles:true}));
    };
    const point = ([lat, lng]) => L.latLng(lat, lng);
    const row = (kind, name) => [...$('#'+kind+'List').children].find(
        li => li.querySelector('.t')?.firstChild?.textContent === name);
    if (action === 'undo') {
        const b = $('#toast:not([hidden]) .undo');
        if (b && $('#toast').textContent.includes(item)) b.click();
        return;
    }
    if (action === 'mark' || action === 'route') {
        click('#sheetClose');
        if (action === 'mark') {
            const [name, lat, lon, icon, tags] = item;
            sfcT.map.fire('contextmenu', {latlng:point([lat,lon])});
            set($('#sfName'), name);
            click('#sfType [data-t="'+icon+'"]');
            for (const tag of tags) click('#sfBot [data-b="'+tag+'"]');
            click('#sfSave');
        } else {
            const [name, points] = item;
            click('#btnRuler');
            for (const p of points) sfcT.map.fire('click', {latlng:point(p)});
            click('#rbSave');
            set($('#rbName'), name);
            click('#rbSave');
        }
        return;
    }
    click('.tabs [data-tab="marks"]');
    if (action === 'hide') return click('#hideBtn');
    if (action === 'edit') {
        const [old, name, icon, tags] = item;
        const li = row('mark', old);
        li.querySelector('[data-ed]').click();
        set(li.querySelector('input'), name);
        set(li.querySelector('select'), icon);
        for (const b of li.querySelectorAll('[data-bt]'))
            if (b.classList.contains('on') !== tags.includes(b.dataset.bt)) b.click();
        li.querySelector('[data-ok]').click();
        return;
    }
    const [kind, name] = item;
    const attr = action === 'trackToggle' ? 'tshow' : {mark:'del',route:'rdel',track:'tdel'}[kind];
    row(kind, name).querySelector('[data-'+attr+']').click();
}"""

# Keep point order and multiplicity. Ignore app-generated IDs and wall-clock save times.
_READ = """async ({durable, toggled}) => {
    const read = k => JSON.parse(localStorage.getItem('sfc.'+k) || 'null') || [];
    const marks = a => a.map(x=>[x.name,x.lat,x.lon,x.type,x.bot || [],x.note || '']);
    const tracks = a => a.slice().sort((x,y)=>x.start-y.start).map(x=>[x.name,x.start,x.dur,x.pts]);
    const rows = (kind, attr) => {
        const list = document.querySelector('#'+kind+'List');
        if (list.querySelector('.hiddenrow')) return 'hidden';
        return [...list.querySelectorAll('[data-'+attr+']')].map(b=>
            b.closest('li').querySelector('.t').firstChild.textContent);
    };
    const tab = {marks:marks(sfcT.marks), tracks:tracks(sfcT.tracksNow),
        rows:[rows('mark','ed'),rows('route','rdel'),rows('track','tdel')],
        hide:sfcT.S.hide, button:document.querySelector('#hideBtn').textContent};
    if (toggled) {
        const btn = [...document.querySelectorAll('#trackList [data-tshow]')].find(b=>
            b.closest('li').querySelector('.t').firstChild.textContent === toggled);
        tab.trackButton = btn?.textContent ?? null;
    }
    if (!durable) return tab;
    const db = (await sfcT.trk.db.all()).tracks;
    const all = db.concat(read('tracks'));
    const off = read('tracksOff').map(id=>all.find(t=>t.id===id)?.name || '?').sort();
    return {tab, saved:{marks:marks(read('marks')),routes:read('routes').map(r=>[r.name,r.pts]),
        tracks:tracks(all),off,hide:!!read('state').hide}};
}"""


def _gpx(mark, route, track):
    name, lat, lon, icon, _, note = mark
    waypoint = (f'<wpt lat="{lat}" lon="{lon}"><name>{escape(name)}</name>'
                f'<desc>{escape(note)}</desc><sym>{icon}</sym></wpt>')
    line = ''.join(f'<rtept lat="{a}" lon="{b}"/>' for a, b in route[1])
    log = []
    for a, b, seconds, _ in track[3]:
        t = datetime.fromtimestamp(track[1] / 1000 + seconds, timezone.utc).isoformat()
        log.append(f'<trkpt lat="{a}" lon="{b}"><time>{t}</time></trkpt>')
    return (f'<gpx version="1.1" creator="Chart walk">{waypoint}'
            f'<rte><name>{route[0]}</name>{line}</rte>'
            f'<trk><name>{track[0]}</name><trkseg>{"".join(log)}</trkseg></trk></gpx>')


def _import(page, xml):
    with page.expect_file_chooser() as picker:
        page.evaluate("""() => {
            document.querySelector('.tabs [data-tab="marks"]').click();
            document.querySelector('#otherImport').click();
        }""")
    picker.value.set_files(dict(name='sample.gpx', mimeType='application/gpx+xml', buffer=xml.encode()))


class _Chart:
    def __init__(self, w):
        self.w, self.rng = w, w.rng
        self.pages = w.pages[:2]
        self.items = {'mark': [], 'route': [], 'track': []}
        self.hidden = [False, False]
        self.off = []
        self.serial = 0
        for p in self.pages:
            p.wait_for_function("() => window.sfcT?.trk?.ready()")
            p.evaluate("() => document.querySelector('#mapTile').click()")

    def check(self, actor, label, toggled=None):
        m, r, t = (self.items[k] for k in ('mark', 'route', 'track'))
        names = [[x[0] for x in records] for records in (m, r, t[::-1])]
        tabs = [dict(marks=m, tracks=t, rows=['hidden'] * 3 if hidden else names,
                     hide=hidden, button='Show my stuff' if hidden else 'Hide my stuff')
                for hidden in self.hidden]
        if toggled:
            tabs[actor]['trackButton'] = 'Show' if toggled in self.off else 'Hide'
        expected = dict(tabs=tabs, saved=dict(marks=m, routes=r, tracks=t, off=self.off, hide=any(self.hidden)))
        reads = [dict(durable=i == 0, toggled=toggled if i == actor else None) for i in range(2)]
        # Wait for storage events and the IndexedDB transaction, without forcing a reload.
        deadline = monotonic() + 3
        while True:
            a = self.pages[0].evaluate(_READ, reads[0])
            actual = dict(tabs=[a['tab'], self.pages[1].evaluate(_READ, reads[1])], saved=a['saved'])
            if expected == actual or monotonic() >= deadline:
                break
            sleep(.015)
        self.w.step(f'chart {actor + 1} {label}', expected, actual)

    def points(self, count):
        # Distinct even if the random longitudes repeat. Every point fits the synthetic grid.
        self.serial += 1
        lat = 32.2 + self.serial % 14000 / 10000
        lon = -118.8 + self.rng.randrange(1200) / 1000
        return [[round(lat + i * .008, 6), round(lon + i * .012, 6)] for i in range(count)]

    def add(self, actor, kind):
        p = self.pages[actor]
        pts = self.points(self.rng.randint(2, 5))
        n = self.serial
        icon = self.rng.choice(['fish', 'reef', 'wreck', 'kelp', 'bait'])
        mark = [f'Blue & Silver {n}', *pts[0], icon, [], '']
        route = [f'Loop {n}', pts]
        if kind == 'import':
            mark[5] = f'Example {n}'
            path = self.points(self.rng.randint(2, 5))
            track = [f'Trail {n}', 1704067200000 + n * 3600000, (len(path) - 1) * 90,
                     [[*pair, i * 90, None] for i, pair in enumerate(path)]]
            _import(p, _gpx(mark, route, track))
            self.items['mark'].append(mark)
            self.items['route'].append(route)
            self.items['track'].append(track)
            self.check(actor, f'import GPX spot, route, track {n}')
        else:
            mark[4] = [self.rng.choice(['sand', 'rock', 'shells'])]
            item = mark if kind == 'mark' else route
            p.evaluate(_ACT, [kind, item])
            self.items[kind].append(item)
            self.check(actor, f'save {kind} {item[0]}')

    def edit(self, actor):
        mark = self.rng.choice(self.items['mark'])
        old = mark[0]
        self.serial += 1
        name = f"Pearl's Edge {self.serial}"
        icon = self.rng.choice([k for k in ('pin', 'fish', 'reef', 'kelp') if k != mark[3]])
        tags = [] if mark[4] else sorted(self.rng.sample(_TAGS, 2), key=_TAGS.index)
        self.pages[actor].evaluate(_ACT, ['edit', [old, name, icon, tags]])
        mark[0], mark[3], mark[4] = name, icon, tags
        self.check(actor, f'edit {old} to {name} {icon} {tags}')

    def delete(self, actor, kind, undo):
        rows = self.items[kind]
        idx = self.rng.randrange(len(rows))
        item = rows.pop(idx)
        self.pages[actor].evaluate(_ACT, ['delete', [kind, item[0]]])
        self.check(actor, f'delete {kind} {item[0]}')
        if undo:
            self.pages[actor].evaluate(_ACT, ['undo', item[0]])
            rows.insert(idx, item)
            self.check(actor, f'undo {kind} {item[0]}')

    def hide(self, actor):
        self.pages[actor].evaluate(_ACT, ['hide', None])
        self.hidden[actor] = not self.hidden[actor]
        self.check(actor, 'hide my stuff' if self.hidden[actor] else 'show my stuff')

    def track_toggle(self, actor):
        name = self.rng.choice(self.items['track'])[0]
        for hidden in (True, False):
            self.pages[actor].evaluate(_ACT, ['trackToggle', ['track', name]])
            self.off = [name] if hidden else []
            self.check(actor, ('hide ' if hidden else 'show ') + name, toggled=name)


def run(w, steps):
    """Seeded batches ensure every record type gets exercised even on short pilots."""
    walk = _Chart(w)
    rng = w.rng
    left = steps
    while left:
        # Keep the lists small enough to exercise the UI on extended walks too.
        if max(map(len, walk.items.values())) >= 10:
            kind = max(walk.items, key=lambda k: len(walk.items[k]))
            walk.delete(rng.randrange(2), kind, False)
            left -= 1
            continue
        actor = rng.randrange(2)
        walk.add(actor, 'import')
        left -= 1
        actions = ['edit', 'mark', 'route', 'hide', 'trackToggle', 'undo mark', 'undo route', 'undo track']
        rng.shuffle(actions)
        for action in actions:
            if not left:
                break
            actor = rng.randrange(2)
            if action == 'hide' and left >= 3:
                walk.hide(actor)
                walk.add(1 - actor, 'mark')
                walk.hide(actor)
                left -= 3
            elif action == 'trackToggle' and left >= 2:
                walk.track_toggle(actor)
                left -= 2
            elif action.startswith('undo '):
                undo = left >= 2
                walk.delete(actor, action.split()[1], undo)
                left -= 2 if undo else 1
            elif action in ('mark', 'route'):
                walk.add(actor, action)
                left -= 1
            else:
                walk.edit(actor)
                left -= 1
