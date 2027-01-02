"""A tropical storm near the harbor is named on Home, the Notices card and the map's header, whatever other warnings are out
(spec: A tropical storm shows beside a warning). A made-up storm; the local fixture with all outside requests blocked."""
import asyncio
import datetime as dt
import json
import os
import re
from pathlib import Path
import sys

from playwright.async_api import async_playwright
from still_boxes import still_boxes
import patient   # waits count the page's own time

import test_trip_restrictions as T
from test_warning_order import alert, OFF, NOW

BASE = T.BASE
SHOTS = os.getenv("STORM_SHOTS")
NAME = "Hurricane Testy"
CABO = json.load(open(Path(__file__).parent / "fixtures" / "storms_test.json"))   # its track ends about 480 nm from San Diego
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
GALE, SCA = alert("Gale Warning", -2, 30, OFF), alert("Small Craft Advisory", -2, 40, OFF)


def storm(near=True, hours=1, track=None):
    """The made-up storm, headed for San Diego or staying off Cabo, in a file built `hours` ago."""
    d = json.loads(json.dumps(CABO))
    d["built"] = (NOW - dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%MZ")
    if track is not None:
        d["storms"][0]["track"] = track
    elif near:
        d["storms"][0]["track"] += [{"lat": 29.0, "lon": -116.0, "t": "2027-04-18 12:00 PM Sun", "kt": 45, "cls": "Tropical Storm"}]
    return d


async def open_home(b, alerts=(), storms=None, look="day", width=390, height=844, view=None):
    ctx = await b.new_context(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True, device_scale_factor=2 if SHOTS else 1, timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    patient.limit(pg, 15000)
    pg.on("pageerror", lambda e: T.errors.append(str(e)[:150]))
    await pg.clock.set_fixed_time(NOW)
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route("**/sw.js", lambda r: r.abort())
    async def nws(route):
        if isinstance(alerts, asyncio.Event):   # no answer until it's set
            await alerts.wait()
            await route.abort()
        elif alerts is None:
            await route.abort()
        else:
            await route.fulfill(json={"type": "FeatureCollection", "updated": NOW.isoformat(), "features": list(alerts)}, headers={"Access-Control-Allow-Origin": "*"})
    await pg.route("https://api.weather.gov/alerts/active*", nws)
    await pg.route("**/data/storms.json*", lambda r: r.fulfill(json=storm() if storms is None else storms))
    state = {"port": 3, **LOOKS[look]}
    await pg.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.state', JSON.stringify(%s));" % json.dumps(state)
                             + ("sessionStorage.setItem('sfc.view', '%s');" % json.dumps(view) if view else ""))
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await pg.wait_for_timeout(700)
    return pg


READ = """() => { const c = document.querySelector('#warnChip'), rows = c.hidden ? [] : [...c.querySelectorAll('.ht > span')], s = document.querySelector('#stamp');
  return { home: rows.map(r => r.classList.contains('trackNotice') ? r.textContent.replace(/ ›$/, '') : r.querySelector('b').textContent), red: rows.map(r => r.classList.contains('warning')), detail: rows.map(r => r.classList.contains('trackNotice') ? '' : r.querySelector('small').textContent), say: c.getAttribute('aria-label') || '',
    cut: rows.some(r => [...r.children].some(e => e.scrollWidth > e.clientWidth + 1)) || document.documentElement.scrollWidth > innerWidth,
    stamp: s.textContent.trim(), stampCut: false, stampRed: s.classList.contains('warn'), stampSay: s.getAttribute('aria-label') || '' }; }"""


# The map's header: a line each for the warning, the storm and the data's age. Is one cut or pushed out of the pill? (A long warning may take a second line; a storm's name may not end in "…".)
CUT = """(() => { const s = document.querySelector('#stamp'), p = s.getBoundingClientRect(), lines = [...s.querySelectorAll('.sl > *')];
  if (!p.height || s.scrollHeight > s.clientHeight + 1 || s.scrollWidth > s.clientWidth + 1 || lines.length < 2 || !/Temps/.test(lines[lines.length - 1].textContent)) return true;
  return lines.some(e => { const r = e.getBoundingClientRect(); return r.top < p.top - 1 || r.bottom > p.bottom + 1 || r.height > (e.classList.contains('wrap') ? 37 : 24) || r.width < 70 || e.scrollWidth > e.clientWidth + 1; }); })()"""


def kinds(titles):   # Home's notice names the warning and when ("Gale Warning now, until Fri 4 PM", "Gale Warning, Sat 6 AM to Sun 2 AM"); one without its time stays as it is, and fails below
    return [re.sub(r"^((?:Gale|Storm) Warning|Small Craft Advisory)(?: now, until \w{3} \d+ [AP]M|, \w{3} \d+ [AP]M to \w{3} \d+ [AP]M)$", r"\1 (timed)", t) for t in titles]


async def read(pg):
    await T.home(pg)
    r = await pg.evaluate(READ)
    r["home"] = kinds(r["home"])
    await pg.evaluate("document.querySelector('#mapTile').click()")
    await pg.wait_for_timeout(300)
    await still_boxes(pg, "body[data-sec=map] #stamp")
    r["stampCut"] = await pg.evaluate(CUT)
    await T.home(pg)
    await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
    await pg.wait_for_timeout(300)
    r.update(await pg.evaluate("""() => { const c = document.querySelector('#hpage [data-card=warn]');
      return { lab: c.querySelector('.hclab').textContent, sum: c.querySelector('.hcsum').textContent, cardRed: c.classList.contains('red'), list: document.querySelector('#alertBox').textContent }; }"""))
    return r


async def main():
    check = T.check
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def case(alerts, **kw):
            pg = await open_home(b, alerts, **kw)
            r = await read(pg)
            await pg.context.close()
            return r
        for tag, alerts, home, lab in (
                ("no warning", (), [NAME], NAME),
                ("a small craft advisory", (SCA,), [NAME, "Small Craft Advisory (timed)"], "Small craft advisory offshore"),
                ("a gale now", (GALE,), ["Gale Warning (timed)", NAME], "Gale warning offshore"),
                ("a gale offshore and an advisory inshore", (GALE, alert("Small Craft Advisory", -2, 40, "PZZ740")), ["Gale Warning (timed)", NAME], "Gale warning offshore"),
                ("a gale in two days", (alert("Gale Warning", 40, 60, OFF),), [NAME, "Gale Warning (timed)"], NAME)):
            r = await case(alerts)
            check(f"{tag}: Home names the storm, in its place", r["home"] == home, r["home"])
            check(f"{tag}: the storm is red there, with where to read more", NAME in r["home"] and r["red"][r["home"].index(NAME)] and "advisory" in r["detail"][r["home"].index(NAME)], r)
            if len(alerts) == 2:
                check(f"{tag}: the advisory is named under the gale", "Small Craft Advisory now" in r["detail"][0] and "Small Craft Advisory now" in r["say"], r["detail"])
            check(f"{tag}: a screen reader hears it", NAME in r["say"], r["say"])
            check(f"{tag}: the Notices card is headed as before, and names the storm", r["lab"] == lab and (r["lab"] + r["sum"]).count(NAME) == 1 and r["cardRed"], (r["lab"], r["sum"]))
            check(f"{tag}: the map's header names it", NAME in r["stamp"] and not r["stampCut"] and NAME in r["stampSay"] and r["stampRed"], (r["stamp"], r["stampSay"]))
            if alerts == (GALE,):
                check(f"{tag}: the header has the gale first", 0 <= r["stamp"].find("Gale warning offshore") < r["stamp"].find(NAME) and "Gale warning offshore" in r["stampSay"], r["stamp"])
            check(f"{tag}: the Notices list has it, with the advisory", NAME in r["list"] and "advisory" in r["list"], r["list"][:400])
        north = [34.9, -121.5, 9]   # the map was left up the coast, over 400 nm from the end of the track
        pg = await open_home(b, (), view=north)
        at = await pg.evaluate("document.querySelector('#stamp') && sfcT.map.getCenter()")
        r = await read(pg)
        await pg.context.close()
        check("map moved away: Home, the card and the header still name the storm near the harbor", at["lat"] > 34.5 and r["home"] == [NAME] and r["lab"] == NAME and NAME in r["stamp"], (at, r))
        for tag, kw in (("storm far away", {"storms": storm(near=False)}), ("storm file 13 hours old", {"storms": storm(hours=13)})):
            r = await case((GALE,), **kw)
            expected = ["Gale Warning (timed)"]
            if "old" in tag:
                expected.append("Storm tracks hidden · Data 12+ hours old")
            check(f"{tag}: the storm name is gone and the gale stays first", "Hurricane" not in "".join(r["home"]) + r["lab"] + r["sum"] + r["stamp"] and r["home"] == expected, r)
            check(f"{tag}: the Notices list still tells it", ("Storm tracks not updated since" in r["list"]) if "old" in tag else NAME in r["list"], r["list"][:400])
        # The gale in the harbor's waters now, the storm, then a warning that's days off
        r = await case((alert("Gale Warning", -3, 30, "PZZ740"), alert("Storm Warning", 60, 80, OFF)))
        check("a gale now and a storm warning in three days: one line with both, before the tropical storm", r["home"] == ["Storm Warning (timed)", NAME] and "Gale Warning now" in r["detail"][0], (r["home"], r["detail"]))
        r = await case((alert("Gale Warning", 5, 30, OFF),))
        check("a gale due in five hours still comes first", r["home"] == ["Gale Warning (timed)", NAME], r["home"])
        # Two storms, the weak one nearer
        two = storm()
        two["storms"].append({**two["storms"][0], "id": "ep982026", "name": "Weaky", "kind": "Tropical Depression", "kt": 30, "lat": 31.5, "lon": -118.0, "track": []})
        r = await case((GALE,), storms=two)
        check("two storms: Home and the card name both, the stronger first, and the header the stronger", r["home"] == ["Gale Warning (timed)", NAME, "Tropical Depression Weaky"]
              and 0 <= r["sum"].find(NAME) < r["sum"].find("Weaky") and NAME in r["stamp"], r)
        r = await case((), storms=two)
        check("two storms, no warning: the card names both", r["lab"] == NAME and "Weaky" in r["sum"], (r["lab"], r["sum"]))
        # A forecast track that only comes within 400 nm between two of its points
        between = [{"lat": 27.6, "lon": -122.6, "t": "a", "kt": 60}, {"lat": 25.2, "lon": -117.6, "t": "b", "kt": 60}]
        far = storm(track=between)
        far["storms"][0].update(lat=27.9, lon=-124.0)
        pg = await open_home(b, (), storms=far)
        nm = await pg.evaluate("([a, b]) => [a, b].map(q => Math.round(sfcT.map.distance([q.lat, q.lon], [32.67, -117.24]) / 1852))", between)
        r = await read(pg)
        await pg.context.close()
        check("a storm that passes near between two forecast points is named", min(nm) > 400 and r["home"] == [NAME], (nm, r["home"]))
        # A damaged entry doesn't take the good ones with it
        bad = storm()
        bad["storms"][0]["track"].insert(1, {"t": "no place"})
        bad["storms"].insert(0, {"id": "x", "name": "Placeless", "kind": "Hurricane"})
        r = await case((GALE,), storms=bad)
        check("a damaged storm entry: the good one is still named", NAME in r["home"] and NAME in r["list"], r)
        check("a damaged storm entry: the list says some couldn't be read", "Some storm tracks couldn’t be checked" in r["list"], r["list"][:400])
        # Damaged parts: a date, a strength and a point of the cone nobody can read
        bad = storm()
        bad["storms"][0].update(updated="soon", kt=None)
        bad["storms"][0]["cone"].insert(2, None)
        bad["storms"].append({**bad["storms"][0], "id": "ep982026", "name": "Weaky", "kind": "Tropical Depression", "kt": 25})
        r = await case((GALE,), storms=bad)
        check("damaged parts: the storm and the gale are on every screen, a hurricane of unknown strength before a depression", r["home"] == ["Gale Warning (timed)", NAME, "Tropical Depression Weaky"]
              and "Gale Warning" in r["list"] and NAME in r["list"] and "2 storms: " + NAME in r["stamp"] and "Weaky" in r["stampSay"], r)
        # Its track didn't download, but the cone reaches the harbor
        d = storm(track=[])
        d["storms"][0].update(lat=24.0, lon=-109.0, cone=[[24.0, -108.5], [33.5, -116.5], [33.5, -119.0], [24.0, -109.5]])
        r = await case((), storms=d)
        check("no track, but the cone reaches the harbor: the storm is named", r["home"] == [NAME], r["home"])
        # A file from the future, or one that isn't a storm file, on the first load
        for tag, d in (("a file dated next year", {**storm(), "built": "2028-04-15T17:00Z"}), ("an empty file", {}), ("another version", {**storm(), "v": 2})):
            r = await case((GALE,), storms=d)
            check(f"{tag}: not shown as current, and the list says it wasn't checked", r["home"] == ["Gale Warning (timed)"] and "Storm tracks couldn’t be checked" in r["list"], r)
        # The Weather Service hasn't answered yet
        gate = asyncio.Event()
        pg = await open_home(b, gate)
        r = await read(pg)
        gate.set()
        await pg.context.close()
        check("warnings still on their way: the storm isn't alone on Home", r["home"] == [NAME, "Checking marine warnings"], r["home"])
        # The Weather Service can't be reached: a storm doesn't stand in for warnings nobody read
        pg = await open_home(b, None)
        r = await read(pg)
        await pg.context.close()
        check("warnings not read: Home names the storm and says so", len(r["home"]) == 2 and r["home"][0] == "Warnings couldn’t be checked" and "Check NWS".lower() in r["detail"][0].lower() and r["home"][1] == NAME, r["home"])
        # The page stays open 13 hours and the storm file can't be read again
        for tag, how in (("no signal", lambda q: q.abort()), ("a server error", lambda q: q.fulfill(status=500, body="no")),
                         ("the phone's saved copy", lambda q: q.fulfill(json=storm(), headers={"X-SFC-Saved": "1"})), ("an empty file", lambda q: q.fulfill(json={}))):
            pg = await open_home(b, ())
            await pg.unroute("**/data/storms.json*")
            await pg.route("**/data/storms.json*", how)
            await pg.evaluate("sfcT.loadStorms()")
            await pg.wait_for_timeout(300)
            r = await read(pg)
            check(f"{tag} an hour later: the storm stays, and the list says it wasn't checked", r["home"][:1] == [NAME] and "couldn’t be checked" in r["list"], r)
            await pg.clock.set_fixed_time(NOW + dt.timedelta(hours=13))
            await pg.evaluate("sfcT.loadStorms()")
            await pg.wait_for_timeout(300)
            r = await read(pg)
            check(f"{tag} 13 hours later: it isn't shown as current", NAME not in "".join(r["home"]) + r["lab"] + r["sum"] + r["stamp"] and "Storm tracks not updated since" in r["list"], r)
            await pg.context.close()
        # Nothing is asked again: the file just turns 12 hours old
        pg = await open_home(b, (GALE,))
        await pg.clock.set_fixed_time(NOW + dt.timedelta(hours=11, minutes=5))
        await pg.evaluate("window.dispatchEvent(new Event('online'))")   # what the 30-second timer runs
        await pg.wait_for_timeout(300)
        r = await read(pg)
        tags = await pg.evaluate("document.querySelectorAll('.stormtag').length")
        check("the file turns 12 hours old: every screen and the map drop the storm, and the list says since when", NAME not in "".join(r["home"]) + r["lab"] + r["sum"] + r["stamp"] + r["list"]
              and "Storm tracks not updated since" in r["list"] and tags == 0 and not await pg.evaluate("!!document.querySelector('#stamp .sl .st, #stamp .ic-storm')"), (r, tags))
        await pg.context.close()
        pg = await open_home(b, (alert("Gale Warning", -2, 30, OFF, sure="Possible"),), width=320)
        r = await read(pg)
        await pg.context.close()
        check("a gale that may not apply, 320 wide: its name comes first in the header", re.match(r"\s*Gale warning offshore · may apply", r["stamp"]) and "May apply" in r["stampSay"], r["stamp"])
        for w, warn, kind in ((320, GALE, "Tropical Storm"), (320, alert("Special Marine Warning", -1, 3, OFF), "Tropical Depression"), (390, alert("Hazardous Seas Warning", 2, 30, OFF), "Tropical Storm")):
            d = storm()
            d["storms"][0]["kind"] = kind
            pg = await open_home(b, (warn,), storms=d, width=w)
            await pg.evaluate("document.querySelector('#mapTile').click()")
            await pg.wait_for_timeout(300)
            r = await pg.evaluate("[...document.querySelectorAll('#stamp .sl > b')].map(e => e.textContent.trim())")
            check(f"{warn['properties']['event']} and a {kind.lower()}, {w} wide: a line each in the map's header", len(r) == 2 and r[1] == f"{kind} Testy" and not await pg.evaluate(CUT), r)
            await pg.context.close()
        for look in LOOKS:
            for w, h in ((320, 568), (390, 844)):
                pg = await open_home(b, (GALE, SCA, alert("Gale Warning", -3, 30, "PZZ740")), look=look, width=w, height=h)
                r = await pg.evaluate(READ)
                r["home"] = kinds(r["home"])
                check(f"{look}, {w} wide: gales and the storm fit", r["home"] == ["Gale Warning (timed)", NAME] and "Small Craft Advisory now" in r["detail"][0] and not r["cut"], r)
                if SHOTS:
                    await pg.screenshot(path=f"{SHOTS}/home-{look}-{w}.png")
                await pg.evaluate("document.querySelector('#mapTile').click()")
                await pg.wait_for_timeout(1500 if SHOTS else 300)
                check(f"{look}, {w} wide: both fit in the map's header", not await pg.evaluate(CUT), r["stamp"])
                if SHOTS:
                    await pg.screenshot(path=f"{SHOTS}/map-{look}-{w}.png")
                await pg.context.close()
        await b.close()
    print("FAILED: " + "; ".join(T.errors) if T.errors else "all storm banner checks passed")
    raise SystemExit(bool(T.errors))


if __name__ == "__main__":
    asyncio.run(main())
