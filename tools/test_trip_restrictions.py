"""Closed and unconfirmed areas, unsettled 2027 seasons, and a gale, on every place a plan is read:
the plan, what of it shows without a tap ("card": the Your plan card it replaced said the same), the Home tile, the map pin, backups and the shared text.
Runs on the local fixture with all outside requests blocked. Made-up trips only."""
import asyncio
import datetime as dt
import json
import os
from pathlib import Path
import sys

from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC = dt.timezone.utc
JAN = dt.datetime(2027, 1, 10, 17, tzinfo=UTC)
APR = dt.datetime(2027, 4, 15, 17, tzinfo=UTC)
JUL = dt.datetime(2027, 7, 15, 17, tzinfo=UTC)
DEC = dt.datetime(2026, 12, 11, 20, 15, tzinfo=UTC)
GROUNDFISH = ["Rockfish", "Vermilion rockfish", "Bocaccio", "Lingcod", "Sculpin"]
SEASONED = GROUNDFISH[:4]   # sculpin is open all year under both rules
SHOTS = os.getenv("TRIP_SHOTS")
errors = []


def check(name, passed, detail=""):
    print("PASS" if passed else "FAIL", name, "" if passed else str(detail)[:700], flush=True)
    if not passed:
        errors.append(name)


def gale(now, zones, start=-2, end=48):
    return {"features": [{"properties": {
        "event": "Gale Warning", "onset": (now + dt.timedelta(hours=start)).isoformat(),
        "ends": (now + dt.timedelta(hours=end)).isoformat(), "headline": "Fixture",
        "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": zones}}}]}


async def open_app(b, now, alerts=None, only=None, marks=(), no_mpa=False):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                              device_scale_factor=2 if SHOTS else 1, timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    patient.limit(pg, 12000)
    pg.on("pageerror", lambda e: errors.append(str(e)[:150]))
    await pg.clock.set_fixed_time(now)
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route("**/sw.js", lambda r: r.abort())
    await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(
        json={"type": "FeatureCollection", "updated": now.isoformat(), **(alerts or {"features": []})},   # the Weather Service dates every list, an empty one too
        headers={"Access-Control-Allow-Origin": "*"}))
    if no_mpa:
        await pg.route("**/data/mpa.json*", lambda r: r.abort())
    if only:
        async def limited(route):
            response = await route.fetch()
            data = await response.json()
            data["spots"] = [s for s in data["spots"] if s["id"] in only]
            assert len(data["spots"]) == len(only)
            await route.fulfill(response=response, json=data)
        await pg.route("**/data/spots.json*", limited)

        async def empty(route):   # the named spot really is the only thing left in range
            response = await route.fetch()
            data = await response.json()
            for k in ("items", "known", "grounds"):
                if k in data:
                    data[k] = []
            await route.fulfill(response=response, json=data)
        await pg.route("**/data/structure.json*", empty)
        await pg.route("**/data/grounds.json*", empty)
    await pg.add_init_script("""
        window.__shared = null; navigator.share = async d => { window.__shared = d.text; };
        localStorage.setItem('sfc.test','1');
        localStorage.setItem('sfc.state', JSON.stringify({port:2}));
        localStorage.setItem('sfc.ver', JSON.stringify('0.28.0'));
        localStorage.setItem('sfc.marks', JSON.stringify(%s));
    """ % json.dumps(list(marks)))
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await to_plan(pg)
    await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    return pg


async def home(pg):
    await pg.evaluate("document.querySelector('#brandHome').click()")
    await pg.wait_for_timeout(120)


async def to_plan(pg):
    await home(pg)
    await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
    await pg.evaluate("document.querySelector('#hpage [data-pt=trip]').click()")


async def run(pg, script):
    """Do one thing that makes a plan, then read it everywhere it is shown."""
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.evaluate(script)
    await pg.wait_for_function("n=>sfcT.plan.stamp()>n", arg=n, timeout=20000)
    await pg.wait_for_timeout(200)
    r = await pg.evaluate("""() => { const v = document.querySelector('#planOut .planverdict');
      window.__shared = null; document.querySelector('#planShare')?.click();
      return { P: sfcT.plan.last(), plan: document.querySelector('#planOut').textContent, share: window.__shared || '',
        top: v ? [v.className, getComputedStyle(v).backgroundColor, v.textContent] : null,
        card: document.querySelector('#planOut').innerText.replace(/\\s+/g, ' '),
        flag: (document.querySelector('#planOut .planverdict.rough') || {}).textContent || '' }; }""")
    await home(pg)
    await pg.wait_for_timeout(350)
    r["tile"] = (await pg.text_content("#tiles [data-go=plan]") or "").replace("\n", " ")
    await to_plan(pg)
    return r


def choose(fish, nm="50", water=None):
    return f"""(() => {{ const q = s => document.querySelector(s); q('#planFish').value = {json.dumps(fish)};
      q('#planRange').value = '{nm}'; q('#planOffshore').checked = {str(water == 'offshore').lower()};
      q('#planFish').dispatchEvent(new Event('change', {{ bubbles: true }})); q('#planGo').click(); }})()"""


async def pin(pg, spot):
    """The pin as drawn, and what opens when it's tapped from the Spots list."""
    await pg.evaluate("window.sfcHome('show', 'map')")
    r = await pg.evaluate("""id => { document.querySelector(`#spotList [data-spot="${id}"]`).click();
      const row = document.querySelector(`#spotList [data-spot="${id}"]`).closest('li'), r = document.querySelector('#readout');
      return { off: sfcT.plan.pinOff(id), row: row.textContent.replace(/\\s+/g, ' '), go: !!row.querySelector('[data-nav]'),
        text: r.textContent.replace(/\\s+/g, ' '), nav: !!r.querySelector('#goIt'), route: !!r.querySelector('#routeIt') }; }""", spot)
    await pg.wait_for_timeout(250)
    return r


async def shot(pg, name, selector=None):
    if SHOTS:
        if selector:
            await pg.locator(selector).first.evaluate("el => el.scrollIntoView({ block: 'start' })")
        await pg.wait_for_timeout(500)
        await pg.screenshot(path=str(Path(SHOTS) / (name + ".png")))


