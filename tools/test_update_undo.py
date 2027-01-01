"""Exercise an update during Undo with synthetic data and an offline Chromium phone.

Run python -B tools/test_update_undo.py [--screenshot PATH]. No server is needed.
"""
import argparse
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright


WEB = Path(__file__).resolve().parents[1] / "web"
ORIGIN = "https://undo.test"
NOW = datetime(2027, 5, 1, 18, tzinfo=timezone.utc)
SHELL = set("""
index.html boot.js fish.js home.js logpage.js pages.js friends.js native.js
vendor/leaflet.js depth.js relief.js depthwork.js app.js vendor/leaflet.css
app.css home.css logpage.css friends.css fish.css woodcut.css
""".split())
CHART = {
    "built": NOW.isoformat(), "days": ["May 1"], "sdays": [],
    "grid": {"lat0": 32, "lon0": -119, "res": 1, "nx": 3, "ny": 3},
    "temp": "t8:" + "Pz8/" * 3, "depth": "q8:" + "Pz8/" * 3,
    "land": [], "rings": [], "brk": [], "contFm": [], "range": [60, 64],
    "buoys": [], "stats": {},
    "headline": {"h1": "Example chart", "lede": "", "buoyEnd": "May 1"},
}
PORT = {"n": "Example Harbor", "lat": 33, "lon": -118, "out": 0}


def serve(route, legacy_tracks=False):
    u = urlsplit(route.request.url)
    if f"{u.scheme}://{u.netloc}" != ORIGIN or route.request.method != "GET":
        return route.abort()
    if u.path == "/data/app.json":
        return route.fulfill(json=CHART)
    if u.path == "/data/spots.json":
        return route.fulfill(json={"ports": [PORT], "spots": []})
    name = u.path.lstrip("/")
    if (name in SHELL or (Path(name).parent == Path("fonts") and name.endswith(".woff2"))
            or (Path(name).parent == Path("icons/ui") and name.endswith(".webp"))):
        file = Path(os.path.normpath(WEB / name))   # not resolve(): the gate's copy of web/ is made of links
        if file.is_relative_to(WEB) and file.is_file():
            if name == "app.js" and legacy_tracks:
                # Keep the old RAM-only fallback cases too. Other cases exercise
                # the shipping configuration, including durable track recovery.
                script, n = re.subn(r"\bsafeDeletes\s*:\s*(?:true|!0)\b", "safeDeletes:false",
                                    file.read_text(), count=1)
                assert n == 1
                return route.fulfill(body=script, content_type="text/javascript")
            return route.fulfill(path=file, content_type="text/javascript" if name.endswith(".js") else None)
    return route.abort()


# Only the controller-change signal is simulated. A reload must navigate a real
# document and read the same localStorage and IndexedDB, without reseeding them.
INIT = """(() => {
    if (location.origin !== 'https://undo.test') return;
    const worker = new EventTarget(), reg = {update: async () => {}};
    worker.controller = {};
    worker.register = async () => reg;
    worker.ready = Promise.resolve(reg);
    Object.defineProperty(navigator, 'serviceWorker', {value: worker});
    Object.defineProperty(navigator, 'geolocation', {value: {
        getCurrentPosition: (ok, fail) => fail({code: 1})
    }});
    window.updateApp = () => worker.dispatchEvent(new Event('controllerchange'));
    window.visit = Number(sessionStorage.visits || 0) + 1;
    sessionStorage.visits = visit;
    document.addEventListener('DOMContentLoaded', () => document.documentElement.dataset.visit = visit);
    if (visit !== 1) return;
    localStorage.setItem('sfc.test', '1');
    localStorage.setItem('sfc.state', JSON.stringify({port: 0, screen: 'day'}));
    localStorage.setItem('sfc.portSet', '1');
    localStorage.setItem('sfc.tipsSeen', '1');
})()"""


def click(page, selector):
    page.evaluate("s => document.querySelector(s).click()", selector)


def pending(page, text):
    assert page.evaluate("visit") == 1, "reloaded before Undo finished"
    toast = page.locator("#toast")
    assert toast.locator("button.undo").is_visible() and text in toast.inner_text(), toast.text_content()
    assert "App updated" not in toast.inner_text()


def updated(page):
    page.wait_for_selector("html[data-visit='2'] body[data-ready='1']")
    assert page.evaluate("visit") == 2


