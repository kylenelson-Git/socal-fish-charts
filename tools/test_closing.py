#!/usr/bin/env python3
"""Closing the public data files (requirement "Ocean data only for people who paid", part 3, criteria 17 to 21; plans/closing-public-files.md).
Everything here does nothing until it is switched on.
  A. the last copy from our private storage: whole or not at all, into a folder the build's scripts read
  B. without the setting, every script reads the live site as it always has; with it, that folder, and no script asks our site for a file
  C. a rehearsal with recorded files and the public ones gone: the three kinds of build, with every outside source refusing
  D. what stays public: a list, and nothing that isn't on it
  E. the hand-over between two machines on GitHub: sealed, so a build copy anyone can download opens for nobody else
  F. files made by other jobs (past days, the accuracy log, kelp) kept in the private storage: never fewer, never a changed record
  G. the old address is looked at after the day: a paid file still open there is an error
Made-up storage and recorded files on this machine: no network.        python3 tools/test_closing.py
"""
import contextlib, datetime as dt, gzip, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile, threading, http.server, functools
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "pipeline")]
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY", "SFC_LIVE_BASE", "GITHUB_REPOSITORY"): os.environ.pop(k, None)
fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "\n     " + str(info)[-1200:]))
    if not cond: fails.append(name)
def done(): print("ALL PASS" if not fails else f"FAILS: {fails}"); sys.exit(1 if fails else 0)

import private_copy as PC, lanes, live_check
from standin_storage import S, NOW, KEY, SECRET, URL, build, save, fresh, same, later, iso, PNG
try: import sealed
except ImportError as e: check("the hand-over tool exists (tools/sealed.py)", False, e); done()

TMP = Path(tempfile.mkdtemp(prefix="saltwater-dashboard-closing-")); FIX = ROOT / "tools" / "fixtures" / "data-2026-12-11"
ENV = {"PRIVATE_URL": URL, "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET}
files_in = lambda d: {str(p.relative_to(d)): p.read_bytes() for p in Path(d).rglob("*") if p.is_file()}
def tool(mod, *a, env=None, now=None):
    out = io.StringIO(); kw = {"now": now or (lambda: NOW[0]), "pause": lambda s: None} if mod is PC else {}
    S.seen.clear()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out): rc = mod.main(["x", *map(str, a)], ENV if env is None else env, **kw)
    return rc, out.getvalue()
def new(name): d = TMP / name; shutil.rmtree(d, ignore_errors=True); return d

# ---------- A ----------
fresh(); site = build(); save(site); d = new("a1"); rc, out = tool(PC, "pull", d)
want = {k: v for k, v in files_in(site).items() if re.fullmatch(r"data/[^/]+", k)}
check("A1. the hourly files of the build saved last, byte for byte, and a mark that they're all there", rc == 0 and {k: v for k, v in files_in(d).items() if k != "whole.json"} == want and json.loads((d / "whole.json").read_text())["built"][:16] + "Z" == iso(later(0)), out)
check("A2. it only reads", {m for m, _ in S.seen} == {"GET"}, S.seen)
d = new("a3"); rc, out = tool(PC, "pull", d, "--only", "stamps,now,nothing"); check("A3. only the named ones, when asked; a name that isn't in the build is just not there", rc == 0 and set(files_in(d)) == {"data/stamps.json", "data/now.json", "whole.json"}, (out, files_in(d).keys()))
def pull_with(fault=None, items=None, name="a4"):
    fresh(); save(build()); S.fault = fault
    if items: items(S.items)
    d = new(name); rc, out = tool(PC, "pull", d); S.fault = None; return rc, out, d
for i, (what, fault, items) in enumerate((("no answer", lambda m, k, b: 503, None), ("a key that is refused", lambda m, k, b: 403, None), ("nothing saved yet", None, lambda it: it.clear()),
        ("a list that can't be read", None, lambda it: it.update({"now.json": (b"{oops", NOW[0])})), ("a named file that is gone", None, lambda it: it.pop(next(k for k in it if k.startswith("f/")))),
        ("a file whose bytes changed", None, lambda it: [it.update({k: (b"x" + it[k][0][1:], NOW[0])}) for k in list(it) if k.startswith("f/")]))):
    rc, out, d = pull_with(fault, items); check(f"A4.{i + 1} {what}: no folder at all, a warning, and exit 1", rc == 1 and not d.exists() and "::warning::" in out and SECRET not in out, (rc, out, d.exists()))
def evil(it): t = json.loads(it["now.json"][0]); t["files"]["data/../../../evil.json"] = t["files"]["data/now.json"]; it["now.json"] = (json.dumps(t).encode(), NOW[0])
rc, out, d = pull_with(None, evil); check("A5. a name that leads out of the folder is refused", rc == 1 and not d.exists() and not (TMP.parent / "evil.json").exists(), out)
fresh(); save(build()); d = new("a6"); (d / "data").mkdir(parents=True); (d / "data" / "old.json").write_text("{}"); rc, out = tool(PC, "pull", d)
check("A6. into a folder that was used before: replaced whole, nothing old left", rc == 0 and "data/old.json" not in files_in(d), files_in(d).keys())
S.fault = lambda m, k, b: 503; rc, out = tool(PC, "pull", d); S.fault = None; check("A7. ... and gone when the new one can't be had: yesterday's copy never passes for the last one", rc == 1 and not d.exists(), out)

# ---------- B ----------
SITE_ENV = {"GITHUB_REPOSITORY": "someone/some-app"}
NAMES = {"bait": "bait.json", "baja": "baja.json", "check": None, "currents": "currents.json", "forecast_currents": "curfc.json", "landings": "landings.json", "now": "now.json", "storms": "storms.json", "tides": "tides.json", "wind": "wind.json"}
check("B1. no setting: the live site, whoever's repository it is", lanes.live_base(SITE_ENV) == "https://someone.github.io/some-app/")
src = {n: (ROOT / "pipeline" / f"{n}.py").read_text() for n in NAMES}
check("B2. one place builds that address: no script has one of its own", not [n for n, t in src.items() if re.search(r"\.github\.io/\{", t)], [n for n, t in src.items() if re.search(r"\.github\.io/\{", t)])
others = [p.name for p in (ROOT / "pipeline").glob("*.py") if p.name != "lanes.py" and re.search(r"github\.io/\{", p.read_text())]; check("B3. ... nor any other in pipeline/", not others, others)
last = TMP / "last"; shutil.rmtree(last, ignore_errors=True); (last / "data").mkdir(parents=True)
for f in FIX.glob("*.json"):
    if f.name != "MANIFEST.json": shutil.copy2(f, last / "data" / f.name)
