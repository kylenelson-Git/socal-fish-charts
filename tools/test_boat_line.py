"""The line ahead of the boat (spec: "A line ahead of the boat"; Kyle, Dec 29, 2026, picked "Like Navionics").
Under way in Go To or while a track records, a thin red line runs from the boat's arrow to the edge of the map, the way the boat is moving.
It's gone when the boat stops, and whenever the position can't be trusted.
    python3 tools/run_gate.py --only test_boat_line.py"""
import asyncio, json, sys
from urllib.parse import urlsplit
from playwright.async_api import async_playwright
from test_boat_arrow import DATA, ICON, INIT, LAT, LON, NOW   # the same made-up water and the GPS a test drives

BLOCKED = """(() => { const g = navigator.geolocation, was = g.watchPosition, bad = []; g.watchPosition = (a, b, c) => { bad.push(b); return was(a, b, c); }; window.blocked = () => bad.forEach(b => b && b({ code: 1 })); })();"""   # location turned off
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
# What is really painted: each red line's own points on the screen after Leaflet has cut it to the map, where the first one is, its angle, and whether the far end is past the map's edge
LINE = """() => { const m = sfcT.map, S = m.getSize(), all = [], old = []; m.eachLayer(l => { if (l.getLatLngs && l.options.pane === 'trk') all.push(l); });
  const red = all.filter(l => l.options.color === '#e8112d'), boat = document.querySelector('.boat'), b = boat && boat.getBoundingClientRect(), c = m.getContainer().getBoundingClientRect();
  if (!red.length) return { n: 0, white: all.filter(l => l.options.color === '#fff').length };
  const l = red[0], pts = (l._parts || []).flat().map(p => m.layerPointToContainerPoint(p)), ll = l.getLatLngs().map(q => m.latLngToContainerPoint(q)), a = ll[0], z = ll[ll.length - 1], e = pts[pts.length - 1];
  return { n: red.length, white: all.filter(l => l.options.color === '#fff').length, shown: pts.length > 1, deg: Math.round(Math.atan2(z.x - a.x, a.y - z.y) * 180 / Math.PI + 360) % 360, off: Math.hypot(a.x + c.left - b.left - b.width / 2, a.y + c.top - b.top - b.height / 2),
    past: z.x < 0 || z.y < 0 || z.x > S.x || z.y > S.y, painted: !!e && (e.x <= 0 || e.y <= 0 || e.x >= S.x || e.y >= S.y), solid: !l.options.dashArray, weight: l.options.weight, tap: !!l.options.interactive }; }"""


