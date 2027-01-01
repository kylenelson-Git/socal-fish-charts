"""The Weather Service's list of active warnings: the whole list, a part of it, or an older copy (Dec 23, 2026, seen live: both active warnings
were updates of earlier ones, and Home and Plan said "Couldn't check warnings"). A whole list counts as checked whatever its messages are; a part or an
older copy never clears a warning. The rules one by one: tools/check_alert_updates.cjs (run by test_warning_timing.py).
    python3 tools/run_gate.py --only test_warning_list.py"""
import asyncio, datetime, json, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # Friday Dec 11, 12:15 PM in San Diego
H = datetime.timedelta(hours=1); IN, OFF = "PZZ740", "PZZ745"; SENDER = "w-nws.webmaster@noaa.gov"
GALE, SCA, STORM = "Gale Warning", "Small Craft Advisory", "Storm Warning"
def ago(hours): return (FIX - hours * H).isoformat()
def warning(id, event, zone, hours, kind="Alert", of=None):
    """As the service sends it, `hours` ago. An update or a cancellation names the earlier message (`of`), or one this phone never saw."""
    p = {"id": id, "event": event, "headline": "test", "description": "* WHAT...West winds 25 to 35 kt.", "geocode": {"UGC": [zone]}, "sender": SENDER, "sent": ago(hours), "messageType": kind,
         "status": "Actual", "severity": "Moderate", "certainty": "Likely", "urgency": "Expected", "onset": ago(hours), "expires": ago(-6), "ends": ago(-30), "references": []}
    if kind != "Alert":
        o = of["properties"] if of else {"id": id + ":earlier", "sent": ago(hours + 8)}; p["references"] = [{"identifier": o["id"], "sender": SENDER, "sent": o["sent"]}]
    return {"properties": p}
def reply(*alerts, updated=0.02, **more): return {"type": "FeatureCollection", "title": "Current watches, warnings, and advisories", "updated": ago(updated), "features": list(alerts), **more}
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900]}", flush=True)
TOLD = """(() => { const a = JSON.parse(localStorage.getItem('sfc.alerts') || '{}'), b = document.querySelector('#alertBox'), c = document.querySelector('#warnChip');
  return { at: a.at, home: c.hidden ? '' : c.innerText.replace(/\\s+/g, ' ').trim(), plan: b.hidden ? '' : b.textContent.replace(/\\s+/g, ' ').trim(), names: (a.list || []).map(x => x.event).sort() }; })()"""
