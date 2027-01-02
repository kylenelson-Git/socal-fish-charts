"""Drift checkpoints on the pinned local map. Run python tools/test_drift_resume.py."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path
import sys
import traceback

from playwright.async_api import TimeoutError as PlaywrightTimeout, async_playwright

from test_drift_review import DriftPage, GPS, OPEN_WATER as O, advance_position, serve

ARGS = ["--disable-background-networking", "--disable-quic", "--disable-sync",
        "--disable-component-update", "--disable-domain-reliability",
        "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
        "--proxy-server=http://127.0.0.1:1", "--proxy-bypass-list=127.0.0.1",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"]


def area(name, west, east):
    return dict(name=name, noTake=True, rule="Fixture closed.", rings=[
        [[O[0]+y, O[1]+x] for x, y in ((west, -.00036), (west, .00036),
                                      (east, .00036), (east, -.00036))]])


class Map(DriftPage):
    areas = []

    async def route(self, route):
        if not route.request.url.startswith(self.base):
            return await route.abort()
        if route.request.url.split("?")[0] == self.base + "data/mpa.json":
            return await route.fulfill(status=404) if self.areas is None else await route.fulfill(json={"areas": self.areas})
        await route.continue_()

    async def dp(self, key):
        await self.press(f"[data-dp={key}]")

    async def read(self):
        return await self.page.evaluate("""() => {
            const d = sfcT.drift.D, w = d?.watch;
            return {saved: JSON.parse(localStorage.getItem('sfc.drift')),
                    nav: JSON.parse(localStorage.getItem('sfc.navTo')),
                    now: Date.now(), kept: d?.kept, points: w?.now, stage: w?.state(Date.now()).st,
                    watches: gpsWatches(), mode: d?.mode, offset: d?.over,
                    goal: d?.goal?.from, first: d?.first};
        }""")

    async def reload(self, card=True):
        try:
            await self.page.reload(wait_until="domcontentloaded")
        except PlaywrightTimeout:   # the test's own browser lost the opening (GitHub, Dec 29): once more, and only once
            print("NOTE an opening was lost, opened once more", flush=True)
            await self.page.reload(wait_until="domcontentloaded")
        await self.page.locator("body[data-ready='1']").wait_for(state="attached", timeout=30000)
        assert await self.page.evaluate("!!sfcT.drift.api()")
        if card:
            await self.press("#driftBack")
        return await self.read()

    async def series(self, times=range(0, 211, 10)):
        await self.start()
        previous = 0
        for t in times:
            if t:
                await self.tick(t - previous)
            point = advance_position(O, .6, 90, t)
            await self.fix(point, .6, 90)
            previous = t
        await self.tick()
        assert "Your real drift" in await self.words("#dpN")
        return point

    async def checkpoint(self):
        await self.page.clock.run_for(13000)
        s = await self.read()
        assert s["saved"]["seen"] == s["points"][-1]["t"]
        return s


class ToolbarMap(Map):
    async def route(self, route):
        url = route.request.url.split("?")[0]
        if url == self.base + "data/app.json":
            return await route.fulfill(json={
                "built": "2026-12-11T19:00:00Z", "days": ["2026-12-09"], "sdays": [],
                "stats": {"fromSharp": "2026-12-09"}, "range": [60, 75], "buoys": [],
                "headline": {"h1": "Fixture", "lede": "", "buoyEnd": "Dec 11"},
                "grid": {"lat0": 33, "lon0": -119, "res": 1, "nx": 2, "ny": 2},
                "temp": "t8:RkZGRg==", "depth": "q8:LS0tLQ==", "land": [], "rings": [], "contFm": [],
            })
        if url == self.base + "data/spots.json":
            return await route.fulfill(json={"ports": [{"n": "Fixture Harbor", "lat": 33.5,
                                                       "lon": -118.5}], "spots": []})
        if url.startswith((self.base + "data/", self.base + "tiles/")) and url != self.base + "data/mpa.json":
            return await route.fulfill(status=404)
        await super().route(route)


async def first_guess(a):
    await a.start()
    await a.fix(O, .6, 90)
    before = await a.checkpoint()
    warning = await a.words("#dpR")
    assert "first guess enters Channel at about 17 min" in warning, warning
    await a.dp("x")
    await a.press("#driftBack")
    assert await a.words("#dpR") == warning
    after = await a.reload()
    await a.tick()
    assert after["stage"] == "wait" and after["points"] == before["points"]
    for key in ("from", "to"):
        assert after["first"][key] == before["first"][key]
    assert await a.words("#dpR") == warning, await a.words("#dpR")
    # A second reload uses the current map even if an older copy lacks warnings.
    await a.page.evaluate("""() => {
        const k = JSON.parse(localStorage.getItem('sfc.drift'));
        delete k.first.red; localStorage.setItem('sfc.drift', JSON.stringify(k));
    }""")
    a.areas = [area("New Channel", .00108, .00129)]
    await a.reload()
    await a.tick()
    assert "first guess enters New Channel" in await a.words("#dpR")


async def ages(a):
    await a.series()
    original = (await a.checkpoint())["saved"]
    for ms in (0, 60000, 60001, 599999, 600000, 600001, -600000, -120000, -1):
        await a.page.evaluate("k => localStorage.setItem('sfc.drift', JSON.stringify(k))", original)
        time = datetime.fromtimestamp((original["seen"] + ms) / 1000, timezone.utc)
        await a.page.clock.set_fixed_time(time)
        keep = abs(ms) < 600000
        s = await a.reload(keep)
        assert s["now"] - original["seen"] == ms
        assert s["watches"] == int(keep) and bool(s["saved"]) == keep, ms
        if keep:
            nums = await a.words("#dpN")
            current = 0 <= ms <= 60000
            assert s["points"] == original["now"]
            assert ("Under you now" in nums) == current, (ms, nums)
            assert ("Your real drift" in nums) == current
            assert s["stage"] == ("drift" if current else "lost")


async def expired_reload(a):
    # The old-fix warning appeared, then the phone clock changed with the
    # app closed. Reopening must not turn that same fix into live motion.
    await a.series()
    original = (await a.checkpoint())["saved"]
    await a.page.clock.run_for(54000)
    assert "Under you now" not in await a.words("#dpN")
    assert (await a.read())["stage"] == "lost"
    # A script-free same-origin page keeps the test's storage available with no active watch.
    await a.page.goto(a.base + "privacy.html")
    await a.page.clock.set_system_time(clock_at(original["seen"] + 15000))
    await a.page.goto(a.base + "index.html#map", wait_until="domcontentloaded")
    await a.page.locator("body[data-ready='1']").wait_for(state="attached", timeout=30000)
    await a.press("#driftBack")
    restored = await a.read()
    assert restored["points"] == original["now"]
    assert 14000 < restored["now"] - original["seen"] < 20000
    assert "Under you now" not in await a.words("#dpN"), "reopening made an expired fix current"
    assert (await a.read())["stage"] == "lost"
    await a.fix(advance_position(O, .6, 90, 211), .6, 90)
    await a.tick()
    assert "Under you now" in await a.words("#dpN")


async def clock_recovery(a):
    await a.series()
    saved = (await a.checkpoint())["saved"]
    for delta in (-120, 1):
        time = datetime.fromtimestamp(saved["seen"] / 1000 + delta, timezone.utc)
        await a.page.clock.set_fixed_time(time)
        if delta < 0:
            await a.reload()
        else:
            await a.page.evaluate("sfcT.drift.api().show()")
        assert "Under you now" not in await a.words("#dpN"), delta
    await a.fix(advance_position(O, .6, 90, 211), .6, 90)
    await a.tick()
    assert "Under you now" in await a.words("#dpN")


async def manual(a):
    await a.series()
    await a.dp("go-next")
    await a.dp("left")
    await a.tick(1)
    await a.dp("left")
    await a.dp("go-pass")
    before = await a.checkpoint()
    assert before["nav"]["name"] == "Start pass 2" and before["offset"] == -500
    await a.reload(False)
    await a.tick(2)
    await a.press("#driftBack")
    s = await a.read()
    assert s["mode"] == "next" and s["offset"] == -500, (s["mode"], s["offset"])
    assert "500 ft left" in await a.words("#dpN")
    for key in ("lat", "lon", "name"):
        assert before["nav"][key] == s["nav"][key]
    for key in ("lat", "lon"):
        assert abs(s["goal"][key] - s["nav"][key]) < 1e-6
    await a.dp("back")
    assert (await a.read())["mode"] == "live"
    back = await a.reload()
    assert back["mode"] == "live" and back["nav"]["name"] == "Start pass 2"


async def engine(a):
    point = await a.series()
    await a.track(point, knots=7, heading=270, seconds=70)
    before = await a.checkpoint()
    after = await a.reload()
    assert after["mode"] == before["mode"] == "next"
    assert after["offset"] == 0 and after["goal"] == before["goal"]


async def second_tab(a):
    p = await a.page.context.new_page()
    b = Map(p, a.base)
    b.areas = a.areas
    await p.route("**/*", b.route)
    await p.add_init_script(GPS)
    await p.goto(a.base + "index.html#map", wait_until="domcontentloaded")
    await p.locator("body[data-ready='1']").wait_for(state="attached", timeout=30000)
    return b


async def first_fix(a):
    await a.start()
    await a.fix(O, .6, 90)
    await a.tick()
    before = await a.read()
    await second_tab(a)
    await a.tick(13)
    after = await a.read()
    assert after["watches"] == 1 and after["points"] == before["points"] == after["saved"]["now"]


async def tabs(a):
    await a.series()
    saved = (await a.checkpoint())["saved"]
    b = await second_tab(a)
    p = b.page
    await b.press("#driftBack")
    s = await b.read()
    assert s["points"] == saved["now"] and s["watches"] == 1
    await b.dp("end")
    assert not (await b.read())["saved"] and await b.words("#toast .undo") == "Undo"
    await p.clock.run_for(13000)
    assert not await b.words("#toast .undo")
    assert not (await b.read())["saved"], "checkpoint returned after End"
    assert (await a.read())["watches"] == 0
    assert (await b.reload(False))["watches"] == 0


async def fill_storage(a):
    error = await a.page.evaluate("""() => {
        localStorage.setItem('fixture.marker', 'kept');
        let lo = 0, hi = 6 * 1024 * 1024, error;
        while (hi - lo > 1) {
            const mid = (lo + hi) >> 1;
            try { localStorage.setItem('fixture.fill', 'x'.repeat(mid)); lo = mid; }
            catch (e) { hi = mid; error = e.name; }
        }
        return error;
    }""")
    assert error == "QuotaExceededError"


async def quota(a):
    await fill_storage(a)
    await a.series()
    await a.page.clock.run_for(13000)
    s = await a.read()
    assert s["stage"] == "drift" and not s["saved"]
    assert "not saved" in (await a.words("#readout")).lower()
    await a.dp("x")
    assert "not saved" in " ".join((await a.words("#driftBack")).lower().split())
    await a.press("#driftBack")
    await a.page.evaluate("localStorage.removeItem('fixture.fill')")
    recovered = await a.checkpoint()
    assert "not saved" not in (await a.words("#readout")).lower()
    after = await a.reload()
    assert after["watches"] == 1 and after["points"] == recovered["saved"]["now"]
    assert await a.page.evaluate("localStorage.getItem('fixture.marker')") == "kept"


async def undo(a, delay=0):
    await a.series()
    before = await a.checkpoint()
    for _ in range(13):
        if before["now"] - before["kept"] <= 1000:
            break
        await a.page.clock.run_for(1000)
        before = await a.read()
    assert before["now"] - before["kept"] <= 1000
    await a.dp("end")
    assert (await a.read())["saved"] is None
    await a.press("#toast .undo")
    assert (await a.read())["points"] == before["points"]
    if delay:
        await a.page.clock.run_for(delay)
    s = await a.reload(False)
    assert s["watches"] == 1 and s["points"] == before["points"], s["watches"]


async def delayed(a):
    await undo(a, 13000)


async def cadence(a, times, count):
    await a.series(times)
    before = await a.checkpoint()
    s = await a.reload()
    assert len(before["points"]) == len(times) and s["points"] == before["saved"]["now"]
    assert all(s["points"][i] == before["points"][i] for i in (0, -1))
    assert s["stage"] == "drift" and "Your real drift" in await a.words("#dpN"), len(s["points"])
    assert len(s["points"]) == count


async def sparse(a):
    await cadence(a, [0, 59, 118, 177, 179, 180], 6)


async def dense(a):
    await cadence(a, range(0, 201, 2), 21)


async def folded(a):
    await a.series()
    await a.dp("x")
    assert await a.words("#driftBack") == "Closed"
    await a.press("#driftBack")
    s = await a.read()
    await a.tick(68 - (s["now"] - s["points"][-1]["t"]) / 1000)
    warning = await a.words("#dpR")
    assert "was inside Box at its last position" in warning
    await a.dp("x")
    await a.tick(1)
    button = a.page.locator("#driftBack")
    for label in (await a.words("#driftBack"), await button.get_attribute("aria-label")):
        assert all(word in label.lower() for word in ("last", "closed", "no gps")), label
    assert await button.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")
    await a.press("#driftBack")
    assert await a.words("#dpR") == warning


async def folded_toolbar(a):
    await a.series()
    await a.tick(68)
    warning = await a.words("#dpR")
    assert "was inside Box at its last position" in warning
    await a.dp("x")
    page = a.page
    button = page.locator("#driftBack")
    wind = page.locator("#modes [data-mode=wind]")
    assert " ".join((await a.words("#driftBack")).split()) == "Last fix Closed No GPS"
    assert "Last position in closed water" in await button.get_attribute("aria-label")
    assert await button.evaluate("e => e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")
    assert await page.evaluate("[innerWidth, innerHeight, devicePixelRatio]") == [390, 844, 2]
    drift, bar, target = [await el.bounding_box() for el in (button, page.locator("#views"), wind)]
    assert min(drift["width"], drift["height"]) >= 44

    # Tap the exposed row coordinates so an overlay can’t be scrolled out of the way by the harness.
    right = min(target["x"] + target["width"], bar["x"] + bar["width"])
    await page.touchscreen.tap((target["x"] + right) / 2, target["y"] + target["height"] / 2)
    assert await wind.get_attribute("aria-selected") == "true", "Wind tap did not reach the map toolbar"
    assert drift["y"] >= bar["y"] + bar["height"], (drift, bar)
    await button.tap()
    assert await a.words("#dpR") == warning


async def expiry_other_tab(a, renewed=False):
    await a.series()
    old = (await a.checkpoint())["saved"]
    await a.tick((old["seen"] + 600000 - (await a.read())["now"]) / 1000)
    if renewed:
        await a.fix(O, .6, 90)
        await a.tick(1.1)
    before = await a.read()
    assert before["saved"]["seen"] == old["seen"]
    assert (before["points"][-1]["t"] > old["seen"]) == renewed
    b = await second_tab(a)
    assert (await b.read())["watches"] == 0
    assert (await b.read())["saved"] is None
    after = await a.read()
    assert after["watches"] == 1 and after["points"] == before["points"]
    if not renewed:
        await a.tick(1)
        await a.fix(O, .6, 90)
    saved = (await a.checkpoint())["saved"]
    assert saved["seen"] > old["seen"] and saved["passes"][-1] == old["now"]


async def expiry_renewed(a):
    await expiry_other_tab(a, renewed=True)


async def stale_undo(a, first_fix=True):
    await a.series()
    await a.checkpoint()
    b = await second_tab(a)
    await b.press("#driftBack")
    await b.dp("end")
    assert await b.words("#toast .undo") == "Undo"
    point = (O[0] + .004, O[1])
    await a.start(point)
    if first_fix:
        await a.fix(point, .6, 90)
        await a.tick(1.1)
        assert (await a.read())["saved"]["now"] == (await a.read())["points"]
    assert await b.words("#toast .undo") == "Undo"
    await b.press("#toast .undo")
    assert (await b.read())["watches"] == 0
    if not first_fix:
        await a.fix(point, .6, 90)
    latest = (await a.checkpoint())["saved"]
    assert len(latest["now"]) == 1 and latest["now"][0]["lat"] == point[0]
    assert (await a.reload())["points"] == latest["now"]


async def stale_undo_before_fix(a):
    await stale_undo(a, first_fix=False)


async def newer_checkpoint(a):
    await a.series()
    await a.checkpoint()
    await a.reload()
    await a.tick(5)
    b = await second_tab(a)
    before = await b.read()
    assert before["watches"] == 1 and len(before["points"]) == 22
    await a.tick(1)
    await a.fix(advance_position(O, .6, 90, 230), .6, 90)
    await a.page.clock.run_for(6400)
    latest = await a.read()
    assert len(latest["points"]) == 23 and latest["saved"]["now"] == latest["points"]
    return b, latest


async def stale_end_undo(a):
    b, latest = await newer_checkpoint(a)
    await b.press("#driftBack")
    await b.dp("end")
    await b.press("#toast .undo")
    assert (await b.reload())["points"] == latest["points"]


async def stale_checkpoint(a):
    b, latest = await newer_checkpoint(a)
    await a.page.clock.run_for(5000)
    assert (await b.read())["saved"] == latest["saved"]
    # A later fix in B alone must not replace the checkpoint with a
    # history that never contained A's latest fix: B takes that fix in first.
    await b.fix(advance_position(O, .6, 90, 245), .6, 90)
    await b.tick(13)
    both = (await b.read())["saved"]["now"]
    assert both[:-1] == latest["saved"]["now"] and both[-1]["t"] > latest["saved"]["seen"]
    assert (await a.reload())["points"] == both


async def quota_undo(a):
    await a.series()
    old = (await a.checkpoint())["saved"]
    await fill_storage(a)
    await a.fix(advance_position(O, .6, 90, 230), .6, 90)
    await a.tick(13)
    full = await a.read()
    assert len(full["points"]) == 23 and full["saved"] == old
    assert "not saved" in await a.words("#dpW")
    await a.dp("end")
    assert (await a.read())["saved"] is None
    await a.press("#toast .undo")
    undone = await a.read()
    assert undone["points"] == full["points"] and undone["watches"] == 1
    assert undone["saved"] is None and "not saved" in await a.words("#dpW")
    await a.page.evaluate("localStorage.removeItem('fixture.fill')")
    assert (await a.checkpoint())["saved"]["now"] == full["points"]
    assert (await a.reload())["points"] == full["points"]
    assert await a.page.evaluate("localStorage.getItem('fixture.marker')") == "kept"


async def clock_second_reload(a):
    await a.series()
    original = (await a.checkpoint())["saved"]
    await a.page.clock.set_system_time(datetime.fromtimestamp(
        (original["seen"] - 120000) / 1000, timezone.utc))
    await a.reload()
    assert "clock changed" in await a.words("#dpW")
    await a.tick(121.1)
    assert "Under you now" not in await a.words("#dpN")
    after = await a.reload()
    assert after["points"] == original["now"]
    assert "Under you now" not in await a.words("#dpN")
    assert "clock changed" in await a.words("#dpW")
    await a.fix(advance_position(O, .6, 90, 211), .6, 90)
    fresh = await a.checkpoint()
    assert fresh["saved"]["seen"] > original["seen"]
    await a.reload()
    assert "Under you now" in await a.words("#dpN")


async def quota_clock(a):
    await a.series()
    before = (await a.checkpoint())["saved"]
    await fill_storage(a)
    for offset in (-120000, 1100):
        await a.page.clock.set_fixed_time(datetime.fromtimestamp(
            (before["seen"] + offset) / 1000, timezone.utc))
        await a.reload()
        assert "clock changed" in await a.words("#dpW")
        assert "Under you now" not in await a.words("#dpN")
    assert await a.page.evaluate("localStorage.getItem('fixture.marker')") == "kept"


def clock_at(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


async def clock_tabs(a):
    a.areas = [area("Box", -.0016, .0016)]
    await a.series()
    old = (await a.checkpoint())["saved"]
    assert old["ahead"] == 0 and len(old["now"]) == 22
    b = await second_tab(a)
    await b.press("#driftBack")
    assert "Under you now" in await b.words("#dpN")
    await a.page.clock.set_system_time(clock_at(old["seen"] - 120000))
    flagged = await a.reload()
    assert flagged["saved"]["ahead"] == 1 and flagged["points"] == old["now"]
    assert "was inside Box" in await a.words("#dpR")
    # Set the wall time without running B's pending checkpoint or drawing the card again.
    await a.page.clock.set_system_time(clock_at(old["seen"] + 1100))
    before = await b.read()
    assert before["now"] == old["seen"] + 1100 and before["saved"] == flagged["saved"]
    return b, old


async def assert_new_clock_fix(a, old):
    current = (await a.read())["now"]
    await a.page.clock.set_fixed_time(clock_at(old["seen"]))
    await a.fix(O, .6, 90)
    assert (await a.read())["stage"] == "lost"
    await a.page.clock.set_fixed_time(clock_at(current + 14000))
    await a.fix(advance_position(O, .6, 90, 211), .6, 90)
    fresh = (await a.checkpoint())["saved"]
    assert fresh["seen"] > old["seen"] and fresh["ahead"] == 0
    await a.reload()
    assert "Under you now" in await a.words("#dpN")


async def stale_clock_undo(a, reload_b=False):
    b, old = await clock_tabs(a)
    if reload_b:
        await b.reload()
        assert "clock changed" in await b.words("#dpW")
    else:
        assert "Under you now" in await b.words("#dpN")
    await b.dp("end")
    assert (await b.read())["saved"] is None
    assert (await a.read())["watches"] == 0
    await b.press("#toast .undo")
    undone = await b.read()
    reloaded = await b.reload()
    assert reloaded["watches"] == 1 and reloaded["now"] == undone["now"]
    k = reloaded["saved"]
    assert k == undone["saved"] and k["owner"] != old["owner"]
    assert k["seen"] == old["seen"] and k["now"] == old["now"]
    assert k["ahead"] == 1, "Undo cleared the clock flag without a new fix"
    assert "Under you now" not in await b.words("#dpN")
    assert "was inside Box" in await b.words("#dpR")
    await assert_new_clock_fix(b, old)


async def reloaded_clock_undo(a):
    await stale_clock_undo(a, reload_b=True)


async def equal_clock_checkpoint(a):
    b, old = await clock_tabs(a)
    flagged = (await a.read())["saved"]
    # Checkpoint from the tab that saw the rollback, then from its stale sibling.
    for writer in (a, b):
        k = (await writer.checkpoint())["saved"]
        assert k["ahead"] == 1 and k["seen"] == old["seen"] and k["now"] == old["now"]
        assert k["owner"] == flagged["owner"]
    await b.reload()
    assert "Under you now" not in await b.words("#dpN")
    await assert_new_clock_fix(b, old)


async def legacy_quota_clock(a):
    await a.series()
    old = (await a.checkpoint())["saved"]
    # Load the pre-metadata schema with the same app-written synthetic track.
    del old["owner"], old["ahead"]
    await a.page.evaluate("""k => {
        localStorage.removeItem('sfc.driftOwner');
        localStorage.setItem('sfc.drift', JSON.stringify(k));
    }""", old)
    assert (await a.reload())["points"] == old["now"]
    assert "Under you now" in await a.words("#dpN")
    await fill_storage(a)
    filler = await a.page.evaluate("localStorage.getItem('fixture.fill').length")
    for offset in (-120000, 1100):
        await a.page.clock.set_fixed_time(clock_at(old["seen"] + offset))
        s = await a.reload()
        assert s["watches"] == 1 and s["points"] == old["now"]
        assert s["saved"]["seen"] == old["seen"]
        assert "Under you now" not in await a.words("#dpN"), offset
        assert "Waiting for a new GPS position" in await a.words("#dpW")
    assert await a.page.evaluate("localStorage.getItem('fixture.fill').length") == filler
    assert await a.page.evaluate("localStorage.getItem('fixture.marker')") == "kept"
    await a.page.evaluate("localStorage.removeItem('fixture.fill')")
    await assert_new_clock_fix(a, old)


async def other_tab_saved(a):
    # What a second tab leaves behind when it got one position more, saved it and was closed. (Written straight in: two real tabs
    # saving at the same moment race on a busy machine; stale_checkpoint has the real ones.)
    await a.tick(8)
    return await a.page.evaluate("""([lat, lon]) => {
        const k = JSON.parse(localStorage.getItem('sfc.drift')), p = { lat, lon, t: Date.now() };
        k.now.push(p); k.seen = p.t; localStorage.setItem('sfc.drift', JSON.stringify(k)); return p;
    }""", list(advance_position(O, .6, 90, 220)))


async def second_tab_closed(a):
    # The other tab got one position this one missed, and was closed: this one goes on saving, and End and Undo bring all of it back.
    await a.series()
    await a.checkpoint()
    theirs = await other_tab_saved(a)
    for t in range(240, 601, 20):
        await a.tick(20 if t > 240 else 12)
        await a.fix(advance_position(O, .6, 90, t), .6, 90)
    s = await a.checkpoint()
    assert "not saved" not in (await a.words("#dpW")).lower()
    assert theirs in s["points"] and len(s["points"]) == 42, [round((p["t"] - s["points"][0]["t"]) / 1000, 1) for p in s["points"]]
    assert len(s["saved"]["now"]) >= 41   # (saved every 10 seconds: two closer together are one)
    await a.dp("end")
    await a.press("#toast .undo")
    assert len((await a.read())["points"]) >= 42
    assert len((await a.reload())["points"]) >= 41


async def clock_back(a, back=300):
    # The clock is set back while the app is open and the GPS goes on: the watch starts over from the next position.
    await a.series()
    before = await a.checkpoint()
    await a.page.clock.set_system_time(clock_at(before["now"] - back * 1000))
    await a.tick()
    assert "clock changed" in await a.words("#dpW")
    for t in range(230, 441, 10):
        await a.fix(advance_position(O, .6, 90, t), .6, 90)
        await a.tick(10)
        s = await a.read()
        assert s["mode"] == "live" and s["stage"] in ("wait", "drift"), (t, s["mode"], s["stage"])
        assert "clock changed" not in await a.words("#dpW"), t
    assert "Your real drift" in await a.words("#dpN") and "Under you now" in await a.words("#dpN")
    k = (await a.checkpoint())["saved"]
    assert k["passes"][-1][0]["t"] == before["points"][0]["t"] and k["ahead"] == 0
    assert (await a.reload())["points"] == k["now"]


async def clock_back_little(a):
    await clock_back(a, 120)


async def end_refused(a):
    # Nothing can be written or deleted any more: End still ends the drift and its GPS here, says so, and Undo has it back.
    await a.series()
    before = await a.checkpoint()
    await a.page.evaluate("() => { Storage.prototype.setItem = Storage.prototype.removeItem = () => { throw new Error('blocked'); }; }")
    await a.dp("end")
    s = await a.read()
    assert s["watches"] == 0 and s["mode"] is None
    assert "come back" in await a.words("#toast")
    await a.press("#toast .undo")
    s = await a.read()
    assert s["watches"] == 1 and s["points"] == before["points"]
    await a.start((O[0] + .004, O[1]))
    assert (await a.read())["mode"] == "live" and not (await a.read())["points"]


async def remove_from_phone(a):
    # Explicit removal must also stop GPS and prevent the checkpoint timer restoring the position.
    await a.start()
    await a.fix(O, .6, 90)
    await a.checkpoint()
    assert await a.page.evaluate("!!localStorage.getItem('sfc.driftOwner')")
    other = await second_tab(a)
    assert (await other.read())["watches"] == 1
    assert await a.page.evaluate("sfcDoor.clear()")
    await other.page.wait_for_function("() => (!sfcT.drift.D && !gpsWatches())")
    await a.tick(16)
    for stage in ("after clear", "after reload"):
        state = await a.read()
        assert not state.get("mode") and state["watches"] == 0, stage
        assert await a.page.evaluate("""() => !localStorage.getItem('sfc.drift') &&
            !localStorage.getItem('sfc.driftOwner') && document.querySelector('#driftBack').hidden &&
            !document.querySelector('#readout.dp:not([hidden])')"""), stage
        if stage == "after clear":
            await a.reload(False)


async def cleared(a):
    # The phone's store is emptied mid-drift: the next save puts the drift back, and End still offers Undo.
    empty = "() => { for (const k of ['sfc.drift', 'sfc.driftOwner']) localStorage.removeItem(k); }"
    await a.series()
    before = await a.checkpoint()
    await a.page.evaluate(empty)
    await a.fix(advance_position(O, .6, 90, 230), .6, 90)
    s = await a.checkpoint()
    assert s["saved"]["now"][:-1] == before["points"] and "not saved" not in (await a.words("#dpW")).lower()
    await a.page.evaluate(empty)
    await a.dp("end")
    await a.press("#toast .undo")
    assert (await a.read())["points"] == s["points"]
    assert (await a.reload())["points"] == s["points"]


async def folded_ahead(a):
    # The line was about to enter closed water when the GPS went: the folded button goes on saying both, and in Next pass that the GPS is gone.
    await a.series()
    await a.dp("x")
    assert await a.words("#driftBack") == "Closed"
    await a.tick(68)
    label = await a.page.locator("#driftBack").get_attribute("aria-label")
    assert (await a.words("#driftBack")).split() == ["Closed", "No", "GPS"], await a.words("#driftBack")
    assert "closed water" in label and "No GPS" in label, label
    assert await a.page.locator("#driftBack").evaluate("e => e.classList.contains('shut') && e.scrollWidth <= e.clientWidth && e.scrollHeight <= e.clientHeight")
    a.areas = []
    await a.reload()
    await a.dp("go-next")
    await a.tick(1)
    await a.dp("go-pass")
    assert await a.words("#driftBack") == "No GPS", await a.words("#driftBack")
    await a.press("#driftBack")
    assert "No GPS" in await a.words("#dpW"), await a.words("#dpW")


async def clock_back_after_other_tab(a):
    # The other tab saved last, then the clock is set back: this tab's new positions are saved over that copy, and Undo keeps them.
    await a.series()
    await a.checkpoint()
    theirs = (await other_tab_saved(a))["t"]
    await a.page.clock.set_system_time(clock_at(theirs - 600000 + 60000))
    await a.tick()
    for t in range(230, 291, 10):
        await a.fix(advance_position(O, .6, 90, t), .6, 90)
        await a.tick(10)
    s = await a.checkpoint()
    assert s["saved"]["seen"] < theirs and len(s["saved"]["now"]) >= 6, len(s["saved"]["now"])
    await a.dp("end")
    await a.press("#toast .undo")
    assert (await a.read())["points"] == s["points"]
    assert (await a.reload())["points"] == s["saved"]["now"]


async def clock_back_cached(a):
    # The phone hands over its last position again just after the clock was set back: that is not where the boat is now.
    await a.series()
    before = await a.checkpoint()
    await a.page.clock.set_system_time(clock_at(before["now"] - 300000))
    await a.tick()
    old = before["points"][-1]
    await a.page.evaluate("""k => giveBoat({ coords: { latitude: k.lat, longitude: k.lon, accuracy: 6, speed: .3, heading: 90 }, timestamp: k.t })""", old)
    await a.tick()
    assert "clock changed" in await a.words("#dpW") and (await a.read())["stage"] == "lost"
    # An older one yet doesn't move the boat on the map either.
    boat = "() => { let at; sfcT.map.eachLayer(l => { if (l.options.icon?.options.className === 'boat') at = l.getLatLng(); }); return [at.lat, at.lng]; }"
    drawn = await a.page.evaluate(boat)
    await a.page.evaluate("""k => giveBoat({ coords: { latitude: k.lat, longitude: k.lon, accuracy: 6, speed: .3, heading: 90 }, timestamp: k.t })""", before["points"][0])
    assert await a.page.evaluate(boat) == drawn == [old["lat"], old["lon"]]
    await a.page.evaluate("""k => giveBoat({ coords: { latitude: k.lat, longitude: k.lon, accuracy: 6, speed: .3, heading: 90 }, timestamp: k.t })""", old)
    await a.tick()
    assert (await a.read())["stage"] == "lost"
    await a.fix(advance_position(O, .6, 90, 240), .6, 90)
    await a.tick()
    assert (await a.read())["stage"] == "wait"


async def ended_while_emptied(a):
    # The store was emptied while nothing could be written, and the drift was ended in another tab: it doesn't take itself back.
    await a.series()
    await a.checkpoint()
    owner = await a.page.evaluate("JSON.parse(localStorage.getItem('sfc.driftOwner'))")
    await a.page.evaluate("""() => { localStorage.removeItem('sfc.drift'); localStorage.removeItem('sfc.driftOwner');
        window.realSet = Storage.prototype.setItem; Storage.prototype.setItem = () => { throw new Error('full'); }; }""")
    await a.tick(13)
    await a.page.evaluate("o => { Storage.prototype.setItem = window.realSet; localStorage.setItem('sfc.driftOwner', JSON.stringify('-' + o.slice(1))); }", owner)
    await a.tick(13)
    await a.tick()
    s = await a.read()
    assert s["watches"] == 0 and s["saved"] is None


BLOCK = "() => { window.realSet = Storage.prototype.setItem; Storage.prototype.setItem = () => { throw new Error('full'); }; }"
UNBLOCK = "() => { Storage.prototype.setItem = window.realSet; }"


async def begun_while_full(a):
    # Nothing could be written just as Undo, or a new drift's Start, was tapped: once it can be again, the drift is saved.
    await a.series()
    await a.checkpoint()
    await a.dp("end")
    await a.page.evaluate(BLOCK)
    await a.press("#toast .undo")
    await a.tick(13)
    assert "not saved" in (await a.words("#dpW")).lower()
    await a.page.evaluate(UNBLOCK)
    s = await a.checkpoint()
    assert "not saved" not in (await a.words("#dpW")).lower()
    assert (await a.reload())["points"] == s["points"]
    await a.dp("end")
    await a.page.evaluate(BLOCK)
    await a.start()
    await a.fix(O, .6, 90)
    await a.tick(13)
    await a.page.evaluate(UNBLOCK)
    s = await a.checkpoint()
    assert "not saved" not in (await a.words("#dpW")).lower()
    assert (await a.reload())["points"] == s["points"]


async def clock_back_stamps_ahead(a):
    # A phone whose GPS stamps run two seconds ahead of its own clock: after the clock is set back, the boat is followed again
    # from the second position on, and a closed area it drifts into is said.
    async def give(t):
        lat, lon = advance_position(O, .6, 90, t)
        await a.page.evaluate("""([latitude, longitude]) => giveBoat({ coords: { latitude, longitude, accuracy: 6, speed: .3, heading: 90 },
            timestamp: Date.now() + 2000 })""", [lat, lon])
    await a.start()
    for t in range(0, 211, 10):
        await give(t)
        await a.tick(10)
    assert (await a.read())["stage"] == "drift" and "inside Ahead" not in await a.words("#dpR")
    now = (await a.read())["now"]
    await a.page.clock.set_system_time(clock_at(now - 1200000))
    await a.tick()
    for t in range(230, 471, 10):
        await give(t)
        await a.tick(10)
        assert t < 240 or (await a.read())["stage"] in ("wait", "drift"), (t, await a.read())
    assert "inside Ahead" in await a.words("#dpR"), await a.words("#dpR")


async def clock_back_other_tab_goes_on(a):
    # Two tabs, the clock set back, and only the other one got positions since: this one leaves that newer copy alone, and End and
    # Undo here bring it back. (What the other tab saves is written straight in, as in other_tab_saved.)
    await a.series()
    before = await a.checkpoint()
    await a.page.clock.set_system_time(clock_at(before["now"] - 300000))
    await a.tick()
    theirs = await a.page.evaluate("""([lat, lon]) => {
        const k = JSON.parse(localStorage.getItem('sfc.drift')), t = Date.now();
        k.passes.push(k.now); k.now = [0, 1, 2, 3].map(i => ({ lat, lon: lon + i * 1e-5, t: t - 40000 + i * 10000 }));
        k.seen = t - 10000; k.ahead = 0; localStorage.setItem('sfc.drift', JSON.stringify(k)); return k;
    }""", list(advance_position(O, .6, 90, 260)))
    await a.tick(13)
    await a.tick(13)
    assert (await a.read())["saved"] == theirs
    await a.dp("end")
    await a.press("#toast .undo")
    assert (await a.read())["points"] == theirs["now"]


async def clock_back_into_gap(a):
    # The other tab saved a minute more than this one got, and the clock is set back to a time in that minute: it is still one pass,
    # saved as one, and Undo has all of it.
    await a.series()
    await a.checkpoint()
    await a.tick(60)
    more = [dict(zip(("lat", "lon"), advance_position(O, .6, 90, t))) for t in range(220, 281, 10)]
    theirs = await a.page.evaluate("""more => {
        const k = JSON.parse(localStorage.getItem('sfc.drift')), last = k.seen;
        more.forEach((p, i) => k.now.push({ ...p, t: last + (i + 1) * 10000 }));
        k.seen = last + more.length * 10000; localStorage.setItem('sfc.drift', JSON.stringify(k)); return k;
    }""", more)
    await a.page.clock.set_system_time(clock_at(theirs["seen"] - 5000))
    await a.tick(1)
    await a.dp("end")
    await a.press("#toast .undo")
    s = await a.read()
    assert s["points"] == theirs["now"] and not (await a.page.evaluate("sfcT.drift.D.watch.passes.length")), len(s["points"])
    await a.tick(13)
    assert (await a.reload())["points"] == theirs["now"]


async def rules_late(a):
    # The drift began before the reserves had loaded. It says the lines aren't checked, and once they load the guess is checked too.
    await a.start()
    await a.fix(O, .6, 90)
    await a.tick()
    assert "isn’t checked against the reserves" in await a.words("#dpR"), await a.words("#dpR")
    a.areas = [area("Channel", .00108, .00129)]
    for _ in range(5):
        await a.page.clock.run_for(11000)
        await a.fix(O, 0, 90)
    await a.page.wait_for_function("() => (sfcT.drift.D.said.red.some(x => x.area))")
    said = await a.words("#dpR")
    assert "first guess enters Channel" in said and "isn’t checked" not in said, said


async def rules_late_no_gps(a):
    # The same with no position yet.
    await a.start()
    await a.tick()
    assert "isn’t checked against the reserves" in await a.words("#dpR"), await a.words("#dpR")


async def clock_back_between(a):
    # The other tab saved one position this one missed, this one got a later one, and the clock was set back to between the two:
    # End and Undo here keep both, and none of them is called the boat's place now.
    await a.series()
    await a.checkpoint()
    theirs = await other_tab_saved(a)
    await a.tick(1)
    await a.page.clock.run_for(4000)
    mine = advance_position(O, .6, 90, 233)
    await a.fix(mine, .6, 90)
    t = (await a.read())["points"][-1]["t"]
    assert t > theirs["t"]
    await a.page.clock.set_system_time(clock_at(theirs["t"] + 1500))
    await a.dp("end")
    await a.press("#toast .undo")
    s = await a.read()
    assert theirs in s["points"] and s["points"][-1]["t"] == t and len(s["points"]) == 24, len(s["points"])
    assert s["stage"] == "lost"


CASES = (first_guess, ages, expired_reload, clock_recovery, manual, engine, first_fix, tabs, quota, undo, delayed, sparse, dense, folded, folded_toolbar,
         expiry_other_tab, expiry_renewed, stale_undo, stale_undo_before_fix, stale_checkpoint, stale_end_undo, clock_second_reload, quota_undo, quota_clock,
         stale_clock_undo, reloaded_clock_undo, equal_clock_checkpoint, legacy_quota_clock,
         second_tab_closed, clock_back, clock_back_little, end_refused, cleared, remove_from_phone, folded_ahead,
         clock_back_after_other_tab, clock_back_cached, ended_while_emptied,
         begun_while_full, clock_back_stamps_ahead, clock_back_other_tab_goes_on,
         clock_back_into_gap, clock_back_between, rules_late, rules_late_no_gps)


async def run(base, cases):
    failed = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(args=ARGS)
        print("Chromium", browser.version)
        for case in cases:
            ctx = await browser.new_context(service_workers="block", is_mobile=True, has_touch=True,
                                            device_scale_factor=2 if case == folded_toolbar else 1,
                                            reduced_motion="reduce", timezone_id="America/Los_Angeles")
            await ctx.route("**/*", lambda r: r.abort())
            await ctx.route_web_socket("**/*", lambda ws: ws.close())
            page = await ctx.new_page()
            page.set_default_timeout(7000)
            a = (ToolbarMap if case == folded_toolbar else Map)(page, base)
            if case == first_guess:
                a.areas = [area("Channel", .00108, .00129)]
            elif case in (rules_late, rules_late_no_gps):
                a.areas = None
            elif case == folded_ahead:
                a.areas = [area("Ahead", .0022, .0026)]
            elif case == clock_back_stamps_ahead:
                a.areas = [area("Ahead", .0009, .0030)]
            elif case in (folded, folded_toolbar):
                a.areas = [area("Box", -.0016, .0016)]
            try:
                await a.open(chart_only=True)
                await case(a)
                assert not a.errors, a.errors
                print("PASS", case.__name__, flush=True)
            except Exception:
                failed += 1
                print("FAIL", case.__name__, flush=True)
                traceback.print_exc()
            finally:
                await ctx.close()
        await browser.close()
    print(f"{len(cases)-failed} passed, {failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    by_name = {case.__name__: case for case in CASES}
    selected = [by_name[name] for name in sys.argv[1:]] or CASES
    with serve(Path(__file__).resolve().parents[1]) as url:
        sys.exit(asyncio.run(run(url, selected)))
