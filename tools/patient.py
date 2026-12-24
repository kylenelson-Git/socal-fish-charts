"""Waits that count the page's own time, for the browser tests:  import patient

A test taps, waits 300 ms and looks. On a busy computer the page can stand still for a second, so those 300 ms pass before the app has done
anything, and a good test fails. After this import, pg.wait_for_timeout(300) ends when the page itself has had its 300 ms: it goes in steps of
50 ms, and each step counts only once the page has answered and drawn a picture, however long that took. On a quick computer that is the same 300 ms.

It never makes a check easier: the check still looks once, at the same things. One that says "nothing happened" gets stricter, since the app
really had its chance. What has no known time (an answer from the server, the end of a zoom) needs until(): it asks until it's so, or until the
limit, and the check after it decides."""
import asyncio
from playwright._impl._page import Page as _Page

STEP, LIMIT = 50, 20   # ms a step; seconds one step may wait for a page that doesn't answer (one with an open dialog, say)
# the browser's own timer and drawing, not the ones a set clock (pg.clock) puts in their place
ANSWER = """() => new Promise(r => { const c = globalThis.__pwClock, b = c && c.builtins || globalThis; b.setTimeout(r, 300); if (b.requestAnimationFrame) b.requestAnimationFrame(() => r()); })"""
_plain = _Page.wait_for_timeout


async def _wait_for_timeout(self, timeout):
    now, left = asyncio.get_running_loop().time, timeout
    while left > 0:
        t0 = now(); await _plain(self, min(STEP, left))
        try:
            await asyncio.wait_for(self._main_frame.evaluate(ANSWER), LIMIT)
        except asyncio.TimeoutError:
            return
        except Exception:      # the page went to another address, or closed: the next step, or the test, says which
            pass
        left -= min((now() - t0) * 1000, STEP + 15)   # (the 15: the picture)


_Page.wait_for_timeout = _wait_for_timeout


async def until(pg, js, limit=20000, every=100):
    """Ask the page until `js` is true, for `limit` ms at most. Returns the last answer; the check after it decides."""
    end = asyncio.get_running_loop().time() + limit / 1000
    while True:
        try: r = await pg.evaluate(js)
        except Exception as e: r = None; err = e
        else: err = None
        if r or asyncio.get_running_loop().time() > end:
            if err: raise err
            return r
        await asyncio.sleep(every / 1000)
