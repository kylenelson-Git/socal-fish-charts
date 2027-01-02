"""The Trip Plan's setup form (spec: "A shorter Trip Plan", release 2: "Setup folds away" and "Shorter setup"; and "After Make my plan, the
top of the finished plan is in view on a 390 x 844 screen, and screen readers land on it").

Real taps on a phone-size page. Made-up trips only."""
import asyncio
import os
import re

import test_plan_short as S
import test_trip_restrictions as T
from playwright.async_api import async_playwright
import patient   # waits count the page's own time

check, errors, gale, DEC, APR = T.check, T.errors, T.gale, T.DEC, T.APR
TESTING = "localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: 2 })); localStorage.setItem('sfc.ver', JSON.stringify('0.28.0'));"
STATE = """() => { const q = s => document.querySelector(s), on = s => !!q(s) && q(s).checkVisibility(), top = s => q(s) ? Math.round(q(s).getBoundingClientRect().top) : null, a = document.activeElement;
  const first = q('#planOut > *');
  return { form: on('#planGo') || on('#planDays'), go: on('#planGo'), change: on('#planChange'), ask: on('#planRequest'), card: on('#hpgYour'), top: first ? Math.round(first.getBoundingClientRect().top) : null,
    focus: a && a !== document.body ? (a.id || a.className || a.tagName) : '', focusIn: !!a && q('#planOut').contains(a), head: top('#planBox .planhead'), title: (q('.plantitle') || {}).innerText || '',
    plan: !!sfcT.plan.last(), sum: (q('#planBoat summary') || {}).innerText || '', status: (q('#planOut [role=status]') || {}).textContent || '' }; }"""
state = lambda pg: pg.evaluate(STATE)


async def screen(b, now=DEC, **kw):
    pg = await S.open_plan(b, now, **kw)
    await T.to_plan(pg)
    await pg.wait_for_timeout(400)
    return pg


async def make(pg, press="#planGo"):
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.click(press)
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
    await pg.wait_for_timeout(600)   # a tap in the first half second after folding is ignored (taps)
    return await state(pg)


