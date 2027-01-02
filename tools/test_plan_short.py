"""The shorter Trip Plan (spec: "A shorter Trip Plan"; Kyle picked version A, Dec 22, 2026).

Two kinds of check. KEEP: what a plan must show without a tap, whatever is folded away: every warning, a closed or unconfirmed
season, the note beside a place, a forecast rougher than the top box, a check that couldn't be finished. These pass on the long
plan too, and must never stop passing. SHORT: the folding itself, which the long plan fails.
"On screen" is worked out from the page (a closed row, a hidden or zero-size element doesn't count), never from textContent.
PLAN_SHARES=file.json also writes every shared text, to compare one build with another. Made-up trips only."""
import asyncio
import datetime as dt
import json
import os
import re

import test_trip_restrictions as T
from playwright.async_api import async_playwright

from map_waits import until_async
import patient   # waits count the page's own time

check, errors, choose, gale = T.check, T.errors, T.choose, T.gale
APR, JAN, JUL, DEC = T.APR, T.JAN, T.JUL, T.DEC
ROWS = ["If things change", "Tides, light and bait", "How to fish it", "Fish counts", "About this plan"]
CALM = {"t": 67, "chl": 0.5, "cur": {"u": 0.12, "v": 0.12}, "wx": {}}
SHARES = {}

# What a person sees in the plan with the rows as they are: text of elements that are drawn, on the page and not clipped to nothing.
SEEN = """el => { const root = el || document.querySelector('#planOut'), out = [], w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
  while (n = w.nextNode()) { const e = n.parentElement; if (!n.nodeValue.trim()) continue;
    if (!e.checkVisibility({ contentVisibilityAuto: true, opacityProperty: true, visibilityProperty: true })) continue;
    const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); if (b.width < 3 || b.height < 6) continue;
    const c = getComputedStyle(e); if (parseFloat(c.fontSize) < 10 || c.clipPath !== 'none') continue;
    out.push(n.nodeValue); }
  return out.join(' ').replace(/\\s+/g, ' '); }"""


async def tides(route):   # made-up tides, the same every day
    q = dict(x.split("=", 1) for x in route.request.url.split("?")[1].split("&"))
    d0 = dt.datetime.strptime(q.get("begin_date", "20261211")[:8], "%Y%m%d")
    rows = [{"t": (d0 + dt.timedelta(days=d, hours=h)).strftime("%Y-%m-%d %H:%M"), "v": str(v), "type": t}
            for d in range(4) for h, v, t in ((2.2, 3.9, "H"), (8.1, 1.6, "L"), (13.6, 4.4, "H"), (20.6, -0.1, "L"))]
    await route.fulfill(json={"predictions": rows}, headers={"Access-Control-Allow-Origin": "*"})


async def open_plan(b, now, port="Dana Point Harbor", fix=None, **kw):
    pg = await T.open_app(b, now, **kw)
    await pg.route("https://api.tidesandcurrents.noaa.gov/**", tides)
    await pg.evaluate("f => sfcT.plan.fix(f)", fix or CALM)
    await pg.select_option("#planPort", label=port)
    return pg


async def plan(pg, tag, script):
    r = await T.run(pg, script)
    r["seen"] = await pg.evaluate(SEEN)
    r["at"] = [await b.evaluate("b => (%s)(b.closest('li'))" % SEEN) for b in await pg.query_selector_all("#planOut [data-plan-spot]")]   # each place's own entry
    SHARES[tag] = r["share"]
    return r


def shows(tag, r, wanted, seen=None):
    """Every phrase is on screen without a tap. wanted: {what it is: regex}; seen: a part of the plan instead of all of it."""
    seen = r["seen"] if seen is None else seen
    for what, rx in wanted.items():
        check(f"KEEP {tag}: {what} shows without a tap", re.search(rx, seen, re.I), seen[:900])


def beside(r, name):
    """What shows in one place's own entry."""
    i = next((i for i, s in enumerate(r["P"]["spots"]) if s["n"] == name), None)
    return r["at"][i] if i is not None and i < len(r["at"]) else ""


def keeps(tag, r, wanted):
    """Every phrase is still in the plan, on screen or in a row."""
    for what, rx in wanted.items():
        check(f"KEEP {tag}: {what} is still in the plan", re.search(rx, r["plan"], re.I), r["plan"][:1500])


CHECKED = {"when warnings were checked": r"marine warnings (found for [^.]*, )?checked .*\d:\d\d [AP]M", "that zones aren't the route": r"not an exact route"}
LISTS = {"that it isn't a full rules check": r"(isn.t|not) a full rules check", "the check-CDFW line": r"check CDFW"}
NOTHING_SAFE = re.compile(r"\b(no-go|safe|safely|good to go)\b", re.I)
row_js = """name => { const s = [...document.querySelectorAll('#planOut details > summary')].find(x => x.textContent.trim().startsWith(name)); return s ? s.parentElement : null; }"""


