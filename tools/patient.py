"""For every browser test:  import patient
It makes a test's waits count the page's own time, and tells the gate which of the app's files a page lost.

A test taps, waits 300 ms and looks. On a busy computer the page can stand still for a second, so those 300 ms pass before the app has done
anything, and a good test fails. After this import, pg.wait_for_timeout(300) ends when the page itself has had its 300 ms: it goes in steps of
50 ms, and each step counts only once the page has answered and drawn a picture, however long that took. On a quick computer that is the same 300 ms.

It never makes a check easier: the check still looks once, at the same things. One that says "nothing happened" gets stricter, since the app
really had its chance. What has no known time (an answer from the server, the end of a zoom) needs until(): it asks until it's so, or until the
limit, and the check after it decides."""
import asyncio, json, os, time
from playwright._impl._browser_context import BrowserContext as _Context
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


# What a page asked our own test server for and didn't get, for the gate to say when the test fails (tools/run_gate.py, lost_files): a page without
# home.js fails with an error that names something else. A file the test itself held back, or one dropped because the page moved on, isn't lost.
OURS, MEANT = ('http://127.0.0.1', 'http://localhost'), ('net::ERR_ABORTED', 'net::ERR_FAILED', 'net::ERR_INTERNET_DISCONNECTED', 'net::ERR_BLOCKED_BY_CLIENT')
_new_page, _t0 = _Context.new_page, time.monotonic()


def _lost(r):
    if r.url.startswith(OURS) and r.failure not in MEANT:
        with open(os.environ['SCB_GATE_LOST'], 'a') as f:
            f.write(json.dumps([r.url.split('?')[0].split('/', 3)[-1], r.failure, round(time.monotonic() - _t0, 1)]) + '\n')


async def _new_page_heard(self):
    pg = await _new_page(self)
    if os.environ.get('SCB_GATE_LOST'):
        pg.on('requestfailed', _lost)
    return pg


_Context.new_page = _new_page_heard