async def seasons(b):
    pg = await open_app(b, JAN)
    for fish in SEASONED:
        r = await run(pg, choose(fish))
        P = r["P"]
        check(f"January {fish}: no spot or backup is suggested", P["pick"] == fish and not P["spots"] and not P["all"]
              and not any(x["n"] for x in P["backups"]), P["spots"])
        say = "closed Jan 1 through Mar 31"
        check(f"January {fish}: plan, card, tile and share all say it's closed",
              all(say in r[k] for k in ("plan", "share")) and all("Closed on this date" in r[k] for k in ("card", "tile")), {k: r[k][:260] for k in ("plan", "card", "tile", "share")})
        share = r["share"]
        check(f"January {fish}: the shared restriction comes before the plan title, with no spots and no how-to",
              0 <= share.find(say) < share.find("Fishing plan for") and "No spots shared" in share
              and "Spots:" not in share and "How:" not in share, share[:700])
        if fish == "Rockfish":
            await shot(pg, "january-rockfish", "#planOut")
    r = await run(pg, choose("Sculpin"))
    check("January sculpin is open: spots, none in an exclusion area", r["P"]["spots"] and "unconfirmed" not in r["plan"] and "check CDFW for 2027" not in r["plan"] and "Exclusion Areas such as The 43" in r["plan"] and "No spots" not in r["share"]
          and not await pg.evaluate("sfcT.plan.last().all.some(s => sfcT.plan.geaAt(s.lat, s.lon))"), r["share"][:400])
    r = await run(pg, choose("Sheephead", "15"))
    check("a season that is confirmed closed says so in the share, with no spots", "season is closed" in r["share"]
          and "Closed on this date" in r["card"] and "Closed on this date" in r["tile"] and "No spots shared" in r["share"] and "How:" not in r["share"], r["share"][:600])
    await pg.context.close()
    pg = await open_app(b, APR)
    for fish in SEASONED:
        r = await run(pg, choose(fish))
        check(f"April 2027 {fish}: open, as both rules say, with a note to check the depth limits", r["P"]["spots"] and "unconfirmed" not in r["plan"] + r["share"]
              and "Closed on this date" not in r["plan"] and "check CDFW" in r["plan"], r["plan"][:500])
    await pg.context.close()
    pg = await open_app(b, JUL)
    for fish in SEASONED:
        r = await run(pg, choose(fish))
        check(f"July 2027 {fish}: unconfirmed on plan, card, tile and share, never open, no spots", all("2027 rules unconfirmed" in r[k] for k in ("plan", "card", "tile", "share"))
              and not r["P"]["all"] and "No spots shared" in r["share"] and "How:" not in r["share"] and "opened Apr 1" not in r["plan"]
              and r["share"].find("2027 rules unconfirmed") < r["share"].find("Fishing plan for"), r["plan"][:500])
    r = await run(pg, choose("best", "50"))
    check("Best bet never lands on a fish with unconfirmed rules", r["P"]["pick"] not in SEASONED
          and not set(r["P"]["alts"]) & set(SEASONED), (r["P"]["pick"], r["P"]["alts"]))
    await pg.context.close()
    pg = await open_app(b, DEC)
    r = await run(pg, choose("Rockfish"))
    check("December 2026 keeps its known rules and spots", r["P"]["spots"] and "unconfirmed" not in r["share"]
          and "through Dec 31" in r["plan"], r["plan"][:500])
    await pg.context.close()


def inside(ring):
    """The grid point deepest inside a shape, so a mark is well clear of its edge."""
    lats, lons = [p[0] for p in ring], [p[1] for p in ring]

    def has(la, lo):
        odd = False
        for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
            if (a > la) != (c > la) and lo < (d - b) * (la - a) / (c - a) + b:
                odd = not odd
        return odd
    pts = [(min(lats) + (max(lats) - min(lats)) * i / 20, min(lons) + (max(lons) - min(lons)) * j / 20) for i in range(21) for j in range(21)]
    return max((p for p in pts if has(*p)), key=lambda p: min((p[0] - a) ** 2 + (p[1] - o) ** 2 for a, o in ring))


async def limited_areas(b):
    """No plan may stop inside an area where hook and line from a boat isn't allowed (14 CCR 632(b), read Dec 22, 2026)."""
    for port, rng, names_ in (("Oceanside Harbor", "25", ["Swami's SMCA", "San Diego-Scripps Coastal SMCA"]), ("Marina del Rey", "50", ["Point Dume SMCA", "Abalone Cove SMCA"]),
                              ("Point Loma", "25", ["Tijuana River Mouth SMCA", "South La Jolla SMCA"]), ("Santa Barbara", "25", ["Naples SMCA"])):
        shapes = {a["name"]: a["rings"][0] for a in json.load(open(Path(__file__).parent / "fixtures/data-2026-12-11/mpa.json"))["areas"] if a["name"] in names_}
        assert set(shapes) == set(names_)
        marks = []
        for i, (n, ring) in enumerate(shapes.items()):
            lat, lon = inside(ring)
            marks.append(dict(id=f"m{i}", name=f"Mark in {n}", type="pin", lat=lat, lon=lon))
        pg = await open_app(b, APR, only=["coronados"], marks=marks)
        await pg.evaluate("""n => { const p = document.querySelector('#planPort'); p.value = [...p.options].find(o => o.textContent.includes(n)).value; p.dispatchEvent(new Event('change',{bubbles:true})); }""", port)
        for fish in ("Yellowtail", "White seabass", "Rockfish", "Halibut"):
            r = await run(pg, choose(fish, rng))
            named = [x["n"] for x in r["P"]["spots"] + r["P"]["all"] + r["P"]["backups"] if x["n"]]
            check(f"{fish} from {port}: no stop, backup or share in {', '.join(names_)}", not any("Mark in" in n for n in named) and "Mark in" not in r["share"], named)
            check(f"{fish} from {port}: the plan says it left them out", all(f"Mark in {n}" in r["plan"] for n in names_), r["plan"][-700:])
        await pg.context.close()


