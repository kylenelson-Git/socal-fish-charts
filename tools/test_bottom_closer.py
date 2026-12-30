"""Offline screen transitions with delayed, missing and successful close surveys."""
import asyncio

from playwright.async_api import expect
from test_bottom_screen import (
    DRAWING_FIXTURE, LAYER_VIEW, app, main, tap_place, test_layer, test_screen,
)


async def prepare(page):
    await page.evaluate("""() => {
        const terrain = window.SFCBottom3D;
        const state = window.trial = {requests: [], mode: 'ok'};
        terrain.gatherDetail = async options => {
            state.requests.push(options);
            if (state.mode === 'slow') await new Promise(done => state.resume = done);
            if (state.mode === 'ineligible') throw Object.assign(new Error(), {code:'NO_SURVEY'});
            if (state.mode === 'offline') throw new Error('No tiles');
            const g = await terrain.gather({...options, nm:1.5, z:15});
            return {...g, detail:true, stored:g.d, missing:0};
        };
        testBottom.release();
    }""")
    await expect(page.locator("#b3dCanvas")).to_be_visible()
    await page.evaluate("testBottom.look({turn:70, tilt:55})")


async def views(page, count):
    for _ in range(100):
        if await page.evaluate("testBottom.calls.views.length") == count:
            return
        await asyncio.sleep(.05)
    raise AssertionError(await page.evaluate("testBottom.calls.timeline"))


async def closer(browser, base):
    async with test_screen(browser, base) as page:
        await prepare(page)
        await page.evaluate("testBottom.look({zoom:2.4})")
        await page.wait_for_timeout(200)
        assert await page.evaluate("trial.requests.length") == 0
        await expect(page.locator("#b3dSource")).to_contain_text("USGS")
        await expect(page.locator("#b3dSource")).to_contain_text("not for navigation")
        await expect(page.locator("#b3dStatus")).to_contain_text("Smooth can mean no close survey")
        state = await page.evaluate("testBottom.look()")
        assert state["turn"] == 70 and state["tilt"] == 55, state
        assert abs(state["zoom"] - .9) < .01, state
        await page.evaluate("testBottom.look({zoom:.75})")
        await views(page, 3)
        await expect(page.locator("#b3dSource")).to_have_text("NOAA depths · not for navigation")
        await page.evaluate("testBottom.look({zoom:2.4})")
        await views(page, 4)
        await page.evaluate("testBottom.look({zoom:.75})")
        await views(page, 5)
        await page.evaluate("testBottom.look({zoom:.75})")
        await views(page, 6)
        result = await page.evaluate("""() => ({
            widths:testBottom.calls.views.map(v => v.width),
            timeline:testBottom.calls.timeline,
            requests:testBottom.calls.gathers.map(v => v.nm),
        })""")
        assert result["widths"] == [4,2,4,2,4,10], result
        assert result["requests"] == [4,1.5,1.5,10], result
        alive = 0
        for op, width in result["timeline"]:
            alive += (op == 'view') - (op == 'free')
            assert alive in (0,1), result
        assert alive == 1


async def scale(browser, base):
    async with test_screen(browser, base) as page:
        await prepare(page)
        await page.evaluate("testBottom.look({zoom:2.4})")
        await views(page, 2)
        await page.evaluate("testBottom.look({zoom:8})")
        await expect(page.locator("#b3dScale")).to_contain_text("0.19 nm across")


async def unavailable(browser, base):
    async with test_screen(browser, base) as page:
        await prepare(page)
        await page.evaluate("trial.mode='ineligible'; testBottom.look({zoom:2.4})")
        await expect(page.locator("#b3dStatus")).to_have_text("No close survey here")
        await page.evaluate("trial.mode='offline'; testBottom.look({zoom:2.8})")
        await page.wait_for_timeout(800)
        assert await page.evaluate("trial.requests.length") == 2
        assert await page.evaluate("testBottom.calls.views.length") == 1
        await expect(page.locator("#b3dCanvas")).to_be_visible()
        await expect(page.locator("#b3dRetry")).to_be_hidden()


async def late(browser, base):
    async with test_screen(browser, base) as page:
        await prepare(page)
        await page.evaluate("trial.mode='slow'; testBottom.look({zoom:2.4})")
        await page.wait_for_timeout(800)
        assert await page.evaluate("trial.requests.length") == 1
        await page.evaluate("testBottom.look({zoom:1.5}); trial.resume()")
        await page.wait_for_timeout(150)
        assert await page.evaluate("trial.requests[0].signal.aborted")
        assert await page.evaluate("testBottom.calls.views.length") == 1
        await page.evaluate("testBottom.look({zoom:2.4})")
        await page.wait_for_timeout(800)
        assert await page.evaluate("trial.requests.length") == 2
        await page.evaluate("SFCBottomScreen.close('app'); trial.resume()")
        await expect(page.locator("#b3dScreen")).to_be_hidden()
        assert await page.evaluate("trial.requests[1].signal.aborted")
        assert await page.evaluate("testBottom.calls.views.length") == 1
        assert await page.evaluate("testBottom.calls.frees") == 1


async def before_frame(browser, base):
    async with test_screen(browser, base) as page:
        await prepare(page)
        await page.evaluate("trial.mode='slow'; testBottom.look({zoom:2.4})")
        await page.wait_for_timeout(800)
        # A wheel event changes the camera synchronously. The renderer only
        # signals onmove on the next frame, after a pending read can settle.
        await page.evaluate("testBottom.calls.views.at(-1).state.zoom = 1.5; trial.resume()")
        await page.wait_for_timeout(300)
        assert await page.evaluate("testBottom.calls.views.length") == 1
        assert await page.evaluate("testBottom.look().zoom") == 1.5


