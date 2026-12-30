"""Five wordings a first-time user misread (spec: "First look: five small fixes", Dec 29, 2026; Kyle: "Yes, all five").

1. Trip Plan says the result of the marine warnings check, and only when it knows it: the zones of the harbor and every stop are known, the
   answer is complete and under 30 minutes old, and no warning loaded touches them. A feed time alone cannot establish trip coverage.
2. Home's waves fall back to the saved forecast as the wind does, always labeled a forecast.
3. Go To's depth tile says CHART DEPTH.
4. Trip Plan says when the return is after sunset, on screen without a tap; never in a share with a saved spot in it.
5. Home's tide says it is the next one: NEXT TIDE, HIGH. ("NEXT HIGH" as the big word made the row taller under a gale, and a tap on a tile could miss.)
Made-up trips, warnings and forecasts only.   python3 tools/run_gate.py --only test_first_look.py"""
import asyncio
import datetime as dt
import json
import re

import test_plan_short as PS
import test_trip_restrictions as T
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

check, errors, choose, gale = T.check, T.errors, T.choose, T.gale
APR, DEC = T.APR, T.DEC
NONE = re.compile(r"No marine warnings found for the harbor’s or stops’ forecast zones, checked [^.]*? PT\.")
OLD = re.compile(r"Marine warnings checked [^.]*? PT\.")
ROUTE = "Checked forecast zones, not an exact route."
FEED = re.compile(r"Warning feed as of [^.]*?\d:\d\d [AP]M PT\.")
CALLS_IT = re.compile(r"\b(safe|all clear|good to go|no danger)\b", re.I)
SECRET = [dict(id="m", name="Secret", type="pin", lat=33.36, lon=-117.62)]


def incomplete(text):
    return (FEED.search(text) and "Marine warnings not checked. Check NWS before leaving." in text
            and not NONE.search(text) and not OLD.search(text) and "Checked forecast zones" not in text
            and not CALLS_IT.search(text))


def said(tag, r, none):
    for where, text in (("on screen", r["seen"]), ("shared", r["share"])):
        check(f"{tag}, {where}: {'says none were found' if none else 'keeps the plain words'}",
              bool(NONE.search(text)) == none and not CALLS_IT.search(text), [m.group() for m in re.finditer(r"[^.]*warnings (?:found|checked)[^.]*\.", text)] or text[:500])


