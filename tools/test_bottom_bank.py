"""The new 3-D view on invented ground (spec: "Better maps than the rivals", part 5, "The new 3-D view", Kyle, Dec 28, 2026): it opens on the bank itself,
with depth lines and their numbers, high spots, the angler's own spots, and the surface current with the steep sides that face it."""
import base64, json, re
import test_bottom_screen as T
from test_bottom_join import until

AT = {"lat": 32.67, "lng": -118.61}
# A bank 600 ft high on a bottom at 1,200 ft, with a small rock on its north shoulder. dx is meters east of the place, dy north.
BANK = "(dx, dy) => 1200 - 600 * Math.exp(-(dx * dx + dy * dy) / (2 * 700 * 700)) - 120 * Math.exp(-(dx * dx + (dy - 1500) ** 2) / (2 * 120 * 120))"
OPEN = """([ground, set]) => {
    const f = eval(ground), rad = Math.PI / 180, terrain = SFCBottom3D, real = terrain.view, {data} = bottomDrawingFixture; delete window.bottomDrawingFixture;
    const lat = 32.67, lng = -118.61, R = 6378137 * Math.cos(lat * rad), mid = Math.asinh(Math.tan(lat * rad)), D = SFCDepth;
    const t = window.trial = {asked: [], seen: [], fail: () => false, wait: null, now: {u: -.05, v: .1, kn: .22, words: 'Surface current 0.2 kn uphill (NNW), radar, 7 PM'}, ...set};
    D.usgsOf = (z, x, y) => t.own === false ? null : [z, x, y]; D.isUsgs = () => t.own !== false; D.surveyAt = () => t.own === false ? null : 'usgs'; D.isSonar = () => false; D.isOld = () => false;
    t.middle = (z, x, y) => { const n = 2 ** z; return x === Math.floor((lng + 180) / 360 * n) && y === Math.floor((1 - mid / Math.PI) / 2 * n); };
    if (t.failOver) t.fail = z => z >= t.failOver;
    if (t.hole) t.fail = (z, x, y) => t.middle(z, x - t.hole, y);   // one tile that can't be had, so many to the east
    data.getDepth = async (z, x, y) => { t.asked.push([z, x, y]); if (t.fail(z, x, y)) throw new Error('no signal'); if (t.wait) await t.wait; if (z >= (t.hangOver || 99)) await new Promise(() => {}); if (z === t.holes && !t.middle(z, x, y)) throw new Error('no signal');
        const a = new Int16Array(258 * 258), n = 256 * 2 ** z, k = 2 * Math.PI * R / n, ox = (lng + 180) / 360 * n, oy = (1 - mid / Math.PI) / 2 * n;
        for (let j = 0; j < 258; j++) for (let i = 0; i < 258; i++) a[j * 258 + i] = Math.round(-4 * f((256 * x + i - .5 - ox) * k, -(256 * y + j - .5 - oy) * k) / 3.28084);
        return a; };
    Object.assign(data, {names: [], areas: [], border: [], inMexico: () => false, mpaAt: () => null, temp: {sample: () => 61, color: () => [90, 170, 200], range: [58, 66], ramp: 'red', day: 'Dec 25', credit: 'Test sensors'}, depthText: (ft, no) => no ? 'Depth uncertain' : Math.round(ft) + ' ft', current: p => t.calm ? (Math.hypot(p.lat - lat, (p.lng - lng) * .84) < .004 ? {u: 0, v: .01, kn: .02, words: 'Surface current slack, radar, 7 PM'} : {u: -.05, v: .1, kn: .22, words: 'Surface current 0.2 kn uphill (NNW), radar, 7 PM'}) : t.now, own: () => t.mine || [], boat: () => t.boat || null, drift: () => t.drift || null});
    Object.defineProperty(data, 'doubt', {get: () => t.doubt || [], configurable: true, enumerable: true});
    if (t.rock) { const g = eval(t.rock); t.rocks = [];   // the state's rock map, as the app hands it over: a percentage for each sample, 255 where there's no map
        data.rock = {credit: 'Rock: Test state map', load: async (lats, lngs, z) => { t.rocks.push([lats.length, lngs.length, z]); if (t.rockWait) await t.rockWait; if (t.rockFail) throw new Error('no signal');
            const out = new Uint8Array(lats.length * lngs.length); lats.forEach((la, j) => lngs.forEach((lo, i) => { out[j * lngs.length + i] = g((lo - lng) * rad * R, (Math.asinh(Math.tan(la * rad)) - mid) * R); })); return out; }}; }
    if (t.hours) { const h = eval(t.hours), now = data.current, first = () => Math.floor(Date.now() / 36e5) * 36e5;   // the current by the hour, as the app hands it over: k hours after this clock hour, at dx, dy
        const at = (p, time) => h(Math.round((time - first()) / 36e5), (p.lng - lng) * rad * R, (Math.asinh(Math.tan(p.lat * rad)) - mid) * R), clock = time => new Date(time).toLocaleString('en-US', {weekday: 'short', hour: 'numeric', timeZone: 'America/Los_Angeles'}).replace(',', '');
        Object.assign(data, {clock, ahead: (p, time) => !t.blind && !!at(p, time), current: (p, time) => { t.reads = (t.reads || 0) + 1; if (!time) { const c = now(p); return c && {from: 'radar', ...c}; } const c = at(p, time); return c && {words: 'Surface current ' + c.kn + ' kn, forecast for ' + clock(time) + ', often 2 to 4 hours off', ...c}; }}); }
    terrain.view = (canvas, o) => { const v = real(canvas, o); t.view = v; t.o = o;
        t.seen.push({nm: Math.round((o.w - 1) * o.mx / 185.2) / 10, z: t.asked.at(-1)[0], stretch: o.stretch}); return v; };
    t.at = (dx, dy) => { const o = t.o, m = l => Math.asinh(Math.tan(l * rad)), la = Math.atan(Math.sinh(mid + dy / R)) / rad, lo = lng + dx / R / rad;
        return [(lo - o.lon0) * (o.w - 1) / (o.lon1 - o.lon0), (m(o.lat1) - m(la)) * (o.h - 1) / (m(o.lat1) - m(o.lat0))]; };
    const make = SFCBottomLayer.create; SFCBottomLayer.create = o => { const layer = make(o), mount = layer.mount; layer.mount = m => t.mounted = mount(m); return layer; };
    t.feet = p => p && (o => { const i = Math.min(o.w - 1, Math.round(p.x)), j = Math.min(o.h - 1, Math.round(p.y)); return o.d[j * o.w + i]; })(t.o);
    SFCBottomScreen.open({latlng: {lat, lng}, name: 'Trial Bank', returnFocus: document.querySelector('#markIt'), host: {openCredits() {}, showGoTo() {}, formatPosition: p => p.lat.toFixed(4) + ', ' + p.lng.toFixed(4)}, data, atBoat: !!trial.atBoat});
}"""


