"""One tap on a warning opens all five notices on the map and while steering."""
import asyncio
from playwright.async_api import async_playwright, expect
from test_more_warning_order import open_home, errors, alert, IN, OFF
from test_warning_order import NOW

EVENTS = ['Gale Warning', 'Small Craft Advisory', 'Storm Warning', 'Hazardous Seas Warning', 'Tornado Watch']


async def check(browser, width):
    ctx = await browser.new_context(viewport=dict(width=width, height=844), has_touch=True, is_mobile=True,
                                    timezone_id='America/Los_Angeles', service_workers='block')
    rows = []
    for i, event in enumerate(EVENTS):
        row = alert(event, -2, 26+i, IN, OFF, sure='Possible' if i == 4 else 'Likely')
        row['properties']['description'] = f'* WHAT...Test notice number {i+1} for {event}.'
        rows.append(row)
    page = await open_home(ctx, rows if width == 320 else rows[::-1], NOW)
    for steering in (False, True):
        await page.evaluate("sfcT.home.go('map')")
        stamp = page.locator('#stamp')
        await expect(stamp).to_contain_text('Storm warning')
        if steering:
            await page.evaluate("sfcT.map.fire('click',{latlng:L.latLng(32.74,-117.6)})")
            await page.locator('#goIt').tap()
            await expect(page.locator('#navbar')).to_be_visible()
        await stamp.tap()
        box = page.locator('#alertBox')
        await expect(box).to_be_visible()
        await expect(box).to_be_focused()
        await expect(box.locator('.al .when')).to_have_count(5)
        text = await box.inner_text()
        for i, event in enumerate(EVENTS):
            assert f'Test notice number {i+1} for {event}.' in text, (width, steering, text)
        assert 'May apply' in text
        print('PASS',width,'Go To' if steering else 'Map')
    await ctx.close()
    assert not errors, errors


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch()
        for width in (320, 390):
            await check(browser, width)
        await browser.close()


if __name__ == '__main__':
    asyncio.run(main())