async def printable(b):
    # Local PDF only. Capture both outgoing actions without handing off to the OS.
    pg = await open_plan(b, DEC)
    await pg.evaluate("sfcT.plan.enablePrint?.()")
    await pg.evaluate(choose("Halibut"))
    await pg.wait_for_selector("#planShare", state="attached")
    await pg.wait_for_timeout(600)
    snapshot = "sfcT.plan.paper()"
    sheet = await pg.evaluate(snapshot)
    check("paper reads an open plan", bool(sheet and sheet["stops"]), sheet)
    if sheet:
        displayed = await pg.evaluate("""() => {
          const lines = s => [...document.querySelectorAll('#planOut ' + s)].map(e => e.textContent.trim());
          return {times:lines('.tripTimes > div > div'), stops:lines('.planspots .planplace .fine'),
                  notes:lines('.planspots .plannote'), wx:lines('.plancond'), rule:lines('.planrule'),
                  titles:lines('.plantitle'), tides:lines('[data-row=tides] .planrowin')};
        }""")
        check("paper takes every time and run as shown",
              sheet['times'] == displayed['times'] and [x['run'] for x in sheet['stops']] == displayed['stops']
              and all(x['course'] is None and x['arrival'] is None for x in sheet['stops']), sheet)
        check("paper keeps conditions, titles, area notes and tide numbers",
              sheet['tides'] == displayed['tides'] and sheet['titles'] == displayed['titles']
              and all(x in sheet['conditions'] for x in displayed['wx'])
              and sheet['rules'] == displayed['rule']
              and [n for x in sheet['stops'] for n in x['notes']] == displayed['notes'], sheet)
    source = await pg.locator('#planOut [data-row=about] h3 + p').all_text_contents()
    check("paper keeps the plan sources and ages", source and sheet.get('sources') == source, sheet.get('sources'))
    await pg.evaluate("Object.defineProperty(navigator,'onLine',{value:false,configurable:true})")
    offline = await pg.evaluate(snapshot)
    check("paper never turns an incomplete check into no warnings",
          offline and 'not checked' in offline['warning'] and 'none' not in offline['warning'].lower(), offline)
    # A stale positive in the collapsed details must never contradict the
    # warning header if zone coverage fails after the plan was drawn.
    await pg.evaluate("""() => {
        const el=document.createElement('p');
        el.className='planchk';
        el.textContent='Marine warnings checked Fri, Dec 11, 12:15 PM PT. This time is for the regional bulletin list only. Marine warnings not checked. Check NWS before leaving. Check all area rules.';
        document.querySelector('#planOut').append(el);
    }""")
    stale = await pg.evaluate(snapshot)
    check("unchecked warning never contradicted in public details",
          'Marine warnings checked' not in json.dumps(stale) and 'This time is for' not in json.dumps(stale) and
          'Marine warnings not checked' not in ' '.join(stale['notes']) and
          'Check all area rules.' in ' '.join(stale['notes']), stale['notes'])
    check("print next to Share", await pg.locator('#planPrint').count() == 1)
    if await pg.locator('#planPrint').count():
        await pg.evaluate("""() => {
            window.calls=[];
            window.print=()=>calls.push('print');
            Object.defineProperty(navigator,'canShare',{value:()=>true, configurable:true});
            Object.defineProperty(navigator,'share',{value:async ({files})=>{
              const f=files[0], data=await f.text();
              calls.push([f.type,data.startsWith('%PDF-'),data.includes('/MediaBox [0 0 612 792]'),
                          data.includes('/Count 1'),data.endsWith('%%EOF')]);
            },configurable:true});
        }""")
        await pg.locator('#planPrint').click()
        canvas = pg.locator('#tripPaper canvas')
        await canvas.wait_for(timeout=6000)
        check("Letter preview stays local", await canvas.evaluate("c=>c.width*11===c.height*8.5 && !calls.length"))
        await pg.set_viewport_size({"width":320,"height":568})
        doubled = await pg.add_style_tag(content="#tripPaper header {font-size:32px}")
        check("paper page count stays together at twice the text size",
              await pg.locator('#tripPaper header span').evaluate("""e=>{
                const r=document.createRange(); r.selectNodeContents(e);
                return r.getClientRects().length===1 && e.getBoundingClientRect().right<=innerWidth;
              }"""))
        await doubled.evaluate("tag=>tag.remove()")
        await pg.set_viewport_size({"width":390,"height":844})
        info = await canvas.get_attribute('aria-label')
        check("paper canvas never contradicts its warning", "Marine warnings checked" not in " ".join(info.split()))
        check("paper includes uncertainty and navigation limit",
              "not checked" in info and "Not for navigation" in info and "Predicted tides" in info
              and ("Forecast read" in info or "Read time unavailable" in info), info)
        await pg.locator('#paperShare').click()
        await until_async(pg, "calls.length>0",timeout=5000)
        check("one US Letter PDF", await pg.evaluate("calls[0]") == ["application/pdf", True, True, True, True])
        await pg.locator('#paperPrint').click()
        check("print only by tap", await pg.evaluate("calls[1]") == "print")
        await pg.locator('#paperClose').click()
    await pg.evaluate("document.querySelector('#planSpeed').value='27'")
    check("paper refuses an edited plan", await pg.evaluate(snapshot) is None)
    await pg.evaluate("document.querySelector('#planSpeed').value='20'")
    for delta in (2, 8):
        await pg.clock.set_fixed_time(DEC + dt.timedelta(days=delta))
        check(f"paper refuses the past plan at +{delta} days", await pg.evaluate(snapshot) is None)
    await pg.context.close()
    pg = await open_plan(b, APR, only=["coronados"], port="Point Loma",
                         marks=[dict(id="m", name="Private cove", type="pin", lat=32.40, lon=-117.24)])
    await pg.evaluate("sfcT.plan.enablePrint()")
    await pg.evaluate(choose("Yellowtail"))
    await pg.wait_for_selector("#planShare", state="attached")
    await pg.wait_for_timeout(600)
    sheet = await pg.evaluate(snapshot)
    check("private stop present in test plan", 'Private cove' in await pg.locator('#planOut .planspots').text_content())
    check("paper hides private stops, area, positions, runs and derived times",
          sheet and sheet['hidden'] and not sheet['times'] and not sheet['conditions']
          and not sheet['stops'] and 'Private cove' not in json.dumps(sheet) and '-117.24' not in json.dumps(sheet), sheet)
    await pg.evaluate("Object.defineProperty(navigator,'onLine',{value:true, configurable:true})")
    sheet = await pg.evaluate(snapshot)
    check("private paper never claims checked coverage", "not checked" in sheet['warning']
          and not any("warnings checked" in n or "Checked forecast zones" in n for n in sheet['notes']), sheet['notes'])
    await pg.evaluate("document.querySelector('#planPrint').click()")
    info = await pg.locator('#tripPaper canvas').get_attribute('aria-label',timeout=5000)
    check("private canvas keeps NWS advice without a zone claim", "Checked forecast zones" not in info
          and "Check NWS before leaving" in ' '.join(info.split()), info[:450])
    check("private paper omits the empty route table and missing-time placeholders",
          all(t not in info for t in ["Read time unavailable", "Distance", "One-way runs", "HARBOR WIND & SEAS"])
          and "Saved spots and trip details are hidden" in " ".join(info.split()), info[:850])
    await pg.context.close()


async def paper_refresh(b):
    # The peak and warning stay the same. Only the low end and read time move.
    pg = await open_plan(b, DEC)
    await pg.select_option("#planPort", value=await pg.evaluate("String(sfcT.layers.S.port)"))
    await pg.evaluate("sfcT.plan.enablePrint()")
    await pg.evaluate(choose("Halibut"))
    await pg.wait_for_selector("#planPrint", state="attached", timeout=30000)
    for minute, low in [(12, 8), (14, 10)]:
        paper = await pg.evaluate("""([minute,low])=>{
            const at=Date.UTC(2026,11,11,20,minute), h=3600000;
            const hourly=f=>Array.from({length:72},(_,i)=>[Date.UTC(2026,11,11)+i*h,h,f(i)]);
            const fc={at,updated:new Date(at-h).toISOString(),wind:hourly(i=>(i%2?22:low)*1.852),
                      gust:hourly(()=>26*1.852),wave:hourly(()=>1),dir:hourly(()=>270),per:hourly(()=>12)};
            localStorage.setItem('sfc.'+sfcT.plan.fcKey(),JSON.stringify(fc));
            const p=sfcT.plan.paper();
            return [p.weather,p.forecastRead,p.forecastIssued];
        }""", [minute, low])
        check(f"forecast issue is distinct at 12:{minute}", paper[2] and f"11:{minute} AM PT" in paper[2], paper)
        check(f"second forecast keeps wind and time together at 12:{minute}",
              f"{low}–22 kn" in paper[0] and paper[1] == f"Forecast read Fri, Dec 11, 12:{minute} PM PT", paper)
    await pg.evaluate("document.querySelector('#planPrint').click()")
    label = await pg.locator("#tripPaper canvas").first.get_attribute("aria-label")
    check("printed forecast shows source issue and read time", "Forecast issued Fri, Dec 11, 11:14 AM PT" in " ".join(label.split())
          and "Forecast read Fri, Dec 11, 12:14 PM PT" in " ".join(label.split()), label[:500])
    await pg.context.close()


async def paper_issue(b):
    # 12:15 PM Pacific print clock. An issue after the read cannot belong to this copy.
    for original in ("2026-12-11T22:00:00Z", "2026-12-11T11:30:00-08:00"):
        pg = await open_plan(b, DEC)
        await pg.select_option("#planPort", value=await pg.evaluate("String(sfcT.layers.S.port)"))
        async def save(minute, updated, low):
            await pg.evaluate("""([minute,updated,low])=>{
                const at=Date.UTC(2026,11,11,20,minute), h=3600000;
                const hourly=f=>Array.from({length:72},(_,i)=>[Date.UTC(2026,11,11)+i*h,h,f(i)]);
                const fc={at,updated,wind:hourly(i=>(i%2?low+4:low)*1.852),
                          gust:hourly(()=>low*1.852),wave:hourly(()=>1),dir:hourly(()=>270),per:hourly(()=>12)};
                localStorage.setItem('sfc.'+sfcT.plan.fcKey(),JSON.stringify(fc));
            }""", [minute, updated, low])

        async def verify(name, minute, issued):
            times = await pg.evaluate("""()=>{const p=sfcT.plan.paper(); return [p.forecastRead,p.forecastIssued]}""")
            check("paper raw issue "+name, times == [f"Forecast read Fri, Dec 11, 12:{minute:02} PM PT",
                  "Forecast issued Fri, Dec 11, 11:30 AM PT" if issued else None], times)

        await save(4, original, 5)
        await pg.evaluate(choose("Halibut"))
        await pg.wait_for_selector("#planPrint", state="attached", timeout=30000)
        await verify("original "+original, 4, original.endswith("-08:00"))
        for minute, updated, issued in [(6, "2026-12-11T14:00:00-08:00", False),
                                       (8, "2026-12-11T20:12:00Z", False),
                                       (10, "2026-12-11T19:30:00Z", True)]:
            await save(minute, updated, minute*3)
            await verify("refresh "+updated, minute, issued)
        await pg.context.close()


