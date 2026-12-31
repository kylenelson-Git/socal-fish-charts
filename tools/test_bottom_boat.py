"""The boat live in the 3-D view (spec: "Better maps than the rivals", part 5, "The boat live in 3-D", Kyle, Dec 29, 2026): the boat over its own place on the bottom,
the drift planner's own line on the ground, what comes next in words and as a depth profile, and what's said when something is missing. Every boat and bottom here is invented.
    python3 tools/run_gate.py --only test_bottom_boat.py"""
import json, math, re, time
from contextlib import asynccontextmanager
import test_bottom_screen as T
import test_drift_planner as P
from test_bottom_bank import opened, drawn, LABELS
from test_bottom_join import until

LAT, LNG, R = 32.67, -118.61, 6378137
def ll(dx, dy): return {"lat": LAT + math.degrees(dy / R), "lng": LNG + math.degrees(dx / R / math.cos(math.radians(LAT)))}   # meters east and north of the trial bank
def boat(dx=0, dy=0, **more): return {**ll(dx, dy), "cog": None, "old": False, "say": "", **more}
def drift(dx=0, dy=0, vx=0, vy=-.45, end=15, bad=lambda t: False, **more):   # m/s east and north
    at = lambda t, side=0: ll(dx + vx * t * 60 + side * -vy / math.hypot(vx, vy), dy + vy * t * 60 + side * vx / math.hypot(vx, vy)); n = 120
    line = [{**at(end * i / n), "t": end * i / n, "bad": bad(end * i / n)} for i in range(n + 1)]; wide = lambda t: 9 + 2.7 * t
    return {"st": "drift", "dim": False, "kn": math.hypot(vx, vy) / .514444, "way": "S", "to": math.degrees(math.atan2(vx, vy)) % 360, "min": 6.4, "past": [{**at(-m), "t": -m} for m in (6, 5, 4, 3, 2, 1)], "line": line, "end": end,
        "fan": {"left": [at(end * i / 20, wide(end * i / 20)) for i in range(21)], "right": [at(end * i / 20, -wide(end * i / 20)) for i in range(21)]}, "red": [], "notes": [], "words": "", **more}
SLOPE = "(dx, dy) => 500 - dy * .2"   # deeper to the south: 65.6 ft for every 328 ft
TEXT = "s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.textContent.replace(/\\s+/g, ' ').trim() : null; }"
async def says(page, q): return await page.evaluate(TEXT, q)
async def put(page, **now): await page.evaluate("o => { Object.assign(trial, o); }", now); await page.wait_for_timeout(1200)
PATHS = "() => Object.fromEntries([...document.querySelectorAll('#b3dOverlay .b3dCourse')].map(e => [e.classList[1].slice(3).toLowerCase(), {d: e.getAttribute('d') || '', o: +(e.getAttribute('opacity') || 1), f: e.getAttribute('fill'), t: e.getAttribute('transform')}]))"
points = lambda d: [tuple(map(float, q)) for q in re.findall(r"[ML]([-\d.]+) ([-\d.]+)", d)]


async def over_its_place(browser, base):
    """A boat without a drift: over its own place, its depth, nothing else; a dot when it isn't moving, else the way it moves."""
    async with opened(browser, base, SLOPE, boat=boat(200, 300)) as page:
        await drawn(page); q = await page.evaluate("trial.view.at(...trial.at(200, 300))"); p = await page.evaluate(PATHS)
        x, y = points(p["mast"]["d"])[0]; assert abs(x - q["x"]) < .2 and abs(y - q["y"]) < .2, (q, p["mast"])
        assert p["boat"]["d"].startswith("M-9 0a9") and p["boat"]["f"] == "#ff7a1a" and not any(p[k]["d"] for k in ("ahead", "wake", "fan", "tick", "closed")), p
        feet = await page.evaluate("Math.round(trial.o.d[(([x, y]) => Math.round(y) * trial.o.w + Math.round(x))(trial.at(200, 300))])"); got = await says(page, "#b3dTrip")
        assert (m := re.fullmatch(r"Under the boat (\d+) ft", got)) and abs(int(m[1]) - feet) <= 4 and abs(feet - 440) <= 4, (got, feet)
        assert await page.locator("#b3dPin").is_visible() and await page.locator("#b3dBoat").is_hidden()
        # turned as it moves, on the ground as it lies in the view: north is up when the view looks north
        for cog, turn, want in ((0, 0, 0), (90, 0, 90), (90, 90, 0), (180, 30, 150)):
            await page.evaluate("t => trial.view.look({turn: t})", turn); await put(page, boat=boat(200, 300, cog=cog)); p = await page.evaluate(PATHS); a = float(re.search(r"rotate\(([-\d.]+)\)", p["boat"]["t"])[1])
            assert p["boat"]["d"].startswith("M0 -17") and abs((a - want + 180) % 360 - 180) < 14, (cog, turn, a)
    # no boat known: nothing of it, anywhere
    async with opened(browser, base, SLOPE) as page:
        await drawn(page); await page.wait_for_timeout(1200); p = await page.evaluate(PATHS); assert not any(v["d"] for v in p.values()) and await says(page, "#b3dTrip") is None and await page.locator("#b3dBoat").is_hidden(), p


