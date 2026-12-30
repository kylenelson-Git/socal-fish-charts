"""Offline phone layout checks. Run with Python and Playwright Chromium."""
import argparse
from pathlib import Path

from playwright.sync_api import sync_playwright


ORIGIN = "https://layout.invalid/"
STYLES = ("app.css", "home.css", "logpage.css", "friends.css", "fish.css", "woodcut.css")


def panels(web):
    # Use the shipped static controls. Supply only the content normally built by JS.
    html = (web / "index.html").read_text(encoding="utf-8")

    def fragment(start, end):
        i = html.index(start)
        return html[i:html.index(end, i) + len(end)]

    nav = fragment('<section id="navbar"', '</section>').replace(" hidden", "", 1)
    nav = nav.replace('id="navName">', 'id="navName">South Coronado Island')
    numbers = ''.join(f'<span class="nb"><b>{value}</b><small>{label}</small></span>'
                      for value, label in (("123°", "BEARING °T"), ("12.8", "NM"),
                                           ("1 <i>h</i> 17 <i>min</i>", "ETA")))
    nav = nav.replace('id="navNums">', 'id="navNums">' + numbers)

    tile = fragment('<a id="mapTile"', '</a>')
    cells = []
    for label, value, sub in (("Wind", "NW 12 KN", "Forecast"), ("Waves", "3.5 FT", "12 s period"),
                              ("Water", "67.2°", "Surface"), ("Tide", "HIGH", "4.5 ft")):
        time = '<span class="hsub hsub2">11:47 AM</span>' if label == "Tide" else ""
        cells.append(f'<span class="hcell"><span class="hlab">{label}</span>'
                     f'<b class="hval">{value}</b><span class="hsub">{sub}</span>{time}</span>')
    readings = '<span class="hrule" aria-hidden="true"></span>'.join(cells)
    tile = tile.replace(fragment('<span class="hwait">', '</span>'), readings)
    plan = """<section id="hpage"><div class="hpgtabs" role="group" aria-label="Plan">
        <button data-pt="today">Today</button><button data-pt="trip" class="on">Trip plan</button>
        <button data-pt="spots">Spots</button></div></section>"""
    choices = fragment('<div class="lfways"', '</div>').replace(" hidden", "")
    return {
        "nav": nav,
        "home": f'<section id="home"><div class="homeChart">{tile}</div></section>',
        "plan": plan,
        "place": f'<section id="logForm"><div class="lf-body"><section class="lfwhere">'
                 f'{choices}</section></div></section>',
    }


MEASURE = """([panel, large]) => {
    const all = s => [...document.querySelectorAll(s)];
    const box = e => e.getBoundingClientRect();
    const above = (a, b) => box(a).bottom <= box(b).top + 0.5;
    const row = (a, b) => Math.abs(box(a).top - box(b).top) < 1;
    const checks = {};
    const viewport = window.visualViewport;
    const visible = e => e.checkVisibility({opacityProperty:true, visibilityProperty:true});
    // Check rendered text fragments, including any text extending past an ellipsis.
    function fits(e) {
        const r = box(e);
        if (!visible(e) || !r.width || !r.height ||
            r.left < -1 || r.right > viewport.width + 1 ||
            r.top < 0 || r.bottom > viewport.height + 1) return false;
        for (let parent = e.parentElement; parent; parent = parent.parentElement) {
            const css = getComputedStyle(parent), clip = box(parent);
            if (css.overflowX !== 'visible' && (r.left < clip.left-1 || r.right > clip.right+1))
                return false;
            if (css.overflowY !== 'visible' && (r.top < clip.top-1 || r.bottom > clip.bottom+1))
                return false;
        }
        const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
        let seen = false;
        while (walk.nextNode()) {
            if (!walk.currentNode.textContent.trim()) continue;
            if (!visible(walk.currentNode.parentElement)) return false;
            const range = document.createRange();
            range.selectNodeContents(walk.currentNode);
            for (const f of range.getClientRects()) {
                if (!f.width) continue;
                seen = true;
                if (f.left < r.left - 1 || f.right > r.right + 1 ||
                    f.y + f.height / 2 < r.top || f.y + f.height / 2 > r.bottom) return false;
            }
        }
        return seen;
    }
    let items, samples;
    if (panel === 'nav') {
        const [bearing, miles, eta] = all('#navNums .nb');
        const [name, dash, end] = all('#navName, #navDashBtn, #navEnd');
        items = [name, dash, end, bearing, miles, eta];
        samples = [name, ...all('#navNums b, #navNums i')];
        checks.eta = eta.querySelector('b').textContent === '1 h 17 min' &&
            [bearing, miles, eta].every(fits) && row(bearing, miles) &&
            (large ? above(bearing, eta) && above(miles, eta) : row(miles, eta));
        checks.destination = name.textContent === 'South Coronado Island' &&
            fits(dash) && fits(end) && (large ? fits(name) && above(name, dash) && above(name, end)
                : box(name).right <= box(dash).left && box(name).bottom > box(dash).top);
    } else if (panel === 'home') {
        items = all('#line .hcell');
        const [wind, waves, water, tide] = items;
        samples = all('#line .hlab, #line .hval, #line .hsub');
        const dividers = all('#line .hrule').filter(e => e.getClientRects().length);
        checks.tide = items.length === 4 && samples.length === 13 &&
            tide.querySelector('.hsub2').innerText === '11:47 AM' &&
            items.every(fits) && row(wind, waves) && row(water, tide) &&
            (large ? above(wind, water) && above(waves, tide) && !dividers.length
                   : row(waves, water) && dividers.length === 3);
    } else if (panel === 'plan') {
        items = all('.hpgtabs button');
        samples = items;
        checks.trip = items.length === 3 && items.every(fits) &&
            items[1].textContent === 'Trip plan' && box(items[1]).right <= box(items[2]).left;
    } else {
        items = all('#lfWays button');
        samples = items;
        checks.place = items.length === 4 && items.every(fits) &&
            (large ? items.slice(1).every((e,i) => above(items[i], e))
                   : row(items[0], items[1]) && row(items[2], items[3]));
    }
    return {checks, fonts:samples.map(e => parseFloat(getComputedStyle(e).fontSize)),
            boxes:items.map(e => [box(e).x, box(e).y, box(e).width, box(e).height])};
}"""