async def season_rollover(b):
    """A Dec 31 plan may stay open until 3 AM, but its fish can close at midnight Pacific."""
    start = dt.datetime(2026, 12, 31, 17, tzinfo=UTC)
    midnight = dt.datetime(2027, 1, 1, 8, tzinfo=UTC)
    for fish in ("Sheephead", *SEASONED, "Halibut"):
        alert = gale(start, ["PZZ740", "PZZ745", "PZZ750", "PZZ655"]) if fish == "Rockfish" else None
        pg = await open_app(b, start, alerts=alert)
        try:
            await pg.evaluate("document.querySelector('#planDays button').click()")
            before = await run(pg, choose(fish))
            check(f"{fish} has places and can share on Dec 31",
                  before["P"]["spots"] and before["share"], before["plan"][:150])
            await pg.clock.set_fixed_time(midnight - dt.timedelta(seconds=1))
            await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            check(f"{fish} still open at 11:59:59 Pacific",
                  await pg.locator("[data-plan-spot]").count() and await pg.locator("#planShare").is_enabled())
            await pg.clock.set_fixed_time(midnight)
            # Race a share against the first refresh. Other cases wake with the plan open.
            if fish != "Sheephead":
                await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            result = await pg.evaluate("""() => {
              window.__shared = null;
              document.querySelector('#planShare')?.click();
              document.querySelector('#planShare')?.click();
              const out = document.querySelector('#planOut');
              return { places: out.querySelectorAll('[data-plan-spot],[data-plan-bk],[data-plan-skip]').length,
                disabled: !out.querySelector('#planShare:enabled'), sent: !!window.__shared,
                closure: out.querySelector('.planseason')?.innerText || '', plan: sfcT.plan.last() };
            }""")
            plan = result.pop("plan")
            if alert:
                check("season closure keeps the marine warning visible",
                      "Gale Warning" in await pg.inner_text("#planOut"))
            if fish == "Halibut":
                check("an open season keeps its spots and sharing after midnight",
                      result["places"] and not result["disabled"] and result["sent"], result)
            else:
                check(f"{fish} closed at midnight, no places or sharing",
                      not result["places"] and not result["sent"] and result["disabled"]
                      and "closed" in result["closure"].lower() and ("Jan 1" in result["closure"])
                      and not (plan["spots"] or plan["all"] or plan["backups"]), result)
        finally:
            await pg.context.close()


    # Touch before a timer, wake or Share refresh can replace the old controls.
    # The app looks at the clock by itself once a minute. When that look falls between the test's midnight and its tap, the old control
    # is rightly gone already (seen on GitHub, Dec 29, 2026): that try must show the closure too, and a new page tries the tap again.
    for attr in ("spot", "bk"):
      for left in range(4, -1, -1):
        pg = await open_app(b, start, alerts=gale(start, ["PZZ740", "PZZ745", "PZZ750", "PZZ655"]))
        try:
            await pg.evaluate("document.querySelector('#planDays button').click()")
            await run(pg, choose("Rockfish"))
            await pg.clock.set_fixed_time(midnight - dt.timedelta(seconds=1))
            await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            armed = await pg.evaluate("""attr => {
              window.__oldPlace = document.querySelector('#planOut [data-plan-' + attr + ']');
              return !!window.__oldPlace && document.querySelector('#readout').hidden
                && !document.querySelector('#planShare').disabled;
            }""", attr)
            check(f"Dec 31 has an active {attr} control", armed)
            await pg.clock.set_fixed_time(midnight)
            # The wake above can draw the same Dec 31 plan once more, late on a slow machine (seen on GitHub, Dec 31, 2026). A finger
            # lands on the control that is there now, so tap that one; the first one counts when none is left.
            state = await pg.evaluate("""attr => {
              const old = document.querySelector('#planOut [data-plan-' + attr + ']') || window.__oldPlace, wasHere = !!old?.isConnected;
              old?.click();
              const panel = document.querySelector('#planOut');
              return { wasHere, mapOpen: !document.querySelector('#readout').hidden,
                places: panel.querySelectorAll('[data-plan-spot],[data-plan-bk],[data-plan-skip]').length,
                closed: panel.querySelector('.planseason')?.innerText || '',
                disabled: !!panel.querySelector('#planShare:disabled'),
                gale: panel.innerText.includes('Gale Warning') };
            }""", attr)
            if left and not state["wasHere"] and not state["mapOpen"] and not state["places"] and state["disabled"] \
                    and "closed" in state["closed"].lower() and state["gale"]:
                print(f"(the app closed the season before the {attr} tap: once more)")
                continue
            check(f"{attr} tap before midnight refresh keeps closure and Gale instead of opening map",
                  state["wasHere"] and not state["mapOpen"] and not state["places"] and state["disabled"]
                  and "closed" in state["closed"].lower() and state["gale"], state)
            break
        finally:
            await pg.context.close()


