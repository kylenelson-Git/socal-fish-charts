"""Home's Plan tile when a newer forecast is rougher than the open plan, and a plan from another harbor than Home's (requirement: the spec's "Tester faults found Dec 23, 2026", W1
and W2; the second review of Dec 24, 2026). The tile keeps every flag, says a rougher forecast with no number that could look calm, and every line of it can be read at 390 and 320 px.
On return the plan's own harbor is asked for too: one request more an hour. The phone is test_plan_newer_judged.py's.
    python3 tools/run_gate.py --only test_plan_newer_home.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_plan_newer_home.py)"""
import asyncio, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
import test_plan_old_forecast as T
from test_plan_old_forecast import FIX, H, check
from test_plan_newer_judged import NOW, Phone, line, news
SHOTS = os.environ.get('TEST_SHOTS', '')
NEWPORT = "() => { const s = document.querySelector('#planPort'), o = [...s.options].find(o => /Newport/.test(o.textContent)); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }"
CALMNUM = re.compile(r"\d+ (kn|ft)\b")


async def shot(f, name):
    if SHOTS: await f.pg.screenshot(path=f"{SHOTS}/{name}.png")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def s_home():   # Home keeps every flag, says a rougher forecast with no number, and every line can be read
            f = Phone(); f.kn, f.ft, f.mkn, f.mft = 6, 2, 28, 9; await f.open(b); await f.plan('2026-12-12'); f.kn = 12; await f.wake(FIX + 3 * H, 1800); l = await f.tile(); t = ' | '.join(x[0] for x in l)
            check("home_a_flag_stays_beside_the_news", l and l[0][0] == 'Rough conditions flagged' and NOW in t and not CALMNUM.search(t), l); check("home_every_line_of_it_is_readable", all(x[1] for x in l), l); await f.ctx.close()
            f = Phone(); f.kn, f.ft, f.mkn, f.mft = 25, 9, 7, 2; await f.open(b); await f.plan('2026-12-12'); f.mkn = 13; await f.wake(FIX + 3 * H, 1800); l = await f.tile(); t = ' | '.join(x[0] for x in l)
            check("home_a_harbor_flag_stays_when_the_stops_turn", l and l[0][0] == 'Rough conditions flagged' and NOW in t and not CALMNUM.search(t), l); await f.ctx.close()
            for w in (390, 320):
                f = await Phone().open(b, vp=(w, 844)); await f.plan('2026-12-12'); f.kn = f.mkn = 13; await f.wake(FIX + 3 * H, 1800); l = await f.tile(); await shot(f, f'plan2-rougher-{w}')
                check(f"home_{w}_only_a_rougher_forecast", [x[0] for x in l] == [NOW, 'Plan Sat: Halibut'] and all(x[1] for x in l), l)
                f.gale = True; await f.wake(FIX + 4.5 * H, 1800); l = await f.tile(); await shot(f, f'plan2-gale-{w}'); check(f"home_{w}_the_gale_leads_and_the_rest_is_readable", len(l) >= 3 and l[0][0] == 'Gale Warning' and l[1][0] == NOW and all(x[1] for x in l), l); await f.ctx.close()
                f = await Phone().open(b, vp=(w, 844)); await f.pg.evaluate(NEWPORT); await f.plan('2026-12-12'); f.mkn, f.mft = 28, 9; await f.wake(FIX + 3 * H, 1500); f.signal = False; await f.wake(FIX + 13 * H, 1500); l = await f.tile(); t = [x[0] for x in l]
                check(f"home_{w}_an_old_forecast_and_another_harbor_are_readable", any(re.match(r'Forecast \d+ hours old', x) for x in t) and any('From Newport' in x for x in t) and all(x[1] for x in l), l); await f.ctx.close()

        async def s_port():   # a plan from another harbor than Home's: its own forecast is loaded on return too
            f = Phone(); f.mkn = 7; await f.open(b); await f.pg.evaluate(NEWPORT); r = await f.plan('2026-12-12'); check("port_the_plan_is_from_newport", 'from Newport' in r['title'] and 'best bet' in r['title'], r['title']); f.kn = 30; f.asked.clear()
            await f.wake(FIX + .5 * H, 1500); check("port_nothing_is_asked_for_within_the_hour", f.n('/gridpoints/') == 0, f.asked); await f.wake(FIX + 3 * H, 2000); r = await f.look(); l = await f.tile()
            check("port_its_own_forecast_is_judged", news(r) and 'off the harbor, wind to 30 kn (was 6)' in line(r) and 'Best bet' not in ' '.join(x[0] for x in l), [r['title'], line(r), l]); check("port_one_request_more", f.n('/gridpoints/') == 2 and f.n('/points/') == 0, f.asked); check("port_no_errors", not f.errs, f.errs); await f.ctx.close()
            f = await Phone().open(b); await f.plan('2026-12-12'); f.asked.clear(); await f.wake(FIX + 3 * H, 1800); check("port_and_none_more_from_homes_own", f.n('/gridpoints/') == 1, f.asked); await f.ctx.close()

        only = sys.argv[2:3]
        for name, job in (('home', s_home), ('port', s_port)):
            if only and name not in only: continue
            try: await job()
            except Exception as e: check(f"{name}_ran_to_the_end", False, repr(e))
        await b.close()
    print(f"{T.passes} passed, {len(T.fails)} failed" + (f": {T.fails}" if T.fails else "")); sys.exit(1 if T.fails else 0)
if __name__ == '__main__': asyncio.run(main())
