"""Check the feedback form against synthetic replies and phone storage failures.
Run python -B -X utf8 tools/test_feedback_post.py (no server or URL needed).
All responses are in memory. Exit 1 = regression, 2 = incomplete fixture/run.
"""
import base64
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

WEB = Path(os.path.abspath(__file__)).parents[1] / "web"
BASE = "http://127.0.0.1:8796/"
DAY = datetime(2026, 12, 25, 20, tzinfo=timezone.utc)
STAMP = "2026-12-25T20:00:00.000Z"
RAW = "  Trial reef color  "
NEW = "Edited reef label"
KEY = "offline-fixture-only"
OPEN = "#hset [data-fb]:visible, #setCard [data-fb]:visible"


def chart():
    def packed(kind, n):
        return kind + ":" + base64.b64encode(bytes([n]) * 25).decode()
    return dict(v=1, built=DAY.isoformat(), asof=DAY.isoformat(),
                grid=dict(lat0=32, lon0=-119, res=.5, nx=5, ny=5),
                temp=packed("t8", 100), depth=packed("q8", 80), range=[58, 72],
                days=["2026-12-25"], sdays=[], brk=[], iso=[], contFm=[],
                land=[[-117.5, 31.9], [-117.1, 31.9], [-117.1, 34.3], [-117.5, 34.3]],
                rings=[], buoys=[], heads=[], stats=dict(src="blend", blendDay="2026-12-25"),
                headline=dict(h1="Test chart", lede="", buoyEnd="Fri Dec 25, noon PST"))


def shell():
    # Set the documented site override in the in-memory HTML, never edit bundle code.
    html = (WEB / "index.html").read_text(encoding="utf-8")
    tag = """<meta name="sfc-site" content='""" + json.dumps({"feedbackKey": KEY}) + "'>"
    html, n = re.subn(r"""<meta\b[^>]*\bname\s*=\s*["']?sfc-site\b[^>]*>""", tag, html, flags=re.I)
    if n != 1:
        raise RuntimeError("Need the stock sfc-site meta element")
    return html


def serve(route, html):
    req = route.request
    u = urlsplit(req.url)
    if req.method != "GET" or u.scheme != "http" or u.netloc != "127.0.0.1:8796":
        return route.abort()
    path = u.path[1:]
    if path == "index.html":
        return route.fulfill(content_type="text/html; charset=utf-8", body=html)
    if path == "data/app.json":
        return route.fulfill(json=chart())
    if path == "data/spots.json":
        return route.fulfill(json=dict(spots=[], boundary=[], ports=[
            dict(n="Trial Harbor", lat=32.67, lon=-117.45)]))
    # Allow only the shell, including the gate's symlinked static assets.
    if (not re.fullmatch(r"(?:[\w.-]+/)*[\w.-]+\.(?:js|css|png|svg|webp|woff2?|ico)", path)
            or ".." in path or path.lower().startswith("data/") or path == "sw.js"
            or not (WEB / path).is_file()):
        return route.fulfill(status=404, body="")
    return route.fulfill(path=WEB / path)


INIT = r"""(() => {
  localStorage.setItem('sfc.test','1');
  localStorage.setItem('sfc.portSet','1');
  localStorage.setItem('sfc.ver','"9.9.9"');
  localStorage.setItem('sfc.state',JSON.stringify({mode:'temps',under:'gray',ov:'temp',cur:'off',port:0}));
  const t = window.feedbackTrial = {posts:[], attempts:0, reject:false, release:null};
  const put = Storage.prototype.setItem;
  Storage.prototype.setItem = function(k,v) {
    if (this === localStorage && k === 'sfc.fbQueue') {
      t.attempts++;
      if (t.reject) throw new DOMException('Synthetic full queue storage','QuotaExceededError');
    }
    return put.call(this,k,v);
  };
  const real = window.fetch.bind(window);
  window.fetch = (input, opts={}) => {
    const url = new URL(input instanceof Request ? input.url : input,location.href);
    if (url.origin === location.origin) return real(input,opts);
    if (url.href !== 'https://api.web3forms.com/submit' || opts.method !== 'POST')
      return Promise.reject(new TypeError('Offline test'));
    const {access_key,subject,from_name,...fields} = JSON.parse(opts.body);
    if (access_key !== 'offline-fixture-only') {
      t.wrongSite = true;
      return Promise.reject(new Error('Expected synthetic site'));
    }
    t.posts.push(fields);
    return new Promise(resolve => {
      t.release = body => {
        t.release = null;
        t.reply = new Response(body,{status:200,headers:{'Content-Type':'application/json'}});
        resolve(t.reply);
      };
    });
  };
})()"""