async def overnight(b):
    """Back after midnight on the day the season closes: the plan goes by the return, not just the start."""
    pg = await open_app(b, dt.datetime(2026, 12, 31, 17, tzinfo=UTC))
    await pg.evaluate("document.querySelector('#planDays button').click()")
    for back, closed in (("02:00", True), ("23:00", False)):
        await pg.evaluate("v => { const t = document.querySelector('#backTime'); t.value = v; t.dispatchEvent(new Event('change', { bubbles: true })); }", back)
        r = await run(pg, choose("Rockfish"))
        said = "closed Jan 1 through Mar 31" in r["share"] and "No spots shared" in r["share"] and "Closed by your return" in r["card"] + r["tile"] and not r["P"]["spots"] and "Spots:" not in r["share"]
        check(f"rockfish on Dec 31, back at {back}: {'closed by the return, no spots' if closed else 'still open'}", said if closed else r["P"]["spots"] and "closed Jan 1" not in r["share"],
              (r["card"], r["share"][:500]))
        check(f"back at {back}: no backup or alternative the return makes illegal", not closed or not r["P"]["all"] and not any(x["n"] for x in r["P"]["backups"]), r["P"]["backups"])
    await pg.evaluate("(() => { const t = document.querySelector('#backTime'); t.value = '02:00'; t.dispatchEvent(new Event('change', { bubbles: true })); })()")
    for fish in ("Halibut", "best"):
        r = await run(pg, choose(fish, "25"))
        late = {*SEASONED, "Sheephead"}
        check(f"{fish} on Dec 31, back at 2 AM: nothing that closes Jan 1 is picked, listed or a backup", r["P"]["spots"] and r["P"]["pick"] not in late
              and not {*r["P"]["alts"], *(x.get("fish") for x in r["P"]["backups"])} & late and "sheephead at" not in r["plan"], (r["P"]["pick"], r["P"]["alts"], r["P"]["backups"]))
    await pg.context.close()
    pg = await open_app(b, dt.datetime(2027, 1, 1, 4, tzinfo=UTC))   # 8 PM on Dec 31, no return time
    await pg.evaluate("document.querySelector('#planDays button').click()")
    r = await run(pg, choose("Rockfish", "25"))
    check("rockfish leaving 8 PM on Dec 31 with no return time: closed after midnight, no spots", not r["P"]["spots"] and "past midnight" in r["plan"]
          and "closed Jan 1 through Mar 31" in r["share"] and "through Dec 31" not in r["plan"], r["plan"][:600])
    await pg.context.close()


async def allowed_marks(b):
    """Your own mark where hook and line is allowed can be a stop, unnamed in the share and with its note."""
    marks = [dict(id="dp", name="Private point mark", type="pin", lat=33.4600, lon=-117.7200)]
    pg = await open_app(b, APR, only=["coronados"], marks=marks)
    await pg.evaluate("(() => { const p = document.querySelector('#planPort'); p.value = [...p.options].find(o => /Dana Point/.test(o.textContent)).value; p.dispatchEvent(new Event('change',{bubbles:true})); })()")
    r = await run(pg, choose("Yellowtail", "15"))
    check("a mark in the Dana Point conservation area is a stop, never silently dropped", any(s["mine"] for s in r["P"]["spots"]), r["plan"][-600:])
    check("its share is unnamed and says nothing about the area", "Private point mark" not in r["share"] and "name hidden)" in r["share"] and "onservation" not in r["share"], r["share"][:900])
    await pg.context.close()


async def hidden_mark(b, port, places):
    """A shared plan must read the same wherever your saved mark is. Only its place changes here, so any difference is a hint."""
    calm, rough, edge = {"lo": 5, "hi": 9, "seas": 2, "per": 12}, {"lo": 20, "hi": 27, "seas": 9, "per": 8}, {"lo": 12, "hi": 15, "seas": 2, "per": 12}
    trips = {"calm": ("", calm, False), "back at 4 PM, small boat": ("16:00", edge, True), "rough": ("", rough, False)}
    for alert in (None, "advisory", "outer gale"):
        seen = {t: {} for t in trips}
        for where, (lat, lon) in places.items():
            a = gale(APR, ["PZZ745"], 0, 60) if alert == "outer gale" else gale(APR, ["PZZ740"], 34, 60) if alert else None   # from 8 PM on the trip's day: how long after the return depends on the run
            if alert == "advisory":
                a["features"][0]["properties"]["event"] = "Small Craft Advisory"
            pg = await open_app(b, APR, a, only=["f43"], marks=[dict(id="m", name="Secret", type="pin", lat=lat, lon=lon)])
            await pg.select_option("#planPort", label=port)
            for trip, (back, wx, small) in trips.items():
                await pg.evaluate("""([back, wx, small]) => { document.querySelector('#backTime').value = back; const s = document.querySelector('#planSmall'); if (s.checked !== small) s.click();
                  sfcT.plan.fix({ t: 67, chl: 0.5, cur: { u: 0.12, v: 0.12 }, wx: { '*': null, Secret: wx } }); }""", [back, wx, small])
                r = await run(pg, choose("Yellowtail", "50"))
                names = [s["n"] for s in r["P"]["spots"]]
                if "Secret" in names:
                    seen[trip].setdefault("|".join(names), {})[where] = r["share"]
                    check(f"hidden mark, {where}, {trip}: your own screen names it, the share doesn't", "Secret" in r["plan"] and "Secret" not in r["share"] and "name hidden" in r["share"], r["share"][:300])
            await pg.context.close()
        for trip, groups in seen.items():
            shares = max(groups.values(), key=len, default={})   # the same public stops beside it
            first = next(iter(shares.values()), "")
            diff = {w: [l for l in s.split("\n") if l not in first.split("\n")] for w, s in shares.items() if s != first}
            tag = f"hidden mark from {port}, {trip}{', ' + alert if alert else ''}"
            check(f"{tag}: the shared text is the same in all {len(places)} places", len(shares) == len(places) and not diff, ({k: list(v) for k, v in groups.items()}, diff))
            if alert:
                check(f"{tag}: the warning goes with it", ("Gale Warning" if alert == "outer gale" else "Small Craft Advisory") in first and (alert != "outer gale" or first.find("Gale Warning") < first.find("Fishing plan for")), first[:600])
            check(f"{tag}: whoever gets it is told what isn't shared", "saved spots" in first and "CDFW" in first and "NWS" in first, first[:900])


