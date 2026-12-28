"""Seeded offline browser walks. Each part owns an isolated profile with three tabs.

python -B tools/test_saved_data_walk.py --part restore --steps 40 --seed 6428 --out ../proof
"""
import argparse
import importlib
import json
from pathlib import Path
import random
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ORIGIN = "https://walk.test"
NOW = datetime(2027, 5, 1, 18, tzinfo=timezone.utc)
CHART = dict(built=NOW.isoformat(), days=["May 1"], sdays=[],
             grid=dict(lat0=32, lon0=-119, res=1, nx=3, ny=3),
             temp="t8:" + "Pz8/" * 3, depth="q8:" + "Pz8/" * 3,
             land=[], rings=[], brk=[], contFm=[], range=[60, 64], buoys=[], stats={},
             headline=dict(h1="Example chart", lede="", buoyEnd="May 1"))
PORTS = [dict(n="Example Harbor", lat=33, lon=-118, out=0, tide=None, z=[]),
         dict(n="Example Bay", lat=33.3, lon=-118.2, out=0, tide=None, z=[])]


class Walk:
    def __init__(self, args, log):
        self.web = args.web.resolve()
        self.root = args.out.resolve()
        self.seed = args.seed
        self.rng = random.Random(args.seed)
        self.part = args.part
        self.log = log
        self.count = 0
        self.errors = []
        self.pages = []
        self.blocked = 0

    def serve(self, route):
        u = urlsplit(route.request.url)
        if u.scheme != "https" or u.netloc != "walk.test" or route.request.method != "GET":
            self.blocked += 1
            return route.abort()
        data = {"/data/app.json": CHART, "/data/spots.json": {"ports": PORTS, "spots": []},
                "/data/mpa.json": {"areas": []}, "/data/storms.json": {"v": 1, "built": NOW.isoformat(), "storms": []}}
        if u.path in data:
            return route.fulfill(json=data[u.path])
        path = (self.web / (u.path.lstrip("/") or "index.html")).resolve()
        if path.is_relative_to(self.web) and path.suffix in (".html", ".js", ".css", ".woff2", ".png", ".webp", ".svg") and path.is_file():
            return route.fulfill(path=path, content_type="text/javascript" if path.suffix == ".js" else None)
        return route.fulfill(status=404, body="")

    def start(self, browser):
        ctx = browser.new_context(service_workers="block", offline=True, accept_downloads=True,
                                  viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                                  reduced_motion="reduce", timezone_id="America/Los_Angeles")
        self.context = ctx
        ctx.route("**/*", self.serve)
        if self.part == "restore":
            # Trigger the application's own update listener without a network install.
            ctx.add_init_script("""const worker = Object.assign(new EventTarget(), {
                controller: {}, register: async () => ({update: async () => {}})
            });
            Object.defineProperty(navigator, 'serviceWorker', {value:worker});""")
        ctx.add_init_script("""if (location.origin === 'https://walk.test') {
            for (const key of ['test','portSet','tipsSeen']) localStorage.setItem('sfc.'+key,'1');
            if (!localStorage.getItem('sfc.state')) localStorage.setItem('sfc.state','{"port":0}');
        }""")
        for i in range(3):
            page = ctx.new_page()
            page.on("pageerror", lambda e, i=i: self.errors.append([i, str(e)[:240]]))
            page.set_default_timeout(10000)
            page.goto(ORIGIN + "/index.html", wait_until="domcontentloaded")
            page.wait_for_selector("body[data-ready='1']", state="attached")
            self.pages.append(page)
        # Playwright's clock affects every tab. Suspend only the third renderer.
        self.pages[0].bring_to_front()
        self.sleeper = ctx.new_cdp_session(self.pages[2])
        self.sleep()

    def sleep(self):
        self.sleeper.send("Page.setWebLifecycleState", {"state": "frozen"})

    def wake(self):
        self.sleeper.send("Page.setWebLifecycleState", {"state": "active"})

    def step(self, label, expected, actual):
        self.count += 1
        ok = expected == actual and not self.errors
        record = dict(part=self.part, seed=self.seed, step=self.count, action=label, ok=ok)
        if not ok:
            record.update(expected=expected, actual=actual, errors=self.errors)
        print(json.dumps(record, sort_keys=True, default=str), file=self.log, flush=True)
        if not ok:
            raise AssertionError(f"mismatch at {self.part} step {self.count}: {label}")
        if self.count % 250 == 0:
            print(self.part, self.count, "passed", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--part", choices=["chart", "catch", "prefs", "restore"], required=True)
    p.add_argument("--seed", type=int, default=6428)
    p.add_argument("--steps", type=int, default=40)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--web", type=Path, default=Path(__file__).resolve().parents[1] / "web")
    args = p.parse_args()
    if args.steps < 1:
        p.error("steps must be positive")
    args.out.mkdir(parents=True, exist_ok=True)
    module = importlib.import_module("walk_" + args.part)
    with (args.out / "steps.jsonl").open("x", encoding="utf8") as log, sync_playwright() as pw:
        w = Walk(args, log)
        browser = pw.chromium.launch()
        try:
            w.start(browser)
            module.run(w, args.steps)
            assert w.count == args.steps and not w.errors, (w.count, w.errors)
            print(f"{args.part} seed {args.seed}: {w.count} passed, {w.blocked} external requests blocked")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
