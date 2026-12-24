"""For every browser test:  import patient
It makes a test's waits count the page's own time, and tells the gate which of the app's files a page lost.

A test taps, waits 300 ms and looks. On a busy computer the page can stand still for a second, so those 300 ms pass before the app has done
anything, and a good test fails. After this import, pg.wait_for_timeout(300) goes in steps of 50 ms. A step counts for the time it took, but one
the page stood still in counts for an eighth of a second, however long it was. On a quick computer, and on a slow page that keeps running, 300 ms stay 300 ms.

It never makes a check easier: the check still looks once, at the same things, and one that says "nothing happened" gets stricter, since the app
really had its chance. The rest is for what needs more than a wait:
  patient.limit(pg, 4000)          every tap, field and wait for an element on this page: 4 seconds of the page's own time, then it fails
  patient.click(pg, sel, 3000)     the same for one tap
  patient.until(pg, js, 9000)      ask until it's so, or until that much of the page's own time has passed; the check after it decides
  patient.hear(pg), heard(pg)      every message (#toast) a person could see since hear(): a message hides by itself after 2.6 seconds, so
                                   looking for it after a wait can come too late"""
import asyncio, functools, json, os, time
from playwright._impl._browser_context import BrowserContext as _Context
from playwright._impl._errors import TimeoutError as _TimeoutError
from playwright._impl._frame import Frame as _Frame
from playwright._impl._page import Page as _Page

STEP, STILL, LIMIT = 50, 250, 20   # ms a step; ms from which a step means the page stood still; seconds a step may wait for a page that doesn't answer (one with an open dialog, say)
HARD = 30000   # ms a tap may take whatever the page does
# the browser's own timer and drawing, not the ones a set clock (pg.clock) puts in their place
ANSWER = """() => new Promise(r => { const c = globalThis.__pwClock, b = c && c.builtins || globalThis; b.setTimeout(r, 300); if (b.requestAnimationFrame) b.requestAnimationFrame(() => r()); })"""
_plain = _Page.wait_for_timeout


async def _own_time(frame, left):
    """Wait until the page has had `left` ms of its own."""
    while left > 0:
        t0 = time.monotonic(); await _plain(frame._page, min(STEP, left))
        try:
            await asyncio.wait_for(frame.evaluate(ANSWER), LIMIT)
        except asyncio.TimeoutError:
            print(f'NOTE the page did not answer for {LIMIT} seconds (an open dialog, or the app stands still)', flush=True)
            return
        except Exception:      # the page went to another address, or closed: the next step, or the test, says which
            pass
        took = (time.monotonic() - t0) * 1000
        left -= took if took < STILL else STILL / 2


async def _wait_for_timeout(self, timeout):
    await _own_time(self._main_frame, timeout)


_Page.wait_for_timeout = _wait_for_timeout


async def _within(frame, action, own, what):
    go, clock = asyncio.ensure_future(action), asyncio.ensure_future(_own_time(frame, own))
    try:
        await asyncio.wait({go, clock}, return_when=asyncio.FIRST_COMPLETED)
        if go.done():
            return go.result()
        raise _TimeoutError(f"{what}: not within {own} ms of the page's own time")
    finally:
        go.cancel(); clock.cancel()


def _limited(name):
    plain = getattr(_Frame, name)

    @functools.wraps(plain)
    async def do(self, *a, **k):
        own = getattr(self, '_own_limit', None)
        if own is None or k.get('timeout') is not None:
            return await plain(self, *a, **k)
        return await _within(self, plain(self, *a, **k), own, f'{name.strip("_")} {a[0] if a else k.get("selector", "")}')
    return do


_plain_click = _Frame._click
for _n in ('_click', 'dblclick', 'tap', '_fill', 'type', 'press', 'check', 'uncheck', 'hover', 'focus', 'select_option', 'set_input_files', 'wait_for_selector', 'wait_for_function',
           'text_content', 'inner_text', 'input_value', 'get_attribute'):
    setattr(_Frame, _n, _limited(_n))


def limit(pg, own):
    pg.set_default_timeout(HARD); pg._impl_obj._main_frame._own_limit = own


async def click(pg, sel, own):
    f = pg._impl_obj._main_frame
    await _within(f, _plain_click(f, sel, timeout=HARD), own, f'click {sel}')


async def until(pg, js, own=9000):
    while True:
        r = await pg.evaluate(js)
        if r or own <= 0: return r
        await pg.wait_for_timeout(100); own -= 100


HEAR = """() => { const t = document.querySelector('#toast'), see = () => { const s = t.textContent.trim(), h = window.__heard; if (!t.hidden && s && t.getClientRects().length && getComputedStyle(t).visibility !== 'hidden' && h[h.length - 1] !== s) h.push(s); };
  window.__heard = []; if (!window.__hears) { window.__hears = new MutationObserver(see); window.__hears.observe(t, { attributes: true, childList: true, characterData: true, subtree: true }); } }"""


async def hear(pg):
    await pg.evaluate(HEAR)


async def heard(pg, word=None, own=9000):
    """The messages since hear(), one after another; with a word, once one with that word has shown (or the time is up)."""
    if word: await until(pg, f'window.__heard.some(s => s.includes({json.dumps(word)}))', own)
    return ' | '.join(await pg.evaluate('window.__heard'))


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
