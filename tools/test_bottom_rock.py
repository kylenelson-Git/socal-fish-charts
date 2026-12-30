"""Rock and sand in the 3-D view (spec: "Better maps than the rivals", part 5, "Rock and sand in 3-D", Kyle, Dec 29, 2026): the Rock button colors the bottom from the
state's seafloor map, says what a tap is on, and never shows sand because a file is missing. The ground and its rock are invented, but for the last test, which reads the state's own tiles.
    python3 tools/run_gate.py --only test_bottom_rock.py"""
import json, math
from pathlib import Path
from PIL import Image
import test_bottom_screen as T
from test_bottom_bank import opened, drawn, SKINS
from test_bottom_boat import boat
from test_bottom_join import until

FLAT = "(dx, dy) => 300 + dy * .02"
KINDS = "(dx, dy) => dy > 1200 ? 255 : dx < 0 ? 100 : dx < 300 ? 30 : 0"   # rock to the west, patchy just east of the place, then sand; no map in the north
SPOTS = {"rock": (-700, -300), "patchy": (150, -300), "sand": (900, -300), "none": (-700, 1800), "none east": (900, 1800)}
RGB = "() => { const p = trial.o.skin.data, w = trial.o.w; return Object.fromEntries(Object.entries(%s).map(([k, [dx, dy]]) => { const [x, y] = trial.at(dx, dy).map(Math.round); let s = [0, 0, 0], n = 0; for (let j = -6; j < 7; j++) for (let i = -6; i < 7; i++) { n++; for (let c = 0; c < 3; c++) s[c] += p[4 * ((y + j) * w + x + i) + c]; } return [k, s.map(v => v / n)]; })); }" % json.dumps(SPOTS)
PRESSED = "() => ['Depth', 'Temp', 'Rock', 'Current'].filter(k => document.querySelector('#b3d' + k)?.getAttribute('aria-pressed') === 'true')"
KEY = "#b3dKey"
async def says(page, q): return await page.evaluate("q => { const e = document.querySelector(q); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : null; }", q)
lum = lambda c: .3 * c[0] + .59 * c[1] + .11 * c[2]
warm = lambda c: c[0] - c[2]
async def rock_on(page): await page.locator("#b3dRock").click(); await until(page, "document.querySelector('#b3dKey').textContent.includes('Sand or mud') && document.querySelector('#b3dKey').checkVisibility()"); await page.wait_for_timeout(300)
async def tap(page, dx, dy):
    x, y = await page.evaluate("([a, b]) => { const q = trial.view.at(...trial.at(a, b)); return [q.x, q.y]; }", [dx, dy]); await page.touchscreen.tap(x, y); await page.wait_for_timeout(150); return await says(page, "#b3dPick")


async def the_button(browser, base):
    async with opened(browser, base, FLAT) as page:   # the app has no rock map: no button
        await drawn(page); assert not await page.locator("#b3dRock").is_visible()
    async with opened(browser, base, FLAT, rock=KINDS) as page:
        await drawn(page); await page.evaluate(SKINS); assert await page.locator("#b3dRock").is_visible() and await page.evaluate(PRESSED) == ["Depth", "Current"]
        assert await page.evaluate("trial.rocks") == [], "nothing is asked for before the tap"
        n = await page.evaluate("trial.asked.length"); await rock_on(page); assert await page.evaluate(PRESSED) == ["Rock", "Current"]
        asked = await page.evaluate("trial.rocks"); size = await page.evaluate("[trial.o.h, trial.o.w]"); assert len(asked) == 1 and asked[0] == [*size, 14], asked
        assert await page.evaluate("trial.asked.length") == n, "no depths are loaded for it"
        c = await page.evaluate(RGB); assert warm(c["rock"]) > 100 and lum(c["sand"]) > 1.5 * lum(c["rock"]), ("rock is rust, and darker than sand", c)
        assert lum(c["rock"]) < lum(c["patchy"]) < lum(c["sand"]) and all(c[k][2] >= c[k][0] for k in ("none", "none east")), ("in between, and gray", c)
        key = await says(page, KEY); assert key.split() == "Rock Sand or mud Not mapped".split(), key
        assert "Rock: Test state map" in await says(page, ".b3dFoot"), await says(page, ".b3dFoot")
        await page.locator("#b3dTemp").click(); await page.wait_for_timeout(300); assert await page.evaluate(PRESSED) == ["Temp", "Current"] and "Rock" not in await says(page, KEY) + await says(page, ".b3dFoot")
        await page.locator("#b3dDepth").click(); await page.wait_for_timeout(300); d = await page.evaluate(RGB); assert all(abs(a - b) < 12 for a, b in zip(d["rock"], d["sand"])) and await page.locator(KEY).is_hidden(), d
        await rock_on(page); assert len(await page.evaluate("trial.rocks")) == 1, "it's kept"
        # one picture of what the view shows: the lines, the high spots and the current stay
        assert await page.locator("#b3dFlow").is_visible() and await page.evaluate("document.querySelectorAll('#b3dLabels .b3dNum').length") > 2