class opened:
    def __init__(self, browser, base, ground=BANK, **how): self.a = (browser, base, ground, how)
    async def __aenter__(self):
        browser, base, ground, how = self.a; self.ctx = T.app(browser, base, viewport=how.pop("viewport", (390, 844))); page, _ = await self.ctx.__aenter__()
        await T.tap_place(page); await page.add_style_tag(url=base + "bottomscreen.css")
        for name in ("bottom3d.js", "bottomscreen.js", "bottomlayer.js"): await page.add_script_tag(url=base + name)
        await page.evaluate(T.DRAWING_FIXTURE); await page.evaluate(OPEN, [ground, how]); return page
    async def __aexit__(self, *x): return await self.ctx.__aexit__(*x)


async def drawn(page, n=1):
    await until(page, f"trial.seen.length === {n}"); await page.wait_for_timeout(600)


LABELS = "k => [...document.querySelectorAll('#b3dLabels .' + k)].map(e => { const r = e.getBoundingClientRect(); return {t: e.textContent, x: r.x + r.width / 2, y: r.y + r.height / 2, w: r.width, h: r.height, l: r.x, top: r.y}; })"


async def opens_on_the_bank(browser, base):
    for own, z, most in ((True, 14, 25), (False, 13, 16)):
        async with opened(browser, base, own=own) as page:
            await drawn(page)
            r = await page.evaluate("[trial.seen, trial.view.look(), trial.asked]")
            assert r[0] == [{"nm": 4, "z": z, "stretch": 4}], (own, r[0])
            assert (r[1]["turn"], r[1]["tilt"], r[1]["zoom"]) == (30, 42, 1.35), r[1]
            assert len(r[2]) == len({tuple(q) for q in r[2]}) <= most and {q[0] for q in r[2]} == {z}, ("nothing wider is asked for yet", r[2])
            assert "Heights stretched 4 times" in await page.locator("#b3dScale").inner_text()


async def wide_when_the_close_one_is_missing(browser, base):
    async with opened(browser, base, failOver=11) as page:
        await drawn(page); r = await page.evaluate("[trial.seen, trial.view.look()]")
        assert r[0] == [{"nm": 40, "z": 10, "stretch": 4}] and r[1]["zoom"] == 1, r
    async with opened(browser, base, failOver=1) as page:
        await until(page, "!document.querySelector('#b3dRetry').hidden"); assert await page.locator("#b3dStatus").inner_text() == "No depths here right now."
    # all of the close square uncertain: the wide one shows what is known around it
    async with opened(browser, base, doubt=[[32.6, -118.7, 32.74, -118.52]]) as page:
        await drawn(page); assert (await page.evaluate("trial.seen"))[0]["nm"] == 40


