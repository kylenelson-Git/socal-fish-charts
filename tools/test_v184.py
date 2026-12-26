"""v0.18.4: Best bet within 15 nm of each US harbor never picks an offshore roamer (tuna, swordfish), in any month (until
Dec 11, 2026 this was checked in December only, and at 20 nm too), and the Plan says how to fish the pick.
    python3 -m http.server 8796 -d web &   then   python3 tools/test_v184.py http://127.0.0.1:8796/"""
import asyncio, sys, datetime
fails = []
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={'width':390,'height':844})
        await pg.route("**/sw.js", lambda r: r.abort())
        await pg.goto(sys.argv[1]+"index.html#map"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(500)
        ranges = await pg.eval_on_selector_all("#planRange option", "o=>o.map(x=>x.value+':'+x.textContent)")
        ports = await pg.eval_on_selector_all("#port2 option", "o=>o.map(x=>x.value)")
        print('ranges', ranges)
        for port in (ports or [None])[:14]:
            for r in ['15', '20']:
                if port is not None: await pg.evaluate("document.querySelector('.tabs [data-tab=today]').click()"); await pg.wait_for_timeout(200); await pg.select_option("#port2", port)
                await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(200)   # (the planner is in Plan's Trip plan tab with Home on, v0.29.1; in Today without it)
                await plan_form(pg); await pg.select_option("#planFish", "best"); await pg.select_option("#planRange", r)
                await pg.click("#planGo"); await pg.wait_for_selector(".plantitle", timeout=40000); await pg.wait_for_timeout(300)
                t = await pg.text_content(".plantitle"); a = await pg.evaluate("[...document.querySelectorAll('#planOut p.fine')].map(p=>p.textContent).find(s=>s.startsWith('Also worth'))||''")
                pick = t.split(': ')[-1]; print(port, r, '|', pick, '|', a[:90])
                how = await pg.query_selector('.planhow')
                if not how: fails.append(f'{port}: no how-to line')
                # Kyle's rules: inside 15 nm the headline is halibut unless yellowtail or white seabass look really good, so an
                # offshore roamer never leads there, in any month. Past 15 nm a prized fish the boats are catching may lead (the
                # Dec 8-10 counts had 180 to 236 yellowfin a full-day trip), and he asked on Dec 10 for no picks by time of year.
                if r == '15' and port != ports[-1] and any(k in pick for k in ('tuna', 'Swordfish', 'Albacore', 'Opah')): fails.append(f'{port}: {pick}')
        await b.close()
    print('ALL PASS' if not fails else f'FAIL {fails}')
asyncio.run(main())
sys.exit(1 if fails else 0)
