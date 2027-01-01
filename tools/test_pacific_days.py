"""Exercise the Pacific clock in three browser zones with synthetic inputs only."""
from datetime import datetime, timezone
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from test_late_history import BASE, WEB, serve


def local(route):
    url = urlsplit(route.request.url)
    if url.netloc == urlsplit(BASE).netloc and url.path == "/app.js":
        js, _ = (WEB / "app.js").read_text(encoding="utf-8").rsplit("})();", 1)
        return route.fulfill(content_type="application/javascript", body=js + """
        window.pacificTest = () => {
          const now = new Date(), day = laDay(now);
          const sun = sunTimes(new Date(day+'T20:00Z'), 33, -118);
          const days = [['2026-07-01', 3], ['2026-07-02', 4]];
          const winter = [['2026-12-31', 3], ['2027-01-01', 4]];
          return [day, fmtClock.format(now), dayWord(day), sheepClosed(now),
            upDays({days: now.getTime()<Date.parse('2026-09-01')?days:winter,mild:3}),
            fmtClock.format(sun.rise), fmtClock.format(sun.set),
            warningTime({onset:Date.parse('2027-01-01T07:55Z'), ends:Date.parse('2027-01-01T08:15Z')})];
        };
        })();""")
    return serve(route)


CASES = [
    ("2026-07-02T06:59:59Z", "2026-07-01", "11:59 PM", "Wed", False, "Wed and Thu"),
    ("2026-07-02T07:00:00Z", "2026-07-02", "12:00 AM", "Thu", False, "Thu"),
    ("2026-07-02T07:58:00Z", "2026-07-02", "12:58 AM", "Thu", False, "Thu"),
    ("2027-01-01T07:59:59Z", "2026-12-31", "11:59 PM", "Thu", False, "Thu and Fri"),
    ("2027-01-01T08:00:00Z", "2027-01-01", "12:00 AM", "Fri", True, "Fri"),
    ("2026-11-01T08:30:00Z", "2026-11-01", "1:30 AM", "Sun", False, "Thu and Fri"),
    ("2026-11-01T09:30:00Z", "2026-11-01", "1:30 AM", "Sun", False, "Thu and Fri"),
    ("2026-03-08T09:59:59Z", "2026-03-08", "1:59 AM", "Sun", False, "Wed and Thu"),
    ("2026-03-08T10:00:00Z", "2026-03-08", "3:00 AM", "Sun", False, "Wed and Thu"),
]


def main():
    reference, errors = {}, []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for zone in ("America/Los_Angeles", "America/New_York", "Asia/Tokyo"):
            page = browser.new_page(timezone_id=zone, locale="en-US", service_workers="block")
            page.route("**/*", local)
            page.add_init_script("localStorage.setItem('sfc.test', '1')")
            page.clock.set_fixed_time(datetime(2026, 12, 25, 20, tzinfo=timezone.utc))
            page.goto(BASE + "index.html", wait_until="domcontentloaded")
            page.wait_for_function("()=>!!window.pacificTest", timeout=7000)
            for instant, *expected in CASES:
                page.clock.set_fixed_time(datetime.fromisoformat(instant.replace("Z", "+00:00")))
                row = page.evaluate("pacificTest()")
                if row != reference.setdefault(instant, row) or row[:5] != expected:
                    errors.append((zone, instant, row[:5], expected))
                assert row[5].endswith("AM") and row[6].endswith("PM"), row
                assert "Dec 31, 11:55 PM" in row[7] and "Jan 1, 12:15 AM" in row[7], row
            print(zone, len(CASES), "cases")
            page.close()
        browser.close()
    for error in errors:
        print(error)
    assert not errors, len(errors)


if __name__ == "__main__":
    main()
