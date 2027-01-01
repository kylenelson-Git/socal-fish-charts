"""Offline synthetic phone checks. Run with python -B tools/test_delete_integrity.py."""
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"
BASE = "https://synthetic.test/"
SHELL = frozenset("""
index.html privacy.html boot.js app.js fish.js home.js logpage.js pages.js
friends.js native.js vendor/leaflet.js depth.js relief.js depthwork.js drift.js
vendor/leaflet.css app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
NOW = datetime(2026, 12, 28, 18, tzinfo=timezone.utc)
A = dict(id="mtest001a", name="Test buoy A", type="pin", lat=33.018, lon=-118.02,
         t="2026-12-26T17:00:00.000Z", note="Invented west buoy")
B = dict(id="mtest002b", name="Test ledge B", type="reef", lat=33.0, lon=-118.0,
         t="2026-12-27T18:00:00.000Z", note="Invented north shelf", bot=["rock", "kelp"])
EDIT_A = dict(A, name="Peer buoy C")
EDIT_B = dict(B, name="Peer shelf D")
BRING = re.compile(r"^Bring back\b", re.I)


def chart(built):
    day = built.date().isoformat()
    return dict(built=built.isoformat(), days=[day], sdays=[],
                grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
                temp="t8:" + "Wlpa" * 3, depth="q8:" + "GBgY" * 3,
                land=[], rings=[], brk=[], contFm=[], range=[60, 68], buoys=[],
                stats=dict(fromSharp=day), headline=dict(h1="Test", lede="", buoyEnd="Test"))


def require(ok, why):
    if not ok:
        raise AssertionError(why)


class Phone:
    def __init__(self, ctx, app):
        self.ctx, self.app = ctx, app
        self.files = {
            "data/app.json": chart(NOW),
            "data/spots.json": dict(ports=[dict(n="Test pier", lat=33.2, lon=-117.8,
                                                out=0, z=[])], spots=[]),
            "data/mpa.json": dict(areas=[dict(name="Distant test reserve", type="Reserve", noTake=True, rule="No fishing", rings=[[[34, -118], [34, -118.1], [34.1, -118.1], [34.1, -118]]])]), "data/pipes.json": dict(pipes=[]),
            "data/storms.json": dict(v=1, built=NOW.isoformat(), storms=[]),
        }
        ctx.route("**/*", self.serve)
        ctx.route_web_socket("**/*", lambda ws: ws.close())
        ctx.set_default_timeout(4000)
        self.seed = ctx.new_page()
        self.seed.clock.install(time=NOW)
        self.seed.goto(BASE + "seed")
        # Exactly once per context. No reload or peer can repair a lost record.
        self.seed.evaluate("""marks => {
          for (const [key,value] of Object.entries({marks,test:1,portSet:1,tipsSeen:1,
            ver:"9.9.9",state:{port:0,mode:"temps",marks:true,spots:false,ov:"temp"}}))
            localStorage.setItem("sfc."+key,JSON.stringify(value))
        }""", [A, B])

    def serve(self, route):
        req = route.request
        if req.method != "GET" or not req.url.startswith(BASE):
            return route.abort()
        key = urlsplit(req.url).path[1:]
        if key == "seed":
            return route.fulfill(content_type="text/html", body="<title>Fixture</title>")
        if key in self.files:
            return route.fulfill(json=self.files[key])
        if key == "app.js":
            return route.fulfill(content_type="text/javascript", body=self.app)
        if key in SHELL:
            return route.fulfill(path=WEB / key,
                                 content_type="text/javascript" if key.endswith(".js") else None)
        return route.fulfill(status=404, body="")

    def open(self, section="log", stale=False):
        p = self.ctx.new_page()
        p.add_init_script("""sessionStorage.setItem("sfc.view","[33,-118,10]")""")
        if stale:
            # Delay notification only. Real localStorage remains shared and readable.
            p.add_init_script("""addEventListener("storage", e => {
              if (window.holdNews) e.stopImmediatePropagation()
            }, true)""")
        p.goto(BASE + "index.html#" + section, wait_until="domcontentloaded")
        p.wait_for_selector("body[data-ready='1']", state="attached", timeout=15000)
        p.wait_for_function("built => window.sfcT?.D?.built === built",
                            arg=self.files["data/app.json"]["built"])
        return p

    def spots(self, stale=False):
        p = self.open(stale=stale)
        p.locator('#hlogTabs [data-lt="spots"]').click()
        expect(p.locator("#hlogSpots")).to_be_visible()
        return p


def manage(p):
    p.locator('#hlogSpots [data-sa="more"]').click()
    expect(p.locator("#markList")).to_be_visible()


def row(p, mark):
    return p.locator("#markList li").filter(has_text=mark["name"])


def active_names(p, *marks):
    names = p.locator("#hlogSpots .hlspots .hlspot .hlt b")
    expect(names).to_have_count(len(marks))
    actual = sorted(names.all_text_contents())
    require(actual == sorted(m["name"] for m in marks), f"active My spots: {actual}")


def check_saved(p, *marks):
    # Compare whole objects, including duplicate multiplicity, independently of order.
    want = sorted(marks, key=lambda m: m["id"])
    for source, expr in (("disk", "JSON.parse(localStorage.getItem('sfc.marks'))"),
                         ("app", "sfcT.marks")):
        actual = p.evaluate(expr)
        require(isinstance(actual, list) and sorted(actual, key=lambda m: m.get("id", "")) == want,
                f"{source} expected {want}, got {actual}")


def rename(p, before, after):
    li = row(p, before)
    li.locator("[data-ed]").click()
    editor = p.locator('#markList li').filter(has=p.locator('input[aria-label="Name"]'))
    editor.locator("input").fill(after["name"])
    editor.locator("[data-ok]").click()
    expect(row(p, after)).to_be_visible()


def delete(p):
    row(p, B).locator("[data-del]").click()
    # Let legacy immediate deletes reach the loss checks, even without a prompt.
    keep = p.get_by_role("button", name="Keep it", exact=True)
    if keep.count() or (row(p, B).count() and not p.evaluate("window.writeFaults > 0")):
        expect(keep).to_be_visible()
        expect(p.get_by_text("Delete Test ledge B?", exact=True)).to_be_visible()
        p.wait_for_timeout(600)  # past the specified half-second guard
        p.locator("button:visible").filter(has_text=re.compile(r"^\s*Delete\s*$")).click()


def deleted(p, survivor=A):
    delete(p)
    expect(p.locator("#toast .undo")).to_be_visible()
    check_saved(p, survivor)
    expect(row(p, B)).to_have_count(0)


def recent(p, days=None):
    title = p.get_by_text(re.compile(r"^Recently deleted\b", re.I)).filter(visible=True).first
    expect(title, "Missing Recently deleted on My spots").to_be_visible()
    control = p.get_by_role("button", name=BRING)
    if not control.count() and title.evaluate(
            "e => !!e.closest('button,summary,[role=button],[aria-expanded=false]')"):
        title.click()
    expect(control, "Expected exactly one recoverable spot").to_have_count(1)
    # Smallest row containing both the name and the action, outside the active list.
    item = control.locator("xpath=ancestor::*[contains(.,'Test ledge B')][1]")
    expect(item).to_be_visible()
    expect(item).to_contain_text(re.compile(r"\bspot\b", re.I))
    if days is not None:
        expect(item).to_contain_text(re.compile(rf"\b{days}\s+days?\b", re.I))
    return control


def no_recent(p):
    tab = p.locator('#hlogTabs [data-lt="spots"]')
    if p.locator('#hlogRecent').is_visible():
        tab.click()
    toggle = p.locator('#hlogRecentButton')
    expect(toggle).to_have_text('Recently deleted (0)')
    toggle.click()
    expect(p.locator('#hlogRecent .hlognone')).to_have_text('Nothing recently deleted.')
    tab.click()
    expect(toggle).to_be_visible()
    expect(p.get_by_role("button", name=BRING)).to_have_count(0)
    expect(p.locator("#hlogSpots")).not_to_contain_text(re.compile(r"\b\d+ days? left\b", re.I))


def restore(p, survivor=A, days=None):
    recent(p, days).click()
    active_names(p, survivor, B)
    check_saved(p, survivor, B)
    no_recent(p)


def round_trip(phone):
    p = phone.spots()
    active_names(p, A, B)
    manage(p)
    deleted(p)
    p.close()  # throw away Undo and all in-memory copies
    p = phone.spots()
    check_saved(p, A)
    active_names(p, A)
    restore(p, days=30)
    p.close()
    p = phone.spots()
    check_saved(p, A, B)
    active_names(p, A, B)
    no_recent(p)


def stale_delete(phone):
    old, peer = phone.spots(stale=True), phone.spots()
    manage(old)
    manage(peer)
    old.evaluate("window.holdNews = true")
    rename(peer, A, EDIT_A)
    check_saved(peer, EDIT_A, B)
    expect(row(old, A)).to_be_visible()
    deleted(old, EDIT_A)
    old.close()
    peer.close()
    p = phone.spots()
    check_saved(p, EDIT_A)
    restore(p, EDIT_A)
    p.close()
    check_saved(phone.spots(), EDIT_A, B)


def stale_restore(phone):
    p = phone.spots()
    manage(p)
    deleted(p)
    p.close()
    old, peer = phone.spots(stale=True), phone.spots()
    again = recent(old)
    old.evaluate("window.holdNews = true")
    restore(peer)
    manage(peer)
    rename(peer, B, EDIT_B)
    check_saved(peer, A, EDIT_B)
    expect(again).to_be_visible()
    again.click()  # replay the old action after the other window restored and edited
    old.close()
    peer.close()
    p = phone.spots()
    check_saved(p, A, EDIT_B)
    active_names(p, A, EDIT_B)
    no_recent(p)


def failed_write(phone):
    p = phone.spots()
    manage(p)
    check_saved(p, A, B)
    p.evaluate("""() => {
      window.writeFaults = 0
      const set = Storage.prototype.setItem
      Storage.prototype.setItem = function(k,v) {
        if (this === localStorage && k === 'sfc.marks' &&
            !JSON.parse(v).some(m => m.id === 'mtest002b')) {
          window.writeFaults++
          throw new DOMException('Synthetic full phone', 'QuotaExceededError')
        }
        return set.call(this,k,v)
      }
    }""")
    delete(p)
    p.wait_for_function("() => (window.writeFaults > 0)")
    # Check the reopened phone even when the original window falsely reports success.
    problems = []
    for test in (lambda: check_saved(p, A, B),
                 lambda: expect(row(p, B)).to_be_visible(),
                 lambda: expect(p.locator("#toast")).to_contain_text(
                     re.compile(r"not deleted|nothing was deleted|couldn.t delete|can.t delete|not saved|storage.*full", re.I)),
                 lambda: expect(p.locator("#toast .undo")).to_have_count(0)):
        try:
            test()
        except AssertionError as exc:
            problems.append(str(exc).splitlines()[0])
    p.close()
    fresh = phone.spots()
    check_saved(fresh, A, B)
    active_names(fresh, A, B)
    no_recent(fresh)
    require(not problems, "failed write: " + " / ".join(problems))


def clock_case(phone, lag_hours):
    p = phone.spots()
    manage(p)
    deleted(p)
    p.close()
    if lag_hours <= 48:  # exclude a false expiry pass if the app never retained B
        before = phone.spots()
        recent(before, days=30)
        before.close()
    later = NOW + timedelta(days=31)
    phone.files["data/app.json"] = chart(later - timedelta(hours=lag_hours))
    phone.seed.clock.set_system_time(later)
    p = phone.spots()
    lag = p.evaluate("(Date.now()-Date.parse(sfcT.D.built))/3600000")
    require(abs(lag - lag_hours) < .1, f"wrong synthetic chart age: {lag} hours")
    check_saved(p, A)
    active_names(p, A)
    if lag_hours > 48:
        restore(p)
        p.close()
        check_saved(phone.spots(), A, B)
    else:
        no_recent(p)
        expect(p.locator("#hlogSpots")).not_to_contain_text(B["name"])


def visibility(phone):
    p = phone.open("map")
    pins = ".leaflet-marks-pane .mk"
    expect(p.locator(pins)).to_have_count(2)
    expect(p.locator(pins + ".reef")).to_be_visible()
    p.close()
    p = phone.spots()
    active_names(p, A, B)
    manage(p)
    deleted(p)
    p.close()
    p = phone.open("map")
    check_saved(p, A)
    expect(p.locator(pins)).to_have_count(1)
    expect(p.locator(pins + ".pin")).to_be_visible()
    expect(p.locator("#map")).not_to_contain_text(B["name"])
    p.close()
    p = phone.spots()
    active_names(p, A)
    p.locator('[data-lt="patterns"]').click()
    expect(p.locator("#hlogPat")).to_be_visible()
    expect(p.locator("#hlogPat")).not_to_contain_text(B["name"])
    p.locator('[data-lt="spots"]').click()
    manage(p)
    expect(p.locator("#markList [data-del]")).to_have_count(1)
    expect(row(p, A)).to_be_visible()
    p.locator("#gpxBtn").click()  # preview count only
    expect(p.locator("#plotWhat")).to_contain_text("One file with 1 spot.")
    csv = p.evaluate("sfcT.plotterFile('csv')")
    require(A["name"] in csv and B["name"] not in csv and B["note"] not in csv,
            "CSV must include only the live spot")
    p.locator("#mineShare").click()  # first tap only, never send
    expect(p.locator("#mineShare")).to_have_text("Tap again to share your spot")


def hidden(phone):
    p = phone.spots()
    manage(p)
    deleted(p)
    p.close()
    p = phone.spots()
    manage(p)
    p.locator("#hideBtn").click()
    p.wait_for_function("() => (sfcT.S.hide)")
    p.close()
    p = phone.spots()
    box = p.locator("#hlogSpots")
    expect(box).to_contain_text(re.compile(r"Hide my stuff.*(?:on|hidden)", re.I))
    expect(box).not_to_contain_text(re.compile(r"Test ledge B|Invented north shelf|Test buoy A|days? left", re.I))
    expect(p.get_by_role("button", name=BRING)).to_have_count(0)
    box.get_by_role("button", name="Show my stuff").click()
    active_names(p, A)
    restore(p)


from html.parser import HTMLParser


class Blocks(HTMLParser):
    """Keep inline text together, but never pool adjacent paragraphs or list items."""

    boundaries = set("""
        body main section article aside header footer nav div p ul ol li dl dt dd
        blockquote table tr th td figure figcaption h1 h2 h3 h4 h5 h6 hr
    """.split())
    ignore = {"head", "script", "style", "template", "noscript"}
    void = set("area base br col embed hr img input link meta param source track wbr".split())

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.blocks = []
        self.skipped = []

    def flush(self):
        text = " ".join("".join(self.parts).casefold().split())
        if text:
            self.blocks.append(text)
        self.parts.clear()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if self.skipped or tag in self.ignore or "hidden" in attrs or attrs.get("aria-hidden") == "true":
            if tag not in self.void:
                self.skipped.append(tag)
        elif tag in self.boundaries:
            self.flush()
        elif tag == "br":
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if self.skipped:
            if tag == self.skipped[-1]:
                self.skipped.pop()
        elif tag in self.boundaries:
            self.flush()

    def handle_data(self, data):
        if not self.skipped:
            self.parts.append(data)


FEATURE = re.compile(r"\brecently deleted\b")
STORED = re.compile(
    r"\b(?:stays?|remains?|keeps?|kept|stores?|stored|saved|retained|retains?|held|holds?|"
    r"(?:go|goes|moved) (?:to|into) recently deleted)\b"
)
LOCAL = re.compile(r"\bon (?:only )?(?:this|your|the|that) (?:phone|device)\b|\bon[- ]device\b")
DURATION = re.compile(r"\bfor (?:up to )?(?:30|thirty)[ -]days\b")
OTHER = re.compile(r"\b(?:groups?|posts?|messages?|chat|friends?|friendships?|invites?|servers?|cloud)\b")
NEGATED = re.compile(r"\b(?:never|not|no longer|cannot)\b|n['’]t\b")
EARLY = re.compile(
    r"\b(?:remov(?:e|ed|ing)|delet(?:e|ed|ing)|eras(?:e|ed|ing)|clear(?:ed|ing)?|empty|emptied|purge)\b"
    r"[^.!?;]*?\b(?:sooner|earlier|early|before then|at any time|anytime|right away|for good now|immediately)\b"
)


def explains_retention(html):
    page = Blocks()
    page.feed(html)
    page.close()
    page.flush()
    for block in page.blocks:
        if not FEATURE.search(block):
            continue
        sentences = [s.strip() for s in re.split(r"[.!?;]+", block) if s.strip()]
        for i, sentence in enumerate(sentences):
            # A group retention notice or an incidental phone reference is insufficient.
            if OTHER.search(sentence) or NEGATED.search(sentence):
                continue
            duration = DURATION.search(sentence)
            if not duration or not STORED.search(sentence) or not LOCAL.search(sentence):
                continue
            # Allow a short label at the start of this same paragraph.
            if not FEATURE.search(sentence) and not (i and sentences[i - 1] == "recently deleted"):
                continue
            # Neither the title nor "deleted spots" is an early-removal instruction.
            tail = FEATURE.sub("", sentence[duration.end():])
            if EARLY.search(tail):
                return True
            if i + 1 < len(sentences):
                following = FEATURE.sub("", sentences[i + 1])
                if not OTHER.search(following) and not NEGATED.search(following) and EARLY.search(following):
                    return True
    return False


def privacy(phone):
    p = phone.ctx.new_page()
    p.goto(BASE + "privacy.html")
    require(explains_retention(p.content()),
            "Privacy must explain Recently deleted, 30 days on this phone and early removal together")


def main():
    app = (WEB / "app.js").read_text(encoding="utf-8")
    app, changed = re.subn(r"(\bconst\s+CFG\s*=\s*\{[^}]*?\bsafeDeletes\s*:\s*)false\b",
                           r"\g<1>true", app, count=1)
    print("CFG.safeDeletes", "enabled in response" if changed else "unchanged", flush=True)
    cases = [
        ("failed marks write keeps both spots", failed_write),
        ("stale delete preserves peer edit and recoverable spot", stale_delete),
        ("stale Bring back preserves newer same-id edit once", stale_restore),
        ("cold reopen and exact recovery", round_trip),
        ("day 31, phone 49 hours ahead retains spot", lambda f: clock_case(f, 49)),
        ("day 31, phone 47 hours ahead expires spot", lambda f: clock_case(f, 47)),
        ("live map, lists, counts, Patterns, CSV and share preview", visibility),
        ("Hide my stuff conceals recovery and explains why", hidden),
        ("privacy retention notice", privacy),
    ]
    totals = Counter()
    expect.set_options(timeout=3000)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking",
            "--disable-component-update", "--disable-quic", "--no-proxy-server",
            "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            for name, case in cases:
                print("CASE", name, flush=True)
                ctx = browser.new_context(offline=True, service_workers="block",
                    accept_downloads=False, timezone_id="America/Los_Angeles",
                    viewport={"width": 390, "height": 844}, is_mobile=True,
                    has_touch=True, reduced_motion="reduce")
                errors = []
                ctx.on("page", lambda p: p.on("pageerror", lambda e: errors.append(str(e))))
                status, detail = "SETUP", ""
                try:
                    phone = Phone(ctx, app)
                    if case is not privacy:
                        probe = phone.spots()
                        active_names(probe, A, B)
                        check_saved(probe, A, B)
                        manage(probe)
                        expect(row(probe, B).locator("[data-del]")).to_be_visible()
                        probe.close()
                    require(not errors, errors)
                    status = "FAIL"
                    case(phone)
                    require(not errors, errors)
                    status = "PASS"
                except Exception as exc:
                    detail = f"{type(exc).__name__} {str(exc).strip()[:1100]}"
                finally:
                    ctx.close()
                print(status, name, detail, errors[:2] or "", flush=True)
                totals[status] += 1
        finally:
            browser.close()
    print(" ".join(f"{s}={totals[s]}" for s in ("PASS", "FAIL", "SETUP")))
    return 2 if totals["SETUP"] else int(bool(totals["FAIL"]))


if __name__ == "__main__":
    raise SystemExit(main())
