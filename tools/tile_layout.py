"""Check Home against the gate's local copy, using a simulated phone and provider replies.

Run tile_layout.py [local URL] in the normal test harness. Set TILE_SHOT to a
PNG path for a 390 x 844 Day capture at 2x. Add --before for capture only on
the old build. No screenshots are written by default.
"""
import asyncio
import datetime as dt
import json
import os
import re
import sys
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

BASE = next((a for a in sys.argv[1:] if a.startswith("http")), "http://127.0.0.1:8796/").rstrip("/") + "/"
SHOT = os.environ.get("TILE_SHOT")
BEFORE = "--before" in sys.argv
NOW = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)
MS = int(NOW.timestamp() * 1000)
SIZES = [(390, 844), (320, 568), (430, 932)]
GALE = {"properties": {"id": "example", "event": "Gale Warning", "status": "Actual",
                       "onset": "2026-12-11T19:00Z", "ends": "2026-12-12T20:15Z",
                       "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": ["PZZ740"]}}}
TIDES = {"predictions": [{"t": f"2026-12-{day} {clock}", "v": value, "type": kind}
                         for day in range(11, 15) for clock, value, kind in
                         [("08:31", "2.0", "L"), ("14:05", "3.1", "H"), ("20:40", "0.4", "L")]]}
OBS = {"stations": [{"id": "test", "name": "Test buoy", "lat": 32.74, "lon": -117.28,
                     "waterF": 62.1, "windDir": 225, "windKn": 8, "waveFt": 3.2, "waveS": 9,
                     **{k: "2026-12-11T20:00Z" for k in ("windT", "waveT", "waterT")}}]}
GRID = {"properties": {"updateTime": NOW.isoformat(), **{
    k: {"values": [{"validTime": "2026-12-11T20:00:00Z/PT72H", "value": v}]}
    for k, v in (("windSpeed", 18.52), ("windDirection", 270), ("waveHeight", 0.9))}}}


async def phone(browser, warning):
    ctx = await browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True,
                                    device_scale_factor=2, has_touch=True, service_workers="block",
                                    timezone_id="America/Los_Angeles")
    seed = dict(test=1, portSet=1, state=dict(port=2, screen="day"), ver="9.9.9", tipsSeen=1, lastBackup=MS)
    if warning:
        gid = "A" * 22
        seed["crews"] = [dict(i=gid, k="A" * 43, j="A" * 22, n="Test group", at=MS - 86400000, own=True)]
        seed["crewChat"] = {gid: [dict(id=f"m{i}", ts=MS - (20-i)*60000, by="Lee", x="At the dock")
                                  for i in range(12)]}
    await ctx.add_init_script("for (const [k,v] of Object.entries(" + json.dumps(seed) +
                              ")) localStorage.setItem('sfc.'+k, JSON.stringify(v));"
                              "Object.defineProperty(navigator,'onLine',{get:()=>true});")

    async def route(r):
        u = r.request.url
        if u.startswith(BASE):
            if urlsplit(u).path.endswith("/data/now.json"):
                return await r.fulfill(json=OBS)
            return await r.continue_()
        if u.startswith("https://api.weather.gov/alerts/active"):
            data = dict(type="FeatureCollection", updated=NOW.isoformat(), features=[GALE] if warning else [])
        elif u.startswith("https://api.tidesandcurrents.noaa.gov/") and "product=predictions" in u:
            data = TIDES
        elif u.startswith("https://api.weather.gov/points/"):
            data = {"properties": {"forecastGridData": "https://api.weather.gov/gridpoints/T/1,1"}}
        elif u.startswith("https://api.weather.gov/gridpoints/"):
            data = GRID
        else:
            return await r.abort()
        await r.fulfill(json=data, headers={"Access-Control-Allow-Origin": "*"})

    await ctx.route("**/*", route)
    p = await ctx.new_page()
    p.errors = []
    p.on("pageerror", lambda e: p.errors.append(str(e)[:200]))
    await p.clock.set_fixed_time(NOW)
    await p.goto(BASE + "index.html", wait_until="domcontentloaded")
    await p.wait_for_selector("body[data-ready='1'] #tiles [data-go=plan] .hl")
    await p.wait_for_function("""warning => {
        const q = s => document.querySelector(s);
        return q('#homePic').dataset.dot && q('#line').textContent.includes('62') &&
          !q('#nextDays').hidden && !q('#nextDays').innerText.includes('Loading') &&
          (warning ? q('#warnChip .warning') && !!q('#tiles .hdot') : q('#warnChip').hidden);
    }""", arg=warning)
    await p.evaluate("document.fonts.ready")
    return ctx, p