async def the_planners_line(browser, base):
    async with opened(browser, base, SLOPE, boat=boat(), drift=drift()) as page:
        await drawn(page); await page.wait_for_timeout(300); p = await page.evaluate(PATHS); want = await page.evaluate("trial.drift.line.map(q => { const o = trial.o, m = l => Math.asinh(Math.tan(l * Math.PI / 180)); const a = trial.view.at((q.lng - o.lon0) * (o.w - 1) / (o.lon1 - o.lon0), (m(o.lat1) - m(q.lat)) * (o.h - 1) / (m(o.lat1) - m(o.lat0))); return [a.x, a.y]; })")
        got = points(p["ahead"]["d"]); assert len(got) == len(want) == 121 and max(math.dist(a, b) for a, b in zip(got, want)) < .2, (len(got), got[:3], want[:3])
        assert len(points(p["wake"]["d"])) == 7 and p["fan"]["d"].count("L") == 41 and p["fan"]["d"].endswith("Z") and not p["closed"]["d"] and p["ahead"]["o"] == 1, p
        ticks = [q["t"] for q in await page.evaluate(LABELS, "b3dTick")]; assert len(points(p["tick"]["d"])) == 3 and [t.split(" · ")[0] for t in ticks] == ["5 min", "10 min", "15 min"], ticks
        for t, w in zip(ticks, (527, 554, 581)): assert abs(int(re.search(r"· (\d+) ft", t)[1]) - w) <= 2, ticks   # .2 ft deeper a meter, 135 m in 5 minutes
        assert await says(page, "#b3dUnder") == "Under the boat 500 ft" and await says(page, "#b3dDrifting") == "· drifting 0.9 kn S"
        assert re.fullmatch(r"Deeper all the way: 8[012] ft deeper in 15 min", await says(page, "#b3dNext")), await says(page, "#b3dNext")
        assert await says(page, "#b3dBasis") == "Line from your GPS, last 6 min" and await page.locator("#b3dAlong").is_visible() and "now" in await page.locator("#b3dAlong").text_content()
        whole = await says(page, "#b3dTrip"); assert not re.search(r"\b(fish|bite|best|good|safe|go)\b", whole, re.I), whole
        # it stays on its ground as the view turns
        await page.evaluate("() => { trial.view.look({turn: 70}); return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); }"); q = await page.evaluate("trial.view.at(...trial.at(0, 0))"); x, y = points((await page.evaluate(PATHS))["mast"]["d"])[0]
        assert abs(x - q["x"]) < .2 and abs(y - q["y"]) < .2, (x, y, q)


async def whats_next(browser, base):
    """In words, from the depths along the line. Swings under 6 ft, or 2% of the depth, aren't told."""
    async with T.app(browser, base) as (page, _):
        await page.add_script_tag(url=base + "bottomlayer.js")
        say = lambda f, gray="false": page.evaluate("([f, g]) => { f = eval(f); g = eval(g); return SFCBottomLayer.whatNext(Array.from({length: 121}, (_, i) => ({t: i / 8, feet: f(i / 8), uncertain: g}))); }", [f, gray])
        for f, gray, want in (("t => 380 + 10 * t", "false", "Deeper all the way: 150 ft deeper in 15 min"), ("t => 200 - 6 * t", "false", "Shallower all the way: 90 ft shallower in 15 min"),
            ("t => t < 8 ? 1382 - 12 * t : 1286 + 40 * (t - 8)", "false", "Rises to 1,286 ft in 8 min, drops 280 ft by 15 min"), ("t => t < 4 ? 100 + 10 * t : 140 - 5 * (t - 4)", "false", "Drops to 140 ft in 4 min, rises 55 ft by 15 min"),
            ("t => 60 + 2 * Math.sin(t)", "false", "Little change in the next 15 min"), ("t => 1500 + t", "false", "Little change in the next 15 min"), ("t => t < 5 ? 300 + 20 * t : 400", "false", "Drops to 400 ft in 5 min, then little change"),
            # what isn't known is said, never filled in, and never called "all the way"
            ("t => t < 6 ? 300 + 20 * t : null", "true", "Drops to 418 ft in 6 min. Depth uncertain after 6 min"), ("t => t < 7 ? 300 : null", "false", "Little change in the next 7 min. No depths after 7 min"),
            ("t => null", "true", "Depth uncertain from here"), ("t => t < .5 ? 100 : null", "false", "No depths from here"), ("t => t < 3 ? 300 - 10 * t : t < 6 ? 270 + 10 * (t - 3) : Math.max(140, 300 - 32 * (t - 6))", "false", "Rises to 270 ft in 3 min, later rises to 140 ft by 11 min"),
            ("t => t > 5 && t < 6 ? null : 300 + 10 * t", "true", "Drops to 350 ft in 5 min. Depth uncertain after 5 min")):
            got = await say(f, gray); assert got == want, (f, got)
        assert await page.evaluate("SFCBottomLayer.whatNext(Array.from({length: 121}, (_, i) => ({t: i / 8, feet: i < 64 ? 300 : null, inside: i < 64})))") == "Little change in the next 8 min. The line leaves this view after 8 min"
        assert await page.evaluate("SFCBottomLayer.whatNext([])") == ""