STATE = """() => {
  const t=feedbackTrial, get=k=>JSON.parse(localStorage.getItem('sfc.'+k));
  const q=get('fbQueue'), toast=document.querySelector('#toast');
  return {draft:get('fbDraft'), queue:q===null?[]:q, enabled:!document.querySelector('#fbSend').disabled,
          text:document.querySelector('#fbText').value, attempts:t.attempts, posts:t.posts,
          wrong:!!t.wrongSite, held:!!t.release, consumed:!!t.reply?.bodyUsed,
          notice:toast.getClientRects().length?toast.innerText:''};
}"""


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def form(page):
    page.locator(OPEN).click()
    page.locator("#fbText").wait_for(state="visible")


def exercise(ctx, html, name, reply, edit=None):
    if name.startswith("update-"):
        return guarded_reply(ctx, html, name, reply)
    errors = []
    ctx.route("**/*", lambda route: serve(route, html))
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    ctx.add_init_script(script=INIT)
    page = ctx.new_page()
    page.on("pageerror", lambda error: errors.append(error.name))
    page.set_default_timeout(10000)
    page.clock.set_fixed_time(DAY)
    page.goto(BASE + "index.html", wait_until="domcontentloaded")
    page.locator('body[data-ready="1"]').wait_for(state="attached")
    page.locator('#tiles [data-go="settings"]').click()
    form(page)
    info = page.locator("#fbInfo").inner_text()
    version = re.search(r"app version ([^,]+), your phone \(([^)]+)\)", info)
    if not version or "share menu" in info or errors:
        raise RuntimeError(f"Feedback setup failed, page errors {errors}")
    page.locator('#fbKind [data-k="idea"]').click()
    page.locator("#fbText").fill(RAW)
    offline = reply is None
    if offline:
        ctx.set_offline(True)
    if page.evaluate("navigator.onLine") != (not offline):
        raise RuntimeError("Incorrect browser connection state")
    tab = page.evaluate("""() => {
      const tab=document.querySelector('.tabs button.on');
      return document.querySelector('#sheet').dataset.state!=='closed' && tab ? tab.textContent : '';
    }""")
    size = page.evaluate("() => [innerWidth,innerHeight]")
    expected = dict(kind="Idea", message=RAW.strip(), **{"from":""},
                    app_version=version[1], device=f"{version[2]}, {size[0]}×{size[1]}",
                    screen="Temps over Bottom map" + (f", {tab} tab open" if tab else ""),
                    data="built " + DAY.isoformat() + (", offline" if offline else ""), written=STAMP)
    old = [dict(expected, id=f"trial-{i}", message=f"Waiting note {i}")
           for i in range(20 if name == "twenty-first" else 1 if name == "quota" else 0)]
    page.evaluate("""({old, reject}) => {
        if (old.length) localStorage.setItem('sfc.fbQueue',JSON.stringify(old));
        feedbackTrial.attempts=0; feedbackTrial.reject=reject;
    }""", dict(old=old, reject=name in ("quota", "retry-refused")))
    before = page.evaluate(STATE)
    require(before["draft"] == {"text":RAW} and before["queue"] == old and before["enabled"],
            "Missing initial draft, queue or enabled Send")
    if name == "retry":
        # Replay the existing queue in order. Only explicit acceptance removes an item.
        queued = [dict(expected, id=str(i), message=f"Message {i}") for i in range(2)]
        page.evaluate('''q => {
          localStorage.setItem("sfc.fbQueue", JSON.stringify(q));
          document.dispatchEvent(new Event("visibilitychange"));
        }''', queued)
        for i, body in enumerate(['{"success":true}', '{"success":"true"}', '{"success":true}']):
            if i == 2:
                page.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
            pending = page.evaluate(STATE)
            require(pending["held"] and len(pending["posts"]) == i+1, "Missed or duplicate retry")
            want = queued[min(i, 1)]
            require(pending["posts"][-1] == {k:v for k,v in want.items() if k != "id"},
                    "Retry changed the original note")
            page.evaluate("body => feedbackTrial.release(body)", body)
            page.evaluate("() => new Promise(done => requestAnimationFrame(() => done()))")
            after = page.evaluate(STATE)
            if i == 1:
                require(after["queue"] == queued[1:], "Unconfirmed retry was lost or sent note remained")
            require(after["draft"] == {"text":RAW} and after["text"] == RAW, "Retry touched draft")
        require("Sent 1 saved feedback message" in after["notice"], "Missing retry confirmation")
        require(not errors and after["queue"] == [] and not after["held"], "Retry did not drain")
        return
    page.locator("#fbSend").click()
    replacement = None
    if not offline:
        pending = page.evaluate(STATE)
        if pending["wrong"] or not pending["held"]:
            raise RuntimeError("Expected one intercepted synthetic feedback POST")
        require(pending["posts"] == [expected], "Wrong submitted fields or duplicate POST")
        require(not pending["enabled"] and pending["draft"] == {"text":RAW}
                and pending["queue"] == old, "Unsettled Send lost draft or changed queue")
        if edit:
            if edit == "reopen":
                page.locator("#fbClose").click()
                page.locator("#fbForm").wait_for(state="hidden")
                limit = time.monotonic() + 3
                while page.evaluate("history.state?.sub === 'card'"):
                    if time.monotonic() > limit:
                        raise RuntimeError("Settings did not finish closing the feedback history step")
                    page.wait_for_timeout(30)
                form(page)
                require(page.locator("#fbText").input_value() == RAW, "Reopen lost pending draft")
            replacement = RAW.strip() + " " if edit == "spaces" else NEW
            page.locator("#fbText").fill(replacement)
            pre = page.evaluate(STATE)
            require(pre["held"] and pre["draft"] == {"text":replacement}, "Edit missed pending reply")
        if name.startswith("overlap-"):
            page.locator("#fbText").fill(RAW)
            page.locator('#fbKind [data-k="idea"]').click()
            if name == "overlap-contact":
                page.locator("#fbWho").fill("Different tester")
            page.evaluate("() => {feedbackTrial.first = feedbackTrial.release; feedbackTrial.reject = true}")
            page.locator("#fbSend").click()
            require(len(page.evaluate(STATE)["posts"]) == 2, "Missing second send")
            page.evaluate("""() => feedbackTrial.release('{"success":false}')""")
            page.locator("#fbForm textarea[readonly]").wait_for(state="visible", timeout=2000)
            page.evaluate("""() => feedbackTrial.first('{"success":true}')""")
            page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))")
            end = page.evaluate(STATE)
            require(not errors and page.locator("#fbForm").is_visible() and end["draft"] == {"text": RAW}
                    and "Couldn’t send or save" in end["notice"]
                    and page.locator("#fbForm textarea[readonly]").is_visible(),
                    "Earlier send erased a newer failure")
            return
        if name == "reopen-refused":
            page.evaluate("""() => {
              feedbackTrial.reject = true;
              sfcT.sayUndo("Trial action", () => {feedbackTrial.undone = true}, 7000);
            }""")
            require(page.locator("#toast .undo").is_visible(), "Missing Undo before refusal")
        if name == "other-window":
            # Model another window writing a newer draft to this origin while the send is pending.
            page.evaluate("t => localStorage.setItem('sfc.fbDraft', JSON.stringify({text:t}))", NEW)
        page.evaluate("body => feedbackTrial.release(body)", reply)
    # Send can already be enabled on reopening. Allow the response body and the
    # original click's async continuation to settle before checking that form.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done())))")
    after = page.evaluate(STATE)
    visible = page.locator("#fbForm").is_visible()
    queue = after["queue"]
    print(name, "open", visible, "draft", repr(after["draft"]), "enabled", after["enabled"],
          "queue", [i["message"] for i in queue], "notice", after["notice"], flush=True)
    require(not errors and not after["held"] and not after["wrong"], f"Page or reply error {errors}")
    require(offline or after["consumed"], "The synthetic reply was never read")
    require(after["posts"] == ([] if offline else [expected]), "Unexpected feedback transport")
    require(after["enabled"], "Send remained disabled")
    confirmation = {"true": "Sent to the developer", "false": "It retries by itself",
                    "quota": "Couldn’t send or save this message"}.get(name)
    if confirmation:
        require(confirmation in after["notice"], f"Missing feedback notice: {confirmation}")
    if name == "quota":
        require(after["attempts"] > 0, "Did not reach refused queue write")
    if name == "retry-refused":
        require(after["attempts"] > 0 and after["draft"] == {"text": RAW} and not queue,
                "Expected first save to fail without losing draft")
        page.evaluate("feedbackTrial.reject = false")
        page.locator("#fbSend").click()
        page.evaluate("""() => feedbackTrial.release('{"success":true}')""")
        page.locator("#fbForm").wait_for(state="hidden", timeout=2000)
        done = page.evaluate(STATE)
        require(len(done["posts"]) == 2 and done["draft"] is None and not done["queue"]
                and "Sent to the developer" in done["notice"], "Stale warning after successful retry")
        return
    if name == "reopen-refused":
        require(after["attempts"] > 0, "No attempted queue write")
        require(page.locator("#toast .undo").is_visible(), "Lost newer Undo")
        page.locator("#toast .undo").click(timeout=2000)
        require(page.evaluate("feedbackTrial.undone"), "Undo callback lost")
        copies = page.locator("#fbForm textarea[readonly]:visible")
        require(RAW in copies.evaluate_all("fields => fields.map(f => f.value)"), "Missing failed text")
    refused = name in ("quota", "reopen-refused") or (name == "twenty-first" and queue == old)
    accepted = reply == '{"success":true}'
    if refused or accepted:
        require(queue == old, "Refusal or successful send changed previous queue")
    else:
        require(len(queue) == len(old)+1 and queue[:-1] == old, "Missing entry or evicted an older note")
        new_id = queue[-1].get("id")
        require(isinstance(new_id, str) and new_id and all(i["id"] != new_id for i in old),
                "Missing or reused queue identifier")
        require(queue[-1] == dict(expected, id=new_id), "Queued payload differs from submitted snapshot")
    if name == "other-window":
        require(after["draft"] == {"text":NEW}, "Send removed another window's draft")
        return
    keep = RAW if refused and replacement is None else replacement
    require(after["draft"] == ({"text":keep} if keep is not None else None),
            "Wrong stored draft after completion")
    require(visible == (keep is not None) and after["text"] == (keep or ""),
            "Wrong visible form or textarea after completion")
    if keep is not None:
        require(page.locator("#fbSend").is_visible(), "No visible Send for retained draft")
    if not accepted:
        require("sent to the developer" not in after["notice"].lower(), "False sent confirmation")
    if refused:
        require(not re.search(r"it[’']s saved|sends by itself|retries by itself", after["notice"], re.I),
                "Refused write was described as saved")