async def paper_long(b):
    """Several waters, a later gale and a statement. Two older bulletins are past their recheck time."""
    async def ready(js):
        await patient.until(pg, js, 15000)
        assert await pg.evaluate(js), js

    def feature(event, start, repeat):
        f = gale(DEC, ["PZZ740", "PZZ745", "PZZ750"], start, 48)["features"][0]
        f["properties"].update(event=event, id=event, headline=event,
            description="* WHAT..." + ("Short steep seas near the entrance. " * repeat) + "Watch the outer bank.",
            instruction="Return to harbor before the wind rises.")
        return f

    first = [feature("Small Craft Advisory", 1, 5), feature("Marine Weather Statement", 2, 4)]
    for old in first:
        old["properties"]["expires"] = (DEC + dt.timedelta(minutes=30)).isoformat()
    pg = await open_plan(b, DEC, alerts={"features": first})
    await pg.evaluate(choose("Halibut"))
    await ready("sfcT.plan.paper()?.stops?.length")
    await pg.evaluate("""() => {
        window.prints=0; window.print=()=>prints++;
        Object.defineProperty(navigator,'canShare',{value:()=>true});
        Object.defineProperty(navigator,'share',{value:async ({files})=>{
            window.pdf=new TextDecoder().decode(await files[0].arrayBuffer());
        }});
        sfcT.S.mode='temps'; sfcT.S.ov='temp'; sfcT.home.go('map');
    }""")
    await ready("sfcT.map.getSize().x>0 && sfcT.temp(33,-118)!=null")
    await pg.evaluate("void sfcT.map.setView([33,-118.5],9,{animate:false})")
    await T.to_plan(pg)

    async def show():
        await pg.evaluate("document.querySelector('#planPrint').click()")
        await pg.locator("#tripPaper canvas").first.wait_for(timeout=6000)

    async def update(minutes, features):
        at = DEC + dt.timedelta(minutes=minutes)
        url = "https://api.weather.gov/alerts/active*"
        await pg.unroute(url)
        await pg.route(url, lambda r: r.fulfill(headers={"Access-Control-Allow-Origin": "*"},
            json=dict(type="FeatureCollection", updated=at.isoformat(), features=features)))
        async with pg.expect_response(url):
            await pg.clock.set_fixed_time(at)
            await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")

    await show()
    await update(40, [*first, feature("Gale Warning", 10, 6)])
    await ready("sfcT.plan.paper().warnings.join(' ').includes('Gale Warning')")
    await pg.locator("#paperPrint").click()
    await pg.wait_for_selector("#tripPaper", state="detached")
    check("arrival blocks printing the old preview", await pg.evaluate("prints===0"))
    await show()
    sheets = pg.locator("#tripPaper canvas")
    async def labels():
        return [" ".join(t.split()) for t in await sheets.evaluate_all("cs=>cs.map(c=>c.getAttribute('aria-label'))")]

    pages = await labels()
    check("warning summary beside real chart", len(pages) == 2 and "3 marine warnings" in pages[0]
          and "Warnings: page 2" in pages[0] and await sheets.first.evaluate("c=>!!c.chartBox"), pages[0][:390])
    # A portrait chart can be too narrow beside all the warning text, yet
    # still fit when the full bulletins move to the following sheet.
    portrait = await pg.evaluate("""() => {
        const page=sfcT.plan.chart({bounds:[-118,32.5,-117.52,33.5], day:'2026-12-08',
          field:()=>65, land:[], range:[60,70], kind:'temp', region:'Main', source:'NOAA satellite'},true);
        return !!page?.chartBox && page.warningPages?.length===1;
    }""")
    check("portrait chart kept when warnings need a second page", portrait)
    waters = await pg.evaluate("""() => {
        const plan = {...sfcT.plan.paper(), harbor:'Sample Bay', port:{n:'Sample Bay',lat:31.9,lon:-116.7}};
        const page = sfcT.plan.chart({bounds:[-118,32.5,-117.52,33.5], day:'2026-12-08',
          field:()=>65, land:[], range:[60,70], kind:'temp', region:'Main', source:'NOAA satellite'},true,plan);
        return page && [page,...page.warningPages].map(c=>c.getAttribute('aria-label'));
    }""")
    check("harbor waters carried to every bulletin sheet", waters and len(waters) >= 2
          and all("Sample Bay · Mexican waters" in label for label in waters))
    async def browser_print(expected):
        data = await pg.pdf(prefer_css_page_size=True, print_background=True)
        count = len(re.findall(rb"/Type\s*/Page\b", data))
        check(f"browser print {expected} Letter sheets without an extra page", count == expected, count)

    await browser_print(2)
    text = " ".join(pages[1:])
    check("full warnings ranked, two last known", text.count("Last known") == 2
          and 0 <= text.find("Gale Warning") < text.find("Small Craft Advisory") < text.find("Marine Weather Statement")
          and text.count("Watch the outer bank.") == 3 and text.count("Return to harbor") == 3
          and all(a["where"] in text and a["when"] in text for a in await pg.evaluate("sfcT.plan.last().advs")), text[:370])
    await update(80, [feature("Gale Warning", 10, 135)])
    await ready("sfcT.plan.paper().warnings.join(' ').length>4000")
    await pg.locator("#paperShare").click()
    await pg.wait_for_selector("#tripPaper", state="detached")
    check("changed warning blocks stale PDF", await pg.evaluate("!window.pdf"))
    await show()
    pages = await labels()
    check("complete warning over three or more pages", len(pages) >= 3
          and all(f"Page {i} of {len(pages)}" in t for i,t in enumerate(pages,1))
          and "Return to harbor" in pages[-1] and " ".join(pages).count("Short steep seas") >= 130, len(pages))
    await browser_print(len(pages))
    await pg.locator("#paperShare").click()
    await ready("!!window.pdf")
    check("PDF includes every Letter page", await pg.evaluate("""n=>pdf.includes('/Count '+n+' ') &&
          pdf.split('/MediaBox [0 0 612 792]').length===n+1 && pdf.endsWith('%%EOF')""", len(pages)))
    await update(120, [])
    await ready("!sfcT.plan.paper().warnings.length")
    await pg.locator("#paperPrint").click()
    await pg.wait_for_selector("#tripPaper", state="detached")
    await show()
    pages = await labels()
    await browser_print(1)
    check("ended warning gone, only current page printed", len(pages)==1 and "Gale Warning" not in pages[0]
          and await pg.evaluate("prints===0"), len(pages))
    await pg.context.close()


