"""Offline recording, display, persistence and GPX checks for track gaps.

Stage in tools/ and use python -B test_track_gaps.py http://127.0.0.1:8796/
The URL identifies the intercepted app root. Shell bytes come from sibling web/.
No server requests, file downloads, or GPS hardware. Each case owns a new context.
"""
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple, Optional, Tuple
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from playwright.async_api import async_playwright, expect

WEB = Path(__file__).resolve().parents[1] / "web"
NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
SHELL = set(("index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js "
             "vendor/leaflet.js depth.js relief.js depthwork.js drift.js app.js vendor/leaflet.css "
             "app.css home.css logpage.css friends.css fish.css woodcut.css").split())
TYPES = dict(html="text/html", js="text/javascript", css="text/css")
# Synthetic square of water. No public or saved spots.
DATA = {
    "data/app.json": dict(built=NOW.isoformat(), days=["2026-12-28"], sdays=[],
        grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3), temp="t8:"+"Wlpa"*3,
        depth="q8:"+"GBgY"*3, land=[], rings=[], brk=[], contFm=[], range=[60, 68],
        buoys=[], stats=dict(fromSharp="2026-12-28"), headline=dict(h1="Trial", lede="", buoyEnd="Dec 28")),
    "data/spots.json": dict(ports=[dict(n="Trial Pier", lat=33.2, lon=-117.8, out=0, z=[])], spots=[]),
    "data/storms.json": dict(v=1, built=NOW.isoformat(), storms=[]),
    "data/pipes.json": dict(pipes=[]),
    "data/mpa.json": dict(areas=[dict(name="Trial reserve", type="Reserve", noTake=True,
        rule="No fishing", rings=[[[33.8,-118.8],[33.8,-118.7],[33.9,-118.8]]])]),
}


class Timing(NamedTuple):
    label: str
    gap: int       # Seconds between GPS timestamps.
    lag: int       # Seconds by which the first two fixes predate delivery.
    split: bool


class Speed(NamedTuple):
    label: str
    knots: Tuple[Optional[int], ...]
    accuracy: int
    middle: int    # Metres between the two middle fixes.
    split: bool


# At 4 kn even the shorter interval permits the 180 m crossing. Only time changes.
POINTS = [[round(33 + metres / 111195, 6), -118] for metres in (0, 50, 230, 280)]
CASES = (
    Timing("120s", 120, 0, False),
    Timing("121s", 121, 0, True),
    Timing("121s-delayed-fixes", 121, 5, True),
    # Speed cases use 30-second intervals and two 28 m outer legs.
    Speed("missing-speed", (None,) * 4, 4, 180, False),  # about 11.7 kn is plausible
    Speed("slow-jump", (4,) * 4, 4, 180, True),  # 4 kn covers about 62 m, even 172 m is too far
    Speed("faster-feasible", (12,) * 4, 4, 180, False),  # about 185 m at 12 kn
    Speed("slow-feasible", (4,) * 4, 4, 60, False),
    Speed("wide-accuracy", (4,) * 4, 60, 180, False),  # the two radii leave just 60 m
    Speed("missing-wide", (None,) * 4, 20, 180, False),  # identical to stopped-jump except speed
    Speed("stopped-jump", (0,) * 4, 20, 180, True),
    Speed("stopped-drift", (0,) * 4, 20, 30, False),  # overlapping accuracy circles
    Speed("accelerating", (4, 0, 12, 4), 4, 180, False),
)


def positions(middle):
    offsets = (-middle/2 - 28, -middle/2, middle/2, middle/2 + 28)
    return [[round(33 + metres / 111195, 6), -118] for metres in offsets]


INIT = """(() => {
  const watches = new Map(), blobs = new Map(); let id = 0;
  Object.defineProperty(navigator, 'geolocation', {value:{
    watchPosition(ok) { watches.set(++id,ok); return id; },
    clearWatch(key) { watches.delete(key); },
    getCurrentPosition(ok,fail) { queueMicrotask(()=>fail?.({code:2})); }
  }});
  window.fixAt = ([[latitude,longitude],kn,accuracy,heading,ageMs]) => {
    if (id !== 1 || !watches.has(1)) throw Error('Expected only the recording watch');
    const timestamp = Date.now() - ageMs;
    const speed = kn === null ? null : kn / 1.94384;
    watches.get(1)({timestamp,coords:{latitude,longitude,accuracy,speed,heading}});
    return timestamp;
  };
  Object.defineProperty(navigator,'canShare',{value:()=>false});
  Object.defineProperty(navigator,'share',{value:async()=>{throw Error('No sharing')}});
  window.gpx = [];
  const make = URL.createObjectURL.bind(URL);
  URL.createObjectURL = blob => {
    const url = make(blob);
    if (blob.type === 'application/gpx+xml') blobs.set(url,blob);
    return url;
  };
  document.addEventListener('click', e => {
    const a = e.target.closest('a[download]');
    if (!a) return;
    e.preventDefault(); e.stopImmediatePropagation();
    const file = blobs.get(a.href);
    if (!file || !a.download.endsWith('.gpx')) throw Error('Unexpected file request');
    file.text().then(text=>window.gpx.push(text));
  },true);
})();"""