async def uncertain_ground(browser, base):
    """Gray stripes under the line: no depth there, the profile is open, and the words stop at it."""
    async with opened(browser, base, SLOPE, boat=boat(), drift=drift(), doubt=[[ll(0, -330)["lat"], LNG - .01, ll(0, -230)["lat"], LNG + .01]]) as page:
        await drawn(page); await page.wait_for_timeout(300); nxt = await says(page, "#b3dNext"); assert re.fullmatch(r"Drops to 54\d ft in \d min\. Depth uncertain after [89] min", nxt), nxt
        ticks = [q["t"] for q in await page.evaluate(LABELS, "b3dTick")]; assert "10 min" in ticks and any(t.startswith("15 min ·") for t in ticks), ticks
        assert await page.evaluate("document.querySelectorAll('#b3dAlong path[stroke=\"#fff\"]').length") == 2, "two stretches, open between them"
    async with opened(browser, base, SLOPE, boat=boat(), drift=drift(), doubt=[[ll(0, -60)["lat"], LNG - .01, ll(0, 60)["lat"], LNG + .01]]) as page:
        await drawn(page); await page.wait_for_timeout(300); assert await says(page, "#b3dUnder") == "Depth uncertain under the boat" and await says(page, "#b3dNext") == "Depth uncertain from here"
    # the square's edge isn't the end of the depths: past it nothing is said to be missing
    async with opened(browser, base, SLOPE, boat=boat(0, -3400), drift=drift(0, -3400)) as page:
        await drawn(page); await page.wait_for_timeout(300); nxt = await says(page, "#b3dNext"); assert re.fullmatch(r"Drops to 1,2\d\d ft in (10|11) min\. The line leaves this view after 1[01] min", nxt), nxt
    # one false sounding is no change of the bottom
    async with opened(browser, base, "(dx, dy) => Math.hypot(dx - 1.3, dy + 203.4) < 4 ? 120 : 500", boat=boat(), drift=drift()) as page:
        await drawn(page); await page.wait_for_timeout(300); nxt = await says(page, "#b3dNext"); assert nxt == "Little change in the next 15 min", nxt


async def closed_water(browser, base):
    red = "The boat enters Trial Rock SMR in about 6 min: No fishing of any kind."; note = "It could also drift into Trial Cove SMCA at about 12 min: Hook and line for some fish."
    async with opened(browser, base, SLOPE, boat=boat(), drift=drift(bad=lambda t: t >= 6, red=[red], notes=[note])) as page:
        await drawn(page); await page.wait_for_timeout(300); p = await page.evaluate(PATHS); got = points(p["closed"]["d"]); line = points(p["ahead"]["d"]); assert len(got) == 73 and got == line[48:], (len(got), len(line))
        whole = await page.evaluate("document.querySelector('#b3dFacts').innerText"); assert whole.strip().startswith(red) and note in whole, whole
        assert await page.locator("#b3dTripRed").get_attribute("role") == "status" and await page.evaluate("document.querySelectorAll('#b3dAlong path[stroke=\"#ff3b30\"]').length") == 1
        # said wherever the boat is and whatever else is read: a tapped place, another square, a next pass being set up. A new one is in sight at once
        lit = "(q => { const e = document.querySelector(q), a = e.getBoundingClientRect(); return [e.textContent, e.scrollTop, a.height > 0 && a.bottom <= innerHeight && a.top >= 0 && e.scrollHeight <= e.clientHeight + 1]; })('#b3dTripRed')"
        await page.touchscreen.tap(195, 330); await page.wait_for_timeout(200); assert await says(page, "#b3dPick") and await page.evaluate(lit) == [red, 0, True]
        await put(page, boat=boat(9000, 0), drift=drift(9000, 0, red=[red], notes=[note])); assert await page.evaluate(lit) == [red, 0, True] and await says(page, "#b3dTripNotes") == note
        inside = "The boat is inside Trial Rock SMR: No fishing of any kind."; await put(page, boat=boat(), drift={"st": "engine", "dim": False, "past": [], "line": [], "red": [inside], "notes": [], "words": ""}); assert await page.evaluate(lit) == [inside, 0, True] and not (await page.evaluate(PATHS))["ahead"]["d"]
        await put(page, boat=boat(), drift=drift(bad=lambda t: t >= 6, red=[red], notes=[note]))
        # a corner crossed between two points still shows, also while the view turns
        await put(page, drift=drift(bad=lambda t: abs(t - 7.125) < .01, red=[red])); assert "h.01" in (await page.evaluate(PATHS))["closed"]["d"]
        d = await page.evaluate("() => { trial.view.look({turn: 33}); return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(document.querySelector('#b3dOverlay .b3dClosed').getAttribute('d'))))); }"); assert "h.01" in d, d