async def paper_age(b):
    # The read times belong to the file used by the trip, not the print clock.
    names = ["Gale Warning", "Small Craft Advisory", "Storm Warning"]
    alerts = {"features": []}
    for i, name in enumerate(names):
        item = gale(DEC, ["PZZ745", "PZZ750"], 2+i, 40)["features"][0]
        item["properties"].update(event=name, id=str(i), headline=name)
        alerts["features"].append(item)
    for width, wind, waves, expected in [
            (320, "19:45", "18:31", "Forecast read Fri, Dec 11, 10:31 AM PT"),
            (375, "18:40", "19:55", "Forecast read Fri, Dec 11, 10:40 AM PT"),
            (390, "19:05", None, "Forecast read Fri, Dec 11, 11:05 AM PT"),
            (390, None, None, "Read time unavailable")]:
        async def stamped(route):
            data = await (await route.fetch()).json()
            data["built"] = f"2026-12-11T{wind}:00Z" if wind else None
            data["wbuilt"] = f"2026-12-11T{waves}:00Z" if waves else None
            await route.fulfill(json=data)
        pg = await open_plan(b, DEC, alerts=alerts)
        await pg.set_viewport_size({"width":width, "height":700})
        await pg.route("**/data/wind.json*", stamped)
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
        await T.to_plan(pg)
        await pg.evaluate("f=>sfcT.plan.fix(f)", CALM)
        await pg.select_option("#planPort", label="Dana Point Harbor")
        await pg.evaluate("sfcT.plan.enablePrint()")
        await pg.evaluate(choose("Halibut"))
        await pg.wait_for_selector("#planPrint", state="attached", timeout=25000)
        await pg.evaluate("document.querySelector('#planPrint').click()")
        canvas = pg.locator("#tripPaper canvas")
        text = " ".join((await canvas.get_attribute("aria-label", timeout=10000)).split())
        weather = text.split("WIND & SEAS")[-1].split("TIDES")[0]
        check(f"paper {width} forecast time {expected}", expected in weather and
              ("Forecast read" in weather) == bool(wind) and "Forecast issued" not in weather, weather)
        check(f"paper {width} labels tide predictions", "Predicted tides" in text, text[:900])
        check(f"paper {width} three warnings on one Letter page",
              all(text.count(n) == 1 for n in names) and "1 of 1" in text and
              await canvas.evaluate("c=>c.width*11===c.height*8.5 && c.getBoundingClientRect().width<=innerWidth"),
              text[:650])
        await pg.context.close()


