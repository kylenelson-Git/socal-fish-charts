"""When two warnings cover the same waters, the stronger one leads: a storm before a gale, a gale before hazardous seas.
A watch for a gale or worse comes before a small craft advisory, and one that's certain before one that may not apply.
The Weather Service lists them in any order, so each check runs with either one first in the feed.
Read where a warning is shown: the plan, its shared text, the map's plan bubble, the Notices card and list, and Home's banner and wind.
Runs on the local fixture with all outside requests blocked. Made-up trips only."""
import asyncio
import datetime as dt
import sys

from playwright.async_api import async_playwright
import patient   # waits count the page's own time

import test_trip_restrictions as T

NOW = T.APR
IN, OFF = "PZZ740", "PZZ745"   # the San Diego harbors' inshore and offshore waters
UP = "PZZ655"                  # the next waters up the coast
WINDS = {"Storm Warning": "45 to 55 kt", "Gale Warning": "35 to 45 kt", "Hazardous Seas Warning": "20 to 30 kt", "Small Craft Advisory": "15 to 25 kt"}
CARD = "({ lab: document.querySelector('#hpage [data-card=warn] .hclab').textContent, sum: document.querySelector('#hpage [data-card=warn] .hcsum').textContent })"
MARK = [dict(id="m", name="Secret", type="pin", lat=32.70, lon=-117.40)]


def alert(event, start, end, *zones, sure="Likely"):
    return {"properties": {"event": event, "id": f"{event}{start}", "onset": (NOW + dt.timedelta(hours=start)).isoformat(),
            "ends": (NOW + dt.timedelta(hours=end)).isoformat(), "sent": (NOW - dt.timedelta(hours=9)).isoformat(), "headline": "Fixture", "certainty": sure,
            "description": f"* WHAT...West winds {WINDS.get(event, '35 to 45 kt')}.", "geocode": {"UGC": list(zones)}}}


def orders(*rows):
    """The same warnings, in the feed's order and the other way around."""
    return (("weaker first", {"features": list(rows)}), ("stronger first", {"features": list(rows)[::-1]}))


def leads(name, text, *names):
    """Each is there, and first named in this order."""
    at = [text.lower().find(n.lower()) for n in names]
    T.check(name, -1 not in at and at == sorted(at), (at, text[:500]))


async def no_plan(pg):
    """The map's plan bubble and the form's own list, once a plan has gone."""
    await pg.evaluate(T.choose("Halibut", "25", "offshore"))   # halibut aren't offshore: no plan until one of the two is changed
    await pg.wait_for_function("() => !sfcT.plan.last() && /Choose a fishing style/.test(document.querySelector('#planOut').textContent)")
    return await pg.evaluate("({ out: document.querySelector('#planOut').textContent, bubble: document.querySelector('#bubbleCaution').textContent })")


async def plan(pg, nm="25"):
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.evaluate("""nm => { const q = s => document.querySelector(s); q('#planFish').value = 'Yellowtail'; q('#planRange').value = nm;
      q('#planFish').dispatchEvent(new Event('change', { bubbles: true })); q('#planGo').click(); }""", nm)
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=20000)
    await pg.wait_for_timeout(200)
    return await pg.evaluate("""() => { window.__shared = null; document.querySelector('#planShare').click();
      return { P: sfcT.plan.last(), text: document.querySelector('#planOut').textContent, top: document.querySelector('#planOut .planverdict').textContent, share: window.__shared || '' }; }""")


async def both(b, name, alerts, first, then, marks=()):
    """The plan and what it shares both lead with `first`, and still name `then`."""
    pg = await T.open_app(b, NOW, alerts, only=["f43"] if marks else None, marks=marks)
    await pg.select_option("#planPort", label="Point Loma")
    r = await plan(pg)
    T.check(f"{name}: the plan opens with the {first}", first in r["top"] and then not in r["top"].split(first)[0], r["top"])
    leads(f"{name}: the plan names the {then} after it", r["text"], first, then)
    leads(f"{name}: so does the shared text", r["share"], first, then)
    if marks:
        T.check(f"{name}: the plan has the saved mark, so the share is the private one", any(s["mine"] for s in r["P"]["spots"]) and "Secret" not in r["share"], r["P"]["spots"])
    return pg


async def same_waters(b):
    for tag, a in orders(alert("Gale Warning", -6, 40, IN, OFF), alert("Storm Warning", -2, 30, IN, OFF)):
        pg = await both(b, f"storm and gale, {tag}", a, "Storm Warning", "Gale Warning")
        w = await pg.evaluate("sfcT.v036.windAlert()")
        T.check(f"storm and gale, {tag}: Home's wind is the storm's", w and [w["lo"], w["hi"]] == [45, 55] and w["event"] == "Storm warning", w)
        leads(f"storm and gale, {tag}: the Notices list has the storm on top", await pg.text_content("#alertBox"), "Storm Warning", "Gale Warning")
        leads(f"storm and gale, {tag}: so has the Notices card", await pg.text_content("#hpage [data-card=warn]"), "Storm warning", "Gale Warning")
        await T.home(pg)
        chip = await pg.evaluate("[...document.querySelectorAll('#warnChip b')].map(x => x.textContent)")
        T.check(f"storm and gale, {tag}: Home's banners name the storm", chip == ["Offshore: Storm Warning", "Inshore: Storm Warning"], chip)
        await T.to_plan(pg)
        r = await no_plan(pg)
        T.check(f"storm and gale, {tag}: with no plan, the map's plan bubble names the storm", r["bubble"].startswith("Storm Warning"), r)
        leads(f"storm and gale, {tag}: and the form lists it first", r["out"], "Storm Warning", "Gale Warning")
        await pg.context.close()
    for tag, a in orders(alert("Hazardous Seas Warning", -6, 40, IN, OFF), alert("Gale Warning", -2, 30, IN, OFF)):
        pg = await both(b, f"gale and seas, {tag}", a, "Gale Warning", "Hazardous Seas Warning")
        await pg.context.close()