async def out_and_in(browser, base):
    async with opened(browser, base) as page:
        await drawn(page)
        await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, 2)
        await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, 3)
        for n, zoom in ((4, 4), (5, 3), (6, 3)): await page.evaluate("z => trial.view.look({zoom: z})", zoom); await drawn(page, n)
        r = await page.evaluate("trial.seen.map(v => v.nm)"); assert r == [4, 10, 40, 10, 4, 1.5], r
        # back out through the views already held: nothing is loaded again
        n = await page.evaluate("trial.asked.length")
        for k in (7, 8, 9): await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, k)
        r = await page.evaluate("[trial.seen.map(v => v.nm).slice(6), trial.asked.length]"); assert r == [[4, 10, 40], n], (r, n)
    # a wider view that can't be had: this one stays, and says so
    async with opened(browser, base) as page:
        await drawn(page); await page.evaluate("trial.fail = () => true; trial.view.look({zoom: .1})")
        await until(page, "!document.querySelector('#b3dStatus').hidden && document.querySelector('#b3dStatus').textContent === \"Couldn't load the wider view.\"")
        assert len(await page.evaluate("trial.seen")) == 1 and await page.locator("#b3dCanvas").is_visible()
        await page.evaluate("trial.fail = () => false; trial.view.look({zoom: 2})"); await page.wait_for_timeout(300); assert await page.locator("#b3dStatus").is_hidden()
    # going back in while the wider one loads: it doesn't pull the view away
    async with opened(browser, base) as page:
        await drawn(page); await page.evaluate("() => { trial.wait = new Promise(r => { trial.go = r; }); trial.view.look({zoom: .1}); }"); await page.wait_for_timeout(300)
        await page.evaluate("trial.view.look({zoom: 1.6})"); await page.wait_for_timeout(100); await page.evaluate("() => { trial.go(); trial.wait = null; }"); await page.wait_for_timeout(700)
        assert [v["nm"] for v in await page.evaluate("trial.seen")] == [4]


async def depth_lines(browser, base):
    async with opened(browser, base) as page:
        await drawn(page); nums = await page.evaluate(LABELS, "b3dNum")
        assert 4 <= len(nums) <= 16, nums
        step = await page.evaluate("trial.o.lines"); assert step == 10, ("600 ft of bank", step)
        for q in nums:
            ft = int(q["t"].replace(",", "")); assert ft % (5 * step) == 0, q
            here = await page.evaluate("([x, y]) => trial.feet(trial.view.pick(x, y))", [q["x"], q["y"]]); assert here is None or abs(here - ft) <= step, (q, here)
        turned = await page.evaluate("() => { trial.view.look({turn: 34}); return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(trial.view.look().turn)))); }")
        moved = await page.evaluate(LABELS, "b3dNum"); assert moved and moved != nums, ("they stay on their lines as it turns", turned)
        assert await page.locator("#b3dKey").is_hidden(), "the lines say the depth"
        assert await page.locator("#b3dTemp").is_enabled()
    # drawn: a plain slope is one color, but for its lines; none crosses a gray striped place
    async with opened(browser, base, "(dx, dy) => 1000 + dy * .12", doubt=[[32.665, -118.606, 32.675, -118.590]]) as page:
        await drawn(page); await page.evaluate("document.querySelector('#b3dLabels').hidden = document.querySelector('#b3dOverlay').style.visibility = 'hidden'")
        r = await page.evaluate("""() => new Promise(done => { const c = document.querySelector('#b3dCanvas'); let tries = 0; const look = () => { trial.view.look({tilt: 80, turn: tries / 50, zoom: 1.5}); requestAnimationFrame(() => { const a = document.createElement('canvas'), W = a.width = c.width, H = a.height = c.height, g = a.getContext('2d'); g.drawImage(c, 0, 0);
            const m = g.getImageData(W >> 1, H >> 1, 1, 1).data; if (!(m[0] + m[1] + m[2]) && ++tries < 60) return look();   // (a canvas can be read only in the frame that drew it)
            const s = W / c.clientWidth, col = (dx, dy0, dy1) => { const out = []; for (let k = 0; k <= 300; k++) { const q = trial.view.at(...trial.at(dx, dy0 + (dy1 - dy0) * k / 300)); if (q.out) continue; const p = g.getImageData(Math.round(q.x * s), Math.round(q.y * s), 1, 1).data; out.push(p[0] + p[1] + p[2]); } return out; };
            done({plain: col(-500, -500, 500), gray: col(1000, -450, 450)}); }); }; look(); })""")
        lo, hi = min(r["plain"]), max(r["plain"]); assert lo < .75 * hi, ("lines on the plain slope", lo, hi)
        assert set(r["gray"]) <= {3 * 96, 3 * 147} or min(r["gray"]) >= 3 * 96 - 6, ("no line on the stripes", sorted(set(r["gray"]))[:6])


