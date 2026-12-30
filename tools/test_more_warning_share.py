"""Check trip warnings on the plan, in its shared text and on the cleared form.

    python3 tools/test_more_warning_share.py
"""
import asyncio

from playwright.async_api import async_playwright

from test_more_warning_order import BASE, IN, alert, check, errors, no_plan, open_home, plan

LEAD = "Gale Warning · Inshore waters · Zone match · Exact route not checked."
STORM = "May apply · Storm Warning"
AREA = "Inside 10 nm, San Mateo Point to Mexico"
GALE_TIME = "Thu, Apr 15, 8:00 AM · Scheduled to end Sat, Apr 17, 2:00 AM PT"
STORM_TIME = "Thu, Apr 15, 9:00 AM · Scheduled to end Fri, Apr 16, 4:00 PM PT"
GALE_WIND = "West winds 35 to 45 kt."
STORM_WIND = "West winds 45 to 55 kt."
ISSUED = "Issued Thu, Apr 15, 1:00 AM PT."
CHECKED = "Last complete check Thu, Apr 15, 10:00 AM PT."


def check_facts(name, text, *expected):
    missing = [part for part in expected if part not in text]
    check(name, not missing, ("missing", missing, text))


def check_storm(where, text):
    check(f"{where} qualifies the storm without claiming a zone match",
          text.startswith(STORM + " · Inshore waters · ") and "Zone match" not in text, text)
    check_facts(f"{where} gives the storm's timing, area and wind", text,
                STORM_TIME, "During your trip.", AREA, STORM_WIND)
    check_facts(f"{where} explains why to recheck the storm", text,
                "Bulletin certainty unconfirmed.", "Check before leaving.")


def check_share(text):
    # The headline and the later forecast flags can both name the gale.
    # Read only the warning groups between the headline and the snapshot.
    warnings, _, snapshot = text.partition("\nSnapshot ")
    lines = warnings.splitlines()
    check("The share leads with the zone match and its limits", lines[:1] == [LEAD], lines[:1])
    details = lines[1:]
    labels = [line.partition(" · Inshore waters")[0] for line in details]
    check("The share lists the matched gale before the possible storm",
          labels == ["Matches", "Gale Warning", "Possible warnings", STORM], labels)
    gale = next((line for line in details if "Gale Warning" in line), "")
    storm = next((line for line in details if "Storm Warning" in line), "")
    check_facts("The shared gale gives its own timing, area and wind", gale,
                GALE_TIME, "During your trip.", "Zone match. Exact route not checked.", AREA, GALE_WIND)
    check_storm("The share", storm)
    check_facts("The snapshot prompts a fresh warning check", snapshot.partition("\n")[0],
                "Warnings may have changed. Check NWS.")


CLEAR_MAP = dict(areas=[dict(
    name="Invented Outer Reserve", type="Reserve", noTake=True, rule="No fishing.",
    rings=[[[31.49, -118.76], [31.49, -118.74], [31.51, -118.74],
            [31.51, -118.76], [31.49, -118.76]]],
)])


class ClearTripContext:
    """Keep open_home's context routes. Override just this page's reserve response."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.route = ctx.route
        self.route_web_socket = ctx.route_web_socket

    async def new_page(self):
        page = await self.ctx.new_page()
        # Page routes take precedence over the shared catch-all, including at startup.
        await page.route(BASE + "data/mpa.json*", lambda route: route.fulfill(json=CLEAR_MAP))
        return page


async def check_trip(page):
    await page.locator("#hpage [data-pt=trip]").dispatch_event("click")
    await page.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    trip = await plan(page)
    check("Trip checked against the distant reserve",
          await page.evaluate("sfcT.labels.areas()") == [CLEAR_MAP["areas"][0]["rings"]])
    out = page.locator("#planOut")
    lead = " ".join((await out.locator(".planlead").inner_text()).split())
    check("The plan leads with the zone match and its limits", lead == LEAD, lead)
    body = await out.locator(".planmore").inner_text()
    check_facts("The leading gale gives its trip overlap, hours, area and wind", body,
                "During your trip.", GALE_TIME, AREA, GALE_WIND)
    check_facts("The gale distinguishes issue and check times", body, ISSUED, CHECKED)
    groups = await out.locator(".warning-group:visible").all_inner_texts()
    check("Only possible warnings remain below the gale", groups == ["Possible warnings"], groups)
    rows = await out.locator('.warning-group:text-is("Possible warnings") + .planverdict:visible').all_inner_texts()
    check_storm("The plan", rows[0] if len(rows) == 1 else "")
    check_share(trip["share"])

    await no_plan(page)
    notes = await out.locator(".fine:visible").all_inner_texts()
    check("The form explains the limits of its warnings",
          "Marine warnings · Trip times and route not checked" in notes, notes)
    rows = await out.locator(".al.warn:visible").all_inner_texts()
    labels = await out.locator(".al.warn strong:visible").all_inner_texts()
    check("The form qualifies only the storm", len(rows) == 2 and labels == ["Gale Warning", STORM], labels)
    expected = [("Gale Warning", GALE_TIME, GALE_WIND), (STORM, STORM_TIME, STORM_WIND)]
    for row, (label, hours, wind) in zip(rows, expected):
        check_facts(f"Form details for {label}", row, hours, "NWS severity · Unavailable", AREA, wind)


async def main():
    gale = alert("Gale Warning", -2, 40, IN)
    storm = alert("Storm Warning", -1, 30, IN, sure="Possible")
    async with async_playwright() as pw:
        async with await pw.chromium.launch(args=["--host-resolver-rules=MAP * ~NOTFOUND"]) as browser:
            for feed in ([gale, storm], [storm, gale]):
                print([row["properties"]["event"] for row in feed])
                async with await browser.new_context(
                    service_workers="block", timezone_id="America/Los_Angeles",   # online, as in test_more_warning_order.py: open_home answers or refuses every request
                    viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                ) as ctx:
                    page = await open_home(ClearTripContext(ctx), feed)
                    await check_trip(page)
    if errors:
        raise SystemExit("FAILED: " + "; ".join(errors))
    print("All trip warning checks passed")


if __name__ == "__main__":
    asyncio.run(main())
