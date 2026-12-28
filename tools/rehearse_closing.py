#!/usr/bin/env python3
"""A rehearsal, on this machine, of the day the paid data closes and of the way back (requirement "Ocean data only for people who paid", criteria 18, 19, 21;
plans/closing-rehearsal.md). It applies plans/closing-workflows.patch to a copy of the repository and runs the build files' own steps, as written there, against
made-up satellite maps and buoys, a made-up private storage, and stand-ins for GitHub: its caches, its build copies, its branches, its logs and the public site.

  python3 tools/rehearse_closing.py [--keep FOLDER] [--only open,day,...]      about 12 minutes; exit 0 when everything held
  python3 tools/rehearse_closing.py branch FOLDER                              the build files for the rehearsal on GitHub, on a branch of its own that publishes
                                                                               nothing, written into FOLDER (a checkout of that branch). It starts nothing

Nothing outside this machine is asked: every request goes through a proxy here that knows one address, the public site, and refuses and writes down all others. So the
data sources all fail, except that the satellite maps come from fetch.py --local; wind, currents, buoys and counts go on with their last copies, as on a very bad day.
What stands in for what is in STANDINS, printed at the end. It needs numpy, scipy, pandas, matplotlib, playwright, PyYAML and openssl. Not in the test gate.
"""
import contextlib, datetime as dt, gzip, http.server, io, json, os, re, shutil, socket, ssl, subprocess, sys, tarfile, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "pipeline")]
import yaml                                                    # noqa: E402
import private_copy as PC, sealed                              # noqa: E402
import standin_storage                                        # noqa: E402
from standin_storage import S, NOW, KEY, URL, PNG              # noqa: E402
SECRET = standin_storage.SECRET = "made-up-storage-secret-" + "0123456789abcdef" * 2   # (as long as a real one: a shorter key is refused, and the build stops)

REPO, HOST, PATH = "kylenelson-Git/socal-fish-charts", "kylenelson-git.github.io", "/socal-fish-charts/"
STANDINS = {"installing (pip, playwright, apt)": "already here", "the minifier (npx esbuild)": "says it can't, so the code goes out as written", "GitHub's answer whether Pages is on (gh)": "yes",
            "fetch.py's downloads": "made-up maps and buoys (fetch.py --local)", "all other data sources": "refused, so their last copies are used", "waits": "50 times shorter",
            "the accuracy log's look at the live site, while it is public": "the same files at an address on this machine", "the kelp finder (kelp.py)": "writes one made-up tile", "the test gate": "taken as passed (its result is given)"}
OUT = Path(sys.argv[sys.argv.index("--keep") + 1]) if "--keep" in sys.argv else Path(tempfile.mkdtemp(prefix="saltwater-dashboard-rehearsal-"))
ONLY = sys.argv[sys.argv.index("--only") + 1].split(",") if "--only" in sys.argv else None
fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "\n     " + str(info)[-1500:]), flush=True)
    if not cond: fails.append(name)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
utc = lambda: dt.datetime.now(dt.timezone.utc)

