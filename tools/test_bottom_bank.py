"""The new 3-D view on invented ground (spec: "Better maps than the rivals", part 5, "The new 3-D view", Kyle, Dec 28, 2026): it opens on the bank itself,
with depth lines and their numbers, high spots, the angler's own spots, and the surface current with the steep sides that face it."""
import json, re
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
    if (t.failOver) t.fail = z => z >= t.failOver;
    data.getDepth = async (z, x, y) => { t.asked.push([z, x, y]); if (t.fail(z)) throw new Error('no signal'); if (t.wait) await t.wait;
        const a = new Int16Array(258 * 258), n = 256 * 2 ** z, k = 2 * Math.PI * R / n, ox = (lng + 180) / 360 * n, oy = (1 - mid / Math.PI) / 2 * n;
        for (let j = 0; j < 258; j++) for (let i = 0; i < 258; i++) a[j * 258 + i] = Math.round(-4 * f((256 * x + i - .5 - ox) * k, -(256 * y + j - .5 - oy) * k) / 3.28084);
        return a; };
    Object.assign(data, {names: [], areas: [], border: [], inMexico: () => false, mpaAt: () => null, temp: {sample: () => 61, color: () => [90, 170, 200], range: [58, 66], ramp: 'red', day: 'Dec 25', credit: 'Test sensors'}, depthText: (ft, no) => no ? 'Depth uncertain' : Math.round(ft) + ' ft', current: () => t.now, own: () => t.mine || []});
    Object.defineProperty(data, 'doubt', {get: () => t.doubt || [], configurable: true, enumerable: true});
    terrain.view = (canvas, o) => { const v = real(canvas, o); t.view = v; t.o = o;
        t.seen.push({nm: Math.round((o.w - 1) * o.mx / 185.2) / 10, z: t.asked.at(-1)[0], stretch: o.stretch}); return v; };
    t.at = (dx, dy) => { const o = t.o, m = l => Math.asinh(Math.tan(l * rad)), la = Math.atan(Math.sinh(mid + dy / R)) / rad, lo = lng + dx / R / rad;
        return [(lo - o.lon0) * (o.w - 1) / (o.lon1 - o.lon0), (m(o.lat1) - m(la)) * (o.h - 1) / (m(o.lat1) - m(o.lat0))]; };
    t.feet = p => p && (o => { const i = Math.min(o.w - 1, Math.round(p.x)), j = Math.min(o.h - 1, Math.round(p.y)); return o.d[j * o.w + i]; })(t.o);
    SFCBottomScreen.open({latlng: {lat, lng}, name: 'Trial Bank', returnFocus: document.querySelector('#markIt'), host: {openCredits() {}, showGoTo() {}, formatPosition: () => ''}, data});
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
            here = await page.evaluate("([x, y]) => trial.feet(trial.view.pick(x, y))", [q["x"], q["y"]]); assert here is None or abs(here - ft) <= 2.5 * step, (q, here)
        turned = await page.evaluate("() => { trial.view.look({turn: 34}); return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(trial.view.look().turn)))); }")
        moved = await page.evaluate(LABELS, "b3dNum"); assert moved and moved != nums, ("they stay on their lines as it turns", turned)
        assert await page.locator("#b3dKey").is_hidden(), "the lines say the depth"
        await page.locator("#b3dTemp").evaluate("b => b.disabled")
    # drawn: a plain slope is one color, but for its lines; none crosses a gray striped place
    async with opened(browser, base, "(dx, dy) => 1000 + dy * .12", doubt=[[32.665, -118.606, 32.675, -118.590]]) as page:
        await drawn(page); await page.evaluate("document.querySelector('#b3dLabels').hidden = document.querySelector('#b3dOverlay').style.visibility = 'hidden'")
        r = await page.evaluate("""() => new Promise(done => { const c = document.querySelector('#b3dCanvas'); let tries = 0; const look = () => { trial.view.look({tilt: 80, turn: 0, zoom: 1.5}); requestAnimationFrame(() => { const a = document.createElement('canvas'), W = a.width = c.width, H = a.height = c.height, g = a.getContext('2d'); g.drawImage(c, 0, 0);
            if (!g.getImageData(W >> 1, H >> 1, 1, 1).data[3] && ++tries < 60) return look();   // (a canvas can be read only in the frame that drew it)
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


if __name__ == "__main__":
    raise SystemExit(T.main({"01-opens-on-the-bank": opens_on_the_bank, "02-wide-when-missing": wide_when_the_close_one_is_missing, "03-out-and-in": out_and_in, "04-depth-lines": depth_lines,
        "05-high-spots": high_spots, "06-own-spots": own_spots, "07-surface-current": surface_current, "08-a-tap": a_tap, "09-fits": fits}))