async def paper_cancellation(b):
    """A time range, caution and cancellation can share one visible paragraph."""
    feed = gale(DEC, ["PZZ740", "PZZ745"], 2, 40)
    a = feed["features"][0]["properties"]
    a.update(id="A", sender="w-nws.webmaster@noaa.gov", messageType="Alert",
             sent=(DEC-dt.timedelta(minutes=15)).isoformat(), status="Actual", references=[],
             severity="Moderate", certainty="Likely", urgency="Expected",
             expires=(DEC+dt.timedelta(hours=6)).isoformat())
    c = dict(a, id="C", messageType="Cancel", sent=(DEC-dt.timedelta(minutes=1)).isoformat(),
             references=[dict(identifier="A", sender=a["sender"], sent=a["sent"])])
    feed["features"].append(dict(properties=c))
    feed.update(type="FeatureCollection", updated=DEC.isoformat())
    pg = await open_plan(b, DEC, alerts=feed)
    await pg.add_init_script("Object.defineProperty(navigator,'onLine',{get:()=>true})")
    await pg.route("**/data/zones.json*", lambda r: r.abort())
    await pg.reload(wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await T.to_plan(pg)
    await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    await pg.select_option('#planPort', label='Point Loma')
    await pg.evaluate("sfcT.plan.enablePrint()")
    await pg.evaluate(choose("Halibut"))
    await pg.wait_for_selector("#planPrint", state="attached", timeout=25000)
    source = await pg.locator('#planOut .planchk').all_text_contents()
    await pg.evaluate("document.querySelector('#planPrint').click()")
    info = await pg.locator('#tripPaper canvas').get_attribute('aria-label', timeout=5000)
    text = ' '.join(info.split())
    weather = re.split("Read time unavailable|Forecast read", text.split("WIND & SEAS")[-1])[0]
    check("paper fixture includes Gale cancellation", "Cancelled for" in " ".join(source), source)
    check("paper keeps both alert times separate from a cancellation",
          bool(re.search(r'\d+:\d\d [AP]M to .*?\d+:\d\d [AP]M', weather)) and "Cancelled" not in weather,
          (weather, source))
    check("paper keeps the warning name, entire cancelled area and adjacent advice",
          all(x in text for x in ("Gale Warning", "Cancelled for", "Mexico",
                                  "Confirm warning areas along your course.", "Check NWS before leaving.")),
          (source, text[-750:]))
    await pg.context.close()


async def paper_coverage(b):
    """Check the actual rendered page with and without the zone file."""
    for zones, alerts in [(True,None),(False,None),(False,gale(DEC, ["PZZ750","PZZ745"], 2, 40))]:
        dated = dict(alerts or {"features":[]}, type="FeatureCollection", updated=DEC.isoformat())
        pg=await open_plan(b, DEC, alerts=dated)
        if not zones:
            await pg.route("**/data/zones.json*",lambda r:r.abort())
            await pg.reload(wait_until='domcontentloaded')
            await pg.wait_for_selector("body[data-ready='1']",timeout=55000)
            await T.to_plan(pg)
            await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
            await pg.select_option('#planPort',label='Dana Point Harbor')
        await pg.evaluate("sfcT.plan.enablePrint()")
        await pg.evaluate(choose("Halibut"))
        await pg.wait_for_selector("#planPrint",state="attached",timeout=25000)
        await pg.wait_for_timeout(650)
        await pg.evaluate("document.querySelector('#planPrint').click()")
        info = await pg.locator('#tripPaper canvas').get_attribute('aria-label',timeout=5000)
        text = ' '.join(info.split())
        check('paper keeps the species separate from the harbor', 'Dana Point Harbor\n/ Halibut' in info, info[:180])
        if not alerts:
            check('paper times in a separate column', bool(re.search(r'First light\n\d+:\d\d AM',info)), info[:420])
        check(f"paper single status with zones={zones}, advisory={bool(alerts)}",
              text.count('Marine warnings checked') == int(zones)
              and text.count('Marine warnings not checked') == int(not zones), text[:500])
        if not zones:
            check("missing zones never claim a check and retain NWS advice",
                  "Checked forecast zones" not in text and "Check NWS before leaving" in text, text[-800:])
        if alerts:
            check('paper retains active warning without zones', 'Gale Warning' in text, text[:500])
        await pg.context.close()


def checked_list(at, alerts=None):
    # An empty or future-only undated reply cannot establish a current check.
    return dict(alerts or {"features": []}, type="FeatureCollection", updated=at.isoformat())


async def normal(b):
    pg = await open_plan(b, DEC, alerts=checked_list(DEC))
    r = await plan(pg, "normal", choose("Yellowtail", "25"))
    P, tag = r["P"], "a normal day"
    check(f"KEEP {tag}: the sample plan has places", len(P["spots"]) >= 2, P["spots"])
    shows(tag, r, {**CHECKED, **LISTS, "first light": r"first light", "sunset": r"sunset", "the return": r"(est\.|estimated|planned)? ?return",
                   "moving water": r"moving water"})
    for s in P["spots"]:
        check(f"KEEP {tag}: {s['n']} shows its name and distance without a tap", s["n"] in beside(r, s["n"]) and f"{s['nm']:.1f} nm" in beside(r, s["n"]), r["at"])
    lures = await pg.evaluate("(document.querySelector('#planOut').textContent.match(/Counts: Fish Reports Network/) || []).length")
    keeps(tag, r, {"sunrise": r"sunrise", "a high tide": r"high 3\.9 ft", "a low tide": r"low -0\.1 ft", "the moon": r"moon: .*% lit",
                   "the wind backup": r"wind comes up", "the no-bites backup": r"(won.t bite|no bites)", "the water backup": r"water is off",
                   "the no-bait backup": r"(barge has no bait|no live bait)", "how to fish it": r"how to fish it",
                   "where the temperatures come from": r"water temperatures", "the current note": r"current", "that nothing was sent": r"nothing was sent"})
    if P["bite"]:
        keeps(tag, r, {"the counts' source": r"Fish Reports Network", "what counts can't say": r"catch odds are unknown", "the anglers counted": r"angler"})
    for x in P["backups"]:
        check(f"KEEP {tag}: the {x['k']} backup names its place", not x["n"] or x["n"] in r["plan"], r["plan"][-1500:])
    check(f"KEEP {tag}: never says safe or no-go", not NOTHING_SAFE.search(r["plan"]), NOTHING_SAFE.findall(r["plan"]))
    share = pg.locator("#planOut #planShare")
    paper = bool(await pg.locator("#planOut .planshare.withPaper").count())
    expected = "Share" if paper else "Share this plan"
    check(f"KEEP {tag}: Share is on screen", await share.is_visible() and
          (await share.evaluate(SEEN)).strip() == expected and expected in r["seen"] and lures <= 1, r["seen"][-300:])
    if paper:
        button = pg.locator("#planOut #planShare + #planPrint")
        check(f"KEEP {tag}: Print is beside Share", await button.is_visible() and
              (await button.evaluate(SEEN)).strip() == "Print or save PDF", r["seen"][-300:])

    rows = await pg.evaluate("""() => [...document.querySelectorAll('#planOut details')].filter(d => d.checkVisibility()).map(d => ({ name: d.querySelector('summary').textContent.trim(),
        open: d.open, h: d.querySelector('summary').getBoundingClientRect().height }))""")
    want = [n for n in ROWS if n != "Fish counts" or P["bite"]]
    for n in want:
        x = next((q for q in rows if q["name"].startswith(n)), None)
        check(f"SHORT {tag}: \"{n}\" is a closed row, at least 44 tall", x and not x["open"] and x["h"] >= 44, rows)
    check(f"SHORT {tag}: the extras are off the screen until their row is tapped", not re.search(r"% lit|won.t bite|nothing was sent|catch odds", r["seen"], re.I), r["seen"][:1200])
    for n in want:
        moved = await pg.evaluate("n => { const d = (%s)(n); if (!d) return null; const h = d.getBoundingClientRect().height; d.querySelector('summary').click(); return h; }" % row_js, n)
        await pg.wait_for_timeout(80)
        grew = await pg.evaluate("n => { const d = (%s)(n); return d ? d.getBoundingClientRect().height : null; }" % row_js, n)
        check(f"SHORT {tag}: tapping \"{n}\" opens it", moved is not None and grew > moved + 15, (moved, grew))
    seen = await pg.evaluate(SEEN)
    check(f"SHORT {tag}: with every row open, all of it is on screen", all(re.search(x, seen, re.I) for x in (r"% lit", r"high 3\.9 ft", r"nothing was sent")), seen[-900:])
    share = await pg.evaluate("(() => { window.__shared = null; document.querySelector('#planShare').click(); return window.__shared; })()")
    check(f"KEEP {tag}: the shared text is the same with the rows open", share == r["share"], share)

    r = await plan(pg, "normal again", choose("Yellowtail", "25"))
    size = await pg.evaluate("document.querySelector('#planOut').getBoundingClientRect().height")
    check(f"SHORT {tag}: the plan is at most a screen and a half tall", size <= 1.5 * 844, size)
    said = await pg.evaluate("document.querySelectorAll('#planOut .plancond').length")
    check(f"SHORT {tag}: one conditions box", said == 1, said)
    for w, scale in ((320, 1), (375, 1), (390, 1), (430, 1), (390, 1.3)):
        await pg.set_viewport_size({"width": w, "height": 844})
        await pg.evaluate("s => { document.documentElement.style.fontSize = s === 1 ? '' : s * 100 + '%'; }", scale)
        await pg.wait_for_timeout(200)
        bad = await pg.evaluate("""() => { const o = document.querySelector('#planOut'), R = o.getBoundingClientRect().right + 1;
          const seen = [...o.querySelectorAll('*')].filter(e => e.checkVisibility() && e.getBoundingClientRect().width);
          return { wide: seen.filter(e => e.getBoundingClientRect().right > R || (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).overflowX !== 'visible')).map(e => e.className || e.tagName).slice(0, 5),
            low: seen.filter(e => e.matches('summary, .btn') && e.getBoundingClientRect().height < 44).map(e => e.textContent.trim().slice(0, 30)) }; }""")
        check(f"KEEP {tag}: nothing runs off the side at {w} px, text x{scale}", not bad["wide"], bad)
        check(f"SHORT {tag}: rows and buttons stay 44 tall at {w} px, text x{scale}", not bad["low"] and bool(rows), bad)
    await pg.context.close()


async def rough_place(b):
    """The top box is the harbor and the first place. A later one can be rougher, and says so itself, in bold."""
    tag = "a rougher place further on"
    pg = await open_plan(b, DEC)
    P = (await plan(pg, "rough place, before", choose("Yellowtail", "25")))["P"]
    last = P["spots"][-1]["n"]
    fix = {**CALM, "wx": {"*": {"lo": 4, "hi": 8, "seas": 2, "per": 12}, last: {"lo": 9, "hi": 13, "seas": 6, "per": 11}}}
    await pg.evaluate("f => sfcT.plan.fix(f)", fix)
    r = await plan(pg, "rougher place", choose("Yellowtail", "25"))
    check(f"KEEP {tag}: the sample still has it", any(s["n"] == last for s in r["P"]["spots"]), [s["n"] for s in r["P"]["spots"]])
    shows(tag, r, {"its wind, in its own entry,": r"9\s*(–|-|to)\s*13 kn", "its seas, in its own entry,": r"6 ft"}, beside(r, last))
    heavy = await pg.evaluate("""() => { const w = document.createTreeWalker(document.querySelector('#planOut'), 4); let n; const out = [];
      while (n = w.nextNode()) if (/6 ft/.test(n.nodeValue) && n.parentElement.checkVisibility()) out.push(+getComputedStyle(n.parentElement).fontWeight); return out; }""")
    check(f"SHORT {tag}: its forecast is bold", heavy and max(heavy) >= 600, heavy)
    fix["wx"][last] = {"lo": 24, "hi": 28, "seas": 8, "per": 7, "rough": True}
    await pg.evaluate("f => sfcT.plan.fix(f)", fix)
    r = await plan(pg, "rough place", choose("Yellowtail", "25"))
    check("KEEP a rough place: the sample still has it", any(s["n"] == last for s in r["P"]["spots"]), [s["n"] for s in r["P"]["spots"]])
    shows("a rough place", r, {"wind and seas there": r"28 kn.*8 ft", "that it's rougher than the top box": r"(higher out|rough conditions)"})
    fix["wx"][last] = {"lo": 9, "hi": 16, "seas": 4, "per": 11}
    await pg.evaluate("f => sfcT.plan.fix(f)", fix)
    await pg.evaluate("document.querySelector('#planSmall').click()")
    r = await plan(pg, "small boat", choose("Yellowtail", "25"))
    check("KEEP small boat: the sample still has the place", any(s["n"] == last for s in r["P"]["spots"]), [s["n"] for s in r["P"]["spots"]])
    shows("small boat", r, {"the place over the limit": r"your small-boat limit at " + re.escape(last)})
    await pg.context.close()


async def warned(b):
    """A gale leads. When, where and the last check show; times and places wait under Planning details."""
    now, tag = DEC, "a gale over the trip"
    pg = await open_plan(b, now, alerts=gale(now, ["PZZ740", "PZZ745", "PZZ750", "PZZ775"], 2, 40))
    r = await plan(pg, "gale", choose("Yellowtail", "25"))
    check("the timing note stops after the purpose of the times", "no departure is recommended" not in r["plan"].lower())
    first = r["seen"].strip()[:160]
    check(f"KEEP {tag}: the warning is the first thing in the plan", "Gale Warning" in first, first)
    shows(tag, r, {"when": r"\d:\d\d [AP]M", "the wind in the bulletin": r"25 to 35 kt", "the area": r"(nm|San Mateo Point|Mexico)", "what the times mean": r"Trip times are suggestions\. You decide whether and when to leave\.",
                   "that the exact route isn't checked": r"exact route not checked", "Planning details": r"planning details", "the last check": r"(last complete check|warnings (last )?checked)"})
    check(f"KEEP {tag}: no place, start time or best bet shows until Planning details is opened", not any(s["n"] in r["seen"] for s in r["P"]["spots"])
          and not re.search(r"calculated start|calc\. start|best bet", r["seen"], re.I), r["seen"][:900])
    keeps(tag, r, {"first light": r"first light", "the wind backup": r"wind comes up", "a tide": r"high 3\.9 ft"})
    check(f"KEEP {tag}: every place is under Planning details", all(s["n"] in r["plan"] for s in r["P"]["spots"]), r["plan"][-900:])
    check(f"SHORT {tag}: the gale is described once", r["seen"].count("25 to 35 kt") == 1 and r["seen"].count("Gale Warning") <= 2, r["seen"][:1200])
    check(f"KEEP {tag}: never says safe or no-go", not NOTHING_SAFE.search(r["plan"]), NOTHING_SAFE.findall(r["plan"]))

    # an opened row stays open when the warnings are checked again and change
    await pg.evaluate("document.querySelector('#planOut details > summary').click()")
    n = await pg.evaluate("sfcT.plan.stamp()")
    more = gale(now, ["PZZ740", "PZZ745", "PZZ750", "PZZ775"], 2, 46)
    await pg.unroute("https://api.weather.gov/alerts/active*")
    await pg.route("https://api.weather.gov/alerts/active*", lambda q: q.fulfill(json=more, headers={"Access-Control-Allow-Origin": "*"}))
    await pg.clock.set_fixed_time(now + dt.timedelta(minutes=40))
    await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")   # back to the app after a while
    await until_async(pg, "n => sfcT.plan.stamp() > n", arg=n, timeout=20000)
    await pg.wait_for_timeout(200)
    still = await pg.evaluate("document.querySelector('#planOut details').open")
    check(f"SHORT {tag}: Planning details stays open when the warnings refresh", still, still)
    await pg.context.close()

    # two different warnings: both are listed
    two = gale(now, ["PZZ740"], 2, 40)
    two["features"].append(json.loads(json.dumps(gale(now, ["PZZ775"], 3, 30)["features"][0])))
    two["features"][1]["properties"].update(event="Small Craft Advisory", description="* WHAT...Winds 20 to 25 kt.")
    pg = await open_plan(b, now, alerts=two)
    r = await plan(pg, "two warnings", choose("Yellowtail", "50"))
    shows("two warnings at once", r, {"the gale": r"gale warning", "the advisory": r"small craft advisory"})
    await pg.context.close()


async def refresh_rows(b):
    """A normal plan: the row someone is reading stays open when a warning arrives that doesn't fold the plan."""
    pg = await open_plan(b, DEC, alerts=checked_list(DEC))
    await plan(pg, "row", choose("Yellowtail", "25"))
    await pg.evaluate("n => { const d = (%s)(n); if (d) d.querySelector('summary').click(); }" % row_js, ROWS[1])
    n = await pg.evaluate("sfcT.plan.stamp()")
    sca = gale(DEC, ["PZZ740", "PZZ745"], 2, 40)
    sca["features"][0]["properties"]["event"] = "Small Craft Advisory"
    await pg.unroute("https://api.weather.gov/alerts/active*")
    refreshed = DEC + dt.timedelta(minutes=40)
    await pg.route("https://api.weather.gov/alerts/active*", lambda q: q.fulfill(json=checked_list(refreshed, sca), headers={"Access-Control-Allow-Origin": "*"}))
    await pg.clock.set_fixed_time(refreshed)
    await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")   # back to the app after a while
    # The old feed can expire and redraw the plan before the replacement
    # arrives. Require both a redraw and the new warning before inspecting it.
    await until_async(pg, """n => sfcT.plan.stamp() > n &&
        document.querySelector('#planOut').textContent.includes('Small Craft Advisory')""", arg=n, timeout=20000)
    await pg.wait_for_timeout(200)
    open_ = await pg.evaluate("n => { const d = (%s)(n); return d ? d.open : null; }" % row_js, ROWS[1])
    check("SHORT an open row stays open when a new warning arrives", open_ is True, open_)
    seen = await pg.evaluate(SEEN)
    check("KEEP the new warning shows without a tap", "Small Craft Advisory" in seen, seen[:700])
    for what, rx in {"its times": r"\d:\d\d [AP]M PT", "its wind": r"25 to 35 kt", "its waters": r"San Mateo Point", "that the zone matches": r"zone match", "the last check": r"last complete check", "that the route isn't checked": r"exact route not checked"}.items():
        check(f"KEEP an advisory: {what} shows without a tap", re.search(rx, seen, re.I), seen[:900])
    check("SHORT an advisory: its times are said once", len(re.findall(r"Scheduled to end", seen)) == 1, seen[:900])
    await pg.context.close()


async def seasons(b):
    pg = await open_plan(b, JAN, alerts=checked_list(JAN))
    r = await plan(pg, "closed season", choose("Rockfish", "25"))
    shows("a closed season", r, {"closed, with the dates": r"closed Jan 1 through Mar 31", "that no spots are suggested": r"no spots suggested",
                                 "that the weather check is incomplete": r"weather check incomplete", "CDFW": r"CDFW", "the old water chart": r"(water chart is \d+ days old|water temperatures are from)",
                                 "no forecast for wind": r"wind.*(missing|no forecast|aren.t forecast)|(missing|no forecast).*wind", "when warnings were checked": r"marine warnings checked"})
    calm = await pg.evaluate("[...document.querySelectorAll('#planOut .good, #planOut .breezy, #planOut .early')].filter(e => e.checkVisibility()).map(e => e.textContent.slice(0, 80))")
    check("KEEP a closed season with no forecast: no box is the color of a finished check", not calm, calm)
    await pg.context.close()
    sca = gale(JAN, ["PZZ655", "PZZ676"], 2, 40)   # Dana Point’s own zones
    sca["features"][0]["properties"]["event"] = "Small Craft Advisory"
    pg = await open_plan(b, JAN, alerts=sca)
    r = await plan(pg, "advisory, closed season", choose("Rockfish", "25"))
    at = [r["seen"].find(x) for x in ("Small Craft Advisory", "closed Jan 1 through Mar 31")]
    check("KEEP a closed season with an advisory: both show, the warning first", 0 <= at[0] < at[1], r["seen"][:900])
    await pg.context.close()
    pg = await open_plan(b, JAN)
    r = await plan(pg, "January halibut", choose("Halibut", "25"))
    calm = await pg.evaluate("[...document.querySelectorAll('#planOut .good, #planOut .breezy, #planOut .early')].filter(e => e.checkVisibility()).map(e => e.textContent.slice(0, 80))")
    shows("missing forecast", r, {"weather check incomplete": r"weather check incomplete"})
    check("KEEP missing forecast: no box is the color of a finished check", not calm, calm)
    check("SHORT missing forecast: the missing kinds are named in one box", len(re.findall(r"missing from", r["seen"])) == 1 and all(re.search(k, r["seen"], re.I) for k in ("wind", "gust", "wave height", "wave period")), r["seen"][:900])
    await pg.context.close()
    pg = await open_plan(b, JUL)
    r = await plan(pg, "unconfirmed season", choose("Rockfish", "25"))
    shows("an unconfirmed season", r, {"unconfirmed": r"unconfirmed|not confirmed|isn.t final|hasn.t", "that no spots are suggested": r"no spots suggested", "CDFW": r"CDFW"})
    await pg.context.close()


async def places(b):
    """The notes beside a place, and the names of places left out."""
    pg = await open_plan(b, APR, only=["f43"], fix={**CALM, "t": 71})
    r = await plan(pg, "exclusion area", choose("Yellowfin tuna", "60", "offshore"))
    check("KEEP exclusion area: the sample has the place", r["P"]["spots"], r["P"]["spots"])
    shows("exclusion area", r, {"the full warning": r"no groundfish fishing or fishing with groundfish aboard"})
    shows("exclusion area", r, {"the note beside the place": r"Groundfish Exclusion Area"}, next((beside(r, s["n"]) for s in r["P"]["spots"] if "The 43" in s["n"]), ""))
    await pg.evaluate("sfcT.plan.fix(%s)" % json.dumps(CALM))
    r = await plan(pg, "left out", choose("Rockfish", "60"))
    shows("a place left out", r, {"its name, with Closed": r"The 43\b.{0,40}Closed"})
    keeps("a place left out", r, {"the reason": r"groundfish all year"})
    await pg.context.close()
    pg = await open_plan(b, APR, only=["farns"])
    r = await plan(pg, "unconfirmed place", choose("Yellowtail", "50"))
    shows("an unconfirmed place", r, {"its name, with Unconfirmed": r"Farnsworth.{0,60}Unconfirmed"})
    keeps("an unconfirmed place", r, {"the reason": r"how you fish"})
    await pg.context.close()
    pg = await open_plan(b, APR, only=["coronados"], port="Point Loma")
    r = await plan(pg, "Mexico", choose("Yellowtail", "50"))
    shows("Mexican waters", r, {"that U.S. marine alerts don't reach there": r"Mexican waters are outside this marine alert feed"})
    check("KEEP Mexican waters: the sample has a place there", r["P"]["spots"], r["P"]["spots"])
    for s in r["P"]["spots"][:1]:
        shows("Mexican waters", r, {"the permit note beside the place": r"Mexican waters: fishing permit for each person; check boat and entry papers"}, beside(r, s["n"]))
    keeps("Mexican waters", r, {"whose rules apply and what to check": r"Mexican rules apply there, not California’s, and each person needs a Mexican fishing permit\. Check Mexico’s boat and entry paperwork before you cross\."})
    check("KEEP Mexican waters: no unfinished text", "${" not in r["plan"] + r["share"], r["plan"][:600])
    await pg.context.close()
    pg = await open_plan(b, APR)
    r = await plan(pg, "protected area", choose("Yellowtail", "15"))
    check("KEEP protected area: the sample has the place", any(s["n"] == "Salt Creek" for s in r["P"]["spots"]), [s["n"] for s in r["P"]["spots"]])
    shows("a place in a protected area", r, {"what's allowed there, beside its name,": r"limited take: fish by hook and line or spear"}, beside(r, "Salt Creek"))
    await pg.context.close()
    pg = await open_plan(b, APR, no_mpa=True)
    r = await plan(pg, "no reserve map", choose("Yellowtail", "15"))
    shows("without the reserve map", r, {"that places aren't checked": r"aren.t checked against the no-fishing reserves"})
    await pg.context.close()


async def ages(b):
    """Old, stale or missing data is said on screen, not only inside a row (fresh review, Dec 22)."""
    pg = await open_plan(b, DEC)
    r = await plan(pg, "ages", choose("Yellowtail", "25"))
    shows("a 2-day-old water chart", r, {"its date and age": r"Water temperatures are from Dec 9, 2 days old", "that it doesn't predict the trip day": r"does not predict trip-day water temperatures"})
    await pg.context.close()
    pg = await open_plan(b, DEC + dt.timedelta(hours=9))
    r = await plan(pg, "stale radar", choose("Yellowtail", "25"))
    shows("stale current radar", r, {"which grid and how old": r"Radar grids? · 2 km stale \d+ hours old"})
    await pg.context.close()
    pg = await T.open_app(b, DEC)
    await pg.route("**/data/landings.json*", lambda q: q.abort())
    await pg.route("https://api.tidesandcurrents.noaa.gov/**", lambda q: q.abort())
    await pg.reload(wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await T.to_plan(pg)
    await pg.evaluate("f => sfcT.plan.fix(f)", CALM)
    r = await plan(pg, "no counts or tides", choose("best", "25"))
    shows("no boat counts", r, {"that they were unavailable": r"Boat counts unavailable"})
    shows("no tide table", r, {"that NOAA didn't answer": r"(tide service didn.t answer|tide table for that day isn.t on this phone)"})
    check("SHORT no boat counts: the row doesn't call it a choice", "none used" not in r["seen"], r["seen"][-500:])
    await pg.context.close()

    pg = await open_plan(b, APR, alerts=gale(APR, ["PZZ655", "PZZ676"], 2, 40))
    r = await plan(pg, "gale, groundfish", choose("Rockfish", "60"))
    shows("groundfish under a gale", r, {"the exclusion-area check and CDFW": r"Groundfish Exclusion Areas screened at spot coordinates only.*CDFW"})
    await pg.context.close()
    maybe = gale(DEC, ["PZZ740", "PZZ745"], 2, 40)
    maybe["features"][0]["properties"]["certainty"] = "Possible"
    pg = await open_plan(b, DEC, alerts=maybe)
    r = await plan(pg, "possible gale", choose("Yellowtail", "15"))
    where = await pg.evaluate("sfcT.plan.last().adv.where")
    shows("a gale that may apply", r, {"that it may": r"may apply", "the area that matched, by itself": r"[.:] (Matched area: )?" + re.escape(where) + r"\."})
    await pg.context.close()


async def old_counts(b):
    """Counts that are there but too old, or absent, and old water on a day no place is suggested (second review)."""
    for tag, move, rx in (("12 days older", 12, r"No recent counts: the newest matching report near .* is \d+ days old"), ("with no trips", None, r"No recent counts from the landings near")):
        pg = await T.open_app(b, DEC)

        async def land(route):
            response = await route.fetch()
            data = await response.json()
            data["trips"] = [] if move is None else [{**t, "d": (dt.date.fromisoformat(t["d"]) - dt.timedelta(days=move)).isoformat()} for t in data["trips"]]
            await route.fulfill(response=response, json=data)
        await pg.route("**/data/landings.json*", land)
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
        await T.to_plan(pg)
        await pg.wait_for_timeout(500)
        await pg.evaluate("f => sfcT.plan.fix(f)", CALM)
        r = await plan(pg, "counts " + tag, choose("best", "25"))
        shows("boat counts " + tag, r, {"that there are no recent ones": rx})
        await pg.context.close()
    pg = await open_plan(b, DEC + dt.timedelta(hours=9))
    await pg.evaluate("(() => { const d = document.querySelector('#planDays input[type=date]'); d.value = '2027-01-05'; d.dispatchEvent(new Event('change', { bubbles: true })); })()")
    r = await plan(pg, "closed, old water", choose("Rockfish", "25"))
    check("KEEP closed season with old data: the sample has no places", r["P"]["pick"] == "Rockfish" and not r["P"]["spots"], r["P"]["spots"])
    shows("closed season with old data", r, {"the water's date and age": r"Water temperatures are from Dec 9, 2 days old", "the stale radar": r"2 km stale \d+ hours old"})
    await pg.context.close()


async def names(b):
    """A rough first stop in Mexican waters carries its note wherever it is named; a long mark name wraps; a missing current is said."""
    for tag, alerts in (("rough", None), ("rough, under a gale", gale(APR, ["PZZ740", "PZZ745"], 2, 40))):
        pg = await open_plan(b, APR, only=["coronados"], port="Point Loma", alerts=alerts, fix={**CALM, "wx": {"*": {"lo": 24, "hi": 28, "seas": 9, "per": 8}}})
        r = await plan(pg, "Mexico " + tag, choose("Yellowtail", "50"))
        name = r["P"]["spots"][0]["n"]
        lines = await pg.evaluate("[...document.querySelectorAll('#planOut .planverdict')].filter(e => e.checkVisibility()).map(e => e.textContent)")
        said = [x for x in lines if name in x]
        check(f"KEEP Mexican waters, {tag}: every box naming the place carries its note", said and all("Mexican waters" in x for x in said), said)
        await pg.context.close()
    long = "WreckOfTheOldFishingVesselNumberSeven"
    pg = await open_plan(b, APR, only=["coronados"], port="Point Loma", marks=[dict(id="m", name=long, type="pin", lat=32.40, lon=-117.24)])
    await pg.set_viewport_size({"width": 320, "height": 800})
    r = await plan(pg, "long name", choose("Yellowtail", "50"))
    check("KEEP a long mark name: the sample has it", any(s["n"] == long for s in r["P"]["spots"]), [s["n"] for s in r["P"]["spots"]])
    wide = await pg.evaluate("[...document.querySelectorAll('#planOut button')].filter(e => e.checkVisibility()).map(e => Math.round(e.getBoundingClientRect().right)).filter(x => x > 320)")
    check("SHORT a long mark name stays on the screen at 320 px", not wide, wide)
    await pg.context.close()
    pg = await open_plan(b, DEC, fix={**CALM, "noCur": True})
    r = await plan(pg, "no current", choose("Yellowtail", "25"))
    shows("no current reading", r, {"that there is none": r"no current (reading|used) here"})
    await pg.context.close()


async def big_text(b):
    """320 px wide with text at twice the size: nothing is cut off at the side."""
    pg = await open_plan(b, APR)
    await plan(pg, "big text", choose("Rockfish", "60"))
    await pg.set_viewport_size({"width": 320, "height": 800})
    for scale in (1.6, 2):
        bad = await pg.evaluate("""k => { const o = document.querySelector('#planOut'), all = [...o.querySelectorAll('*')];
          all.forEach(e => { e.style.fontSize = ''; }); const was = all.map(e => parseFloat(getComputedStyle(e).fontSize)); all.forEach((e, i) => { e.style.fontSize = was[i] * k + 'px'; });
          const out = [], w = document.createTreeWalker(o, 4); let n; while (n = w.nextNode()) { if (!n.nodeValue.trim() || !n.parentElement.checkVisibility({ contentVisibilityAuto: true })) continue;
            const r = document.createRange(); r.selectNodeContents(n); for (const b of r.getClientRects()) if (b.right > 321 || b.width < 1) out.push([n.nodeValue.trim().slice(0, 40), Math.round(b.right)]); }
          return out.slice(0, 8); }""", scale)
        check(f"SHORT text at {scale} times the size, 320 px: nothing runs off the side", not bad, bad)
    await pg.context.close()

    # With no eligible destination, the return time is wider than a clock time.
    pg = await open_plan(b, APR, only=["f43"])
    await plan(pg, "no estimate", choose("Rockfish", "60"))
    await pg.set_viewport_size({"width": 320, "height": 800})
    edge = await pg.evaluate("""() => {
        const times = document.querySelector('#planOut .tripTimes');
        const all = [...times.querySelectorAll('*')];
        const sizes = all.map(e => parseFloat(getComputedStyle(e).fontSize));
        all.forEach((e, i) => { e.style.fontSize = 2 * sizes[i] + 'px'; });
        const value = times.querySelector('div:last-child > div:last-child b');
        const range = document.createRange();
        range.selectNodeContents(value);
        return [value.innerText, range.getBoundingClientRect().right];
    }""")
    check("SHORT unknown return stays visible at 320 px with doubled text",
          edge[0] == "Unknown" and 0 < edge[1] <= 320, edge)
    await pg.context.close()


async def gale_arrives(b):
    """A gale folds the times and places away. The keyboard isn't dropped, and the rows are as they were once Planning details is opened."""
    pg = await open_plan(b, DEC)
    await plan(pg, "before a gale", choose("Yellowtail", "25"))
    await pg.evaluate("n => { const s = (%s)(n).querySelector('summary'); s.click(); s.focus(); }" % row_js, ROWS[0])
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.unroute("https://api.weather.gov/alerts/active*")
    await pg.route("https://api.weather.gov/alerts/active*", lambda q: q.fulfill(json=gale(DEC, ["PZZ740", "PZZ745", "PZZ655"], 2, 40), headers={"Access-Control-Allow-Origin": "*"}))
    await pg.clock.set_fixed_time(DEC + dt.timedelta(minutes=40))
    await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    await until_async(pg, "n => sfcT.plan.stamp() > n && !!document.querySelector('.planning-details')", arg=n, timeout=20000)   # the plan with the gale in it: on a slow machine one is drawn before the warnings' answer is in
    await pg.wait_for_timeout(200)
    r = await pg.evaluate("n => ({ on: document.activeElement.textContent.trim().slice(0, 30), tag: document.activeElement.tagName, kept: (%s)(n).open, shut: !document.querySelector('.planning-details').open })" % row_js, ROWS[0])
    check("SHORT a gale arrives: the keyboard moves to Planning details", r["tag"] == "SUMMARY" and r["on"].startswith("Planning details"), r)
    check("KEEP a gale arrives: times and places are folded, and the open row is still open inside", r["shut"] and r["kept"], r)
    await pg.context.close()


async def feed(b):
    """The warnings couldn't be checked: said on screen, and the conditions box isn't a finished check's color."""
    pg = await open_plan(b, DEC, alerts={"nothing": "useful"})
    r = await plan(pg, "feed failed", choose("Yellowtail", "25"))
    shows("warnings not checked", r, {"that they aren't": r"(alert update failed|marine alerts unverified)", "to check NWS": r"check NWS", "the hours looked at": r"Marine alert window"})
    calm = await pg.evaluate("[...document.querySelectorAll('#planOut .good, #planOut .breezy, #planOut .early')].filter(e => e.checkVisibility()).map(e => e.textContent.slice(0, 80))")
    check("KEEP warnings not checked: no box is the color of a finished check", not calm, calm)
    await pg.context.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        limit = asyncio.Semaphore(min(4, max(2, os.cpu_count() or 2)))

        async def one(job):
            async with limit:
                try:
                    await job(b)
                except Exception as e:   # one broken trip doesn't hide the rest
                    check(f"{job.__name__} ran to the end", False, e)
        await asyncio.gather(*(one(j) for j in (paper_long, paper_refresh, paper_issue, paper_age, printable, paper_coverage, paper_cancellation, normal, rough_place, warned, refresh_rows, seasons, places, ages, old_counts, names, big_text, gale_arrives, feed)))
        await b.close()
    if os.getenv("PLAN_SHARES"):
        with open(os.environ["PLAN_SHARES"], "w") as f:
            json.dump(SHARES, f, indent=1, ensure_ascii=False, sort_keys=True)
    if errors:
        raise SystemExit("FAILED: " + ", ".join(errors))
    print("ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