def route(page):
    click(page, "#btnRuler")
    page.evaluate("""() => {
        for (const lat of [33.01, 33.02])
            sfcT.map.fire('click', {latlng:L.latLng(lat,-118.03), originalEvent:{}});
    }""")
    assert "1 leg" in page.locator("#rbTotal").inner_text()
    click(page, "#rbClose")
    pending(page, "Closed without saving the route.")


def route_expires(page):
    route(page)
    page.evaluate("updateApp()")
    page.clock.run_for(6999)
    pending(page, "Closed without saving the route.")
    page.clock.run_for(501)
    updated(page)


def route_restored(page):
    route(page)
    page.evaluate("updateApp()")
    page.clock.run_for(500)
    pending(page, "Closed without saving the route.")
    page.locator("#toast .undo").tap()
    page.clock.run_for(8000)
    assert page.evaluate("visit") == 1 and page.locator("#routebar").is_visible()
    assert "1 leg" in page.locator("#rbTotal").inner_text()


def confirm_delete(page, name):
    dialog = page.locator("#deleteAsk[open]")
    dialog.wait_for()
    assert name in dialog.inner_text()
    button = dialog.get_by_role("button", name="Delete", exact=True)
    assert button.is_disabled()
    page.clock.run_for(550)
    button.tap()
    page.wait_for_selector("#toast:not([hidden]) .undo")


def spot(page, screenshot):
    click(page, "#markList [data-del]")
    confirm_delete(page, "Example reef")
    pending(page, "Deleted Example reef")
    assert page.evaluate("sfcT.marks.length") == 0
    page.evaluate("updateApp(); updateApp()")
    page.clock.run_for(1000)
    pending(page, "Deleted Example reef")
    if screenshot:
        page.evaluate("document.fonts.ready")
        page.screenshot(path=screenshot)
    page.locator("#toast .undo").tap()
    page.clock.run_for(500)
    updated(page)
    assert page.evaluate("sfcT.marks.map(m => m.name)") == ["Example reef"]


def second(page):
    page.evaluate("""sfcT.sayUndo('First', () => sfcT.sayUndo('Second', () => {}, 3000), 1000)""")
    page.evaluate("updateApp()")
    page.clock.run_for(500)
    pending(page, "First")
    page.locator("#toast .undo").tap()
    page.clock.run_for(2999)
    pending(page, "Second")
    page.clock.run_for(501)
    updated(page)


def save_catch(page):
    click(page, "#btnCatch")
    page.clock.run_for(1000)
    click(page, '#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]')
    page.wait_for_selector('#savedCard[data-done="1"]')
    page.clock.run_for(1000)
    assert [e["species"] for e in page.evaluate("sfcT.DB.all()")] == ["Yellowtail"]


def undo_refused(page, *, with_status=False):
    page.set_viewport_size({"width": 320, "height": 568})
    click(page, "#btnCatch")
    page.clock.run_for(1500)
    click(page, "#lfMore")
    page.clock.run_for(1500)
    click(page, '#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]')
    click(page, "#lfSave")
    page.wait_for_selector("#toast .undo")
    pending(page, "Logged Yellowtail")
    page.evaluate("""() => {
        sfcT.DB.del = () => new Promise((resolve, reject) => {
            window.refuseDelete = () => reject(new Error("synthetic write failure"));
        });
        updateApp();
    }""")
    page.locator("#toast .undo").tap()
    page.clock.run_for(8200)
    assert page.evaluate("visit === 1 && typeof refuseDelete === 'function'")
    page.evaluate("refuseDelete()")
    if with_status:
        error = page.locator("#toast.saveError")
        assert "Couldn’t undo" in error.inner_text()
        page.clock.run_for(100)
        page.evaluate("sfcT.say('Refreshing…', 700)")
        assert "Couldn’t undo" in page.locator("#toast").inner_text(), "routine status erased the error"
        page.clock.run_for(4899)
        assert "Refreshing…" not in error.inner_text()
    else:
        page.clock.run_for(4500)
    assert page.evaluate("visit") == 1, "update hid the failed Undo warning"
    assert "Couldn’t undo" in page.locator("#toast").inner_text()
    assert page.locator("#toast").is_visible()
    page.clock.run_for(100 if with_status else 1100)
    updated(page)
    page.clock.run_for(8000)
    assert page.evaluate("visit") == 2
    assert [e["species"] for e in page.evaluate("sfcT.DB.all()")] == ["Yellowtail"]