async def short_form(b):
    pg = await screen(b)
    s = await state(pg)
    check("before a plan: the form is open, with no Change button and no Your plan card", s["form"] and s["go"] and not s["change"] and not s["card"] and not s["ask"], s)
    seen = await pg.evaluate("""() => Object.fromEntries(['#planDays','#planPort','#planTrip','#planFish','#planRange','#planOffshore','#planGo','#planSpeed','#cruiseRange','#backTime','#planBay','#planSmall']
        .map(x => [x, document.querySelector(x).checkVisibility()]))""")
    want = {k: k in ("#planDays", "#planPort", "#planTrip", "#planFish", "#planRange", "#planOffshore", "#planGo") for k in seen}
    check("day, harbor, trip length, fish, range and Offshore show; speed, return, bay and small boat are in the row", seen == want, seen)
    low = await pg.evaluate("Math.round(document.querySelector('#planGo').getBoundingClientRect().bottom)")
    bar = await pg.evaluate("(() => { const n = [...document.querySelectorAll('nav, #hbar, #sfbar')].filter(e => e.checkVisibility() && getComputedStyle(e).position === 'fixed').map(e => e.getBoundingClientRect().top).filter(t => t > 400); return n.length ? Math.min(...n) : innerHeight; })()")
    check("the whole form is on one 390 x 844 screen, above the bottom bar", low <= bar, (low, bar))
    check("the row says its settings while closed", re.search(r"Boat and return", s["sum"]) and "20 kn" in s["sum"] and "return estimated" in s["sum"] and "small boat off" in s["sum"], s["sum"])
    h = await pg.evaluate("document.querySelector('#planBoat summary').getBoundingClientRect().height")
    check("the row is at least 44 tall", h >= 44, h)
    await pg.click("#planBoat summary")
    seen = await pg.evaluate("['#planSpeed','#cruiseRange','#backTime','#planBay','#planSmall'].every(x => document.querySelector(x).checkVisibility())")
    check("tapping the row shows all four", seen, seen)
    await pg.fill("#planSpeed", "24")
    await pg.evaluate("document.querySelector('#planSpeed').dispatchEvent(new Event('change', { bubbles: true }))")
    await pg.fill("#backTime", "14:30")
    await pg.evaluate("document.querySelector('#backTime').dispatchEvent(new Event('change', { bubbles: true }))")
    await pg.check("#planSmall")
    await pg.check("#planBay")
    s = await state(pg)
    check("the row follows every setting", all(x in s["sum"] for x in ("24 kn", "back by 2:30 PM", "small boat on", "in the bay")), s["sum"])
    note = await pg.evaluate("(() => { const n = document.querySelector('#waterNote'); return n.checkVisibility() ? n.innerText : ''; })()")
    check("Stay in the bay: the form says why Offshore is off", "Bay only" in note and await pg.is_disabled("#planOffshore"), note)
    await pg.click("#autoBack")
    await pg.uncheck("#planBay")
    s = await state(pg)
    check("the row goes back to an estimated return", "return estimated" in s["sum"] and "in the bay" not in s["sum"], s["sum"])
    await pg.click("#slower")
    check("the row follows the speed buttons", "23 kn" in (await state(pg))["sum"], (await state(pg))["sum"])
    await pg.check("#planOffshore")
    note = await pg.evaluate("(() => { const n = document.querySelector('#waterNote'); return n.checkVisibility() ? n.innerText : ''; })()")
    check("Offshore: the form says what it looks for", "temperature breaks" in note, note)
    far = await pg.evaluate("(() => { const n = document.querySelector('#tripPortNote'); return n.checkVisibility(); })()")
    home = await pg.evaluate("document.querySelector('#port').selectedOptions[0].textContent === document.querySelector('#planPort').selectedOptions[0].textContent")
    check("another harbor: the form says the home port stays the same, and only then", far == (not home), (far, home))
    await pg.evaluate("(() => { const p = document.querySelector('#planPort'), q = document.querySelector('#port'); const i = [...p.options].findIndex(o => o.textContent === q.selectedOptions[0].textContent); p.selectedIndex = i; p.dispatchEvent(new Event('change', { bubbles: true })); })()")
    check("the home harbor: that note is gone", not await pg.evaluate("document.querySelector('#tripPortNote').checkVisibility()"))
    await pg.evaluate("document.querySelector('#planBoat').open = true")
    for w, scale in ((320, 1), (390, 1.3), (320, 2)):   # each element's own size: the form's sizes don't follow the page's
        await pg.set_viewport_size({"width": w, "height": 844})
        wide = await pg.evaluate("""k => { const all = [...document.querySelectorAll('#planForm *')]; all.forEach(e => { e.style.fontSize = ''; });
          const was = all.map(e => parseFloat(getComputedStyle(e).fontSize)); all.forEach((e, i) => { e.style.fontSize = was[i] * k + 'px'; });
          return all.filter(e => e.checkVisibility() && !e.closest('.plandays') && e.getBoundingClientRect().width && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.id || e.className || e.tagName); }""", scale)
        check(f"the form stays on the screen at {w} px, text x{scale}", not wide, wide)
    await pg.context.close()