async def hidden_hints(b):
    """The quieter ways a share could place a saved mark: the bay, the water it reads, a return before dawn, a plan emptied by the season."""
    async def share(now, port, lat, lon, fish, nm, back="", bay=False, water=None, alerts=None, speed=20):
        pg = await open_app(b, now, alerts, only=["f43"], marks=[dict(id="m", name="Secret", type="pin", lat=lat, lon=lon)])
        await pg.select_option("#planPort", label=port)
        await pg.evaluate("n => { const s = document.querySelector('#planSpeed'); s.value = n; s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); }", speed)
        await pg.evaluate("""([back, bay, tAt]) => { document.querySelector('#backTime').value = back; const s = document.querySelector('#planBay'); if (s.checked !== bay) s.click();
          sfcT.plan.fix({ t: 61, tAt, chl: 0.5, cur: { u: 0.12, v: 0.12 }, wx: {} }); }""", [back, bay, [[lat, lon, 1, water or 61]]])
        r = await run(pg, choose(fish, nm))
        await pg.context.close()
        return r
    # bay-only, no return time: a warning for the next day is on the skipper's screen, so it's in the share too
    a = gale(APR, ["PZZ740"], 38, 60)
    a["features"][0]["properties"]["event"] = "Small Craft Advisory"
    r = await share(APR, "Point Loma", 32.70, -117.23, "Halibut", "15", bay=True, alerts=a)
    check("bay-only with a saved mark: every warning on the plan is in the share", any(s["mine"] for s in r["P"]["spots"]) and "Small Craft Advisory" in r["plan"] and "Small Craft Advisory" in r["share"], (r["P"]["spots"], r["share"][:700]))
    check("bay-only with a saved mark: the share doesn't say it's in the bay", " bay" not in r["share"].replace("Mission Bay", ""), r["share"])
    r = await share(APR, "Point Loma", 32.70, -117.23, "best", "15", bay=True)
    check("bay-only best bet with a saved mark: the same", " bay" not in r["share"].replace("Mission Bay", ""), r["share"])
    cold, warm = [await share(APR, "Dana Point Harbor", 33.36, -117.62, "best", "15", water=w) for w in (61, 67)]
    check("best bet: the share doesn't change with the water at a saved mark", cold["P"]["pick"] == warm["P"]["pick"] == "Halibut" and cold["share"] == warm["share"]
          and cold["plan"] != warm["plan"], [l for l in warm["share"].split("\n") if l not in cold["share"]])
    eve = dt.datetime(2026, 12, 30, 17, tzinfo=UTC)
    near, far = [await share(eve, "Dana Point Harbor", *at, "Yellowtail", "50", back="05:00", water=67) for at in ((33.05, -117.95), (32.88, -117.85))]
    say = [[l for l in x["share"].split("\n") if "return" in l.lower()] for x in (near, far)]
    check("a return typed before dawn doesn't give away the run", all(any(s["mine"] for s in x["P"]["spots"]) for x in (near, far)) and say[0] == say[1], say)
    check("a return typed before dawn says the day isn't shown", say[0] == ["Planned return 5:00 AM PT. Day not shown: ask the skipper which day."], say)
    r = await share(eve, "Dana Point Harbor", 33.05, -117.95, "Yellowtail", "50", back="16:00", water=67)
    line = [l for l in r["share"].split("\n") if "return" in l.lower()]
    check("a return typed for daylight carries its day, which the mark can't change", len(line) == 1 and "Dec 31" in line[0] and "4:00 PM" in line[0] and "Day not shown" not in line[0], line)
    # a warning in water no stop is in, with the mark past every forecast zone: the plan lists it because it can't tell, so the share lists it wherever the mark is
    def same(name, rows, say):
        rows = [r for r in rows if any(s["mine"] for s in r["P"]["spots"])]
        check(name, len(rows) == 2 and len({"|".join(s["n"] for s in r["P"]["spots"]) for r in rows}) == 1 and rows[0]["share"] == rows[1]["share"] and all(x in rows[0]["share"] for x in say),
              ([[s["n"] for s in r["P"]["spots"]] for r in rows], [[l[:200] for l in r["share"].split("\n")[:6]] for r in rows]))
    far = gale(APR, ["PZZ673"], 1, 60)
    for port, places in (("Dana Point Harbor", ((33.05, -117.95), (32.50, -117.30))), ("Point Loma", ((32.60, -117.75), (31.9, -118.4)))):
        same(f"{port}: a gale far up the coast doesn't tell a mark past the forecast zones from one inside them", [await share(APR, port, *at, "Yellowtail", "80", water=67, alerts=far) for at in places], ["Gale Warning"])
    for tag, z, start, end in (("far up the coast", "PZZ673", 1, 60), ("over the day before", "PZZ740", 1, 5)):
        r = await share(APR, "Dana Point Harbor", 33.36, -117.62, "Yellowtail", "15", back="16:00", water=67, alerts=gale(APR, [z], start, end))
        lines = r["share"].split("\n")
        check(f"a gale {tag} is listed in the share, but doesn't lead it or say it may apply", any(s["mine"] for s in r["P"]["spots"]) and "Gale Warning" in r["share"] and "Gale" not in lines[0]
              and "ay apply" not in r["share"] and "No departure" not in r["share"] and "Other warnings loaded" in lines and "not checked against the saved spots" in r["share"], r["share"][:900])
    late = gale(APR, ["PZZ655", "PZZ740"], 41, 46)   # 3 AM to 8 AM the morning after
    late["features"][0]["properties"]["event"] = "Small Craft Advisory"
    same("a warning after a return typed before dawn is shared wherever the mark is", [await share(APR, "Dana Point Harbor", *at, "Yellowtail", "50", back="05:00", water=67, alerts=late) for at in ((33.42, -117.72), (32.88, -117.85))], ["Small Craft Advisory"])
    twin = gale(APR, ["PZZ655"], 1, 60)
    twin["features"] += gale(APR, ["PZZ740", "PZZ745"], 1, 60)["features"]
    for f, what in zip(twin["features"], ("Northern text.", "Southern text.")):
        f["properties"].update(id="x", description="* WHAT..." + what)
    r = await share(APR, "Dana Point Harbor", 33.05, -117.95, "Yellowtail", "50", water=67, alerts=twin)
    check("two gales that differ only in their water are both shared", all(x in r["plan"] and x in r["share"] for x in ("Northern text.", "Southern text.")), r["share"][:900])
    bay, sea = [await share(APR, "Point Loma", *at, "Halibut", "15", bay=on) for at, on in (((32.70, -117.23), True), ((32.66, -117.27), False))]
    say = [[l for l in x["share"].split("\n") if "ount" in l] for x in (bay, sea)]
    check("a plan with a saved mark shares no landing counts, which bay-only leaves out", say == [[], []], say)
    r = await share(eve, "Dana Point Harbor", 33.36, -117.62, "Sheephead", "50", back="04:45")
    eves = [await share(eve, "Dana Point Harbor", *at, "Sheephead", "50", back="04:45", speed=5) for at in ((33.36, -117.62), (33.57, -117.86))]
    check("the night before a season closes, the share doesn't change with the run to a saved mark", eves[0]["share"] == eves[1]["share"] and "past midnight" in eves[0]["share"], [x["share"][:300] for x in eves])
    check("a plan emptied by the season shares no start worked out from the mark", not r["P"]["spots"] and "past midnight" in r["share"] and "Calculated start" not in r["share"], r["share"])