async def a_tap(browser, base):
    async with opened(browser, base, FLAT, rock=KINDS, own=False) as page:
        await drawn(page); words = await tap(page, -500, -200); assert "ft" in words and "state" not in words, words
        await rock_on(page); words = await says(page, "#b3dPick"); assert "Rock on the state’s map" in words, ("the place that was tapped is told again", words)
        for dx, dy, said in ((-500, -200, "Rock on the state’s map"), (150, -200, "Patchy rock on the state’s map"), (600, -200, "Sand or mud on the state’s map")):
            words = await tap(page, dx, dy); assert words.endswith(said) and " ft" in words, (said, words)
        words = await tap(page, 0, 1400); assert "state" not in words and " ft" in words, words
        await tap(page, -500, -200); await page.locator("#b3dDepth").click(); await page.wait_for_timeout(300); assert "state" not in await says(page, "#b3dPick")


async def no_signal(browser, base):
    # a rock picture that can't be had: back to Depth, it says so, and the button tries again. Never sand.
    async with opened(browser, base, FLAT, rock=KINDS, rockFail=True) as page:
        await drawn(page); await page.evaluate(SKINS); before = await page.evaluate("Array.from(trial.o.skin.data.slice(0, 4000))"); await page.locator("#b3dRock").click()
        await until(page, "document.querySelector('#b3dStatus').checkVisibility() && document.querySelector('#b3dStatus').textContent.includes('rock map')"); assert await says(page, "#b3dStatus") == "Couldn’t load the rock map. Tap Rock to try again."
        assert await page.evaluate(PRESSED) == ["Depth", "Current"] and await page.locator(KEY).is_hidden() and await page.evaluate("Array.from(trial.o.skin.data.slice(0, 4000))") == before
        await page.evaluate("() => { trial.rockFail = false; }"); await rock_on(page); assert await page.evaluate(PRESSED) == ["Rock", "Current"] and await says(page, "#b3dStatus") is None, "the words go once it's here"
    # it takes its time: it says it's loading, the depths stay meanwhile, and Depth takes it back
    async with opened(browser, base, FLAT, rock=KINDS) as page:
        await drawn(page); await page.evaluate(SKINS); await page.evaluate("() => { trial.rockWait = new Promise(r => { trial.go = r; }); }"); await page.locator("#b3dRock").click(); await page.wait_for_timeout(200)
        assert await says(page, "#b3dStatus") == "Loading the rock map…" and await page.locator(KEY).is_hidden(); c = await page.evaluate(RGB); assert abs(lum(c["rock"]) - lum(c["sand"])) < 12, c
        await page.locator("#b3dDepth").click(); await page.wait_for_timeout(100); assert await says(page, "#b3dStatus") is None and await page.evaluate(PRESSED) == ["Depth", "Current"]
        await page.evaluate("() => { trial.go(); trial.rockWait = null; }"); await page.wait_for_timeout(500); c = await page.evaluate(RGB); assert abs(lum(c["rock"]) - lum(c["sand"])) < 12 and await page.evaluate(PRESSED) == ["Depth", "Current"], "a late one doesn't change the view"