def undo_refused_with_status(page):
    undo_refused(page, with_status=True)


def longer_status_during_error(page):
    # A later status must neither cut short nor extend the save warning.
    page.evaluate("sfcT.say('Not saved', 5000, 'saveError'); updateApp()")
    page.clock.run_for(1500)
    page.evaluate("sfcT.say('Still checking…', 10000, 'under')")
    page.clock.run_for(3499)
    assert page.evaluate("visit") == 1, "status released a waiting update"
    assert "Not saved" in page.locator("#toast.saveError").inner_text()
    page.clock.run_for(100)
    updated(page)


def error_alone_until_timeout(page):
    page.set_viewport_size({"width": 320, "height": 568})
    page.evaluate("sfcT.say('Save failed', 5000, 'saveError')")
    page.clock.run_for(500)
    page.evaluate("sfcT.say('New reading', 6000)")
    toast = page.locator("#toast")
    assert toast.inner_text() == "Save failed"
    page.clock.run_for(4501)
    assert not page.locator("#toast.saveError").count()
    assert toast.is_hidden()
    page.evaluate("updateApp()")
    updated(page)


def catch_deleted(page):
    save_catch(page)
    click(page, "#svUndo")
    page.wait_for_selector("#toast .undo")
    pending(page, "Removed that yellowtail")
    assert page.evaluate("sfcT.DB.all()") == []
    # Delay the real restore long enough to outlive the toast's original timeout.
    page.evaluate("""() => {
        const put = sfcT.DB.put;
        sfcT.DB.put = entry => new Promise(resolve => {
            window.finishWrite = () => resolve(put(entry));
        });
        updateApp();
    }""")
    page.clock.run_for(1000)
    pending(page, "Removed that yellowtail")
    page.locator("#toast .undo").tap()
    page.clock.run_for(8000)
    assert page.evaluate("visit === 1 && typeof window.finishWrite === 'function'")
    assert page.evaluate("sfcT.DB.all()") == []
    page.evaluate("finishWrite()")
    page.clock.run_for(500)
    updated(page)
    assert [e["species"] for e in page.evaluate("sfcT.DB.all()")] == ["Yellowtail"]


def catch_card(page):
    save_catch(page)
    page.evaluate("updateApp()")
    page.clock.run_for(1000)
    assert page.locator("#svUndo").is_visible()
    note = page.locator("#toast").text_content()
    assert "App updated" not in note, note
    click(page, "#svUndo")
    page.wait_for_selector("#toast .undo")
    page.clock.run_for(6999)
    pending(page, "Removed that yellowtail")
    page.clock.run_for(501)
    updated(page)
    assert page.evaluate("sfcT.DB.all()") == []


def hold_second_catch(page):
    save_catch(page)
    page.evaluate("""() => {
        const put = sfcT.DB.put;
        sfcT.DB.put = entry => new Promise((resolve, reject) => {
            window.saveSecond = () => resolve(put(entry));
            window.refuseSecond = () => reject(Error('full'));
        });
        updateApp();
    }""")
    click(page, "#svMore")
    assert page.evaluate("typeof window.saveSecond === 'function'")
    click(page, "#svClose")
    assert not page.locator("#savedCard").is_visible()


def one_more(page):
    hold_second_catch(page)
    page.clock.run_for(6500)
    assert page.evaluate("visit") == 1, "reloaded before One more was stored"
    assert "Still saving" in page.locator("#toast").inner_text()
    assert len(page.evaluate("sfcT.DB.all()")) == 1
    page.evaluate("saveSecond()")
    page.wait_for_selector('#savedCard[data-done="1"]')
    page.clock.run_for(1000)
    click(page, "#svClose")
    page.clock.run_for(500)
    updated(page)
    rows = page.evaluate("sfcT.DB.all()")
    assert [e["species"] for e in rows] == ["Yellowtail", "Yellowtail"]
    assert rows[0]["id"] != rows[1]["id"]


def one_more_refused(page):
    hold_second_catch(page)
    page.evaluate("refuseSecond()")
    page.clock.run_for(4000)
    assert page.evaluate("visit") == 1, "reload hid the failed save warning"
    assert "Save failed. Check Log book before logging the catch again." in page.locator("#toast").inner_text()
    page.clock.run_for(1500)
    updated(page)
    assert [e["species"] for e in page.evaluate("sfcT.DB.all()")] == ["Yellowtail"]