async def stored(browser, base):
    async with test_layer(browser, base) as page:
        await page.evaluate("""() => {
            const {grid} = layerFixture;
            grid.detail = true;
            grid.stored = new Float32Array(grid.d.length).fill(299.75);
        }""")
        await page.evaluate(LAYER_VIEW)
        note = await page.evaluate("layerView.pick(1, 1)")
        assert note["depth"] == "Depth 299.75 ft" and note["protectedArea"], note


async def held(browser, base):
    for lat, lng in [(33.36, -119.04), (32.655, -117.97)]:
        async with test_screen(browser, base) as page:
            await page.evaluate("""async ([lat,lng]) => {
                SFCBottomScreen.close('app');
                await new Promise(done => setTimeout(done, 300));   // (its Back step is taken out of the history first)
                testBottom.open(undefined, undefined, null, {lat, lng});
            }""", [lat, lng])
            await prepare(page)
            await page.evaluate("testBottom.look({zoom:2.4, x:1, y:1})")
            await expect(page.locator("#b3dStatus")).to_have_text("No close survey here")
            assert await page.evaluate("trial.requests.length") == 0


async def lifecycle(browser, base):
    """Actual WebGL swaps with invented local tiles. Keep counters rather than the views."""
    async with app(browser, base) as (page, _):
        await tap_place(page)
        await page.add_style_tag(url=base + "bottomscreen.css")
        for name in ("bottom3d.js", "bottomscreen.js", "bottomlayer.js"):
            await page.add_script_tag(url=base + name)
        await page.evaluate(DRAWING_FIXTURE)
        await page.evaluate("""() => {
            const {data} = bottomDrawingFixture;
            delete window.bottomDrawingFixture;
            const terrain = SFCBottom3D, real = terrain.view;
            const audit = window.audit = {widths:[], active:0, peak:0, lost:0};
            SFCDepth.usgsOf = (z, x, y) => [z, x, y];
            SFCDepth.isUsgs = () => true;
            SFCDepth.surveyAt = () => 'usgs';
            // A moderate slope puts the camera's optical axis on the ledge.
            const rad = Math.PI / 180, center = Math.asinh(Math.tan(32.67 * rad));
            const radius = 6378137 * Math.cos(32.67 * rad);
            data.getDepth = async (z, x, y) => {
                const a = new Int16Array(258 * 258);
                for (let j = 0; j < 258; j++) {
                    const t = (256 * y + j - .5) / (256 * 2 ** z);
                    const dy = (center - Math.PI * (1 - 2 * t)) * radius;
                    const depth = 300 + 10 * Math.tanh((dy + 15) / 30);
                    a.fill(Math.round(-4 * depth), 258 * j, 258 * (j + 1));
                }
                return a;
            };
            terrain.view = (canvas, options) => {
                audit.peak = Math.max(audit.peak, ++audit.active);
                const view = real(canvas, options);
                const width = (options.w - 1) * options.mx / 1852;
                audit.widths.push(Math.round(width * 10) / 10);
                audit.look = view.look;
                audit.middle = () => {
                    const hit = view.pick(canvas.clientWidth / 2, canvas.clientHeight / 2);
                    const north = Math.asinh(Math.tan(options.lat1 * rad));
                    return (center - north) * radius + hit.y * options.my;
                };
                return {...view, free() {
                    view.free();
                    if (canvas.getContext('webgl').isContextLost()) audit.lost++;
                    audit.active--;
                    audit.look = audit.middle = null;
                }};
            };
            SFCBottomScreen.open({
                latlng: {lat: 32.67, lng: -118.61}, name: "Trial Bank",
                returnFocus: document.querySelector('#markIt'),
                host: {openCredits() {}, showGoTo() {}, formatPosition: () => "Trial Bank"},
                data,
            });
        }""")
        await expect(page.locator("#b3dCanvas")).to_be_visible(timeout=15000)
        before = await page.evaluate("audit.look({zoom:2.4,turn:0,tilt:34}); audit.middle()")
        for _ in range(150):
            if await page.evaluate("audit.widths.length === 2"): break
            await page.wait_for_timeout(100)
        await expect(page.locator("#b3dStatus")).to_contain_text("Smooth can mean")
        after = await page.evaluate("audit.middle()")
        departing = await page.evaluate("audit.look({zoom:.5}); audit.middle()")
        for _ in range(150):
            if await page.evaluate("audit.widths.length === 3"): break
            await page.wait_for_timeout(100)
        returned = await page.evaluate("audit.middle()")
        await page.locator("#b3dBack").click()
        await expect(page.locator("#b3dCanvas")).to_have_count(0)
        state = await page.evaluate("audit")
        assert state["peak"] == 1 and state["active"] == 0, state
        assert state["lost"] == 3 and state["look"] is None, state
        assert state["widths"] == [4, 1.5, 4], state
        assert abs(after - before) < 1, (before, after)
        assert abs(returned - departing) < 1, (departing, returned)


if __name__ == "__main__":
    raise SystemExit(main({
        "closer": closer, "unavailable": unavailable, "late": late, "stored": stored,
        "held": held, "scale": scale, "lifecycle": lifecycle, "before-frame": before_frame,
    }))
