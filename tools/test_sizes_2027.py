"""Size limits on both sides of New Year 2027. California drops "alternate length" at 12:00 AM Pacific on January 1, 2027
(14 CCR 1.62, 28.25, 28.30, 28.32 and 28.35, approved text read on nrm.dfg.ca.gov Dec 23, 2026), so each line shows the rule for the day fished:
the fish tip on the map (with the phone in another time zone, and with the app left open overnight), and the Trip Plan for each side of the change.
Runs on the local fixture with all outside requests blocked. Made-up trips only."""
import asyncio
import datetime as dt
import json
from pathlib import Path
import re
import sys

from playwright.async_api import async_playwright
from target_species import enable_targets
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
UTC = dt.timezone.utc
LAST = dt.datetime(2027, 1, 1, 7, 59, 59, tzinfo=UTC)    # 11:59:59 PM Pacific, December 31, 2026
FIRST = dt.datetime(2027, 1, 1, 8, 0, 0, tzinfo=UTC)     # 12:00:00 AM Pacific, January 1, 2027
BASS = "CDFW: 5 bass combined (spotted bay, calico and barred sand bass, with no more than 4 barred sand bass), "
SAND = "CDFW: no more than 4 barred sand bass within the 5-bass combined limit (calico, barred sand and spotted bay bass); "
CUDA = "CDFW: 10 barracuda within the 20-fish general bag; "
WSB3 = "CDFW: 3 white seabass (only 1 from Mar 15 through Jun 15 south of Point Conception); "
WSB1 = "CDFW: 1 white seabass a day from Mar 15 through Jun 15 south of Point Conception (3 the rest of the year); "
ENDED = " No alternate length from Jan 1, 2027."
OLD = {
    "Calico bass": BASS + "14 in minimum (10 in alternate length).",
    "Spotted bay bass": BASS + "14 in minimum (10 in alternate length).",
    "Sand bass": SAND + "14 in minimum (10 in alternate length).",
    "Barracuda": CUDA + "28 in minimum (17 in alternate length).",
    "White seabass": WSB3 + "28 in minimum (20½ in alternate length). Open all year.",
    "Bonito": "CDFW: 10 bonito; 24 in fork length (or 5 lb) minimum, except up to 5 smaller may be kept.",
}
NEW = {
    "Calico bass": BASS + "14 in minimum, total length." + ENDED,
    "Spotted bay bass": BASS + "14 in minimum, total length." + ENDED,
    "Sand bass": SAND + "14 in minimum, total length." + ENDED,
    "Barracuda": CUDA + "28 in minimum, total length." + ENDED,
    "White seabass": WSB3 + "28 in minimum, total length. Open all year." + ENDED,
    "Bonito": "CDFW: 10 bonito; 24 in fork length minimum, except up to 5 smaller may be kept. No 5 lb option from Jan 1, 2027.",
}
SAME = {   # word for word as they stood before this change, on both sides of New Year
    "Halibut": "CDFW: 5 fish south of Point Sur, 22 in minimum (total length). Open all year.",
    "Yellowtail": "CDFW: 10 fish; 24 in fork length minimum, except up to 5 under 24 in may be kept. Open all year.",
    "Whitefish": "CDFW: 10 ocean whitefish within the 20-fish general bag, no size limit, open all year at all depths.",
    "Yellowfin tuna": "CDFW: 10 yellowfin per day, counted in the 20-fish general limit. Tunas are open all year.",
    "Bluefin tuna": "CDFW: 2 bluefin per day, on top of the 20-fish general limit. Tunas are open all year.",
    "Albacore": "CDFW: south of Point Conception, 10 albacore per person, on top of the 20-fish general limit.",
    "Dorado": "CDFW has no dorado rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.",
    "Wahoo": "CDFW has no wahoo rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.",
    "Skipjack": "CDFW: no limit on skipjack tuna, and no size limit.",
    "Swordfish": "CDFW: 2 swordfish, no size limit, open all year.",
    "Opah": "CDFW has no opah rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.",
    "Striped bass": "CDFW, south of Point Conception: 2 striped bass, no minimum size (18 in minimum north of it), open all year.",
    "Triggerfish": "CDFW has no triggerfish rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.",
    "Bonefish": "CDFW has no bonefish rule of its own, so the general limit applies: 10 per person within the 20-fish general bag.",
    "Sculpin": "CDFW, south of Point Conception: 5 sculpin (California scorpionfish), no size limit, open all year at all depths, except inside Groundfish Exclusion Areas such as The 43. Fillets must keep all of their skin. From a boat you must carry a descending device: sculpin are federal groundfish.",
}
errors = []