async def other_squares(browser, base):
    async with opened(browser, base, FLAT, rock=KINDS) as page:
        await drawn(page); await rock_on(page); await page.evaluate("trial.view.look({zoom: .1})"); await drawn(page, 2); await page.evaluate(SKINS)
        assert await page.evaluate(PRESSED) == ["Rock", "Current"] and "Sand or mud" in await says(page, KEY); r = await page.evaluate("[trial.rocks, trial.o.w, trial.seen[1].z]"); assert len(r[0]) == 2 and r[0][1][1:] == [r[1], r[2]], r
        c = await page.evaluate("() => { const p = trial.o.skin.data, w = trial.o.w, at = (dx, dy) => { const [x, y] = trial.at(dx, dy).map(Math.round), i = 4 * (y * w + x); return [...p.slice(i, i + 3)]; }; return [at(-3000, -3000), at(3000, -3000)]; }"); assert lum(c[1]) > 1.4 * lum(c[0]), c
        await page.evaluate("trial.view.look({zoom: 4})"); await drawn(page, 3); assert len(await page.evaluate("trial.rocks")) == 2 and "Sand or mud" in await says(page, KEY), "this one was held"
        await page.evaluate("trial.view.look({zoom: 3})"); await drawn(page, 4); r = await page.evaluate("[trial.rocks.at(-1)[2], trial.seen.at(-1).z]"); assert r == [15, 15] and "Sand or mud" in await says(page, KEY), ("the closest look asks at its own zoom", r)
    # rock that hangs doesn't hold the wider square back: depths first, the rock when it's here
    async with opened(browser, base, FLAT, rock=KINDS) as page:
        await drawn(page); await rock_on(page); await page.evaluate("() => { trial.rockWait = new Promise(r => { trial.go = r; }); trial.view.look({zoom: .1}); }"); await drawn(page, 2)
        assert await says(page, "#b3dStatus") == "Loading the rock map…" and await page.locator(KEY).is_hidden(); await page.evaluate("() => { trial.go(); trial.rockWait = null; }"); await until(page, "document.querySelector('#b3dKey').checkVisibility()")
        assert await says(page, "#b3dStatus") is None and await page.evaluate(PRESSED) == ["Rock", "Current"]


async def nothing_mapped(browser, base):
    async with opened(browser, base, FLAT, rock="() => 255") as page:
        await drawn(page); await page.evaluate(SKINS); await page.locator("#b3dRock").click(); await until(page, "document.querySelector('#b3dKey').checkVisibility()")
        words = await says(page, KEY); assert words == "The state hasn’t mapped rock and sand here", words; assert "Rock" not in await says(page, ".b3dFoot"); c = await page.evaluate(RGB); assert all(q[2] >= q[0] for q in c.values()), ('gray', c)
    # no rock at all, but mapped: that's said by the color, not as missing
    async with opened(browser, base, FLAT, rock="() => 0") as page: await drawn(page); await rock_on(page); assert "hasn’t" not in await says(page, KEY)


async def uncertain_stays(browser, base):
    async with opened(browser, base, FLAT, rock="() => 100", doubt=[[32.664, -118.606, 32.676, -118.594]]) as page:
        await drawn(page); await page.evaluate(SKINS); await rock_on(page)
        c = await page.evaluate("() => { const p = trial.o.skin.data, w = trial.o.w, [x0, y0] = trial.at(700, -100).map(Math.round), out = new Set(); for (let j = 0; j < 40; j++) for (let i = 0; i < 40; i++) { const k = 4 * ((y0 + j) * w + x0 + i); out.add(Math.abs(p[k] - p[k + 2]) < 25); } return [...out]; }"); assert c == [True], ("gray stripes, no rock", c)
        words = await tap(page, 700, -100); assert words.startswith("Depth uncertain") and words.endswith("Rock on the state’s map"), words


