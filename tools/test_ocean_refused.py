"""Refresh, the open water panel, and the chart while waiting for a day.
Run with python tools/test_ocean_refused.py. Every request is answered in memory or blocked.
"""
import base64
import datetime as dt
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright
import patient   # waits count the page's own time

WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "http://127.0.0.1:8796/"
SHOTS = os.environ.get("OCEAN_SHOTS")
NOW = dt.datetime(2026, 12, 11, 20, tzinfo=dt.timezone.utc)
PORT = dict(n="Sample Harbor", lat=33.2, lon=-117.58, out=270, z=["PZZ740"], tide=None)
CHART = dict(grid=dict(nx=5, ny=5, lon0=-119, lat0=32, res=0.5),
             depth="u8:" + base64.b64encode(bytes([60] * 25)).decode(),
             land=[[-117.6, 32], [-117.6, 34], [-117, 34], [-117, 32], [-117.6, 32]],
             rings=[], contFm=[dict(label=50, lines=[[[-117.9, 32], [-117.8, 33], [-117.85, 34]]])])


def day(n):
    date = f"2026-12-{n}"
    return dict(CHART, built=date + "T19:00:00Z", stats=dict(fromSharp=date),
                headline=dict(h1="Water", lede="", buoyEnd=f"Dec {n}"),
                range=[60, 75], days=[date], sdays=[date], brk=[], buoys=[],
                temp="t8:" + base64.b64encode(bytes([100 if n == 10 else 120] * 25)).decode())


def gale():
    def at(hours):
        return (NOW + dt.timedelta(hours=hours)).isoformat()
    return dict(properties=dict(id="sample-gale", event="Gale Warning", headline="Sample gale",
                                geocode={"UGC": PORT["z"]}, sent=at(-2), onset=at(-1), ends=at(6),
                                expires=at(6), status="Actual", messageType="Alert", severity="Moderate",
                                certainty="Likely", urgency="Expected", references=[]))


