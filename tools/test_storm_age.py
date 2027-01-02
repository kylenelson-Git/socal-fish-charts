"""Storm freshness after a night offline. Every response and port here is invented."""
from datetime import timedelta
import json
from playwright.sync_api import sync_playwright
import test_offline_spot_coverage as fixture


HIDDEN = "Storm tracks hidden · Data 12+ hours old"
UNKNOWN = "Storm tracks couldn’t be checked"
STORM = dict(kind="Hurricane", name="Sample", lat=32.2, lon=-117.5, kt=72)
START = fixture.NOW
PORT = "Example Islands Harbor"


def exercise(browser, look):
    ctx = browser.new_context(offline=True, service_workers="block", viewport=dict(width=320, height=568),
                              reduced_motion="reduce", timezone_id="America/Los_Angeles", is_mobile=True)
    fixture.DATA["data/spots.json"] = dict(ports=[dict(fixture.PORT, n=PORT, z=["PZZ655", "PZZ676"])], spots=[])
    seed = dict(test=1, ver="9.9.9",
                state=dict(port=0, screen="night" if look == "nv" else look, nightRed=look == "nv"))
    ctx.add_init_script(f"({fixture.INIT})(localStorage.getItem('sfc.test') ? {{}} : {json.dumps(seed)})")
    gale = dict(properties=dict(event="Gale Warning", id="test-gale", headline="Synthetic only",
                status="Actual", messageType="Alert", severity="Severe", urgency="Expected", certainty="Likely",
                description="Test winds", sent=START.isoformat(), onset=START.isoformat(),
                expires=(START + timedelta(hours=32)).isoformat(), ends=(START + timedelta(hours=32)).isoformat(),
                geocode={"UGC": ["PZZ655", "PZZ676"]}))
    data = dict(v=1, built=START.isoformat(), storms=[STORM])
    now = START
    offline = False

    def route(r):
        if r.request.url.startswith("https://api.weather.gov/alerts/active"):
            return r.fulfill(json=dict(type="FeatureCollection", updated=now.isoformat(), features=[gale]),
                             headers={"Access-Control-Allow-Origin": "*"})
        if "/data/storms.json" in r.request.url:
            return r.abort() if offline else r.fulfill(json=data)
        return fixture.serve(r)

    ctx.route("**/*", route)
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    p = ctx.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(9000)
    p.clock.set_fixed_time(START)

    def open_home():
        if p.url == 'about:blank':
            p.goto(fixture.ORIGIN + "index.html#home", wait_until="domcontentloaded")
        else:
            p.reload(wait_until="domcontentloaded")
        p.wait_for_selector('body[data-ready="1"]')
        p.add_style_tag(content="""#home .hname b {font-size:42px!important}
          #home .hname small {font-size:19px!important}
          #portBtn .hin, #portBtn .hpn, #warnChip .ht *, #stamp .sl > * {
          font-size:28px!important;line-height:1.2!important }""")
        p.evaluate("() => sfcT.home.go('home')")

    def load():
        p.evaluate("() => sfcT.loadStorms()")
        p.wait_for_timeout(320)

    def check_line(line):
        for sel in ("#warnChip", "#stamp"):
            el = p.locator(sel)
            other = UNKNOWN if line == HIDDEN else HIDDEN
            a = el.get_attribute("aria-label") or ""
            assert line in a and other not in a and "sample" not in a.lower(), (look, sel, a)
            assert 0 <= a.lower().index("gale warning") < a.index(line), a
            assert el.evaluate("""e=>!e.checkVisibility() || [...e.querySelectorAll('b,small,.ht,.sl')].every(
               x=>x.scrollWidth<=x.clientWidth+2 && x.getBoundingClientRect().right<=innerWidth+1)"""), sel
        chip = p.locator("#warnChip")
        assert "Open warnings for the last update" not in chip.get_attribute("aria-label")
        assert chip.get_attribute("aria-label").count(line) == 1
        strip = chip.locator(".trackNotice")
        assert strip.count() == 1 and strip.text_content().strip() == line + " ›"
        if chip.is_visible():
            assert strip.evaluate("""s => {
              const w = s.parentElement.querySelector('.warning')
              return w && s.getBoundingClientRect().top >= w.getBoundingClientRect().bottom - 1
                && getComputedStyle(w).backgroundColor !== getComputedStyle(s).backgroundColor
                && s.scrollWidth <= s.clientWidth + 2
            }"""), strip.evaluate("""s=>[document.documentElement.dataset.sd,s.scrollWidth,s.clientWidth,
                 getComputedStyle(s).backgroundColor,getComputedStyle(s.parentElement.querySelector('.warning')).backgroundColor]""")
        assert not p.evaluate("sfcT.STORMS.length")

    open_home()
    p.locator("#portList button").first.click()
    p.wait_for_selector('#portBtn .hpn')
    p.wait_for_function("()=>sfcT.STORMS.length===1 && document.querySelector('#warnChip').innerText.toLowerCase().includes('gale warning')")
    name = p.locator('#portBtn .hpn')
    dims = name.evaluate("e=>[e.textContent,e.clientWidth,e.offsetHeight,e.scrollWidth]")
    print(look, dims, flush=True)
    # Give the longest word room even in a wide fallback font. A narrow
    # column can split a harbor into one letter per line as fonts change.
    assert dims[0] == PORT and dims[1] >= 200 and dims[2] < 155 and dims[3] <= dims[1]+1, dims
    assert HIDDEN not in p.inner_text('#warnChip')
    now += timedelta(hours=11, minutes=59)
    p.clock.set_fixed_time(now)
    load()
    assert HIDDEN not in p.inner_text('#warnChip') and p.evaluate("sfcT.STORMS.length") == 1
    now += timedelta(minutes=1)
    offline = True
    p.clock.set_fixed_time(now)
    load()
    check_line(HIDDEN)
    open_home()
    load()
    check_line(HIDDEN)
    for sel in ("#warnChip", "#stamp"):
        if sel == "#stamp":
            p.evaluate("() => sfcT.home.go('map')")
            p.wait_for_selector(sel)
            check_line(HIDDEN)
        p.locator("#warnChip .trackNotice" if sel == "#warnChip" else sel).click()
        p.wait_for_selector('#alertBox')
        detail = p.inner_text('#alertBox')
        assert "Gale Warning" in detail and "11:00 AM" in detail and "Sample" not in detail, detail
    p.evaluate("() => sfcT.home.go('home')")
    offline = False
    data.update(built=now.isoformat())
    load()
    assert p.evaluate("sfcT.STORMS.length") == 1
    assert HIDDEN not in p.inner_text("#warnChip")
    data.pop('built')
    load()
    assert UNKNOWN in p.get_attribute('#warnChip', 'aria-label')
    open_home()
    load()
    check_line(UNKNOWN)
    data.update(storms=[], built=(now+timedelta(minutes=1)).isoformat())
    load()
    for quiet in (False, True):
        if quiet:
            offline = True
            now += timedelta(hours=13)
            p.clock.set_fixed_time(now)
            open_home()
            load()
        for sel in ("#warnChip", "#stamp"):
            label = p.get_attribute(sel, "aria-label") or ""
            assert HIDDEN not in label and UNKNOWN not in label, label
    offline = False
    data.update(storms=[STORM], built=START.isoformat())
    load()
    assert not p.evaluate("sfcT.STORMS.length") and HIDDEN not in p.inner_text("#warnChip")
    assert not errors, errors[:2]
    print(look, "passed", flush=True)
    ctx.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for style in ("day", "sun", "night", "nv"):
        exercise(browser, style)
    browser.close()
