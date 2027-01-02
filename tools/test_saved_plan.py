"""Save an invented itinerary, then reopen with the clock advanced. No provider traffic."""
import asyncio
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

import test_offline_spot_coverage as offline
import test_weather_asks as sim


async def main():
    assert urlsplit(sim.BASE).hostname in ("localhost", "127.0.0.1", "::1")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        ctx = await browser.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                        viewport={"width": 320, "height": 568}, is_mobile=True, has_touch=True)
        await ctx.route("**/*", sim.route)
        pg = await sim.open_page(ctx, "net.event=null;(" + offline.INIT + ")({});")
        await sim.until(pg, "w.tried && !!fc()")
        await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
        await pg.clock.run_for(650)
        await pg.evaluate("void w.run()")
        await pg.clock.run_for(1000)
        await sim.until(pg, "!!w.plan && !!document.querySelector('#planShare')")
        trip_day = await pg.evaluate("w.plan.dayStr")
        await pg.clock.resume()
        await pg.locator('#hch-offline').tap()
        btn = pg.locator('#boatGo')
        assert (await btn.text_content()) == "Save trip", "missing Save trip"
        await btn.tap()
        if await btn.get_attribute("data-armed") == "1":
            await btn.tap()
        await pg.wait_for_selector('#boatGo:enabled', timeout=45000)
        rec = await pg.evaluate("JSON.parse(localStorage['sfc.boat'])")
        assert not rec['failed'] and rec['plan']['times'] and rec['plan']['day'] == trip_day, (rec['failed'],rec['plan']['day'],trip_day)
        assert not {'lat', 'lon', 'marks', 'coordinates'}.intersection(rec['plan'])
        await pg.clock.fast_forward(86400000)
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_selector("body[data-ready='1'] #hch-offline")
        if not await btn.is_visible():
            await pg.locator('#hch-offline').tap()
        plan = pg.locator('#boatTrip details[data-saved-plan]')
        await plan.locator('summary').tap()
        content = await plan.inner_text()
        assert "Dec 11" in content and "12:15 PM PT" in content and "Saved plan" in content, content
        assert trip_day in content and rec['plan']['times'][0] in content and "Check current warnings" in content
        assert not await pg.evaluate("!!document.querySelector('#planShare')"), "must not start a live plan"
        await pg.evaluate("""() => {
            const first = JSON.parse(localStorage['sfc.boat']);
            first.failed = 2;
            first.attempt = {...first, port:'Other Cove', failed:7, plan:null};
            localStorage['sfc.boat'] = JSON.stringify(first);
            sfcT.tides.boat();
        }""")
        gaps = await pg.locator('#boatTrip .boatgap').all_text_contents()
        assert any(rec['port'] + ' · 2 chart tiles missing' in x for x in gaps), gaps
        assert any('Other Cove · 7 chart tiles missing' in x for x in gaps), gaps
        print("PASS both incomplete charts identify harbor and missing count")
        assert not sim.failed, sim.failed
        print("PASS saved itinerary, dated after reload, never installed as a live plan")
        await browser.close()


if __name__ == '__main__':
    asyncio.run(main())
