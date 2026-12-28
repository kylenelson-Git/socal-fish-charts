"""The bottom in 3-D on the app's real depth lists (spec: "Better maps than the rivals", parts 5 and 6): every "Depth uncertain" place reaches the 3-D view,
also one that comes back while the view is open because a ship sonar tile couldn't be had. Run it on its own: python3 tools/test_bottom_join.py"""
import sys
from pathlib import Path
import test_bottom_screen as T

async def every_uncertain_place(browser, base):
    async with T.app(browser, base, enabled=True) as (page, _):
        await T.tap_place(page)
        await page.route("**/bottomlayer.js", lambda r: r.fulfill(body="window.SFCBottomLayer={create:o=>{window.got=o.data;return null}}", content_type="text/javascript"))
        await page.locator("#readout .row #b3dReadout").click()
        await page.wait_for_function("window.got", timeout=5000)
        r = await page.evaluate("""() => { const has = b => got.doubt.some(q => q.every((v, i) => v === b[i])), D = SFCDepth.DOUBT, first = D.length;
          const all = D.every(has), hole = has([32.33, -117.33, 32.383, -117.25]), seams = got.doubt.some(q => q[2] - q[0] < .006 && q[3] - q[1] > .4), n = got.doubt.length;
          D.push([33.30, -119.10, 33.40, -119.00]); const later = has([33.30, -119.10, 33.40, -119.00]); D.pop();
          return { first, n, all, hole, seams, later }; }""")
        assert r["first"] > 20 and r["all"], ("a place is missing", r)
        assert r["hole"] and not r["seams"] and r["n"] == r["first"] + 2, ("the two places of our own, not the seams", r)
        assert r["later"], ("a place that comes back while the view is open", r)


if __name__ == "__main__":
    sys.argv += [] if len(sys.argv) > 1 else ["--web-dir", str(Path(__file__).resolve().parent.parent / "web")]
    raise SystemExit(T.main({"every-uncertain-place": every_uncertain_place}))