async def folds(b):
    pg = await screen(b)
    await pg.select_option("#planFish", "Yellowtail")
    await pg.select_option("#planRange", "25")
    s = await make(pg)
    check("Make my plan folds the form away", s["plan"] and not s["form"] and s["change"] and not s["card"] and not s["ask"], s)
    check("the heading names the fish, day, harbor, range and speed", all(x in s["title"] for x in ("Yellowtail", "Dec 12", "Dana Point Harbor", "25 nm", "20 kn", "Change")), s["title"])
    check("the top of the plan is in view", s["top"] is not None and 0 <= s["top"] < 420, s)
    check("a screen reader lands on the plan", s["focusIn"], s["focus"])
    size = await pg.evaluate("(() => { const p = document.querySelector('#hpage'); return p.scrollHeight; })()")
    check("the whole page is at most 1¾ screens", size <= 1.75 * 844, size)
    box = await pg.evaluate("(() => { const r = document.querySelector('#planChange').getBoundingClientRect(); return [r.width, r.height]; })()")
    check("Change is at least 44 by 44", min(box) >= 44, box)

    await pg.click("#planChange")
    await pg.wait_for_timeout(300)
    s = await state(pg)
    check("Change opens the form and the What would you change? box, and keeps the plan", s["form"] and s["go"] and s["ask"] and s["plan"] and s["title"], s)
    check("Change puts the form in view and moves the reader there", s["head"] is not None and 0 <= s["head"] < 420 and not s["focusIn"] and s["focus"], s)
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.select_option("#planRange", "15")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
    await pg.wait_for_timeout(300)
    s = await state(pg)
    check("a change with the form open remakes the plan and leaves the form open", s["form"] and s["ask"] and "15 nm" in s["title"], s)
    s = await make(pg)
    check("Make my plan folds it again", not s["form"] and s["change"] and s["focusIn"], s)

    await pg.click("#planChange")
    await pg.fill("#planRequest", "within 10 nm")
    s = await make(pg, "#applyRequest")
    note = await pg.evaluate("(() => { const n = document.querySelector('#requestNote'); return n.textContent; })()")
    check("a request in words remakes the plan, folds the form and shows the plan", not s["form"] and "10 nm" in s["title"] and s["focusIn"] and 0 <= s["top"] < 420, (s, note))
    said = await pg.evaluate("[...document.querySelectorAll('#hpage [role=status]')].filter(e => e.checkVisibility()).map(e => e.textContent).join(' ')")
    check("and says on screen what it changed", "Plan updated" in said and "10 nm" in said, said)

    # a warnings refresh or a remake behind a folded form keeps it folded; a plan that can no longer stand brings the form back
    await pg.evaluate("document.querySelector('#planSmall').click()")
    await pg.wait_for_timeout(1500)
    s = await state(pg)
    check("a remake behind a folded form keeps it folded", s["plan"] and not s["form"] and s["change"], s)
    await pg.evaluate("(() => { const p = document.querySelector('#planOffshore'); const f = document.querySelector('#planFish'); f.value = 'Halibut'; p.checked = true; p.dispatchEvent(new Event('change', { bubbles: true })); })()")
    await pg.wait_for_timeout(400)
    s = await state(pg)
    check("no plan any more: the form is back, with the reason", not s["plan"] and s["form"] and not s["change"] and not s["ask"] and "Choose a fishing style" in s["status"], s)
    await pg.context.close()


async def early(b):
    """A plan made by tapping a day or a trip length, before Make my plan, never closes the form under the angler's finger."""
    pg = await screen(b)
    await pg.select_option("#planFish", "Yellowtail")
    y = await pg.evaluate("document.querySelector('#planTrip').getBoundingClientRect().top")
    s = await make(pg, "#planTrip [data-trip=full]")
    y2 = await pg.evaluate("document.querySelector('#planTrip').getBoundingClientRect().top")
    check("a tap on Full day makes the plan and leaves the form where it is", s["plan"] and s["form"] and abs(y - y2) <= 1 and not s["focusIn"], (s, y, y2))
    s = await make(pg)
    check("then Make my plan folds it", not s["form"] and s["change"], s)
    await pg.context.close()


async def warned(b):
    pg = await screen(b, alerts=gale(DEC, ["PZZ740", "PZZ745", "PZZ750", "PZZ775"], 2, 40))
    await pg.select_option("#planFish", "Yellowtail")
    s = await make(pg)
    first = await pg.evaluate("document.querySelector('#planOut').innerText")
    check("under a gale: the warning is the first thing in view, and Change is on screen", first.strip().startswith("Gale Warning") and 0 <= s["top"] < 420 and s["change"] and s["focusIn"], (s, first[:200]))
    await pg.click("#planChange")
    await pg.wait_for_timeout(300)
    s = await state(pg)
    check("under a gale: Change opens the form", s["form"] and s["ask"], s)
    await pg.context.close()


async def none_found(b):
    """No plan comes out: the form stays, and the reason is in view."""
    pg = await screen(b, only=["coronados"])
    await pg.click("#planBoat summary")
    await pg.check("#planBay")
    await pg.click("#planBoat summary")
    await pg.select_option("#planRange", "5")
    await pg.click("#planGo")
    await pg.wait_for_timeout(3000)
    s = await state(pg)
    y = await pg.evaluate("(() => { const e = document.querySelector('#planOut [role=status]').getBoundingClientRect(); return [e.top, e.bottom, innerHeight]; })()")
    if not s["plan"]:
        check("no bay spots: the switch the message names is on screen", "Stay in the bay" in s["status"] and await pg.is_visible("#planBay"), s)
        check("no plan: the form stays and the reason is on screen", s["form"] and s["status"] and 0 <= y[0] and y[1] <= y[2], (s, y))
        check("no plan: the reason isn't against the edge of the screen", y[2] - y[1] >= 8, y)   # (Dec 23: flush with it, a wider font put its last tenth of a pixel below)
    else:
        check("no plan: the sample gives none", False, s)
    await pg.context.close()