async def high_spots(browser, base):
    async with opened(browser, base) as page:
        await drawn(page); highs = await page.evaluate(LABELS, "b3dHigh"); assert "▲ 600 ft" in [q["t"] for q in highs], highs
        assert any(re.fullmatch("▲ 1,01[6-9] ft", q["t"]) for q in highs), ("the rock on the shoulder", highs)
    async with opened(browser, base, doubt=[[32.678, -118.62, 32.689, -118.60]]) as page:
        await drawn(page); highs = await page.evaluate(LABELS, "b3dHigh"); assert [q["t"] for q in highs] == ["▲ 600 ft"], ("none in an uncertain place", highs)


async def own_spots(browser, base):
    async with opened(browser, base, mine=[{"name": "Trial Rock", "lat": 32.672, "lng": -118.612}, {"name": "Far Away", "lat": 33.2, "lng": -118.1}, {"name": "Gray One", "lat": 32.684, "lng": -118.609}], doubt=[[32.680, -118.615, 32.688, -118.603]]) as page:
        await drawn(page); own = {q["t"] for q in await page.evaluate(LABELS, "b3dOwn")}
        assert any(re.fullmatch(r"Trial Rock · 6\d\d ft", t) for t in own) and "Gray One · depth uncertain" in own and len(own) == 2, own
    # in the app: the spots saved on this phone, none when My spots are hidden
    for hide in (False, True):
        async with T.app(browser, base, enabled=True) as (page, _):
            await page.evaluate("() => { SFCDepth.get = async () => new Int16Array(258 * 258).fill(-2000); }")
            await T.tap_place(page); await page.locator("#markIt").click(); await page.locator("#sfName").fill("My Own Rock"); await page.locator("#sfSave").click(); await until(page, "document.querySelector('#spotForm').hidden")
            if hide: await page.evaluate("document.querySelector('#hideBtn').click()")
            await T.tap_place(page); await page.evaluate("document.querySelector('#b3dReadout').hidden = false"); await page.locator("#b3dReadout").click(); await until(page, "document.querySelector('#b3dCanvas') && !document.querySelector('#b3dScale').hidden"); await page.wait_for_timeout(600)
            got = await page.evaluate(LABELS, "b3dOwn"); assert [q["t"] for q in got] == ([] if hide else ["My Own Rock · 1,640 ft"]), (hide, got)
            assert "My Own Rock" not in await page.locator("#b3dPlace").inner_text()


async def surface_current(browser, base):
    PINK = "() => { const p = trial.o.skin.data; let n = 0; for (let i = 0; i < p.length; i += 4) if (p[i] > p[i + 1] && p[i] !== p[i + 1]) n++; return n / (p.length / 4); }"   # (the made-up bottom has no red in it)
    async with opened(browser, base, "(dx, dy) => 1200 - 600 * Math.exp(-(dx * dx + dy * dy) / (2 * 350 * 350))") as page:
        await drawn(page); flow = page.locator("#b3dFlow")
        assert await page.locator("#b3dCurrent").get_attribute("aria-pressed") == "true"
        words = " ".join((await flow.inner_text()).split()); assert "Surface current 0.2 kn uphill (NNW), radar, 7 PM" in words and "steep sides facing the surface current" in words, words
        assert not re.search(r"\b(fish|bait|bite|best|good)\b", words, re.I), words
        arrows = await page.evaluate("document.querySelectorAll('#b3dLabels .b3dKnots').length"); assert 2 <= arrows <= 3 and await page.evaluate("document.querySelector('#b3dOverlay .b3dArrow').getAttribute('d').length") > 40, arrows
        assert await page.evaluate("Math.max(...[...document.querySelectorAll('#b3dLabels .b3dKnots')].map(e => e.textContent === '0.2 kn'))") == 1
        assert await page.evaluate(PINK) > .002
        # the pink is on the side the water comes to: it runs north-northwest, so the south side
        sides = await page.evaluate("""() => { const p = trial.o.skin.data, w = trial.o.w, red = (dx, dy) => { const [x, y] = trial.at(dx, dy).map(Math.round), i = 4 * (y * w + x); return p[i] - p[i + 1]; }; return [red(120, -330), red(-120, 330)]; }""")
        assert sides[0] > sides[1] + 40, sides
        await page.locator("#b3dCurrent").click(); await page.wait_for_timeout(300)
        assert await flow.is_hidden() and not await page.evaluate("[...document.querySelectorAll('#b3dOverlay .b3dArrow')].some(e => e.getAttribute('d'))") and await page.evaluate("document.querySelectorAll('#b3dLabels .b3dKnots').length") == 0
        await page.locator("#b3dCurrent").click(); await until(page, "!document.querySelector('#b3dFlow').hidden")
    steep = "(dx, dy) => 1200 - 600 * Math.exp(-(dx * dx + dy * dy) / (2 * 350 * 350))"
    for now, says in (({"u": .01, "v": .02, "kn": .04, "words": "Surface current slack, radar, 7 PM"}, "slack"), (None, "No surface current reading here")):
        async with opened(browser, base, steep, now=now) as page:
            await drawn(page); words = await page.locator("#b3dFlow").inner_text(); assert says in words and "steep" not in words, (now, words)
            assert not await page.evaluate("[...document.querySelectorAll('#b3dOverlay .b3dArrow')].some(e => e.getAttribute('d'))") and await page.evaluate(PINK) < .0005, now