async def after_a_turn(browser, base):
    # a place that was tapped stays that place: turned to its side while the rock loads, an uncertain depth never becomes a number
    async with opened(browser, base, FLAT, rock=KINDS, doubt=[[32.664, -118.606, 32.676, -118.594]]) as page:
        await drawn(page); await page.evaluate("() => { trial.told = []; for (const k of ['pick', 'about']) { const real = trial.mounted[k]; trial.mounted[k] = (...a) => { const hit = real(...a); trial.told.push([k, hit.at.x, hit.at.y]); return hit; }; } }")
        words = await tap(page, 700, -100); assert words.startswith("Depth uncertain"), words
        await page.evaluate("() => { trial.rockWait = new Promise(r => { trial.go = r; }); }"); await page.locator("#b3dRock").click(); await page.wait_for_timeout(200); await page.set_viewport_size({"width": 844, "height": 390}); await page.wait_for_timeout(500)
        await page.evaluate("() => { trial.go(); trial.rockWait = null; }"); await until(page, "document.querySelector('#b3dKey').checkVisibility()"); await page.wait_for_timeout(300); words = await says(page, "#b3dPick"); assert words.startswith("Depth uncertain") and words.endswith("Sand or mud on the state’s map"), words
        told = await page.evaluate("trial.told"); assert told[0][0] == "pick" and len(told) > 1 and all(q == ["about", *told[0][1:]] for q in told[1:]), ("the very same place, not another in the same stripes", told)


async def missing_stays_said(browser, base):
    # some depths are missing: that stays said while the rock loads, when it can't be had, and once it's here
    async with opened(browser, base, FLAT, rock=KINDS, rockFail=True, hole=1) as page:
        await drawn(page); missing = "Some depths are missing."; assert await says(page, "#b3dStatus") == missing
        await page.evaluate("() => { trial.rockWait = new Promise(r => { trial.go = r; }); }"); await page.locator("#b3dRock").click(); await page.wait_for_timeout(200); assert await says(page, "#b3dStatus") == missing + " Loading the rock map…", await says(page, "#b3dStatus")
        await page.evaluate("() => { trial.go(); trial.rockWait = null; }"); await until(page, "document.querySelector('#b3dStatus').textContent.includes('Couldn’t')"); assert await says(page, "#b3dStatus") == missing + " Couldn’t load the rock map. Tap Rock to try again."
        await page.evaluate("() => { trial.rockFail = false; }"); await rock_on(page); assert await says(page, "#b3dStatus") == missing; await page.locator("#b3dDepth").click(); await page.wait_for_timeout(200); assert await says(page, "#b3dStatus") == missing


async def the_maps_edge(browser, base):
    # a tap between a mapped sample and one that isn't: nothing is said about rock, whichever is nearer
    async with opened(browser, base, FLAT, rock="(dx, dy) => dx > 0 ? 255 : 0", own=False) as page:
        await drawn(page); await rock_on(page); r = await page.evaluate("""() => { const o = trial.o, [x0, y0] = trial.at(0, -200), y = Math.round(y0), edge = Math.floor(x0), real = trial.view.pick, out = [];
            const say = x => { trial.view.pick = () => ({x, y}); const hit = trial.mounted.pick(1, 1); trial.view.pick = real; return hit.rock; }; return [say(edge - 1), say(edge + .2), say(edge + .8), say(edge + 2)]; }""")
        assert r == ["Sand or mud on the state’s map", "", "", ""], r


async def fits(browser, base):
    for size in ((320, 568), (375, 667), (390, 844), (844, 390)):
        async with opened(browser, base, FLAT, rock=KINDS, viewport=size, boat=boat(), atBoat=True) as page:
            await drawn(page); await rock_on(page); bad = await page.evaluate("""() => { const out = [], box = e => e.getBoundingClientRect(), row = [...document.querySelectorAll('.b3dControls button')].filter(e => e.checkVisibility()).map(box);
                if (row.length !== 5) out.push(row.length);
                for (const r of row) if (r.left < 0 || r.right > innerWidth + .5 || r.width < 44 || r.height < 44) out.push(['button', r.left, r.right, r.height]);
                if (new Set(row.map(r => Math.round(r.top + r.height / 2))).size > 1) out.push('two rows');
                row.forEach((a, i) => { const b = row[i + 1]; if (b && a.right > b.left + .5) out.push('overlap'); });
                for (const e of document.querySelectorAll('.b3dControls button, #b3dKey, #b3dKey span, .b3dFoot > *')) if (e.checkVisibility() && (e.scrollWidth > e.clientWidth + 1 && e.clientWidth || box(e).right > innerWidth + .5 || box(e).left < 0)) out.push(['cut', e.id || e.textContent, e.scrollWidth, e.clientWidth]);
                const key = box(document.querySelector('#b3dKey')); if (key.height > 34) out.push(['key on two lines', key.height]); if (box(document.querySelector('.b3dFoot')).bottom > innerHeight + .5) out.push('foot off screen');
                const free = box(document.querySelector('.b3dBottom')).top - box(document.querySelector('.b3dTop')).bottom; if (innerHeight > 500 && free < innerHeight * .3) out.push(['little of the bottom left', free]); return out; }""")
            assert not bad, (size, bad)


