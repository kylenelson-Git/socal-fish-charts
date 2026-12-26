"""Replay marine reading ages on Point Loma's pinned data, entirely on loopback.

Run with Python 3.10+ and Playwright's installed Chromium:
    python tools/test_reading_ages.py
The test starts its own server and does not need libfaketime, the gate's
symlink farm, or a running dashboard. No files are written by the replay.

The forecast map's time slider describes the valid hour. Issue age is checked
in the expanded legend. Chart and calendar scenarios use the same local server.
"""

import asyncio
import base64
import datetime as dt
import hashlib
import json
import mimetypes
import re
import threading
from contextlib import contextmanager
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright, expect


TOOLS = Path(__file__).resolve().parent
WEB = TOOLS.parent / "web"
FIXTURES = TOOLS / "fixtures"
DATA = FIXTURES / "data-2026-12-11"
HOUR = dt.timedelta(hours=1)
CHECKPOINTS = (0, 1, 6, 24, 72)
POINT_TIDE = "697d6e8bf381e008"  # saved Point Loma TWC0405, Pacific high/low
EXPECT_MS = 6000
LOST_FILES = {
    "observations": {"now.json"},
    "seas": {"wind.json"},
    "currents": {"currents.json", "curfc.json"},
    "sharp": {"app.json"},
    "sharp-fresh": {"app.json"},
    "blend": {"app.json"},
    "color": {"app.json"},
}

REMAP = """(origin) => {
  const fetchFrom = window.fetch.bind(window);
  const local = new Set(['api.weather.gov', 'api.tidesandcurrents.noaa.gov']);
  window.fetch = (input, init) => {
    const url = new URL(input instanceof Request ? input.url : input, location.href);
    if (!local.has(url.hostname)) return fetchFrom(input, init);
    const path = '/fixture/' + url.hostname + url.pathname + url.search;
    return fetchFrom(origin + path, init);
  };
}"""
SEED = """try {
  if (!localStorage.getItem('sfc.portSet')) {
    localStorage.setItem('sfc.state', JSON.stringify({port: 3, screen: 'day'}));
    localStorage.setItem('sfc.portSet', '1');
    localStorage.setItem('sfc.tipsSeen', '1');
    localStorage.setItem('sfc.lastBackup', String(Date.now()));
  }
} catch (_) {}"""