async def evening(b, now, tag, start=-2):
    """Leaving tonight, after sunset, with a gale in force: the plan must not say warnings were checked and leave it out."""
    pg = await open_app(b, now, gale(now, ["PZZ740"], start, 30))
    await pg.evaluate("document.querySelector('#planDays button').click()")
    rows = [await run(pg, choose("best", "15"))]
    rows.append(await run(pg, "document.querySelector('#planBay').click()"))
    for i, r in enumerate(rows):
        check(f"tonight, {tag}, bay-only {'on' if i else 'off'}: the gale leads the plan, card, tile and share", all("Gale Warning" in r[k] for k in ("plan", "card", "tile", "share"))
              and "rough" in r["top"][0] and "Best bet" not in r["card"] + r["tile"], (r["top"], r["card"], r["tile"]))
    await pg.context.close()


async def gales(b, zones, fish, nm, port, start=-2, end=48, matters=True):
    pg = await open_app(b, APR, gale(APR, zones, start, end))
    await pg.select_option("#planPort", label=port)
    rows = [await run(pg, choose(fish, nm))]
    for _ in range(2):
        rows.append(await run(pg, "document.querySelector('#planBay').click()"))
    tag = f"{port}, {fish}, {zones[0]}, hours {start} to {end}"
    check(f"gale ({tag}): same rank, color and headline with bay-only off, on, off",
          rows[0]["top"] == rows[1]["top"] == rows[2]["top"] and (not matters or "rough" in rows[0]["top"][0]), [r["top"] for r in rows])
    if zones == ["PZZ655"] and port == "Mission Bay":   # no stop is in that water
        check(f"gale ({tag}): it doesn't lead the plan", "rough" not in rows[0]["top"][0] and "Gale" not in rows[0]["card"], (rows[0]["top"], rows[0]["card"]))
    if not matters:   # over well before, or starting well after: the same either way is all that's asked
        check(f"gale ({tag}): the card's first words don't change", rows[0]["flag"] == rows[1]["flag"] == rows[2]["flag"]
              and [("Best bet" in r["card"], "Best bet" in r["tile"]) for r in rows] == [("Best bet" in rows[0]["card"], "Best bet" in rows[0]["tile"])] * 3, [(r["card"], r["tile"]) for r in rows])
        await pg.context.close()
        return
    check(f"gale ({tag}): the card keeps the same flagged line", rows[0]["flag"] and rows[0]["flag"] == rows[1]["flag"] == rows[2]["flag"],
          [r["flag"] for r in rows])
    for i, r in enumerate(rows):
        check(f"gale ({tag}) {i}: no Best bet on the plan, card or tile", not any("best bet" in r[k].lower() for k in ("plan", "card", "tile", "share")),
              (r["card"], r["tile"]))
        check(f"gale ({tag}) {i}: card and tile name the gale, and the card names no spot", "Gale Warning" in r["card"] and "Gale Warning" in r["tile"]
              and "Trip times are suggestions. You decide whether and when to leave." in r["card"]
              and all("No departure is recommended" not in r[k] for k in ("card", "plan", "share")) and not any(s["n"] in r["card"] for s in r["P"]["spots"]), (r["card"], r["tile"]))
    if fish == "best" and zones == ["PZZ740"]:
        await shot(pg, "gale-card", "#planOut")
        await home(pg)
        await shot(pg, "gale-home-tile")
    await pg.context.close()


