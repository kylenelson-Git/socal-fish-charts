"""Synthetic round trips between two tabs, with a sleeping third reader."""
from datetime import datetime, timedelta, timezone
import json


def mark(i):
    t = datetime(2026, 5, 1, tzinfo=timezone.utc) + timedelta(minutes=i)
    return dict(name=f"Example {i}", lat=32.8 + (i % 100) / 1000, lon=-117.35 - (i // 100) / 1000,
                type="hazard" if i % 5 == 0 else "reef", note=f"Buoy {i} · 港", t=t.strftime("%Y-%m-%dT%H:%M:%S.000Z"))


def signature(rows):
    return sorted([[r.get(k) for k in ("name", "type", "lat", "lon", "note", "t")] for r in rows])


def saved(page):
    return signature(page.evaluate("JSON.parse(localStorage.getItem('sfc.marks') || '[]')"))


def restore(page, data):
    page.evaluate("async text => { await sfcT.imp.restore(text); }", data)


def download(page):
    with page.expect_download(timeout=10000) as result:
        page.locator("#setBackup").evaluate("b=>b.click()")
    return result.value.path().read_text(encoding="utf8")


def delete_mark(page, name):
    page.evaluate("""name => {
        document.querySelector('.tabs [data-tab="marks"]').click();
        const row = [...document.querySelectorAll('#markList li')].find(
            li => li.querySelector('.t')?.firstChild?.textContent === name);
        if (!row) throw Error('Missing mark before Delete: ' + name);
        row.querySelector('[data-del]').click();
    }""", name)


def run(w, steps):
    want = []
    files = []
    # Each prefix action spends one step, even when the walk ends mid-recovery.
    prefix = (("seed", 0), ("copy", 0), ("delete", 0), ("newer", 1),
              ("recover", 1), ("reload", 0), ("wake", 2), ("update", 1))
    for i in range(steps):
        if i < len(prefix):
            action, tab = prefix[i]
        else:
            action = w.rng.choices(["append", "copy", "reimport", "reload", "update", "wake"],
                                   weights=[15, 16, 46, 6, 6, 11])[0]
            tab = 2 if action == "wake" else w.rng.randrange(2)
        if action == "wake":
            w.wake()
        page = w.pages[tab]
        if action in ("seed", "newer", "append"):
            if action == "seed":
                additions = [mark(0), mark(1)]
            elif action == "newer":
                additions = [mark(2)]
            else:
                additions = [mark(len(want) + k) for k in range(w.rng.randint(1, 3))]
            restore(page, json.dumps(dict(app="socal-fish-charts", v=1, marks=additions)))
            want.extend(additions)
        elif action == "delete":
            delete_mark(page, want[0]["name"])
            removed = want.pop(0)
        elif action == "recover":
            restore(page, files[0])
            want.append(removed)
        elif action == "reimport":
            restore(page, w.rng.choice(files))
        elif action == "copy":
            files.append(download(page))
            files = files[-10:]
        elif action == "reload":
            page.reload(wait_until="domcontentloaded")
            page.wait_for_selector("body[data-ready='1']", state="attached")
        elif action == "update":
            with page.expect_navigation(wait_until="domcontentloaded", timeout=8000):
                page.evaluate("navigator.serviceWorker.dispatchEvent(new Event('controllerchange'))")
            page.wait_for_selector("body[data-ready='1']", state="attached")
        expected = signature(want)
        try:
            actual = saved(page)
            if actual == expected and action == "copy":
                actual = signature(json.loads(files[-1])["marks"])
            elif actual == expected and action in ("reload", "update", "wake"):
                actual = signature(json.loads(download(page))["marks"])
        finally:
            if action == "wake":
                w.sleep()
        w.step(f"{i+1} {action} tab {tab}", expected, actual)