def check(name, passed, detail=""):
    print("PASS" if passed else "FAIL", name, "" if passed else str(detail)[:700], flush=True)
    if not passed:
        errors.append(name)


async def open_app(b, now, zone="America/Los_Angeles", running=False, state=None):
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id=zone)
    pg = await ctx.new_page()
    patient.limit(pg, 12000)
    pg.on("pageerror", lambda e: errors.append(str(e)[:150]))
    await (pg.clock.install(time=now) if running else pg.clock.set_fixed_time(now))
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route("**/sw.js", lambda r: r.abort())
    await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(json={"features": []}, headers={"Access-Control-Allow-Origin": "*"}))
    await pg.add_init_script("""localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.ver', JSON.stringify('0.28.0'));
        if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state', '%s');""" % (state or '{"port":2}'))
    await enable_targets(pg)
    await ready(pg)
    return pg


async def ready(pg):
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)


async def tip(pg):
    return " ".join((await pg.text_content("#tip")).split())


async def preset(pg, name):
    await pg.evaluate("p => document.querySelector(`#presets [data-preset=\"${p}\"]`).click()", name)
    return await tip(pg)


async def by_date(b):
    """The rule for a date, to the second, in three phone time zones."""
    for zone in ("America/Los_Angeles", "America/New_York", "Asia/Tokyo"):
        pg = await open_app(b, dt.datetime(2026, 12, 20, 20, tzinfo=UTC), zone)
        rule = lambda f, t: pg.evaluate("([f, t]) => sfcT.num.fishRule(f, t)", [f, t.isoformat()])
        for f in OLD:
            r = await rule(f, LAST); check(f"{f}, 11:59:59 PM Dec 31, phone in {zone}", r == OLD[f], r)
            r = await rule(f, FIRST); check(f"{f}, 12:00 AM Jan 1, phone in {zone}", r == NEW[f], r)
        for f in OLD:
            r = await rule(f, dt.datetime(2028, 2, 1, 20, tzinfo=UTC)); check(f"{f}, a year on, phone in {zone}", r == NEW[f], r)
        r = await rule("White seabass", dt.datetime(2027, 4, 20, 20, tzinfo=UTC))
        check(f"White seabass in April 2027, phone in {zone}", r == WSB1 + "28 in minimum, total length. Open all year." + ENDED, r)
        for f in SAME:
            a, z = await rule(f, LAST), await rule(f, FIRST)
            check(f"{f} keeps its line, phone in {zone}", a == SAME[f] and (z == a or (f == "Sculpin" and z.startswith(a))), [a, z])
        await pg.context.close()