async def taps(b):
    """A second tap that lands after the form has folded doesn't open what is now under the finger."""
    pg = await screen(b)
    await pg.select_option("#planFish", "Yellowtail")
    await pg.select_option("#planRange", "25")
    await make(pg)
    at = await pg.evaluate("""() => [...document.querySelectorAll('#planOut [data-plan-spot], #planOut summary, #planChange')].map(e => { const r = e.getBoundingClientRect(); return [r.left + 20, r.top + r.height / 2]; }).filter(([x, y]) => y < 760)""")
    for x, y in at:
        if not await pg.evaluate("document.querySelector('#planGo').checkVisibility()"):
            await pg.click("#planChange")
        n = await pg.evaluate("sfcT.plan.stamp()")
        await pg.evaluate("document.querySelector('#planGo').click()")
        await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
        await pg.wait_for_function("() => !document.querySelector('#planGo').checkVisibility()")
        await pg.mouse.click(x, y)
        await pg.wait_for_timeout(100)
        s = await pg.evaluate("[document.querySelector('#planOut').checkVisibility(), document.querySelectorAll('#planOut details[open]').length, document.querySelector('#planGo').checkVisibility()]")
        check(f"a second tap at {round(x)}, {round(y)} right after folding does nothing", s == [True, 0, False], s)
        await pg.wait_for_timeout(700)
    await pg.click("#planOut details[data-row=tides] > summary")
    check("a moment later the plan answers taps", await pg.evaluate("document.querySelector('#planOut details[data-row=tides]').open"))
    await pg.context.close()


async def slow(b):
    """Make my plan is still working when another day is tapped: the first tap doesn't fold the form later."""
    pg = await screen(b)
    hold = {"on": True, "n": 0}

    async def tide(route):
        if hold["on"]:
            hold["on"] = False
            hold["n"] += 1
            await asyncio.sleep(3)
        try:
            await S.tides(route)
        except Exception:
            pass
    await pg.route("https://api.tidesandcurrents.noaa.gov/**", tide)
    await pg.select_option("#planFish", "Yellowtail")
    await pg.evaluate("Object.keys(localStorage).filter(k => /tide/i.test(k)).forEach(k => localStorage.removeItem(k))")
    await pg.click("#planGo")
    await pg.wait_for_timeout(500)
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.evaluate("document.querySelectorAll('#planDays button')[2].click()")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
    s = await state(pg)
    await pg.wait_for_timeout(4000)
    s2 = await state(pg)
    check("a newer day tap wins: the form stays open when the older request ends", hold["n"] == 1 and s["form"] and s2["form"] and s2["plan"] and not s2["focusIn"], (hold, s, s2))
    await pg.context.close()


async def dropped(b):
    """A folded plan is dropped by a change made elsewhere: the reason is on screen on every phone, and the keyboard isn't lost."""
    for w, h in ((390, 844), (375, 667), (320, 568)):
        pg = await screen(b)
        await pg.set_viewport_size({"width": w, "height": h})
        await pg.select_option("#planFish", "Yellowtail")
        await make(pg)
        await pg.focus("#planChange")
        await pg.evaluate("(() => { const p = document.querySelector('#port'); p.value = [...p.options].map(o => o.value).find(v => v !== p.value); p.dispatchEvent(new Event('change', { bubbles: true })); })()")
        await pg.wait_for_timeout(500)
        got = await pg.evaluate("""() => { const e = [...document.querySelectorAll('#planBox [role=status]')].filter(e => e.checkVisibility() && /Harbor changed/.test(e.textContent)), r = e[0] && e[0].getBoundingClientRect(); const a = document.activeElement;
          return { n: e.length, top: r && r.top, bottom: r && r.bottom, high: innerHeight, form: document.querySelector('#planGo').checkVisibility(), lost: !a || a === document.body }; }""")
        check(f"harbor changed in Settings, {w}x{h}: the form is back with the reason on screen, once", got["form"] and got["n"] == 1 and 0 <= got["top"] and got["bottom"] < got["high"] - 80, got)
        check(f"harbor changed in Settings, {w}x{h}: the keyboard isn't lost", not got["lost"], got)
        await pg.context.close()