async def nothing_to_go_by(browser, base):
    old = "This position is 3 minutes old."; lost = "Lost the boat: no GPS for over a minute, so the line has stopped moving."
    async with opened(browser, base, SLOPE, boat=boat(cog=180), drift=drift()) as page:
        await drawn(page); await put(page, boat=boat(old=True, say=old), drift=drift(st="lost", dim=True, words=lost)); p = await page.evaluate(PATHS)
        assert p["boat"]["f"] != "#ff7a1a" and p["ahead"]["d"] and p["ahead"]["o"] < .5 and p["boat"]["o"] == 1, p
        whole = await says(page, "#b3dTrip"); assert whole.startswith("Boat last seen here · 500 ft") and old in whole and lost in whole and "drifting" not in whole and not re.search("Deeper|Drops|Rises|Little", whole) and await page.locator("#b3dAlong").is_hidden() and "Under the boat" not in whole and "Line from your GPS" not in whole, whole
        none = {"past": [], "line": [], "fan": None, "end": 0, "kn": None}
        for st, words in (("engine", "Under way. The watch starts over when the boat is back under 2.5 knots."), ("wait", "Watching the boat. Stay in neutral 2 more minutes and the line comes from your real drift."), ("drift", "The boat is barely moving, so the way it drifts can’t be called yet.")):
            await put(page, boat=boat(), drift=drift(st=st, words=words, **{**none, "kn": .05 if st == "drift" else None})); p = await page.evaluate(PATHS); whole = await says(page, "#b3dTrip")
            assert p["boat"]["d"] and not any(p[k]["d"] for k in ("ahead", "fan", "tick", "closed")) and words in whole and "Under the boat 500 ft" in whole and await page.locator("#b3dAlong").is_hidden() and await says(page, "#b3dNext") is None, (st, whole)
            assert not await page.evaluate(LABELS, "b3dTick")
        # GPS turned off for good: nothing is left standing
        await put(page, boat=None, drift=None); assert not any(v["d"] for v in (await page.evaluate(PATHS)).values()) and await says(page, "#b3dTrip") is None


async def finding_it(browser, base):
    async with opened(browser, base, SLOPE, boat=boat(150, -100), drift=drift(150, -100)) as page:
        await drawn(page); n = await page.evaluate("trial.asked.length"); button = page.locator("#b3dBoat"); assert await button.is_hidden()
        # looked away: the view stays where it was put, and the button brings the boat back
        await page.evaluate("trial.view.look({x: 110, y: 110, zoom: 1.6})"); await page.wait_for_timeout(600); look = await page.evaluate("trial.view.look()"); assert await button.is_visible() and await button.inner_text() == "Show your boat"
        await put(page, boat=boat(150, -130), drift=drift(150, -130)); now = await page.evaluate("trial.view.look()"); assert now == look, (look, now)
        await button.click(); await page.wait_for_timeout(600); now = await page.evaluate("trial.view.look()"); assert all(now[k] == look[k] for k in ("turn", "tilt", "zoom")) and await button.is_hidden() and not await page.evaluate(COVERED), now
        # a tapped place is read instead of the boat, until the view moves or the button is used
        await page.touchscreen.tap(195, 330); await page.wait_for_timeout(200); assert await says(page, "#b3dPick") and await says(page, "#b3dTrip") is None and await button.is_visible()
        await button.click(); await page.wait_for_timeout(400); assert await says(page, "#b3dPick") is None and (await says(page, "#b3dTrip")).startswith("Under the boat")
        assert await page.evaluate("trial.asked.length") == n, "nothing was loaded for any of it"
        # outside the loaded square: a new one around it, only when asked for
        await put(page, boat=boat(9000, 0), drift=None); assert await page.evaluate("trial.asked.length") == n and await says(page, "#b3dTrip") is None and await button.is_visible()
        # no signal: the view that's there stays, and it's said
        await page.evaluate("trial.fail = () => true"); held = await page.evaluate("trial.seen.length"); await button.click(); await page.wait_for_timeout(1500); assert await says(page, "#b3dStatus") in ("No depths around the boat right now.", "No depths saved around the boat.") and await page.locator("#b3dCanvas").is_visible() and await page.evaluate("trial.seen.length") == held, await says(page, "#b3dStatus")
        await page.evaluate("trial.fail = () => false"); await button.click(); await drawn(page, 2); await page.wait_for_timeout(300); assert (await says(page, "#b3dTrip")).startswith("Under the boat") and await button.is_hidden() and await page.locator("#b3dPin").is_hidden() and "No depths" not in (await says(page, "#b3dStatus") or "")


