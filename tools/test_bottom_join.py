"""The bottom in 3-D on the app's real depth lists (spec: "Better maps than the rivals", parts 5 and 6): every "Depth uncertain" place reaches the 3-D view,
also one that comes back while the view is open because a ship sonar tile couldn't be had. Run it on its own: python3 tools/test_bottom_join.py"""
import base64, json, math, re, struct, sys, zlib
from datetime import timedelta
from pathlib import Path
import test_bottom_screen as T

async def until(page, js, timeout=15000):   # (looked at from here: the app's own rules forbid a page function that waits)
    for _ in range(timeout // 100):
        if await page.evaluate(f"() => !!({js})"): return
        await page.wait_for_timeout(100)
    raise TimeoutError(js)


async def every_uncertain_place(browser, base):
    async with T.app(browser, base, enabled=True) as (page, _):
        await T.tap_place(page)
        await page.route("**/bottomlayer.js", lambda r: r.fulfill(body="window.SFCBottomLayer={create:o=>{window.got=o.data;return null}}", content_type="text/javascript"))
        await page.locator("#readout .row #b3dReadout").click()
        await until(page, "window.got")
        r = await page.evaluate("""() => { const has = b => got.doubt.some(q => q.every((v, i) => v === b[i])), D = SFCDepth.DOUBT, first = D.length;
          const all = D.every(has), hole = has([32.33, -117.33, 32.383, -117.25]), seams = got.doubt.some(q => q[2] - q[0] < .006 && q[3] - q[1] > .4), n = got.doubt.length;
          D.push([33.30, -119.10, 33.40, -119.00]); const later = has([33.30, -119.10, 33.40, -119.00]); D.pop();
          return { first, n, all, hole, seams, later }; }""")
        assert r["first"] > 20 and r["all"], ("a place is missing", r)
        assert r["hole"] and not r["seams"] and r["n"] == r["first"] + 2, ("the two places of our own, not the seams", r)
        assert r["later"], ("a place that comes back while the view is open", r)


async def offshore_colors(browser, base):
    """An offshore bank gets the whole range of colors, not the dark end of the map's (spec, part 5: the banks can be told from the deep). Near shore the map's own stay."""
    async with T.app(browser, base) as (page, _):
        for f in ("bottom3d.js", "bottomlayer.js"): await page.add_script_tag(url=base + f)
        r = await page.evaluate("""() => {
          const w = 201, h = 201, m = 40 * 1852 / 200, make = f => { const d = new Float32Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) d[y * w + x] = f(x - 100, y - 100); return {d, w, h, mx: m, my: m}; };
          const color = ft => { const t = Math.max(0, Math.min(255, Math.round(255 * Math.log1p(ft / 30) / Math.log1p(100)))); return [255 - t, 0, t]; };
          const layer = SFCBottomLayer.create({terrain: SFCBottom3D, data: {depth: {color, range: [30, 3000], ramp: 'map'}, doubt: [], temp: {sample: () => 60, color: () => [9, 9, 9], range: [55, 65], day: 'Today', ramp: 'temp'}, names: {}, border: [], areas: null},
            signal: new AbortController().signal, toSample: () => ({x: 0, y: 0}), toLatLng: () => ({lat: 0, lng: 0})});
          const bank = (x, y) => 3000 - 1500 * Math.exp(-(x * x + y * y) / 200), go = (f, mode = 'depth') => { const g = make(f), p = layer.paint(g, layer.prepare(g), mode), at = (x, y) => Array.from(p.image.data.slice(4 * ((y + 100) * w + x + 100), 4 * ((y + 100) * w + x + 100) + 3)); return {low: p.key.low, high: p.key.high, ramp: p.key.ramp.slice(0, 6), top: at(0, 0), deep: at(28, 0)}; };
          return {deep: go(bank), coast: go((x, y) => x > 20 ? -50 : 20 + 30 * (20 - x)), far: go((x, y) => x > 60 ? 10 : bank(x, y)), island: go((x, y) => y < -28 ? -30 : 2500 - 2300 * Math.exp(-(x * x + y * y) / 200)), shelf: go((x, y) => 60 + Math.abs(x) + Math.abs(y)), temp: go(bank, 'temp')}; }""")
        for k in ("deep", "far"): assert float(r[k]["low"].replace(" or less", "").replace(",", "")) >= 1400 and r[k]["top"][0] > 3 * r[k]["top"][2] and r[k]["deep"][2] > 3 * r[k]["deep"][0], (k, r)
        assert (r["deep"]["low"], r["deep"]["high"], r["far"]["low"]) == ("1,500", "2,800+ ft", "1,500 or less"), ("the key's own numbers", r)
        assert r["island"]["low"] == "200" and r["island"]["top"][0] > 3 * r["island"]["top"][2], ("a bank that comes to 200 ft, six miles off an island", r)
        assert r["shelf"]["low"] == "30", ("a shallow shelf keeps the map's colors", r)
        assert (r["coast"]["low"], r["coast"]["high"], r["coast"]["ramp"]) == ("30", "3,000 ft", "map"), r
        assert r["temp"]["low"] == "55.0" and r["temp"]["ramp"] == "temp", r


async def gray_stays(browser, base):
    """Depths that were NOAA's when a view was loaded stay under gray, whatever the list says later: the signal comes back and the view goes wider again (a),
    or the list of our own tiles comes in while the depths are loading (b). A view loaded afterwards has the right depths, and no gray."""
    for case in ("signal back", "list comes in while loading", "there and gone while loading"):
        async with T.app(browser, base) as (page, _):
            await T.tap_place(page)
            await page.add_style_tag(url=base + "bottomscreen.css")
            for name in ("bottom3d.js", "bottomscreen.js", "bottomlayer.js"): await page.add_script_tag(url=base + name)
            await page.evaluate(T.DRAWING_FIXTURE)
            await page.evaluate("""([late, gone]) => {
                const {data} = bottomDrawingFixture, terrain = SFCBottom3D, real = terrain.view, box = [32.65, -118.63, 32.69, -118.59]; delete window.bottomDrawingFixture;
                const t = window.trial = {right: false, list: gone ? [] : [box], seen: [], n: 0};
                data.getDepth = async () => { const a = new Int16Array(258 * 258).fill(t.right ? -2000 : -400); if (late && ++t.n === 2) { t.right = true; t.list = []; } if (gone) { const k = ++t.n; await new Promise(r => setTimeout(r, 25 * k)); t.list = k === 2 ? [box] : []; } return a; };
                Object.defineProperty(data, 'doubt', {get: () => t.list, configurable: true, enumerable: true});
                terrain.view = (canvas, o) => { const v = real(canvas, o), k = Math.round(o.h / 2) * o.w + Math.round(o.w / 2); t.look = v.look; t.seen.push({nm: Math.round((o.w - 1) * o.mx / 1852), ft: Math.round(o.d[k]), gray: o.doubt.length}); return v; };
                SFCBottomScreen.open({latlng: {lat: 32.67, lng: -118.61}, name: 'Trial Bank', returnFocus: document.querySelector('#markIt'), host: {openCredits() {}, showGoTo() {}, formatPosition: () => ''}, data}); }""", [case.startswith("list"), case.startswith("there")])
            await until(page, "trial.seen.length === 1")
            if case == "signal back":
                await page.wait_for_timeout(300); await page.evaluate("trial.look({zoom: .1})"); await until(page, "trial.seen.length === 2")
                await page.evaluate("trial.right = true; trial.list = []; trial.look({zoom: 4})"); await until(page, "trial.seen.length === 3")
                await page.evaluate("trial.look({zoom: .1})"); await until(page, "trial.seen.length === 4")
            r = await page.evaluate("trial.seen"); assert r[0]["gray"] == 1, (case, r)
            if case == "signal back":
                assert (r[2]["nm"], r[2]["gray"]) == (4, 0) and r[2]["ft"] > 1600, (case, r)
                assert r[3]["nm"] == 10 and r[3]["ft"] < 400 and r[3]["gray"] == 1, (case, r)


async def says_whose(browser, base):
    """Which places have a close survey, by the app's real lists; whose depths a view holds, in its line and in All credits; and nobody's own mark by name."""
    async with T.app(browser, base, enabled=True) as (page, _):
        await page.evaluate("j => { SFCDepth.setUsgs(j); window.realGet = SFCDepth.get; SFCDepth.get = async () => new Int16Array(258 * 258).fill(-2000); }", json.loads((Path(__file__).resolve().parent.parent / "web" / "data" / "usgs.json").read_text()))
        r = await page.evaluate("[[33.35, -119.036], [32.655, -117.972], [32.0999, -118.206], [33.3443, -117.6361], [33.10, -118.60]].map(p => SFCDepth.surveyAt(...p))")
        assert r == ["sonar", "sonar", None, "usgs", None], r
        # inside our own tiles, but NOAA's depths: at the edge of the 209 and the 60 Mile, and where the USGS model is wrong, west of Farnsworth
        r = await page.evaluate("[[33.0646, -117.9049], [31.9951, -118.2540], [33.34, -118.55], [33.35, -118.56]].map(p => [!!SFCDepth.usgsOf(14, ...((la, lo) => [Math.floor((lo + 180) / 360 * 16384), Math.floor((1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * 16384)])(...p)), SFCDepth.surveyAt(...p)])")
        assert r == [[True, None], [True, None], [True, None], [True, "usgs"]], r
        # which loaded squares hold ship sonar, by the app's own reader: one of our tiles at the 209 that came in, one that didn't, and one of our tiles elsewhere
        tile = "(async (la, lo) => { const z = 13, n = 2 ** z, x = Math.floor((lo + 180) / 360 * n), y = Math.floor((1 - Math.asinh(Math.tan(la * Math.PI / 180)) / Math.PI) / 2 * n); await realGet(z, x, y).catch(() => 0); return [!!SFCDepth.usgsOf(z, x, y), SFCDepth.isUsgs(z, x, y), SFCDepth.isSonar(z, x, y)]; })"
        came = await page.evaluate(tile + "(33.0953, -117.8724)"); await page.route("**/tiles/usgs/**", lambda r: r.abort()); lost = await page.evaluate(tile + "(32.9030, -117.8840)"); await page.unroute("**/tiles/usgs/**")
        assert came == [True, True, True] and lost == [True, False, False], (came, lost)
        for name, at, short, full in (("the 209", [33.0953, -117.8724], "NOAA and ship sonar", "Ship sonar: NOAA NCEI archive, cleaned by us"), ("the 209, none of our tiles came in", [33.0953, -117.8724], "NOAA depths", "Depths: NOAA"), ("far from the banks", [33.6, -120.3], "NOAA depths", "Depths: NOAA")):
            await page.evaluate("on => { SFCDepth.isSonar = () => on; }", "came in" not in name)
            await page.evaluate("""p => { window.SFCBottomScreen?.close?.('app'); sfcT.map.setView(p, 10, {animate: false}); sfcT.short.tap(...p); }""", at)
            await until(page, "document.querySelector('#b3dReadout')"); await page.evaluate("document.querySelector('#b3dReadout').hidden = false")
            await page.locator("#b3dReadout").click(); await until(page, "document.querySelector('#b3dCanvas')")
            assert await page.evaluate("document.querySelector('#b3dSource').textContent") == short + " · not for navigation", (name, await page.evaluate("document.querySelector('#b3dSource').textContent"))
            assert "Arrow keys" in await page.evaluate("document.querySelector('#b3dCanvas').getAttribute('aria-label')")
            await page.locator("#b3dCredits").click(); await until(page, f"document.querySelector('#credCard ul').textContent.includes({full!r})")
            await page.locator("#b3dCreditsClose").click(); assert await page.evaluate("!document.querySelector('.b3dSourceLine')"), name
            await page.locator("#b3dBack").click(); await until(page, "!document.querySelector('#b3dCanvas')")


async def missing_and_closed(browser, base):
    """The closer look says when depths are missing, beside its own line; and a view that's closed asks for no more depths."""
    async with T.app(browser, base) as (page, _):
        await T.tap_place(page)
        await page.add_style_tag(url=base + "bottomscreen.css")
        for name in ("bottom3d.js", "bottomscreen.js", "bottomlayer.js"): await page.add_script_tag(url=base + name)
        await page.evaluate(T.DRAWING_FIXTURE)
        await page.evaluate("""() => {
            const {data} = bottomDrawingFixture, terrain = SFCBottom3D, real = terrain.view, D = SFCDepth; delete window.bottomDrawingFixture;
            const t = window.trial = {n: 0, asked: 0, slow: false, hole: false, waiting: []};
            D.usgsOf = () => 'own'; D.isUsgs = () => true; D.surveyAt = () => 'usgs';
            data.getDepth = async z => { t.asked++; if (t.slow) await new Promise(r => t.waiting.push(r)); const a = new Int16Array(258 * 258).fill(-2000); if (t.hole && z === 15) a.fill(-32768, 0, 258 * 258 / 2); return a; };
            Object.defineProperty(data, 'doubt', {get: () => [], configurable: true, enumerable: true});
            terrain.view = (canvas, o) => { const v = real(canvas, o); t.look = v.look; t.n++; return v; };
            t.open = (lat = 32.67, lng = -118.61) => SFCBottomScreen.open({latlng: {lat, lng}, name: 'Trial Bank', returnFocus: document.querySelector('#markIt'), host: {openCredits() {}, showGoTo() {}, formatPosition: () => ''}, data}); }""")
        says = "document.querySelector('#b3dStatus').textContent"
        for hole, words in ((False, "Smooth can mean no close survey"), (True, "Some depths are missing. Smooth can mean no close survey")):
            await page.evaluate("h => { trial.hole = h; trial.n = 0; trial.open(); }", hole); await until(page, "trial.n === 1")
            await page.wait_for_timeout(300); await page.evaluate("trial.look({zoom: 2.4})"); await until(page, says + ".includes('Smooth')"); assert await page.evaluate(says) == words, (hole, await page.evaluate(says))
            # back out to the bank: its depths are whole, so the line is gone and holds nothing
            await page.evaluate("trial.hole = false; trial.look({zoom: .01})"); await until(page, "trial.n === 3"); assert await page.evaluate("[document.querySelector('#b3dStatus').hidden, document.querySelector('#b3dStatus').textContent]") == [True, ""], (hole, await page.evaluate(says))
            await page.locator("#b3dBack").click(); await until(page, "!document.querySelector('#b3dCanvas')")
        await page.evaluate("trial.slow = true; trial.asked = 0; trial.open(32.8368, -118.8211)"); await until(page, "trial.waiting.length"); await page.wait_for_timeout(200); first = await page.evaluate("trial.asked")
        await page.locator("#b3dBack").click(); await until(page, "!document.querySelector('#b3dScreen')")
        for _ in range(5): await page.evaluate("trial.waiting.splice(0).forEach(r => r())"); await page.wait_for_timeout(60)
        assert await page.evaluate("trial.asked") == first, (first, await page.evaluate("trial.asked"))
        assert first == 12, first   # (of 25: the rest wait their turn, and must not be asked for now)


WEB = Path(__file__).resolve().parent.parent / "web"
WATCH = """
;(() => { const t = window.trial = {n: 0, close: ''}, B = SFCBottom3D, view = B.view, detail = B.gatherDetail; B.view = (c, o) => { const v = view(c, o); t.look = v.look; t.n++; return v; };
  B.gatherDetail = o => detail(o).then(g => { t.close = 'shown'; return g; }, e => { t.close = e.code; throw e; }); })();"""   # what the 3-D view draws, and what became of the closer look


async def old_copies(browser, base):
    """A phone's saved copy from before the ship sonar is never called ship sonar, and the closer look isn't made of it; when the new one comes, it is."""
    at = [33.395, -117.993]; n = 2 ** 14; x, y = int((at[1] + 180) / 360 * n), int((1 - math.asinh(math.tan(math.radians(at[0]))) / math.pi) / 2 * n)
    body = base64.b64encode(b"SFD1" + zlib.compress(struct.pack("<h", -2000) + bytes(2 * (258 * 258 - 1)))).decode()   # (kept as steps from the number before: the same depth everywhere)
    old = [f"tiles/usgs/{z}/{a}/{b}.bin" for z, s in ((14, 1), (15, 2)) for a in range(s * (x - 2), s * (x + 3)) for b in range(s * (y - 2), s * (y + 3))]
    async def watched(r): f = await r.fetch(); await r.fulfill(response=f, body=await f.text() + WATCH)
    for blocked in (True, False):
        async with T.app(browser, base, enabled=True) as (page, _):
            await page.evaluate("""([list, b, urls]) => { SFCDepth.setUsgs(list); const real = SFCDepth.get; SFCDepth.get = (z, x, y) => z >= 14 ? real(z, x, y) : Promise.resolve(new Int16Array(258 * 258).fill(-2000));
                const u8 = Uint8Array.from(atob(b), c => c.charCodeAt(0)); return caches.open('sfc-tiles2').then(c => Promise.all(urls.map(u => c.put(new URL(u, document.baseURI).href, new Response(u8))))); }""", [json.loads((WEB / "data" / "usgs.json").read_text()), body, old])
            await page.route("**/bottom3d.js", watched)
            if blocked: await page.route(re.compile(r"/tiles/usgs/1[45]/"), lambda r: r.abort())
            r = await page.evaluate("async t => { const g = await SFCDepth.get(...t); return [g[5000] === -2000, SFCDepth.surveyAt(...%s), SFCDepth.isUsgs(...t), SFCDepth.isOld(...t), SFCDepth.isSonar(...t)]; }" % at, [14, x, y])
            assert r == [blocked, "sonar", True, blocked, not blocked], (blocked, r)
            await page.evaluate("""p => { sfcT.map.setView(p, 10, {animate: false}); sfcT.short.tap(...p); }""", at); await until(page, "document.querySelector('#b3dReadout')"); await page.evaluate("document.querySelector('#b3dReadout').hidden = false")
            await page.locator("#b3dReadout").click(); await until(page, "window.trial?.n === 1"); await page.wait_for_timeout(300)
            await page.evaluate("trial.look({zoom: 2.4})"); await until(page, "trial.close"); await page.wait_for_timeout(500)
            r = await page.evaluate("[trial.close, trial.n, document.querySelector('#b3dSource').textContent.includes('ship sonar')]"); assert r == (["DETAIL_LOAD", 1, False] if blocked else ["shown", 2, True]), (blocked, r)
            if blocked:   # the signal comes back: the new copies take the old ones' place, and the next small zoom opens the closer look
                await page.unroute(re.compile(r"/tiles/usgs/1[45]/")); await page.evaluate("() => { trial.close = ''; dispatchEvent(new Event('online')); }"); await until(page, f"!SFCDepth.isOld(14, {x}, {y})"); await page.wait_for_timeout(1500)
                await page.evaluate("trial.look({zoom: 2.6})"); await until(page, "trial.close"); await page.wait_for_timeout(500); r = await page.evaluate("[trial.close, trial.n, document.querySelector('#b3dSource').textContent.includes('ship sonar')]"); assert r == ["shown", 2, True], r


async def names_age_and_back(browser, base):
    """The angler's own mark isn't named over the 3-D view, a spot of ours is; old temperatures say their age while they're shown; and a page loaded again
    with the view open takes one Back, not two, to leave."""
    async with T.app(browser, base, enabled=True) as (page, _):
        await page.route("**/data/spots.json*", lambda r: r.fulfill(json={"spots": [{"id": "trial", "n": "Trial Preset", "s": "Trial Preset", "lat": 32.60, "lon": -118.61}],
            "ports": [{"n": "Test Harbor", "lat": T.LAND[0], "lon": T.LAND[1]}], "boundary": [[32.25, -119.5], [32.25, -117.2]]}))
        await page.reload(wait_until="domcontentloaded"); await until(page, "document.body.dataset.ready === '1'", 60000)
        await page.evaluate("() => { SFCDepth.get = async () => new Int16Array(258 * 258).fill(-2000); }")
        await T.tap_place(page); await page.locator("#markIt").click(); await page.locator("#sfName").fill("My Own Rock"); await page.locator("#sfSave").click()
        await until(page, "document.querySelector('#spotForm').hidden")
        titles = {}
        for name, at in (("own", [32.67, -118.61]), ("ours", [32.60, -118.61])):
            await page.evaluate("p => { document.querySelector('#readout .x')?.click(); sfcT.map.setView(p, 12, {animate: false}); }", at)
            await until(page, OPEN_AT % json.dumps(at)); await until(page, "document.querySelector('#b3dReadout')")
            head = await page.evaluate("document.querySelector('#rdName').textContent"); assert ("My Own Rock" if name == "own" else "Trial Preset") in head, (name, head)
            await page.evaluate("document.querySelector('#b3dReadout').hidden = false"); await page.locator("#b3dReadout").click(); await until(page, "document.querySelector('#b3dCanvas')")
            titles[name] = await page.evaluate("document.querySelector('#b3dPlace').textContent")
            seen = await page.evaluate("[...document.querySelectorAll('#b3dScreen *')].filter(e => !e.closest('#toast, .b3dOwn') && [...e.childNodes].some(n => n.nodeType === 3 && n.data.includes('My Own Rock'))).map(e => e.outerHTML.slice(0, 200))")
            assert not seen, (name, seen)   # (the app's own "Saved" note may still be up, and the spot itself stands on the bottom under its name: test_bottom_bank.py)
            if name == "own": await page.locator("#b3dBack").click(); await until(page, "!document.querySelector('#b3dCanvas')")
        assert "My Own" not in titles["own"] and "N" in titles["own"] and titles["ours"] == "Trial Preset", titles
        # the chart is from today: nothing to say; five days old: said over the temperatures, not over the depths
        warn = "[!document.querySelector('#b3dWarning').hidden, document.querySelector('#b3dWarning').textContent]"
        await page.locator("#b3dTemp").click(); await page.wait_for_timeout(300); fresh = await page.evaluate(warn)
        await page.clock.set_fixed_time(T.DAY + timedelta(days=5)); await page.locator("#b3dDepth").click(); await page.wait_for_timeout(300); depths = await page.evaluate(warn)
        await page.locator("#b3dTemp").click(); await page.wait_for_timeout(300); old = await page.evaluate(warn)
        assert "days old" not in fresh[1] and "days old" not in depths[1] and old[0] and "5 days old" in old[1], (fresh, depths, old)
        await page.reload(wait_until="domcontentloaded"); await until(page, "document.body.dataset.ready === '1'", 60000)
        await until(page, "!history.state?.bottom3d"); assert await page.evaluate("!document.querySelector('#b3dScreen') && location.hash") == "#map"


# Taps the pin at a place, as a finger would: the marker's own click.
OPEN_AT = """(() => { const [la, lo] = %s; let hit = null; sfcT.map.eachLayer(l => { const p = l.getLatLng?.(); if (p && l.options.interactive !== false && l.listens?.('click') && Math.abs(p.lat - la) < 1e-6 && Math.abs(p.lng - lo) < 1e-6) hit = l; });
  if (hit) { hit.fire('click', {latlng: hit.getLatLng()}); return !document.querySelector('#readout').hidden; } return false; })()"""


if __name__ == "__main__":
    sys.argv += [] if len(sys.argv) > 1 else ["--web-dir", str(Path(__file__).resolve().parent.parent / "web")]
    raise SystemExit(T.main({"every-uncertain-place": every_uncertain_place, "offshore-colors": offshore_colors, "gray-stays": gray_stays, "says-whose": says_whose, "missing-and-closed": missing_and_closed, "old-copies": old_copies, "names-age-and-back": names_age_and_back}))