async def warnings(b):
    trip = choose("Yellowtail", "50")
    pg = await PS.open_plan(b, APR)
    r = await PS.plan(pg, "clean check", trip)
    said("a finished check with nothing in these zones", r, True)
    check("the result never stands without what was checked", ROUTE in r["seen"] and ROUTE in r["share"], r["seen"][:900])
    check("a later day says more can come", "More can be issued before the trip." in r["seen"], r["seen"][:900])
    check("one line, not both", not OLD.search(r["seen"]), r["seen"][:900])
    # the same open plan 40 minutes on: the check is too old and the next one gets no answer
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.unroute("https://api.weather.gov/alerts/active*")
    await pg.route("https://api.weather.gov/alerts/active*", lambda q: q.abort())
    await pg.clock.set_fixed_time(APR + dt.timedelta(minutes=40))
    await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=20000); await pg.wait_for_timeout(300)
    old = await pg.evaluate(PS.SEEN)
    check("a check over 30 minutes old: no result", not NONE.search(old) and re.search("unverified|update failed", old), old[:900])
    await pg.context.close()

    for tag, zones, start, end in (("a gale on the trip", ["PZZ740"], -2, 72), ("a gale in these zones that ends before the trip", ["PZZ740"], -2, 3)):
        pg = await PS.open_plan(b, APR, alerts=gale(APR, zones, start, end))
        r = await PS.plan(pg, tag, trip)
        said(tag, r, False)
        await pg.context.close()
    pg = await PS.open_plan(b, APR, alerts={"features": [{"properties": {"event": "Gale Warning", "geocode": {"UGC": []}}}]})
    r = await PS.plan(pg, "zone missing", trip)
    said("a warning with no zone given", r, False)
    await pg.context.close()

    pg = await PS.open_plan(b, APR, port="Ensenada")
    r = await PS.plan(pg, "Ensenada", trip)
    said("Mexican waters, outside the feed", r, False)
    await pg.context.close()
    pg = await PS.open_plan(b, APR, marks=[dict(id="m", name="Farbank", type="pin", lat=31.9, lon=-118.4)], only=["f43"], port="Point Loma")   # past the coastal zones
    r = await PS.plan(pg, "past the zones", choose("Yellowtail", "80"))
    if any(s["mine"] for s in r["P"]["spots"]):
        check("a stop past the coastal zones, on screen: keeps the plain words", not NONE.search(r["seen"]), r["seen"][:900])
    else:
        check("a stop past the coastal zones was planned", False, [s["n"] for s in r["P"]["spots"]])
    await pg.context.close()
    # the zone shapes didn't load: nothing can say which zones the stops are in
    feed = dict(type="FeatureCollection", updated=APR.isoformat(), features=[])
    pg = await T.open_app(b, APR, alerts=feed)
    await pg.route("**/data/zones.json*", lambda x: x.abort())
    await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=55000); await T.to_plan(pg)
    await pg.evaluate("f => sfcT.plan.fix(f)", PS.CALM)
    r = await PS.plan(pg, "no zone shapes", trip)
    said("the zone map didn't load", r, False)
    for where in ("seen", "share"):
        check("no shapes, no positive check in " + where, incomplete(r[where]), r[where][:900])
    await pg.context.close()
    # a saved spot in the plan: the share must not tell whether its zone is known
    pg = await PS.open_plan(b, APR, marks=SECRET, only=["f43"], alerts=feed)
    r = await PS.plan(pg, "saved spot", trip)
    check("a saved spot is in the plan", any(s["mine"] for s in r["P"]["spots"]), r["P"]["spots"])
    check("with a saved spot the share gives only the feed time and a caution",
          incomplete(r["share"]) and "Confirm warning areas along your course." in r["share"], r["share"][:900])
    check("with a saved spot the share doesn't say after sunset", "after sunset" not in r["share"], r["share"][:900])
    await pg.context.close()

    # A complete check for a US harbor cannot speak for a stop outside the feed.
    pg = await PS.open_plan(b, APR, port="Point Loma", only=["coronados"], alerts=feed)
    await pg.wait_for_function("""() => {
        const a = JSON.parse(localStorage.getItem('sfc.alerts'));
        return a && a.at === Date.now() && a.seen === a.at && !a.partial && !a.damaged
               && a.list.length === 0 && navigator.onLine;
    }""", timeout=12000)
    r = await PS.plan(pg, "Point Loma to Coronados", choose("Yellowtail", "50"))
    p = r["P"]
    stop = next((s for s in p["spots"] if s["n"] == "Coronado Islands (Islas Coronado)"), None)
    outside = stop and await pg.evaluate("""async ({lat, lon}) => {
        const q = sfcT.plan;
        return q.mex(lat, lon) && (await q.zoneAt(lat, lon)) === null && !!q.landDist(lat, lon);
    }""", stop)
    check("Point Loma picked public Coronados outside the loaded zones",
          p["departure"] == "Point Loma" and p["pick"] == "Yellowtail" and not p["advs"]
          and outside and not stop["inBay"] and not any(s["mine"] for s in p["spots"]), p["spots"])
    for view, text in (("Plan", r["seen"]), ("Share", r["share"])):
        check(f"Coronados {view} keeps the coverage warning and feed time without claiming a check",
              "Mexican waters are outside this marine alert feed" in text and incomplete(text)
              and not re.search(r"\bno marine warnings (?:were )?found\b", text, re.I)
              and not CALLS_IT.search(text), text[:1200])
    await pg.context.close()


