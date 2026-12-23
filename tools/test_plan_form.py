"""The Trip Plan's setup form (spec: "A shorter Trip Plan", release 2: "Setup folds away" and "Shorter setup"; and "After Make my plan, the
top of the finished plan is in view on a 390 x 844 screen, and screen readers land on it").

Real taps on a phone-size page. Made-up trips only."""
import asyncio
import os
import re

import test_plan_short as S
import test_trip_restrictions as T
from playwright.async_api import async_playwright

check, errors, gale, DEC, APR = T.check, T.errors, T.gale, T.DEC, T.APR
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
    await pg.wait_for_timeout(300)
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
    for w, scale in ((320, 1), (390, 1.3)):
        await pg.set_viewport_size({"width": w, "height": 844})
        await pg.evaluate("s => { document.documentElement.style.fontSize = s === 1 ? '' : s * 100 + '%'; }", scale)
        await pg.wait_for_timeout(200)
        wide = await pg.evaluate("[...document.querySelectorAll('#planForm *')].filter(e => e.checkVisibility() && !e.closest('.plandays') && e.getBoundingClientRect().width && e.getBoundingClientRect().right > innerWidth + 1).map(e => e.id || e.className || e.tagName)")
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
    await pg.select_option("#planRange", "5")
    await pg.click("#planGo")
    await pg.wait_for_timeout(3000)
    s = await state(pg)
    y = await pg.evaluate("(() => { const e = document.querySelector('#planOut [role=status]').getBoundingClientRect(); return [e.top, e.bottom, innerHeight]; })()")
    if not s["plan"]:
        check("no plan: the form stays and the reason is on screen", s["form"] and s["status"] and 0 <= y[0] and y[1] <= y[2], (s, y))
    else:
        check("no plan: the sample gives none", False, s)
    await pg.context.close()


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
        await asyncio.gather(*[one(f) for f in (short_form, folds, early, warned, none_found) if not os.environ.get("ONLY") or f.__name__ == os.environ["ONLY"]])
        await b.close()
    print("ALL PASS" if not errors else f"FAILED: {', '.join(errors)}")
    raise SystemExit(bool(errors))


if __name__ == "__main__":
    asyncio.run(main())