(last / "data" / "tides.json").write_text('{"v":1,"st":{}}')   # (the weekly tide file isn't in the pinned data, on purpose: its README)
(last / "data" / "daypass-baja.json").write_text('{"v":1,"region":"baja","pass":null}')   # (nor is Baja's single pass, which 0.37.9 added)
(last / "whole.json").write_text("{}"); LAST = last.as_uri() + "/"
g = lambda n: lanes.get(f"{LAST}data/{n}?t=123", tries=1)
check("B4. a file of that folder answers as the live site would", g("wind.json") == (200, (FIX / "wind.json").read_bytes()), g("wind.json")[0])
check("B5. one that isn't in it is a 404, as there", g("nothing.json") == (404, b""), g("nothing.json"))
(last / "whole.json").unlink(); check("B6. a folder without its mark is no answer: nothing is taken for missing on its word, and nothing of it is used", g("nothing.json") == (None, b"") and g("wind.json") == (None, b""), (g("nothing.json"), g("wind.json")[0])); (last / "whole.json").write_text("{}")

# every script's own way to the last copy, in a process of its own where no outside request can be made
BLOCK = "import socket, sys, os\nasked = []\ndef no(self, a, *r):\n    print('ASKED', a, file=sys.stderr); raise OSError('blocked here')\nsocket.socket.connect = no; socket.socket.connect_ex = no\n_g = socket.getaddrinfo\ndef gi(h, *a, **k):\n    print('ASKED', h, file=sys.stderr); raise OSError('blocked here')\nsocket.getaddrinfo = gi\nimport time; time.sleep = lambda s: None\n"
def run(code, base, cwd=None, env=None):
    p = subprocess.run([sys.executable, "-c", BLOCK + "sys.path.insert(0, %r)\n" % str(ROOT / "pipeline") + code], capture_output=True, text=True, timeout=100, cwd=cwd or ROOT / "pipeline",
                       env={**{k: v for k, v in os.environ.items() if k not in ("SFC_LIVE_BASE",)}, **SITE_ENV, **({"SFC_LIVE_BASE": base} if base else {}), "GITHUB_ACTIONS": "", **(env or {})})
    return p
CALL = {"bait": "bait.live_copy()", "baja": "json.dumps(baja.live())", "check": "check.live_copy('app.json')", "currents": "json.dumps(currents.live_copy())", "landings": "landings.live_copy()", "wind": "wind.live_copy()", "tides": "tides.live_copy()"}
jobs = {}
with __import__("concurrent.futures").futures.ThreadPoolExecutor(3) as pool:
    for n, c in CALL.items():
        code = f"import json, {n}\nr = {c}\nr = r.decode() if isinstance(r, bytes) else r\nprint('GOT', len(json.loads(r) or {{}}) if r else r)"
        jobs[n] = (pool.submit(run, code, LAST), pool.submit(run, code, None))
for n, (a, b) in jobs.items():
    a, b = a.result(), b.result(); name = NAMES[n] or "app.json"
    check(f"B7. {n}.py reads its last copy in the folder, and asks nobody", f"GOT {len(json.loads((last / 'data' / name).read_bytes()))}" in a.stdout and "ASKED" not in a.stderr, a.stdout[-300:] + a.stderr[-600:])
    check(f"B8. ... and without the setting asks someone.github.io", "someone.github.io" in b.stderr, b.stderr[-600:])

# ---------- C ----------
def tree():
    """A folder of its own with the pipeline and the app's committed data, so a script writes there."""
    t = Path(tempfile.mkdtemp(prefix="tree-", dir=TMP)); shutil.copytree(ROOT / "pipeline", t / "pipeline", ignore=shutil.ignore_patterns("in", "buoys", "__pycache__")); shutil.copytree(ROOT / "web" / "data", t / "web" / "data", ignore=shutil.ignore_patterns("past"))
    (t / "pipeline" / "in").mkdir(); return t
