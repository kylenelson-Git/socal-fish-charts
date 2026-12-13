#!/usr/bin/env python3
"""After the deploy, the live site must serve the data files that were just published (Dec 13, 2026: from 19:25Z to 20:36Z
GitHub Pages served data/app.json, wind.json and landings.json with HTTP 200 and 0 bytes, although the run's bundle held whole
files, and nothing noticed). tools/live_check.py and the deploy job of daily.yml:
  A. manifest: the byte count of every data file in web/data, written by the build job as its output "data"
  B. check: each file fetched from the live site with a cache-busting query must answer 200, with exactly that many bytes, and
     parse as JSON; it asks again for a while (a fresh deploy takes a moment to reach every server), then names what failed
  C. daily.yml: the build job hands the manifest on; the deploy job checks, publishes the same bundle once more if anything
     failed, checks again, and ends the run with ::error:: naming the files if it still fails
  D. only our own site is asked: no NOAA or NWS address in the tool
Runs against a small web server on this machine.        python3 tools/test_live_check.py
"""
import http.server, json, os, re, subprocess, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
fails, passes = [], 0
def check(name, cond, info=""):
    global passes
    if cond: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}  {str(info)[-900:]}")

try: import live_check as LC
except ImportError as e: LC = None; check("the tool exists (tools/live_check.py)", False, e)

SERVE = {}   # path -> (status, body); changed by the checks below
SEEN = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        SEEN.append(self.path); path = self.path.split("?")[0]
        st, body = SERVE.get(path, (404, b"not found"))
        self.send_response(st); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_address[1]}/socal-fish-charts/"
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"): os.environ.pop(k, None)

if LC:
    # ---------- A. the manifest ----------
    d = Path(tempfile.mkdtemp(prefix="livecheck-"))
    files = {"app.json": json.dumps({"built": "x", "temp": "t8:" + "A" * 5000}).encode(), "wind.json": b'{"t": [1, 2, 3]}',
             "landings.json": b'{"trips": []}', "now.json": b'{"stations": []}'}
    for n, b in files.items(): (d / n).write_bytes(b)
    (d / "notes.txt").write_text("not data")
    man = LC.manifest(str(d))
    check("A1. the manifest lists every .json file in web/data with its byte count", man == {n: len(b) for n, b in files.items()}, man)
    out = subprocess.run([sys.executable, str(ROOT / "tools" / "live_check.py"), "manifest", str(d)], capture_output=True, text=True)
    check("A2. ... printed as one line of JSON (a job output)", out.returncode == 0 and json.loads(out.stdout) == man and out.stdout.count("\n") <= 1, out.stdout[:200] + out.stderr[-300:])

    def serve(**over):
        SERVE.clear()
        for n, b in files.items(): SERVE[f"/socal-fish-charts/data/{n}"] = (200, b)
        for n, v in over.items(): SERVE[f"/socal-fish-charts/data/{n.replace('_', '.')}"] = v

    # ---------- B. the check ----------
    serve(); SEEN.clear()
    bad = LC.check(BASE, man, wait=0, tag="t1")
    check("B1. everything served whole: no problems", bad == {}, bad)
    check("B2. ... each file asked once, with a cache-busting query", sorted(p.split("?")[0].rsplit("/", 1)[1] for p in SEEN) == sorted(man)
          and all("?" in p and "t1" in p for p in SEEN), SEEN)
    serve(app_json=(200, b""), wind_json=(200, b""), landings_json=(200, b""))   # what Pages did on Dec 13
    bad = LC.check(BASE, man, wait=0, tag="t2")
    check("B3. 200 with 0 bytes (the Dec 13 incident) fails, for each such file, saying 0 of N bytes", sorted(bad) == ["app.json", "landings.json", "wind.json"]
          and "0 bytes" in bad["app.json"] and str(len(files["app.json"])) in bad["app.json"], bad)
    serve(wind_json=(200, b'{"t": [1, 2, 9]}'[:-1] + b"x"))   # right size, not JSON
    bad = LC.check(BASE, man, wait=0, tag="t3")
    check("B4. the right size but not valid JSON fails", list(bad) == ["wind.json"] and "JSON" in bad["wind.json"], bad)
    serve(now_json=(404, b"nope"))
    bad = LC.check(BASE, man, wait=0, tag="t4")
    check("B5. a missing file (404) fails with its status", list(bad) == ["now.json"] and "404" in bad["now.json"], bad)
    serve(landings_json=(200, b'{"trips": [1]}'))
    bad = LC.check(BASE, man, wait=0, tag="t5")
    check("B6. a whole file of another size (an older or newer copy) fails", list(bad) == ["landings.json"], bad)
    serve(app_json=(200, b""))
    def heal(): time.sleep(2.5); SERVE["/socal-fish-charts/data/app.json"] = (200, files["app.json"])
    threading.Thread(target=heal, daemon=True).start(); SEEN.clear(); t = time.time()
    bad = LC.check(BASE, man, wait=20, every=1, tag="t6")
    check("B7. a file that comes right within the wait passes, and only the failing file is asked again", bad == {} and time.time() - t < 15
          and sum("app.json" in p for p in SEEN) >= 2 and sum("now.json" in p for p in SEEN) == 1, (bad, SEEN))
    serve(app_json=(200, b"")); t = time.time()
    bad = LC.check(BASE, man, wait=3, every=1, tag="t7")
    check("B8. ... and one that stays wrong fails once the wait is over", list(bad) == ["app.json"] and 1.5 < time.time() - t < 10, (bad, time.time() - t))
    # the command line, as the deploy job runs it
    serve(app_json=(200, b""), wind_json=(200, b""))
    gh = Path(d) / "gh_out"
    run = lambda *extra: subprocess.run([sys.executable, str(ROOT / "tools" / "live_check.py"), "check", BASE, json.dumps(man), "--wait", "0", *extra],
                                         capture_output=True, text=True, env={**os.environ, "GITHUB_OUTPUT": str(gh)})
    r = run()
    check("B9. command line: a failure exits 1 with a ::warning:: naming the files, and writes them to the step's output", r.returncode == 1
          and re.search(r"::warning::.*app\.json.*wind\.json", r.stdout) and "bad=app.json wind.json" in gh.read_text(), (r.returncode, r.stdout[-400:]))
    r = run("--final")
    check("B10. ... with --final (after the second publish), an ::error:: naming the files", r.returncode == 1 and re.search(r"::error::.*app\.json.*wind\.json", r.stdout), r.stdout[-400:])
    serve(); r = run()
    check("B11. ... and all whole: exit 0 and one line saying how many files were checked", r.returncode == 0 and re.search(r"4 data files", r.stdout), r.stdout[-300:])

