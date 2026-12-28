"""Offline preferences and local Groups walk for test_saved_data_walk."""


_SCREENS = ("auto", "day", "sun", "night")
_SWITCHES = {"nightRed": "lRed", "cvd": "lCvd", "navDash": "setDash",
             "crew": "lCrew", "homeWords": "setHomeWords"}

# Read only the durable settings in the ledger. The dash and message preview
# switches default to on even before the first explicit choice.
_STORED = """() => {
    const get = k => JSON.parse(localStorage.getItem('sfc.' + k));
    const s = get('state');
    return {port:s.port, speed:s.speed, screen:s.screen, nightRed:s.nightRed,
            cvd:s.cvd, navDash:s.navDash ?? true, crew:s.crew,
            homeWords:get('homeWords') ?? true, name:get('crewMe') ?? '',
            groups:get('crews') ?? []};
}"""

_SETTINGS = """() => {
    if (document.body.dataset.sec !== 'settings') document.querySelector('#btnSet').click();
}"""

_CONTROLS = """() => {
    const el = id => document.getElementById(id);
    return {speed:el('setKn').valueAsNumber,
            screen:document.querySelector('#screenMode [aria-pressed=true]')?.dataset.screen,
            nightRed:el('lRed').checked, cvd:el('lCvd').checked,
            navDash:el('setDash').checked, crew:el('lCrew').checked,
            homeWords:el('setHomeWords').getAttribute('aria-pressed') === 'true',
            name:el('setMe').value};
}"""

_CHANGE = """([id, value]) => {
    const input = document.getElementById(id);
    input.value = value;
    input.dispatchEvent(new Event('input', {bubbles:true}));
    input.dispatchEvent(new Event('change', {bubbles:true}));
}"""


def _cancel_group(page, title):
    # Only exercise the unsent form. Never click Make, create a membership,
    # or start a conversation. The name prompt depends on the saved alias.
    return page.evaluate("""title => {
        const el = id => document.getElementById(id);
        if (document.body.dataset.sec !== 'groups')
            document.querySelector('#tiles [data-go=groups]').click();
        el('crewNew').click();
        const card = el('crewCard'), input = el('cwName');
        const fresh = !card.hidden && input.value === '';
        const prompt = !!el('cwMe');
        input.value = title;
        input.dispatchEvent(new Event('input', {bubbles:true}));
        card.querySelector('[data-cx]').click();
        return {fresh, prompt, closed:card.hidden, empty:!!el('crewList').querySelector('.cwnone')};
    }""", title)


def _quota(page):
    # Reject only this preference write, synchronously. Even a handler error
    # must leave subsequent normal writes using the browser's own storage.
    return page.evaluate("""() => {
        const proto = Storage.prototype, write = proto.setItem;
        let hits = 0;
        proto.setItem = function(key, value) {
            if (this === localStorage && key === 'sfc.homeWords') {
                hits++;
                throw new DOMException('Synthetic full store', 'QuotaExceededError');
            }
            return write.call(this, key, value);
        };
        try { document.getElementById('setHomeWords').click(); }
        finally { proto.setItem = write; }
        return hits;
    }""")


def run(w, steps):
    """One assertion per gesture or reopen, including the partial last round."""
    rng = w.rng
    saved = dict(port=0, speed=20, screen="auto", nightRed=False, cvd=False,
                 navDash=True, crew=True, homeWords=True, name="", groups=[])
    active = rng.randrange(2)
    todo = []
    for i in range(steps):
        if not todo:
            # Both windows start fresh. Change the shared speed in one,
            # then save unrelated switches in the other. The separate Group
            # preferences can be edited from either window throughout.
            active = 1 - active
            other = 1 - active
            choices = [(active, k) for k in ("screen", "nightRed", "cvd", "navDash", "crew")]
            choices += [(rng.randrange(2), k) for k in ("name", "homeWords", "quota")]
            choices += [(2, "draft")]
            rng.shuffle(choices)
            todo = [(other, "speed"), *choices, (other, "blank"),
                    (active, "reload"), (other, "reload")]
        tab, key = todo.pop(0)
        want, got = {}, {}
        label = key
        if tab == 2:
            w.wake()
        try:
            page = w.pages[tab]
            if key == "draft":
                title = f"Example Shoal {rng.randrange(10000)}"
                label = f"cancel group draft {title}"
                want = dict(fresh=True, prompt=not saved["name"], closed=True, empty=True)
                got = _cancel_group(page, title)
            else:
                if key == "reload":
                    page.reload(wait_until="domcontentloaded")
                    page.wait_for_selector("body[data-ready='1']", state="attached")
                page.evaluate(_SETTINGS)
                if key == "speed":
                    saved[key] = rng.choice([n / 10 for n in range(30, 601) if n / 10 != saved[key]])
                    page.evaluate(_CHANGE, ["setKn", saved[key]])
                elif key == "screen":
                    saved[key] = rng.choice([s for s in _SCREENS if s != saved[key]])
                    page.evaluate("s => document.querySelector('[data-screen='+s+']').click()", saved[key])
                elif key in _SWITCHES:
                    saved[key] = not saved[key]
                    page.evaluate("id => document.getElementById(id).click()", _SWITCHES[key])
                elif key == "name":
                    saved[key] = f"Example {rng.choice(('Gull', 'Tern', 'Fin'))} {i}"
                    page.evaluate(_CHANGE, ["setMe", saved[key]])
                elif key == "blank":
                    page.evaluate(_CHANGE, ["setMe", "   "])
                    key, label = "name", "reject blank Group name"
                elif key == "quota":
                    want["rejected"] = 1
                    got["rejected"] = _quota(page)
                    key, label = "homeWords", "full store during Group preview toggle"
                controls = page.evaluate(_CONTROLS)
                if key == "reload":
                    want = {k: v for k, v in saved.items() if k not in ("port", "groups")}
                    got = controls
                else:
                    want[key] = saved[key]
                    got[key] = controls.get(key)
                    if key == label:
                        label += f" -> {saved[key]}"
            stored = page.evaluate(_STORED)
            w.step(f"tab {tab + 1} {label}", dict(saved=saved.copy(), ui=want),
                   dict(saved=stored, ui=got))
        finally:
            if tab == 2:
                w.sleep()