def until(page, condition, what):
    # Storage answers in its own time, which the page's stopped clock doesn't
    # govern: on a slow machine it can come after the next line of a test.
    for _ in range(100):
        if page.evaluate(condition):
            return
        page.wait_for_timeout(50)
    raise AssertionError("never happened: " + what)


def track_stored(page):
    until(page, "sfcT.trk.ready() && sfcT.trk.db.all().then(a => a.tracks.length === 1)",
          "the track moved into the phone's database")


def track_recovery(page, update_first=True):
    delete = '#trackList [data-tdel="test-track"]'
    page.wait_for_selector(delete, state="attached")
    track_stored(page)
    before = page.evaluate("sfcT.trk.db.all()")["tracks"]
    assert len(before) == 1 and len(before[0]["pts"]) == 2
    click(page, delete)
    confirm_delete(page, "Test drift")
    pending(page, "Deleted Test drift")
    assert page.evaluate("sfcT.trk.db.all()")["tracks"] == []
    recovery = "JSON.parse(localStorage.getItem('sfc.recent.tracks.test-track')).item"
    assert page.evaluate(recovery) == before[0]
    # Abort the real restoration transaction. The user must see the failure
    # and be able to recover the same track across an app update.
    page.evaluate("""() => {
        const add = IDBObjectStore.prototype.add;
        IDBObjectStore.prototype.add = function(value, ...args) {
            if (value.id !== 'test-track') return add.call(this, value, ...args);
            sessionStorage.refused = '1';
            throw new DOMException('full', 'QuotaExceededError');
        };
    }""")
    if update_first:
        page.evaluate("updateApp()")
    page.locator("#toast .undo").tap()
    page.clock.run_for(200)
    page.locator("#toast.saveError").wait_for()
    assert page.evaluate("sessionStorage.refused") == "1"
    assert page.evaluate("visit") == 1
    warning = page.locator("#toast").inner_text()
    assert "Could not bring it back" in warning and "Recently deleted" in warning, warning
    if not update_first:
        page.evaluate("updateApp()")
    page.clock.run_for(4000)
    assert page.evaluate("visit") == 1 and page.locator("#toast").inner_text() == warning
    assert page.evaluate(recovery) == before[0]
    page.clock.run_for(7500)
    assert page.evaluate("visit") == 1 and page.locator("#toast.saveError").inner_text() == warning
    page.clock.run_for(900)
    updated(page)
    assert page.evaluate("sfcT.trk.db.all()")["tracks"] == []
    assert page.evaluate(recovery) == before[0]


def track_recovery_after_failure(page):
    track_recovery(page, update_first=False)


def track_restore(page, update_first=True):
    page.wait_for_selector('#trackList [data-tdel="test-track"]', state="attached")
    track_stored(page)
    assert page.evaluate("sfcT.trk.ready()")
    click(page, '#trackList [data-tdel="test-track"]')
    pending(page, "Deleted Test drift")
    assert page.evaluate("sfcT.trk.db.all()")["tracks"] == []
    page.evaluate("""() => {
        const db = sfcT.trk.db, put = db.put, set = Storage.prototype.setItem;
        db.put = async () => { sessionStorage.dbRefused = '1'; throw Error('full'); };
        Storage.prototype.setItem = function(k, v) {
            if (k === 'sfc.tracks') {
                sessionStorage.fallbackRefused = '1';
                throw new DOMException('full', 'QuotaExceededError');
            }
            return set.call(this, k, v);
        };
        window.recover = () => {
            db.put = put;
            Storage.prototype.setItem = set;
            document.dispatchEvent(new Event('visibilitychange'));
        };
    }""")
    if update_first:
        page.evaluate("updateApp()")
    page.locator("#toast .undo").tap()
    page.clock.run_for(200)
    assert page.evaluate("sessionStorage.dbRefused && sessionStorage.fallbackRefused") == "1"
    assert page.evaluate("visit") == 1, "reloaded with the only copy in memory"
    warning = page.locator("#toast").inner_text()
    assert "Not saved" in warning and "lost when the app closes" in warning, warning
    page.evaluate("updateApp()")
    page.clock.run_for(4000)
    assert page.evaluate("visit") == 1, "update discarded the unsaved track"
    assert page.locator("#toast").inner_text() == warning
    assert page.locator('#trackList [data-tdel="test-track"]').count() == 1
    assert page.evaluate("sfcT.trk.db.all()")["tracks"] == []
    assert page.evaluate("JSON.parse(localStorage.getItem('sfc.tracks') || '[]')") == []
    page.evaluate("recover()")
    # Storage recovers before the 12-second storage warning has finished.
    # Verify the write now and again after the waiting update reloads.
    page.clock.run_for(7500)
    assert page.evaluate("visit") == 1
    assert page.locator("#toast.saveError").inner_text() == warning
    assert [t["id"] for t in page.evaluate("sfcT.trk.db.all()")["tracks"]] == ["test-track"]
    page.clock.run_for(900)
    updated(page)
    tracks = page.evaluate("sfcT.trk.db.all()")["tracks"]
    assert [(t["id"], len(t["pts"])) for t in tracks] == [("test-track", 2)]