async def tips(b, now, new, zone):
    """The tip on the map, for the fish whose tip carries the whole rule line."""
    pg = await open_app(b, now, zone); want = NEW if new else OLD
    for p, f in (("barracuda", "Barracuda"), ("spottedbass", "Spotted bay bass")):
        t = await preset(pg, p); check(f"{f} tip at {now:%H:%M:%S} UTC, phone in {zone}", want[f] in t, t)
    for p, says in (("calico", "with no more than 4 barred sand bass), 14 in minimum, total length."), ("sandbass", "no more than 4 barred sand bass within the 5-bass combined limit, 14 in minimum, total length."), ("wsb", "28 in minimum, total length.")):   # short tips: the total length only, right on both sides
        t = await preset(pg, p); check(f"{p} tip at {now:%H:%M:%S} UTC, phone in {zone}", says in t and "alternate" not in t, t)
    t = await preset(pg, "bluefin")
    check(f"bluefin tip names the declaration ({zone})", "2 bluefin per day" in t and "6 in possession on trips of 3 days or more, only with a multi-day declaration filed with CDFW" in t, t)
    if new:   # the boat closure's own limits: 14 CCR 27.20(b)(1)(D) and 28.55(b)(1), read Dec 25, 2026
        r = await pg.evaluate("t => sfcT.num.fishRule('Rockfish', t)", FIRST.isoformat())
        check(f"closed season: a dive boat's gear ({zone})", "While it’s closed to boats, a boat, kayak or other craft that divers use to take or carry them may have no fishing gear aboard except spearfishing gear. Divers taking or carrying them on a boat, kayak or other floating craft also need a descending device ready to use." in r and "Shore anglers and spear divers can fish year-round, outside Groundfish Exclusion Areas." in r, r)
        check(f"closed season: no boat or kayak for shore anglers ({zone})", "Shore anglers may use no boat, kayak or other floating craft to help catch, carry or keep them." in r and "In California, boat-based fishing for rockfish" in r, r)
        s = await pg.evaluate("t => sfcT.num.fishRule('Sheephead', t)", FIRST.isoformat())   # 14 CCR 28.26(a)
        check(f"sheephead closed season: the same two limits ({zone})", "Shore anglers may use no boat, kayak or other floating craft to help catch, carry or keep them." in s and "California’s boat-based sheephead season is closed" in s and "descending" not in s and "While it’s closed to boats, a boat, kayak or other craft that divers use to take or carry them may have no fishing gear aboard except spearfishing gear." in s and "reopens Mar 1" in s, s)
        o = await pg.evaluate("t => sfcT.num.fishRule('Sheephead', t)", "2027-06-01T19:00:00Z"); check(f"sheephead open season names it too ({zone})", "Shore anglers and divers: year-round. Shore anglers may use no boat, kayak or other floating craft to help catch, carry or keep them. In Jan and Feb, a boat, kayak or other craft that divers use to take or carry them may have no fishing gear aboard except spearfishing gear." in o, o)
        for t, shut in (("2027-03-31T19:00:00Z", True), ("2027-04-02T19:00:00Z", True), ("2027-04-03T06:59:59.500Z", True), ("2027-04-03T07:00:00Z", False), ("2027-04-03T19:00:00Z", False), ("2027-04-04T06:59:59Z", False)):   # 14 CCR 27.80 as the state has published it; San Diego's midnight
            c = await pg.evaluate("t => sfcT.num.fishRule('Chinook salmon', t)", t); q = await pg.evaluate("t => sfcT.num.season('Chinook salmon', t)", t)
            check(f"salmon at {t} ({zone})", ("opens April 3, 2027, with 2 a day and 24 in minimum, total length" in c and "can change that" in c) if shut else "2027 ocean salmon dates and limits aren’t confirmed in this app" in c, c)
            check(f"salmon in a plan at {t} ({zone})", q and (q["k"] == "closed" and "until April 3, 2027" in q["txt"] if shut else q["k"] == "unconfirmed" and "ocean salmon dates and limits aren’t confirmed" in q["txt"] and "rockfish" not in q["txt"]), q)
        g = await preset(pg, "blackseabass"); q = await pg.evaluate("t => sfcT.num.season('Black sea bass', t)", FIRST.isoformat())   # 14 CCR 28.10(a)
        check(f"giant sea bass: put back at once, where it was caught ({zone})", all("One caught by accident must be put back right away, where it was caught." in x for x in (g, (q or {}).get("txt", ""))), [g, q])
        check(f"closed season: the four never kept ({zone})", "Bronzespotted rockfish, cowcod, quillback and yelloweye can never be kept in California" in r, r)
    await pg.context.close()