async def sunset(b):
    pg = await PS.open_plan(b, DEC)
    for back, want, no in (("", r"Estimated return is (about \d+ (minutes|hours?)( \d+ minutes)?|just) after sunset\.", r"before sunrise"),
                           ("14:00", None, r"after sunset|before sunrise"),
                           ("19:45", r"Planned return is about \d hours?( \d+ minutes)? after sunset\.", r"before sunrise"),
                           ("03:30", r"Planned return is before sunrise\.", r"after sunset\.")):
        await pg.evaluate("v => { document.querySelector('#backTime').value = v; }", back)
        r = await PS.plan(pg, f"return {back or 'worked out'}", choose("Yellowtail", "50"))
        tag = f"return {back or 'worked out by the app'}"
        if want:
            check(f"{tag}: says so without a tap", re.search(want, r["seen"]), r["seen"][:1200])
        check(f"{tag}: says nothing else", not re.search(no, r["seen"].replace("at sunset", "")), r["seen"][:1200])
        m = re.search(r"is about (?:(\d+) hours? ?)?(?:(\d+) minutes )?after sunset", r["seen"])
        if m:   # against the two times beside it
            a, z = [(lambda x: (int(x[0]) % 12 + 12) * 60 + int(x[1]))(re.search(label + r" (?:\w{3} )?(\d+):(\d\d) PM", r["seen"]).groups()) for label in ("Sunset", "(?:Est\\. return|Return)")]
            check(f"{tag}: the minutes are right, to 5", abs(int(m.group(1) or 0) * 60 + int(m.group(2) or 0) - (z - a)) <= 3, (m.group(), a, z))
    await pg.context.close()

    # Dana Point, Sat Dec 12, sunset 4:45 PM Pacific. Read the first render
    # before Share, navigation or a tap on Planning details.
    warning = gale(DEC, ["PZZ740", "PZZ745", "PZZ750", "PZZ775"], 2, 40)
    for back, clock, feed, expected in (
            ("19:45", "7:45 PM", warning, "Planned return is about 3 hours after sunset."),
            ("23:30", "11:30 PM", None, "Planned return is about 6 hours 45 minutes after sunset."),
            ("00:00", "Sun 12:00 AM", None, "Planned return is before sunrise."),
            ("03:30", "Sun 3:30 AM", None, "Planned return is before sunrise.")):
        pg = await PS.open_plan(b, DEC, alerts=feed)
        try:
            tag = f"Pacific return {back}" + (" under a gale" if feed else "")
            await pg.evaluate("v => { document.querySelector('#backTime').value = v; }", back)
            stamp = await pg.evaluate("sfcT.plan.stamp()")
            await pg.evaluate(choose("Yellowtail", "25"))
            await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=stamp, timeout=20000)
            await pg.locator("#planOut .planverdict").first.wait_for(state="visible", timeout=10000)
            p = await pg.evaluate("sfcT.plan.last()")
            seen = await pg.evaluate(PS.SEEN)
            # Time cells may be folded. Use them only to verify the fixture.
            times = await pg.locator("#planOut .tripTimes").evaluate(r"""el => Object.fromEntries(
                [...el.querySelectorAll(':scope > div > div')].map(c => [c.querySelector('span').textContent,
                    c.querySelector('b').textContent.replace(/\s+/g, ' ').trim()]))""")
            check(f"{tag} has stops, the expected warning state and Pacific times",
                  p["departure"] == "Dana Point Harbor" and p["pick"] == "Yellowtail" and p["spots"]
                  and times.get("Sunset") == "4:45 PM" and times.get("Return") == clock
                  and any(a["event"] == "Gale Warning" for a in p["advs"]) == bool(feed), (times, p["advs"]))
            notices = re.findall(r"(?:Planned|Estimated) return is [^.]+\.", seen)
            check(f"{tag} shows one correct notice without a tap", notices == [expected], (notices, seen[:1200]))
            if feed:
                before = seen.partition(expected)[0]
                check(f"{tag} keeps the warning first and the trip details folded",
                      0 <= before.find("Gale Warning") < before.find("25 to 35 kt")
                      and "Planning details" in seen
                      and await pg.locator("#planOut details.planning-details:not([open])").count() == 1
                      and not any(s["n"] in seen for s in p["spots"])
                      and not re.search(r"calculated start|calc\. start|best bet", seen, re.I), seen[:1200])
        finally:
            await pg.context.close()


CELLS = """() => Object.fromEntries([...document.querySelectorAll('#line .hcell')].map(c => [c.querySelector('.hlab').textContent, { val: c.querySelector('.hval').textContent.trim(),
  sub: [...c.querySelectorAll('.hsub')].map(s => s.textContent.trim()), old: c.querySelector('.hsub').classList.contains('old'), wide: c.scrollWidth > c.clientWidth + 1 }]).concat([['said', document.querySelector('#line').getAttribute('aria-label')]]))"""
NOW = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)
MS = int(NOW.timestamp() * 1000)


def forecast(key, ft, age_h=0.3, grid=False, hours=24):
    t0 = MS - 3 * 3600000
    d = {"at": MS - int(age_h * 36e5), "updated": (NOW - dt.timedelta(hours=age_h)).isoformat(), "wind": [[t0 + i * 3600000, 3600000, 20] for i in range(24)], "dir": [], "gust": [],
         "wave": [[t0 + i * 3600000, 3600000, ft / 3.28084] for i in range(hours)] if ft is not None else []}
    if grid:
        d.update(src="grid", made=d["at"])
    return f"localStorage.setItem('sfc.{key}', {json.dumps(json.dumps(d))});"


