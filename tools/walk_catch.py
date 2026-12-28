"""Seeded catch walk for test_saved_data_walk.py. No fixture records or disk photos."""

from datetime import datetime, timedelta
from time import monotonic


# Draw an identifiable pattern. Encode the expected JPEG directly from those pixels,
# then give the form a lossless PNG through the file input. Never learn the expected
# bytes from the thumbnail, the app's encoder or the database.
_PHOTO = """async n => {
    const c = document.createElement('canvas');
    c.width = 96; c.height = 32;
    const g = c.getContext('2d');
    g.fillStyle = '#228899'; g.fillRect(0,0,96,32);
    for (let i=0; i<24; i++) {
        g.fillStyle = n & (1<<i) ? '#fff' : '#111';
        g.fillRect(i*4,4,4,24);
    }
    const expected = c.toDataURL('image/jpeg', .82);
    const png = await new Promise(resolve => c.toBlob(resolve, 'image/png'));
    const dt = new DataTransfer(), input = document.querySelector('#lfPhoto');
    dt.items.add(new File([png], 'walk.png', {type:'image/png'}));
    input.files = dt.files;
    input.dispatchEvent(new Event('change', {bubbles:true}));
    return expected;
}"""

# Read every photo, including any unreferenced ones. Ignore only computed water
# conditions, which can fill in asynchronously and aren't user-entered fields.
_READ = """async () => {
    const db = sfcT.DB, rows = {}, photos = {};
    for (const {id,cond,...entry} of await db.all()) rows[id] = entry;
    await Promise.all((await db.photoIds()).map(async id => {
        const blob = await db.photo(id);
        photos[id] = await new Promise((resolve,reject) => {
            const reader = new FileReader();
            reader.onload = () => resolve(reader.result);
            reader.onerror = () => reject(reader.error);
            reader.readAsDataURL(blob);
        });
    }));
    return {rows,photos};
}"""

_FILL = """e => {
    const click = s => document.querySelector(s).click();
    function type(id, value) {
        const input = document.getElementById(id);
        input.value = value;
        for (const ev of ['input','change']) input.dispatchEvent(new Event(ev,{bubbles:true}));
    }
    if (e.species) {
        // The map's conditions form also lets the user choose a fish.
        sfcT.num.tap(e.lat, e.lon);
        click('#obsIt');
        click('#lfSpecies [data-s="' + e.species + '"]');
        for (let i=1; i<e.count; i++) click('#lfStep [data-d="1"]');
        click('#lfKept [data-k="' + e.kept + '"]');
        click('#lfUnit [data-u="' + e.size.u + '"]');
        type('lfSize', e.size.v);
        type('lfTime', e.local);
        type('lfBait', e.bait);
        type('lfMethod', e.method);
    }
    if ('notes' in e) type('lfNotes',e.notes);
}"""

# Stall one real photo write before it starts. Keep the original save promise
# pending while another tab changes the same record through the ordinary form.
_HOLD = """() => {
    const db = sfcT.DB, put = db.putPhoto;
    window.walkPhoto = {put};
    db.putPhoto = async (...args) => {
        db.putPhoto = put;
        await new Promise(resolve => { window.walkPhoto.release = resolve; });
        return put(...args);
    };
}"""
_RELEASE = """() => {
    sfcT.DB.putPhoto = window.walkPhoto.put;
    window.walkPhoto.release?.();
    delete window.walkPhoto;
}"""


def _wait(page, predicate, arg=None):
    end = monotonic() + 10
    while not page.evaluate(predicate, arg):
        if monotonic() > end:
            raise AssertionError((predicate, arg, page.evaluate("document.querySelector('#toast').textContent")))
        page.wait_for_timeout(15)


def _saved(page, message):
    _wait(page, """prefix => {
        const toast = document.querySelector('#toast');
        return document.querySelector('#logForm').hidden && !toast.hidden &&
               toast.textContent.trim().startsWith(prefix);
    }""", arg=message)


def _new_key(actual, expected):
    # Only bind opaque database keys. Missing or multiple additions fail w.step.
    added = actual.keys() - expected.keys()
    return added.pop() if len(added) == 1 else '<missing unique key>'