# Probe both short legs and the gap on the painted SVG, including the white casing.
# Leaflet may use one SVG path with multiple subpaths. A vertical line has zero box width.
PAINT = """([points, checkEndpoints]) => {
  const m = sfcT.map, box = m.getContainer().getBoundingClientRect();
  if (checkEndpoints) {
    for (const point of points) {
      const q = m.latLngToContainerPoint(point), x = box.left + q.x, y = box.top + q.y;
      if (q.x < 0 || q.y < 0 || !m.getSize().contains(q) ||
          x < 0 || y < 0 || x >= innerWidth || y >= innerHeight)
        throw Error('Synthetic point outside visible map');
    }
  }
  const mid = points.slice(1).map(([lat,lon],i) => {
    const q = m.latLngToContainerPoint([(lat+points[i][0])/2,lon]);
    if (!m.getSize().contains(q) || q.x<0 || q.y<0) throw Error('Track outside map');
    return new DOMPoint(box.left+q.x,box.top+q.y);
  });
  const paths = [...document.querySelectorAll('#map .leaflet-trk-pane svg path')].filter(p =>
    p.checkVisibility({opacityProperty:true,visibilityProperty:true}) &&
    +getComputedStyle(p).strokeOpacity>0 && parseFloat(getComputedStyle(p).strokeWidth)>0);
  return ['rgb(255, 122, 26)','rgb(255, 255, 255)'].map(color =>
    mid.map(q => paths.some(p => getComputedStyle(p).stroke===color &&
      p.isPointInStroke(q.matrixTransform(p.getScreenCTM().inverse())))));
}"""


async def deliver(page, pill, scenario, points):
    # Pause between deliveries so host scheduling cannot alter the boundary.
    target = await page.evaluate("Date.now()+3000")
    await page.clock.pause_at(datetime.fromtimestamp(target/1000, timezone.utc))
    stamps = []
    if isinstance(scenario, Timing):
        gap, lag = scenario.gap, scenario.lag
        for i, delay in enumerate((0, 30, gap - lag, 30)):
            if delay:
                await page.clock.fast_forward(delay * 1000)
            if i == 2:
                assert "no GPS" in await pill.inner_text(), "Missing interruption control"
            age_ms = lag * 1000 if i < 2 else 0
            fix = [points[i], 4, 4, 0, age_ms]
            stamps.append(await page.evaluate("fix => window.fixAt(fix)", fix))
        assert stamps[2] - stamps[1] == gap * 1000, stamps
    else:
        for i, point in enumerate(points):
            if i:
                await page.clock.fast_forward(30000)
                status = await pill.inner_text()
                assert "no GPS" not in status and "rough GPS" not in status, status
            fix = [point, scenario.knots[i], scenario.accuracy, None, 0]
            stamps.append(await page.evaluate("fix => window.fixAt(fix)", fix))
        assert [t - stamps[0] for t in stamps] == [0, 30000, 60000, 90000], stamps
    await page.clock.resume()