async def open_home(b, extra="", wave=None, width=390, port=0):
    ctx = await b.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles", service_workers="block",
                              geolocation={"latitude": 33.40, "longitude": -117.72, "accuracy": 8}, permissions=["geolocation"])
    pg = await ctx.new_page(); patient.limit(pg, 20000)
    pg.on("pageerror", lambda e: errors.append(str(e)[:150]))
    await pg.clock.install(time=NOW)
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(T.BASE) else r.abort())
    await pg.route("https://api.tidesandcurrents.noaa.gov/**", PS.tides)

    async def buoys(route):
        resp = await route.fetch(); body = await resp.json()
        for s in body["stations"]:
            for k in ("waveFt", "waveT", "waveS"):
                s.pop(k, None)
        if wave:
            body["stations"].append({"id": "x", "n": "Sample buoy", "lat": 33.45, "lon": -117.70, "waveFt": wave[0], "waveS": 12, "waveT": (NOW - dt.timedelta(hours=wave[1])).strftime("%Y-%m-%dT%H:%MZ")})
        await route.fulfill(response=resp, json=body)
    await pg.route("**/data/now.json*", buoys)
    await pg.add_init_script("localStorage.setItem('sfc.test','1'); localStorage.setItem('sfc.portSet','1'); if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', JSON.stringify({ port: %d, navDash: true, speed: 20 })); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); %s" % (port, extra))
    await pg.goto(T.BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    for _ in range(300):   # a plain poll: frame-based waits stall under a pinned clock
        if await pg.evaluate("document.querySelectorAll('#line .hcell').length >= 4 && !/Loading/.test(document.querySelector('#line').textContent)"):
            break
        await asyncio.sleep(0.1)
    await pg.wait_for_timeout(800)
    return pg


async def home(b):
    pg = await open_home(b); key = await pg.evaluate("sfcT.home.fcKey()"); c = await pg.evaluate(CELLS)
    check("no buoy and no forecast: still None nearby", c["Waves"]["val"] == "—" and c["Waves"]["sub"] == ["None nearby"], c["Waves"])
    check("the tide says it's the next one", c.get("Next tide", {}).get("val") in ("HIGH", "LOW"), c)
    await pg.context.close()
    for tag, kw, want in (("waves forecast", dict(ft=4.2), ("4 FT", ["Forecast"], False, "forecast waves 4 feet")),
                          ("under a foot", dict(ft=0.3), ("<1 FT", ["Forecast"], False, "forecast waves under 1 foot")),
                          ("one foot", dict(ft=1.1), ("1 FT", ["Forecast"], False, "forecast waves 1 foot")),
                          ("the wind map's copy", dict(ft=4.2, grid=True), ("4 FT", ["Forecast, wind map"], False, "forecast waves 4 feet")),
                          ("too old", dict(ft=4.2, age_h=19), ("—", ["Over 18 h old"], True, None)),
                          ("no wave numbers", dict(ft=None), ("—", ["None nearby"], True, None)),
                          ("none for this hour", dict(ft=4.2, hours=2), ("—", ["None nearby"], True, None))):
        pg = await open_home(b, forecast(key, **kw)); c = await pg.evaluate(CELLS); w = c["Waves"]
        check(f"home, {tag}", (w["val"], w["sub"], w["old"]) == want[:3] and (want[3] is None or want[3] in c["said"].lower()) and (want[3] is not None or "forecast waves" not in c["said"].lower()), (w, c["said"]))
        if tag == "waves forecast":
            await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()"); await pg.wait_for_timeout(700)
            card = await pg.evaluate("document.querySelector('#hpage [data-card=now]')?.innerText.replace(/\\s+/g, ' ') || ''")
            check("Plan's Today says the waves are a forecast too", re.search(r"4 FT.{0,12}Forecast", card, re.I), card)
        await pg.context.close()
    for tag, wave, sub in (("fresh buoy", (3.1, 0.5), "12 s period"), ("older buoy", (3.1, 5), "5 h old")):
        pg = await open_home(b, forecast(key, 4.2), wave); w = (await pg.evaluate(CELLS))["Waves"]
        check(f"home, {tag} wins over the forecast", w["val"] == "3.1 FT" and w["sub"] == [sub], w); await pg.context.close()
    pg = await open_home(b, forecast(key, 4.2), (3.1, 13)); w = (await pg.evaluate(CELLS))["Waves"]
    check("home, a buoy over 12 hours old gives way to the forecast", w["val"] == "4 FT" and w["sub"] == ["Forecast"], w); await pg.context.close()
    for width in (320, 390):
        pg = await open_home(b, forecast(key, 4.2), width=width); c = await pg.evaluate(CELLS)
        out = await pg.evaluate("(() => { const l = document.querySelector('#line'), r = l.getBoundingClientRect(), v = [...l.querySelectorAll('.hcell')].map(c => c.getBoundingClientRect()); return { over: l.scrollWidth - l.clientWidth, right: innerWidth - Math.max(...v.map(x => x.right)), hit: v.some((x, i) => i && x.left < v[i - 1].right - 1) }; })()")
        check(f"home at {width}: the four cells fit side by side", out["over"] <= 1 and out["right"] >= 0 and not out["hit"] and not any(c[k]["wide"] for k in ("Wind", "Waves", "Water", "Next tide")), (out, c))
        if width == 390:   # a gale's wide wind cell: the longer label adds no line
            tall = await pg.evaluate("""() => { const c = [...document.querySelectorAll('#line .hcell')]; c[0].classList.add('hwarnc'); c[0].querySelector('.hval').innerHTML = '<span class="hrange">W 25–35 KN</span>'; c[0].querySelector('.hsub').textContent = 'Gale warning';
              c[1].querySelector('.hval').textContent = '—'; c[1].querySelector('.hsub').textContent = 'Over 12 h old'; const h = () => document.querySelector('#line').getBoundingClientRect().height, a = h(); c[3].querySelector('.hlab').textContent = 'Tide'; return [a, h()]; }""")
            check("home under a gale: the row is no taller than with the short label", tall[0] <= tall[1] + 1, tall)
        await pg.context.close()

    # Only the visible Waves subtitle counts. Wind and the spoken sentence also say Forecast.
    pg = await open_home(b, forecast(key, 4.2, age_h=13, grid=True))
    c = await pg.evaluate(CELLS)
    check("13 h grid waves keep the old style and spoken age", c["Waves"]["old"]
          and "forecast waves 4 feet, 13 hours old" in c["said"].lower(), (c["Waves"], c["said"]))
    for view, selector, label, value, sub in (
            ("Home", "#line .hcell", ".hlab", ".hval", ".hsub"),
            ("Today", "#hpage [data-card=now] .hcc", ".hccl", ".hccv", ".hccs")):
        if view == "Today":
            await pg.locator("#tiles [data-go=plan]").click(timeout=8000)
        row = pg.locator(selector).filter(has=pg.locator(label, has_text=re.compile("^Waves$", re.I)))
        await row.locator(sub).wait_for(state="visible", timeout=8000)
        detail = " ".join((await row.locator(sub).inner_text()).split())
        height = await row.locator(value).inner_text()
        check(f"{view} still shows the same 13 h grid wave height",
              await pg.evaluate("""([k, made]) => {
                  const f = JSON.parse(localStorage.getItem('sfc.' + k));
                  return sfcT.home.fcKey() === k && f?.src === 'grid' && f.made === made;
              }""", [key, MS - 13 * 3600000]) and await row.locator(value).is_visible()
              and height.strip().upper() == "4 FT", (height, detail))
        check(f"{view} labels 13 h waves as a forecast and retains the age",
              re.search(r"\bforecast\b", detail, re.I) and re.search(r"\b13 h old\b", detail, re.I), detail)
    await pg.context.close()


async def depth(b):
    for width in (320, 390):
        pg = await open_home(b, width=width)
        await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(1200)
        await pg.evaluate("void (sfcT.map.setView([33.43, -117.69], 12), sfcT.map.fire('click', { latlng: L.latLng(33.43, -117.69) }))"); await pg.wait_for_timeout(1200)
        await pg.evaluate("document.querySelector('#goIt').click()"); await pg.wait_for_timeout(1500)
        t = await pg.evaluate("[...document.querySelectorAll('#navDash .nd small')].map(e => { const r = document.createRange(); r.selectNodeContents(e); const a = r.getBoundingClientRect(), d = e.parentElement.getBoundingClientRect(); return { t: e.textContent, lines: Math.round(a.height / parseFloat(getComputedStyle(e).fontSize) / 1.5), fits: a.left >= d.left - .5 && a.right <= d.right + .5 }; })")
        last = t[-1] if t else None
        check(f"Go To at {width}: the depth is the chart's", last and last["t"] == "CHART DEPTH" and last["fits"] and last["lines"] <= 1, t)
        await pg.context.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for job in (warnings, sunset, home, depth):
            try:
                await job(b)
            except Exception as e:   # one broken part doesn't hide the rest
                check(f"{job.__name__} ran to the end", False, e)
        check("no page errors", not [e for e in errors if "Error" in e], errors)
        await b.close()
    if errors:
        raise SystemExit("FAILED: " + ", ".join(errors))
    print("ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
