"""Taps a test needs before it can use the Trip Plan's setup form: once a plan is made the form is folded behind Change, and speed, return time,
Stay in the bay and Small boat sit in the "Boat and return" row. Real taps, the ones an angler makes."""


async def plan_form(pg, ask=False):   # ask: the "What would you change?" box is wanted too, which only Change opens
    if await pg.evaluate("(() => { const c = document.querySelector('#planChange'); return !!c && c.checkVisibility() && !document.querySelector('#planGo').checkVisibility(); })()") or ask and not await pg.is_visible("#planRequest"):
        await pg.wait_for_timeout(550)   # the plan ignores a tap in its first half second (the second half of a double tap on Make my plan)
        await pg.click("#planChange")
        if not await pg.is_visible("#planGo"):   # a busy machine can finish drawing the plan after the wait above, and then that tap counted as the second half of the first
            await pg.wait_for_timeout(900); await pg.click("#planChange")
    if await pg.evaluate("(() => { const d = document.querySelector('#planBoat'); return d.checkVisibility() && !d.open; })()"):
        await pg.click("#planBoat > summary")


READY = """n => { const shown = e => !!e && e.checkVisibility(), out = document.querySelector('#planOut'); if (!(sfcT.plan.stamp() > n)) return false;
  return sfcT.plan.last() ? !shown(document.querySelector('#planGo')) : !out.textContent.startsWith('Working it out'); }"""


async def plan_ready(pg, n, timeout=45000):
    """After a tap on Make my plan: wait for the plan that tap makes. n: sfcT.plan.stamp() from before it. The count alone isn't enough: once there's a
    plan, changing the fish, the distance or Small boat makes one too, and that one can count first. The test then read or tapped while its own plan was
    still being made, or in the half second when a new plan ignores taps (a deploy stopped on it, Dec 24). Only the plan from the tap folds the form;
    with nothing to plan, the form stays and the reason takes the place of "Working it out"."""
    await pg.wait_for_function(READY, arg=n, timeout=timeout)