def run(w, steps):
    rng = w.rng
    rows, photos, names = {}, {}, {}
    undo = pending = None
    last_tab = 0
    # Cover each transition even on the short pilot. Later choices and all
    # generated values use the harness RNG, independent of database key order.
    start = ['add photo', 'hold', 'overlap', 'finish', 'hide', 'show',
             'add photo', 'undo', 'delete', 'add', 'photo', 'edit']
    if steps < 4:
        start = ['add photo', 'edit', 'photo']
    previous = None
    try:
        for i in range(1, steps + 1):
            left = steps - i + 1
            if i <= len(start):
                op = start[i-1]
            elif previous == 'hide':
                op = 'show'
            elif pending:
                op = 'overlap' if previous == 'hold' else 'finish'
            elif not rows:
                op = rng.choice(['add', 'add photo'])
            else:
                choices = ['edit', 'photo', 'delete']
                if len(rows) < 12:
                    choices += ['add', 'add photo', 'add photo']
                if undo:
                    choices += ['undo', 'undo']
                if left >= 3:
                    choices.append('hold')
                if left >= 2 and previous != 'show':
                    choices.append('hide')
                op = rng.choice(choices)

            tab = rng.randrange(2)
            key = rng.choice(list(rows)) if rows else None
            picture = None
            change = {}
            if op in ('hide', 'show'):
                tab = last_tab
            elif op == 'undo':
                tab, key = undo
            elif pending:
                tab, key, photo = pending
                if op == 'overlap':
                    tab = 1 - tab
            page = w.pages[tab]
            undo = None
            adding = op.startswith('add')
            title = 'catch-' + str(i) if adding else names.get(key, '')
            if op in ('hide', 'show'):
                page.evaluate("document.querySelector('#hideBtn2').click()")
                title = 'log'
            elif op == 'undo':
                page.evaluate("document.querySelector('#toast .undo').click()")
                _saved(page, 'Removed that')
            elif op == 'finish':
                page.evaluate(_RELEASE)
                pending = None
                picture = photo
                _saved(page, 'Changed')
            else:
                if adding:
                    # Winter in the app's Los Angeles date picker is UTC-8.
                    local = datetime(2025, 1, 1, 8) + timedelta(minutes=i % 30000)
                    change = dict(v=1, t=(local + timedelta(hours=8)).isoformat() + '.000Z',
                                  lat=33 + rng.randint(1, 30)/100, lon=-118 - rng.randint(1, 30)/100,
                                  src='tap', species=rng.choice(['Calico bass', 'Yellowtail', 'Bonito']),
                                  count=rng.randint(1, 4), kept=rng.choice(['kept', 'released']),
                                  size=dict(v=rng.randint(5, 30), u=rng.choice(['lb', 'in'])),
                                  bait=rng.choice(['Silver jig', 'Squid']), method='Drift',
                                  notes=f'Walk {i} · blue', photo=None)
                    page.evaluate(_FILL, dict(change, local=local.isoformat(timespec='minutes')))
                else:
                    page.evaluate("""async id => {
                        await sfcT.loadCatches();
                        const edit = () => document.querySelector('#logList [data-edit="'+id+'"]');
                        if (!edit()) document.querySelector('#logList [data-open="'+id+'"]').click();
                        edit().click();
                    }""", key)
                    _wait(page, "() => !document.querySelector('#logForm').hidden")
                    if op in ('edit', 'overlap'):
                        change = dict(notes=f'Walk {i} · gold')
                        page.evaluate(_FILL, change)
                if op == 'delete':
                    page.evaluate("""() => {
                        const button = document.querySelector('#lfDelete');
                        button.click(); button.click();
                    }""")
                    _saved(page, 'Deleted')
                else:
                    if op in ('add photo', 'photo', 'hold'):
                        picture = page.evaluate(_PHOTO, i)
                    if op == 'hold':
                        pending = tab, key, picture
                        picture = None
                        page.evaluate(_HOLD)
                    page.evaluate("document.querySelector('#lfSave').click()")
                    if op == 'hold':
                        _wait(page, "() => !!window.walkPhoto.release")
                    else:
                        _saved(page, 'Logged' if adding else 'Changed')

            if op == 'show':
                w.wake()
                try:
                    actual = w.pages[2].evaluate(_READ)
                finally:
                    w.sleep()
            else:
                actual = w.pages[1-tab].evaluate(_READ)
            if adding:
                key = _new_key(actual['rows'], rows)
                names[key] = title
                rows[key] = change
                undo = tab, key
            elif op in ('delete', 'undo'):
                photos.pop(rows.pop(key)['photo'], None)
                del names[key]
            elif change:
                rows[key].update(change)
            if picture:
                pid = _new_key(actual['photos'], photos)
                photos.pop(rows[key]['photo'], None)
                photos[pid] = picture
                rows[key]['photo'] = pid
            expected = dict(rows=rows, photos=photos)
            if op in ('hide', 'show'):
                hidden = op == 'hide'
                expected['display'] = dict(hidden=hidden, notice=hidden, ids=[] if hidden else sorted(rows))
                actual['display'] = page.evaluate("""() => ({
                    hidden:!!sfcT.S.hide, notice:!!document.querySelector('#logList .hiddenrow'),
                    ids:Array.from(document.querySelectorAll('#logList [data-open]'), b => b.dataset.open).sort()
                })""")
            if pending:
                expected['saving'] = True
                actual['saving'] = w.pages[pending[0]].evaluate(
                    "!document.querySelector('#logForm').hidden && document.querySelector('#lfSave').disabled")
            w.step(f'tab {tab+1} {op} {title}', expected, actual)
            last_tab, previous = tab, op
    finally:
        if pending:
            w.pages[pending[0]].evaluate(_RELEASE)