# ---------- the network: one known address, all others refused and written down ----------
SITE = OUT / "site"; asked, refused, gone = [], [], set()
class Public(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
    def translate_path(self, p): p = p.split("?")[0]; return str(SITE / p[len(PATH):].lstrip("/")) if p.startswith(PATH) else str(SITE / p.lstrip("/"))
    def do_GET(self): asked.append(self.path.split("?")[0]); super().do_GET()
def tls():
    c = lambda *a: subprocess.run(["openssl", *a], cwd=OUT, check=True, capture_output=True)
    c("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.pem", "-days", "2", "-subj", "/CN=rehearsal", "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign")
    c("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "site.key", "-out", "site.csr", "-subj", f"/CN={HOST}"); (OUT / "ext").write_text(f"subjectAltName=DNS:{HOST}\nextendedKeyUsage=serverAuth\n")
    c("x509", "-req", "-in", "site.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-out", "site.pem", "-days", "2", "-extfile", "ext")
    x = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); x.load_cert_chain(OUT / "site.pem", OUT / "site.key"); return x
class Proxy(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_CONNECT(self):
        host = self.path.split(":")[0]; self.close_connection = True
        if host != HOST: refused.append(host); return self.send_error(403)
        self.send_response(200); self.end_headers()
        with contextlib.suppress(OSError): Public(TLS.wrap_socket(self.connection, server_side=True), self.client_address, self.server)
    def refuse(self): refused.append(self.path.split("/")[2]); self.send_error(403)
    do_GET = do_POST = do_HEAD = refuse
def serve(h): s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h); s.daemon_threads = True; threading.Thread(target=s.serve_forever, daemon=True).start(); return s.server_address[1]

# ---------- GitHub's expressions ----------
TOKEN = re.compile(r"\s*('(?:[^']|'')*'|&&|\|\||==|!=|!|[(),]|[A-Za-z_][\w.-]*|\d+|<=|>=|<|>)")
class Nil(str):
    """A name nobody set. GitHub reads it as nothing, not as an empty text, and nothing equals '0' and '' (both count as the number 0): its own code for these conditions, @actions/expressions 0.3.62, says so."""
    def __eq__(self, o):
        if isinstance(o, Nil) or not isinstance(o, str): return not o
        try: return float(o.strip() or 0) == 0
        except ValueError: return False
    def __ne__(self, o): return not self == o
    __hash__ = str.__hash__
class Miss(dict):
    def __missing__(self, k): return Nil()
def look(ctx, name):
    v = ctx
    for k in name.split("."): v = v.get(k, Nil()) if isinstance(v, dict) else Nil()
    return v
def value(text, ctx, state):
    out, i, text = [], 0, text.strip()
    while i < len(text):
        m = TOKEN.match(text, i); assert m, f"can't read {text!r} at {i}"; t = m[1]; i = m.end()
        if t[0] == "'": out.append(repr(t[1:-1].replace("''", "'")))
        elif t in ("&&", "||", "!"): out.append({"&&": " and ", "||": " or ", "!": " not "}[t])
        elif t in ("always", "failure", "cancelled", "success"): out.append(f"S[{t!r}]"); m = re.compile(r"\s*\(\s*\)").match(text, i); i = m.end()
        elif t == "toJSON": out.append("J")
        elif t == "hashFiles": out.append("F")
        elif re.match(r"[A-Za-z_]", t): out.append(repr({"true": True, "false": False}[t]) if t in ("true", "false") else f"V({t!r})")
        else: out.append(t)
    return eval("".join(out), {"S": state, "J": json.dumps, "F": lambda pat: "x" if list(Path(ctx["_work"]).glob(pat)) else "", "V": lambda n: look(ctx, n)})  # noqa: S307 (this repository's own build files)
as_text = lambda v: "true" if v is True else "false" if v is False else json.dumps(v) if isinstance(v, (dict, list)) else str(v)
def fill(s, ctx, state): return re.sub(r"\$\{\{(.*?)\}\}", lambda m: as_text(value(m[1], ctx, state)), s, flags=re.S) if isinstance(s, str) else as_text(s)
def holds(cond, ctx, state):
    c = re.sub(r"^\s*\$\{\{(.*)\}\}\s*$", r"\1", cond, flags=re.S) if isinstance(cond, str) else as_text(cond)
    return bool(value(c, ctx, state)) and (state["success"] or bool(re.search(r"\b(always|failure|cancelled)\s*\(", c)))

# ---------- GitHub's machines ----------
class World:
    def __init__(self): self.vars, self.caches, self.artifacts, self.logs, self.n, self.made, self.ran = {}, [], {}, {}, 100, 0, {}
    secrets = {"private-read": {"PRIVATE_COPY_URL": URL, "PRIVATE_READ_KEY_ID": KEY, "PRIVATE_READ_SECRET": SECRET},
               "private-copy": {"PRIVATE_COPY_URL": URL, "PRIVATE_COPY_KEY_ID": KEY, "PRIVATE_COPY_SECRET": SECRET, "PRIVATE_READ_SECRET": SECRET}}
W = World()
class Result(dict): pass
def shims():
    d = OUT / "bin"; d.mkdir(); sh = lambda n, t: ((d / n).write_text("#!/bin/bash\n" + t), (d / n).chmod(0o755))
    sh("pip", "exit 0"); sh("sudo", "exit 0"); sh("gh", "echo workflow"); sh("sleep", f'exec {shutil.which("sleep")} $(awk "BEGIN{{print ($1)/50 + 0.02}}")')
    sh("npx", 'case "$*" in *--version*) echo 0.25.0;; *) exit 1;; esac')
    p = OUT / "py"; p.mkdir()
    (p / "sitecustomize.py").write_text("import sys, os\na = sys.orig_argv\nif a[1:4] in (['-m', 'playwright', 'install'], ['-m', 'pip', 'install']): os._exit(0)\nimport time as _t\n_s = _t.sleep\n_t.sleep = lambda s: _s(min(s, 0.02 + s / 50))\n")
def run_step(sh, cwd, env, log, limit):
    f = OUT / "step.sh"; f.write_text(sh)
    with open(log, "ab") as o:
        try: return subprocess.run(["bash", "-e", str(f)], cwd=cwd, env=env, stdout=o, stderr=subprocess.STDOUT, timeout=limit, stdin=subprocess.DEVNULL).returncode
        except subprocess.TimeoutExpired: return 124
def spec(path, temp, cwd): return [(x.strip(), Path(x.strip()) if x.strip().startswith("/") else cwd / x.strip()) for x in path.splitlines() if x.strip()]
def copy(a, b): b.parent.mkdir(parents=True, exist_ok=True); shutil.copytree(a, b, symlinks=True, dirs_exist_ok=True) if a.is_dir() else shutil.copy2(a, b)
def job(wf, name, j, ctx, run):
    base = OUT / "machines" / f"{run}-{name}"; shutil.rmtree(base, ignore_errors=True); temp, cwd = base / "temp", base / "work"; temp.mkdir(parents=True); cwd.mkdir()
    for p in ("/tmp/log", "/tmp/last", "/tmp/site", "/tmp/past", "/tmp/last.part"): shutil.rmtree(p, ignore_errors=True)   # (each job has a machine of its own)
    for p in ("/tmp/accuracy.json", "/tmp/app.json", "/tmp/sfc-dead-hosts.txt", "/tmp/sfc-requests.log"): Path(p).unlink(missing_ok=True)
    e = j.get("environment"); e = e.get("name") if isinstance(e, dict) else e
    ctx = {**ctx, "secrets": Miss(W.secrets.get(e, {})), "steps": {}, "runner": {"temp": str(temp)}, "job": {}}; ctx["github"]["token"] = "made-up"
    state = {"always": True, "failure": False, "cancelled": False, "success": True}; log = W.logs.setdefault(run, OUT / "logs" / f"{run}.txt"); log.parent.mkdir(exist_ok=True)
    jobenv = {k: fill(v, ctx, state) for k, v in (j.get("env") or {}).items()}; ctx["env"] = dict(jobenv); ctx["_work"] = str(cwd); saves = []; soft = lambda x: value(fill(x, ctx, state), ctx, state) in (True, "true") if isinstance(x, str) else bool(x)
    outside = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "PYTHONUSERBASE", "PLAYWRIGHT_BROWSERS_PATH", "NODE_PATH")}
    basic = {**outside, "PATH": f"{OUT / 'bin'}:{outside['PATH']}", "PYTHONPATH": str(OUT / "py"), "SSL_CERT_FILE": str(OUT / "ca.pem"), "CURL_CA_BUNDLE": str(OUT / "ca.pem"), "RUNNER_TEMP": str(temp), "GITHUB_ACTIONS": "true", "OMP_NUM_THREADS": "1",
             **{k: f"http://127.0.0.1:{PORT}" for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy")}, "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost",
             "GITHUB_REPOSITORY": REPO, "GITHUB_REPOSITORY_OWNER": REPO.split("/")[0], "GITHUB_EVENT_NAME": ctx["github"]["event_name"], "GITHUB_RUN_ID": str(run), "GITHUB_RUN_ATTEMPT": ctx["github"]["run_attempt"], "GITHUB_SHA": SHA}
    for n, st in enumerate(j["steps"]):
        sid = st.get("id") or f"_{n}"; title = st.get("name") or st.get("uses") or st.get("run", "")[:50]; ctx["steps"][sid] = {"outputs": {}, "outcome": "skipped"}
        try: go = holds(st.get("if", "success()"), ctx, state)
        except Exception as ex: raise SystemExit(f"{wf} {name}: the condition of {title!r} can't be read: {ex}")
        if not go: continue
        W.ran.setdefault(run, []).append(f"{name}: {title}")
        w = {k: fill(v, ctx, state) for k, v in (st.get("with") or {}).items()}; env = {k: fill(v, ctx, state) for k, v in (st.get("env") or {}).items()}; rc, outs = 0, {}
        with open(log, "a") as o: o.write(f"\n##[{name}] {title}\n")
        u = (st.get("uses") or "").split("@")[0]
        if u == "actions/checkout":
            shutil.rmtree(cwd); subprocess.run(["git", "clone", "-q", "--depth=1", "--branch", "main", f"file://{ORIGIN}", str(cwd)], check=True, capture_output=True)
            if "sparse-checkout" in w:
                keep = w["sparse-checkout"].split()
                for f in subprocess.run(["git", "ls-files"], cwd=cwd, capture_output=True, text=True).stdout.splitlines():
                    if f not in keep: (cwd / f).unlink()
        elif u in ("actions/cache", "actions/cache/restore"):
            hit = [c for c in W.caches if c[1] == [x for x, _ in spec(w["path"], temp, cwd)] or c[1] == [Path(x).name for x, _ in spec(w["path"], temp, cwd)]]; pick = next((c for c in hit if c[0] == w["key"]), None) or next((c for r in w.get("restore-keys", "").split() for c in reversed(hit) if c[0].startswith(r)), None)
            if pick:
                for i, (_, p) in enumerate(spec(w["path"], temp, cwd)):
                    if (pick[2] / str(i)).exists(): copy(pick[2] / str(i), p)
            outs = {**({"cache-matched-key": pick[0] if pick else ""} if u.endswith("restore") else {}), "cache-hit": "true" if pick and pick[0] == w["key"] else ""}
            if u == "actions/cache" and not outs["cache-hit"]: saves.append((w["key"], w["path"]))
        elif u == "actions/cache/save": store_cache(w["key"], w["path"], temp, cwd)
        elif u in ("actions/upload-artifact", "actions/upload-pages-artifact"):
            d = OUT / "artifacts" / str(run) / w["name"]; d.mkdir(parents=True)
            if u.endswith("pages-artifact"):
                with tarfile.open(d / "artifact.tar", "w") as t: t.add(cwd / w["path"], arcname=".")
            else:
                there = [p for _, p in spec(w["path"], temp, cwd) if p.exists()]; [copy(p, d / p.name) for p in there]; rc = 1 if not there and w.get("if-no-files-found") == "error" else 0
            W.artifacts.setdefault(run, {})[w["name"]] = d
        elif u == "actions/download-artifact":
            d = W.artifacts.get(run, {}).get(w["name"])
            if d: copy(d, Path(w["path"]))
            else: rc = 1
        elif u == "actions/deploy-pages":
            new = OUT / "site.new"; shutil.rmtree(new, ignore_errors=True)
            with tarfile.open(W.artifacts[run][w["artifact_name"]] / "artifact.tar") as t: t.extractall(new, filter="data")
            shutil.rmtree(SITE, ignore_errors=True); new.rename(SITE); outs = {"page_url": f"https://{HOST}{PATH}"}
        elif u in ("actions/setup-python", "actions/configure-pages"): pass
        elif u: raise SystemExit(f"{wf}: no stand-in for {u}")
        else:
            files = {k: temp / f"_{k}" for k in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY")}; [f.write_text("") for f in files.values()]
            sh = re.sub(r"python3 fetch\.py(?! --local)", f"python3 fetch.py --local {SRC}", fill(st["run"], ctx, state)).replace('APP="https://${GITHUB_REPOSITORY_OWNER,,}.github.io/${GITHUB_REPOSITORY#*/}/"', f'APP="http://127.0.0.1:{PLAIN}{PATH}"')
            if "rehearsal_helper.py proxy" in sh: sh = "true"   # (nothing outside is reached here either way)
            sh = re.sub(r"--wait (\d+)", lambda m: f"--wait {int(m[1]) // 20}", sh)
            if name == "fresh" and "gated_commit.py" in sh: sh = f'echo "ref={SHA}" >> "$GITHUB_OUTPUT"; echo "gate=skip" >> "$GITHUB_OUTPUT"'
            sh = sh.replace("python3 pipeline/kelp.py", f"python3 {OUT / 'kelp.py'}")
            if "tools/smoke.py" in sh and not ctx["_smoke"]: sh = "true"
            rc = run_step(sh, cwd / st.get("working-directory", "."), {**basic, **ctx["env"], **env, **{k: str(f) for k, f in files.items()}}, log, 60 * float(st.get("timeout-minutes", 20)))
            pairs = lambda f: dict(x.split("=", 1) for x in f.read_text().splitlines() if "=" in x)
            outs = pairs(files["GITHUB_OUTPUT"]); ctx["env"].update(pairs(files["GITHUB_ENV"]))
            with open(log, "a") as o: o.write(files["GITHUB_STEP_SUMMARY"].read_text())
        ctx["steps"][sid] = {"outputs": outs, "outcome": "failure" if rc else "success"}
        if rc:
            with open(log, "a") as o: o.write(f"##[error]Process completed with exit code {rc}.\n")
            if not soft(st.get("continue-on-error")): state.update(failure=True, success=False)
    if state["success"]:
        for k, p in saves: store_cache(k, p, temp, cwd)
    for d in ("web", "maps", "last", "opened", "feeds", "site"): shutil.rmtree(temp / d, ignore_errors=True)
    shutil.rmtree(cwd, ignore_errors=True)   # (a machine is gone when its job ends; what its steps said stays, for leaks())
    return {"result": "success" if state["success"] or soft(j.get("continue-on-error")) else "failure", "outputs": {k: fill(v, ctx, state) for k, v in (j.get("outputs") or {}).items()}, "steps": ctx["steps"], "failed": not state["success"]}
def store_cache(key, path, temp, cwd):
    sp = spec(path, temp, cwd)
    if not any(p.exists() for _, p in sp) or any(c[0] == key for c in W.caches): return
    W.made += 1; d = OUT / "caches" / str(W.made); [copy(p, d / str(i)) for i, (_, p) in enumerate(sp) if p.exists()]
    W.caches.append((key, [x if not x.startswith(str(temp)) else Path(x).name for x, _ in sp], d))
def workflow(name, event="workflow_dispatch", inputs=None, smoke=False, skip=(), given=None, attempt="1", run=None, only=None, needs=None, tree=None, turn=None):
    """One run of a build file. Jobs in order, each when its needs and its condition say so."""
    if run is None: W.n += 1; run = W.n
    d = yaml.safe_load(((tree or TREE) / ".github" / "workflows" / f"{name}.yml").read_text()); done = dict(needs or {}); t0 = time.time()
    order, left = [], dict(d["jobs"])
    while left:
        for k in list(left):
            n = left[k].get("needs", []); n = [n] if isinstance(n, str) else n
            if all(x in order for x in n): order.append(k); left.pop(k)
    for k in order:
        if only and k not in only: continue
        j = d["jobs"][k]; n = j.get("needs", []); n = [n] if isinstance(n, str) else n
        if k in (given or {}): done[k] = given[k]; continue
        ctx = {"github": {"event_name": event, "repository": REPO, "sha": SHA, "run_id": str(run), "run_attempt": attempt, "event": {"inputs": inputs or {}, "schedule": ""}}, "vars": dict(W.vars), "inputs": inputs or {}, "needs": {x: done.get(x, {"result": "skipped", "outputs": {}}) for x in n}, "env": {}, "_smoke": smoke}
        good = all(done.get(x, {}).get("result") == "success" for x in n)
        if k in skip or not holds(j.get("if", "success()"), ctx, {"always": True, "cancelled": False, "failure": not good, "success": good}): done[k] = {"result": "skipped", "outputs": {}}; continue
        done[k] = job(name, k, j, ctx, run)
        if turn and k == turn[0]: W.vars.update(turn[1])   # somebody changes the switch while the run is on its way
    done["_run"], done["_s"] = run, round(time.time() - t0); return done
def build(lane="full", **k): NOW[0] = utc(); return workflow("daily", inputs={"lane": lane, "asked": "", "why": "rehearsal"}, **k)

# ---------- the same build files for a run on GitHub that publishes nothing (plans/closing-rehearsal.md) ----------
BRANCH = "rehearsal/closing"
def on_github(tree):
    """The planned build files, turned into the rehearsal's one: closed, its own storage and keys (environments rehearsal-read and rehearsal-copy), nothing deployed, no timer,
    no data source reached (tools/rehearsal_helper.py proxy), and the satellite maps of the last ordinary build. Every other step is the planned one, word for word.
    It takes the place of private-fill.yml on its branch. Never daily.yml's: the outside data timer waits while any run of that file, on any branch, is on its way."""
    def words(x):
        if isinstance(x, dict): return {k: words(v) for k, v in x.items()}
        if isinstance(x, list): return [words(v) for v in x]
        if not isinstance(x, str): return x
        for a, b in (("vars.SFC_PUBLIC_DATA", "'0'"), ("vars.SFC_PRIVATE_COPY", "'1'"), ("secrets.EARTHDATA_USERNAME", "''"), ("secrets.EARTHDATA_PASSWORD", "''")): x = x.replace(a, b)
        return x
    raw = {n: yaml.safe_load((tree / ".github/workflows" / f"{n}.yml").read_text())["jobs"] for n in ("private-fill", "daily", "accuracy")}
    fill_, daily, log = raw["private-fill"], {k: v for k, v in words(raw["daily"]).items() if k in ("build", "private")}, words(raw["accuracy"])
    shut = {"name": "Nothing outside is asked (what it installs from, GitHub and the rehearsal's storage are let through)", "run":
            'nohup python3 tools/rehearsal_helper.py proxy 8899 "$RUNNER_TEMP/refused.txt" > /dev/null 2>&1 &\nsleep 2\n'
            'for v in HTTPS_PROXY https_proxy HTTP_PROXY http_proxy; do echo "$v=http://127.0.0.1:8899" >> "$GITHUB_ENV"; done\nfor v in NO_PROXY no_proxy; do echo "$v=127.0.0.1,localhost" >> "$GITHUB_ENV"; done\n'}
    told = {"name": "Which addresses were refused", "if": "always()", "run": 'sort "$RUNNER_TEMP/refused.txt" 2>/dev/null | uniq -c || true'}
    b = daily["build"]["steps"]; at = next(i for i, x in enumerate(b) if x.get("uses", "").startswith("actions/setup-python")); b.insert(at + 1, shut)
    hit = [i for i, x in enumerate(b) if "python3 fetch.py" in x.get("run", "")]; assert len(hit) == 1, "one step runs fetch.py"
    b[hit[0]]["run"] = b[hit[0]]["run"].replace("python3 fetch.py", 'python3 fetch.py --local "$RUNNER_TEMP/maps"')
    b.insert(hit[0], {"name": "The maps of the last ordinary build", "run": 'mkdir -p "$RUNNER_TEMP/maps"\nif [ "${{ inputs.maps }}" != none ]; then cp pipeline/in/m_*.csv "$RUNNER_TEMP/maps/"; fi\n'})
    pages = next(x for x in b if x.get("id") == "pages"); pages.pop("env", None); pages.update(name="Nothing is deployed from here", run='echo "on=false" >> "$GITHUB_OUTPUT"'); b += [told]
    n = len(log["log"]["steps"]); log["log"]["steps"] = [x for x in log["log"]["steps"] if not x.get("name", "").startswith("The daily check")]; assert len(log["log"]["steps"]) == n - 1   # (it compares with outside sources, which refuse here)
    log["log"]["steps"].insert(1, shut); log["log"]["steps"] += [told]
    # filled as it will be weeks before the day, while the files are still public; and the last build, once from our own site
    f = fill_["fill"]["steps"]; env = next(x for x in f if x.get("name") == "Fill it")["env"]
    for x in f: x.pop("if", None)
    f.append({"name": "The last build before the day, as the public site has it", "env": dict(env), "run": 'python3 tools/rehearsal_helper.py site web\ncp -r "$RUNNER_TEMP/fill/past/past" web/data/past\npython3 tools/private_copy.py save web --expect "$(python3 tools/live_check.py manifest web/data)"\n'})
    jobs = {**fill_,
            "fresh": {"if": "inputs.what == 'build'", "runs-on": "ubuntu-latest", "outputs": {k: "${{ steps.pick.outputs.%s }}" % k for k in ("go", "ref", "gate")}, "steps": [{"id": "pick", "run": 'printf "go=true\\nref=%s\\ngate=skip\\n" "${{ github.sha }}" >> "$GITHUB_OUTPUT"\n'}]},
            "gate": {"needs": "fresh", "if": "github.event_name == 'never'", "runs-on": "ubuntu-latest", "steps": [{"run": "true"}]}, **daily,
            "look": {"needs": "build", "runs-on": "ubuntu-latest", "timeout-minutes": 5, "steps": [{"uses": "actions/checkout@v5"}, {"uses": "actions/download-artifact@v5", "with": {"name": "${{ needs.build.outputs.site }}", "path": "${{ runner.temp }}/site"}},
                     {"name": "Nothing paid would be public", "run": 'python3 tools/rehearsal_helper.py look "$RUNNER_TEMP/site/artifact.tar"'}]}, **log}
    jobs["fill"]["if"] = "inputs.what == 'fill'"; jobs["log"]["if"] = "inputs.what == 'accuracy'"
    for j in jobs.values():
        j.pop("permissions", None); e = j.get("environment")
        if e: e["name"] = {"private-read": "rehearsal-read", "private-copy": "rehearsal-copy"}[e["name"]]
    choice = lambda d, *o: {"description": d, "type": "choice", "options": list(o), "default": o[0]}
    return {"name": "REHEARSAL of the closing day: publishes nothing", "on": {"workflow_dispatch": {"inputs": {"what": choice("fill first, once; then builds and the accuracy log", "fill", "build", "accuracy"), "lane": choice("What a build makes", "full", "hourly", "quick"),
            "maps": choice("The satellite maps: the last ordinary build's, or none (as when the sources are down)", "recorded", "none"), "asked": {"description": "Leave empty", "default": ""}}}},
            "permissions": {"contents": "read"}, "concurrency": {"group": "closing-rehearsal", "cancel-in-progress": False}, "jobs": jobs}
def write_branch(to, tree):
    d = on_github(tree); f = to / ".github/workflows" / "private-fill.yml"
    text = "# Written by tools/rehearse_closing.py branch, for the branch " + BRANCH + " only: never merged. plans/closing-rehearsal.md\n" + yaml.safe_dump(d, sort_keys=False, width=1000, allow_unicode=True).replace("\n'on':", "\non:")
    for x in (to / ".github/workflows").glob("*"): x.unlink()   # (nothing else can be started from that branch by mistake)
    f.write_text(text)

# ---------- what must hold ----------
load = lambda n: json.loads((SITE / "data" / n).read_bytes())
said = lambda r: W.logs[r["_run"]].read_text(errors="replace")
def private(): return json.loads(S.items["now.json"][0])
def private_file(n): e = private()["files"].get(f"data/{n}"); return json.loads(S.items["f/" + e[0]][0]) if e else None
PAID = sealed.BUILT | {"past"}
# All that a closed run may write in its public log, line by line, besides its warnings: files, bytes, times, versions, addresses refused.
EXPECTED = re.compile(r"^(Sealed: |Opened: |Kept \((past|accuracy|kelp)\): |Private copy|Taken out before publishing: |\(\d+ lines in all; |The live site serves |Closed: |carry: |stamp: |lane |Live data built |The paid app's copy |\d+ files would be published|0\.25\.0$|SMOKE PASS|\s+\d+ [\w.-]+$|total \d+$|-rw)")
def leaks(r, since, site=True):
    """Everything of one closed run that anyone can open: the site, the run's build copies, the caches made since, the branches, the log."""
    out = [f"site data/{p.name}" for p in (SITE / "data").iterdir() if p.name in PAID or p.name not in sealed.PUBLIC] + (["site tiles/kelp"] if (SITE / "tiles" / "kelp").exists() else []) if site else []
    for n, d in W.artifacts.get(r["_run"], {}).items():
        for f in d.rglob("*"):
            if not f.is_file(): continue
            if f.name == "artifact.tar":
                with tarfile.open(f) as t: out += [f"build copy {n}: {m.name}" for m in t.getmembers() if re.match(r"\./(data/(past/|.*\.json$)|tiles/kelp/)", m.name) and m.name[7:] not in sealed.PUBLIC]
            elif not f.read_bytes().startswith(sealed.MAGIC): out.append(f"build copy {n}: {f.name} isn't sealed")
    for key, _, d in W.caches[since:]:
        if not key.startswith("ocr-"): out += [f"cache {key}: {f.name}" for f in d.rglob("*") if f.is_file() and not f.read_bytes().startswith(sealed.MAGIC)]
    hidden = {x.strip() for m in OUT.glob(f"machines/{r['_run']}-*/temp/said/build.txt") for x in m.read_text(errors="replace").splitlines() if re.search(r"\d", x) and len(x.strip()) > 20 and not x.startswith("::")}
    lines = said(r).splitlines(); rest = "\n".join(x for x in lines if not x.startswith("::")); out += [f"log: {x[:90]}" for x in hidden if x in rest]   # (a warning may be public: it says what is missing ...
    out += [f"log, a line nobody expected: {x[:160]}" for x in lines if re.search(r"\d", x) and not x.startswith(("::", "##[")) and not EXPECTED.search(x)]
    return out + [f"log, a reading: {x[:200]}" for x in lines if re.search(r"\d ?(°|degrees|kn\b|knots|ft\b|cm/s)", x)], len(hidden)                    # ... but never a reading)
branch = lambda b: subprocess.run(["git", "rev-parse", b], cwd=ORIGIN, capture_output=True, text=True).stdout.strip()
def later_than(a, b): return a and b and a.replace("Z", "") >= b.replace("Z", "")

# ---------- the scenes ----------
def setting():
    """The repository with the planned build files, its branches as GitHub has them, and made-up inputs."""
    global TREE, ORIGIN, SHA, SRC, TLS, PORT, PLAIN
    OUT.mkdir(exist_ok=True); TREE, ORIGIN, SRC = OUT / "tree", OUT / "origin.git", OUT / "src"; SRC.mkdir(); SITE.mkdir(); shims(); TLS = tls(); PORT, PLAIN = serve(Proxy), serve(Public)
    g = lambda *a, cwd=TREE: subprocess.run(["git", "-c", "user.name=rehearsal", "-c", "user.email=rehearsal@example.invalid", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    TREE.mkdir(); tar = subprocess.run(["git", "archive", "HEAD"], cwd=ROOT, check=True, capture_output=True).stdout; tarfile.open(fileobj=io.BytesIO(tar)).extractall(TREE, filter="tar")
    for f in subprocess.run(["git", "diff", "--name-only", "--diff-filter=d", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.split(): shutil.copy2(ROOT / f, TREE / f)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=TREE, check=True); g("apply", str(ROOT / "plans" / "closing-workflows.patch")); g("add", "-A"); g("commit", "-qm", "the planned build files"); SHA = g("rev-parse", "HEAD")
    subprocess.run(["git", "init", "-q", "--bare", str(ORIGIN)], check=True); g("push", "-q", str(ORIGIN), "main"); g("config", "uploadpack.allowAnySHA1InWant", "true", cwd=ORIGIN)
    def orphan(name, files):
        d = OUT / f"b-{name}"; d.mkdir(); subprocess.run(["git", "init", "-q", "-b", name], cwd=d, check=True)
        for k, v in files.items(): (d / k).parent.mkdir(parents=True, exist_ok=True); (d / k).write_bytes(v)
        g("add", "-A", cwd=d); g("commit", "-qm", "made up", cwd=d); g("push", "-q", str(ORIGIN), name, cwd=d)
    T = utc(); day = lambda n: (T - dt.timedelta(days=n)).strftime("%Y-%m-%d"); pack = lambda d: gzip.compress(json.dumps(d).encode(), mtime=0)
    orphan("past-days", {"past/index.json": json.dumps({"v": 1, "built": iso(T - dt.timedelta(hours=20)), "have": [[day(4), day(2)]], "curFrom": day(4), "last": {}}).encode(), **{f"past/{day(n)[:4]}/{day(n)}.json.gz": pack({"d": n}) for n in (4, 3, 2)}})
    orphan("accuracy-log", {"README.md": b"made up\n", "accuracy/summary.json": json.dumps({"v": 1, "built": iso(T - dt.timedelta(hours=3)), "runs": 0, "w": {}}).encode()})
    k = OUT / "caches" / "k"; (k / "1" / "14" / "2700").mkdir(parents=True); (k / "0").write_text(json.dumps({"v": 1, "built": iso(T - dt.timedelta(days=3)), "z": 14, "tiles": {}})); (k / "1" / "14" / "2700" / "6513.png").write_bytes(PNG); W.caches.append(("kelp-1-1", ["web/data/kelp.json", "web/tiles/kelp"], k))
    k = OUT / "caches" / "b"; (k / "0").mkdir(parents=True); (k / "0" / "made-up.json").write_text('{"46999": [[1, 61.2]]}'); W.caches.append(("buoys-1-1", ["pipeline/buoys"], k))
    (OUT / "kelp.py").write_text(f"""import datetime as dt, json, os
os.makedirs("web/tiles/kelp/14/2700", exist_ok=True); open("web/tiles/kelp/14/2700/6514.png", "wb").write({PNG!r})
print("  11S 2026-12-20 made-up square: 1.84 km2 of canopy, 12 looks"); print("Kelp: 41.7 km2 in 1 square, newest look 2026-12-20")   # (as the real one does)
json.dump({{"v": 1, "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "z": 14, "tiles": {{}}}}, open("web/data/kelp.json", "w"))
""")
    # the site as it is before: the recorded day of Dec 11, 2026, moved to now
    shutil.copytree(TREE / "web", SITE, dirs_exist_ok=True)
    for f in (ROOT / "tools" / "fixtures" / "data-2026-12-11").glob("*.json"):
        if f.name != "MANIFEST.json":
            (SITE / "data" / f.name).write_text(moved(f.read_text(), int((T - RECORDED).total_seconds() // 3600)))
    maps(SRC)
RECORDED = dt.datetime(2026, 12, 11, 19, 42, tzinfo=dt.timezone.utc)
def moved(t, h):
    """A recorded file with every time in it h hours later (whole days for plain dates), so that it is as old now as it was then."""
    def one(m):
        a, b, c = m[1], m[2], m[3]
        if not b: return (dt.date.fromisoformat(a) + dt.timedelta(days=round(h / 24))).isoformat()
        n = b.count(":"); return (dt.datetime.fromisoformat(a + "T" + (b if n else b + ":00")) + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H" + ("", ":%M", ":%M:%S")[n]) + c
    d = json.loads(re.sub(r"(?<=\")(\d{4}-\d\d-\d\d)(?:T(\d\d(?::\d\d){0,2})(Z|\+00:00))?(?=\")", lambda m: one(m), t))
    if isinstance(d, dict):
        for k in ("t0h", "newest"):
            if isinstance(d.get(k), int): d[k] += h
        if isinstance(d.get("c"), dict) and "h0" in d["c"]: d["c"]["h0"] += h
        for g in d.get("grids") or []:
            if isinstance(g, dict) and g.get("h") and isinstance(g["h"], list) and isinstance(g["h"][0], int) and g["h"][0] > 4e5: g["h"] = [x + h for x in g["h"]]
    return json.dumps(d, separators=(",", ":"))
def maps(src):
    """Made-up satellite maps and buoys: test_blend_fallback.py's own, which big_model.py builds a whole chart from."""
    t = (ROOT / "tools" / "test_blend_fallback.py").read_text(); a, b = t.index("NOW = dt.datetime.now"), t.index('NOSHARP = work'); ns = {}
    code = "import datetime as dt, json, os, shutil, tempfile\nfrom pathlib import Path\nimport numpy as np\nfrom big_cfg import LON0, LAT0, LON1, LAT1\n" + t[a:b].replace('work = Path(tempfile.mkdtemp(prefix="scb-blend-"))', "").replace('SRC = work / "src"; SRC.mkdir()', f"SRC = Path({str(src)!r})")
    exec(compile(code, "made-up maps", "exec"), ns)  # noqa: S102

def scene_off():
    """Merged, and nothing switched on: the same steps as in today's build files, and none of the new ones."""
    old = OUT / "today" / ".github" / "workflows"; old.mkdir(parents=True); planned = ""
    for n in ("daily", "accuracy", "kelp", "data-timer-check"):
        (old / f"{n}.yml").write_bytes(subprocess.run(["git", "show", f"HEAD:.github/workflows/{n}.yml"], cwd=ROOT, check=True, capture_output=True).stdout); planned += (TREE / ".github/workflows" / f"{n}.yml").read_text()
    code = re.sub(r"(?m)#(?!   \[).*$", "", planned)
    check("A1. no step's script reads a switch from a variable nobody sets", not re.search(r"\$\{?SFC_(PUBLIC_DATA|PRIVATE_COPY)", re.sub(r"\$\{\{.*?\}\}", "", code)), re.findall(r".*\$\{?SFC_(?:PUBLIC_DATA|PRIVATE_COPY).*", re.sub(r"\$\{\{.*?\}\}", "", code)))
    check("A2. no '&&' chain hides a failed pull, read or seal (bash -e goes on after one)", not (bad := re.findall(r".*private_copy\.py (?:pull|kept)[^\n|]*&&.*", code)), bad)
    W.vars = {}; went = lambda r: [x for x in W.ran[r["_run"]]]
    for name, args in (("daily", {"inputs": {"lane": "hourly", "asked": "", "why": ""}}), ("daily", {"inputs": {"lane": "quick", "asked": "", "why": ""}}), ("accuracy", {}), ("kelp", {}), ("data-timer-check", {})):
        a = workflow(name, tree=OUT / "today", **args); files = sorted(str(p.relative_to(SITE)) for p in SITE.rglob("*") if p.is_file()); b = workflow(name, **args); now_ = sorted(str(p.relative_to(SITE)) for p in SITE.rglob("*") if p.is_file())
        check(f"A3. nothing switched on, {name} {args.get('inputs', {}).get('lane', '')}: the same steps run as today, with the same files on the site", went(a) == went(b) and files == now_ and [k for k in a if isinstance(a[k], dict) and a[k]["result"] == "failure"] == [k for k in b if isinstance(b[k], dict) and b[k]["result"] == "failure"],
              (sorted(set(went(b)) ^ set(went(a))), sorted(set(files) ^ set(now_)), {k: v["result"] for k, v in b.items() if isinstance(v, dict)}, {k: v["result"] for k, v in a.items() if isinstance(v, dict)}))
    check("A4. ... and nothing was sent to the private storage", not S.items, list(S.items)[:3])
def scene_open():
    W.vars = {"SFC_PRIVATE_COPY": "1"}; r = build(smoke=True)
    check("O1. open, private copy on: a full build publishes everything, as today", r["build"]["result"] == r["deploy"]["result"] == "success" and PAID <= {p.name for p in (SITE / "data").iterdir()} | {"pastcur.json"}, (r["deploy"], said(r)[-1500:]))
    check("O2. ... a new chart made from the maps, the past days, the accuracy scores and kelp with it", later_than(load("app.json")["built"], iso(utc() - dt.timedelta(minutes=6))) and (SITE / "data/past/index.json").exists() and load("accuracy.json")["v"] == 1 and any((SITE / "tiles/kelp/14/2700").glob("*.png")), load("app.json")["built"])
    check("O3. ... and is saved privately, the same build", same_build(), said(r)[-900:])
    check("O4. the app opens and its pages work (tools/smoke.py)", "SMOKE PASS" in said(r), said(r)[-600:])
    # step 3 of the plan: fill what is kept, from the branches and the cache as they are
    r = workflow("private-fill"); check("O5. what is kept is filled once by the planned job, from the branches and the cache", r["fill"]["result"] == "success" and all(f"k/{n}.json" in S.items for n in ("past", "accuracy", "kelp")), said(r)[-900:])
    r = build("hourly"); check("O6. an hourly build after that: the same as today, from the public site", r["deploy"]["result"] == "success" and "The public files are open." in said(r) and same_build(), said(r)[-1500:])
    before, n = branch("accuracy-log"), lines_branch(); r = workflow("accuracy"); check("O7. the accuracy log: a new run on its branch, as today, and kept privately too", branch("accuracy-log") != before and lines_kept() == lines_branch() == n + 1 and r["keep"]["result"] == "success", (r["log"]["result"], r.get("keep"), said(r)[-1800:]))
    r = workflow("kelp"); check("O8. new kelp: in the cache, as today, and kept privately too", W.caches[-1][0].startswith("kelp-") and "data/kelp.json" in kept_files("kelp") and r["keep"]["result"] == "success" and any("6514" in x for x in kept_files("kelp")), (r["kelp"]["result"], r["keep"]["result"], said(r)[-900:]))
    S.fault = lambda m, k, b: 503 if m == "PUT" and k.startswith("k/accuracy") else None; r = workflow("accuracy", event="schedule"); S.fault = None   # (by the timer: the daily check asks outside addresses)
    check("O9. a run of the log that can't be kept privately: on its branch as today, and the run isn't red", lines_branch() == lines_kept() + 1 and r["log"]["result"] == r["keep"]["result"] == "success", (lines_branch(), lines_kept(), r["log"], r["keep"], said(r)[-700:]))
def same_build(): return private()["built"][:16] == load("stamps.json")["built"][:16]
def lines_of(files): return sum(b.count(b"\n") for p, b in files.items() if p.endswith(".jsonl"))
def kept_files(n): e = json.loads(S.items[f"k/{n}.json"][0])["pack"]; t = tarfile.open(fileobj=io.BytesIO(gzip.decompress(S.items[f"k/{n}/{e[0]}"][0]))); return {m.name: t.extractfile(m).read() for m in t.getmembers()}
def lines_kept(): return lines_of(kept_files("accuracy"))
def lines_branch(): tar = subprocess.run(["git", "archive", "accuracy-log"], cwd=ORIGIN, check=True, capture_output=True).stdout; t = tarfile.open(fileobj=io.BytesIO(tar)); return lines_of({m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()})
def closed_ok(tag, r, since, fresh=True):
    bad, hid = leaks(r, since); check(f"{tag}: nothing paid on the site, in the build copies, the caches or the log", not bad, bad[:12])
    check(f"{tag}: the build went out, and the private copy is that build", r["deploy"]["result"] == "success" and (not fresh or same_build()), (r["deploy"], said(r)[-1500:]))
    return hid
def scene_github():
    """The rehearsal's own build files, as they would run on GitHub, here first."""
    global TREE, W
    was = (TREE, W, dict(S.items)); b = OUT / "branch"; shutil.copytree(TREE, b, ignore=shutil.ignore_patterns(".git", "tiles")); write_branch(b, was[0]); S.items.clear(); n = len(W.caches)
    W = World(); W.n, W.caches, W.made = was[1].n + 100, list(was[1].caches), was[1].made + 100; W.secrets = {"rehearsal-read": World.secrets["private-read"], "rehearsal-copy": World.secrets["private-copy"]}; TREE = b; site_ = sorted((str(p.relative_to(SITE)), p.stat().st_mtime) for p in SITE.rglob("*")); tips = [branch(x) for x in ("accuracy-log", "past-days")]
    alone = [f.name for f in (b / ".github/workflows").glob("*") if not set((d := yaml.safe_load(f.read_text())).get("on") or d.get(True)) == {"workflow_dispatch"} or re.search(r'"private-(read|copy)"|deploy-pages|"write"|id-token|secrets\.(?!PRIVATE_)|git push(?! -q origin HEAD:accuracy-log)', json.dumps(d))]
    alone += [] if [f.name for f in (b / ".github/workflows").glob("*")] == ["private-fill.yml"] else ["other build files"]
    check("G1. the branch's build files start by hand only, and can't deploy, write to the repository or reach the real keys", not alone and "github-pages" not in str([j.get("environment") for f in (b / ".github/workflows").glob("*.yml") for j in yaml.safe_load(f.read_text())["jobs"].values()]), alone)
    try:
        go = lambda what, **k: workflow("private-fill", inputs={"what": what, "lane": "full", "maps": "recorded", "asked": "", **k}); r = go("fill"); check("G2. the rehearsal's storage is filled: the kept files, and the last build before the day", r["fill"]["result"] == "success" and "now.json" in S.items and all(f"k/{x}.json" in S.items for x in ("past", "accuracy", "kelp")), said(r)[-1200:])
        before = private_file("app.json")["built"]; r = go("build"); bad, hid = leaks(r, n, False)
        check("G3. a full closed build: whole, saved in the rehearsal's storage, with a new chart", r["build"]["result"] == r["private"]["result"] == "success" and private_file("app.json")["built"] > before, (before, {k: v["result"] for k, v in r.items() if isinstance(v, dict)}, said(r)[-1500:]))
        check("G4. ... and nothing paid in what it would publish, its build copies, caches or log", not bad and hid > 20 and r["look"]["result"] == "success", (bad[:9], hid, r["look"]["result"]))
        at = private_file("app.json")["built"]; r = go("build", maps="none"); bad, _ = leaks(r, n, False); check("G5. a build without the satellite maps: the private last good chart goes on", r["private"]["result"] == "success" and private_file("app.json")["built"] == at and "Reusing the live copy" in said(r) and not bad, (bad[:9], said(r)[-900:]))
        k = lines_kept(); r = go("accuracy"); bad, _ = leaks(r, n, False); check("G6. an accuracy run: one more, kept in the rehearsal's storage", lines_kept() == k + 1 and not bad and not r["log"].get("failed") and r["log"]["result"] == r["keep"]["result"] == "success", (k, lines_kept(), r["log"]["result"], bad[:9], said(r)[-900:]))
        check("G7. ... and the site, the branches and the real storage are as they were", site_ == sorted((str(p.relative_to(SITE)), p.stat().st_mtime) for p in SITE.rglob("*")) and tips == [branch(x) for x in ("accuracy-log", "past-days")])
    finally: TREE, W = was[0], was[1]; W.n += 200; W.made += 200; S.items.clear(); S.items.update(was[2])
def scene_day():
    global SINCE, TIPS
    r = build("hourly", turn=("build", {"SFC_PUBLIC_DATA": "0"}))
    late = r; check("D0. the switch is turned while a build is on its way: that build isn't published, and its run says why", r["deploy"]["result"] == "failure" and "deployment" in r["deploy"]["steps"] and r["deploy"]["steps"]["deployment"]["outcome"] == "skipped" and "closed after this build" in said(r), (r["deploy"]["result"], said(r)[-900:]))
    chart = load("app.json")["built"]; SINCE, TIPS = len(W.caches), [branch(b) for b in ("accuracy-log", "past-days")]
    r = build("quick"); closed_ok("D0b. ... and the timer's next small build, before the one by hand, closes it", r, SINCE); check("D0c. ... with the chart carried on privately", private_file("app.json")["built"] == chart)
    before = private(); asked.clear(); r = build(smoke=True)
    hid = closed_ok("D1. the day, one full build by hand", r, SINCE); check("D2. ... the readings the steps wrote are in the sealed file (so D1 looked for something)", hid > 20, hid)
    check("D3. ... a new chart, privately", private_file("app.json")["built"] > chart and private()["run"] != before["run"], (chart, private_file("app.json")["built"], before["built"], private()["built"]))
    e = json.loads(S.items["f/" + private()["rest"][0]][0]); check("D4. ... with the past days, the scores and kelp", "data/past/index.json" in e and any(k.startswith("tiles/kelp") for k in e) and private_file("accuracy.json"), list(e)[:5])
    check("D5. ... the free part is all there, and the app itself opens (tools/smoke.py)", sealed.PUBLIC - {"chart.json", "tides.json"} ==   # (those two come with the free app's January releases)
           {p.name for p in (SITE / "data").iterdir()} and "SMOKE PASS" in said(r), sorted(p.name for p in (SITE / "data").iterdir()))
    needs = {k: late[k] for k in ("fresh", "build", "gate")}; again = workflow("daily", inputs={"lane": "hourly", "asked": "", "why": ""}, run=late["_run"], attempt="2", only=("deploy",), needs=needs)
    check("D7. the refused run's last job is started again: still not published", again["deploy"]["result"] == "failure" and not [p.name for p in (SITE / "data").iterdir() if p.name in PAID], again["deploy"]["result"])
    check("D6. ... the caches went on, sealed", any(c[0].startswith("sealed-feeds-") for c in W.caches[SINCE:]) and not any(re.match("(feeds|buoys|kelp)-", c[0]) for c in W.caches[SINCE:]), [c[0] for c in W.caches])
    [W.caches.remove(c) for c in list(W.caches) if re.match("(feeds|buoys|kelp)-", c[0])]   # step 7: the old caches are deleted by hand
def scene_closed():
    since = len(W.caches)
    for lane in ("hourly", "quick"):
        was = private_file("app.json")["built"]; asked.clear(); r = build(lane); closed_ok(f"C1. closed, the {lane} build", r, since)
        check(f"C2. ... {lane}: the chart is carried on from the private copy, and the site is asked for nothing paid", private_file("app.json")["built"] == was and not [a for a in asked if a.rsplit("/", 1)[-1] in sealed.BUILT and "live_check" not in a and a.count("/data/") and a not in CLOSED_LOOK], [a for a in asked if "/data/" in a][:9])
    r = workflow("daily", event="schedule"); check("C3. GitHub's own timer finds a fresh build in the public time file and stops", r["fresh"]["outputs"]["go"] == "false" and r["build"]["result"] == "skipped", (r["fresh"], said(r)[-500:]))
    st = load("stamps.json"); old = {**st, "built": iso(utc() - dt.timedelta(minutes=50))}; (SITE / "data/stamps.json").write_text(json.dumps(old)); r = workflow("daily", event="schedule", skip=("build", "part")); check("C4. ... and starts one after 45 minutes", r["fresh"]["outputs"]["go"] == "true", r["fresh"]); (SITE / "data/stamps.json").write_text(json.dumps(st))
    r = workflow("kelp"); bad, _ = leaks(r, since); k = json.loads(kept_files("kelp")["data/kelp.json"])["built"]; check("C2b. new kelp, closed: kept privately, in no cache and no build copy", not bad and not any(c[0].startswith("kelp-") for c in W.caches[since:]) and r["keep"]["result"] == "success", (bad, said(r)[-600:]))
    build("quick"); check("C2c. ... and the next build has it", private_file("kelp.json")["built"] == k, (private_file("kelp.json")["built"], k))
    n = lines_kept(); r = workflow("accuracy"); bad, hid = leaks(r, since)
    check("C5. the accuracy log, closed: read from the app on that machine, one run more, kept privately, nothing pushed", lines_kept() == n + 1 and [branch(b) for b in ("accuracy-log", "past-days")] == TIPS, (n, lines_kept(), r["log"]["result"], r.get("keep"), said(r)[-1500:]))
    check("C6. ... and nothing it read is in a public place", not bad, bad[:12])
    r = workflow("data-timer-check"); check("C7. the timer's guard still reads the public time file", r["check"]["result"] == "success", said(r)[-500:])
    W.vars["SFC_DATA_ALERTS"] = "1"; w = workflow("data-timer-check"); W.vars.pop("SFC_DATA_ALERTS"); sees = re.findall(r"(?m)^(ok|STOPPED|\?) +(.+)$", said(w))
    check("C8. closed, the watcher looks at the private copy and sees every source there", sum(a == "ok" for a, _ in sees) >= 10 and not any(a == "STOPPED" and "ocean model" not in b for a, b in sees), sees)   # (that grid has no last copy of its own: its source refuses here, open or closed)
CLOSED_LOOK = {f"{PATH}data/{n}" for n in sealed.BUILT}   # (live_check.py closed asks for each, to see that it's a 404; it asks with HEAD, which isn't counted)
def scene_trouble():
    since = len(W.caches); maps_ = OUT / "src.away"; was = private_file("app.json")["built"]; SRC.rename(maps_); SRC.mkdir(); r = build(); shutil.rmtree(SRC); maps_.rename(SRC)
    closed_ok("T1. closed, and the satellite maps can't be had", r, since); check("T2. ... the private last good chart goes on", private_file("app.json")["built"] == was, private_file("app.json")["built"])
    copy_, tips = dict(S.items), load("stamps.json")["lanes"]["full"]; S.fault = lambda m, k, b: 503; r = build("full"); S.fault = None
    bad, _ = leaks(r, since); check("T3. closed, and the storage is out for a whole build: nothing paid gets out, the site stays up, the last private copy is as it was", not bad and (SITE / "index.html").exists() and S.items == copy_, (bad[:8], said(r)[-900:]))
    S.fault = lambda m, k, b: 403 if m == "PUT" else None; r = build("full"); S.fault = None; full = load("stamps.json")["lanes"]["full"]
    check("T4. closed, reading works and saving doesn't: said in the log, and the last copy stays whole", S.items == copy_ and "::warning::" in said(r) and r["private"]["failed"] is False and r["private"]["steps"]["save"]["outcome"] == "failure", (r["private"], said(r)[-700:]))
    r = build("quick"); check("T5. ... the next quick build saves again, and doesn't make a full build look overdue", same_build() and load("stamps.json")["lanes"]["full"] == full, (load("stamps.json"), full))
    r = build("hourly", skip=("private",)); needs = {k: r[k] for k in ("fresh", "build", "gate")}; again = workflow("daily", inputs={"lane": "hourly", "asked": "", "why": ""}, run=r["_run"], attempt="2", only=("private",), needs=needs)
    check("T6. only the saving job is run again: it finds the first try's sealed data", again["private"]["steps"]["save"]["outcome"] == "success" and same_build(), (again["private"], said(again)[-600:]))
    n = private()["run"]; W.vars.pop("SFC_PRIVATE_COPY"); r = build("quick"); W.vars["SFC_PRIVATE_COPY"] = "1"; check("T8. closed, but the private storage isn't switched on: the build stops and says so, and all stays as it was", r["build"]["result"] == "failure" and r["deploy"]["result"] == "skipped" and private()["run"] == n and "saved nowhere" in said(r), (r["build"]["result"], said(r)[-500:]))
    kept = list(W.caches); W.caches[:] = [c for c in kept if c[0].startswith("ocr-")]; r = build("quick"); closed_ok("T7. every cache is gone (GitHub deletes them now and then), the quick build", r, len(W.caches)); W.caches[:] = kept + W.caches
    # GPT's job 61, point 3: what is kept can't be read for one build, and everything else works
    def three(): e = json.loads(S.items["f/" + private()["rest"][0]][0]); return {k: v for k, v in {**private()["files"], **e}.items() if k.startswith(("data/past/", "tiles/kelp/")) or k in ("data/kelp.json", "data/accuracy.json")}
    had = three(); S.fault = lambda m, k, b: 503 if m == "GET" and k.startswith("k/") else None; r = build("quick"); S.fault = None
    check("T9. closed, the past days, kelp and scores can't be read for one build: the paid copy goes on with the last ones beside the new readings, and says so", len(had) >= 4 and three() == had and set(private().get("carried") or {}) == {"past", "kelp", "accuracy"} and private_file("stamps.json")["built"] == load("stamps.json")["built"] and "the last ones saved go on" in said(r), (len(had), len(three()), private().get("carried"), said(r)[-700:]))
    build("quick"); check("T10. ... the next build has its own again", not private().get("carried") and set(three()) >= set(had), private().get("carried"))
def scene_back():
    last = private_file("accuracy.json")["built"]; n, k = lines_kept(), json.loads(S.items["k/past.json"][0])["files"]; W.vars.pop("SFC_PUBLIC_DATA"); quick = build("quick")
    check("B1. the way back, a quick build comes first: everything it carries is there again", quick["deploy"]["result"] == "success" and load("app.json")["built"] == private_file("app.json")["built"], said(quick)[-1500:])
    t0 = time.time(); r = build(smoke=True); check("B2. one full build by hand: every paid file is public again, a new chart, the private copy goes on", r["deploy"]["result"] == "success" and same_build() and {"app.json", "wind.json", "currents.json", "now.json", "kelp.json", "accuracy.json", "past"} <= {p.name for p in (SITE / "data").iterdir()} and (SITE / "tiles/kelp").exists(), said(r)[-1500:])
    check("B3. ... past days, scores and kelp are not older than on the closed days", {p for p in k} <= {str(p.relative_to(SITE / "data")) for p in (SITE / "data/past").rglob("*") if p.is_file()} and load("accuracy.json")["built"] >= last, (load("accuracy.json"), last))
    check("B4. ... and the open caches start again from the sealed ones", any(c[0].startswith(f"feeds-{r['_run']}") for c in W.caches), [c[0] for c in W.caches])
    r2 = workflow("accuracy"); check("B5. the accuracy log's branch catches up with the private one and goes on, with the run that was on the branch alone (O9)", lines_branch() == lines_kept() == n + 2, (lines_branch(), lines_kept(), n, said(r2)[-900:]))
    r3 = build("hourly"); check("B6. the next hourly build is an ordinary one", "The public files are open." in said(r3) and r3["deploy"]["result"] == "success", said(r3)[-600:])
    print(f"     (the full build took {r['_s']} s here, with nothing to download; on GitHub add its waiting, its installing and the sources)")

if __name__ == "__main__":
    if sys.argv[1:2] == ["branch"]: write_branch(Path(sys.argv[2]), Path(sys.argv[2])); print(f"Written, for the branch {BRANCH}. Nothing is started."); sys.exit(0)
    t0 = time.time(); setting(); print(f"Set up in {OUT} ({time.time() - t0:.0f} s)", flush=True)
    for name, f in (("off", scene_off), ("open", scene_open), ("github", scene_github), ("day", scene_day), ("closed", scene_closed), ("trouble", scene_trouble), ("back", scene_back)):
        if ONLY and name not in ONLY: continue
        t = time.time(); f(); print(f"---- {name}: {time.time() - t:.0f} s", flush=True)
    check("Z1. no key in any log or build copy", not [p for p in [*OUT.glob("logs/*.txt")] if SECRET in p.read_text(errors="replace")])
    print("Refused, as nothing outside may be asked:", ", ".join(f"{h} ({refused.count(h)})" for h in sorted(set(refused))) or "nothing")
    print("Stand-ins: " + "; ".join(f"{a}: {b}" for a, b in STANDINS.items()))
    print("ALL PASS" if not fails else f"FAILS: {len(fails)}"); sys.exit(1 if fails else 0)
