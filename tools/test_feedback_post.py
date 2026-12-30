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
    }""", dict(old=old, reject=name == "quota"))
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
    if name == "quota":
        require(after["attempts"] > 0, "Did not reach refused queue write")
    refused = name == "quota" or (name == "twenty-first" and queue == old)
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
    keep = RAW if refused else replacement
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


def main():
    html = shell()
    yes, no = '{"success":true}', '{"success":false}'
    cases = [("retry", yes), ("other-window", yes),
             ("html", "<html>Sign in</html>"), ("string", '{"success":"true"}'), ("numeric", '{"success":1}'),
             ("true", yes), ("false", no), ("missing", "{}"), ("empty", ""),
             ("quota", None), ("twenty-first", None), ("offline-save", None),
             ("reopen", yes, "reopen"), ("in-place", yes, "edit"),
             ("spaces", yes, "spaces"), ("reopen-failed", no, "reopen"),
             ("in-place-failed", no, "edit")]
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