async def pointers(b):
    """A message that names a switch in the Boat and return row opens the row, or says where it is. The change box survives a new harbor."""
    pg = await screen(b)
    await pg.click("#planBoat summary")
    await pg.check("#planBay")
    note = await pg.inner_text("#waterNote")
    check("the bay note says where its switch is", "Boat and return" in note, note)
    await pg.uncheck("#planBay")
    await pg.select_option("#planFish", "Yellowtail")
    await make(pg)
    await pg.click("#planChange")
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.fill("#planRequest", "within 10 nm")
    await pg.select_option("#planPort", label="Oceanside Harbor")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
    await pg.wait_for_timeout(300)
    s = await state(pg)
    check("a new harbor keeps the change box and its words", s["form"] and s["ask"] and await pg.input_value("#planRequest") == "within 10 nm", s)
    s = await make(pg, "#applyRequest")
    await pg.click("#planChange")
    said = await pg.evaluate("[...document.querySelectorAll('#planBox [role=status]')].filter(e => e.checkVisibility()).map(e => e.textContent).join(' ')")
    check("Change clears the last answer", "Plan updated" not in said, said)
    await pg.context.close()


async def no_home(b):
    """Home switched off (CFG.homeScreen): the plan and the form still land near the top."""
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    pg.on("pageerror", lambda e: errors.append(str(e)[:150]))
    await pg.clock.set_fixed_time(DEC)
    await pg.route("**/*", lambda q: q.continue_() if q.request.url.startswith(T.BASE) else q.abort())
    await pg.route("**/sw.js", lambda q: q.abort())
    # Home is off, so its pre-0.29 port migration never runs. Use an already chosen harbor.
    await pg.add_init_script(TESTING + "localStorage.setItem('sfc.portSet', '1');")

    async def off(route):
        got = await route.fetch()
        text = await got.text()
        body = re.sub(r"homeScreen:\s*(true|!0)", "homeScreen:false", text)
        assert body != text
        await route.fulfill(response=got, body=body)
    await pg.route(re.compile(r"/app\.js(\?|$)"), off)
    await pg.goto(T.BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()")
    await pg.evaluate("document.querySelector('#sheet').dataset.state = 'full'")
    await pg.evaluate("f => sfcT.plan.fix(f)", S.CALM)
    await pg.wait_for_timeout(800)
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.click("#planGo")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
    await pg.wait_for_timeout(900)
    s = await state(pg)
    check("Home off: the plan lands in the top half of the screen", not s["form"] and s["top"] is not None and 0 <= s["top"] < 422, s)
    await pg.click("#planChange")
    await pg.wait_for_timeout(400)
    s = await state(pg)
    check("Home off: Change brings the form to the top half", s["form"] and 0 <= s["head"] < 422, s)
    await ctx.close()


async def old_page(b):
    """A page saved by the last version with this version's script, and a phone without checkVisibility: the planner still works."""
    ctx = await b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    seen = []
    pg.on("pageerror", lambda e: seen.append(str(e)[:150]))
    await pg.clock.set_fixed_time(DEC)
    await pg.route("**/*", lambda q: q.continue_() if q.request.url.startswith(T.BASE) else q.abort())
    await pg.route("**/sw.js", lambda q: q.abort())
    await pg.add_init_script(TESTING)

    async def old(route):
        got = await route.fetch()
        await route.fulfill(response=got, body=re.sub(r' id="?(planForm|planBoat|planBoatNow|planNote|planWhy|tripPortNote)"?(?=[ >])', "", await got.text()))
    await pg.route(re.compile(r"/(index\.html)?(\?.*)?$"), old)
    await pg.add_init_script("delete Element.prototype.checkVisibility")
    await pg.goto(T.BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await T.to_plan(pg)
    await pg.evaluate("f => sfcT.plan.fix(f)", S.CALM)
    gone = await pg.evaluate("!document.querySelector('#planForm') && !document.querySelector('#planBoatNow')")
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.click("#planGo")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n, timeout=25000)
    await pg.wait_for_timeout(300)
    check("an old page with the new script still makes a plan, with no errors", gone and await pg.evaluate("!!sfcT.plan.last() && !!document.querySelector('.plantitle')") and not seen, (gone, seen))
    await ctx.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        sem = asyncio.Semaphore(2)

        async def one(f):
            async with sem:
                try:
                    await f(b)
                except Exception as e:   # one broken trip doesn't hide the rest
                    check(f"{f.__name__} ran to the end", False, e)
        await asyncio.gather(*[one(f) for f in (short_form, folds, early, warned, none_found, taps, slow, dropped, pointers, no_home, old_page) if not os.environ.get("ONLY") or f.__name__ == os.environ["ONLY"]])
        await b.close()
    print("ALL PASS" if not errors else f"FAILED: {', '.join(errors)}")
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    asyncio.run(main())