async def light(browser, base):
    """A moving boat asks for nothing, paints no ground, and draws at most once a second."""
    async with opened(browser, base, SLOPE, boat=boat(), drift=drift()) as page:
        await drawn(page); await page.evaluate("() => { const v = trial.view, skin = v.skin, at = v.at; trial.n = trial.asked.length; trial.skins = 0; trial.steps = 0; v.skin = i => { trial.skins++; return skin(i); }; new MutationObserver(l => trial.steps++).observe(document.querySelector('#b3dOverlay .b3dMast'), {attributes: true, attributeFilter: ['d']}); }")
        for k in range(12): await page.evaluate("o => { Object.assign(trial, o); }", {"boat": boat(0, -3 * k), "drift": drift(0, -3 * k)}); await page.wait_for_timeout(250)
        r = await page.evaluate("[trial.asked.length - trial.n, trial.skins, trial.steps]"); assert r[:2] == [0, 0] and 2 <= r[2] <= 5, r
        # the time the boat, its line and the plates add to a drawing, by this computer's clock (the page's own stands still)
        async def cost():
            t = time.monotonic(); await page.evaluate("() => { const steer = trial.steer, a = {width: 390, height: 844, avoid: [], current: true, still: false}; for (let k = 0; k < 100; k++) { trial.view.look({turn: k * 3}); steer.render(a); } }"); return (time.monotonic() - t) * 10
        await page.evaluate("() => { trial.steer = trial.mounted; }"); whole = min([await cost() for _ in range(12)]); await page.evaluate("trial.steer.steer(null, null); 0"); bare = min([await cost() for _ in range(12)])
        print(f"AT {whole:.1f} ms a drawing with the boat, {bare:.1f} without", flush=True); assert whole - bare < 4, (whole, bare)


ROUGH = "(dx, dy) => 1450 - 420 * Math.exp(-((dx - 250) ** 2 + (dy + 120) ** 2) / 2 / 260 ** 2) - 300 * Math.exp(-((dx + 700) ** 2 + (dy - 600) ** 2) / 2 / 300 ** 2) + 40 * Math.sin(dx / 60) * Math.cos(dy / 45)"
# the boat's mark, its mast and the ground under it, against every panel
COVERED = """() => { const box = e => e.getBoundingClientRect(), hit = (a, b) => a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5, plates = [...document.querySelectorAll('.b3dBar, .b3dControls, #b3dWarning, .b3dNotes > :not([hidden]), .b3dFoot')].map(box);
    const m = document.querySelector('#b3dOverlay .b3dMast').getAttribute('d').match(/M([-\\d.]+) ([-\\d.]+)V([-\\d.]+)/); if (!m) return 'no boat';
    const mast = {left: +m[1] - 12, right: +m[1] + 12, top: +m[3] - 25, bottom: +m[2]}; return plates.some(b => hit(mast, b)) && ['the boat is covered', mast, plates.map(b => [b.left, b.top, b.right, b.bottom].map(Math.round))]; }"""
