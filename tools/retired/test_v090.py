"""v0.9.0: upwelling outlook
- wind.py: the offshore Ekman transport from the NWS forecast at the San Clemente Basin buoy, 3-day mean, mild/strong levels
  (the thresholds of tools/upwelling_test.py, raised for the forecast's 10 m wind); no level for light, onshore or S winds
- the app: Today shows an "Upwelling ahead" box only while a mild or strong outlook is mostly ahead; the Temps bar adds one line
  for a strong one

    python3 -m http.server 8796 -d web &   then   python3 tools/test_v090.py http://127.0.0.1:8796/
"""
import asyncio, datetime as dt, json, math, sys, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline")); sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import wind
from fresh import fresh_data
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:500]}"
    if not ok: fails.append(name)

# ---------- the index ----------
check("ekman_nw_15kn", abs(wind.ekman(15, 325) - 1.17) < 0.02, wind.ekman(15, 325))
check("ekman_se_is_negative", wind.ekman(15, 145) < -1.1, wind.ekman(15, 145))
check("ekman_onshore_is_zero", abs(wind.ekman(15, 235)) < 0.01, wind.ekman(15, 235))
t0 = dt.datetime(2026, 3, 15, 12, tzinfo=dt.timezone.utc)
def recs(kn, frm, hours=96):
    ts = [(t0 + dt.timedelta(hours=h)).timestamp() for h in range(0, hours + 1, 3)]
    r = {"s": (ts, [float(kn)] * len(ts)), "d": (ts, [float(frm)] * len(ts))}
    return [r] * (wind.NX * wind.NY)
for nm, kn, frm, level in (("strong_16kn_nw", 16, 320, "strong"), ("mild_12kn_nw", 12, 320, "mild"), ("light_8kn_nw", 8, 320, None),
                           ("north_10kn_none", 10, 0, None), ("southeast_20kn_none", 20, 145, None)):
    u = wind.upwelling(recs(kn, frm), t0)
    check(f"level_{nm}", u is not None and u["level"] == level and u["kn"] == kn and abs((u["from"] - frm + 180) % 360 - 180) <= 1, u)
u = wind.upwelling(recs(16, 320), t0)
check("days_named_in_pacific_time", u and [d[0] for d in u["days"]] == ["2026-03-15", "2026-03-16", "2026-03-17"] and u["t1"].startswith("2026-03-18T12:00"), u and u["days"])
check("short_forecast_gives_nothing", wind.upwelling(recs(16, 320, hours=45), t0) is None)
check("thresholds_for_10m_wind", abs(wind.UP_STRONG - 1.19) < 0.01 and abs(wind.UP_MILD - 0.714) < 0.01, (wind.UP_STRONG, wind.UP_MILD))

# ---------- the app ----------
from playwright.async_api import async_playwright
STATE = {"tone": "color", "hard": True, "legMini": False, "fold": {}, "toolsOpen": True, "btype": False, "rfit": False, "mode": "temps", "ov": "temp", "cross": False, "cur": "off", "legMini": True, "port": 0}
async def look(up):
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles")
        await fresh_data(ctx)
        async def wind_json(route):
            r = await route.fetch(); d = await r.json()
            now = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0)
            d["built"] = now.isoformat(); d["t"] = [(now + dt.timedelta(hours=3 * i)).isoformat() for i in range(len(d["t"]))]
            if up is None: d.pop("up", None)
            else: d["up"] = up
            await route.fulfill(response=r, body=json.dumps(d), headers={**r.headers, "content-type": "application/json"})
        await ctx.route("**/data/wind.json*", wind_json)
        await ctx.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('seeded', '1'); localStorage.setItem('sfc.state', {json.dumps(json.dumps(STATE))}); localStorage.setItem('sfc.toneV', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.bkNudge', String(Date.now())); }}")
        pg = await ctx.new_page(); pg.set_default_timeout(30000); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=45000); await pg.wait_for_timeout(2500)
        bar = await pg.evaluate("document.querySelector('#tbNote').textContent"); barUp = await pg.evaluate("document.querySelector('#tbNote').classList.contains('upw')")
        if barUp:   # tapping it opens Today
            await pg.click("#tbNote"); await pg.wait_for_timeout(1200)
            tapped = await pg.evaluate("document.querySelector('.tabs [data-tab=today]').classList.contains('on') && !document.querySelector('#upBox').hidden")
        else: tapped = None
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(1500)
        r = await pg.evaluate("""() => ({ shown: !document.querySelector('#upBox').hidden, note: document.querySelector('#upNote').textContent,
          fine: document.querySelector('#upFine').textContent, h2: document.querySelector('#upBox h2').textContent,
          vis: (() => { const e = document.querySelector('#upNote'), r = e.getBoundingClientRect(); return r.height > 0 && r.width > 200; })() })""")
        await b.close(); r.update(bar=bar, barUp=barUp, tapped=tapped, errs=errs); return r
def up_for(level, ui, hours_left=60):
    now = dt.datetime.now(dt.timezone.utc).replace(minute=0, second=0, microsecond=0); la = dt.timezone(dt.timedelta(hours=-8))
    days = sorted({(now + dt.timedelta(hours=h)).astimezone(la).date().isoformat() for h in range(0, 73, 3)})
    return {"at": "the San Clemente Basin buoy", "ui": ui, "kn": 16 if level == "strong" else 12, "from": 318, "days": [[d, ui] for d in days], "level": level,
            "t0": (now - dt.timedelta(hours=72 - hours_left)).isoformat(timespec="minutes"), "t1": (now + dt.timedelta(hours=hours_left)).isoformat(timespec="minutes"),
            "strong": 1.19, "mild": 0.71}
async def run():
    s = await look(up_for("strong", 1.4)); m = await look(up_for("mild", 0.85)); n = await look(up_for(None, 0.2)); old = await look(up_for("strong", 1.4, hours_left=10)); none = await look(None)
    check("strong_box", s["shown"] and s["vis"] and "Upwelling ahead" in s["h2"] and s["note"].startswith("NW winds around 16 kn offshore") and "colder water comes up near the beach" in s["note"] and "cooled about 1.5°F" in s["note"], s)
    check("strong_fine_print", "NWS wind forecast at the San Clemente Basin buoy" in s["fine"] and "Upwelling index 1.40" in s["fine"], s["fine"])
    check("strong_leads_temps_bar", s["bar"].startswith("🌬️ Upwelling ") and "coast may cool ~1.5°F. Satellites" in s["bar"] and "buoys" in s["bar"] and s["barUp"], s["bar"])
    check("tapping_it_opens_today", s["tapped"] is True, s["tapped"])
    check("mild_box_no_bar_line", m["shown"] and m["note"].startswith("Steady NW winds around 12 kn") and "about 0.5°F" in m["note"] and "Upwelling" not in m["bar"] and not m["barUp"], (m["note"], m["bar"]))
    check("quiet_hidden", not n["shown"] and "Upwelling" not in n["bar"], n)
    check("mostly_past_hidden", not old["shown"] and "Upwelling" not in old["bar"], old)
    check("no_outlook_in_file_hidden", not none["shown"], none)
    check("no_page_errors", not any(x["errs"] for x in (s, m, n, old, none)), [x["errs"] for x in (s, m, n, old, none)])
asyncio.run(run())
print(json.dumps(out, indent=1, ensure_ascii=False))
print("\nALL PASSED" if not fails else f"\nFAILED: {fails}")
sys.exit(1 if fails else 0)