UNREAD = r"couldn’t|not checked|Incomplete|No answer|Last known"
def full(g): return g["at"] and not re.search(UNREAD, g["home"] + g["plan"], re.I)

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(first, init=""):
            box = {"reply": first}
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', '\"9.9.9\"'); localStorage.setItem('sfc.state', '{\"port\":2}');" + init)
            pg = await ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200])); await pg.clock.set_fixed_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort()); await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(status=200, content_type='application/geo+json', headers={'Access-Control-Allow-Origin': '*'}, body=json.dumps(box["reply"])))
            # Home draws just after the first reply is stored. Even a clear list draws the
            # hidden chip. The old phone fixture has no 'seen' until the new reply arrives.
            await pg.add_init_script("""new MutationObserver((changes, observer) => {
                if (!changes.some(m => m.target.id === 'warnChip')) return;
                if (!Number.isFinite(JSON.parse(localStorage.getItem('sfc.alerts') || '{}').seen)) return;
                observer.disconnect(); document.documentElement.dataset.warningsDrawn = '1';
            }).observe(document, {subtree: true, attributeFilter: ['hidden', 'aria-label']});""")
            await pg.goto(BASE + "index.html"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_selector("html[data-warnings-drawn]", state="attached", timeout=20000)
            await pg.wait_for_timeout(700)   # and the rest of the opening
            async def again(new):   # the refresh button, once the answer is in
                box["reply"] = new
                async with pg.expect_response("https://api.weather.gov/alerts/active*", timeout=20000): await pg.evaluate("document.querySelector('[data-refresh]').click()")
                # An alert can arrive before the rest of Refresh. A tap while it spins joins the old request.
                await pg.wait_for_selector("[data-refresh].spin", state="detached", timeout=20000)
                await pg.wait_for_timeout(700)   # Home draws a moment after the answer (drawSoon in home.js)
                return await pg.evaluate(TOLD)
            return ctx, errs, again, await pg.evaluate(TOLD)
        near = warning("n", SCA, IN, 4, "Update"); far = [warning("f1", SCA, "PZZ655", 5, "Update"), warning("f2", SCA, "PZZ650", 5, "Update")]; gale = warning("g", GALE, OFF, 0.5)

        # A fresh phone must not infer an all-clear from an empty list with no update time.
        for name, flags in (("undated_empty", {}), ("undated_empty_marked_complete", {"complete": True})):
            first = reply(**flags)
            del first["updated"]
            ctx, errs, again, g = await phone(first)
            check(name + "_unverified", not g["at"] and not g["names"] and "couldn’t" in g["home"].lower()
                  and "Incomplete" in g["plan"] and "No answer" not in g["plan"] and not errs, [g, errs])
            g = await again(reply())
            check(name + "_dated_answer_settles_it", full(g) and not g["home"] and not errs, [g, errs])
            await ctx.close()

        # The south row stays visible if it extends either end or changes certainty or increases the warning level.
        def outer_pair(tag, **changes):
            la = warning("la-" + tag, GALE, "PZZ676", 0.5)
            south = warning("sd-" + tag, GALE, OFF, 0.5)
            south["properties"].update(changes)
            return reply(la, south)
        ctx, errs, again, g = await phone(outer_pair("same"), "localStorage.setItem('sfc.state', '{\"port\":0}');")
        check("same_offshore_timeline_once", full(g) and g["home"].count(GALE) == 1 and "Gale Warning now" in g["home"]
              and "Times vary by area" not in g["home"] and "Outer waters, Santa Cruz Island" in g["plan"]
              and "10 to 60 nm off San Diego County" in g["plan"] and not errs, [g, errs])
        for tag, change in (("later_end", dict(ends=ago(-35))), ("earlier_start", dict(onset=ago(0.75))),
                            ("different_certainty", dict(certainty="Possible")), ("different_event", dict(event=STORM))):
            g = await again(outer_pair(tag, **change))
            mark = {"different_event": STORM, "different_certainty": "May apply"}.get(tag, "Times vary by area")
            check(tag + "_keeps_the_difference", GALE in g["home"] and mark in g["home"]
                  and "Outer waters" in g["plan"] and "10 to 60 nm" in g["plan"] and not errs, [g, errs])
        await ctx.close()

        # A future bulletin stays visible but cannot date an otherwise undated first check.
        future = warning("future", GALE, IN, 1)
        future["properties"]["onset"] = ago(-2)
        first = reply(future)
        del first["updated"]
        ctx, errs, again, g = await phone(first)
        check("undated_future_unverified", not g["at"] and GALE in g["home"] and GALE in g["plan"] and not errs, [g, errs])
        await ctx.close()

        # The main row may cover a southern one only for its whole interval, at equal certainty.
        for tag, land, main_event, south_event, age, end, hide in (
            ("near_stronger", True, STORM, GALE, 1, 18, True),
            ("off_equal", False, GALE, GALE, 1, 18, True),
            ("off_stronger", False, GALE, SCA, 1, 18, True),
            ("earlier_start", False, STORM, GALE, 4, 18, False),
            ("later_end", True, STORM, GALE, 1, 35, False),
            ("stronger_south", True, GALE, STORM, 1, 18, False),
        ):
            primary = warning("main", main_event, "PZZ655" if land else "PZZ676", 2)
            south = warning("south", south_event, IN if land else OFF, age)
            south["properties"]["ends"] = ago(-end)
            ctx, errs, again, g = await phone(reply(primary, south), "localStorage.setItem('sfc.state', '{\"port\":0}');")
            check("coverage_" + tag, full(g) and main_event in g["home"] and south_event in g["home"]
                  and g["home"].count(main_event) == 1
                  and ("Inner waters" if land else "Outer waters") in g["plan"]
                  and ("Inside 10 nm" if land else "10 to 60 nm") in g["plan"]
                  and main_event in g["plan"] and south_event in g["plan"] and not errs, [g, errs])
            await ctx.close()

        # An undated message that has already ended leaves no active bulletin to rely on.
        for tag, expiry in (("later", -2), ("past", 0.5)):
            ended = warning("ended", GALE, IN, 4)
            ended["properties"].update(ends=ago(1), expires=ago(expiry))
            first = reply(ended)
            del first["updated"]
            ctx, errs, again, g = await phone(first)
            check(f"undated_ended_{tag}_unverified", not g["at"] and not g["names"] and "couldn’t" in g["home"].lower()
                  and "Incomplete" in g["plan"] and not errs, [g, errs])
            await ctx.close()
        active = reply(gale)
        del active["updated"]
        ctx, errs, again, g = await phone(active)
        check("undated_active_still_warns", full(g) and GALE in g["home"] and GALE in g["plan"] and not errs, [g, errs])
        await ctx.close()

        # Repeating a bulletin on one side must not change the comparison between the two timelines.
        for repeat in ("same", "other"):
            first = reply(warning("same", GALE, "PZZ676", 0.5), warning(repeat, GALE, "PZZ676", 0.5), gale)
            ctx, errs, again, g = await phone(first, "localStorage.setItem('sfc.state', '{\"port\":0}');")
            check(f"offshore_repeated_{repeat}_id", full(g) and g["home"].count(GALE) == 1 and "Gale Warning now" in g["home"]
                  and "Outer waters" in g["plan"] and "10 to 60 nm" in g["plan"] and not errs, [g, errs])
            await ctx.close()

        # A standalone southern nearshore warning, and a bulletin crossing the two forecast offices.
        for port in (0, 11, 9, 10, 8, 2):
            init = f"localStorage.setItem('sfc.state', '{json.dumps(dict(port=port))}');"
            ctx, errs, again, _ = await phone(reply(warning("south-inner", GALE, IN, 0.5)), init)
            pg = ctx.pages[0]
            await pg.wait_for_function("() => (JSON.parse(localStorage.getItem('sfc.alerts') || '{}').list?.length === 1)", timeout=20000)
            g = await pg.evaluate(TOLD)
            stamp = await pg.locator("#stamp").get_attribute("aria-label") or ""
            expect = port in (0, 11, 2)
            check(f"south_near_{port}", full(g) and g["names"] == [GALE] and not errs and
                  (GALE in g["home"]) == ("Inside 10 nm" in g["plan"]) == ("gale warning" in stamp.lower()) == expect
                  and (not expect or "offshore" not in stamp.lower())
                  and (port not in (0, 11) or g["home"].count(GALE) == 1), [g, stamp, errs])
            if port in (0, 11, 9, 10):
                both = warning("crossing", GALE, "PZZ655", 0.25)
                both["properties"]["geocode"]["UGC"].append(OFF)
                g = await again(reply(both))
                await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
                card = pg.locator("#hpage [data-card=warn] .hcsum")
                await card.wait_for(state="visible", timeout=20000)
                summary = await card.inner_text()
                check(f"mixed_waters_{port}", full(g) and "Inshore and offshore waters" in summary
                      and "Inner waters" in g["plan"] and "10 to 60 nm" in g["plan"] and not errs, [summary, g, errs])
            await ctx.close()

        # A San Diego outer-waters warning alone. Redondo shares the same forecast
        # pair as the four affected ports, but should not pick up this warning.
        for port in (0, 11, 9, 10, 2, 5, 8):
            extra = port in (0, 11, 9, 10)
            expect = extra or port == 2
            ctx, errs, again, _ = await phone(reply(gale), f"localStorage.setItem('sfc.state', '{json.dumps(dict(port=port))}');")
            pg = ctx.pages[0]
            await pg.wait_for_function("() => (JSON.parse(localStorage.getItem('sfc.alerts') || '{}').list?.length === 1)", timeout=20000)
            await pg.evaluate("new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(() => ok())))")
            g = await pg.evaluate(TOLD)
            info = await pg.evaluate("""() => {
              const chip = document.querySelector('#warnChip'), stamp = document.querySelector('#stamp');
              return {saved: JSON.parse(localStorage.getItem('sfc.homeWaters')), chip: chip.checkVisibility(),
                label: /gale warning/i.test(stamp.textContent), said: chip.getAttribute('aria-label') || ''};
            }""")
            saved = info["saved"]
            check(f"outer_{port}_received", g["at"] and g["names"] == [GALE] and saved["port"] == port
                  and (not extra or saved["z"] == ["PZZ655", "PZZ676"]) and not errs, [g, info, errs])
            check(f"outer_{port}_home_and_map", info["chip"] == info["label"] == (GALE in g["home"]) == expect
                  and (not extra or "10 to 60 nm off San Diego County" in g["plan"]), [g, info])
            check(f"outer_{port}_details", (GALE in g["plan"]) == expect == ("10 to 60 nm off San Diego County" in g["plan"]), g)
            if port == 0:
                # The southern gale must not take over another zone's timeline.
                g = await again(reply(gale, warning("la", SCA, "PZZ676", 1), warning("coast", STORM, "PZZ655", 2)))
                check("three_distinct_warnings", g["home"].startswith(STORM + " now, until ") and all(event + " now" in g["home"] for event in (GALE, SCA))
                      and all(re.search(event + " Fri, Dec 11, [^·]+ · Scheduled to end [^·]+ PT · NWS severity · Moderate " + place, g["plan"]) for event, place in
                              ((GALE, "10 to 60 nm off San Diego County"), (SCA, "Outer waters"), (STORM, "Inner waters"))) and not errs, [g, errs])
            await ctx.close()

        # ---- the first check on a phone
        for name, r, says in (("all_updates_in_other_waters", reply(*far), ""), ("all_updates_here_too", reply(near, *far), SCA), ("updates_and_a_new_warning", reply(near, gale), GALE), ("an_empty_list", reply(), "")):
            ctx, errs, again, g = await phone(r)
            check(f"{name}: a_whole_list_counts_as_checked", full(g) and (says in g["home"] if says else not g["home"]) and not errs, g); await ctx.close()
        undated = reply(*far); del undated["updated"]
        for name, r in (("another_page_follows", reply(*far, pagination={"next": "https://api.weather.gov/alerts/active?cursor=x"})), ("marked_partial_with_a_new_warning", reply(gale, partial=True)),
                        ("marked_incomplete_and_empty", reply(complete=False)), ("updates_with_no_time_on_the_list", undated)):
            ctx, errs, again, g = await phone(r)
            check(f"{name}: a_part_of_the_list_says_not_checked", not g["at"] and "couldn’t" in g["home"].lower() and "couldn’t be checked" in g["plan"], g)
            check(f"{name}: and_never_that_the_service_didnt_answer", "Incomplete" in g["plan"] and "No answer" not in g["plan"], g["plan"]); await ctx.close()

        # ---- after a good check with a gale in it
        for name, new, left, state in (
                ("a_cancelled_warning_goes", reply(warning("c", GALE, OFF, 0.1, "Cancel", gale)), [], "checked"),
                ("an_updated_warning_is_replaced", reply(warning("u", STORM, OFF, 0.1, "Update", gale)), [STORM], "checked"),
                ("a_whole_list_of_updates_without_it_ends_it", reply(near), [SCA], "checked"),
                ("a_part_of_the_list_leaves_it", reply(near, partial=True), [GALE, SCA], "last known"),
                ("an_older_copy_changes_nothing", reply(near, updated=0.3), [GALE], "as it was"),
                ("nor_does_an_empty_older_copy", reply(updated=0.3), [GALE], "as it was")):
            ctx, errs, again, first = await phone(reply(gale, updated=0.05)); g = await again(new)
            ok = full(first) and GALE in first["home"] and g["names"] == left and (GALE in g["home"]) == (GALE in left) and not errs
            check(f"{name}: {state}", ok and (full(g) if state != "last known" else "Last known" in g["home"] and "not checked since" in g["plan"]), [first, g])
            g = await again(new); check(f"{name}: and_the_next_answer_agrees", g["names"] == left and bool(full(g)) == (state != "last known"), g)
            if state != "checked":
                g = await again(reply(near, updated=0.01)); check(f"{name}: a_newer_whole_list_settles_it", full(g) and g["names"] == [SCA], g)
            await ctx.close()

        # ---- a phone with the last version's memory: called partial, with no note of how new its list was
        old = {"schema": 2, "at": 0, "damaged": False, "partial": True, "history": [], "list": [{"id": "g", "event": GALE, "severity": "Moderate", "limitedArea": False, "zones": [OFF], "rank": 3, "certainty": "Likely", "what": "",
               "sender": SENDER, **{k: round((FIX - h * H).timestamp() * 1000) for k, h in (("issued", 0.5), ("onset", 0.5), ("ends", -30), ("expires", -6))}}]}
        ctx, errs, again, g = await phone(reply(near, updated=1), init=f"if (!localStorage.getItem('sfc.alerts')) localStorage.setItem('sfc.alerts', {json.dumps(json.dumps(old))});")
        check("a_list_older_than_its_newest_warning_is_an_older_copy", GALE in g["names"] and GALE in g["home"] and not full(g), g)
        g = await again(reply(near)); check("and_the_first_whole_list_clears_the_old_notice", full(g) and g["names"] == [SCA] and not errs, g); await ctx.close(); await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