async def fits(browser, base):
    # over steep and broken ground, wherever the boat is on it, the view opens with the boat clear of every panel, and the button brings it back there
    for size in ((844, 390), (390, 844), (320, 568)):
        for dx, dy in ((0, 0), (-500, 250), (420, -300)):
            async with opened(browser, base, ROUGH, viewport=size, atBoat=True, boat=boat(dx, dy), drift=drift(dx, dy, .3, -.3)) as page:
                await drawn(page); await page.wait_for_timeout(300); assert not (c := await page.evaluate(COVERED)), (size, dx, dy, c)
                for turn in (0, 120, 250): await page.evaluate("t => { trial.view.look({turn: t, x: 60, y: 60}); }", turn); await page.wait_for_timeout(400); await click(page, "#b3dBoat"); await page.wait_for_timeout(300); c = await page.evaluate(COVERED); assert not c, (size, dx, dy, turn, c)
    red = "The boat enters Trial Rock State Marine Reserve in about 6 min: No fishing of any kind is allowed in this area at any time of the year."
    note = "Your drift also enters a Groundfish Exclusion Area in about 4 min: no rockfish, lingcod or other groundfish may be kept there."; lost = "Lost the boat: no GPS for over a minute, so the line has stopped moving. It starts watching again by itself. Keep the app open and the screen on."
    for size in ((320, 568), (375, 667), (390, 844), (844, 390)):
        for how in ({}, {"red": [red], "notes": [red]}, {"notes": [note]}, {"red": [red], "notes": [note, note], "st": "lost", "dim": True, "words": lost}):
            async with opened(browser, base, SLOPE, viewport=size, atBoat=True, boat=boat(), drift=drift(**how), mine=[{"name": "Trial Rock", **ll(-150, -60)}]) as page:
                await drawn(page); await page.wait_for_timeout(300); await page.evaluate("() => { document.querySelector('#toast')?.remove(); trial.view.look({turn: 31}); }"); await page.wait_for_timeout(500); bad = await page.evaluate("""() => { const out = [], box = e => e.getBoundingClientRect(), all = [...document.querySelectorAll('#b3dLabels > :not(.b3dLeader)')].map(e => [e.textContent, box(e)]);
                    const hit = (a, b) => a.left < b.right - .5 && b.left < a.right - .5 && a.top < b.bottom - .5 && b.top < a.bottom - .5, plates = [...document.querySelectorAll('.b3dBar, .b3dControls, #b3dWarning, .b3dNotes > :not([hidden]), .b3dFoot')].map(box);
                    all.forEach(([t, a], i) => { all.forEach(([u, b], j) => { if (j > i && hit(a, b)) out.push([t, u]); }); if (plates.some(b => hit(a, b))) out.push([t, 'a panel']); });
                    const f = document.querySelector('#b3dFacts'), t = document.querySelector('#b3dTrip'); if (f.scrollWidth > f.clientWidth + 1 || box(f).right > innerWidth || box(f).left < 0) out.push('too wide'); const foot = box(document.querySelector('.b3dFoot')); if (foot.bottom > innerHeight + .5) out.push(['not for navigation is off the screen', foot.bottom]);
                    const red = document.querySelector('#b3dTripRed'); if (red.textContent && red.scrollHeight > red.clientHeight + 1) out.push('the warning is cut');
                    const free = box(document.querySelector('.b3dBottom')).top - box(document.querySelector('.b3dTop')).bottom; if (innerHeight > 500 && free < innerHeight * (document.querySelector('#b3dTripRed').textContent ? .16 : innerWidth < 360 ? .2 : .25)) out.push(['little of the bottom left', free]);
                    return out; }""")
                bad += [c] if (c := await page.evaluate(COVERED)) else []; assert not bad, (size, list(how), bad)
                if size[1] < 500:   # sideways: the panel on the left, also beside the button that brings the boat back
                    await page.evaluate("trial.view.look({x: 100, y: 100})"); await page.wait_for_timeout(1300); assert await page.locator("#b3dBoat").is_visible() and await page.evaluate("document.querySelector('#b3dFacts').getBoundingClientRect().left") < 12
                    await page.locator("#b3dBoat").click(); await page.wait_for_timeout(500); assert not (c := await page.evaluate(COVERED)), c
                if size[1] > 500 and not how: assert len(await page.evaluate(LABELS, "b3dTick")) >= (2 if size[0] == 320 else 3), (size, "all three marks of a short line are in view")


@asynccontextmanager
async def on_the_water(browser, base, vp=(390, 844), reserve=None):
    """The app itself off San Pedro, with a GPS the test moves (test_drift_planner's) and half a knot of current to the east."""
    context = await browser.new_context(viewport={"width": vp[0], "height": vp[1]}, is_mobile=True, has_touch=True, reduced_motion="reduce", timezone_id="America/Los_Angeles", service_workers="block")
    try:
        keep = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.lastBackup": str(int(P.FIX.timestamp() * 1000)), "sfc.state": json.dumps({"port": 2, "mode": "temps", "speed": 20, "navDash": True, "screen": "day"})}
        await context.add_init_script(P.GPS + f"if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(keep)})) localStorage.setItem(k, v);")
        page = await context.new_page(); page.set_default_timeout(15000); page.errs, page.out = [], []; page.on("pageerror", lambda e: page.errs.append(str(e)[:300])); await page.clock.install(time=P.FIX)
        async def local(route):
            if route.request.url.startswith(base): return await route.continue_()
            page.out.append(route.request.url); await route.abort()
        await page.route("**/*", local); la, lo = P.HAL; box = [[la - .01, lo - .01], [la + .01, lo - .01], [la + .01, lo + .01], [la - .01, lo + .01]]
        if reserve: await page.route("**/data/mpa.json", lambda route: route.fulfill(json={"areas": [{"name": "Trial Rock SMR", "noTake": True, "rule": "No fishing", "rings": [box]}]}))
        await page.goto(base + "index.html#map", wait_until="domcontentloaded"); await page.wait_for_selector("body[data-ready='1']"); await page.wait_for_timeout(900)
        await page.evaluate("a => sfcT.drift.set({cur: a[0], wind: a[1]})", [P.E1, P.CALM]); yield page; assert not page.errs, page.errs
    finally: await context.close()
async def sail(page, at, kn, to, minutes, step=5):   # goes straight; returns where it ends
    v, r = kn * .514444, math.radians(to); la, lo = at
    for _ in range(round(minutes * 60 / step)):
        la += v * step * math.cos(r) / 111195; lo += v * step * math.sin(r) / (111195 * math.cos(math.radians(la))); await page.clock.run_for(step * 1000); await page.evaluate("a => window.__fix(...a)", [la, lo, v, to, 6])
    await page.clock.run_for(3100); return la, lo