def json_bytes(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def pinned_data():
    manifest = json.loads((DATA / "MANIFEST.json").read_bytes())
    files = {}
    for name, metadata in manifest["files"].items():
        # Git on Windows may check out the textual JSON fixtures with CRLF.
        body = (DATA / name).read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(body).hexdigest() != metadata["sha256"]:
            raise ValueError(f"Pinned fixture does not match MANIFEST.json: {name}")
        files[name] = body
    return dt.datetime.fromisoformat(manifest["clock_utc"].replace("Z", "+00:00")), files


def chart_variant(name, body):
    if name in ("folded-color", "buoy-rows"):
        chart = json.loads(body)
        chart["chl"]["days"][-1] = "Dec 11"
        for b, t in zip(chart["buoys"], ("2026-12-11T19:15Z", "2026-12-11T05:15Z", None)):
            b.update(t=t, f=68.2, f24=67.5)
        return json_bytes(chart)
    if name == "sharp-fresh":
        chart = json.loads(body)
        # As in test_home_aging.py, pin a same-day look to cover the fresh/old boundary.
        chart["stats"]["fromSharp"] = "2026-12-11"
        chart["sdays"][-1] = "2026-12-11"
        chart["heads"] = []
        return json_bytes(chart)
    if name == "blend":
        chart = json.loads(body)
        # The fallback response shape used by test_blend_fallback_app.py.
        chart["stats"].update(fromSharp=None, src="blend", blendDay="2026-12-10", w=0.0)
        chart["sdays"] = []
        chart["brk"] = []
        chart["heads"] = ["The sharp satellite map didn’t download. This chart is NASA’s blend."]
        return json_bytes(chart)
    return body


def point_forecast(now, with_seas):
    start = now.replace(minute=0, second=0, microsecond=0) - 6 * HOUR

    def series(value):
        return {"values": [
            {"validTime": (start + i * HOUR).isoformat() + "/PT1H", "value": value}
            for i in range(174)
        ]}

    properties = {
        "updateTime": (now - HOUR).isoformat(),
        "windSpeed": series(6 * 1.852),
        "windGust": series(8 * 1.852),
        "windDirection": series(290),
    }
    if with_seas:
        properties.update(waveHeight=series(2 / 3.28084), wavePeriod=series(12))
    return {"properties": properties}


def alert_snapshot(now, gale):
    features = []
    if gale:
        sent = (now - HOUR).isoformat()
        end = (now + 16 * HOUR).isoformat()
        properties = {
            "id": "local-gale", "sender": "w-nws.webmaster@noaa.gov", "sent": sent,
            "messageType": "Alert", "status": "Actual", "event": "Gale Warning",
            "headline": "Gale Warning", "geocode": {"UGC": ["PZZ740", "PZZ745"]},
            "effective": sent, "onset": sent, "ends": end, "expires": end,
            "severity": "Severe", "certainty": "Likely", "urgency": "Expected",
            "description": "* WHAT...West winds 25 to 35 kt.\n\n* WHERE...Waters.\n\n* WHEN...Now.",
            "references": [],
        }
        features.append({"type": "Feature", "id": "local-gale", "geometry": None,
                         "properties": properties})
    return {"type": "FeatureCollection", "updated": now.isoformat(), "features": features}


class ReplayServer(ThreadingHTTPServer):
    request_queue_size = 64

    def __init__(self, name, start, files):
        super().__init__(("127.0.0.1", 0), Handler)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.name = name
        self.start = start
        self.hour = 0
        self.chart_status = 200
        self.files = dict(files)
        self.files["app.json"] = chart_variant(name, files["app.json"])
        tide = FIXTURES / "noaa-tides" / POINT_TIDE
        self.tide_url = tide.with_suffix(".url").read_text(encoding="utf-8").strip()
        self.tide_body = tide.with_suffix(".json").read_bytes()
        self.interrupted = set()


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB), **kwargs)

    def log_message(self, *_):
        pass

    def send_body(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass  # Chromium may cancel a request while changing screen.

    def send_json(self, value):
        self.send_body(200, json_bytes(value), "application/json")

    def lose(self, source):
        self.server.interrupted.add(source)
        self.send_body(503, b"fixture source unavailable", "text/plain")

    def do_GET(self):
        # Chromium also uses this server as its fallback proxy. Reject
        # proxy-form targets and never forward requests.
        u = urlsplit(self.path)
        if u.scheme or u.netloc or not u.path.startswith("/"):
            self.send_error(403)
            return
        if u.path.startswith("/fixture/"):
            self.serve_api(u)
            return
        if u.path.startswith("/data/"):
            name = u.path.removeprefix("/data/")
            if self.server.hour and name in LOST_FILES.get(self.server.name, ()):
                self.lose(name)
                return
            if name in self.server.files:
                status = self.server.chart_status if name == "app.json" else 200
                self.send_body(status, self.server.files[name], "application/json")
            else:
                self.send_error(404)
            return
        super().do_GET()

    def serve_api(self, u):
        server = self.server
        path = u.path.removeprefix("/fixture/")
        now = server.start + server.hour * HOUR
        if path == "api.weather.gov/alerts/active":
            if server.name == "warnings" and server.hour:
                self.lose("marine warnings")
            else:
                self.send_json(alert_snapshot(now, server.name == "warnings"))
            return
        if path.startswith("api.weather.gov/points/"):
            grid = server.origin + "/fixture/api.weather.gov/gridpoints/SGX/1,1"
            self.send_json({"properties": {"forecastGridData": grid}})
            return
        if path == "api.weather.gov/gridpoints/SGX/1,1":
            with_seas = not (server.name == "seas" and server.hour)
            if not with_seas:
                server.interrupted.add("point waves")
            self.send_json(point_forecast(now, with_seas))
            return
        if path.startswith("api.tidesandcurrents.noaa.gov/"):
            if server.name == "tide" and server.hour:
                self.lose("tide predictions")
            elif f"https://{path}?{u.query}" == server.tide_url:
                self.send_body(200, server.tide_body, "application/json")
            else:
                self.send_error(404)
            return
        self.send_error(404)


@contextmanager
def serve(name, start, files):
    with ReplayServer(name, start, files) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join(timeout=2)


async def visible_text(locator, text):
    await expect(locator).to_be_visible(timeout=EXPECT_MS)
    await expect(locator).to_contain_text(text, use_inner_text=True, timeout=EXPECT_MS)


async def absent(locator, text):
    await expect(locator).not_to_contain_text(text, use_inner_text=True, timeout=EXPECT_MS)


def card(page, key):
    return page.locator(f'[data-card="{key}"]')


async def show_today(page):
    tab = page.locator('.hpgtabs [data-pt="today"]')
    if not await tab.is_visible():
        # Let Home finish moving its tiles. A tap within 300 ms of a move
        # intentionally goes to the tile that used to occupy that space.
        await page.wait_for_timeout(450)
        await page.locator('#tiles [data-go="plan"]').click()
    await tab.click()


async def open_card(page, key):
    button = card(page, key).locator(".hcbtn")
    if await button.get_attribute("aria-expanded") != "true":
        await button.click()


async def show_map(page):
    tile = page.locator("#mapTile")
    if await tile.is_visible():
        await tile.click()
    else:
        await page.locator('#hbar [data-bar="map"]').click()
    await expect(page.locator("#modes")).to_be_visible(timeout=EXPECT_MS)


async def show_home(page):
    # The map uses a Home icon in place of the page's bottom navigation.
    if await page.locator('#hbar [data-bar="home"]').is_visible():
        await page.locator('#hbar [data-bar="home"]').click()
    else:
        await page.locator("#brandHome").click()
    await expect(page.locator("#line")).to_be_visible(timeout=EXPECT_MS)


async def age(page, server, hour):
    if not hour:
        return
    server.hour = hour
    await page.clock.set_fixed_time(server.start + hour * HOUR)
    await page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")


def home_cell(page, label):
    return page.locator("#line .hcell").filter(
        has=page.locator(".hlab", has_text=re.compile(rf"^{label}$", re.I))
    )


async def cell_words(page, label, value, note, old=False):
    item = home_cell(page, label)
    await visible_text(item.locator(".hval"), value)
    sub = item.locator(".hsub").first
    await visible_text(sub, note)
    if old:
        await expect(sub).to_have_class(re.compile(r"\bold\b"), timeout=EXPECT_MS)
    else:
        await expect(sub).not_to_have_class(re.compile(r"\bold\b"), timeout=EXPECT_MS)


async def observations(page, server):
    baseline = (("Wind", "ESE 1 KN", "Light"), ("Waves", "4.9 FT", "14 s period"),
                ("Water", "70.9°", "Surface"))
    for hour in CHECKPOINTS:
        if hour:
            await show_home(page)
        await age(page, server, hour)
        if hour < 24:
            for label, value, fresh_note in baseline:
                note = {0: fresh_note, 1: "2 h old", 6: "7 h old"}[hour]
                await cell_words(page, label, value, note, old=bool(hour))
        else:
            # The measurement is gone. A newly issued point forecast may
            # replace wind, and water can fall back to a dated satellite look.
            await cell_words(page, "Wind", "WNW 6 KN", "Forecast")
            await cell_words(page, "Waves", "—", "Over 12 h old", old=True)
            await cell_words(page, "Water", "71.0°", "Satellite, Dec 9", old=True)
        await show_today(page)
        await open_card(page, "now")
        if hour < 24:
            await visible_text(page.locator("#nowFacts"), "70.9°F")
            if hour:
                await visible_text(page.locator("#nowFacts"), f"({hour + 1} h old)")
        else:
            await expect(page.locator("#nowBox")).to_be_hidden(timeout=EXPECT_MS)
    assert "now.json" in server.interrupted, "Observation outage was not exercised"


async def offline_wind(page, server):
    await show_today(page)
    await page.locator('.hpgtabs [data-pt="trip"]').click()
    # A trip far enough ahead to remain actionable at the last checkpoint.
    await page.locator('#planDays [data-day="2026-12-15"]').click()
    await page.locator("#planGo").click()
    title = page.locator("#planOut .plantitle")
    await visible_text(title, "(best bet)")
    await visible_text(page.locator("#planOut .plancond"), "Available forecast")
    await visible_text(page.locator("#planOut .plancond"), "wind 6 kn")
    # The saved forecast was issued one hour before this replay starts.
    for hour in (0, 1, 6, 23, 24, 72):
        await show_home(page)
        if hour == 1:
            await page.context.set_offline(True)
            assert not await page.evaluate("navigator.onLine"), "Chromium is still online"
        await age(page, server, hour)
        tile = page.locator('#tiles [data-go="plan"]')
        if hour < 6:
            await visible_text(tile, "Best bet Tue")
        else:
            labels = {6: "7 hours old", 23: "24 hours old", 24: "25 hours old", 72: "3 days old"}
            await visible_text(tile, f"Forecast {labels[hour]}")
            await absent(tile, "Best bet")
        if hour >= 24:
            await cell_words(page, "Wind", "—", "Over 12 h old", old=True)
        await show_today(page)
        await open_card(page, "wind")
        if hour >= 24:
            await visible_text(card(page, "wind").locator(".hcsum"),
                               "The saved forecast is over 12 hours old")
        await page.locator('.hpgtabs [data-pt="trip"]').click()
        if hour >= 23:
            await visible_text(page.locator("#planOut .plancond"),
                               f"This forecast is {labels[hour]}. It said:")
            await absent(title, "(best bet)")
        elif hour == 6:
            await visible_text(page.locator("#planOut .plancond"), "7 hours old")
            await absent(title, "(best bet)")


async def seas(page, server):
    for hour in CHECKPOINTS:
        await age(page, server, hour)
        await show_today(page)
        await open_card(page, "wind")
        strip = page.locator("#fcStrip .fc:not(.keycol)")
        wave_numbers = strip.locator(".fv").filter(has_text=re.compile(r"\d"))
        if not hour:
            await visible_text(wave_numbers.first, "2′")
        else:
            # Surviving wind columns prove this is a partial response, not a
            # hidden card or a completely missing point forecast.
            await visible_text(strip.locator(".fw").first, "6")
            await expect(wave_numbers).to_have_count(0, timeout=EXPECT_MS)
        await show_map(page)
        wind = page.locator('#modes [data-mode="wind"]')
        if await wind.get_attribute("aria-selected") != "true":
            await wind.click()
        if not await page.locator("#optPanel").is_visible():
            await page.locator("#btnLayers").click()
        await page.locator('#wxView [data-v="seas"]').click()
        await page.locator("#optClose").click()
        if not await page.locator("#wxLabel").is_visible():
            await page.locator("#btnFc").click()
        await expect(page.locator("#wxLabel")).to_be_visible(timeout=EXPECT_MS)
        legend = page.locator("#legend")
        await legend.click()
        await visible_text(legend, "Seas (wave height)")
        if hour >= 6:
            await visible_text(legend, "NWS forecast from Fri, Dec 11, 11:37 AM")
        # The slider advances by valid time even while the expanded legend
        # keeps the earlier issue date.
        if hour == 72:
            await visible_text(page.locator("#wxLabel"), "Mon 11 AM")
        await legend.click()
        if hour >= 24:
            await page.locator("#btnLayers").click()
            await page.locator('#wxView [data-v="wind"]').click()
            await page.locator("#optClose").click()
            await legend.click()
            await visible_text(legend, "Wind, knots")
            await visible_text(legend, "NWS forecast from Fri, Dec 11, 11:37 AM")
            await legend.click()
        await show_home(page)
    assert {"point waves", "wind.json"} <= server.interrupted, "Wave outage was not exercised"


async def warnings(page, server):
    await open_card(page, "warn")
    warning = card(page, "warn")
    for hour in CHECKPOINTS:
        await age(page, server, hour)
        if not hour:
            await visible_text(warning.locator(".hclab"), re.compile(r"^gale warning$", re.I))
            await visible_text(warning.locator(".hcsum"), "Checked Fri, Dec 11, 12:15 PM PT")
        else:
            await visible_text(warning.locator(".hclab"), re.compile(r"last known · gale warning", re.I))
            await visible_text(warning.locator(".hcsum"), "Last complete check Fri, Dec 11, 12:15 PM PT")
            await visible_text(page.locator("#alertBox"), "Marine warnings not checked")
        if hour >= 24:
            await visible_text(warning.locator(".hcsum"), "End unconfirmed")
            await visible_text(page.locator("#alertBox"), "Possible warnings")
        else:
            await visible_text(warning.locator(".hcsum"), "Scheduled to end Sat, Dec 12, 4:15 AM PT")
    assert "marine warnings" in server.interrupted, "Warning outage was not exercised"


async def tide(page, server):
    events = {
        0: ("LOW", "-0.3 ft", "4:55 PM"),
        1: ("LOW", "-0.3 ft", "4:55 PM"),
        6: ("HIGH", "3.4 ft", "11:27 PM"),
        24: ("LOW", "-0.0 ft", "5:32 PM"),
    }
    for hour in CHECKPOINTS:
        if hour:
            await show_home(page)
        await age(page, server, hour)
        if hour in events:
            value, note, when = events[hour]
            await cell_words(page, "Tide", value, note)
            await visible_text(home_cell(page, "Tide").locator(".hsub2"), when)
        else:
            await cell_words(page, "Tide", "—", "No data", old=True)
        await show_today(page)
        await open_card(page, "tides")
        tide_note = page.locator("#tideNote")
        if hour < 24:
            await visible_text(tide_note, "NOAA tide predictions for Point Loma (station TWC0405)")
        elif hour == 24:
            await visible_text(tide_note, "Saved · NOAA tide predictions")
        else:
            await visible_text(tide_note, "Couldn’t load NOAA tides")
            await expect(page.locator("#tideList li")).to_have_count(0, timeout=EXPECT_MS)
    assert "tide predictions" in server.interrupted, "Tide outage was not exercised"


async def currents(page, server):
    for hour in CHECKPOINTS:
        await age(page, server, hour)
        await show_today(page)
        await open_card(page, "cur")
        summary = card(page, "cur").locator(".hcsum")
        if hour < 6:
            await visible_text(summary, re.compile(r"slight uphill", re.I))
            await visible_text(page.locator("#curNow"), "6 km radar")
        else:
            await visible_text(summary, f"{hour + 3} h old")
            await visible_text(page.locator("#curNow"), "No radar reading near this harbor right now.")
        await show_map(page)
        button = page.locator("#btnCur")
        if await button.get_attribute("aria-pressed") != "true":
            await button.click()
        legend = page.locator("#legend")
        await legend.click()
        await visible_text(legend, "Current now")
        if hour >= 6:
            await visible_text(legend, "2 km stale · 6 km stale")
        await legend.click()
        await show_home(page)
    assert "currents.json" in server.interrupted, "Radar outage was not exercised"


async def chart(page, server):
    for hour in CHECKPOINTS:
        await age(page, server, hour)
        await show_map(page)
        button = page.locator("#btnTemps")
        if await button.get_attribute("aria-pressed") != "true":
            await button.click()
        layers = page.locator("#optPanel")
        if not await layers.is_visible():
            await page.locator("#btnLayers").click()
        note = page.locator("#tbNote")
        if server.name == "color":
            await page.locator('#ovPick [data-ov="chl"]').click()
            days = {0: 4, 1: 4, 6: 4, 24: 5, 72: 7}[hour]
            await visible_text(note, f"Nov 29–Dec 7, {days} days old")
            await expect(note).to_have_class(re.compile(r"\bwarn\b"), timeout=EXPECT_MS)
        elif server.name == "blend":
            if hour < 24:
                await visible_text(note, "NASA’s gap-free blend (Dec 10, 1 day old)")
                await visible_text(note, "no sharp map or breaks this build")
            else:
                days = {24: 2, 72: 4}[hour]
                await visible_text(note, f"Temps Dec 10, {days} days old, NASA’s gap-free blend")
        elif server.name == "sharp-fresh":
            text = {0: "Dec 11, today", 1: "Dec 11, today", 6: "Dec 11, today",
                    24: "Dec 11, 1 day old", 72: "Dec 11, 3 days old"}[hour]
            await visible_text(note, text)
        else:
            days = {0: 2, 1: 2, 6: 2, 24: 3, 72: 5}[hour]
            await visible_text(note, f"Temps Dec 9, {days} days old")
        if server.name == "color":
            await visible_text(page.locator("#legend.mini .keystrip"), f"{days} days old")
        if hour >= 24 and server.name != "color":
            await visible_text(note, "This phone couldn’t check for a newer chart.")
        await page.locator("#optClose").click()
        if server.name == "color":
            await visible_text(page.locator("#legend.mini .keystrip"), f"{days} days old")
        if hour >= 24 and server.name != "color":
            day = {"sharp": 9, "sharp-fresh": 11, "blend": 10}[server.name]
            stamp = page.locator("#stamp")
            await visible_text(stamp, f"Temps Dec {day}")
            await visible_text(stamp, "old")
            if server.name == "blend":
                await visible_text(stamp, "blend")
        await show_home(page)
        if server.name != "color":
            chip = page.locator("#ageChip")
            await visible_text(chip, re.compile(r"temps dec", re.I))
            if hour >= 24:
                await visible_text(chip, re.compile(r"\bdays? old\b", re.I))
                await expect(chip).to_have_class(re.compile(r"\bold\b"), timeout=EXPECT_MS)
    assert "app.json" in server.interrupted, "Chart outage was not exercised"


async def folded_color(page, server):
    await show_map(page)
    if await page.locator("#btnTemps").get_attribute("aria-pressed") != "true":
        await page.locator("#btnTemps").click()
    if not await page.locator("#optPanel").is_visible():
        await page.locator("#btnLayers").click()
    await page.locator('#ovPick [data-ov="chl"]').click()
    await page.locator("#optClose").click()
    key = page.locator("#legend.mini .keystrip")
    await visible_text(key, "Water color")
    await page.evaluate("document.fonts.ready")
    for hour, age_text in ((0, "today"), (24, "1 day old"), (72, "3 days old")):
        await age(page, server, hour)
        await visible_text(key, age_text)
        await expect(page.locator("#legend")).to_have_attribute("aria-label", re.compile(age_text))
        await expect(key).to_be_in_viewport(ratio=1)
        # A redraw replaces the strip. Read the current element in the same
        # browser task that measures its full width and single-line height.
        size = await page.evaluate("""() => {
            const el = document.querySelector('#legend.mini .keystrip');
            return [el.scrollWidth, el.clientWidth, el.offsetHeight,
                    Math.ceil(parseFloat(getComputedStyle(el).lineHeight))];
        }""")
        assert 0 < size[0] <= size[1] and 0 < size[2] <= size[3], (size, await key.inner_text())


async def buoy_rows(page, server):
    await show_today(page)
    await open_card(page, "chart")
    table = page.locator("#buoyTable")
    rows = table.locator("tbody tr")
    await visible_text(rows.first, "68.2°")
    for hour in (0, 72):
        await age(page, server, hour)
        for i, stamp, hours in ((0, "Dec 11, 11:15 AM PT", 1), (1, "Dec 10, 9:15 PM PT", 15)):
            cell = rows.nth(i).locator("td").nth(1)
            await visible_text(cell, stamp)
            await visible_text(cell, f"{hour + hours} h old")
        await visible_text(rows.nth(2), "Time unknown")
        await absent(table.locator("thead"), re.compile("Latest", re.I))
        await visible_text(rows.first.locator("td").last, "67.5°")
        assert await table.evaluate("el => el.getBoundingClientRect().right <= innerWidth")


def next_chart(server):
    chart = json.loads(server.files["app.json"])
    chart["built"] = "2026-12-12T19:35Z"
    chart["headline"]["h1"] = "Saturday chart"
    cells = chart["grid"]["nx"] * chart["grid"]["ny"]
    values = base64.b64encode(bytes([100]) * cells).decode()
    chart.update(temp="t8:" + values, temp15="t15:" + values)
    return chart


async def refresh(page):
    return await page.evaluate("""async () => {
        await document.querySelector('[data-refresh]').onclick();
        return document.querySelector('#toast').innerText;
    }""")


async def check_chart(page):
    return await page.evaluate("""() => [sfcT.D.built, sfcT.temp(32.6, -118.6),
        sfcT.num.depthM(32.6, -118.6), document.querySelector('#h1').textContent]""")


async def renew(page, server):
    await show_map(page)
    original = await check_chart(page)
    assert original[1] and original[2]
    server.hour = 24
    await page.clock.set_fixed_time(server.start + 24 * HOUR)
    new = next_chart(server)
    g = new["grid"]
    blank = base64.b64encode(b"\xff" * (g["nx"] * g["ny"])).decode()
    variants = [
        (503, new), (502, {}), (200, {}), (200, dict(new, grid=None)),
        (200, dict(new, grid=dict(g, res=0))), (200, dict(new, grid=dict(g, lat0=None))),
        (200, dict(new, grid=dict(g, nx=g["nx"] + 1))),
        (200, dict(new, grid=dict(g, ny=1.5))), (200, dict(new, grid=dict(g, lon0=200))),
        (200, dict(new, temp=None, temp15=None)), (200, dict(new, depth="q8:AA==")),
        (200, dict(new, chl=dict(new["chl"], now="c8:AA=="))),
        (200, dict(new, temp15="t15:AA==")), (200, dict(new, temp="t8:AA==")),
        (200, dict(new, temp15="unknown:" + blank)),
        (200, dict(new, temp="t8:" + blank, temp15="t15:" + blank)),
        (200, dict(new, depth="q8:!")), (200, dict(new, chl=dict(new["chl"], age="i8:AA=="))),
        (200, dict(new, built=original[0], grid={})),
    ]
    for i, (status, data) in enumerate(variants):
        server.chart_status = status
        server.files["app.json"] = json_bytes(data)
        message = await refresh(page)
        assert await check_chart(page) == original, (i, status, message)
        assert "saved" in message and await page.evaluate("sfcT.plan.look().unchecked"), (i, message)
    await page.evaluate("sfcT.num.tap(32.6, -118.6)")
    await expect(page.locator("#readout")).to_be_visible()
    server.files["app.json"] = json_bytes(new)
    assert "Updated" in await refresh(page)
    assert await check_chart(page) == [new["built"], 65, original[2], "Saturday chart"]
    assert not await page.evaluate("sfcT.plan.look().unchecked")
    await page.evaluate("sfcT.num.tap(32.6, -118.6)")
    await visible_text(page.locator("#rdNums"), "65.0°F")
    await page.locator("#rdMore").click()
    await visible_text(page.locator("#rdWater"), "65.0°F")

    # A temperature-only chart with the original scale is still a complete map.
    new.pop("temp15")
    new.update(chl=None, built="2026-12-12T20:10Z")
    server.files["app.json"] = json_bytes(new)
    assert "Updated" in await refresh(page)
    assert await check_chart(page) == [new["built"], 65, original[2], "Saturday chart"]


async def retry(page, server):
    original = await check_chart(page)
    body = server.files["app.json"]
    for status, data in ((503, body), (200, json_bytes(dict(next_chart(server), depth="q8:!")))):
        server.chart_status = status
        server.files["app.json"] = data
        await page.reload(wait_until="domcontentloaded")
        await visible_text(page.locator("#toast"), "Couldn’t load")
        assert await page.evaluate("sfcT.D === null")
        server.chart_status = 200
        server.files["app.json"] = body
        await refresh(page)
        assert await check_chart(page) == original


async def overlapping_loads(page, server):
    # A retry may finish while the first chart is still in transit.
    started, release = asyncio.Event(), asyncio.Event()

    async def delayed(route):
        started.set()
        await release.wait()
        await route.fulfill(json=dict(next_chart(server), depth="q8:!"))

    await page.route("**/data/app.json", delayed, times=1)
    await page.reload(wait_until="domcontentloaded")
    await asyncio.wait_for(started.wait(), 5)
    await refresh(page)
    original = await check_chart(page)
    async with page.expect_console_message(lambda msg: msg.type == "error" and
                                           "Failed to load resource" not in msg.text):
        release.set()
    assert await check_chart(page) == original


async def cached(page, server):
    # HTTP loopback is a secure context. Install the app's worker explicitly here.
    await page.evaluate("async () => { await navigator.serviceWorker.register('/sw.js'); }")
    await asyncio.wait_for(page.evaluate("""async () => {
        const sw = navigator.serviceWorker;
        await sw.ready;
        if (!sw.controller) await new Promise(resolve => sw.addEventListener(
            'controllerchange', resolve, {once: true}));
    }"""), 30)
    original = await check_chart(page)
    await page.clock.set_fixed_time(server.start + 72 * HOUR)
    server.chart_status = 503
    async with page.expect_response(server.origin + "/data/app.json") as response:
        assert "saved" in await refresh(page)
    saved = await response.value
    assert saved.from_service_worker and saved.headers.get("x-sfc-saved") == "1"
    assert await check_chart(page) == original
    await page.context.set_offline(True)
    await page.reload(wait_until="domcontentloaded", timeout=15000)
    await expect(page.locator('body[data-ready="1"]')).to_be_attached(timeout=15000)
    assert await check_chart(page) == original
    assert await page.evaluate("sfcT.plan.look().unchecked")


EXTRA = (
    ("folded-color", folded_color),
    ("buoy-rows", buoy_rows),
    ("renew", renew),
    ("retry", retry),
    ("overlapping-loads", overlapping_loads),
    ("cached", cached),
)


CASES = (
    ("observations", observations),
    ("offline-wind", offline_wind),
    ("seas", seas),
    ("warnings", warnings),
    ("tide", tide),
    ("currents", currents),
    ("sharp", chart),
    ("sharp-fresh", chart),
    ("blend", chart),
    ("color", chart),
)


async def run_case(chromium, name, test, start, files, *, zone="America/Los_Angeles",
                   small=False, worker=False, inspect=False):
    with serve(name, start, files) as server:
        args = ["--disable-background-networking", "--disable-component-update",
                "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
        # The only routable proxy is the loopback server, which rejects proxy
        # targets. Interception below is a second, request-level boundary.
        browser = await chromium.launch(
            args=args, proxy={"server": server.origin, "bypass": "127.0.0.1"},
            timeout=15000,
        )
        try:
            ctx = await browser.new_context(viewport={"width": 320, "height": 568} if small else
                                            {"width": 390, "height": 844},
                                            is_mobile=True, has_touch=True,
                                            timezone_id=zone,
                                            service_workers="allow" if worker else "block")
            errors = []
            outside = []

            async def route(request):
                if request.request.url.startswith(server.origin + "/"):
                    await request.continue_()
                else:
                    await request.abort()

            await ctx.route("**/*", route)
            await ctx.route_web_socket("**/*", lambda socket: socket.close())
            await ctx.add_init_script(f"({REMAP})({json.dumps(server.origin)});{SEED}")
            if inspect:
                await ctx.add_init_script("localStorage.setItem('sfc.test', '1')")
            page = await ctx.new_page()
            page.set_default_timeout(EXPECT_MS)
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("response", lambda response: outside.append(response.url)
                    if not response.url.startswith(server.origin + "/") else None)
            await page.clock.set_fixed_time(start)
            # Start directly on Plan for the active-warning replay. The
            # other scenarios start on Home and navigate between observations.
            start_page = "/index.html#plan" if name == "warnings" else "/index.html"
            await page.goto(server.origin + start_page, wait_until="domcontentloaded",
                            timeout=15000)
            await expect(page.locator('body[data-ready="1"]')).to_be_attached(timeout=12000)
            await expect(page.locator("#port option:checked")).to_have_text("Point Loma")
            await test(page, server)
            assert not outside, f"Unexpected non-loopback responses: {outside}"
            assert not errors, f"Browser errors: {errors}"
        except Exception as error:
            detail = f"\nBrowser errors: {errors}" if errors else ""
            raise AssertionError(f"{name} at +{server.hour}h: {error}{detail}") from error
        finally:
            await browser.close()


async def main():
    start, files = pinned_data()
    mimetypes.add_type("application/javascript", ".js")
    failed = []
    async with async_playwright() as playwright:
        for name, test in CASES + EXTRA:
            try:
                await run_case(playwright.chromium, name, test, start, files,
                               small=test in (folded_color, buoy_rows), worker=test is cached,
                               inspect=test in (renew, retry, overlapping_loads, cached))
            except AssertionError as error:
                failed.append(name)
                print(f"FAIL {error}", flush=True)
            else:
                detail = " at baseline, +1h, +6h, +24h, +72h" if (name, test) in CASES else ""
                print(f"PASS {name}{detail}", flush=True)
    print(f"{len(CASES + EXTRA) - len(failed)}/{len(CASES + EXTRA)} scenarios passed", flush=True)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