class Phone:
    def __init__(self, browser, answer):
        self.harbors = answer if isinstance(answer, str) and answer.startswith("ports_") else None
        self.two = answer == "two_ports"   # a second harbor, and a Weather Service forecast for both
        self.answer = 503 if self.harbors or self.two else answer
        self.points = 0
        self.spots = 0
        self.calls = self.charts = 0
        self.errors = []
        self.held = []
        self.ctx = browser.new_context(service_workers="block", viewport=dict(width=390, height=844),
                                       device_scale_factor=2, is_mobile=True, has_touch=True,
                                       timezone_id="America/Los_Angeles")
        self.ctx.route("**/*", self.reply)
        state = {"test": 1, "ver": "9.9.9", "tipsSeen": 1, "portSet": 1,
                 "state": dict(mode="gray", cur="off", port=0, legMini=True)}
        self.ctx.add_init_script("""for (const [k,v] of Object.entries(%s))
            localStorage.setItem('sfc.' + k, JSON.stringify(v));""" % json.dumps(state))
        p = self.p = self.ctx.new_page()
        p.on("pageerror", lambda e: self.errors.append(str(e)))
        p.set_default_timeout(4000)
        p.clock.install(time=NOW - dt.timedelta(minutes=1))
        p.clock.pause_at(NOW)
        p.goto(BASE + "index.html")
        self.settle()

    def reply(self, route):
        url = route.request.url
        if not url.startswith(BASE):
            if urlsplit(url).path == "/alerts/active":
                return route.fulfill(headers={"Access-Control-Allow-Origin": "*"},
                                     json=dict(type="FeatureCollection", updated=NOW.isoformat(),
                                               features=[gale()] if self.harbors else []))
            if self.two and urlsplit(url).netloc == "api.weather.gov":
                grid = "/gridpoints/" in url
                self.points += grid
                wind = dict(values=[dict(validTime=NOW.strftime("%Y-%m-%dT%H:00:00+00:00") + "/P2D", value=18.5)])
                props = dict(updateTime=NOW.isoformat(), windSpeed=wind) if grid else dict(
                    forecastGridData="https://api.weather.gov/gridpoints/SGX/1,1")
                return route.fulfill(headers={"Access-Control-Allow-Origin": "*"}, json=dict(properties=props))
            return route.abort()
        name = urlsplit(url).path[1:]
        if name == "data/app.json":
            self.calls += 1
            if self.answer == "hang":
                self.held.append(route)
                return
            if self.answer == "offline":
                return route.abort()
            if self.answer in ("null", "empty_day"):
                return route.fulfill(content_type="application/json", body="null" if self.answer == "null" else "{}")
            if self.answer in (503, "slow_chart", "empty_chart"):
                return route.fulfill(status=503, body="")
            headers = {"X-SFC-Saved": "1"} if self.answer == "saved" else {}
            return route.fulfill(headers=headers, json=day(10 if self.answer == 10 else 11))
        if name == "data/spots.json":
            self.spots += 1
            if self.harbors and self.spots <= (2 if self.harbors == "ports_late" else 1):
                if self.harbors == "ports_error":
                    return route.fulfill(status=503, json={"error": "unavailable"})
                if self.harbors == "ports_wrong":
                    return route.fulfill(status=503, json=dict(ports=[dict(PORT, z=["PZZ650"])], spots=[]))
                status = 503 if self.harbors == "ports_503" else 200
                return route.fulfill(status=status, json=dict(ports=[], spots=[]))
            return route.fulfill(json=dict(ports=[PORT] + [dict(PORT, n="Second Harbor", lat=33.4)] * self.two, spots=[]))
        if name == "data/chart.json":
            self.charts += 1
            if self.answer == "empty_chart" and self.charts == 1:
                return route.fulfill(json={})
            if self.answer == "slow_chart":
                self.held.append(route)
                return
            return route.fulfill(json=CHART)
        if name == "data/mpa.json":
            return route.fulfill(json=dict(areas=[dict(name="Invented Outer Reserve", type="SMR", noTake=True, rule="no fishing of any kind",
                rings=[[[31.49, -118.76], [31.49, -118.74], [31.51, -118.74], [31.51, -118.76], [31.49, -118.76]]])]))   # an empty list counts as not loaded
        file = WEB / name
        if file.parent in (WEB, WEB / "vendor", WEB / "fonts", WEB / "icons" / "ui") and file.is_file():
            return route.fulfill(path=file)
        return route.fulfill(status=404, body="")

    def settle(self):
        self.p.wait_for_timeout(150)  # drain intercepted requests with the page clock still paused

    def advance(self, ms):
        self.p.clock.fast_forward(ms)
        self.settle()

    def show_map(self):
        self.p.evaluate("document.querySelector('#mapTile').click()")
        self.p.clock.run_for(450)
        self.settle()

    def visible(self, yes):
        self.p.evaluate("""v => {
          Object.defineProperty(document, 'visibilityState', {configurable:true, value:v?'visible':'hidden'});
          Object.defineProperty(document, 'hidden', {configurable:true, value:!v});
          document.dispatchEvent(new Event('visibilitychange'));
        }""", yes)
        self.settle()

    def refresh(self):
        self.p.evaluate("document.querySelector('[data-refresh]').click()")
        self.p.wait_for_selector("[data-refresh].spin", state="detached")
        return self.p.inner_text("#toast")

    def shot(self, name):
        if SHOTS:
            self.p.screenshot(path=Path(SHOTS) / (name + ".png"))

    def more(self):
        self.p.evaluate("sfcT.short.tap(33.2, -117.82); document.querySelector('#rdMore').click()")
        self.p.clock.run_for(350)


def first_refresh(f):
    f.show_map()
    f.answer = "saved"
    msg = f.refresh()
    f.shot("saved")
    assert f.p.evaluate("!!sfcT.D") and "saved" in msg and "Updated" not in msg, msg


def fresh_refresh(f):
    f.show_map()
    f.answer = 11
    msg = f.refresh()
    f.shot("updated")
    assert "Updated" in msg and f.calls == 2, msg


def open_card(f):
    f.show_map()
    f.more()
    assert "65°F" in f.p.inner_text("#rdWater")
    f.answer = 11
    f.refresh()
    f.advance(7500)
    f.shot("more")
    water = f.p.inner_text("#rdWater")
    assert f.p.get_attribute("#rdMore", "aria-expanded") == "true"
    assert "Dec 11" in f.p.text_content("#stamp") and "Dec 11" in water and "67°F" in water, water
    assert "Dec 10" not in water and "67°F" in f.p.text_content("#rdNums")


