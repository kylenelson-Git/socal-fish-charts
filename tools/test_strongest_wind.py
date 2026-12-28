"""Plan's Wind card includes the rest of this hour without moving later bars.
    python3 tools/run_gate.py --only test_strongest_wind.py
"""
import asyncio
from playwright.async_api import async_playwright
import test_plan_old_forecast as T

NOON = T.FIX.replace(minute=0)  # Friday noon Pacific
MINUTE = T.H / 60

# Save an invented forecast at the phone's harbor. Times are minutes from noon.
CARD = """rows => {
    const now = Date.now(), noon = Math.floor(now / 36e5) * 36e5;
    const wind = rows.map(([start, end, kn]) => [noon + start * 6e4, (end - start) * 6e4, kn == null ? null : kn * 1.852]);
    localStorage.setItem('sfc.' + sfcT.home.fcKey(), JSON.stringify({at: now, updated: new Date(now).toISOString(), wind}));
    sfcT.pages.draw();
    const card = document.querySelector('[data-card="wind"] .hcsum');
    const words = e => e.innerText.replace(/\\s+/g, ' ').trim();
    return {note: words(card.querySelector('.hcnote')),
            axis: [...card.querySelectorAll('.hcaxis span')].map(words),
            bars: [...card.querySelectorAll('.hcbars i')].map(e => [e.className, e.style.height])};
}"""


async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        phone = T.Phone(NOON)
        phone.stuck, phone.wind = True, 'fail'  # only the saved forecast
        await phone.open(browser)
        await phone.go('plan')
        await phone.tap('.hpgtabs [data-pt="today"]')
        await phone.pg.wait_for_selector('[data-card="wind"] .hcbtn')

        async def case(name, minute, rows, strongest, bars):
            await phone.pg.clock.set_fixed_time(NOON + minute * MINUTE)
            card = await phone.pg.evaluate(CARD, rows)
            T.check(name + '_strongest', card['note'].startswith(f'Strongest: {strongest}.'), card['note'])
            T.check(name + '_bars', card['bars'] == bars, card['bars'])
            axis = ['Now', 'Sat 1:00 PM', 'Sun 10:00 AM'] if minute else ['Now', 'Sat 12:00 PM', 'Sun 9:00 AM']
            T.check(name + '_axis', card['axis'] == axis, card['axis'])

        high = ['hi', '100%']
        empty = ['', '2%']
        await case('through_1240', 12, [(0, 40, 28), (40, 3000, 9)], '28 kn, now', [high] + [['', '32%']] * 15)
        await case('through_one', 5, [(0, 60, 30), (60, 3000, 10)], '30 kn, now', [high] + [['', '33%']] * 15)
        await case('expired', 12, [(0, 11, 30), (11, 12, 29), (12, 3000, 9)], '9 kn, now', [['', '45%']] * 16)
        await case('starts_later_this_hour', 12, [(0, 25, None), (25, 40, 28), (40, 3000, 9)],
                   '28 kn, Fri 12:25 PM', [high] + [['', '32%']] * 15)
        await case('missing_now', 12, [(60, 120, 20)], '20 kn, Fri 1:00 PM', [high] + [empty] * 15)
        await case('tied_now', 12, [(0, 45, 20), (240, 300, 20)], '20 kn, now', [high, high] + [empty] * 14)
        await case('stronger_later', 12, [(0, 35, 18), (59, 60, 24), (65, 80, 24)],
                   '24 kn, Fri 12:59 PM', [high] + [empty] * 15)
        await case('on_the_hour', 0, [(-60, 0, 40), (0, 180, 20), (180, 240, 10)],
                   '20 kn, now', [high, ['', '50%']] + [empty] * 14)

        # Each three-hour block starts at 1 PM plus a multiple of three hours.
        # The last block ends at 1 PM Sunday, exactly when the 40 kn wind starts.
        rows = [(60 + 180 * i, 240 + 180 * i, 20 - i) for i in range(16)] + [(2940, 3000, 40)]
        bars = [['hi' if i <= 5 else '', f'{100 - 5 * i}%'] for i in range(16)]
        await case('unchanged_hours', 12, rows, '20 kn, Fri 1:00 PM', bars)
        T.check('no_page_errors', not phone.errs, phone.errs)
        await browser.close()

    print(f'{T.passes} passed, {len(T.fails)} failed')
    return int(bool(T.fails))


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