def track_update_after_failure(page):
    track_restore(page, update_first=False)


def during_write(page):
    page.evaluate("""sfcT.sayUndo('Restore', async () => {
        await new Promise(resolve => window.release = resolve);
        sfcT.sayUndo('Retry', () => {}, 2000);
    })""")
    page.locator("#toast .undo").tap()
    page.evaluate("updateApp()")
    page.clock.run_for(8000)
    assert page.evaluate("visit") == 1, "reloaded during the write"
    page.evaluate("release()")
    page.clock.run_for(1999)
    pending(page, "Retry")
    page.clock.run_for(501)
    updated(page)


def routine_during_undo(page):
    # A status can end first. It must not take away the action or let an update through.
    route(page)
    page.evaluate("updateApp(); sfcT.say('Refreshing…', 700)")
    page.clock.run_for(200)
    pending(page, "Closed without saving the route.")
    assert "Refreshing…" not in page.locator("#toast").inner_text()
    page.clock.run_for(800)
    pending(page, "Closed without saving the route.")
    assert "Refreshing…" not in page.locator("#toast").inner_text()
    page.locator("#toast .undo").tap()
    page.clock.run_for(600)
    assert page.locator("#routebar").is_visible()
    assert "1 leg" in page.locator("#rbTotal").inner_text()


def consecutive_warnings(page):
    page.evaluate("""sfcT.say('Not saved', 3000, 'saveError');
        sfcT.say('Storage full', 2000, 'saveError');
        sfcT.say('Storage full', 2000, 'saveError');
        sfcT.say('Map unavailable', 1500, 'warning'); updateApp()""")
    notice = page.locator("#toast")
    page.clock.run_for(2999)
    assert notice.inner_text() == "Not saved"
    page.clock.run_for(2000)
    assert notice.inner_text() == "Storage full"
    page.clock.run_for(100)
    page.evaluate("sfcT.say('Refreshing…', 700)")
    page.clock.run_for(1400)
    assert page.evaluate("visit") == 1
    assert notice.is_visible() and notice.inner_text() == "Map unavailable"
    page.clock.run_for(100)
    updated(page)


def save_failure_before_undo(page):
    page.evaluate("""sfcT.say('Not saved', 3000, 'saveError');
        sfcT.sayUndo('Try again', () => {}, 1000); updateApp()""")
    page.clock.run_for(2999)
    assert page.locator("#toast.saveError").inner_text() == "Not saved"
    assert not page.locator("#toast .undo").count()
    page.clock.run_for(500)
    pending(page, "Try again")
    assert "Not saved" not in page.locator("#toast").inner_text()
    page.clock.run_for(1000)
    updated(page)


def failed_save_replaces_undo(page):
    page.evaluate("""sfcT.sayUndo('First', () => {}, 1000);
        sfcT.say('Not saved', 3000, 'saveError'); updateApp()""")
    page.clock.run_for(1100)
    assert page.evaluate("visit") == 1
    assert not page.locator("#toast .undo").count()
    assert page.locator("#toast.saveError").inner_text() == "Not saved"
    page.clock.run_for(2400)
    updated(page)


def replaced(page):
    page.evaluate("sfcT.sayUndo('First', () => {}, 1000); updateApp()")
    page.clock.run_for(500)
    pending(page, "First")
    page.evaluate("sfcT.sayUndo('Second', () => {}, 3000)")
    page.clock.run_for(2500)
    pending(page, "Second")
    page.evaluate("sfcT.say('Done')")
    page.clock.run_for(500)
    updated(page)


