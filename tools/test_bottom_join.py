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


async def offshore_colors(browser, base):
    """An offshore bank gets the whole range of colors, not the dark end of the map's (spec, part 5: the banks can be told from the deep). Near shore the map's own stay."""
    async with T.app(browser, base) as (page, _):
        for f in ("bottom3d.js", "bottomlayer.js"): await page.add_script_tag(url=base + f)
        r = await page.evaluate("""() => {
          const w = 201, h = 201, m = 40 * 1852 / 200, make = f => { const d = new Float32Array(w * h); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) d[y * w + x] = f(x - 100, y - 100); return {d, w, h, mx: m, my: m}; };
          const color = ft => { const t = Math.max(0, Math.min(255, Math.round(255 * Math.log1p(ft / 30) / Math.log1p(100)))); return [255 - t, 0, t]; };
          const layer = SFCBottomLayer.create({terrain: SFCBottom3D, data: {depth: {color, range: [30, 3000], ramp: 'map'}, doubt: [], temp: {sample: () => 60, color: () => [9, 9, 9], range: [55, 65], day: 'Today', ramp: 'temp'}, names: {}, border: [], areas: null},
            signal: new AbortController().signal, toSample: () => ({x: 0, y: 0}), toLatLng: () => ({lat: 0, lng: 0})});
          const bank = (x, y) => 3000 - 1500 * Math.exp(-(x * x + y * y) / 200), go = (f, mode = 'depth') => { const g = make(f), p = layer.paint(g, layer.prepare(g), mode), at = (x, y) => Array.from(p.image.data.slice(4 * ((y + 100) * w + x + 100), 4 * ((y + 100) * w + x + 100) + 3)); return {low: p.key.low, high: p.key.high, ramp: p.key.ramp.slice(0, 6), top: at(0, 0), deep: at(28, 0)}; };
          return {deep: go(bank), coast: go((x, y) => x > 20 ? -50 : 20 + 30 * (20 - x)), far: go((x, y) => x > 60 ? 10 : bank(x, y)), temp: go(bank, 'temp')}; }""")
        for k in ("deep", "far"): assert float(r[k]["low"].replace(",", "")) >= 1400 and r[k]["top"][0] > 3 * r[k]["top"][2] and r[k]["deep"][2] > 3 * r[k]["deep"][0], (k, r)
        assert (r["coast"]["low"], r["coast"]["high"], r["coast"]["ramp"]) == ("30", "3,000 ft", "map"), r
        assert r["temp"]["low"] == "55.0" and r["temp"]["ramp"] == "temp", r


if __name__ == "__main__":
    sys.argv += [] if len(sys.argv) > 1 else ["--web-dir", str(Path(__file__).resolve().parent.parent / "web")]
    raise SystemExit(T.main({"every-uncertain-place": every_uncertain_place, "offshore-colors": offshore_colors}))
