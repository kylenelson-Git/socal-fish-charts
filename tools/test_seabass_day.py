"""Exercise the app’s white seabass day selection and Plan date on loopback."""

import asyncio
import datetime as dt
import mimetypes
import re

from playwright.async_api import async_playwright

from test_reading_ages import pinned_data, run_case, show_today, visible_text


ZONES = ("America/Los_Angeles", "Pacific/Honolulu", "UTC", "Asia/Tokyo")
BOUNDARIES = (("03-15", 3, 1), ("06-16", 1, 3))


async def calendar(page, server):
    # Compare the app’s branches, independent of the rest of the displayed text.
    errors = []
    for date, before, after in BOUNDARIES:
        for time, expected in (("00:00:00", before), ("06:59:59.999", before),
                               ("07:00:00", after), ("07:00:00.001", after)):
            instant = f"2027-{date}T{time}Z"
            line = await page.evaluate("t => sfcT.num.fishRule('White seabass', t)", instant)
            if not re.search(rf"\b{expected} white seabass\b", line, re.I):
                errors.append(instant)

    # Choose tomorrow on the phone while the Pacific clock is still on the prior day.
    tomorrow = (server.start + dt.timedelta(days=1)).date()
    target = tomorrow.isoformat()
    count = next(n for date, _, n in BOUNDARIES if target.endswith(date))
    await show_today(page)
    await page.locator('.hpgtabs [data-pt="trip"]').click()
    await page.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    await page.locator("#planFish").select_option("White seabass")
    await page.locator(f'#planDays [data-day="{target}"]').click()
    await page.locator("#planGo").click()
    title = page.locator("#planOut .plantitle")
    await visible_text(title, f"{tomorrow:%b} {tomorrow.day}")
    await visible_text(title, "White seabass")
    await visible_text(page.locator("#planOut .planrule"), f"{count} white seabass")
    assert not errors, f"Unexpected selection at {errors}"


async def main():
    _, files = pinned_data()
    mimetypes.add_type("application/javascript", ".js")
    failed = 0
    async with async_playwright() as playwright:
        for i, zone in enumerate(ZONES):
            date = BOUNDARIES[i % 2][0]
            start = dt.datetime.fromisoformat(f"2027-{date}T19:00:00+00:00") - dt.timedelta(days=1)
            try:
                await run_case(playwright.chromium, zone, calendar, start, files,
                               zone=zone, inspect=True)
            except AssertionError as error:
                failed += 1
                print(f"FAIL {error}", flush=True)
            else:
                print(f"PASS {zone}: both transitions and Plan {date}", flush=True)
    print(f"{len(ZONES) - failed}/{len(ZONES)} zones passed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