async def main():
    fails, passes = [], 0
    def check(name, ok, info=None):
        nonlocal passes
        if ok: passes += 1; print(f"PASS {name}", flush=True)
        else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:600]}", flush=True)
    async with async_playwright() as pw:
        b = await pw.chromium.launch(args=["--disable-background-networking"])

        async def page():
            ctx = await b.new_context(service_workers="block", is_mobile=True, has_touch=True, viewport={"width": 390, "height": 844}, device_scale_factor=2, timezone_id="America/Los_Angeles", reduced_motion="reduce")
            async def serve(route):
                url = route.request.url
                if not url.startswith(BASE): return await route.abort()
                path = urlsplit(url).path.lstrip("/")
                if path.startswith("data/"):
                    key = path[5:].removesuffix(".json"); return await (route.fulfill(json=DATA[key]) if key in DATA else route.abort())
                await (route.continue_() if not path.startswith("tiles/") else route.abort())
            await ctx.route("**/*", serve); await ctx.route_web_socket("**/*", lambda ws: ws.close()); await ctx.add_init_script(INIT + BLOCKED)
            p = await ctx.new_page(); p.set_default_timeout(9000); errs = []; p.on("pageerror", lambda e: errs.append(str(e)[:200]))
            await p.clock.install(time=NOW); await p.goto(BASE + "index.html#map", wait_until="domcontentloaded")
            await p.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000); await until(p, "!!window.sfcT?.map"); return ctx, p, errs
        async def until(p, js):
            for _ in range(90):
                if await p.evaluate(f"() => !!({js})"): return
                await p.wait_for_timeout(100)
            raise TimeoutError(js)
        async def fix(p, speed=0, heading=None, acc=6, north=0, age=0):   # speed in knots
            await p.evaluate("a => deliver(...a)", [dict(latitude=LAT + north / 111200, longitude=LON, speed=None if speed is None else speed / 1.94384, heading=heading, accuracy=acc), age])
        async def goto(p):
            await p.evaluate("sfcT.map.fire('click',{latlng:L.latLng(33.4115,-117.692)});0"); await p.locator("#goIt").tap(); await p.wait_for_selector("#navbar"); await until(p, "watchCount() > 0")
        async def track(p):
            n = await p.evaluate("watchCount()"); await p.locator("#btnLayers").tap(); await p.locator("#btnTrack").tap(); await p.wait_for_selector("#recPill"); await until(p, f"watchCount() > {n}")
        async def end(p):
            await p.locator("#navEnd").tap(); await p.wait_for_selector("#navAskDo"); await p.clock.fast_forward(600); await p.locator("#navAskDo").tap(); await p.wait_for_selector("#navbar", state="hidden")
        async def on(p, name, deg):
            s, i = await p.evaluate(LINE), await p.evaluate(ICON)
            check(name, s["n"] == 1 and s["shown"] and s["deg"] == deg == i["degrees"] and s["off"] < 1.5 and s["past"] and s["painted"], [s, i])
            return s
        async def gone(p, name):
            s = await p.evaluate(LINE); check(name, s["n"] == 0 and s["white"] == 0, s)
        async def back(p, name):   # each cause is tried from a line that shows
            await p.clock.fast_forward(1100); await fix(p, 8, 90); await on(p, name, 90)

        async def steering():
            ctx, p, errs = await page()
            await goto(p)
            await p.locator("#navDashBtn").tap()
            async def sample(lat,kn,deg):
                await p.clock.fast_forward(2000)
                await p.evaluate('c => deliver(c)',dict(latitude=lat,longitude=-117.692,accuracy=6,speed=None if kn is None else kn/1.94384,heading=deg))
                return await p.evaluate("""() => {
                  const q = s=>document.querySelector(s);
                  return {turn:q('.nd-big').textContent,tiles:[...document.querySelectorAll('.nd-grid b')].map(e=>e.textContent),eta:q('#navNums .nb:last-child b').textContent,
                          warning:q('.nd-msg').checkVisibility() ? q('.nd-msg').innerText : '', more:q('.nd-more').textContent, from:JSON.parse(localStorage['sfc.navTo']).from,
                          toast:q('#toast').hidden ? '' : q('#toast').textContent};
                }""")
            dest=33.4115
            s=await sample(dest+.05,12,120)
            check('closing_speed_6kn_not_boat_speed_12kn',s['tiles'][4]=='30' and '30 min' in s['eta'] and 'right' in s['turn'],s)
            for i,(lat,kn,head) in enumerate([(dest,73,100),(dest+.04,80,110)]):
                # The position is reachable, but 73 and 80 knots are still spikes.
                await p.clock.fast_forward(240000)
                s=await sample(lat,kn,head)
                check(f'jump_{i}_reject_guidance',s['turn']=='—' and 'Rough GPS' in s['warning'] and 'Current' not in s['more'] and all(s['tiles'][n]=='—' for n in [0,2,4,5,6,7,8]) and s['eta']=='—' and 'You’re at' not in s['toast'],s)
                await gone(p,f'jump_{i}_no_line')
            s=await sample(dest+.05,12,120)
            check('turn_recovers_after_spikes',s['tiles'][4]=='30' and 'right' in s['turn'],s)
            # Both positions are impossible from the last accepted fix. A return to
            # that fix is real recovery, not a second jump from the rejected point.
            for i,lat in enumerate([dest,dest+.01]):
                s=await sample(lat,None,None)
                check(f'inferred_jump_{i}',s['turn']=='—' and s['tiles'][4]=='—' and s['eta']=='—' and 'You’re at' not in s['toast'],s)
                check(f'jump_{i}_visibly_lost', 'GPS lost' in s['warning'], s)
            s=await sample(dest+.05,None,None)
            check('back_at_accepted_point', not s['warning'] and s['turn']=='Steer 180°T' and s['eta']!='—',s)
            await p.clock.fast_forward(120000)
            s=await sample(dest+.05+1852/111195,12,180)
            check('one_nm_after_two_minutes',not s['warning'] and s['tiles'][3]=='4.00' and s['turn']=='On course',s)
            await p.clock.fast_forward(300000)  # travel the remaining four miles before arriving
            await p.evaluate("sfcT.say('Test notice', 0)")
            s=await sample(dest,0,None)
            check('arrival_preserves_pending_notice',s['toast']=='Test notice',s)
            await p.evaluate("sfcT.say('Test warning', 8000, 'saveError')")
            s=await sample(dest,0,None)
            check('arrival_preserves_save_warning',s['toast']=='Test warning',s)
            await p.clock.fast_forward(9000)
            await end(p)
            await goto(p)
            s=await sample(dest,0,None)
            check('confirmed_arrival', 'You’re at' in s['toast'],s)
            await end(p)
            check('end_clears_arrival',await p.locator('#toast').is_hidden())
            check('steering_page_clean', not errs, errs)
            await ctx.close()

        async def instruments(p):
            return await p.evaluate("""() => {
              const q = s => document.querySelector(s);
              return {dash:q('.nd-big').textContent, course:q('.nd-grid b').textContent,
                      warning:q('.nd-msg').checkVisibility() ? q('.nd-msg').textContent : '', compact:q('#navSub').textContent,
                      eta:q('#navNums .nb:last-child b').textContent,
                      toast:q('#toast').hidden ? '' : q('#toast').textContent};
            }""")

        async def headings():
            ctx, p, errs = await page()
            await goto(p)
            await p.locator("#navDashBtn").tap()
            # Bare first fix, then stationary repeats so no direction can be inferred.
            for h in ('-1', '360', 'Infinity', '0'):
                await p.clock.fast_forward(2000)
                await p.evaluate("""h => deliver({latitude:33.4, longitude:-117.692, accuracy:6, speed:5, heading:Number(h)})""", h)
                s = await instruments(p)
                if h == '0':
                    check('north_is_valid', s['dash']=='On course' and 'On course' in s['compact'], s)
                else:
                    check(f'dash_unknown_heading_{h}', s['course']=='—' and s['dash'].startswith('Steer '), s)
                    check(f'compact_unknown_heading_{h}', s['eta']=='—' and 'course' not in s['compact'] and 'Steer' not in s['compact'], s)
            check('headings_clean', not errs, errs)
            await ctx.close()

        async def replay():
            # Replaying a bad measurement with a plausible speed cannot announce arrival.
            for track_first in (True, False):
                ctx, p, errs = await page()
                if track_first:
                    await track(p)
                await goto(p)
                if not track_first:
                    await track(p)
                await p.locator("#navDashBtn").tap()
                await p.clock.fast_forward(9000)
                await p.evaluate("""() => {
                  window.point = (meters, speed, heading, timestamp = Date.now()) => {
                    const coords = {latitude:33.4115+(meters-400)/111200, longitude:-117.692, accuracy:6, speed, heading};
                    for (const i of [0,1]) oneFix(i, {coords, timestamp});
                    return timestamp;
                  };
                  point(0,5,0);
                }""")
                # Isolate the reported speed spike from a position jump.
                await p.clock.fast_forward(9000)
                stamp = await p.evaluate("point(230,48,90)")
                await p.clock.fast_forward(500)
                await p.evaluate("t => point(230,5,0,t)", stamp)
                s = await instruments(p)
                check(f'dash_spike_tie_{track_first}', s['dash']=='—' and 'Rough GPS' in s['warning'], s)
                check(f'compact_spike_tie_{track_first}', s['eta']=='—' and 'Rough GPS' in s['compact'] and 'You’re at' not in s['toast'], s)
                red = await p.evaluate(LINE)
                # The recorded track still has its own white casing.
                check(f'no_line_on_replay_{track_first}', red['n']==0 and red['white']==1, red)
                await p.clock.fast_forward(3000)
                await p.evaluate("point(30,5,0)")
                s = await instruments(p)
                check(f'new_fix_recovers_{track_first}', s['dash']=='On course' and 'On course' in s['compact'], s)
                await p.clock.fast_forward(40000)
                await p.evaluate("point(230,5,0)")
                s = await instruments(p)
                check(f'new_fix_arrives_{track_first}', s['eta']=='Here' and 'You’re at' in s['toast'], s)
                check(f'replay_clean_{track_first}', not errs, errs)
                await ctx.close()

        async def origin():
            ctx,p,errs=await page()
            await goto(p)
            await fix(p,84,35,north=5000)
            get_from="() => JSON.parse(localStorage['sfc.navTo']).from"
            start=await p.evaluate(get_from)
            check('spike_cannot_start_course',start is None,start)
            await p.clock.fast_forward(2000)
            await fix(p,6,120)
            start=await p.evaluate(get_from)
            check('first_reliable_position_starts_course',start==[LAT,LON],start)
            await p.clock.fast_forward(2000)
            await fix(p,93,35,north=5000)
            await p.clock.fast_forward(2000)
            await fix(p,6,None,north=50)
            check('no_heading_inferred_from_spike', 'Steer' not in await p.inner_text('#navSub') and 'course ' not in await p.inner_text('#navSub'),await p.inner_text('#navSub'))
            await p.clock.fast_forward(2000)
            await fix(p,6,120)
            await p.clock.fast_forward(2000)
            await fix(p,93,35,north=5000)
            await end(p)
            await goto(p)
            start=await p.evaluate(get_from)
            check('jump_not_reused_as_new_trip_start',not start or start==[LAT,LON],start)
            await p.clock.fast_forward(2000)
            await fix(p,84,35,north=50)
            await p.clock.fast_forward(2000)
            await fix(p,6,None)
            await gone(p, 'no_projected_course_from_spike')
            check('origin_page_clean', not errs, errs)
            await ctx.close()

        async def shared_origin():
            # Both GPS consumers get the same jump. Neither delivery order
            # may put it in the cache used by a new course.
            for track_first in (True, False):
                ctx, p, errs = await page()
                if track_first:
                    await track(p)
                await goto(p)
                if not track_first:
                    await track(p)
                await fix(p, 8, 90)
                await p.clock.fast_forward(2000)
                await fix(p, None, None, north=5000)
                await end(p)
                await goto(p)
                start = await p.evaluate("JSON.parse(localStorage['sfc.navTo']).from")
                check(f'shared_jump_track_first_{track_first}', not start or start == [LAT, LON], start)
                check(f'shared_jump_clean_{track_first}', not errs, errs)
                await ctx.close()

        async def goes():
            ctx, p, errs = await page(); await goto(p); await gone(p, "nothing_before_the_first_position")
            await fix(p); await gone(p, "stopped_at_the_dock_no_line")
            await fix(p, 8, 250); s = await on(p, "under_way_it_shows_the_way_the_boat_moves", 250)
            check("thin_solid_red_with_a_white_edge_and_no_taps", s["n"] == 1 and s["solid"] and s["weight"] <= 3 and s["white"] == 1 and not s["tap"], s)
            frame = await p.evaluate("[sfcT.map.getZoom(), sfcT.map.getCenter().lat]")
            for deg in (10, 100, 190, 280): await p.clock.fast_forward(1100); await fix(p, 8, deg); await on(p, f"it_turns_with_the_arrow_{deg}", deg)
            check("it_never_moves_the_map", frame == await p.evaluate("[sfcT.map.getZoom(), sfcT.map.getCenter().lat]"), frame)
            for z in (6, 9, 11, 14, 17):
                await p.evaluate("a => { sfcT.map.stop().setView([a[0], a[1]], a[2], { animate: false }) }", [LAT, LON, z]); await p.clock.fast_forward(1100); await fix(p, 8, 250); await on(p, f"to_the_edge_of_the_map_at_zoom_{z}", 250)
            for z in (13, 8):   # zooming alone, with no new position after it
                await p.evaluate("a => { sfcT.map.stop().setView([a[0], a[1]], a[2], { animate: false }) }", [LAT, LON, z]); await on(p, f"zooming_to_{z}_keeps_it_whole", 250)
            order = await p.evaluate("""() => { const at = c => { let n = null; sfcT.map.eachLayer(l => { if (l.getLatLngs && l.options.pane === 'trk' && l.options.color === c) n = l; }); return n; }, e = at('#e8112d')?.getElement(), k = at('#ff00c8')?.getElement(); return !!(e && k && (e.compareDocumentPosition(k) & 4)); }""")
            check("the_pink_course_stays_on_top", order, order)
            await p.locator("#navFull").tap(); await on(p, "it_stays_with_the_panel_hidden", 250); await p.locator("#navBack").tap()
            await p.clock.fast_forward(1100); await fix(p); await gone(p, "stopped_it_goes_at_once")
            await fix(p, 1.8, 90); await gone(p, "1.8_knots_doesnt_bring_it"); await back(p, "8_knots_brings_it")
            await fix(p, 1.8, 90); await on(p, "slowing_to_1.8_keeps_it", 90); await fix(p, 1.4, 90); await gone(p, "1.4_knots_ends_it"); await fix(p, 1.8, 90); await gone(p, "then_1.8_doesnt_bring_it_back")
            await back(p, "before_the_end"); await end(p); await gone(p, "end_takes_it_away"); check("goes_no_page_errors", not errs, errs); await ctx.close()

        async def doubt():
            ctx, p, errs = await page(); await goto(p); await fix(p, 8, 90); await on(p, "a_good_position", 90)
            await p.clock.run_for(8000); await on(p, "8_seconds_without_a_position_keeps_it", 90); await p.clock.run_for(4000); await gone(p, "12_seconds_without_one_ends_it"); await back(p, "a_new_position_brings_it_back")
            await p.evaluate("deliver(null)"); await gone(p, "gps_lost_ends_it"); await p.evaluate("replayFix(true)"); await gone(p, "an_old_position_handed_over_again_doesnt_bring_it"); await back(p, "gps_back")
            await fix(p, 8, 90, acc=150); await gone(p, "rough_gps_ends_it"); await back(p, "good_gps_again")
            await p.clock.fast_forward(1100); await fix(p, 8, None); await on(p, "no_direction_for_a_moment_keeps_it", 90)
            for _ in range(12): await p.clock.run_for(1000); await fix(p, 8, None)
            await gone(p, "no_direction_for_over_10_seconds_ends_it"); await back(p, "a_direction_again")
            await fix(p, 0, 270); await gone(p, "a_direction_at_no_speed_isnt_moving"); await fix(p, 65, 270); await gone(p, "nor_is_a_gps_jump")
            await back(p, "before_location_goes_off"); await p.evaluate("blocked()"); await gone(p, "location_off_ends_it"); check("doubt_no_page_errors", not errs, errs); await ctx.close()

        async def tracks():
            ctx, p, errs = await page(); await p.locator("#btnLocate").tap(); await until(p, "watchCount() === 1"); await fix(p, 8, 90); await gone(p, "no_line_from_the_locate_button_alone")
            await track(p); await fix(p, 8, 200); red = await p.evaluate(LINE); check("a_track_shows_it", red["n"] == 1 and red["deg"] == 200 and red["painted"], red)
            await goto(p); await p.clock.fast_forward(1100); await fix(p, 8, 210); red = await p.evaluate(LINE); check("a_track_and_go_to_share_one_line", red["n"] == 1 and red["deg"] == 210, red)
            await end(p); await p.clock.fast_forward(1100); await fix(p, 8, 220); red = await p.evaluate(LINE); check("go_to_ends_and_the_track_keeps_it", red["n"] == 1 and red["deg"] == 220, red)
            await p.locator("#recPill").tap(); await p.locator("#recPill.confirm").tap(); await p.wait_for_selector("#recPill", state="hidden"); red = await p.evaluate(LINE); check("the_track_ends_and_so_does_the_line", red["n"] == 0, red)
            check("tracks_no_page_errors", not errs, errs); await ctx.close()

        async def one_check():   # the track still hears the GPS and Go To doesn't: with no steering on the panel there's no line either
            ctx, p, errs = await page(); await track(p); await goto(p); await fix(p, 8, 90); red = await p.evaluate(LINE); check("both_hear_the_gps", red["n"] == 1, red)
            await p.evaluate("oneFix(1, null)"); await p.clock.fast_forward(1100)
            await p.evaluate("a => oneFix(0, { coords: a, timestamp: Date.now() })", dict(latitude=LAT, longitude=LON, speed=5, heading=90, accuracy=6))
            red, say, i = await p.evaluate(LINE), await p.inner_text("#navSub"), await p.evaluate(ICON); check("no_line_while_go_to_waits_for_gps", red["n"] == 0 and "GPS lost. Wait for a current position before using these numbers." in say and i["cog"] == "90", [red, say, i])
            await p.clock.fast_forward(1100); await fix(p, 8, 90); red = await p.evaluate(LINE); check("the_line_and_the_steering_come_back_together", red["n"] == 1 and "Waiting" not in await p.inner_text("#navSub") and "GPS lost" not in await p.inner_text("#navSub"), red)
            check("one_check_no_page_errors", not errs, errs); await ctx.close()

        async def bare():   # a phone that gives neither speed nor direction: the way is worked out between positions, and the line doesn't blink in between
            ctx, p, errs = await page(); await goto(p); seen = []
            for i in range(40):
                await p.clock.run_for(1000); await fix(p, None, None, north=i * 4)   # about 8 knots north
                if i >= 12: seen.append((await p.evaluate(LINE))["n"])
            check("without_speed_or_direction_it_doesnt_blink", all(n == 1 for n in seen), seen); await on(p, "and_it_points_north", 0)
            for i in range(14): await p.clock.run_for(1000); await fix(p, None, None, north=156)
            await gone(p, "and_goes_when_the_boat_stops"); check("bare_no_page_errors", not errs, errs); await ctx.close()

        async def last_seen():   # opened again: the boat is only where it was last seen
            ctx, p, errs = await page(); await track(p); await fix(p, 8, 90); await p.locator("#recPill").tap(); await p.locator("#recPill.confirm").tap(); await p.wait_for_selector("#recPill", state="hidden")
            await track(p); s = await p.evaluate(LINE); check("a_last_seen_position_has_no_line", s["n"] == 0 and (await p.evaluate(ICON))["count"] == 1, s); check("last_seen_no_page_errors", not errs, errs); await ctx.close()

        async def rough():
            ctx, p, errs = await page()
            await track(p); await back(p, 'track_moving')
            await p.clock.fast_forward(1100); await fix(p, 8, 90, acc=301)
            red = await p.evaluate(LINE)
            # The recorded path keeps its own white casing. Only the projected pair goes.
            check("track_301m_hides_immediately", red["n"] == 0 and red["white"] == 1, red)
            await back(p, 'track_recovers')
            await p.clock.fast_forward(1100); await fix(p, 8, 90, acc=301, age=9000)
            await on(p, 'out_of_order_rough_ignored', 90)
            check('track_clean', not errs, errs); await ctx.close()
        async def delayed():
            ctx, p, errs = await page()
            await goto(p); await back(p, 'nav_moving')
            # Read the line in the same callback, before the next one-second boat repaint.
            red = await p.evaluate("a => { deliver(a, 120000); return (" + LINE + ")(); }",
                                   dict(latitude=LAT, longitude=LON, speed=8 / 1.94384, heading=90, accuracy=6))
            check("old_fix_on_panel", "2 minutes old" in await p.inner_text("#navSub"))
            check("old_nav_hides_immediately", red["n"] == 0 and red["white"] == 0, red)
            await back(p, 'nav_recovers')
            check('nav_clean', not errs, errs); await ctx.close()

        async def run(f):
            try: await f()
            except Exception as e: check(f"{f.__name__}_ran", False, str(e)[:500])
        # Eight simultaneous page loads can use up the navigation timeout before the first GPS fix.
        for case in (goes, doubt, tracks, one_check, bare, last_seen, rough, delayed, steering, origin, shared_origin, headings, replay):
            await run(case)
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed"); print("\n".join(fails)); return bool(fails)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