async def overnight(b, zone):
    """Left open on the map past midnight, and a phone that slept through it."""
    pg = await open_app(b, dt.datetime(2027, 1, 1, 7, 43, tzinfo=UTC), zone, running=True)
    t = await preset(pg, "barracuda"); check(f"open at 11:43 PM: the 2026 size ({zone})", OLD["Barracuda"] in t, t)
    await pg.clock.fast_forward(15 * 60000); t = await tip(pg); check(f"still the 2026 size before midnight ({zone})", OLD["Barracuda"] in t, t)
    await pg.clock.fast_forward(3 * 60000); t = await tip(pg)   # 12:01 AM
    check(f"left open past midnight: the 2027 size, nothing tapped ({zone})", NEW["Barracuda"] in t and "17 in" not in t, t)
    on = await pg.evaluate("document.querySelector('#presets [data-preset=barracuda]').classList.contains('on')"); check(f"the fish picked is still picked ({zone})", on)
    await pg.context.close()

    pg = await open_app(b, dt.datetime(2027, 1, 1, 6, 0, tzinfo=UTC), zone, running=True)
    await preset(pg, "spottedbass"); await pg.clock.pause_at(dt.datetime(2027, 1, 1, 6, 30, tzinfo=UTC))
    await pg.clock.set_system_time(dt.datetime(2027, 1, 1, 14, 0, tzinfo=UTC))   # asleep: the clock moves, no timer runs
    await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    t = await tip(pg); check(f"opened again after midnight: the 2027 size at once ({zone})", NEW["Spotted bay bass"] in t, t)
    await pg.context.close()


async def deep_reef(b):
    """The deep-reef views: the tip's depths and the map's green depths are the same rule, overnight and on a reload."""
    band = "[document.querySelector('#dMin').value, document.querySelector('#dMax').value]"
    pg = await open_app(b, dt.datetime(2027, 1, 1, 7, 40, tzinfo=UTC), running=True)
    t = await preset(pg, "rockfish"); r = await pg.evaluate(band); check("rockfish on Dec 31: 300 to 600 ft in the tip and on the map", "300–600 ft" in t and r == ["300", "600"], [r, t])
    await pg.clock.fast_forward(21 * 60000); t = await tip(pg); r = await pg.evaluate(band)
    check("rockfish past midnight: closed, and the depths match the tip", "is closed Jan 1 through Mar 31" in t and "Green marks 100–600 ft" in t and r == ["100", "600"], [r, t])
    await pg.context.close()
    pg = await open_app(b, dt.datetime(2027, 1, 2, 18, tzinfo=UTC), state='{"port":2,"mode":"gray","preset":"lingcod","dBand":true,"dMin":300,"dMax":600}')
    t = await tip(pg); r = await pg.evaluate(band); check("lingcod saved in December, opened in January: the depths match the tip", "Green marks 100–600 ft" in t and r == ["100", "600"], [r, t])
    await pg.context.close()
    pg = await open_app(b, dt.datetime(2027, 1, 2, 18, tzinfo=UTC), state='{"port":2,"mode":"gray","preset":null,"dBand":true,"dMin":250,"dMax":610}')
    r = await pg.evaluate(band); check("depths they set themselves stay as set", r == ["250", "610"], r)
    await pg.context.close()


async def plan(pg, fish, day):
    await pg.evaluate("document.querySelector('#brandHome').click()")
    await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click(); document.querySelector('#hpage [data-pt=trip]').click(); sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    await pg.evaluate("""([fish, day]) => { const q = s => document.querySelector(s); q('#planFish').value = fish; q('#planRange').value = '15'; q('#planOffshore').checked = false;
      q('#planFish').dispatchEvent(new Event('change', { bubbles: true })); const d = q(`#planDays [data-day="${day}"]`);
      if (d) d.click(); else { q('#planDate').value = day; q('#planDate').dispatchEvent(new Event('change', { bubbles: true })); } }""", [fish, day])
    await pg.wait_for_timeout(300)
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.evaluate("document.querySelector('#planGo').click()")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=20000)
    await pg.wait_for_timeout(200)
    r = await pg.evaluate("[document.querySelector('#planOut .plantitle')?.textContent || '', document.querySelector('#planOut .planrule')?.textContent || '']")
    d = dt.date.fromisoformat(day)
    check(f"the {fish} plan is for {day}", f"{d:%b} {d.day}" in r[0] and fish in r[0], r[0])
    return r[1]


