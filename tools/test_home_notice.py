"""Home warning summaries. Local browser, invented notices, no network."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from playwright.async_api import async_playwright
from test_more_warning_order import DATA, open_home, errors, alert, IN, OFF

GALE = "Gale Warning"
CRAFT = "Small Craft Advisory"


async def early_warning_tap(br):
    rows = [alert("Tsunami Warning", -1, 4, OFF), alert(GALE, -2, 1, IN),
            alert(GALE, 3, 5, OFF), alert("Storm Warning", -1, 2, IN),
            alert(CRAFT, 1, 2, OFF), alert("Unfamiliar Marine Warning", 1, 4, IN)]
    for delay in (0, 80):
        ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                   viewport=dict(width=320, height=650), is_mobile=True, has_touch=True)
        await ctx.add_init_script("""
            window.hits = [];
            for (const type of ['pointerdown','click']) addEventListener(type, e => {
                if (e.isTrusted) hits.push([type, e.target.closest('#warnChip')?.id]);
            }, true);
        """)
        page = await open_home(ctx, rows)
        if delay:
            await page.wait_for_timeout(delay)
        box = await page.locator("#warnChip").bounding_box()
        await page.touchscreen.tap(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
        hits = await page.evaluate("hits")
        assert hits == [["pointerdown", "warnChip"], ["click", "warnChip"]], hits
        await page.wait_for_function("""() => document.body.dataset.sec === 'map' ||
            document.querySelector('#alertBox')?.offsetHeight""", timeout=3000)
        assert await page.locator("#alertBox").is_visible(), (delay, hits, await page.get_attribute("body", "data-sec"))
        assert await page.locator("#alertBox .al .when").count() == 6
        await ctx.close()


async def harbor_first(br):
    """No notice waits behind the harbor question: it moved the tiles just as the question was answered, and a tap opened the wrong one."""
    for checked in (True, False):   # a gale, and warnings that can't be checked
        ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles", viewport=dict(width=390, height=844))
        page = await open_home(ctx, [alert(GALE, -2, 1, IN)])
        # open_home's own script says a harbor was picked, or an old version that never asked; the two scripts can run in either order
        await page.add_init_script("""
            for (const k of ['sfc.portSet', 'sfc.ver', 'sfc.alerts']) localStorage.removeItem(k);
            const set = Storage.prototype.setItem;
            Storage.prototype.setItem = function(k, v) { if (!['sfc.portSet', 'sfc.ver', 'sfc.alerts'].includes(k) || document.body) set.call(this, k, v); };
        """)
        if not checked:
            await page.route("https://api.weather.gov/**", lambda route: route.abort())
        await page.reload(wait_until="domcontentloaded")
        await page.wait_for_function("() => document.body.dataset.ready === '1' && !document.querySelector('#ports').hidden")
        await page.wait_for_timeout(500)
        assert await page.locator("#warnChip").is_hidden(), (checked, "a notice behind the harbor question")
        await page.locator("#portList button").first.click()
        await page.wait_for_function("() => !document.querySelector('#warnChip').hidden")
        await ctx.close()


async def check(br):
    async def load(*rows):
        ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles")
        page = await open_home(ctx, list(rows))
        return ctx, page, page.locator("#warnChip")

    first = alert(GALE, 2, 6, IN)
    second = alert(GALE, 4, 9, OFF)
    first["properties"]["description"] = "* WHAT...Alpha seas.\n\n* WHERE...Harbor entrance."
    second["properties"]["description"] = "* WHAT...Bravo offshore."
    ctx, page, chip = await load(second, alert(CRAFT, -2, 2, OFF), first)
    names = await chip.locator("b").all_inner_texts()
    assert names == ["Gale Warning, Thu 12 PM to Thu 7 PM"], names
    sub = await chip.locator("small").inner_text()
    assert "Small Craft Advisory now" in sub and "Times vary by area" in sub, sub
    label = await chip.get_attribute("aria-label")
    assert names[0] in label and "Small Craft Advisory now" in label
    for width in (320, 390):
        await page.set_viewport_size(dict(width=width, height=760))
        for look in ("day", "night", "sun", "nv"):
            await page.evaluate("look => document.documentElement.dataset.sd = look", look)
            style = await page.add_style_tag(content="#warnChip b {font-size:34px!important} #warnChip small {font-size:30px!important}")
            assert await chip.evaluate("""el => el.getBoundingClientRect().right <= innerWidth &&
              [el,...el.querySelectorAll('.ht, b, small')].every(x =>
                x.scrollWidth <= x.clientWidth+1 && x.scrollHeight <= x.clientHeight+1)"""), (width, look)
            await style.evaluate("el=>el.remove()")
    await chip.click()
    box = page.locator("#alertBox")
    await box.wait_for(timeout=3000)
    details = await box.inner_text()
    assert all(x in details for x in ("Alpha seas", "Bravo offshore", "Harbor entrance", CRAFT)), details
    assert await box.locator(".al .when").count() == 3
    assert await box.locator(".al .where").count() == 3
    await ctx.close()

    ctx, page, chip = await load(alert(GALE, -2, 3, IN, OFF), alert("Tsunami Warning", -1, 4, OFF),
                                 alert("Unfamiliar Marine Warning", 3, 5, IN))
    txt = await chip.inner_text()
    assert txt.startswith("Tsunami Warning") and "Gale Warning now, until Thu 1 PM" in txt, txt
    assert "Times vary" not in txt and "Unfamiliar Marine Warning" in txt
    await ctx.set_offline(True)
    await page.evaluate("window.dispatchEvent(new Event('offline'))")
    await page.wait_for_function("() => document.querySelector('#warnChip').innerText.includes('Last known')", timeout=4000)
    txt = await chip.inner_text()
    assert "Warnings couldn’t be checked" in txt and "Saved" in txt and GALE in txt, txt
    assert " now" not in txt, txt
    await ctx.close()

    ctx, page, chip = await load(alert(GALE, -1, 1, IN), alert(GALE, 3, 4, OFF),
                                 alert("Storm Warning", -2, 1, IN, sure="Possible"))
    txt = await chip.inner_text()
    assert "Times vary by area" in txt and "May apply" in txt, txt
    assert "Storm Warning now" not in txt and "Gale Warning now" in txt, txt
    assert "now, until Thu 2 PM" not in txt, txt
    await ctx.close()
    # A missed refresh may not erase a cached warning. A complete, dated
    # update after its end must remove it without a tap, including at New Year.
    t = datetime(2027, 1, 1, 7, 59, 30, tzinfo=timezone.utc)
    item = alert(GALE, -1, 1, IN)
    item["properties"].update(sent=(t - timedelta(hours=1)).isoformat(),
                              onset=(t - timedelta(minutes=5)).isoformat(),
                              ends=(t + timedelta(seconds=30)).isoformat())
    ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles")
    page = await open_home(ctx, [item], t, running=True)
    chip = page.locator("#warnChip")
    assert "now, until Fri 12 AM" in await chip.inner_text()
    await page.clock.fast_forward(61000)
    assert "end unconfirmed" in await chip.inner_text(), await chip.inner_text()
    latest = (t + timedelta(minutes=10)).isoformat()
    await page.route("https://api.weather.gov/alerts/active**", lambda r: r.fulfill(
        json=dict(type="FeatureCollection", updated=latest, features=[]),
        headers={"Access-Control-Allow-Origin": "*"}))
    await page.clock.fast_forward(600000)
    await chip.wait_for(state="hidden", timeout=4500)
    await ctx.close()
    assert not errors, errors


# January 1, 2027, 10:23 AM: a gale in four areas, and four kinds of notice that may apply, filled the screen with four boxes (Kyle: "Way to many warnings").
# One notice, every kind named once, each in full one tap away.
MORNING = datetime(2027, 1, 1, 18, 23, tzinfo=timezone.utc)
AREAS = ["PZZ655", "PZZ676", "PZZ745", "PZZ740"]
MAYBE = ["Special Marine Warning", "Tornado Watch", "Severe Thunderstorm Watch", "Marine Weather Statement"]


def four_areas():
    def one(event, start, end, *zones, sure="Likely"):
        row = alert(event, 0, 1, *zones, sure=sure)
        row["properties"].update(id=event + "".join(zones), sent=(MORNING - timedelta(hours=2)).isoformat(), onset=(MORNING + timedelta(hours=start)).isoformat(),
                                 ends=None if end is None else (MORNING + timedelta(hours=end)).isoformat(), expires=(MORNING + timedelta(hours=end or 3)).isoformat(),
                                 description=f"* WHAT...{event} for {' '.join(zones)}.")
        return row
    return [one("Gale Warning", -6, 34 + 37 / 60, *AREAS[:2]), one("Gale Warning", -6, 38 + 37 / 60, *AREAS[2:]), one(MAYBE[0], -1, 1 + 37 / 60, *AREAS),
            one(MAYBE[1], -1, 1 + 37 / 60, AREAS[0], sure="Possible"), one(MAYBE[2], -1, 4 + 37 / 60, *AREAS[2:], sure="Possible"), one(MAYBE[3], -1, None, *AREAS)]


async def four_at_once(br, shots=None):
    port = DATA["spots"]["ports"][0]
    was, port["z"] = port["z"], AREAS
    try:
        for width, tall in ((390, 130), (320, 170)):
            ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles", viewport=dict(width=width, height=844), device_scale_factor=2)
            page = await open_home(ctx, four_areas(), MORNING)
            chip = page.locator("#warnChip")
            names, sub = await chip.locator("b").all_inner_texts(), " ".join(await chip.locator("small").all_inner_texts())
            if shots:
                await page.wait_for_timeout(500)
                await page.screenshot(path=f"{shots}/four-{width}.png")
            assert names == ["Gale Warning now, until Sun 1 AM"], names
            assert "Times vary by area" in sub and "May apply: " in sub and all(sub.count(x) == 1 for x in MAYBE), sub
            high = (await chip.bounding_box())["height"]
            assert high <= tall, (width, high)
            await chip.click()
            box = page.locator("#alertBox")
            await box.wait_for(timeout=3000)
            said = await box.inner_text()
            assert await box.locator(".al .when").count() == 6 and all(x["properties"]["description"][2:] in said for x in four_areas()), said
            await ctx.close()
        assert not errors, errors
        # Nothing certain: what may apply leads by itself, with its times, and still in one notice
        ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles")
        page = await open_home(ctx, four_areas()[2:], MORNING)
        names, sub = await page.locator("#warnChip b").all_inner_texts(), await page.locator("#warnChip small").all_inner_texts()
        assert len(names) == 1 and names[0].startswith("May apply · ") and MAYBE[0] in names[0] and "Ends Fri 12 PM" in sub[0] and all(x in names[0] + sub[0] for x in MAYBE), (names, sub)
        await ctx.close()
        # A warning that may apply is never small print under something weaker: it has its own line, first, with its times
        low = four_areas()[2:]
        low.append(dict(low[1], properties=dict(low[1]["properties"], event=CRAFT, id="craft", certainty="Likely", geocode=dict(UGC=AREAS))))
        ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles")
        page = await open_home(ctx, low, MORNING)
        names = await page.locator("#warnChip b").all_inner_texts()
        assert len(names) == 2 and MAYBE[0] in names[0] and names[1].startswith(CRAFT + " now"), names
        rows = await page.evaluate("() => [...document.querySelectorAll('#warnChip .ht > span')].map(e => { const b = e.getBoundingClientRect(), c = getComputedStyle(e); return [b.top, b.bottom, c.backgroundColor, c.borderLeftColor]; })")
        assert len(rows) == 2 and abs(rows[0][1] - rows[1][0]) < .6 and rows[0][2:] == rows[1][2:] and await page.locator("#warnChip.warn").count() == 1, ("one box, in the color of a warning", rows)
        await ctx.close()
        # The same kind twice with different times: never one period made of two, never only the first one's end, in either order of the feed
        def squall(start, end, zone):
            row = four_areas()[2]
            row["properties"].update(id=f"{zone}{start}", onset=(MORNING + timedelta(hours=start)).isoformat(), ends=None if end is None else (MORNING + timedelta(hours=end)).isoformat(),
                                     geocode=dict(UGC=[zone]))
            return row
        for name, rows, want in (("one ends later", [squall(-1, 1, AREAS[0]), squall(-1, 4, AREAS[1])], "From Fri 9:23 AM, times vary, through Fri 2:23 PM"),
                                 ("a gap between them", [squall(-1, 1, AREAS[0]), squall(3, 6, AREAS[1])], "From Fri 9:23 AM, separate periods through Fri 4:23 PM"),
                                 ("one end unknown", [squall(-1, 1, AREAS[0]), squall(-1, None, AREAS[1])], "From Fri 9:23 AM, times vary, an end time is unknown")):
            for order in (rows, rows[::-1]):
                ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles")
                page = await open_home(ctx, order, MORNING)
                sub = await page.locator("#warnChip small").all_inner_texts()
                assert sub == [want], (name, sub)
                await page.locator("#warnChip").click()
                await page.locator("#alertBox .al").nth(1).wait_for(timeout=3000)
                await ctx.close()
        # The certain gale begins tonight: what may apply now isn't small print under it
        late = four_areas()
        for row in late[:2]:
            row["properties"]["onset"] = (MORNING + timedelta(hours=9)).isoformat()
        ctx = await br.new_context(service_workers="block", timezone_id="America/Los_Angeles")
        page = await open_home(ctx, late, MORNING)
        names, sub = await page.locator("#warnChip b").all_inner_texts(), await page.locator("#warnChip small").all_inner_texts()
        assert len(names) == 2 and names[0].startswith("Gale Warning, Fri 7:23 PM to") and names[1].startswith("May apply · ") and MAYBE[0] in names[1] and "Ends Fri 12 PM" in sub[1], (names, sub)
        await ctx.close()
    finally:
        port["z"] = was


async def main():
    async with async_playwright() as pw:
        br = await pw.chromium.launch()
        await four_at_once(br, os.environ.get("SHOTS"))
        await early_warning_tap(br)
        await harbor_first(br)
        await check(br)
        await br.close()
    print("PASS Home notices, areas, offline, gaps, uncertainty and phone sizes")


if __name__ == "__main__":
    asyncio.run(main())