def guarded_reply(ctx, html, name, reply):
    """A delayed confirmation must not end Undo or release a deferred update."""
    from datetime import timedelta
    from playwright.sync_api import TimeoutError as BrowserTimeout
    import test_update_undo as undo

    if (not __debug__ or undo.ORIGIN != "https://undo.test" or
            undo.WEB.resolve() != WEB.resolve() or
            Path(undo.__file__).resolve().parent != Path(__file__).resolve().parent):
        raise RuntimeError("Need the sibling Undo fixture, matching web shell and assertions enabled")
    automatic = name.startswith("update-retry")
    refused = name == "update-retry-error"
    restore = name == "update-send-restore"
    item = dict(kind="Feedback", message=RAW.strip())
    initial = [dict(item, id="queued-1")] if automatic else []
    index = undo.ORIGIN + "/index.html"
    errors, documents = [], []

    def serve_update(route):
        if route.request.method == "POST":
            errors.append("Unexpected browser POST")
            return route.abort()
        if route.request.method == "GET" and route.request.url == index:
            return route.fulfill(content_type="text/html; charset=utf-8", body=html)
        return undo.serve(route)

    ctx.set_offline(True)
    ctx.route("**/*", serve_update)
    ctx.route_web_socket("**/*", lambda ws: ws.close())
    # Keep the transport offline. The app alone sees a connection. Count across reloads.
    ctx.add_init_script(undo.INIT + ";\n" + r"""(() => {
      if (location.origin !== "https://undo.test") return;
      const seed = __SEED__, real = window.fetch.bind(window);
      if (visit === 1 && seed.length) localStorage.setItem("sfc.fbQueue", JSON.stringify(seed));
      Object.defineProperty(navigator, "onLine", {get: () => true});
      const t = window.feedbackTrial = {posts:JSON.parse(sessionStorage.posts || "[]")};
      window.fetch = (input, opts={}) => {
        const url = new URL(input instanceof Request ? input.url : input, location.href);
        const method = opts.method || (input instanceof Request ? input.method : "GET");
        if (method === "GET" && url.origin === location.origin) return real(input, opts);
        if (method !== "POST" || url.href !== "https://api.web3forms.com/submit")
          return Promise.reject(new TypeError("Offline test"));
        const {access_key, subject, from_name, ...fields} = JSON.parse(opts.body);
        t.posts.push(fields);
        sessionStorage.posts = JSON.stringify(t.posts);
        if (access_key !== __KEY__ || fields.kind !== "Feedback" || fields.message !== __TEXT__
            || t.posts.length !== 1) return Promise.reject(new Error("Unexpected feedback"));
        return new Promise(resolve => {
          t.release = body => {
            t.release = null;
            t.reply = new Response(body, {status:200, headers:{"Content-Type":"application/json"}});
            resolve(t.reply);
          };
        });
      };
    })()""".replace("__SEED__", json.dumps(initial)).replace("__KEY__", json.dumps(KEY))
           .replace("__TEXT__", json.dumps(item["message"])))
    page = ctx.new_page()
    page.set_default_timeout(5000)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: documents.append(r.url) if r.is_navigation_request() else None)
    page.clock.install(time=undo.NOW - timedelta(minutes=1))
    page.clock.pause_at(undo.NOW)
    page.goto(index + "#map", wait_until="domcontentloaded")
    page.clock.run_for(1000)
    page.wait_for_selector("body[data-ready='1']")
    if errors or not page.evaluate("visit === 1 && navigator.onLine && !!window.sfcT && "
                                   "!!navigator.serviceWorker.controller && !document.hidden"):
        raise RuntimeError(f"Missing visible Undo fixture or controller: {errors}")
    page.clock.run_for(7500)  # cross the scheduled boot retry
    if not automatic:
        undo.click(page, "[data-fb]")
        page.locator("#fbText").fill(RAW)
        page.locator("#fbSend").click()
    start = page.evaluate(STATE)
    require(start["held"] and len(start["posts"]) == 1 and start["queue"] == initial,
            "Expected exactly one intercepted send and unchanged queue")
    if automatic:
        require(start["posts"] == [item], "Retry changed the stored message")
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
    else:
        require(not start["enabled"] and start["draft"] == {"text": RAW}, "Pending draft or Send")
        page.locator("#fbClose").click()
        page.locator("#fbForm").wait_for(state="hidden")

    if refused:
        page.set_viewport_size({"width": 320, "height": 568})
        for button in ("#btnCatch", "#lfMore"):
            undo.click(page, button)
            page.clock.run_for(1500)
        undo.click(page, '#lfSpecies .lfgrp:not([data-g=recent]) button[data-s="Yellowtail"]')
        undo.click(page, "#lfSave")
        page.wait_for_selector("#toast .undo")
        undo.pending(page, "Logged Yellowtail")
        page.evaluate("""() => { sfcT.DB.del = () => new Promise((_, reject) => {
            window.refuseDelete = () => reject(new Error("Synthetic write failure"));
        }); }""")
    else:
        undo.route(page)
    page.evaluate("updateApp()")
    if refused:
        page.locator("#toast .undo").tap()
        page.clock.run_for(500)
        require(page.evaluate("visit === 1 && typeof refuseDelete === 'function'"), "Undo missed write")
        page.evaluate("refuseDelete()")
        page.wait_for_selector("#toast.saveError:not([hidden])")

    def protected():
        require(documents == [index], "Update interrupted notice")
        if refused:
            error = page.locator("#toast.saveError")
            require(error.is_visible() and error.inner_text() == "Couldn’t undo that on this phone.",
                    "Failed Undo warning replaced")
        else:
            undo.pending(page, "Closed without saving the route.")
            require(page.locator("#toast .undo").evaluate("""b => {
                const r=b.getBoundingClientRect();
                return !b.disabled && b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
            }"""), "Undo covered")

    protected()
    shown = page.evaluate("Date.now()")
    page.clock.run_for(500)
    protected()
    before = page.evaluate(STATE)
    require(before["held"] and before["posts"] == start["posts"] and before["queue"] == initial,
            "Missing reply hold, duplicate send or early queue change")
    page.evaluate("body => feedbackTrial.release(body)", reply)
    deadline = time.monotonic() + 3
    while True:
        protected()
        after = page.evaluate(STATE)
        if (after["consumed"] and not after["held"] and after["draft"] is None
                and bool(after["queue"]) == (name == "update-send-saved")):
            break
        require(time.monotonic() < deadline, "Reply did not settle with the expected draft and queue")
        page.wait_for_timeout(20)
    if after["queue"]:
        key = after["queue"][0].get("id")
        require(isinstance(key, str) and key and after["queue"] == [dict(start["posts"][0], id=key)],
                "Saved reply lost, changed or duplicated")
    protected()
    if restore:
        page.locator("#toast .undo").tap()
        page.clock.run_for(8000)
        require(page.locator("#routebar").is_visible() and "1 leg" in page.locator("#rbTotal").inner_text(),
                "Undo did not restore one leg")
    else:
        lifetime = 5000 if refused else 7000
        page.clock.run_for(lifetime - 501)
        protected()
        require(page.evaluate("Date.now()") - shown == lifetime - 1, "Notice clock drift")
        page.clock.run_for(501)
        try:
            undo.updated(page)
        except BrowserTimeout as exc:
            raise AssertionError("Deferred update did not finish after expiry") from exc
        page.clock.run_for(1000)
    visits = 1 if restore else 2
    require(documents == [index] * visits and page.evaluate("visit") == visits, "Wrong reload count")
    final = page.evaluate(STATE)
    require(final["posts"] == start["posts"] and final["queue"] == after["queue"] and not errors,
            f"Duplicate send, changed queue or page errors: {errors}")
    if refused:
        require([e["species"] for e in page.evaluate("sfcT.DB.all()")] == ["Yellowtail"],
                "Failed Undo changed saved catch")