async def case(ctx, base, scenario):
    label, split = scenario.label, scenario.split
    timing = isinstance(scenario, Timing)
    points = POINTS if timing else positions(scenario.middle)
    view = ("void sfcT.map.setView([33.001259,-118],17,{animate:false})" if timing
            else "void sfcT.map.setView([33,-118],17,{animate:false})")

    async def serve(route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(base):
            return await route.abort()
        key = req.url[len(base):].split("?", 1)[0]
        if key in DATA:
            return await route.fulfill(json=DATA[key])
        if key not in SHELL:
            return await route.fulfill(status=404, body="")
        await route.fulfill(body=(WEB/key).read_bytes(),
                            content_type=TYPES[key.split(".")[-1]]+"; charset=utf-8")

    ctx.set_default_timeout(8000)
    await ctx.route("**/*", serve)
    await ctx.route_web_socket("**/*", lambda ws: ws.close())
    await ctx.add_init_script(INIT)
    await ctx.clock.install(time=NOW)
    p = await ctx.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("download", lambda _: errors.append("Unexpected download"))
    await p.goto(base+"index.html#map", wait_until="domcontentloaded")
    await p.wait_for_function("""() => document.body.dataset.sec==='map' &&
        document.body.dataset.ready==='1' && window.sfcT?.D && sfcT.trk.ready()""")
    await p.evaluate(view)
    await p.tap("#btnLayers")
    await p.tap("#btnTrack")
    pill = p.locator("#recPill")
    await expect(pill).to_be_visible()
    await deliver(p, pill, scenario, points)
    if not timing:
        await p.evaluate(view)
    await p.wait_for_timeout(200)
    live_nm = await pill.inner_text()
    live = await p.evaluate(PAINT, [points, not timing])
    await pill.tap()
    await p.tap("#recPill.confirm")
    await expect(pill).to_be_hidden()
    await p.wait_for_function("async () => (await sfcT.trk.db.all()).tracks.length===1")
    await p.reload(wait_until="domcontentloaded")
    await p.wait_for_function("""() => document.body.dataset.sec==='map' &&
        document.body.dataset.ready==='1' && window.sfcT?.D && sfcT.trk.ready()""")
    await p.evaluate(view)
    await p.wait_for_timeout(200)
    saved = await p.evaluate(PAINT, [points, not timing])
    track, = await p.evaluate("async () => (await sfcT.trk.db.all()).tracks")
    assert [pt[:2] for pt in track["pts"]] == points, track
    pts = track["pts"]
    if timing:
        # Stored times follow receipt, while the gap decision follows fix timestamps.
        assert pts[2][2] - pts[1][2] == scenario.gap - scenario.lag, pts
        miles = (100 if split else 280) / 1852
    else:
        assert [pt[2] - pts[0][2] for pt in pts] == [0, 30, 60, 90], pts
        assert [pt[3] for pt in pts] == list(scenario.knots), (
            f"Reported speed changed, expected {scenario.knots!r}: {pts}")
        miles = (56 if split else 56 + scenario.middle) / 1852
    print(label, live_nm, "live", live, "reopened", saved, "nm", track["dist"],
          "points", pts, flush=True)

    await p.tap("#brandHome")
    await p.tap("#tiles [data-go=log]")
    await p.tap("#hlogTabs [data-lt=spots]")
    await p.tap("#hlogSpots [data-sa=more]")
    saved_nm = await p.locator("#trackList li .t small").inner_text()
    await p.tap("#trackList [data-tgpx]")
    await p.wait_for_function("() => gpx.length===1")
    await p.tap("#gpxBtn")
    await p.tap("#plotGpx")
    await p.wait_for_function("() => gpx.length===2")
    exports = []
    for text in await p.evaluate("window.gpx"):
        trk, = ET.fromstring(text).findall("{*}trk")
        exports.append([[[float(pt.get("lat")), float(pt.get("lon"))] for pt in seg.findall("{*}trkpt")]
                        for seg in trk.findall("{*}trkseg")])
    print(label, "individual and combined GPX", exports, flush=True)
    strokes = [[True, not split, True]] * 2
    segments = [points[:2], points[2:]] if split else [points]
    checks = {"live strokes": live == strokes, "reopened strokes": saved == strokes,
              "live miles": f"{miles:.2f} nm" in live_nm, "saved miles": abs(track["dist"]-miles)<.0006,
              "saved label": f"{miles:.2f} nm" in saved_nm,
              "individual GPX": exports[0] == segments, "combined GPX": exports[1] == segments}
    assert not errors, errors
    assert all(checks.values()), [k for k, ok in checks.items() if not ok]


async def main(base):
    u = urlsplit(base)
    if (u.scheme not in ("http", "https") or u.hostname not in ("localhost", "127.0.0.1", "::1")
            or u.username is not None or u.query or u.fragment):
        raise ValueError("Expected loopback web directory URL")
    seed = dict(test=1, portSet=1, tipsSeen=1, ver="9.9.9",
                state=dict(port=0, mode="temps", ov="temp", tracks=True, speed=20))
    origin = dict(origin=f"{u.scheme}://{u.netloc}",
                  localStorage=[dict(name="sfc."+k, value=json.dumps(v)) for k,v in seed.items()])
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(timeout=15000, args=["--disable-background-networking",
            "--disable-component-update", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            failed = []
            for scenario in CASES:
                label = scenario.label
                print("CASE", scenario, flush=True)
                ctx = await browser.new_context(storage_state=dict(cookies=[], origins=[origin]),
                    offline=True, service_workers="block", accept_downloads=False, has_touch=True,
                    is_mobile=True, viewport=dict(width=390,height=844), device_scale_factor=2,
                    timezone_id="America/Los_Angeles", reduced_motion="reduce")
                try:
                    await asyncio.wait_for(case(ctx, base.rstrip("/")+"/", scenario), 60)
                    print("PASS", label, flush=True)
                except Exception as exc:
                    failed.append(label)
                    print("FAIL", label, type(exc).__name__, str(exc)[:800], flush=True)
                finally:
                    await ctx.close()
            if failed:
                raise SystemExit(f"Failed track gap cases: {failed}")
        finally:
            await browser.close()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Use python -B test_track_gaps.py http://127.0.0.1:8796/")
    asyncio.run(main(sys.argv[1]))