async def a_tap(browser, base):
    async with opened(browser, base, "(dx, dy) => 800 - dy * .5", doubt=[[32.680, -118.615, 32.688, -118.603]]) as page:
        await drawn(page)
        async def tap(dx, dy):
            x, y = await page.evaluate("([a, b]) => { const q = trial.view.at(...trial.at(a, b)); return [q.x, q.y]; }", [dx, dy]); await page.touchscreen.tap(x, y); return " ".join((await page.locator("#b3dPick").inner_text()).split())
        words = await tap(0, 60); assert re.match(r"7\d\d ft · drops 4[56] ft in 100 yards to the south · faces the surface current", words), words
        await page.evaluate("trial.view.look({zoom: 1.1})"); await page.wait_for_timeout(400)
        words = await tap(0, 1500); assert words.startswith("Depth uncertain") and "drops" not in words and "faces" not in words, words
    async with opened(browser, base, "(dx, dy) => 800", now=None) as page:
        await drawn(page); box = await page.evaluate("[innerWidth / 2, innerHeight / 2]"); await page.touchscreen.tap(*box)
        assert " ".join((await page.locator("#b3dPick").inner_text()).split()) == "800 ft · nearly flat here"


async def fits(browser, base):
    for size in ((320, 568), (375, 667), (390, 844), (844, 390)):
        async with opened(browser, base, viewport=size) as page:
            await drawn(page); bad = await page.evaluate("""() => { const out = [], box = e => e.getBoundingClientRect(), row = [...document.querySelectorAll('.b3dControls button')].map(box);
                for (const r of row) if (r.left < 0 || r.right > innerWidth + .5 || r.width < 44 || r.height < 44) out.push(['button', r.left, r.right, r.height]);
                if (new Set(row.map(r => Math.round(r.top + r.height / 2))).size > 1) out.push('two rows');
                row.forEach((a, i) => { const b = row[i + 1]; if (b && a.right > b.left + .5) out.push('overlap'); });
                const all = [...document.querySelectorAll('#b3dLabels .b3dLabel, #b3dLabels .b3dNum, #b3dLabels .b3dKnots')].map(box), plates = [...document.querySelectorAll('.b3dBar, .b3dControls, #b3dKey, .b3dBottom')].map(box).filter(r => r.width);
                const hit = (a, b) => a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5;
                all.forEach((a, i) => { if (all.some((b, j) => j > i && hit(a, b)) || plates.some(b => hit(a, b))) out.push('labels touch'); });
                const free = box(document.querySelector('.b3dBottom')).top - box(document.querySelector('.b3dTop')).bottom; if (innerHeight > 500 && free < innerHeight * .42) out.push(['little of the bottom left', free]); return out; }""")
            assert not bad, (size, bad)


PINK_SIDES = """() => { const p = trial.o.skin.data, w = trial.o.w, red = (dx, dy) => { const [x, y] = trial.at(dx, dy).map(Math.round), i = 4 * (y * w + x); return p[i] - p[i + 1]; }; return [red(120, -330), red(-120, 330)]; }"""
STEEP = "(dx, dy) => 1200 - 600 * Math.exp(-(dx * dx + dy * dy) / (2 * 350 * 350))"
SKINS = "() => { const v = trial.view, real = v.skin; v.skin = image => { trial.o.skin = image; return real(image); }; }"