async def the_43(b):
    marks = [dict(id="fixture", name="Fixture bank", type="pin", lat=32.64, lon=-117.91)]
    pg = await open_app(b, APR, only=["f43"], marks=marks)
    await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    for fish in GROUNDFISH:
        r = await run(pg, choose(fish))
        P = r["P"]
        named = [x["n"] for x in P["spots"] + P["all"] + P["backups"] if x["n"]]
        check(f"{fish} is never offered The 43 or a mark inside it, even as the only place left",
              not named and "The 43" not in r["share"] and "Fixture bank" not in r["share"], (named, r["share"][:300]))
        check(f"{fish}: the plan says why The 43 was left out", "The 43" in r["plan"] and "Closed" in r["plan"]
              and "Fixture bank" in r["plan"], r["plan"][-900:])
    p = await pin(pg, "f43")
    check("rockfish picked: The 43's pin is gray and says Closed and why", p["off"] == "closed" and "Closed" in p["text"]
          and "groundfish all year" in p["text"] and "Closed" in p["row"], p)
    check("rockfish picked: The 43 has no Go to or Route here", not (p["nav"] or p["route"] or p["go"]), p)
    await shot(pg, "pin-43-rockfish")
    await to_plan(pg)
    await pg.evaluate("sfcT.plan.fix({t:71, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    r = await run(pg, choose("Yellowfin tuna", water="offshore"))
    check("tuna still gets The 43, with the groundfish-aboard warning on plan, card, tile and share",
          any("The 43" in s["n"] for s in r["P"]["spots"]) and all("groundfish aboard" in r[k] for k in ("plan", "card", "tile", "share")),
          {k: r[k][:300] for k in ("card", "tile", "share")})
    check("tuna share: the groundfish warning comes before the spot", 0 <= r["share"].find("groundfish aboard") < r["share"].find("The 43"), r["share"][:500])
    await shot(pg, "tuna-43", "#planOut .planspots")
    p = await pin(pg, "f43")
    check("tuna picked: The 43's pin is normal and carries the warning", not p["off"] and p["nav"] and "groundfish aboard" in p["text"], p)
    await shot(pg, "pin-43-tuna")
    await pg.context.close()


async def farnsworth(b):
    for no_mpa in (False, True):
        tag = " (reserve map missing)" if no_mpa else ""
        pg = await open_app(b, APR, only=["farns"], no_mpa=no_mpa)
        await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
        await pg.evaluate("(() => { const p = document.querySelector('#planPort'); p.value = [...p.options].find(o => /Dana Point/.test(o.textContent)).value; p.dispatchEvent(new Event('change',{bubbles:true})); })()")
        for fish in ["Yellowtail", "Halibut", "Rockfish"]:
            r = await run(pg, choose(fish))
            check(f"{fish}: Farnsworth is never ranked, a backup or shared{tag}", not any("Farnsworth" in (x["n"] or "")
                  for x in r["P"]["spots"] + r["P"]["all"] + r["P"]["backups"]) and "Farnsworth" not in r["share"], r["share"][:400])
            say = ("Unconfirmed", "how you fish") if fish == "Yellowtail" else ("Closed", f"{fish} can’t be taken here")
            check(f"{fish}: the plan says Farnsworth is {say[0].lower()} and why{tag}", "Farnsworth" in r["plan"] and all(s in r["plan"] for s in say)
                  and "spear only" in r["plan"], r["plan"][-700:])
        for fish, how in (("Swordfish", "only by hook and line, and"), ("Chinook salmon", "only by hook and line in an open season, and"), ("Coho salmon", None)):   # pelagic in 14 CCR 632(a)(3), but 28.90 lets nobody spear them, and coho is never kept
            await pg.evaluate("f => { const e = document.querySelector('#planFish'); e.value = f; e.dispatchEvent(new Event('change', { bubbles: true })); }", fish)
            p = await pin(pg, "farns")
            if how:
                check(f"{fish}: Farnsworth says hook and line only, never by spear{tag}", p["off"] == "unconfirmed" and "(hook and line or spear)" not in p["text"]
                      and f"{fish} can’t be taken by spear here, {how}" in p["text"] and "how you fish" in p["text"], p)
            else:
                check(f"{fish}: Farnsworth says it can never be kept, not how to catch it{tag}", p["off"] == "closed" and "can’t be kept anywhere in California" in p["text"]
                      and "open season" not in p["text"] and "are allowed" not in p["text"], p)
        await run(pg, choose("Yellowtail"))
        p = await pin(pg, "farns")
        check(f"yellowtail at Farnsworth: every way that's allowed is named{tag}", "(hook and line or spear), white seabass (spear only) and market squid (dip net) are allowed" in p["text"], p)
        check(f"Farnsworth's pin is gray, says Unconfirmed and why, with no Go to or Route here{tag}", p["off"] == "unconfirmed"
              and "Unconfirmed" in p["text"] and "how you fish" in p["text"] and not (p["nav"] or p["route"] or p["go"]), p)
        if no_mpa:
            check("a share made without the reserve map says so", "reserve" in r["share"], r["share"][:500])
        else:
            await shot(pg, "pin-farnsworth")
            n = await pg.evaluate("sfcT.plan.routeTap('farns')")
            check("tapping a gray pin while drawing a route adds no stop", n == 0, n)
        await pg.context.close()


async def changes(b):
    """What was already on screen when the fish changed or the reserve map arrived."""
    marks = [dict(id="fixture", name="Fixture bank", type="pin", lat=32.64, lon=-117.91),
             dict(id="res", name="Secret reserve mark", type="pin", lat=33.334, lon=-118.51),
             dict(id="haz", name="Wash rock", type="hazard", lat=33.336, lon=-118.52)]
    pg = await open_app(b, DEC, marks=marks)
    p = await pin(pg, "f43")
    check("before a groundfish is picked The 43 has directions", p["nav"], p)
    await pg.evaluate("""(() => { const f = document.querySelector('#planFish'); f.value = 'Rockfish'; f.dispatchEvent(new Event('change', { bubbles: true })); })()""")
    await pg.wait_for_timeout(300)
    r = await pg.evaluate("({ text: document.querySelector('#readout').textContent, nav: !!document.querySelector('#readout #goIt') })")
    check("an open spot card follows the fish: The 43 turns Closed and loses Go to", "Closed for rockfish" in r["text"] and not r["nav"], r["text"][:300])
    await to_plan(pg)
    r = await run(pg, choose("Rockfish"))
    await pg.evaluate("[...document.querySelectorAll('[data-plan-skip]')].find(x => x.textContent === 'Fixture bank').click()")
    text = await pg.text_content("#readout")
    check("a saved mark inside an exclusion area says Closed and why", "Closed for rockfish" in text and "groundfish all year" in text, text[:300])
    check("saved marks that are closed or unconfirmed are gray with the word on the label", await pg.evaluate("document.querySelectorAll('.mk-off').length") == 2
          and "Secret reserve mark · Closed" in await pg.evaluate("[...document.querySelectorAll('.leaflet-tooltip')].map(x => x.textContent).join('|')"))
    await pg.context.close()

    pg = await open_app(b, APR, marks=marks[1:], no_mpa=True)
    await pg.evaluate("(() => { const p = document.querySelector('#planPort'); p.value = [...p.options].find(o => /Dana Point/.test(o.textContent)).value; p.dispatchEvent(new Event('change',{bubbles:true})); })()")
    r = await run(pg, choose("Yellowtail"))
    check("without the reserve map the share says places are unchecked", "reserve map didn" in r["share"], r["share"][:400])
    await pg.unroute("**/data/mpa.json*")
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.evaluate("document.querySelector('#lMpa').dispatchEvent(new Event('change'))" if await pg.evaluate("document.querySelector('#lMpa').checked")
                      else "document.querySelector('#lMpa').click()")
    await pg.wait_for_function("n=>sfcT.plan.stamp()>n", arg=n, timeout=20000)
    await pg.wait_for_timeout(300)
    r = await pg.evaluate("({ plan: document.querySelector('#planOut').textContent, P: sfcT.plan.last() })")
    check("when the reserve map arrives the plan is made again, checked", "reserve map didn" not in r["plan"]
          and not any(s["mine"] for s in r["P"]["spots"]) and "Secret reserve mark" in r["plan"], r["plan"][:400])
    await pg.context.close()


async def names(b):
    """A named place carries its note, and in rough water the restriction still comes before the name."""
    pg = await open_app(b, APR, only=["f43"])
    await pg.evaluate("sfcT.plan.fix({t:71, chl:0.5, cur:{u:0.12,v:0.12}, wx:{'*':{lo:24,hi:28,seas:8,per:7,rough:true}}})")
    r = await run(pg, choose("Yellowfin tuna", water="offshore"))
    check("rough at The 43: the share gives the groundfish warning before the name", any("The 43" in s["n"] for s in r["P"]["spots"])
          and 0 <= r["share"].find("groundfish aboard") < r["share"].find("The 43"), r["share"][:500])
    check("rough at The 43: the Home tile names no spot, and the groundfish-aboard warning needs no tap", "The 43" not in r["tile"] and "groundfish aboard" in r["card"], (r["tile"], r["card"]))
    await pg.context.close()
    pg = await open_app(b, APR, only=["coronados"], marks=[dict(id="mx", name="Private Mexican mark", type="pin", lat=32.40, lon=-117.24)])
    await pg.select_option("#planPort", label="Point Loma")
    r = await run(pg, choose("Yellowtail"))
    at = next((i for i, s in enumerate(r["P"]["spots"]) if s["mine"]), None)
    check("a saved mark in Mexico is shared unnamed, with no hint of Mexico", at is not None and f"Spot {at + 1} (name hidden)" in r["share"]
          and "Private Mexican mark" not in r["share"], ([s["n"] for s in r["P"]["spots"]], r["share"][-900:]))
    await pg.context.close()
    pg = await open_app(b, APR)
    await pg.select_option("#planPort", label="Dana Point Harbor")
    r = await run(pg, choose("Yellowtail", "15"))
    check("Salt Creek stays, and says plainly what's allowed there", any(s["n"] == "Salt Creek" for s in r["P"]["spots"])
          and "inside Dana Point SMCA: limited take: fish by hook and line or spear (no salmon or swordfish by spear), plus lobster and urchin; nothing else may be taken" in r["share"]
          and "limited take: fish by hook and line or spear (no salmon or swordfish by spear)" in r["plan"]
          and "tidepool" not in (r["plan"] + r["share"]).lower(), r["share"][:1200])
    await pg.context.close()
    pg = await open_app(b, APR, no_mpa=True)
    await pg.select_option("#planPort", label="Dana Point Harbor")
    r = await run(pg, choose("Yellowtail", "15"))
    check("Salt Creek without the reserve map: still no salmon or swordfish by spear", any(s["n"] == "Salt Creek" for s in r["P"]["spots"])
          and "inside Dana Point SMCA: a state conservation area where fish may be taken by hook and line or spear (no salmon or swordfish by spear)" in r["plan"], r["plan"][:1500])
    await pg.context.close()
    pg = await open_app(b, APR, only=["coronados"])
    r = await run(pg, choose("Yellowtail"))
    check("a Mexican first spot carries its note on the card and in the share", "Mexican waters" in r["card"] and "Mexican waters" in r["share"], (r["card"], r["share"][:900]))
    await pg.context.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        jobs = [seasons(b), gales(b, ["PZZ740"], "best", "15", "Mission Bay"), gales(b, ["PZZ745"], "best", "15", "Mission Bay"),
                gales(b, ["PZZ745"], "Yellowtail", "50", "Mission Bay"),
                gales(b, ["PZZ740"], "best", "15", "Mission Bay", -2, 18.5),   # ends 4:30 AM, just before an ocean start
                gales(b, ["PZZ745"], "best", "15", "Mission Bay", 40, 60, matters=False),   # starts the night after the trip
                gales(b, ["PZZ740"], "Yellowtail", "15", "Dana Point Harbor"),   # a gale only the ocean stops reach
                gales(b, ["PZZ740"], "Halibut", "50", "Dana Point Harbor"), gales(b, ["PZZ745"], "Yellowtail", "50", "Dana Point Harbor"),
                evening(b, dt.datetime(2026, 12, 12, 3, 30, tzinfo=UTC), "7:30 PM in December"),
                evening(b, dt.datetime(2027, 4, 16, 4, 30, tzinfo=UTC), "9:30 PM in April"),
                evening(b, dt.datetime(2026, 12, 12, 3, 30, tzinfo=UTC), "7:30 PM, gale from 10:30 PM", 3), evening(b, dt.datetime(2026, 12, 12, 3, 30, tzinfo=UTC), "7:30 PM, gale from 1:30 AM", 6),
                gales(b, ["PZZ655"], "Yellowtail", "50", "Mission Bay", matters=False),   # a gale in water no stop is in doesn't lead
                *(gales(b, [z], "best", nm, "Dana Point Harbor", matters=False) for z in ("PZZ655", "PZZ745", "PZZ740") for nm in ("25", "50")),
                overnight(b), season_rollover(b), allowed_marks(b), hidden_hints(b), hidden_mark(b, "Dana Point Harbor", {"open coast": (33.36, -117.62), "farther out": (33.05, -117.95), "Dana Point SMCA": (33.46, -117.72), "Crystal Cove SMCA": (33.56, -117.85), "Cat Harbor SMCA": (33.418, -118.515)}),
                hidden_mark(b, "Point Loma", {"open coast": (32.66, -117.32), "Mexican waters": (32.45, -117.30), "exclusion area": (32.64, -117.91)}),
                limited_areas(b), changes(b), names(b), the_43(b), farnsworth(b)]
        limit = asyncio.Semaphore(min(4, max(2, os.cpu_count() or 2)))

        async def one(job):
            async with limit:
                try:
                    await job
                except Exception as e:   # one broken trip doesn't hide the rest
                    check(f"{job.__name__} ran to the end", False, e)
        await asyncio.gather(*(one(j) for j in jobs))
        await b.close()
    if errors:
        raise SystemExit("FAILED: " + ", ".join(errors))
    print("ALL PASS")


if __name__ == "__main__":   # test_plan_short.py borrows the helpers above
    asyncio.run(main())