# Test the actual controls, including each line of copy, even below the fold.
CHECK = r"""([style, warning, large]) => {
  const q = s => document.querySelector(s), all = s => [...document.querySelectorAll(s)];
  const failures = [], check = (ok, note) => { if (!ok) failures.push(note); };
  const rect = el => el.getBoundingClientRect();
  const map = q('#mapTile'), small = all('#tiles [data-go]'), tiles = [map, ...small];
  check(document.documentElement.dataset.sd === style, 'wrong theme');
  check(!q('#home .hnum') && q('#mapTile .htrow').firstElementChild.matches('.htname'), 'ordinal');
  check(tiles.map(t=>t.querySelector('.htname').textContent).join('|') === 'Map|Groups|Plan|Log book|Settings', 'labels');
  check(small.map(t=>t.dataset.go).join('|') === 'groups|plan|log|settings', 'order');
  const dot = q('#tiles .hdot');
  check(warning ? dot && dot.textContent === '9+' && dot.getAttribute('aria-label') === '12 new' : !dot, 'unread count');
  check(q('#warnChip').hidden !== warning && (!warning || q('#warnChip').textContent.includes('Gale Warning')), 'warning');
  check(all('#line .hcell').length === 4 && q('[data-go=plan] .htsub').textContent.includes('2:05 PM'), 'conditions and tide');
  check(parseFloat(getComputedStyle(small[0].querySelector('.htname')).fontSize) >= (large ? 41 : 20), 'font size');
  const boxes = [];
  for (const tile of warning ? [q('#warnChip'), ...tiles] : tiles) {
    const b = rect(tile), name = tile.dataset.go || tile.id;
    check(b.width >= 44 && b.height >= 44 && b.left >= 0 && b.right <= innerWidth + 1, name+' target');
    for (const c of boxes) check(Math.max(b.left-c.right,c.left-b.right,b.top-c.bottom,c.top-b.bottom) >= 7, name+' spacing');
    boxes.push(b);
    if (tile.dataset.go) {
      const icon = tile.querySelector('.htop .ic'), r = rect(icon), title = rect(tile.querySelector('.htname'));
      check(icon.getAttribute('aria-hidden') === 'true' && r.width > 0 && r.height > 0 &&
            Math.abs(r.left-title.left) < 2 && r.top-b.top <= 16 && r.bottom <= title.top + 1, name+' icon');
      if (tile.contains(dot)) check(rect(dot).left > r.right && rect(dot).right <= b.right, 'badge overlap');
    }
    const text = tile === map ? tile.querySelector('.hbelow') : tile;
    const walker = document.createTreeWalker(text, NodeFilter.SHOW_TEXT), range = document.createRange();
    const words = [];
    for (let n; (n = walker.nextNode());) {
      if (!n.data.trim() || !n.parentElement.checkVisibility()) continue;
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) {
        if (!r.width) continue;
        // A font can extend beyond its line height. Only clipping ancestors cut that ink.
        for (let e = n.parentElement; e; e = e.parentElement) {
          const style = getComputedStyle(e), bound = rect(e);
          if (e === tile || style.overflow !== 'visible' || style.clipPath !== 'none')
            check(r.left >= bound.left-1 && r.right <= bound.right+1 && r.top >= bound.top-1 &&
                  r.bottom <= bound.bottom+1, name+' cut '+n.data+' in '+e.className);
          if (e === tile) break;
        }
        for (const [other,c] of words) {
          if (n !== other && Math.min(r.right,c.right) - Math.max(r.left,c.left) > 1 &&
              Math.min(r.bottom-.2*r.height,c.bottom-.2*c.height) - Math.max(r.top+.2*r.height,c.top+.2*c.height) > 1)
            failures.push(name+' overlap '+n.data+' / '+other.data);
        }
        words.push([n,r]);
      }
    }
    for (const e of text.querySelectorAll('.htsub,.hinner,.hdot,.htname'))
      check(e.scrollWidth <= e.clientWidth+1 && (getComputedStyle(e).overflowY === 'visible' ||
            e.scrollHeight <= e.clientHeight+1), name+' clipped '+e.className);
  }
  if (!large && innerWidth === 390 && !warning) check(boxes.at(-1).bottom <= innerHeight, 'below fold');
  // Scroll each target into reach and check a thumb-sized square belongs to it.
  const home = q('#home'), scroll = home.scrollTop;
  for (const tile of tiles) {
    tile.scrollIntoView({block:'center', behavior:'instant'});
    const b = rect(tile), x = b.left + b.width/2, y = b.top + b.height/2;
    for (const dx of [-22, 22]) for (const dy of [-22, 22])
      check(tile.contains(document.elementFromPoint(x+dx, y+dy)), (tile.dataset.go || tile.id)+' blocked');
  }
  home.scrollTop = scroll;
  return {failures, heights: boxes.slice(-5).map(r => Math.round(r.height))};
}"""


async def main():
    if urlsplit(BASE).hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use the local test server")
    if BEFORE and not SHOT:
        raise ValueError("Set TILE_SHOT to the baseline PNG path")
    failed = total = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for warning in (False, True):
            ctx, p = await phone(browser, warning)
            if not warning and SHOT:
                await p.screenshot(path=SHOT)
                if BEFORE:
                    print("Captured original Home", SHOT)
                    await ctx.close()
                    await browser.close()
                    return
            buttons = p.locator("#tiles")
            for title in ("Groups", "Plan", "Log book", "Settings"):
                suffix = r"\s+12 new" if title == "Groups" and warning else ""
                name = re.compile("^" + title + suffix + r"\b", re.I)
                if await buttons.get_by_role("button", name=name).count() != 1:
                    p.errors.append(f"Missing accessible tile name {name.pattern}")
            for w, h in SIZES:
                await p.set_viewport_size({"width": w, "height": h})
                for look in ("day", "night", "nv"):
                    await p.evaluate("s => document.querySelector('[data-sd-pick='+s+']').click()", look)
                    for large in (False, True):
                        await p.evaluate("""async large => {
                            for (const el of document.querySelectorAll('#tiles, #mapTile .hbelow, #warnChip'))
                                el.style.webkitTextSizeAdjust = large ? '200%' : '100%';
                            await document.fonts.ready;
                            await new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)));
                        }""", large)
                        result = await p.evaluate(CHECK, [look, warning, large])
                        tag = f"{w} {look} {'gale' if warning else 'clear'} {200 if large else 100}%"
                        problems = result["failures"] + p.errors
                        total += 1
                        failed += bool(problems)
                        print("FAIL" if problems else "PASS", tag, problems[:10] or result["heights"], flush=True)
            await ctx.close()
        await browser.close()
    print(f"{total - failed} passed, {failed} failed")
    raise SystemExit(bool(failed))


if __name__ == "__main__":
    asyncio.run(main())