# the recorded day, moved to now, so the ages the scripts look at are today's
T0 = dt.datetime.now(dt.timezone.utc); ago = lambda h: (T0 - dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%MZ")
def touch(n, **k): p = last / "data" / n; j = json.loads(p.read_text()); j.update(k); p.write_text(json.dumps(j, separators=(",", ":")))
touch("storms.json", built=ago(1)); touch("bait.json", built=ago(3)); touch("landings.json", built=ago(3)); touch("now.json", built=ago(1)); touch("curfc.json", t0h=int(T0.timestamp() / 3600) - 3)
(last / "data" / "stamps.json").write_text(json.dumps({"v": 1, "built": ago(1), "lane": "full", "by": "timer", "lanes": {"quick": ago(1), "hourly": ago(1), "full": ago(1)}, "timer": ago(1), "sat": {"x": ago(30)}, "feeds": {}}))
def script(t, name, *args, env=None, base=LAST):
    return run(f"import runpy; sys.argv = [{name!r}] + {list(args)!r}; runpy.run_path({name!r}, run_name='__main__')", base, cwd=t / "pipeline", env=env)
kept = lambda t, n: same(lambda: json.loads((t / "web" / "data" / n).read_bytes()) == json.loads((last / "data" / n).read_bytes()))
for lane_ in ("quick", "hourly"):
    t = tree(); p = script(t, "lanes.py", "carry", env={"SFC_LANE": lane_})
    check(f"C1. the {lane_} build takes the rest from the private copy, asking nobody", p.returncode == 0 and all(kept(t, n) for n in lanes.CARRY[lane_]) and "ASKED" not in p.stderr, p.stdout[-600:] + p.stderr[-500:])
t = tree(); p = script(t, "lanes.py", "carry", env={"SFC_LANE": "quick"}, base=(TMP / "not there").as_uri() + "/")
check("C2. the private copy can't be had: the quick build stops, so nothing goes out half", p.returncode == 1 and "::error::" in p.stdout, p.stdout[-500:])
t = tree(); runs = {}
with __import__("concurrent.futures").futures.ThreadPoolExecutor(3) as pool:
    for n in ("bait", "landings", "storms", "now", "forecast_currents"): runs[n] = pool.submit(script, t, f"{n}.py", env={"SFC_FISH_COUNTS": "1"})
trips = lambda d: json.loads((d / "data" / "landings.json").read_text())["trips"]   # (landings.py writes its file anew from the last one's trips)
for n, r in runs.items():
    p = r.result(); check(f"C3. a full build, {n}.py's own source refusing: the private last good copy goes out", (kept(t, NAMES[n]) if n != "landings" else same(lambda: trips(t / "web") == trips(last))) and "someone.github.io" not in p.stderr, p.stdout[-500:] + p.stderr[-700:])
t = tree()
for f in FIX.glob("*.json"):
    if f.name not in ("MANIFEST.json", "history.json"): shutil.copy2(last / "data" / f.name if (last / "data" / f.name).exists() else f, t / "web" / "data" / f.name)
(t / "web" / "data" / "storms.json").write_text('{"v": 1, "storms": "broken"}'); p = script(t, "check.py")
check("C4. a new file that fails the publish checks is replaced by the private copy's, asking nobody", kept(t, "storms.json") and "ASKED" not in p.stderr, p.stdout[-900:] + p.stderr[-500:])
p = script(t, "lanes.py", "stamp", env={"SFC_LANE": "hourly"}); st = json.loads((t / "web" / "data" / "stamps.json").read_text())
check("C5. the time file carries the last build's times on from the private copy", p.returncode == 0 and st["lanes"]["full"] == ago(1) and st["sat"] == {"x": ago(30)}, st)
older = json.loads((last / "data" / "stamps.json").read_text()); site_ = {**older, "lanes": {"quick": ago(0), "hourly": ago(0), "full": ago(0.5)}}; seen_ = []
def two_(u, **k): seen_.append(u); return (200, json.dumps(site_ if u.startswith("https://someone.github.io/") else older).encode())
(TMP / "s" / "data").mkdir(parents=True); st = lanes.stamp_main({**SITE_ENV, "SFC_LANE": "quick", "SFC_LIVE_BASE": LAST}, data=str(TMP / "s" / "data"), here=str(TMP / "s"), getter=two_)
check("C5b. ... but when a build ran is taken from the public one: after a failed save the timer doesn't start the full build over and over", st["lanes"]["full"] == ago(0.5), (st, seen_))
p = run("import lanes, datetime as dt\nlanes.get = lambda u, **k: (200, open(%r, 'rb').read()) if u == 'https://someone.github.io/some-app/data/stamps.json' or u.startswith('https://someone.github.io/some-app/data/stamps.json?') else (404, b'')\nlanes.main(['age'])" % str(last / "data" / "stamps.json"), None)
check("C6. how old the last build is can be told from the public time file", p.stdout.strip() in ("60", "61"), p.stdout + p.stderr[-400:])
p = run("import lanes\nlanes.get = lambda u, **k: (None, b'')\nlanes.main(['age'])", None); check("C7. ... and when it can't, it's old: a build starts", p.stdout.strip() == "9999", p.stdout + p.stderr[-300:])

# ---------- D ----------
committed = {p.name for p in (ROOT / "web" / "data").glob("*.json") if subprocess.run(["git", "ls-files", "--error-unmatch", str(p)], cwd=ROOT, capture_output=True).returncode == 0} if (ROOT / ".git").exists() else None
check("D1b. the tide file is free too: a phone without it would ask NOAA itself, 26 requests a day", "tides.json" in sealed.PUBLIC and "tides.json" not in sealed.BUILT)
if committed: check("D1. every committed data file is decided on: the list, or paid (the day's chart)", committed - {"app.json"} <= sealed.PUBLIC, sorted(committed - {"app.json"} - sealed.PUBLIC))
LIVE = {"app", "currents", "curfc", "pastcur", "now", "history", "wind", "bait", "landings", "kelp", "baja", "storms", "accuracy", "status", "sea-height", "daypass", "daypass-baja"}   # what the jobs build (scb's server/data.ts, LIVE, and the feeds' status)
check("D2. nothing the jobs build is on it but the time file", not {f"{n}.json" for n in LIVE} & sealed.PUBLIC and "stamps.json" in sealed.PUBLIC, sealed.PUBLIC)
pack = io.BytesIO()
with __import__("zipfile").ZipFile(pack, "w") as z: z.writestr("main/index.json", b"{}")
CARRY = pack.getvalue()
def whole_site():
    w = Path(tempfile.mkdtemp(prefix="web-", dir=TMP)); shutil.copytree(last / "data", w / "data"); shutil.copy2(ROOT / "web" / "data" / "mpa.json", w / "data" / "mpa.json")
    for n, b in {"index.html": b"<html>", "app.js": b"//", "data/past/index.json": b'{"v":1}', "data/past/2026/2026-01-01.json.gz": gzip.compress(b'{"d":1}'), "tiles/kelp/14/2700/6513.png": PNG, "tiles/rock/9/84/1.png": PNG,
                 "data/newthing.json": b"{}", "data/deep/er.json": b"{}", "data/temp-loop/main/index.json": b"{}", "data/temp-loop/carry.zip": CARRY, "data/fine/main.json": b"{}", "data/sea-height.json": b"{}", "data/daypass.json": b"{}", "data/daypass-baja.json": b"{}", "data/chart.json": b"{}", "data/kelp.json": b"{}"}.items(): (w / n).parent.mkdir(parents=True, exist_ok=True); (w / n).write_bytes(b)
    return w
w = whole_site(); rc, out = tool(sealed, "public", w); left = set(files_in(w))
check("D3. what is left to publish: the app, the charts and the time file", rc == 0 and {"index.html", "app.js", "tiles/rock/9/84/1.png", "data/mpa.json", "data/stamps.json", "data/chart.json"} <= left, left)
check("D4. ... no past days, no kelp, no data file of the day, and none that nobody has decided on", not [f for f in left if f.startswith("tiles/kelp") or f.startswith("data/") and f[5:] not in sealed.PUBLIC], left)
check("D5. what nobody has decided on is named", "newthing.json" in out and "::warning::" in out and not re.search("temp-loop|fine|sea-height|daypass", out.split("::warning::")[1]) and "wind.json" not in out.split("::warning::")[1], out)
w = whole_site(); shutil.rmtree(w / "data"); (w / "data").symlink_to(last / "data"); rc, out = tool(sealed, "public", w); check("D6. a data folder that is a link is refused: nothing outside is deleted, and nothing is published", rc == 1 and (last / "data" / "wind.json").exists(), out)
log = new("said.txt"); log.write_text("coolest 61.2 at 32.70, -117.40\n::warning::No wind forecast this run\nwarmest 66.0\n  ::error::not at the start of a line\n::error::The build stopped\n::add-mask::x\n"); rc, out = tool(sealed, "said", log)
check("D7. of what a closed build says, the public log gets the warnings and how many lines there were", rc == 0 and "::warning::No wind forecast this run" in out and "::error::The build stopped" in out and "61.2" not in out and "66.0" not in out and "mask" not in out and "6 lines" in out, out)
log = new("said2.txt"); log.write_text("::warning::app.json failed the publish checks: worst is 46266 at 3.3°F; Made-up Buoy waterF=97.3; 12 yellowtail, 4 kn; newest hour is 2026-12-11T17:00Z, day 2026-12-10 (exit 2, HTTP 503, HTTP Error 403)\n"); rc, out = tool(sealed, "said", log)
check("D7b. a warning's own numbers may be readings: only dates, times and error codes go in the public log", not re.search(r"46266|3\.3|97|12 yellow|4 kn", out) and "app.json failed the publish checks" in out and "waterF=#" in out and all(x in out for x in ("2026-12-11T17:00Z", "2026-12-10", "exit 2", "HTTP 503", "HTTP Error 403")), out)
rc, out = tool(sealed, "said", TMP / "none.txt"); check("D8. ... and no file yet is no error", rc == 0, out)

# ---------- E ----------
w = whole_site(); box = TMP / "sealed.bin"; READ = {"PRIVATE_SECRET": "made-up-read-secret-0011223344556677"}
rc, out = tool(sealed, "seal", box, w, "data", "tiles/kelp", env=READ); raw = box.read_bytes() if box.exists() else b""
check("E1. sealed: one file, with nothing readable in it", rc == 0 and len(raw) > 1000 and not any(x in raw for x in (b"wind", b"ustar", b"past", b"\x1f\x8b\x08\x00\x00\x00\x00\x00", b"IEND")), out)
o = new("open1"); rc, out = tool(sealed, "open", box, o, env=READ); want = {k: v for k, v in files_in(w).items() if k.startswith(("data/", "tiles/kelp/"))}
check("E2. opened with the same key: every file, byte for byte, and no other", rc == 0 and files_in(o) == want, out)
for what, bad, env in (("another key", raw, {"PRIVATE_SECRET": "another-made-up-secret-998877665544"}), ("one byte changed", raw[:-50] + bytes([raw[-50] ^ 1]) + raw[-49:], READ), ("cut off", raw[:-1000], READ), ("another salt", raw[:10] + bytes([raw[10] ^ 1]) + raw[11:], READ), ("empty", b"", READ)):
    (TMP / "bad.bin").write_bytes(bad); o = new("open2"); rc, out = tool(sealed, "open", TMP / "bad.bin", o, env=env); check(f"E3. {what}: refused, and nothing written", rc == 1 and not o.exists() and "::error::" in out, (rc, out))
tool(sealed, "seal", TMP / "again.bin", w, "data", "tiles/kelp", env=READ); check("E4. sealing the same files again gives other bytes", (TMP / "again.bin").read_bytes() != raw)
tool(sealed, "seal", TMP / "one.bin", w, "data/kelp.json", "tiles/kelp", "nothere", env=READ); o = new("open4"); rc, out = tool(sealed, "seal", TMP / "one.bin", w, "data/kelp.json", "tiles/kelp", "nothere", env=READ); tool(sealed, "open", TMP / "one.bin", o, env=READ)
check("E4b. a part may be one file; one that isn't there is named", rc == 0 and "data/kelp.json" in files_in(o) and "tiles/kelp/14/2700/6513.png" in files_in(o) and "nothere" in out, (out, files_in(o).keys()))
for env in ({}, {"PRIVATE_SECRET": "short"}): rc, out = tool(sealed, "seal", TMP / "none.bin", w, "data", env=env); check(f"E5. no key, or one far too short ({len(env)}): nothing is sealed, so nothing can go up open", rc == 1 and not (TMP / "none.bin").exists(), out)
check("E6. the key is never in a message", READ["PRIVATE_SECRET"] not in out)
(w / "data" / "link.json").symlink_to("/etc/hostname"); rc, out = tool(sealed, "seal", TMP / "link.bin", w, "data", env=READ); check("E7. a link among the files is refused", rc == 1 and not (TMP / "link.bin").exists(), out); (w / "data" / "link.json").unlink()
seen = []; real = subprocess.run
def spy(cmd, **k): seen.append(" ".join(map(str, cmd))); return real(cmd, **k)
sealed.subprocess.run = spy; tool(sealed, "seal", TMP / "spy.bin", w, "data", env=READ); sealed.subprocess.run = real
check("E8. no key on a command line, where other programs could read it", seen and not any(READ["PRIVATE_SECRET"] in s or re.search(r"\b[0-9a-f]{64}\b", s) for s in seen), seen)
o = new("open3"); tool(sealed, "open", box, o, env=READ); fresh(); NOW[0] = dt.datetime.now(dt.timezone.utc); rc, out = tool(PC, "save", o, "--expect", json.dumps(live_check.manifest(w / "data")))
check("E9. what was sealed and opened can be saved whole, by the build's own count", rc == 0 and "saved whole" in out, out)

# ---------- F ----------
fresh(); a = new("past"); (a / "past" / "2026").mkdir(parents=True); (a / "past" / "index.json").write_text('{"v":1}'); [(a / "past" / "2026" / f"2026-01-0{i}.json.gz").write_bytes(gzip.compress(b'{"d":%d}' % i, mtime=0)) for i in range(1, 6)]
o = new("k0"); rc, out = tool(PC, "kept", "past", o); check("F1. nothing kept yet is said apart from a failure (exit 3)", rc == 3 and not o.exists(), (rc, out))
rc, out = tool(PC, "keep", "past", a); o = new("k1"); rc2, out2 = tool(PC, "kept", "past", o); check("F2. kept and read back, byte for byte", rc == rc2 == 0 and files_in(o) == files_in(a), out + out2)
n = len(S.items); rc, out = tool(PC, "keep", "past", a); check("F3. nothing changed: nothing is sent", rc == 0 and not [1 for m, k in S.seen if m == "PUT"] and len(S.items) == n, S.seen)
b = new("less"); shutil.copytree(a, b); (b / "past" / "2026" / "2026-01-03.json.gz").unlink(); before = dict(S.items); rc, out = tool(PC, "keep", "past", b); check("F4. a day fewer is refused, and what is kept stays", rc == 1 and S.items == before and "2026-01-03" in out, out)
e = new("empty"); e.mkdir(); rc, out = tool(PC, "keep", "past", e); check("F5. so is an empty folder", rc == 1 and S.items == before, out)
(b / "data").mkdir(); (b / "data" / "kelp.json").write_text("{}"); rc, out = tool(PC, "keep", "kelp", b); c = new("kelp2"); (c / "data").mkdir(parents=True); (c / "data" / "kelp.json").write_text("{}"); rc2, out2 = tool(PC, "keep", "kelp", c); check("F6. a new week's kelp may have other squares", rc == rc2 == 0, out + out2)
L = new("acc"); (L / "accuracy" / "log").mkdir(parents=True); log = L / "accuracy" / "log" / "2027-04.jsonl"; log.write_text('{"a":1}\n'); (L / "accuracy" / "summary.json").write_text('{"v":1}'); tool(PC, "keep", "accuracy", L)
log.write_text('{"a":1}\n{"a":2}\n'); (L / "accuracy" / "summary.json").write_text('{}'); rc, out = tool(PC, "keep", "accuracy", L); check("F7. the accuracy log grows; its summary may change", rc == 0, out)
before = dict(S.items); log.write_text('{"a":9}\n{"a":2}\n{"a":3}\n'); rc, out = tool(PC, "keep", "accuracy", L); check("F8. a line already written can't change", rc == 1 and S.items == before and "2027-04.jsonl" in out, out)
log.write_text('{"a":1}\n'); rc, out = tool(PC, "keep", "accuracy", L); check("F9. nor can one be lost", rc == 1 and S.items == before, out)
S.items["k/accuracy.json"] = (b"{oops", NOW[0]); before = dict(S.items); log.write_text('{"a":1}\n{"a":2}\n{"a":3}\n'); rc, out = tool(PC, "keep", "accuracy", L); check("F10. a list that can't be read is never written over", rc == 1 and S.items == before, out)
o = new("k2"); rc, out = tool(PC, "kept", "accuracy", o); check("F11. ... and reading it is a failure, not \"nothing kept yet\"", rc == 1 and not o.exists(), (rc, out))
fresh(); tool(PC, "keep", "past", a); S.fault = lambda m, k, b: 503 if m == "PUT" and k == "k/past.json" else None; (a / "past" / "2026" / "2026-01-06.json.gz").write_bytes(gzip.compress(b'{"d":6}', mtime=0)); rc, out = tool(PC, "keep", "past", a); S.fault = None
o = new("k3"); rc2, _ = tool(PC, "kept", "past", o); check("F12. a save that breaks off leaves the last one whole", rc == 1 and rc2 == 0 and len(files_in(o)) == 6, (rc, rc2, out))
for i in range(1, 9): NOW[0] = later(60 * 24 * i); (a / "past" / "2026" / f"2026-02-0{i}.json.gz").write_bytes(gzip.compress(b'{"d":2%d}' % i, mtime=0)); rc, out = tool(PC, "keep", "past", a); assert rc == 0, out
packs = [k for k in S.items if k.startswith("k/past/")]; check("F13. older versions go after a few days, never the last two", 2 <= len(packs) <= 5, packs)
NOW[0] = later(60 * 24 * 20); was = json.loads(S.items["k/past.json"][0])["pack"][0]; (a / "past" / "index.json").write_text('{"v":2}'); tool(PC, "keep", "past", a); packs = [k for k in S.items if k.startswith("k/past/")]
check("F13b. ... also when the last save was long ago: the one before stays", len(packs) == 2 and f"k/past/{was}" in packs, packs)
save(build(iso(NOW[0])), now=NOW[0]); save(build(iso(NOW[0] + dt.timedelta(hours=9))), now=NOW[0] + dt.timedelta(hours=9)); check("F14. the hourly save's own tidying never touches them", [k for k in S.items if k.startswith("k/past/")] == packs and "k/past.json" in S.items)
rc, out = tool(PC, "keep", "other", a); check("F15. only the three names it knows", rc == 2 or rc == 1, out)
evil_dir = new("evil"); evil_dir.mkdir(); (evil_dir / "x").symlink_to("/etc/hostname"); rc, out = tool(PC, "keep", "kelp", evil_dir); check("F16. a link is refused", rc == 1, out)
for what, path, bad in (("a past day emptied", "past/2026/2026-01-02.json.gz", b""), ("a past day cut off", "past/2026/2026-01-02.json.gz", gzip.compress(b'{"d":2}')[:-9]), ("the list of days emptied", "past/index.json", b""), ("a hidden folder (.git)", ".git/config.json", b"{}"), ("a file of a kind nobody keeps", "README.md", b"x")):
    f = new("bad"); shutil.copytree(a, f); (f / path).parent.mkdir(parents=True, exist_ok=True); (f / path).write_bytes(bad); before = dict(S.items); rc, out = tool(PC, "keep", "past", f)
    check(f"F17. {what}: refused, and what is kept stays", rc == 1 and S.items == before, out)
L = new("acc2"); L.mkdir(); (L / "log.jsonl").write_text('{"a":1}\n{"a":'); rc, out = tool(PC, "keep", "accuracy", L); check("F18. a log whose last line broke off is refused", rc == 1, out)
(L / "log.jsonl").write_text('{"a":1}\n{"a":2}'); rc, out = tool(PC, "keep", "accuracy", L); check("F18b. ... also when what is there reads as one: the next line would be glued to it", rc == 1, out)
for n, bad in (("kelp", {"tiles/kelp/14/1/1.png": PNG}), ("past", {"past/2026/2026-01-01.json.gz": gzip.compress(b"{}")}), ("accuracy", {"accuracy/log/2027-01.jsonl": b'{"a":1}\n'})):
    fresh(); f = new("part"); [((f / k).parent.mkdir(parents=True, exist_ok=True), (f / k).write_bytes(v)) for k, v in bad.items()]; rc, out = tool(PC, "keep", n, f); check(f"F22. {n} without the file that sums it up is refused", rc == 1 and not S.items, out)
# the private copy and the public one (branch or cache) side by side: which goes on
def logs(name, built, *ns): f = new(name); (f / "accuracy" / "log").mkdir(parents=True); (f / "accuracy" / "log" / "2027-01.jsonl").write_text("".join('{"n":%d}\n' % n for n in ns)); (f / "accuracy" / "summary.json").write_text(json.dumps({"v": 1, "built": built})); return f
def pick(a, b, name="accuracy"): o = new("picked"); rc, out = tool(PC, "later", name, o, a, b, env={}); return rc, files_in(o) if o.exists() else None, out
short_, long_ = logs("p1", "2027-01-01T01:00Z", 1, 2), logs("p2", "2027-01-01T04:00Z", 1, 2, 3, 4)
check("F23. the branch went on after the private copy was filled: the branch's", pick(short_, long_)[:2] == (0, files_in(long_)), pick(short_, long_))
check("F24. the public files are back and the branch is behind: the private copy's", pick(long_, short_)[:2] == (0, files_in(long_)), pick(long_, short_))
check("F25. only one of them there: that one, and it needs no key", pick(TMP / "no", short_)[:2] == (0, files_in(short_)) and pick(short_, TMP / "no")[:2] == (0, files_in(short_)))
check("F26. neither: said apart (exit 3), nothing written", pick(TMP / "no", TMP / "no2")[:2] == (3, None))
rc, got, out = pick(short_, logs("p3", "2027-01-01T05:00Z", 1, 9)); check("F27. each has lines the other lacks: neither is taken, and it's an error", rc == 1 and got is None and "::" in out, out)
def runs(name, built, *ns): f = logs(name, built); (f / "accuracy" / "log" / "2027-01.jsonl").write_text("".join('{"v":1,"at":"2027-01-01T%02d:00Z","n":%d}\n' % (n, n) for n in ns)); return f
lone, ahead = runs("r1", "2027-01-01T06:00Z", 1, 2, 5, 6), runs("r2", "2027-01-01T03:00Z", 1, 2, 3); rc, got, out = pick(lone, ahead); there = lambda f: [json.loads(x)["n"] for x in f["accuracy/log/2027-01.jsonl"].decode().splitlines()]
check("F27b. a run is on the branch alone (its private save had failed), later ones are in the private copy alone: every run, in order, and the newer scores", rc == 0 and there(got) == [1, 2, 3, 5, 6] and got["accuracy/summary.json"] == files_in(lone)["accuracy/summary.json"], (rc, out))
fresh(); tool(PC, "keep", "accuracy", lone); on = new("on"); tool(PC, "later", "accuracy", on, lone, ahead, env={}); rc, out = tool(PC, "keep", "accuracy", on); o = new("k9"); tool(PC, "kept", "accuracy", o); check("F27c. ... and that can be kept: no line is lost, one came in between", rc == 0 and there(files_in(o)) == [1, 2, 3, 5, 6], out)
before = dict(S.items); rc, out = tool(PC, "keep", "accuracy", runs("r3", "2027-01-01T09:00Z", 1, 2, 3, 6, 7)); check("F27d. ... but one line fewer is still refused, however many are new", rc == 1 and S.items == before, out)
odd = runs("r4", "2027-01-01T07:00Z", 1, 2, 3); q = odd / "accuracy/log/2027-01.jsonl"; q.write_text(q.read_text().replace('"n":3', '"n":33')); check("F27e. two different runs with one time: neither copy is taken", pick(ahead, odd)[:2] == (1, None))
def twice(name, saved, at4, *ns): f = runs(name, saved, *ns); q = f / "accuracy/log/2027-01.jsonl"; x = q.read_text().splitlines(); at = json.loads(x[ns.index(2)])["at"]; x[ns.index(at4)] = json.dumps({**json.loads(x[ns.index(at4)]), "at": at}); q.write_text("\n".join(x) + "\n"); return f
rc, got, out = pick(twice("r5", "2027-01-01T04:00Z", 3, 1, 2, 3), runs("r6", "2027-01-01T07:00Z", 1, 2, 5)); check("F27f. two runs in one minute, both on the branch and one of them kept: every run", rc == 0 and there(got) == [1, 2, 3, 5], (rc, out))
def kelps(name, built, *sq): f = new(name); (f / "data").mkdir(parents=True); (f / "data" / "kelp.json").write_text(json.dumps({"built": built})); [((f / "tiles/kelp/14/1").mkdir(parents=True, exist_ok=True), (f / f"tiles/kelp/14/1/{q}.png").write_bytes(PNG)) for q in sq]; return f
k1, k2 = kelps("q1", "2027-01-04T10:30Z", 1, 2, 3), kelps("q2", "2027-01-11T10:30Z", 1); check("F28. kelp: the newer week, though it has fewer squares", pick(k1, k2, "kelp")[1] == files_in(k2) and pick(k2, k1, "kelp")[1] == files_in(k2))
# two jobs at once: the second saves its list between the first one's look and its save
fresh(); tool(PC, "keep", "past", a); one, two = new("one"), new("two"); shutil.copytree(a, one); shutil.copytree(a, two)
(one / "past" / "2026" / "2026-03-04.json.gz").write_bytes(gzip.compress(b'{"d":4}')); (two / "past" / "2026" / "2026-03-05.json.gz").write_bytes(gzip.compress(b'{"d":5}')); did = []
def meanwhile(m, k, b):
    if m == "PUT" and k.startswith("k/past/") and not did: did.append(1); S.fault = None; did.append(tool(PC, "keep", "past", two)[0])
S.fault = meanwhile; rc, out = tool(PC, "keep", "past", one); S.fault = None; o = new("k4"); tool(PC, "kept", "past", o); have = files_in(o)
check("F19. two jobs at once: the later one is refused, and nothing the other added is lost", did == [1, 0] and rc == 1 and "past/2026/2026-03-05.json.gz" in have, (did, rc, out))
fresh(); did.clear(); S.fault = meanwhile; rc, out = tool(PC, "keep", "past", one); S.fault = None; check("F20. ... also when it's the first time for both", did == [1, 0] and rc == 1 and any("03-05" in p for p in json.loads(S.items["k/past.json"][0])["files"]), (did, rc, out))
fresh(); tool(PC, "keep", "past", a); n = [0]
def lost_answer(m, k, b):
    if m == "PUT" and k == "k/past.json" and not n[0]: n[0] = 1; S.items[k] = (b, NOW[0]); return 503
S.fault = lost_answer; rc, out = tool(PC, "keep", "past", one); S.fault = None; check("F21. it was saved and only the answer got lost: that counts as saved", rc == 0 and n[0] == 1, out)

# ---------- G ----------
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def list_directory(self, path): self.send_error(404)   # (a folder without a page of its own is not found, as on GitHub Pages)
def serve(folder): s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(folder))); threading.Thread(target=s.serve_forever, daemon=True).start(); return f"http://127.0.0.1:{s.server_address[1]}/"
w = whole_site(); base = serve(w)
def looked(): o = io.StringIO(); os.environ.pop("GITHUB_OUTPUT", None); r = contextlib.redirect_stdout(o); r.__enter__(); rc = live_check.main(["x", "closed", base, "--wait", "0"]); r.__exit__(None, None, None); return rc, o.getvalue()
rc, out = looked(); check("G1. paid files still open at the old address: an error that names them", rc == 1 and "::error::" in out and "wind.json" in out and "past/index.json" in out and "kelp.json" in out, out)
tool(sealed, "public", w); rc, out = looked(); check("G2. all closed, the time file and the app there", rc == 0, out)
for n in ("temp-loop/carry.zip", "temp-loop/main/index.json", "temp-loop/baja/index.json", "fine/main.json"):
    (w / "data" / n).parent.mkdir(parents=True, exist_ok=True); (w / "data" / n).write_bytes(b"{}"); rc, out = looked(); (w / "data" / n).unlink(); check(f"G2c. a folder of maps left open is seen by its files: {n}", rc == 1 and n in out, out)