async def the_states_own(browser, base):
    # the app reads its own rock tiles: their list first, only those that hold rock, and exactly what they say
    web = Path(__file__).resolve().parent.parent / "web"; meta = json.loads((web / "data/rock.json").read_text()); lat, lng, z = 32.69, -117.262, 14; n = 256 * 2 ** z
    px = lambda la, lo: ((lo + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(la))) / math.pi) / 2 * n); has = {tuple(q) for q in meta["t"]["14"]}; listed = {(int(k), *q) for k, v in meta["t"].items() for q in v}
    def truth(la, lo):
        x, y = px(la, lo); tile = (int(x) // 256, int(y) // 256)
        return round([0, 60, 80, 100, 120, 138, 154, 168, 180].index(Image.open(web / f"tiles/rock/14/{tile[0]}/{tile[1]}.png").convert("RGBA").getpixel((int(x) % 256, int(y) % 256))[3]) * 12.5 + .01) if tile in has else 0
    async with T.app(browser, base, enabled=True) as (page, requests):
        async def rock(r): await r.fulfill(path=web / "data/rock.json")
        await page.route("**/data/rock.json", rock); await page.reload(wait_until="domcontentloaded"); await until(page, "document.body.dataset.ready === '1'", 60000); await page.wait_for_timeout(500)
        await page.evaluate("() => { SFCDepth.get = async () => new Int16Array(258 * 258).fill(-100); }"); await T.tap_place(page, [lat, lng]); del requests[:]
        await page.evaluate("document.querySelector('#b3dReadout').hidden = false"); await page.locator("#b3dReadout").click(); await until(page, "document.querySelector('#b3dCanvas') && !document.querySelector('#b3dScale').hidden"); assert not [q for q in requests if "/tiles/rock/" in q], "none before the tap"
        await rock_on(page); asked = [tuple(int(k) for k in q.rsplit(".", 1)[0].split("/")[-3:]) for q in requests if "/tiles/rock/" in q]; assert 4 < len(asked) <= 25 and len(asked) == len(set(asked)) and set(asked) <= listed and len({q[0] for q in asked}) == 1, asked
        assert "Fish and Wildlife" in await says(page, ".b3dFoot")
        lats, lngs = [lat + (i - 20) * .0006 for i in range(41)], [lng + (i - 20) * .0006 for i in range(41)]
        got = await page.evaluate("async ([a, b]) => Array.from(await sfcT.bottomRock(a, b, 14))", [lats, lngs]); want = [truth(a, b) for a in lats for b in lngs]
        off = [(g, w) for g, w in zip(got, want) if g != 255 and abs(g - w) > 1]; assert not off and sum(w > 50 for w in want) > 200 and got.count(255) < 400, (len(off), off[:5], got.count(255))
        assert await page.evaluate("async ([a, b]) => Array.from(await sfcT.bottomRock(a, b, 15))", [lats, lngs]) == got, "no finer tiles than the state's"
        far = await page.evaluate("async () => Array.from(await sfcT.bottomRock([32.67], [-118.9, -119.1], 14))"); assert far == [255, 255], ("the outer banks have no map", far)
        async def lost(r): await r.abort()
        await page.route("**/tiles/rock/**", lost); assert await page.evaluate("async ([a, b]) => { try { await sfcT.bottomRock([a, a + .03], [b, b - .001], 12); return 'sand'; } catch { return 'said'; } }", [lat, lng]) == "said", "a tile that's lost is never sand"


if __name__ == "__main__":
    raise SystemExit(T.main({"01-the-button": the_button, "02-a-tap": a_tap, "03-no-signal": no_signal, "04-other-squares": other_squares, "05-nothing-mapped": nothing_mapped, "06-uncertain-stays": uncertain_stays, "07-fits": fits, "08-the-states-own": the_states_own, "09-after-a-turn": after_a_turn, "10-missing-stays-said": missing_stays_said, "11-the-maps-edge": the_maps_edge}))
