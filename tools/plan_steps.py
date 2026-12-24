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