async def click(page, q): await page.evaluate("q => { document.querySelector(q).click(); }", q)
async def shown(page):   # the 3-D view, open and drawn: only the test moves the page's time
    for _ in range(60):
        await page.clock.run_for(250)
        if await page.evaluate("!!document.querySelector('#b3dCanvas') && !!document.querySelector('#b3dOverlay .b3dMast')?.getAttribute('d')"): return
        await page.wait_for_timeout(150)
    raise AssertionError(("the 3-D view never showed the boat", await page.evaluate("document.querySelector('#b3dScreen')?.innerText || document.querySelector('#toast')?.innerText")))
async def drift_on(page, minutes=5, start=P.HAL):
    await page.evaluate("([a, o]) => { sfcT.map.setView([a, o], 15, {animate: false}); sfcT.map.fire('click', {latlng: L.latLng(a, o)}); }", start); await page.clock.run_for(500); await click(page, "#driftIt"); await page.clock.run_for(3000)
    await click(page, "[data-dp=go-live]"); at = P.HAL
    if minutes: await page.evaluate("a => window.__fix(...a)", [*at, .3, 112, 6]); at = await sail(page, at, .6, 112, minutes)
    return at


async def in_the_app(browser, base):
    """The drift card's 3-D button: the same line, the same speed, live while the view is open, and no more GPS than before."""
    async with on_the_water(browser, base) as page:
        await drift_on(page, 0); await page.clock.run_for(1500); assert await page.locator("#b3dDrift").count() == 0, "no boat yet, no button"
        await page.evaluate("a => window.__fix(...a)", [*P.HAL, .3, 112, 6]); at = await sail(page, P.HAL, .6, 112, 5); button = page.locator("#b3dDrift"); assert await button.is_visible() and await button.inner_text() == "3-D"
        b = await button.bounding_box(); assert b["width"] >= 44 and b["height"] >= 44, b
        watches, kept = await page.evaluate("[__watches(), localStorage.length]"); card = await page.evaluate("document.querySelector('#readout').innerText"); await click(page, "#b3dDrift"); await shown(page)
        whole = await says(page, "#b3dTrip"); assert re.match(r"Under the boat \d+ ft · drifting 0\.6 kn E", whole), (whole, card)
        assert "0.6 kn" in card and not await page.evaluate(COVERED), card
        d = await page.evaluate("sfcT.drift.api().seen()"); assert len(d["line"]) > 10 and abs(d["end"] - 15) < .01 and d["fan"], d["end"]
        ft = int(re.search(r"(\d+) ft", whole)[1]); said = int(re.search(r"(\d+) ft", card)[1]); assert abs(ft - said) <= 3, (whole, card)
        # live: it goes on with the boat, asks for nothing, starts no GPS and keeps nothing
        out = len(page.out); asked = []; page.on("request", lambda r: asked.append(r.url)); before = await page.evaluate(PATHS); place = await says(page, "#b3dPlace"); at = await sail(page, at, .6, 112, 2); after = await page.evaluate(PATHS)
        assert before["ahead"]["d"] != after["ahead"]["d"] and await says(page, "#b3dPlace") != place; tiles = [u for u in asked + page.out[out:] if re.search(r"/\d+/\d+/\d+|DEM", u)]; assert not tiles, tiles
        assert await page.evaluate("[__watches(), localStorage.length]") == [watches, kept]
        # rough GPS: the planner stops believing it, and so does this view, at the same place
        seen = await page.evaluate("sfcT.drift.api().place()")
        for k in range(14): await page.clock.run_for(5000); await page.evaluate("a => window.__fix(...a)", [at[0] + .004, at[1], .3, 112, 90])
        await page.clock.run_for(3100); whole = await says(page, "#b3dTrip"); assert whole.startswith("Boat last seen here") and "GPS is rough" in whole and "Under the boat" not in whole and "<" not in whole and "This position is 1 minute old." in whole and (await page.evaluate(PATHS))["boat"]["f"] != "#ff7a1a", whole
        near = await page.evaluate("sfcT.drift.api().place()"); assert abs(near["lat"] - seen["lat"]) < 1e-9 and near["stale"], (near, seen)
        # back again somewhere else: the old line is gone with the first new position, whether the card was drawn since or not
        await page.clock.run_for(100000); await page.evaluate("a => window.__fix(...a)", [at[0] + .009, at[1], .3, 112, 6]); now = await page.evaluate("sfcT.drift.api().seen()"); assert now["st"] == "wait" and not now["line"] and not now["dim"], now
        at = await sail(page, at, .6, 112, 4); assert (await says(page, "#b3dTrip")).startswith("Under the boat"), await says(page, "#b3dTrip")
        # the engine starts: the drift is over, so no line, only the boat. Then the GPS goes
        at = await sail(page, at, 6, 200, .5); assert re.fullmatch(r"Under the boat \d+ ft", await says(page, "#b3dTrip")) and not (await page.evaluate(PATHS))["ahead"]["d"], await says(page, "#b3dTrip")
        await page.clock.run_for(66000); whole = await says(page, "#b3dTrip"); print("AT", whole); assert whole.startswith("Boat last seen here") and re.search(r"minute|old|ago", whole), whole
        await click(page, "#b3dBack"); await page.clock.run_for(500); assert await page.locator("#b3dScreen").count() == 0 or await page.locator("#b3dScreen").is_hidden(); assert await page.evaluate("document.activeElement?.id") in ("b3dDrift", "map", ""), await page.evaluate("document.activeElement?.id")