def chart(f):
    assert f.p.text_content("#homeRetry") == "Try again"
    f.show_map()
    f.advance(5100)
    f.shot("chart")
    assert f.charts == 1 and f.p.evaluate("!sfcT.D && sfcT.layers.fixed().getLayers().length === 1"), f.charts
    assert f.p.text_content("#port") == PORT["n"]
    assert "Couldn’t load" in f.p.text_content("#stamp")
    f.p.evaluate("sfcT.short.tap(33.2, -117.45)")
    assert "On land" in f.p.text_content("#rdCur")
    f.more()
    f.shot("depth")
    assert "≈" in f.p.inner_text("#rdDepth") and "°F" not in f.p.inner_text("#rdWater")
    f.answer = 11
    f.advance(25000)
    assert "67°F" in f.p.inner_text("#rdWater") and f.charts == 1


def late_chart(f):
    assert len(f.held) == 1 and f.p.text_content("#port") == PORT["n"]
    f.answer = 11
    f.refresh()
    f.held.pop().fulfill(json=dict(CHART, contFm=[]))
    f.settle()
    assert f.p.evaluate("!!sfcT.D && sfcT.layers.fixed().getLayers().length === 1")
    f.advance(30000)
    assert f.calls == 2


def schedule(f):
    for count, delay in enumerate([30000, 120000, 600000, 600000], 1):
        f.advance(delay - 1)
        assert f.calls == count, (count, f.calls)
        if count == 4:
            f.answer = 11
        f.advance(1)
        assert f.calls == count + 1, (count + 1, f.calls)
    assert f.p.evaluate("!!sfcT.D") and f.charts == 1 and f.p.is_hidden("#homeRetry")
    f.advance(300000)  # before the normal half-hour refresh
    assert f.calls == 5, f.calls


def background(f):
    f.visible(False)
    f.advance(90000)
    assert f.calls == 1
    f.answer = 11
    f.visible(True)
    f.visible(True)
    assert f.calls == 2 and f.p.evaluate("!!sfcT.D"), f.calls


def timeout(f):
    f.advance(30000)  # the initial download has made no progress
    assert f.calls == 1 and f.charts == 1, (f.calls, f.charts)
    f.answer = 11
    f.advance(29999)
    assert f.calls == 1
    f.advance(1)
    assert f.calls == 2 and f.p.evaluate("!!sfcT.D")


def manual(f):
    f.advance(29000)
    f.answer = "hang"
    f.p.evaluate("document.querySelector('#homeRetry').click()")
    f.advance(2000)
    assert f.calls == 2, f.calls
    f.held.pop().fulfill(json=day(11))
    f.settle()
    f.advance(120000)
    assert f.calls == 2 and f.p.evaluate("!!sfcT.D")


def choices(f):
    """What someone picked in Plan while the day was missing is still picked when a retry nobody asked for brings the day."""
    pick = "['#planPort','#planFish','#planRange'].map(q => document.querySelector(q).value)"
    f.p.wait_for_selector("#planPort option[value='1']", state="attached")   # (the harbors are in the list: on a slow machine they come after the page is ready)
    f.p.evaluate("""for (const [q, v] of [['#planPort', '1'], ['#planFish', 'Halibut'], ['#planRange', '30']]) {
      const el = document.querySelector(q); el.value = v; el.dispatchEvent(new Event('change', {bubbles: true})); }""")
    before = f.p.evaluate(pick)
    f.answer = 11
    f.advance(30000)
    after = f.p.evaluate(pick)
    assert f.p.evaluate("!!sfcT.D") and before[:2] == ["1", "Halibut"] and before[2] and after == before, (before, after)


def joined(f):
    """Refresh tapped while a retry is out waits for that one. What the retry checked counts as checked."""
    f.answer = "hang"
    f.advance(30000)
    f.p.evaluate("document.querySelector('[data-refresh]').click()")
    f.settle()
    f.held.pop().fulfill(json=day(11))
    f.p.wait_for_selector("[data-refresh].spin", state="detached")
    msg = f.p.inner_text("#toast")
    asked = f.points
    assert f.calls == 2 and "Updated" in msg, (f.calls, msg)
    assert asked and "Forecasts checked" in msg.replace("Warnings and forecasts", "Forecasts"), (asked, msg)


def catch_waits(f):
    """A catch saved while the day was missing keeps waiting, and gets that day's water when a retry brings it."""
    read = "sfcT.DB.all().then(l => l.find(e => e.id === 'c-sample').cond)"
    f.p.evaluate("""t => sfcT.DB.put({id: 'c-sample', t, species: 'Calico bass', lat: 33.2, lon: -117.82, src: 'gps',
      cond: {pend: true}})""", (NOW - dt.timedelta(minutes=5)).isoformat())
    f.p.reload()
    f.settle()
    f.advance(20000)
    waiting = f.p.evaluate(read)
    f.answer = 11
    f.advance(10000)
    f.p.clock.run_for(50000)
    f.settle()
    got = f.p.evaluate(read)
    assert f.p.evaluate("!!sfcT.D") and waiting == {"pend": True}, waiting
    assert "pend" not in got and got["sst"]["f"] == 67, got