async def new_water(browser, base):
    """The current changes, or grows too old, while the view is open and nobody touches it: pink, arrows and words go together."""
    LOOK = "document.dispatchEvent(new Event('visibilitychange'))"
    async with opened(browser, base, STEEP) as page:
        await drawn(page); await page.evaluate(SKINS); a = await page.evaluate(PINK_SIDES); assert a[0] > a[1] + 40, a
        await page.touchscreen.tap(*await page.evaluate("() => { const q = trial.view.at(...trial.at(120, -330)); return [q.x, q.y]; }")); told = await page.locator("#b3dPick").inner_text(); assert "drops" in told and "faces the surface current" in told, told
        await page.evaluate("trial.now = {u: .05, v: -.1, kn: .22, words: 'Surface current 0.2 kn downhill (SSE), radar, 8 PM'}"); await page.evaluate(LOOK); await page.wait_for_timeout(500)
        b = await page.evaluate(PINK_SIDES); words = await page.locator("#b3dFlow").inner_text(); assert b[1] > b[0] + 40 and "downhill (SSE), radar, 8 PM" in words, (b, words)
        told = await page.locator("#b3dPick").inner_text(); assert "drops" in told and "faces" not in told, ("the tap's answer follows the new water", told)
        # a model's drift moves a hair all the time: that is no new water
        n = await page.evaluate("() => { trial.skins = 0; const v = trial.view, real = v.skin; v.skin = i => { trial.skins++; return real(i); }; return trial.skins; }")
        for k in range(1, 4): await page.evaluate("k => { trial.now = {...trial.now, u: .05 + k * .0004}; document.dispatchEvent(new Event('visibilitychange')); }", k)
        assert await page.evaluate("trial.skins") == n
        await page.evaluate("trial.now = null"); await page.evaluate(LOOK); await page.wait_for_timeout(500)
        c = await page.evaluate(PINK_SIDES); words = await page.locator("#b3dFlow").inner_text(); assert max(c) < 5 and words.strip() == "No surface current reading here", (c, words)
        assert not await page.evaluate("[...document.querySelectorAll('#b3dOverlay .b3dArrow')].some(e => e.getAttribute('d'))")
        # and by itself, without waking the phone
        await page.evaluate("trial.now = {u: -.05, v: .1, kn: .22, words: 'Surface current 0.2 kn uphill (NNW), radar, 9 PM'}"); await until(page, "document.querySelector('#b3dFlow').textContent.includes('9 PM')")
        d = await page.evaluate(PINK_SIDES); assert d[0] > d[1] + 40, d
    # opened before the currents are in: they come later
    async with opened(browser, base, STEEP, now=None) as page:
        await drawn(page); await page.evaluate(SKINS); await page.evaluate("trial.now = {u: -.05, v: .1, kn: .22, words: 'Surface current 0.2 kn uphill (NNW), radar, 7 PM'}"); await page.evaluate(LOOK); await page.wait_for_timeout(500)
        assert "steep sides facing the surface current" in await page.locator("#b3dFlow").inner_text()
    # slack in the middle, moving at the edges: the words say which place they are for
    async with opened(browser, base, STEEP, calm=True) as page:
        await drawn(page); words = " ".join((await page.locator("#b3dFlow").inner_text()).split()); assert "slack, radar, 7 PM in the middle of the view" in words, words
        await page.locator("#b3dCurrent").click(); await page.wait_for_timeout(300); await page.touchscreen.tap(195, 470); assert "faces" not in await page.locator("#b3dPick").inner_text()


async def weak_signal(browser, base):
    # the finest depths hang: the same bank from coarser ones, soon
    async with opened(browser, base, hangOver=13) as page:
        await until(page, "trial.seen.length === 1"); r = await page.evaluate("trial.seen[0]"); assert r == {"nm": 4, "z": 12, "stretch": 4}, r
    # every depth of the bank hangs: the wide view
    async with opened(browser, base, hangOver=11) as page:
        await until(page, "trial.seen.length === 1"); assert (await page.evaluate("trial.seen[0]"))["nm"] == 40
        await page.evaluate("trial.view.look({zoom: 5})"); await until(page, "document.querySelector('#b3dStatus').textContent === \"Couldn't load the closer view.\"", 30000)
    # out from the coarser bank and back in, still without the fine depths: the bank again. With the signal back, the fine ones
    async with opened(browser, base, failOver=13) as page:
        await drawn(page); assert (await page.evaluate("trial.seen[0]"))["z"] == 12
        await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, 2); await page.evaluate("trial.view.look({zoom: 4})"); await drawn(page, 3)
        assert [v["nm"] for v in await page.evaluate("trial.seen")] == [4, 10, 4]
        await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, 4); await page.evaluate("trial.fail = () => false; trial.view.look({zoom: 4})"); await drawn(page, 5); assert (await page.evaluate("trial.seen[4]"))["z"] == 14
    # nothing closer to be had: it says so
    async with opened(browser, base, failOver=11) as page:
        await drawn(page); await page.evaluate("trial.view.look({zoom: 5})"); await until(page, "document.querySelector('#b3dStatus').textContent === \"Couldn't load the closer view.\""); assert len(await page.evaluate("trial.seen")) == 1
    # most of the bank is missing: coarser depths of the same place, not a lone square
    async with opened(browser, base, holes=14) as page:
        await drawn(page); assert (await page.evaluate("trial.seen[0]")) == {"nm": 4, "z": 13, "stretch": 4}
    # a tap is answered while the wider view loads
    async with opened(browser, base) as page:
        await drawn(page); await page.evaluate("() => { trial.wait = new Promise(() => {}); trial.view.look({zoom: .1}); }"); await until(page, "document.querySelector('#b3dStatus').textContent === 'Loading a wider view…'")
        await page.touchscreen.tap(195, 420); assert "ft" in await page.locator("#b3dPick").inner_text()