async def plans(b):
    """A plan made in December for each side of New Year, one for a trip that comes home on January 1, and one made on January 1."""
    pg = await open_app(b, dt.datetime(2026, 12, 30, 18, tzinfo=UTC), "Asia/Tokyo")
    for f in ("Calico bass", "Barracuda", "White seabass", "Bonito", "Sand bass", "Spotted bay bass"):
        t = await plan(pg, f, "2026-12-31"); check(f"{f} plan for Dec 31", OLD[f] in t, t)
        t = await plan(pg, f, "2027-01-01"); check(f"{f} plan for Jan 1, made Dec 30", NEW[f] in t, t)
    await pg.context.close()
    pg = await open_app(b, dt.datetime(2027, 1, 1, 4, tzinfo=UTC))   # 8 PM on December 31: a night trip comes home in 2027
    for f in OLD:
        t = await plan(pg, f, "2026-12-31"); check(f"{f} plan for the night of Dec 31, home on Jan 1", NEW[f] in t, t)
    await pg.context.close()
    pg = await open_app(b, dt.datetime(2027, 1, 1, 18, tzinfo=UTC), "Pacific/Honolulu")
    t = await plan(pg, "Barracuda", "2027-01-01"); check("Barracuda plan made on Jan 1", NEW["Barracuda"] in t, t)
    await pg.context.close()


async def plan_left_open(b):
    """A plan for the afternoon of December 31, still on the screen past midnight: a boat out later than planned reads the size that applies now."""
    line = "document.querySelector('#planOut .planrule').textContent"
    for asleep in (False, True):
        pg = await open_app(b, dt.datetime(2026, 12, 31, 22, tzinfo=UTC), running=True)
        t = await plan(pg, "Calico bass", "2026-12-31"); check("an afternoon plan for Dec 31", OLD["Calico bass"] in t, t)
        if asleep:
            await pg.clock.pause_at(dt.datetime(2026, 12, 31, 23, tzinfo=UTC)); await pg.clock.set_system_time(dt.datetime(2027, 1, 1, 8, 16, tzinfo=UTC))
            await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        else:
            await pg.clock.fast_forward((10 * 60 + 2) * 60000)
        t = await pg.evaluate(line); n = await pg.evaluate("document.querySelectorAll('#planOut .planrule').length")
        check(f"still open past midnight, {'phone asleep' if asleep else 'screen on'}: the 2027 size, once", NEW["Calico bass"] in t and "10 in" not in t and n == 1, [n, t])
        await pg.context.close()
    for f, says in (("Rockfish", "is closed Jan 1 through Mar 31"), ("Lingcod", "is closed Jan 1 through Mar 31"), ("Sheephead", "is closed Jan 1 through the last day of February")):   # a season that closes at midnight
        pg = await open_app(b, dt.datetime(2026, 12, 31, 22, tzinfo=UTC), running=True)
        t = await plan(pg, f, "2026-12-31"); check(f"{f}: an afternoon plan for Dec 31 doesn't say it's closed", "It’s now" not in t and t.strip(), t)
        await pg.clock.fast_forward((10 * 60 + 2) * 60000); t = await pg.evaluate("document.querySelector('#planOut .planseason')?.textContent || ''")   # since 0.36.98 in the red box, with no places left
        n = await pg.evaluate("document.querySelectorAll('#planOut [data-plan-spot], #planOut [data-plan-bk]').length")
        check(f"{f}: still open past midnight, the plan says the season closed", says in t and "No spots suggested" in t and n == 0, [n, t])
        await pg.context.close()