Quiet.send_head_ = Quiet.send_head; Quiet.send_head = lambda self: (self.send_error(503), None)[1] if "wind.json" in self.path else self.send_head_(); rc, out = looked(); Quiet.send_head = Quiet.send_head_
check("G2b. an answer that is neither yes nor no isn't taken for closed", rc == 1 and "wind.json" in out, out)
(w / "data" / "stamps.json").unlink(); rc, out = looked(); check("G3. an address that answers nothing isn't proof: the time file must be there", rc == 1 and "stamps.json" in out, out)

# ---------- H: the planned build files ----------
# The build files with plans/closing-workflows.patch applied (once it has been, there is no patch and they are read as they are). A patch that no longer fits says so and is
# not judged: some other change to a build file came first, and it has to be written anew before it is used. tools/rehearse_closing.py runs every step of them.
patch = ROOT / "plans" / "closing-workflows.patch"; T = new("wf"); shutil.copytree(ROOT / ".github" / "workflows", T / ".github" / "workflows"); today = {f.stem: f.read_text() for f in (T / ".github/workflows").glob("*.yml")}
fits = not patch.exists() or subprocess.run(["git", "apply", str(patch)], cwd=T, capture_output=True, env={**os.environ, "GIT_CEILING_DIRECTORIES": str(TMP)}).returncode == 0
if not fits: print("NOTE plans/closing-workflows.patch no longer fits the build files: write it anew before it is used (H isn't judged)")
else:
    unset = [(f.name, i + 1) for f in sorted((T / ".github/workflows").glob("*.yml")) for i, x in enumerate(f.read_text().splitlines()) if re.search(r"(?<!\()vars\.\w+ *[!=]= *'0'|'0' *[!=]= *vars\.", x)]
    check("H14. a setting nobody made is never compared with '0' as it is: GitHub counts both as the number 0, and the files would close by themselves", not unset, unset[:6])
    bare = lambda x: re.sub(r"\n\s*(?=\n)", "", re.sub(r"(?m)(^|\s)#(?!   \[).*$", "", x)).rstrip().replace("(vars.SFC_PUBLIC_DATA || '1')", "vars.SFC_PUBLIC_DATA"); WF = {n: bare((T / ".github/workflows" / f"{n}.yml").read_text()) for n in ("daily", "accuracy", "kelp", "past", "data-timer-check", "private-fill")}; jobs_, steps = {}, []
    for n, text in WF.items():
        for part in re.split(r"\n(?=  [a-z_]+:\s*\n)", text.split("\njobs:", 1)[1]):
            if not part.strip(): continue
            name = f"{n}/{part.strip().split(':')[0]}"; head, *own = re.split(r"\n(?=      - )", part); jobs_[name] = (head, own); steps += [(name, head, x) for x in own]
    old = {x.strip() for n in WF for x in re.split(r"\n(?=      - |  [a-z_]+:\s*\n)", bare(today.get(n, "")))}; title = lambda x: x.strip().splitlines()[0][:90]
    for name, (head, own) in jobs_.items():   # what a small checkout brings is all that the job runs
        small = [x for x in own if "sparse-checkout:" in x]
        if not small: continue
        bring = re.findall(r"(?:tools|pipeline)/\w+\.py", small[0]); ran = set(re.findall(r"python3 (?:-u )?((?:tools|pipeline)/\w+\.py)", "\n".join(own))); t = Path(tempfile.mkdtemp(prefix="sparse-", dir=TMP)); [((t / f).parent.mkdir(exist_ok=True), shutil.copy2(ROOT / f, t / f)) for f in bring]
        bad = [r for r in ran if r not in bring or "ModuleNotFoundError" in subprocess.run([sys.executable, "-I", "-c", f"import runpy, sys; sys.path.insert(0, {str((t / r).parent)!r}); sys.argv = ['x', {'closed' if 'live_check' in r else 'nothing'!r}, 'http://127.0.0.1:9/', '--wait', '0']; runpy.run_path({str(t / r)!r}, run_name='__main__')"], capture_output=True, text=True, cwd=t, env={"PATH": os.environ["PATH"], **({"SFC_LAST": "private", "SFC_LIVE_BASE": "file:///nowhere/"} if "watch" in r else {})}, timeout=60).stderr]
        check(f"H1. {name}: the files its checkout brings are all it runs", ran and not bad, (ran, bad))
    fresh_ = [(n, h, x) for n, h, x in steps if x.strip() not in old]; loose = [(n, title(x)) for n, h, x in fresh_ if not re.search(r"SFC_PUBLIC_DATA|SFC_PRIVATE_COPY|needs\.build\.outputs\.shown|steps\.seal\.", x + h) and "tools/sealed.py" not in x and "sparse-checkout:" not in x
             and 'SFC_LIVE_BASE: ""' not in x]   # (a checkout only brings files; the test gate is told to look at the site itself, as it does today)
    check("H2. every new or changed step hangs on a switch, or its job does", len(fresh_) > 25 and not loose, loose)
    gives = [(n, x) for n, h, x in steps if re.search(r"uses: actions/(cache/save|cache@|upload)", x)]
    open_ = [(n, title(x)) for n, x in gives if "SFC_PUBLIC_DATA != '0'" not in x and not re.search(r"(?m)path: \S.*\.bin$|path: \|\n(\s+\$\{\{ runner\.temp \}\}/\S+\.bin\n?)+", x + "\n") and "github-pages-" not in x and "web/vendor/ocr" not in x]
    check("H3. closed, only sealed files are cached or handed over (and what is published, and the text reader)", len(gives) >= 8 and not open_, open_)
    try: import yaml
    except ImportError: yaml = None   # (not on every machine)
    if yaml: check("H4. they read as workflow files do", same(lambda: all(yaml.safe_load((T / ".github/workflows" / f"{n}.yml").read_text())["jobs"] for n in WF)))
    text = "\n".join(WF.values()); unset = re.sub(r"\$\{\{.*?\}\}", "", text)
    check("H5. a step's script never reads the switch from a variable nobody sets", not re.search(r"\$\{?SFC_(PUBLIC_DATA|PRIVATE_COPY)", unset), re.findall(r".*\$\{?SFC_(?:PUBLIC_DATA|PRIVATE_COPY).*", unset))
    check("H6. no '&&' chain hides a failed pull or read (bash -e goes on after one)", not re.search(r"private_copy\.py (pull|kept)[^\n|]*&&", text), re.findall(r".*private_copy\.py (?:pull|kept).*&&.*", text))
    seals = re.findall(r"(?m)^.*sealed\.py seal .*&& mv.*$", text); check("H7. a build with no caches to seal isn't stopped by that (GitHub drops them now and then; found by the rehearsal)", not seals, seals)
    keys_ = [title(x) for _, _, x in steps if "PRIVATE_COPY_SECRET" in x and re.search(r"pip install|npx|playwright", x)]; check("H8. the key that may write is never in a step that installs", not keys_, keys_)
    QUIET = r"tools/(private_copy|sealed|live_check|gated_commit|run_gate|smoke|minify\w*)\.py|pipeline/vendor_ocr\.py|pipeline/lanes\.py|pipeline/watch\.py|(^|\s)lanes\.py"   # these name times, files and counts, never a reading
    loud = [(n, title(x)) for n, h, x in steps if n in ("daily/build", "accuracy/log", "kelp/kelp") and [r for r in re.findall(r"python3 (?:-u )?([\w/.]+\.py)", x) if not re.search(QUIET, " " + r)] and "said/build.txt" not in x and "SFC_PUBLIC_DATA != '0'" not in x]
    check("H9. closed, no step that works with readings writes them in the public log", not loud, loud)
    deploy = jobs_["daily/deploy"][1]; at = next(i for i, x in enumerate(deploy) if "actions/deploy-pages" in x); check("H10. closed, a build made while the files were open is never published, also when only that job is run again", any("needs.build.outputs.shown == ''" in x and "SFC_PUBLIC_DATA == '0'" in x and "exit 1" in x for x in deploy[:at]), [title(x) for x in deploy[:at]])
    pushes = [(n, title(x)) for n, h, x in steps if "git push" in x and "SFC_PUBLIC_DATA != '0'" not in x + h and '"${{ vars.SFC_PUBLIC_DATA }}" = 0' not in x]; check("H11. closed, nothing is pushed to a public branch", not pushes, pushes)
    soft = [n for n in ("accuracy/keep", "kelp/keep") if "continue-on-error: ${{ vars.SFC_PUBLIC_DATA != '0' }}" not in jobs_[n][0]] + [n for n in ("accuracy/log", "kelp/kelp") if not any("sealed.py seal" in x and "continue-on-error: ${{ vars.SFC_PUBLIC_DATA != '0' }}" in x for x in jobs_[n][1])]
    check("H12. while the files are open, a storage that is out or a missing key never turns the accuracy or the kelp run red; closed it does", not soft, soft)
    both = [x for _, _, x in steps if "SFC_PUBLIC_DATA == '0' && vars.SFC_PRIVATE_COPY != '1'" in x and "exit 1" in x]; check("H13. closed without the private storage is a mistake: the build stops and says so", len(both) >= 1)
    check("H15. past days, kelp and scores a build couldn't read go on from the last private copy", re.search(r"private_copy\.py save \S+ --expect \S+ --carry past,kelp,accuracy\n", text + "\n") is not None, re.findall(r".*private_copy\.py save.*", text))
    w = WF["data-timer-check"].partition("\n  watch:\n")[2]; keyed = re.findall(r"PRIVATE_(?:URL|KEY_ID|SECRET): \$\{\{ \(vars\.SFC_PRIVATE_COPY == '1' \|\| vars\.SFC_PUBLIC_DATA == '0'\) && secrets\.PRIVATE_(?:COPY_URL|READ_KEY_ID|READ_SECRET) \|\| '' \}\}", w)
    check("H16. how old the private copy is can be seen as soon as it is saved, not only from the day the files close; with the read-only key", len(keyed) == 3 and "PRIVATE_COPY_SECRET" not in w and "tools/private_copy.py" in w, w[-900:])
done()