def busy(page):
    click(page, "#btnCatch")
    page.clock.run_for(1000)
    assert page.locator("#logForm").is_visible()
    page.evaluate("sfcT.sayUndo('Still here', () => {}, 2000); updateApp()")
    page.clock.run_for(1000)
    pending(page, "Still here")
    page.clock.run_for(3000)
    assert page.evaluate("visit") == 1 and page.locator("#logForm").is_visible()
    click(page, "#lfClose")
    page.clock.run_for(500)
    updated(page)


def ordinary_busy(page):
    click(page, "#btnCatch")
    page.clock.run_for(1000)
    page.evaluate("updateApp()")
    page.clock.run_for(1000)
    assert page.evaluate("visit") == 1 and page.locator("#logForm").is_visible()
    assert "loads next time you open it" in page.locator("#toast").inner_text()


def idle(page):
    page.evaluate("updateApp()")
    updated(page)


def main(screenshot):
    cases = [consecutive_warnings, routine_during_undo, save_failure_before_undo, failed_save_replaces_undo, idle, ordinary_busy, route_expires, route_restored, spot, second,
             catch_deleted, catch_card, during_write, replaced, busy,
             undo_refused, undo_refused_with_status, longer_status_during_error,
             error_alone_until_timeout, one_more_refused, one_more, track_restore, track_update_after_failure,
             track_recovery, track_recovery_after_failure]
    failed = 0
    with sync_playwright() as pw, pw.chromium.launch(args=[
        "--disable-background-networking", "--disable-component-update", "--disable-quic",
        "--host-resolver-rules=MAP * ~NOTFOUND", "--no-proxy-server",
    ]) as browser:
        for case in cases:
            with browser.new_context(
                viewport={"width": 390, "height": 844}, device_scale_factor=2,
                is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles",
                offline=True, service_workers="block", reduced_motion="reduce",
            ) as context:
                legacy = case in (track_restore, track_update_after_failure)
                context.route("**/*", lambda route: serve(route, legacy))
                context.route_web_socket("**/*", lambda socket: socket.close())
                seed = """if (window.visit === 1) localStorage.setItem('sfc.marks', JSON.stringify([
                    {id:'m1', name:'Example reef', type:'pin', lat:33.01, lon:-118.02, t:1}
                ]));""" if case is spot else ""
                if legacy or case in (track_recovery, track_recovery_after_failure):
                    seed = """if (window.visit === 1) localStorage.setItem('sfc.tracks', JSON.stringify([{
                        id:'test-track', name:'Test drift', start:Date.UTC(2027,3,30,17),
                        pts:[[33,-118,0,1],[33.001,-118.001,60,1]], dist:0.08, dur:60
                    }]));"""
                context.add_init_script(INIT + ";\n" + seed)
                page = context.new_page()
                page.set_default_timeout(5000)
                errors = []
                documents = []
                page.on("request", lambda req: documents.append(req.url) if req.is_navigation_request() else None)
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.clock.install(time=NOW - timedelta(minutes=1))
                page.clock.pause_at(NOW)
                page.goto(ORIGIN + "/index.html#map", wait_until="domcontentloaded")
                page.clock.run_for(1000)
                page.wait_for_selector("body[data-ready='1']")
                assert page.evaluate("visit === 1 && !navigator.onLine && !!window.sfcT"), errors
                try:
                    if case is spot:
                        case(page, screenshot)
                    else:
                        case(page)
                    expected = 1 if case in (ordinary_busy, route_restored, routine_during_undo) else 2
                    assert documents == [ORIGIN + "/index.html"] * expected, documents
                    assert not errors, errors
                    print("PASS", case.__name__, flush=True)
                except Exception as exc:
                    failed += 1
                    print("FAIL", case.__name__, repr(exc), errors, flush=True)
    print(f"{len(cases) - failed} passed, {failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path)
    import unittest
    from undo_caption import UndoCheck

    status = main(parser.parse_args().screenshot)
    cards = unittest.defaultTestLoader.loadTestsFromTestCase(UndoCheck)
    result = unittest.TextTestRunner(verbosity=2).run(cards)
    raise SystemExit(status or int(not result.wasSuccessful()))
