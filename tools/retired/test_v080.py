"""v0.8.0, the app's side of NOAA outage handling:
- data/app.json with "heads" lines: a Heads up box in Today lists them, and the Temps bar shows the first one in full
  (tapping it opens Today)
- a chart whose "asof" is over 24 hours ago: the header says how old it is (when no weather warning has the spot), and the
  Heads up box leads with it
- fresh data with no heads: no box, the usual header and the usual Temps line

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v080.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, json, sys
from playwright.async_api import async_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "temps", "ov": "temp", "tone": "color", "cross": False, "cur": "off", "legMini": True, "port": 0}
HEADS = ["The sharp satellite temperature map (NOAA ACSPO) didn’t download this time. The chart is using the last good copy, from Fri Dec 4, 6 PM.",
         "NOAA’s servers haven’t listed the water color map (Sentinel-3) for 40 hours. It may have been retired or renamed, and the chart will need an update to follow it."]

async def open_app(b, patch):
    ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
    await ctx.add_init_script(f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now()));")
    pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
    pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)))
    async def app_json(route):
        r = await route.fetch(); d = await r.json(); patch(d)
        await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})
    await pg.route("**/data/app.json*", app_json)
    await pg.route("**/alerts/active**", lambda route: route.fulfill(status=200, content_type="application/geo+json", body='{"features": []}'))   # no weather warning in the header
    await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000)
    await pg.wait_for_timeout(3000)
    return pg, errs

async def run():
    out, fails = {}, []
    def check(name, ok, detail=""):
        out[name] = "PASS" if ok else f"FAIL {detail}"
        if not ok: fails.append(name)
    now = dt.datetime.now(dt.timezone.utc); iso = lambda h: (now - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%MZ")
    SNAP = "({ stamp: document.querySelector('#stamp').textContent, adv: document.querySelector('#stamp').classList.contains('adv'), note: document.querySelector('#tbNote').textContent, warn: document.querySelector('#tbNote').classList.contains('warn'), box: document.querySelector('#headsBox').hidden ? null : document.querySelector('#headsBox').innerText })"
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])

        # heads-up lines and a chart 30 hours old
        def stale(d): d["built"] = iso(0); d["asof"] = iso(30); d["heads"] = HEADS
        pg, errs = await open_app(b, stale)
        s = await pg.evaluate(SNAP); out["stale"] = {k: (v[:90] if isinstance(v, str) else v) for k, v in s.items()}
        check("header_says_chart_age", "Chart is 30 hours old" in s["stamp"] and s["adv"], s["stamp"])
        check("temps_bar_leads_with_it", s["warn"] and s["note"].startswith("⚠️ This chart is 30 hours old") and "2 more in Today" in s["note"], s["note"])
        check("heads_box_lists_all", s["box"] and "Heads up" in s["box"] and "This chart is 30 hours old." in s["box"] and "last good copy, from Fri Dec 4, 6 PM" in s["box"] and "retired or renamed" in s["box"], s["box"])
        fit = await pg.evaluate("(() => { const a = document.querySelector('#dayBar').getBoundingClientRect(), s = document.querySelector('#sheet').getBoundingClientRect(), t = document.querySelector('#tools').getBoundingClientRect(); return a.bottom <= s.top && a.right <= t.left; })()")
        check("temps_bar_still_fits", fit)
        await pg.click("#tbNote"); await pg.wait_for_timeout(700)
        opened = await pg.evaluate("({ tab: document.querySelector('.tabs .on').dataset.tab, sheet: document.querySelector('#sheet').dataset.state, vis: !document.querySelector('#headsBox').hidden })")
        check("tap_opens_today", opened["tab"] == "today" and opened["sheet"] != "closed" and opened["vis"], opened)
        check("no_errors_stale", not errs, errs[:3]); await pg.context.close()

        # heads without an old chart: no age line, header as usual
        def heads_only(d): d["built"] = iso(0); d["asof"] = iso(5); d["heads"] = HEADS[:1]
        pg, errs = await open_app(b, heads_only)
        s = await pg.evaluate(SNAP)
        check("young_chart_keeps_header", "old" not in s["stamp"] and s["warn"] and s["note"].startswith("⚠️ The sharp satellite") and "more in Today" not in s["note"] and s["box"] and "hours old" not in s["box"], s)
        await pg.context.close()

        # all fresh: nothing extra
        def fresh(d): d["built"] = iso(0); d["asof"] = iso(0); d["heads"] = []
        pg, errs = await open_app(b, fresh)
        s = await pg.evaluate(SNAP); out["fresh"] = {k: (v[:70] if isinstance(v, str) else v) for k, v in s.items()}
        check("fresh_says_nothing", s["box"] is None and not s["warn"] and "old" not in s["stamp"] and s["note"].startswith("Satellites"), s)
        # an app.json from before this version (no asof, no heads) and built two days ago: the age still shows
        await pg.context.close()
        def legacy(d): d.pop("asof", None); d.pop("heads", None); d["built"] = iso(50)
        pg, errs = await open_app(b, legacy)
        s = await pg.evaluate(SNAP)
        check("old_file_without_new_fields", "Chart is 2 days old" in s["stamp"] and s["box"] and "This chart is 2 days old." in s["box"], s)
        check("no_errors", not errs, errs[:3])
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(run())