async def saved_mark(b):
    """What's shared from a plan with a saved mark is put together apart from the plan, so it's checked apart."""
    for tag, a in orders(alert("Gale Warning", -6, 40, IN, OFF), alert("Storm Warning", -2, 30, IN, OFF)):
        pg = await both(b, f"saved mark, {tag}", a, "Storm Warning", "Gale Warning", marks=MARK)
        await pg.context.close()
    for tag, a in orders(alert("Gale Warning", -6, 40, UP), alert("Storm Warning", -2, 30, UP)):   # within reach of the harbor, but not matched to a stop
        pg = await T.open_app(b, NOW, a, only=["f43"], marks=MARK)
        await pg.select_option("#planPort", label="Mission Bay")
        r = await plan(pg, "50")
        T.check(f"up the coast, saved mark, {tag}: neither is matched to the trip", not any(x["covers"] for x in r["P"]["advs"]), r["P"]["advs"])
        leads(f"up the coast, saved mark, {tag}: the share has the storm first", r["share"], "Storm Warning", "Gale Warning")
        await pg.context.close()


async def later(b):
    """A gale now, and three more warnings later. The card has room for one of them by name: the strongest, not the soonest."""
    rows = [alert("Gale Warning", -6, 8, OFF), alert("Hazardous Seas Warning", 14, 40, OFF), alert("Storm Warning", 20, 40, OFF), alert("Small Craft Advisory", 16, 50, OFF)]
    for tag, a in orders(*rows):
        pg = await T.open_app(b, NOW, a)
        card = await pg.evaluate(CARD)
        T.check(f"gale now, storm later, {tag}: the card is headed by the warning in effect", card["lab"].startswith("Gale warning"), card)
        T.check(f"gale now, storm later, {tag}: and names the storm next", "Storm Warning" in card["sum"] and "Hazardous" not in card["sum"], card)
        await pg.context.close()


async def doubtful(b):
    """A gale that's certain still comes before a storm that may not apply. Both are named."""
    for tag, a in orders(alert("Gale Warning", -6, 40, IN, OFF), alert("Storm Warning", -2, 30, IN, OFF, sure="Possible")):
        pg = await both(b, f"certain gale, possible storm, {tag}", a, "Gale Warning", "Storm Warning")
        leads(f"certain gale, possible storm, {tag}: the Notices card has the gale first", await pg.text_content("#hpage [data-card=warn]"), "Gale warning", "Storm Warning")
        r = await no_plan(pg)
        T.check(f"certain gale, possible storm, {tag}: with no plan, the bubble names the gale", r["bubble"].startswith("Gale Warning"), r)
        leads(f"certain gale, possible storm, {tag}: and the form lists it first", r["out"], "Gale Warning", "Storm Warning")
        await pg.context.close()
    pg = await T.open_app(b, NOW, {"features": [alert("Storm Warning", -2, 30, IN, OFF, sure="Possible")]})
    r = await no_plan(pg)
    T.check("only a possible storm: the bubble says it may not apply", r["bubble"].startswith("May apply · Storm Warning"), r)
    await pg.context.close()


async def whole_list(b):
    """Not only the first one: every row of the list keeps the order, in the plan, its shared text and the Notices list."""
    names = ["Storm Warning", "Gale Warning", "Hazardous Seas Warning", "Hurricane Force Wind Watch", "Gale Watch", "Small Craft Advisory", "Dense Fog Advisory"]
    for tag, a in orders(*[alert(n, -6 + i, 40, IN, OFF) for i, n in enumerate(names[::-1])]):
        for marks in ((), MARK):
            pg = await T.open_app(b, NOW, a, only=["f43"] if marks else None, marks=marks)
            await pg.select_option("#planPort", label="Point Loma")
            r = await plan(pg)
            t = f"seven at once, {tag}, {'with' if marks else 'no'} saved mark"
            leads(f"{t}: the plan lists them strongest first", r["text"], *names)
            leads(f"{t}: so does the shared text", r["share"], *names)
            leads(f"{t}: and the Notices list", await pg.text_content("#alertBox"), *names)
            await pg.context.close()


async def watches(b):
    """A small craft advisory now, then fog, more small craft and a watch for a gale or worse. The card names the watch next, however many are ahead of it."""
    for watch in ("Gale Watch", "Storm Watch", "Hurricane Watch"):
        for tag, a in orders(alert("Small Craft Advisory", -6, 8, OFF), alert("Dense Fog Advisory", 13, 20, OFF), alert(watch, 14, 40, OFF), alert("Small Craft Advisory", 30, 50, OFF)):
            pg = await T.open_app(b, NOW, a)
            card = await pg.evaluate(CARD)
            T.check(f"{watch.lower()} later, {tag}: the card is headed by the advisory in effect, and names the watch next",
                    card["lab"].startswith("Small craft advisory") and watch in card["sum"] and "Fog" not in card["sum"], card)
            await pg.context.close()


async def main():
    only = sys.argv[2:]
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for f in (same_waters, saved_mark, later, doubtful, whole_list, watches):
            if not only or f.__name__ in only:
                await f(b)
        await b.close()
    print("FAILED: " + "; ".join(T.errors) if T.errors else "all warning order checks passed")
    raise SystemExit(bool(T.errors))


if __name__ == "__main__":
    asyncio.run(main())