def harbor_recovery(f):
    f.answer = 11
    f.advance(30000)
    f.p.clock.run_for(500)
    home = f.p.inner_text("#warnChip")
    stamp_before = f.p.text_content("#stamp")
    retry = f.p.is_visible("#homeRetry")
    f.shot(f.harbors + "-home")
    if retry:
        f.p.evaluate("document.querySelector('#homeRetry').click()")
        f.settle()
    f.show_map()
    msg = f.refresh()
    stamp = f.p.text_content("#stamp")
    port = f.p.text_content("#port")
    f.shot(f.harbors + "-map")
    detail = (f.spots, port, retry, home, stamp, msg)
    assert f.spots == 2 and port == PORT["n"] and not retry, detail
    assert "gale warning" in home.lower() and "gale warning" in stamp_before.lower(), detail
    assert "gale warning" in stamp.lower(), detail
    assert "Warnings checked just now" in msg, detail


def late_harbors(f):
    f.answer = 11
    f.show_map()
    msg = f.refresh()
    assert "Warnings checked just now" not in msg, msg
    f.visible(False)
    f.advance(150000)
    assert f.calls == 2 and f.spots == 2
    f.visible(True)
    assert f.spots == 3 and "gale warning" in f.p.text_content("#stamp").lower()


def overlap(f, saved_first):
    source = "startup" if f.held else "retry"
    if not f.held:
        f.answer = "hang"
        f.p.evaluate("document.querySelector('#homeRetry').click()")
        f.settle()
    f.show_map()
    f.p.evaluate("document.querySelector('[data-refresh]').click()")
    f.settle()
    assert len(f.held) == 2, f.calls
    saved, live = f.held
    for route in ([saved, live] if saved_first else [live, saved]):
        f.held.remove(route)
        if route is saved:
            route.fulfill(headers={"X-SFC-Saved": "1"}, json=day(10))
        else:
            route.fulfill(json=day(11))
        f.settle()
    f.p.wait_for_selector("[data-refresh].spin", state="detached")
    stamp, msg = f.p.text_content("#stamp"), f.p.inner_text("#toast")
    f.shot(source + ("-saved-first" if saved_first else "-live-first"))
    assert "Dec 11" in stamp and "Updated" in msg, (source, stamp, msg)
    assert f.p.evaluate("sfcT.temp(33.2, -117.82)") == 67


def saved_first(f):
    overlap(f, True)


def live_first(f):
    overlap(f, False)


def blank_day(f):
    f.answer = 11
    f.advance(30000)
    stamp = f.p.text_content("#stamp")
    assert f.calls == 2 and "Dec 11" in stamp, (f.calls, stamp)


def blank_chart(f):
    f.advance(30000)
    lines = f.p.evaluate("sfcT.layers.fixed().getLayers().length")
    assert f.charts == 2 and lines == 1 and not f.p.evaluate("!!sfcT.D"), (f.charts, lines)


def main():
    cases = [(first_refresh, 503), (fresh_refresh, "offline"), (open_card, 10),
             (chart, 503), (late_chart, "slow_chart"), (schedule, 503), (background, "offline"), (timeout, "hang"), (manual, 503)]
    cases += [(harbor_recovery, x) for x in ("ports_empty", "ports_503", "ports_error", "ports_wrong")]
    cases += [(late_harbors, "ports_late"), (choices, "two_ports"), (joined, "two_ports"), (catch_waits, 503)]
    cases += [(test, start) for test in (saved_first, live_first) for start in ("hang", 503)]
    cases += [(blank_day, "null"), (blank_day, "empty_day"), (blank_chart, "empty_chart")]
    failures = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for test, answer in cases:
            f = Phone(browser, answer)
            name = f"{test.__name__} ({answer})"
            try:
                test(f)
                assert not f.errors, f.errors
                print("PASS", name)
            except Exception as e:
                print("FAIL", name, ascii(e), f.errors)
                failures.append(name)
            finally:
                for route in f.held:
                    route.abort()
                f.settle()
                f.ctx.close()
        browser.close()
    print("FAILS", failures or "none")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
