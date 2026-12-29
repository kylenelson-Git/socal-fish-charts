"""Overlapping area restrictions on the Spots list and the folded and expanded map card."""
import base64
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

FIX = datetime(2026, 12, 11, 20, 15, tzinfo=timezone.utc)
LAT, LON = 33.568, -118.391
KNOWN = "Dana Point SMCA"  # App lookup key only. All polygons and rule text are synthetic.
SHELL = """index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js drift.js app.js app.css home.css logpage.css
friends.css fish.css woodcut.css vendor/leaflet.css""".split()
MIME = {"js": "application/javascript", "html": "text/html", "css": "text/css"}


def fixtures(reverse, separate, no_take):
    def area(name, rule, kind, offset, shut=False):
        ring = [[LAT+y, LON+offset+x] for y, x in
                ((-.01, -.01), (-.01, .01), (.01, .01), (.01, -.01), (-.01, -.01))]
        return dict(name=name, type=kind, rule=rule, noTake=shut, rings=[ring])

    def packed(tag, value):
        return tag + ":" + base64.b64encode(bytes([value]) * 195).decode()

    rule = "No fishing." if no_take else "Synthetic limited area."
    areas = [area(KNOWN, rule, "SMCA", -.004, no_take),
             area("Test Refuge", "Entry prohibited.", "Special Closure", .040 if separate else .004)]
    now, day = FIX.isoformat(), "2026-12-09"
    chart = dict(v=1, built=now, asof=now, days=[day], sdays=[day],
                 grid=dict(lat0=30, lon0=-121, res=.5, nx=15, ny=13),
                 temp=packed("t8", 120), depth=packed("q8", 50), range=[60, 75],
                 stats=dict(fromSharp=day, buoyEnd=now), headline=dict(h1="Test", lede="Test", buoyEnd="Test"),
                 brk=[], iso=[], contFm=[], land=[], rings=[], buoys=[], heads=[])
    spots = dict(ports=[dict(n="Test Harbor", lat=33.431, lon=-118.231, z=[])],
                 spots=[dict(id="double", n="double", s="double", lat=LAT, lon=LON)],
                 boundary=[[32, -117], [32, -120]])
    return {"data/app.json": chart, "data/spots.json": spots,
            "data/mpa.json": {"areas": areas[::-1] if reverse else areas},
            "data/now.json": dict(stations=[], built=now, asof=now),
            "data/storms.json": dict(storms=[], built=now, asof=now)}


def check(root, stage, separate, no_take):
    row = stage == "list"
    text = " ".join(root.inner_text().split())
    lines = root.locator(".spnote:visible" if row else ".mparow:visible").all_inner_texts()
    notes = " ".join(" ".join(lines).split())
    detail = (stage, text, notes)
    assert "double" in text, detail
    assert KNOWN + (": No fishing." if no_take else ": Synthetic limited area.") in notes, detail
    assert notes.count("Test Refuge: Entry prohibited.") == int(not separate), detail
    restricted = no_take or not separate
    status = root.evaluate("e => e.classList.contains('spot-off')") if row else root.locator(".area-off").is_visible()
    assert status == restricted, detail
    go = root.locator("[data-nav]" if row else "#goIt")
    if restricted:
        assert ("Closed" if no_take else "Unconfirmed") in text, detail
        assert go.count() == root.locator("#routeIt").count() == 0, detail
    else:
        assert go.is_visible() and go.is_enabled(), detail
        if stage == "expanded":
            route = root.locator("#routeIt")
            assert route.is_visible() and route.is_enabled(), detail


def case(browser, base, shell, reverse=False, separate=False, no_take=False):
    data = fixtures(reverse, separate, no_take)
    errors = []
    seed = dict(test=1, tipsSeen=1, portSet=1, ver="9.9.9", lastBackup=int(FIX.timestamp()*1000),
                state=dict(port=0, spots=True, screen="day", nightRed=False))

    def respond(route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(base):
            return route.abort()
        key = urlsplit(req.url).path[1:]
        if key in data:
            return route.fulfill(json=data[key])
        if key in shell:
            return route.fulfill(body=shell[key], content_type=MIME[key.rsplit(".", 1)[1]]+"; charset=utf-8")
        return route.fulfill(status=404, body="")

    with browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                             is_mobile=True, has_touch=True, viewport=dict(width=390, height=844),
                             timezone_id="America/Los_Angeles", reduced_motion="reduce") as ctx:
        ctx.route("**/*", respond)
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        ctx.add_init_script("""Object.defineProperty(navigator, 'geolocation', {value:{
            watchPosition:()=>1, clearWatch:()=>{}, getCurrentPosition:()=>{}}});
            if (location.origin === %s && self === top) for (const [k,v] of Object.entries(%s))
              localStorage.setItem('sfc.'+k,JSON.stringify(v));""" % (json.dumps(base[:-1]), json.dumps(seed)))
        pg = ctx.new_page()
        pg.set_default_timeout(10000)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.clock.set_fixed_time(FIX)
        pg.goto(base+"index.html", wait_until="domcontentloaded")
        # Each witness is inside just one polygon, independent of overlap precedence.
        pg.wait_for_function("""([y,x,c,built]) => document.body.dataset.ready==='1' &&
            window.sfcT?.D?.built===built && sfcT.mpaAtT(y,x)?.name && sfcT.mpaAtT(y,c)?.name==='Test Refuge'""",
            arg=[LAT, LON-.010, LON+(.046 if separate else .010), FIX.isoformat()], timeout=20000)
        hit = pg.evaluate("p=>sfcT.num.mpaAt(...p)", [LAT, LON-.010])
        assert hit == {"name": KNOWN, "noTake": no_take}, hit
        pg.locator("#tiles [data-go=plan]").evaluate("e=>e.click()")
        pg.locator("#hpage [data-pt=spots]").tap()
        button = pg.locator("#spotList button[data-spot=double]")
        expect(button).to_be_visible()
        check(button.locator("xpath=ancestor::li[1]"), "list", separate, no_take)
        button.tap()
        card = pg.locator("#readout")
        expect(card.locator("#rdName .sh")).to_have_text("double")
        more = card.locator("#rdMore")
        expect(more).to_have_attribute("aria-expanded", "false")
        check(card, "folded", separate, no_take)
        more.tap()
        expect(more).to_have_attribute("aria-expanded", "true")
        check(card, "expanded", separate, no_take)
        assert not errors, errors
        print(f"PASS separate={separate} closure_first={reverse} noTake={no_take}")


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
    match = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})/", base)
    if not match or int(match[1]) > 65535:
        raise SystemExit("Expected http://127.0.0.1:PORT/")
    base = base.replace(":80/", "/")  # Chromium omits the default port.
    web = Path(__file__).absolute().parents[1] / "web"
    assets = {name: (web / name).read_bytes() for name in SHELL}
    with sync_playwright() as pw:
        with pw.chromium.launch(args=["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"]) as browser:
            case(browser, base, assets, separate=True)
            for no_take in (False, True):
                for reverse in (False, True):
                    case(browser, base, assets, reverse=reverse, no_take=no_take)