# ---------- C. daily.yml ----------
yml = (ROOT / ".github" / "workflows" / "daily.yml").read_text()
dep = yml[yml.index("\n  deploy:"):]
check("C1. the build job writes the manifest as its output 'data', after the last data step and before the upload",
      re.search(r"outputs:\n\s+pages: .*\n\s+data: \$\{\{ steps\.manifest\.outputs\.data \}\}", yml) and "python3 tools/live_check.py manifest web/data" in yml
      and yml.index("tools/live_check.py manifest") < yml.index("actions/upload-pages-artifact") and yml.index("tools/live_check.py manifest") > yml.index("python3 heads.py"))
check("C2. the deploy job checks the live site right after publishing", "tools/live_check.py check" in dep and dep.index("id: deployment") < dep.index("tools/live_check.py check")
      and "needs.build.outputs.data" in dep)
check("C3. ... publishes the same bundle once more when the check fails, and checks again with --final",
      dep.count("uses: actions/deploy-pages@v5") == 2 and re.search(r"if: steps\.live\.outcome == 'failure'\n\s+uses: actions/deploy-pages@v5", dep)
      and re.search(r"if: steps\.live\.outcome == 'failure'\n(?:.*\n){0,4}.*live_check\.py check.*--final", dep) and "continue-on-error: true" in dep[dep.index("id: live"):dep.index("id: live") + 300])
check("C4. ... with the tool checked out on its own (the deploy job has no repository otherwise)", re.search(r"sparse-checkout: tools/live_check\.py", dep))

# ---------- D. only our own site ----------
src = (ROOT / "tools" / "live_check.py").read_text() if (ROOT / "tools" / "live_check.py").exists() else ""
check("D1. the tool asks no NOAA or NWS address", src and not re.search(r"noaa\.gov|weather\.gov|nasa\.gov", src))

srv.shutdown()
print(f"{passes} passed, {len(fails)} failed")
print("ALL PASS" if not fails else f"FAIL {fails}")
sys.exit(1 if fails else 0)