def main():
    html = shell()
    yes, no = '{"success":true}', '{"success":false}'
    cases = [("retry", yes), ("other-window", yes),
             ("html", "<html>Sign in</html>"), ("string", '{"success":"true"}'), ("numeric", '{"success":1}'),
             ("true", yes), ("false", no), ("missing", "{}"), ("empty", ""),
             ("quota", None), ("twenty-first", None), ("offline-save", None),
             ("reopen", yes, "reopen"), ("in-place", yes, "edit"),
             ("spaces", yes, "spaces"), ("reopen-failed", no, "reopen"), ("reopen-refused", no, "reopen"), ("retry-refused", no),
             ("overlap-contact", yes, "reopen"), ("overlap-same", yes, "reopen"),
             ("in-place-failed", no, "edit")]
    cases += [("update-send-restore", yes), ("update-send-saved", no),
              ("update-retry-route", yes), ("update-retry-error", yes)]
    failed, incomplete = [], []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--disable-background-networking",
                                           "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            for case in cases:
                ctx = browser.new_context(service_workers="block", timezone_id="America/Los_Angeles",
                                          user_agent="Mozilla/5.0 (Linux) AppleWebKit/537.36 Chrome/125.0 Mobile Safari/537.36",
                                          viewport={"width":390,"height":844}, is_mobile=True,
                                          has_touch=True, reduced_motion="reduce")
                try:
                    exercise(ctx, html, *case)
                    print("PASS", case[0], flush=True)
                except AssertionError as exc:
                    failed.append(case[0])
                    print("FAIL", case[0], exc, flush=True)
                except Exception as exc:
                    incomplete.append(case[0])
                    print("INCOMPLETE", case[0], type(exc).__name__, str(exc)[:240], flush=True)
                finally:
                    ctx.close()
        finally:
            browser.close()
    print("Failed", failed, "Incomplete", incomplete, flush=True)
    return 2 if incomplete else int(bool(failed))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("INCOMPLETE", type(exc).__name__, str(exc)[:240], flush=True)
        sys.exit(2)
