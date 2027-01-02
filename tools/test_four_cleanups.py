"""Home, quick views, unpositioned catches and Groups. Synthetic browser only."""
import asyncio
from urllib.parse import urlsplit

from playwright.async_api import async_playwright
import test_weather_asks as sim


# The extra controls exist in the intercepted browser script only.
sim.HOOK += """k1:{
  entries:async()=>{ const rows=[
    {id:'none',lat:null,lon:null}, {id:'zero',lat:0,lon:0,notes:'No position'},
    {id:'named',lat:null,lon:null,cond:{spot:{n:'Test Reef'}}}
  ].map(e=>({species:'Bass',count:1,t:new Date().toISOString(),...e}));
    for (const row of rows) await DB.put(row);
    await loadCatches();
  },
  ready:()=>logLoaded,
  view:()=>[S.mode,S.under,S.temps,S.preset,S.cur,S.ov,S.chartOp,S.contrast,S.mq,S.tBand,S.dBand,S.hard,S.struct,S.mpa],
},"""
EXTRA = """
const getWeather = window.fetch;
window.fetch = async (...args) => {
  const r = await getWeather(...args);
  if (String(args[0].url || args[0]).includes('/alerts/') && r.ok) {
    const body = await r.json();
    const a = body.features[0].properties;
    body.features.push({properties:{...a,id:'second',event:'Small Craft Advisory',certainty:'Possible'}});
    return new Response(JSON.stringify(body),{headers:r.headers});
  }
  return r;
};
"""
LARGE = """sel => {
  const els = [...document.querySelectorAll(sel)];
  const sizes = els.map(e => parseFloat(getComputedStyle(e).fontSize));
  els.forEach((e,i) => e.style.fontSize = (sizes[i] * 1.35) + 'px');
}"""


async def check_phone(browser, width):
    ctx = await browser.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                    viewport={"width": width, "height": 568 if width == 320 else 844},
                                    is_mobile=True, has_touch=True, reduced_motion="reduce")
    await ctx.route("**/*", sim.route)
    pg = await sim.open_page(ctx, EXTRA)
    pg.set_default_timeout(5000)
    await sim.until(pg, "w.tried && !!fc() && sfcT.k1.ready()")
    await pg.clock.run_for(750)

    async def fit(sel):
        if width == 320:
            await pg.evaluate(LARGE, sel)
        for b in await pg.locator(sel).all():
            if not await b.is_visible():
                continue
            ok = await b.evaluate("""e=>{
                const r=e.getBoundingClientRect();
                return r.left>=-1 && r.right<=innerWidth+1 && r.height>=44 &&
                       e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1;
            }""")
            sim.check(f"{width} {sel} fits", ok, await b.inner_text())

    async def tap(sel):
        await pg.locator(sel).tap()
        await pg.clock.run_for(600)

    async def go(tab):
        await pg.evaluate("k=>sfcT.home.go(k)", tab)
        await pg.clock.run_for(600)

    await pg.evaluate("net.status.alerts=500; w.loadAlerts()")
    await pg.clock.run_for(600)
    await tap("#nextDays .hdgo")
    notice = await pg.locator('[data-card="warn"]').inner_text()
    sim.check(f"{width} warnings above open wind", await pg.evaluate("""() => {
        const wind=document.querySelector('#hcb-wind'), warn=document.querySelector('#alertBox');
        return wind.offsetHeight>0 && warn.offsetHeight>0 && document.querySelector('#hpage').scrollTop===0 &&
               warn.getBoundingClientRect().bottom<=wind.getBoundingClientRect().top+1;
    }""") and "gale warning" in notice.lower() and "small craft advisory" in notice.lower()
          and "may apply" in notice.lower(), notice)
    sim.check(f"{width} prior successful update has Pacific date and time",
              await pg.evaluate("w.failed") and "Last successful update" in notice
              and "Dec 11" in notice and "12:15 PM PT" in notice, notice)
    await fit("#hch-warn, #hch-wind")
    await pg.evaluate("net.status.alerts=200; w.loadAlerts()")
    await pg.clock.run_for(600)
    sim.check("new success clears failure", not await pg.evaluate("w.failed") and
              "Update failed" not in await pg.locator('#hch-warn').inner_text())

    await go("map")
    await tap("#btnLayers")
    await tap('#btnAll')
    original = await pg.evaluate("sfcT.k1.view()")
    await tap('[data-preset="offshore"]')
    sim.check("view changed", await pg.evaluate("sfcT.k1.view()") != original)
    undo = pg.get_by_role("button", name="Undo", exact=True)
    sim.check(f"{width} Undo beside Quick views", await undo.count() == 1)
    if await undo.count():
        await fit("#quickUndo")
        await pg.evaluate("sfcT.layers.S.cross = true")
        await undo.tap()
        await pg.clock.run_for(600)
        sim.check("Undo restores layers only", await pg.evaluate("sfcT.k1.view()") == original
                  and await pg.evaluate("sfcT.layers.S.cross") and not await undo.count())
        await tap('[data-preset="rocks"]')
        rocks = await pg.evaluate("sfcT.k1.view()")
        await tap('[data-preset="chart"]')
        await undo.tap()
        sim.check("last quick view only", await pg.evaluate("sfcT.k1.view()") == rocks)
        await tap('[data-preset="offshore"]')
        await pg.evaluate("sfcT.layers.S.contrast = 1.7; sfcT.layers.apply()")
        sim.check("a later manual edit cannot be undone by mistake",
                  not await undo.count() and await pg.evaluate("sfcT.layers.S.contrast===1.7"))

    await pg.evaluate("sfcT.k1.entries()")
    await go("home")
    await tap('#tiles [data-go=log]')
    button = pg.locator(".hlthead button").filter(has_text="No position")
    sim.check(f"{width} No position is a filter", await button.count() > 0)
    if await button.count():
        await fit(".hlthead button")
        await button.first.tap()
        ids = await pg.locator(".hlrow").evaluate_all("els=>els.map(e=>e.dataset.id).sort()")
        sim.check("missing coordinates only, including a named catch", ids == ["named", "none"], ids)
        await tap("#hlogActive button")
        sim.check("filter clears", await pg.locator(".hlrow").count() == 3)
        await button.first.tap()
        await tap("#hlogClear")
        sim.check("Clear all restores all rows", await pg.locator(".hlrow").count() == 3)

    await go("groups")
    create = pg.get_by_role("button", name="New group", exact=True)
    sim.check(f"{width} exactly one New group", await create.count() == 1)
    await fit("#hgrpNewGroup")
    await tap("#hgrpNewGroup")
    sim.check("can still create a group", await pg.locator("#cwName").is_visible())
    await ctx.close()


async def main():
    assert urlsplit(sim.BASE).hostname in ("localhost", "127.0.0.1", "::1") and sim.BASE.endswith("/")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for width in (320, 390):
            await check_phone(browser, width)
        await browser.close()
    print(f"{sim.passed} passed, {len(sim.failed)} failed")
    if sim.failed:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