def exercise(browser, web, screenshots, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, is_mobile=True,
                                  has_touch=True, device_scale_factor=2, reduced_motion="reduce",
                                  offline=True, service_workers="block")
    assets = {name: web / name for name in STYLES}
    for folder, pattern in (("fonts", "*.woff2"), ("icons/ui", "go-*.webp")):
        for path in (web / folder).glob(pattern):
            assets[path.relative_to(web).as_posix()] = path
    errors = []
    styles = ''.join(f'<link rel="stylesheet" href="{name}">' for name in STYLES)
    shell = ('<!doctype html><html lang="en" class="day" data-sd="day">'
             '<meta name="viewport" content="width=device-width, initial-scale=1">' + styles +
             '<body class="homeon"></body></html>')

    def route(r):
        url = r.request.url
        if url == ORIGIN:
            return r.fulfill(content_type="text/html", body=shell)
        if url.startswith(ORIGIN) and url[len(ORIGIN):] in assets:
            return r.fulfill(path=assets[url[len(ORIGIN):]])
        errors.append(url)
        r.abort()

    try:
        context.route("**/*", route)
        def block_socket(ws):
            errors.append("unexpected socket")
            ws.close()

        context.route_web_socket("**/*", block_socket)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(ORIGIN)
        page.evaluate("""async () => {
            if (navigator.onLine || devicePixelRatio !== 2) throw Error('unexpected context');
            for (const font of ['500 12px Barlow','600 16px Oswald','700 18px Oswald'])
                if (!(await document.fonts.load(font)).length) throw Error(font);
        }""")
        failures = passed = 0
        for panel, markup in panels(web).items():
            for scale in (100, 200):
                page.evaluate("""async ([html, scale]) => {
                    document.documentElement.style.webkitTextSizeAdjust = scale + '%';
                    document.body.innerHTML = html;
                    await document.fonts.ready;
                    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
                }""", [markup, scale])
                result = page.evaluate(MEASURE, [panel, scale == 200])
                if scale == 100:
                    normal = result["fonts"]
                elif not normal or len(normal) != len(result["fonts"]) or any(
                        abs(big - 2 * size) > .1 for size, big in zip(normal, result["fonts"])):
                    raise RuntimeError(f'{panel}: text did not double')
                label = f"{panel}-{width}-{scale}"
                if screenshots:
                    page.screenshot(path=screenshots / f"{label}.png")
                print(label, "fonts", result["fonts"], "boxes", result["boxes"])
                for check, ok in result["checks"].items():
                    print("PASS" if ok else "FAIL", label, check)
                    failures += not ok
                    passed += ok
        if errors:
            raise RuntimeError(errors)
        print(f"{width}px: offline, bundled fonts loaded, no unexpected requests or page errors")
        return passed, failures
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--web", type=Path, default=Path(__file__).resolve().parents[1] / "web")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--disable-background-networking",
                                         "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            print("Chromium", browser.version)
            totals = [exercise(browser, args.web, args.screenshots, w, h)
                      for w, h in ((320, 568), (390, 844))]
            passed, failed = map(sum, zip(*totals))
        finally:
            browser.close()
    print(f"{passed} passed, {failed} failed")
    return int(failed != 0)


if __name__ == "__main__":
    raise SystemExit(main())