async def words(b):
    """Mexico: only what CONAPESCA's page confirms, a permit for each person (Kyle, Dec 23, 2026). Rockfish and lingcod: the Groundfish Exclusion Areas are named, as sculpin's line does."""
    pg = await open_app(b, dt.datetime(2026, 12, 20, 20, tzinfo=UTC))
    app = await pg.evaluate("fetch('app.js').then(r => r.text())"); spots = await pg.evaluate("fetch('data/spots.json').then(r => r.json()).then(j => j.spots.map(s => [s.n, s.note || '', sfcT.plan.mex(s.lat, s.lon)]))")
    old = re.compile(r"(licen[sc]e and (a )?boat permit|Mexican (fishing )?licen[sc]e)", re.I)
    check("no line still asks for a Mexican license and boat permit", not old.search(app) and not any(old.search(n) for _, n, _ in spots), [m.group(0) for m in old.finditer(app)][:9])
    say = [(n, t) for n, t, _ in spots if "permit" in t]
    check("the four spot notes with paperwork say the same thing", len(say) == 4 and all("each person needs a Mexican fishing permit. Check Mexico’s boat and entry paperwork before you cross." in t for _, t in say), say)
    t = await preset(pg, "wahoo"); check("wahoo tip", "South of the border, Mexican rules apply and each person needs a Mexican fishing permit." in t, t)
    gea = "Groundfish Exclusion Areas such as The 43 are closed to rockfish and lingcod all year."
    for p in ("rockfish", "vermilion", "bocaccio", "lingcod"):
        t = await preset(pg, p); check(f"{p} tip names the exclusion areas once", t.count(gea) == 1, t)
    for f in ("Rockfish", "Vermilion rockfish", "Bocaccio", "Lingcod"):
        r = await pg.evaluate("f => sfcT.num.fishRule(f, '2027-04-20T20:00:00Z')", f); check(f"{f} in April 2027 names the exclusion areas once", r.count(gea) == 1, r)
        r = await pg.evaluate("f => sfcT.num.fishRule(f, '2026-12-20T20:00:00Z')", f); check(f"{f} in December names the exclusion areas and the never-keep fish or device once", r.count(gea) == 1 and r.count("descending device") == 1, r)
        r = await pg.evaluate("f => sfcT.num.fishRule(f, '2027-02-01T20:00:00Z')", f); check(f"{f} while closed: shore and spear fishing is outside the exclusion areas", "year-round, outside Groundfish Exclusion Areas." in r, r)
    await pg.context.close()
    ports = json.loads((Path(__file__).resolve().parent.parent / "web/data/spots.json").read_text())["ports"]
    pg = await open_app(b, dt.datetime(2026, 12, 20, 20, tzinfo=UTC), state=json.dumps({"port": next(i for i, p in enumerate(ports) if "Ensenada" in p["n"])}))
    await pg.evaluate("document.querySelector('.tabs [data-tab=today]')?.click()"); await pg.wait_for_function("() => (document.querySelector('#alertBox .mxline'))")
    t = await pg.evaluate("document.querySelector('#alertBox .mxline').textContent"); check("a Mexican harbor's card", "Each person needs a Mexican fishing permit. Check Mexico’s boat and entry paperwork before you cross." in t, t)
    await pg.context.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        jobs = [by_date(b), tips(b, LAST, False, "Asia/Tokyo"), tips(b, FIRST, True, "Asia/Tokyo"), tips(b, LAST, False, "Pacific/Honolulu"), tips(b, FIRST, True, "Pacific/Honolulu"),
                overnight(b, "America/Los_Angeles"), overnight(b, "Asia/Tokyo"), deep_reef(b), plans(b), plan_left_open(b), words(b)]
        limit = asyncio.Semaphore(2)

        async def one(job):
            async with limit:
                try:
                    await job
                except Exception as e:   # one broken part doesn't hide the rest
                    check(f"{job.__name__} ran to the end", False, e)
        await asyncio.gather(*(one(j) for j in jobs))
        await b.close()
    if errors:
        raise SystemExit("FAILED: " + ", ".join(errors))
    print("ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