async def honest_ground(browser, base):
    TAP = "([a, b]) => { const q = trial.view.at(...trial.at(a, b)); return [q.x, q.y]; }"
    # a gully that ends before the 100 yards do is not flat
    async with opened(browser, base, "(dx, dy) => 300 + 60 * Math.exp(-(dy * dy) / (2 * 20 * 20))", now=None) as page:
        await drawn(page); await page.touchscreen.tap(*await page.evaluate(TAP, [0, 40])); words = " ".join((await page.locator("#b3dPick").inner_text()).split())
        assert re.search(r"drops [345]\d ft in [3-7]0 yards to the south", words), words
    # a sharp pinnacle carries the depth of its own top
    async with opened(browser, base, "(dx, dy) => 600 - 330 * Math.exp(-((dx - 8) ** 2 + (dy - 8) ** 2) / (2 * 25 * 25))", now=None) as page:
        await drawn(page); top = await page.evaluate("Math.round(trial.o.stored.reduce((a, b) => Math.min(a, b)))"); highs = await page.evaluate(LABELS, "b3dHigh"); assert f"▲ {top} ft" in [q["t"] for q in highs], (top, highs)
    # one stray sounding is no high spot: the picture leaves it out, and so does its label
    async with opened(browser, base, "(dx, dy) => 1000 - 400 * Math.exp(-(dx * dx + dy * dy) / (2 * 400 * 400)) - (Math.abs(dx - 20) < 4.2 && Math.abs(dy - 20) < 4.2 ? 300 : 0)", now=None) as page:
        await drawn(page); low = await page.evaluate("trial.o.stored.reduce((a, b) => Math.min(a, b))"); assert low < 320, ("the stray one is in the depths", low)
        highs = [q["t"] for q in await page.evaluate(LABELS, "b3dHigh")]; assert highs == ["▲ 600 ft"], highs
    # gentle ground keeps its lines close up, wherever it keeps a number
    async with opened(browser, base, "(dx, dy) => 1000 + dy * .02", now=None) as page:
        await drawn(page); r = await page.evaluate("""() => new Promise(done => { const c = document.querySelector('#b3dCanvas'); let tries = 0; const look = () => { trial.view.look({tilt: 70, turn: tries / 50, zoom: 6}); requestAnimationFrame(() => { const a = document.createElement('canvas'), W = a.width = c.width, H = a.height = c.height, g = a.getContext('2d'); g.drawImage(c, 0, 0);
            const s = W / c.clientWidth, out = []; for (let k = -60; k <= 60; k++) { const q = trial.view.at(...trial.at(30, k * .5)); const p = g.getImageData(Math.round(q.x * s), Math.round(q.y * s), 1, 1).data; out.push(p[0] + p[1] + p[2]); }
            if (!Math.max(...out) && ++tries < 60) return look(); done(out); }); }; look(); })""")
        assert min(r) < .8 * sorted(r)[60], ("the 1,000 ft line", min(r), sorted(r)[60])
    # flat ground at a line's own depth is not all line
    async with opened(browser, base, "(dx, dy) => 625", now=None) as page:
        await drawn(page); r = await page.evaluate("""() => new Promise(done => { const c = document.querySelector('#b3dCanvas'); let tries = 0; const look = () => { trial.view.look({tilt: 70, turn: tries}); requestAnimationFrame(() => { const a = document.createElement('canvas'), W = a.width = c.width, H = a.height = c.height, g = a.getContext('2d'); g.drawImage(c, 0, 0);
            const p = g.getImageData(W >> 1, H >> 1, 1, 1).data; if (!(p[0] + p[1] + p[2]) && ++tries < 60) return look(); const s = trial.o.skin.data, i = 4 * ((trial.o.h >> 1) * trial.o.w + (trial.o.w >> 1)); done([p[0] + p[1] + p[2], s[i] + s[i + 1] + s[i + 2]]); }); }; look(); })""")
        assert r[0] > .9 * r[1], r
    # every own spot has its dot, and a long name never pushes its depth off
    mine = [{"name": f"S{k}", "lat": 32.667 + .0012 * (k // 5), "lng": -118.6135 + .0015 * (k % 5)} for k in range(20)]
    async with opened(browser, base, "(dx, dy) => 650 + dy * .02", mine=mine, now=None) as page:
        await drawn(page); n = await page.evaluate("Math.max(...[...document.querySelectorAll('#b3dOverlay path')].map(p => ((p.getAttribute('d') || '').match(/h\\.01/g) || []).length))"); shown = await page.evaluate("ps => ps.filter(p => { const o = trial.o, m = l => Math.asinh(Math.tan(l * Math.PI / 180)), q = trial.view.at((p.lng - o.lon0) * (o.w - 1) / (o.lon1 - o.lon0), (m(o.lat1) - m(p.lat)) * (o.h - 1) / (m(o.lat1) - m(o.lat0))); return !q.out && !q.hidden; }).length", mine)
        assert shown > 12 and n == shown, (n, shown)
    async with opened(browser, base, "(dx, dy) => 650", viewport=(320, 568), now=None, mine=[{"name": "A very long name for one small rock by the kelp", "lat": 32.671, "lng": -118.611}]) as page:
        await drawn(page); r = await page.evaluate("() => { const e = document.querySelector('.b3dOwn'), a = e.getBoundingClientRect(), b = e.lastChild.getBoundingClientRect(); return [e.lastChild.textContent, b.width > 30 && b.right <= a.right + .5, a.right <= innerWidth]; }"); assert r == [" · 650 ft", True, True], r


async def whose_and_when(browser, base):
    """In the app: a current from the model says so, with its hour; one read beside the place says how far."""
    raw = lambda n, v: "i8:" + base64.b64encode(bytes([v & 255]) * n).decode()
    def grid(name, lat, lon, step, ny, nx, end, **more):   # one steady current, u 5 and v 10 of the file's own steps
        n = ny * nx; return dict(name=name, lat0=lat, lon0=lon, dlat=step, dlon=step, nx=nx, ny=ny, nu=raw(n, -5), nv=raw(n, 10), du=raw(n, -5), dv=raw(n, 10), nowEnd=end, nowHours=1, dayStart="2026-12-24T19:00Z", dayEnd=end, dayHours=25, cellsNow=n, cellsDay=n, qc={}, **more)
    # noon on Dec 25: radar of 11 AM on a small patch, the model of 2 AM all around it
    currents = dict(v=1, built="2026-12-25T19:20Z", source="test", grids=[grid("2 km", 32.60, -118.80, .02, 11, 11, "2026-12-25T19:00Z"), grid("model", 30.0, -120.8, .05, 90, 70, "2026-12-25T10:00Z", model=True, src="NOAA WCOFS", west=-118.3)])
    async with T.app(browser, base, enabled=True) as (page, _):
        await page.route("**/data/currents.json*", lambda r: r.fulfill(json=currents))
        await page.route(re.compile(r"/bottomscreen\.js"), lambda r: r.fulfill(content_type="text/javascript", body="window.SFCBottomScreen = {open: o => { window.asked = o.data; return true; }};"))
        await page.reload(wait_until="domcontentloaded"); await until(page, "document.body.dataset.ready === '1'")
        await page.evaluate("() => { SFCDepth.get = async () => new Int16Array(258 * 258).fill(-2000); }")
        await T.tap_place(page); await page.evaluate("document.querySelector('#b3dReadout').hidden = false"); await page.locator("#b3dReadout").click(); await until(page, "window.asked")
        say = "([lat, lng]) => asked.current({lat, lng})?.words || null"
        await until(page, "asked.current({lat: 32.7, lng: -118.7})")
        radar, model = [await page.evaluate(say, p) for p in ([32.7, -118.7], [32.0, -119.5])]
        assert re.search(r"^Surface current \d\.\d kn .*, radar, 11:00 AM$", radar), radar
        assert re.search(r"^Surface current \d\.\d kn .*, NOAA ocean model, 2:00 AM$", model), model
        await page.route("**/data/currents.json*", lambda r: r.fulfill(json={**currents, "grids": [currents["grids"][0], {**currents["grids"][1], "nowFrom": "day"}]}))
        beside = await page.evaluate("() => { for (let k = 1; k < 12; k++) { const c = sfcT.curAt(32.7, -118.6 + k * .004); if (c?.near) return [c.km, asked.current({lat: 32.7, lng: -118.6 + k * .004}).words]; } return null; }")
        assert beside and f"nearest reading {max(.1, beside[0] / 1.852):.1f} nm away" in beside[1], beside
        # the model's average over a day never passes for an hour
        await page.reload(wait_until="domcontentloaded"); await until(page, "document.body.dataset.ready === '1'"); await page.evaluate("() => { delete window.asked; SFCDepth.get = async () => new Int16Array(258 * 258).fill(-2000); }")
        await T.tap_place(page); await page.evaluate("document.querySelector('#b3dReadout').hidden = false"); await page.locator("#b3dReadout").click(); await until(page, "window.asked?.current({lat: 32.0, lng: -119.5})")
        model = await page.evaluate(say, [32.0, -119.5]); assert model.endswith("NOAA ocean model, a day’s average"), model


if __name__ == "__main__":
    raise SystemExit(T.main({"01-opens-on-the-bank": opens_on_the_bank, "02-wide-when-missing": wide_when_the_close_one_is_missing, "03-out-and-in": out_and_in, "04-depth-lines": depth_lines,
        "05-high-spots": high_spots, "06-own-spots": own_spots, "07-surface-current": surface_current, "08-a-tap": a_tap, "09-fits": fits, "10-new-water": new_water, "11-weak-signal": weak_signal, "12-honest-ground": honest_ground, "13-whose-and-when": whose_and_when}))