async def tile(page):
    if not await page.locator("#b3dMenu").is_visible(): await page.evaluate("[...document.querySelectorAll('[role=tab]')].find(e => /^Bottom:/.test(e.getAttribute('aria-label') || e.textContent)).click()"); await page.clock.run_for(600)
    assert await page.locator("#b3dMenu").is_visible(); await click(page, "#b3dMenu")
async def the_tile(browser, base):
    """The 3-D tile in the bar: at the boat while a drift is on, else at the map's middle, and never a reason to turn GPS on."""
    async with on_the_water(browser, base) as page:
        await page.evaluate("([a, o]) => { sfcT.map.setView([a, o], 13, {animate: false}); }", P.HAL); await page.clock.run_for(1000); assert await page.evaluate("__watches()") == 0
        await tile(page)
        for _ in range(40):
            await page.clock.run_for(250); await page.wait_for_timeout(150)
            if await says(page, "#b3dScale"): break
        assert await says(page, "#b3dScale") and await page.evaluate("__watches()") == 0 and await says(page, "#b3dTrip") is None and await page.locator("#b3dBoat").is_hidden(); await click(page, "#b3dBack"); await page.clock.run_for(500)
        at = await drift_on(page); await page.evaluate("() => { sfcT.map.setView([33.4, -118.6], 12, {animate: false}); }"); await page.clock.run_for(1000); await tile(page); await shown(page); assert (await says(page, "#b3dTrip")).startswith("Under the boat") and await page.locator("#b3dPin").is_hidden()


async def never_dropped(browser, base):
    """In the app: the boat inside closed water stays said when the engine starts, and after the app is loaded again the view opens at the boat, not at the map's middle."""
    async with on_the_water(browser, base, reserve=True) as page:
        at = await drift_on(page, start=(33.37, -118.22)); card = await page.evaluate("document.querySelector('#dpR').innerText"); assert "Trial Rock SMR" in card, card
        await click(page, "#b3dDrift"); await shown(page); assert "Trial Rock SMR" in (await says(page, "#b3dTripRed") or ""), await says(page, "#b3dFacts")
        at = await sail(page, at, 5, 292, .5); await page.clock.run_for(3100); card = await page.evaluate("document.querySelector('#dpR').innerText"); assert await page.evaluate("sfcT.drift.D.mode") == "next" and "is inside Trial Rock SMR" in card, card
        assert "is inside Trial Rock SMR" in (await says(page, "#b3dTripRed") or ""), await says(page, "#b3dFacts")
    async with on_the_water(browser, base) as page:
        at = await drift_on(page); await page.clock.run_for(12000); await page.reload(wait_until="domcontentloaded"); await page.wait_for_selector("body[data-ready='1']"); await page.wait_for_timeout(900); await page.clock.run_for(3100)
        await page.evaluate("() => { sfcT.map.setView([33.4, -118.6], 12, {animate: false}); }"); await page.clock.run_for(500); await click(page, "#driftBack"); await page.clock.run_for(500); assert await page.locator("#b3dDrift").count(), "the card is back with its drift"
        await click(page, "#b3dDrift"); await shown(page); whole = await says(page, "#b3dTrip"); assert whole.startswith("Boat last seen here"), whole
    # a phone that can't draw it says so on the card, and the button goes
    async with on_the_water(browser, base) as page:
        await drift_on(page); await page.evaluate("() => { const real = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (k, ...a) { return /webgl/.test(k) ? null : real.call(this, k, ...a); }; }"); await click(page, "#b3dDrift")
        said = ""   # read while it's on the screen: the note is empty once its time is over
        for _ in range(12):
            await page.clock.run_for(250); await page.wait_for_timeout(80)
            said += await page.evaluate("() => { const t = document.querySelector('#toast'); return t.hidden ? '' : t.innerText; }")
        assert "can’t draw the bottom in 3-D" in said and await page.locator("#b3dDrift").count() == 0, said


if __name__ == "__main__":
    raise SystemExit(T.main({"01-over-its-place": over_its_place, "02-the-planners-line": the_planners_line, "03-whats-next": whats_next, "04-uncertain-ground": uncertain_ground, "05-closed-water": closed_water,
        "06-nothing-to-go-by": nothing_to_go_by, "07-finding-it": finding_it, "08-light": light, "09-fits": fits, "10-in-the-app": in_the_app, "11-the-tile": the_tile, "12-never-dropped": never_dropped}))
