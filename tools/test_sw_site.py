"""The offline code on a server that behaves as Cloudflare Pages does (Dec 24, 2026: criteria 15 to 18, 40 and 41), and with this app's own settings.
A small server here passes on the app's files: privacy.html is sent on to privacy, pages carry a policy header, and the test can change any answer.
- every page opens with no signal, at each address it can have
- a new version comes as one set or not at all; nothing in the set changes after that; a data file that fails never holds it back
- a file that isn't the one this version was made with is refused, and a first install waits for every file the app needs
- a refused data file (401, 402) reaches the app as refused; the last good copy isn't lost, but none shows again until the day's data comes, also with no signal
- a slow download that keeps coming gets through; an install cut short and sent out again with other files is never a mix
- a page in place of a data file, or half a file, is never kept; path starts the site names are never kept or answered here

    python3 tools/run_gate.py --only test_sw_site.py
"""
import asyncio, hashlib, http.server, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.error, urllib.request
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:700]}"
    if not ok: fails.append(name)
LINE, SUMS = "const SITE = { build: '', files: [], skip: [] };", "const SUMS = {};"
EXTRA = ["signin", "terms", "help/", "licenses.html", "other/app.js"]
SKIP = ["/api/", "/switches.json", "/data/other/"]
POLICY = "default-src 'self'; frame-ancestors 'none'"

def free(path):
    try:
        with urllib.request.urlopen(BASE + path.lstrip("/")) as r: return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e: return e.code, "text/plain", b"not found"

class Site:   # one site: `say` changes answers, path -> (status, type, body, headers) or a function of the usual one
    def __init__(s, plain=False):
        s.build, s.say, s.asked, s.down, s.plain, s.after, s.sums, s.rev, s.slow, s.swap, s.n = "b1", {}, [], False, plain, None, False, "", None, [], 0
        site = s
        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            def log_message(self, *a): pass
            def do_GET(self):
                if site.down: self.close_connection = True; self.connection.close(); return
                p = self.path.split("?")[0]; site.asked.append(p)
                try: st, ty, body, hd = site.answer(p)
                except Exception as e: st, ty, body, hd = 500, "text/plain", repr(e).encode(), {}
                self.send_response(st)
                for k, v in {"Content-Type": ty, "Content-Length": str(len(body)), "Cache-Control": "no-cache", **hd}.items(): self.send_header(k, v)
                self.end_headers()
                try:
                    bit = site.slow(p) if site.slow else None   # (how big each piece is and how long until the next)
                    if not bit: self.wfile.write(body); return
                    for i in range(0, len(body), bit[0]): self.wfile.write(body[i:i + bit[0]]); self.wfile.flush(); time.sleep(bit[1])
                except OSError: pass
        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True
            def handle_error(self, *a): pass
        s.srv = S(("127.0.0.1", 0), H); s.url = f"http://127.0.0.1:{s.srv.server_address[1]}/"; threading.Thread(target=s.srv.serve_forever, daemon=True).start()
    def usual(s, p):
        if s.plain: return (*free(p), {})
        if p.endswith("/index.html"): return 308, "text/plain", b"", {"Location": "/"}
        if p == "/help/": return 200, "text/html; charset=utf-8", b"<!doctype html><title>help</title>", {}
        if p.endswith(".html"): return 308, "text/plain", b"", {"Location": p[:-5]}
        pol = {"Content-Security-Policy": POLICY}
        if p in ("/signin", "/terms"): return 200, "text/html; charset=utf-8", f"<!doctype html><title>{p[1:]}</title><h1>{p[1:]} {s.build}</h1>".encode(), pol
        if p == "/other/app.js": return 200, "text/javascript", f"window.__other = '{s.build}';".encode(), {}
        if p.startswith("/api/") or p == "/switches.json" or p.startswith("/data/other/"): return 200, "application/json", json.dumps({"n": len(s.asked)}).encode(), {}
        if p == "/sw.js":
            t = free(p)[2].decode().replace('CALM = 8000', 'CALM = 1500').replace(LINE, f"const SITE = {json.dumps({'build': s.build, 'files': EXTRA, 'skip': SKIP})};");
            t = re.sub(r"^const SUMS = \{.*\};$", SUMS, t, flags=re.M)   # (the packed code can carry the real files' checksums; this site's own come below)
            for x, y in s.swap: assert t.count(x) == 1, x; t = t.replace(x, y)
            t = t.replace(SUMS, "const SUMS = " + json.dumps({f: hashlib.sha256(s.usual("/" + f)[2]).hexdigest() for f in ("app.js", "home.js", "app.css")}) + ";") if s.sums else t; r = 200, "text/javascript", t.encode(), {}
            if s.after: s.build, s.after = s.after, None
            return r
        if p in ("/", "/privacy", "/licenses"): return (*free(p if p == "/" else p + ".html"), {})
        st, ty, body = free(p)
        if p in ("/app.js", "/home.js"): body += f"\n/* set {s.build} {s.rev}*/".encode()
        return st, ty, body, {}
    def answer(s, p):
        if p == "/blank": return 200, "text/html", b"<!doctype html><title>blank</title>", {}
        x = s.say.get(p); return x(s.usual(p)) if callable(x) else x or s.usual(p)

GET = """async p => { try { const r = await fetch(p, { cache: 'no-cache' }), t = await r.text(); return { st: r.status, saved: r.headers.get('X-SFC-Saved'), set: (/set (b\\d)/.exec(t) || [])[1] || null, n: t.length, head: t.slice(0, 60), js: (() => { try { return JSON.parse(t); } catch (e) { return null; } })() }; } catch (e) { return { st: 0 }; } }"""
INUSE = """async () => { let best = null; for (const k of await caches.keys()) if (k.startsWith('sfc-shell-')) { const c = await caches.open(k), m = await c.match('/sfc-set.json'), { n, ok } = m ? await m.json() : {}; if (m && (!best || n > best.n)) best = { n, ok, k, l: (await c.keys()).map(r => new URL(r.url).pathname) }; } return best; }"""   # the set in use: the marked one with the highest number
KEPT = "async () => { const o = {}; for (const k of await caches.keys()) o[k] = (await (await caches.open(k)).keys()).map(r => new URL(r.url).pathname); return o; }"
REG = """async () => { await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }); await Promise.race([navigator.serviceWorker.ready, new Promise(f => setTimeout(f, 20000))]); for (let i = 0; i < 100 && !navigator.serviceWorker.controller; i++) await new Promise(f => setTimeout(f, 100)); return !!navigator.serviceWorker.controller; }"""
UPD = """async () => { const r = await navigator.serviceWorker.getRegistration(), was = r.active; try { await r.update(); } catch (e) { return 'no'; } const w = r.installing || r.waiting; if (!w) return r.active === was ? 'none' : 'activated';
  return new Promise(f => { const l = () => { if (w.state === 'activated' || w.state === 'redundant') f(w.state); }; w.onstatechange = l; l(); setTimeout(() => f('waiting: ' + w.state), 60000); }); }"""
BLANK = "blank"   # a page with nothing on it: the worker alone is tested

async def start(b, site):
    ctx = await b.new_context(); pg = await ctx.new_page(); pg.set_default_timeout(60000)
    await pg.goto(site.url + BLANK); ok = await pg.evaluate(REG); return ctx, pg, ok
shell = lambda k: next((x for x in k if x.startswith("sfc-shell-") and "/sfc-set.json" in k[x]), "")   # a set without its mark is never in use

async def pages(b):
    s = Site(); s.say["/data/app.json"] = (401, "application/json", b'{"error":"signin"}', {}); s.say["/data/usgs.json"] = (402, "application/json", b'{"error":"plan"}', {})
    ctx, pg, ok = await start(b, s); check("it_installs_though_two_data_files_were_refused", ok, "")
    k = await pg.evaluate(KEPT); check("the_set_is_named_from_the_build", shell(k).endswith("-b1"), list(k))
    kept = k[shell(k)]; check("the_sites_own_files_are_in_it", {"/signin", "/terms", "/licenses.html", "/other/app.js", "/app.js", "/data/mpa.json"} <= set(kept), kept[-20:]); check("and_no_refused_one", not {"/data/app.json", "/data/usgs.json"} & set(kept), "")
    s.down = True
    for a, want in (("", "Saltwater"), ("index.html", "Saltwater"), ("?pay=done", "Saltwater"), ("privacy.html", "rivacy"), ("privacy", "rivacy"), ("licenses.html", "icenses"), ("licenses", "icenses"), ("signin", "signin"), ("signin.html", "signin"), ("terms", "terms"), ("help/", "help")):
        p2 = await ctx.new_page(); t = ""
        try: r = await p2.goto(s.url + a, wait_until="domcontentloaded", timeout=15000); t = await p2.title(); h = r.headers.get("content-security-policy")
        except Exception as e: t, h = repr(e)[:160], None
        check(f"no_signal_opens_/{a}", want in t, t)
        if a == "signin": check("with_its_own_policy", h == POLICY, h)
        await p2.close()
    s.down = False; s.say.clear(); r = await pg.evaluate(GET, "/data/usgs.json"); await pg.wait_for_timeout(300); s.down = True; r2 = await pg.evaluate(GET, "/data/usgs.json")
    check("a_refused_data_file_comes_when_asked_for", r["st"] == 200 and r2["st"] == 200 and r2["js"], [r["st"], r2["st"]]); await ctx.close(); s.srv.shutdown()

INST = """async () => { const r = await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }).catch(() => null), w = r && (r.installing || r.waiting || r.active); if (!w) return 'no';
  return new Promise(f => { const l = () => { if (w.state === 'activated' || w.state === 'redundant') f(w.state); }; w.onstatechange = l; l(); setTimeout(() => f('waiting: ' + w.state), 70000); }); }"""
async def first_install(b):   # an app that opens offline without its spots or areas is worse than one that tries again: a first install has every file, however slow, or doesn't count
    for name, say in (("failed", (500, "text/plain", b"x", {})), ("missing", (404, "text/plain", b"x", {})), ("answered_with_a_page", (200, "text/html", b"<!doctype html>home", {}))):
        s = Site(); s.say["/data/zones.json"] = say; ctx = await b.new_context(); pg = await ctx.new_page(); await pg.goto(s.url + BLANK)
        r = await pg.evaluate(INST); check(f"a_first_install_with_a_file_{name}_doesnt_count", r == "redundant", r); s.say.clear(); r = await pg.evaluate(INST); k = await pg.evaluate(KEPT); check(f"and_the_next_try_has_it_all_{name}", r == "activated" and "/data/zones.json" in k[shell(k)], r); await ctx.close(); s.srv.shutdown()
    s = Site(); s.say["/data/app.json"] = (503, "text/plain", b"x", {}); ctx = await b.new_context(); pg = await ctx.new_page(); await pg.goto(s.url + BLANK); r = await pg.evaluate(INST); check("nor_with_todays_file_failed", r == "redundant", r); await ctx.close(); s.srv.shutdown()
    s = Site(); ctx = await b.new_context(); pg = await ctx.new_page(); await pg.goto(s.url + BLANK); await pg.evaluate("caches.open('another-app').then(c => c.put('/data/zones.json', new Response('{\"theirs\":1}')))"); s.say["/data/zones.json"] = (500, "text/plain", b"x", {})
    r = await pg.evaluate(INST); check("another_apps_copy_doesnt_count", r == "redundant", r); await ctx.close(); s.srv.shutdown()
    wait = [25]   # (30 seconds with nothing at all arriving is a download that has stopped)
    def slow(x): time.sleep(wait[0]); return x
    s = Site(); s.say["/data/zones.json"] = slow; ctx = await b.new_context(); pg = await ctx.new_page(); await pg.goto(s.url + BLANK); r = await pg.evaluate(INST); k = await pg.evaluate(KEPT); check("a_slow_one_is_waited_for", r == "activated" and "/data/zones.json" in k[shell(k)], r)
    s.build = "b2"; wait[0] = 36; t = time.time(); r = await pg.evaluate(UPD); t = time.time() - t; check("an_update_doesnt_wait_past_30_seconds", r == "activated" and t < 35, [r, t]); s.down = True; r = await pg.evaluate(GET, "/data/zones.json"); check("it_keeps_the_copy_it_had", r["st"] == 200 and r["js"], r["st"]); await ctx.close(); s.srv.shutdown()

async def wiped(b):   # another app at this address, or the phone itself, threw this version's files away: they come back whole at the next opening with signal
    s = Site(); s.sums = True; ctx, pg, _ = await start(b, s); before = await pg.evaluate(INUSE); name, want = before["k"], set(before["l"]); wipe = "async () => { for (const k of await caches.keys()) if (k.startsWith('sfc-shell-')) await caches.delete(k); }"
    async def whole(n=120):
        k = None
        for _ in range(n):
            k = await pg.evaluate(INUSE)
            if k and want <= set(k["l"]): return True
            await pg.wait_for_timeout(250)
        return sorted(want - set(k["l"] if k else []))[:4]
    opened = lambda: pg.goto(s.url + BLANK)
    await pg.evaluate(wipe); r = await pg.evaluate(GET, "/app.js"); check("meanwhile_the_site_answers", r["st"] == 200, r); await opened(); w = await whole(); check("a_wiped_set_comes_back_whole", w is True, w)
    await opened(); s.down = True; r = [(await pg.evaluate(GET, p))["st"] for p in ("/", "/app.js", "/home.js", "/data/mpa.json")]; check("and_opens_with_no_signal", r == [200] * 4, r); s.down = False
    await pg.evaluate("async () => { for (const k of await caches.keys()) if (k.startsWith('sfc-shell-')) await (await caches.open(k)).delete('/home.js'); }"); await opened(); await pg.evaluate(GET, "/home.js"); await opened(); w = await whole(); check("so_does_one_file", w is True, w)
    await pg.evaluate(wipe); await opened(); s.down = True; r = await pg.evaluate(GET, "/app.js"); check("with_no_signal_it_just_fails", r["st"] == 0, r); await pg.wait_for_timeout(2500); s.down = False; s.asked.clear(); await opened(); await asyncio.gather(*[pg.evaluate(GET, p) for p in ("/app.js", "/home.js", "/app.css", "/boot.js")]); w = await whole(); n = s.asked.count("/fish.js"); check("and_the_next_time_it_works_once_for_all", w is True and n == 1, [w, n])
    await pg.evaluate(wipe); s.build = "b2"; await pg.evaluate(GET, "/app.js"); await opened(); await pg.wait_for_timeout(4000); k = await pg.evaluate(KEPT); check("never_the_next_versions_files_under_this_name", not [x for x in k if x.startswith(name) and "/app.js" in k[x]], list(k))
    r = await pg.evaluate(UPD); k = await pg.evaluate(KEPT); check("and_the_next_version_comes_as_always", r in ("activated", "none") and shell(k).endswith("-b2") and "/app.js" in k[shell(k)], [r, list(k)]); await ctx.close(); s.srv.shutdown()

async def right_files(b):   # a delivery server that still hands out one old file under the new number
    s = Site(); s.sums = True; ctx, pg, ok = await start(b, s); sets = lambda: pg.evaluate(f"async () => Promise.all(['/app.js', '/home.js'].map(async p => (await ({GET})(p)).set))"); check("the_right_files_install", ok and await sets() == ["b1", "b1"], ok)
    old = s.usual("/home.js"); s.build = "b2"; s.say["/home.js"] = old; r = await pg.evaluate(UPD); check("one_old_file_under_the_new_number_stops_the_update", r in ("redundant", "no") and await sets() == ["b1", "b1"], [r, await sets()])
    s.say.clear(); r = await pg.evaluate(UPD); check("and_the_right_one_lets_it_in", r == "activated" and await sets() == ["b2", "b2"], [r, await sets()]); await ctx.close(); s.srv.shutdown()

async def the_sums_line(b):   # tools/app_sums.py writes the line when the app is sent out
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); d = tempfile.mkdtemp(); w = os.path.join(d, "web"); shutil.copytree(os.path.join(root, "web"), w, ignore=shutil.ignore_patterns("tiles", "data", "ocr")); run = lambda *more: subprocess.run([sys.executable, os.path.join(root, "tools/app_sums.py"), w, *more], capture_output=True, text=True); read = lambda: open(os.path.join(w, "sw.js"), encoding="utf-8").read()
    src = read(); there = len(re.findall(r"^const SUMS = \{.*\};$", src, re.M)); src = re.sub(r"^const SUMS = \{.*\};$", SUMS, src, flags=re.M); check("the_sums_line_is_there_once", there == 1, there); open(os.path.join(w, "sw.js"), "w", encoding="utf-8").write(src)   # (filled in already when the gate tests the packed code as it goes out)
    r = run(); a = read(); m = re.search(r"^const SUMS = (\{.+\});$", a, re.M); sums = json.loads(m.group(1)) if m else {}
    files = [f for x in re.findall(r"const (?:FISH|FILES) = \[(.*?)\]", src, re.S) for f in re.findall(r"'([^']+)'", x)]; want = {f for f in files if f.endswith((".js", ".css", ".html"))}
    check("every_code_file_and_page_has_one", r.returncode == 0 and want and set(sums) == want, [r.returncode, r.stderr[-200:], sorted(set(sums) ^ want)[:6]]); check("each_is_right", sums and all(hashlib.sha256(open(os.path.join(w, f), "rb").read()).hexdigest() == h for f, h in sums.items()))
    check("nothing_else_changes", bool(m) and a.replace(m.group(0), SUMS) == src); run(); check("a_second_run_changes_nothing", read() == a and bool(m))
    run("--no-pages"); m = re.search(r"^const SUMS = (.*);$", read(), re.M); check("pages_can_be_left_out", set(json.loads(m.group(1))) == {f for f in want if not f.endswith(".html")} if a != src else False)
    os.makedirs(os.path.join(w, "other")); open(os.path.join(w, "signin.html"), "w").write("<!doctype html>"); open(os.path.join(w, "other/app.js"), "w").write("1"); open(os.path.join(w, "sw.js"), "w").write(a.replace(LINE, 'const SITE = {"build": "x", "files": ["signin", "other/app.js"], "skip": ["/api/"]};')); run(); m = re.search(r"^const SUMS = (.*);$", read(), re.M); check("a_sites_own_code_has_one_too", set(json.loads(m.group(1))) == want | {"other/app.js", "signin"} if a != src else False); run("--no-pages"); m = re.search(r"^const SUMS = (.*);$", read(), re.M); check("and_its_pages_too_unless_left_out", "signin" not in json.loads(m.group(1))); run()
    with open(os.path.join(w, "home.js"), "a") as f: f.write("\n// x")
    run(); check("a_changed_file_gets_its_new_sum", read() != a); os.remove(os.path.join(w, "home.js")); check("a_missing_file_is_an_error", run().returncode != 0); shutil.rmtree(d)

async def never_kept(b):
    s = Site(); ctx, pg, _ = await start(b, s)
    for p in ("/api/me", "/switches.json", "/data/other/x.json"):
        a, c = await pg.evaluate(GET, p), await pg.evaluate(GET, p); check(f"{p}_always_asks", a["js"] and c["js"] and a["js"]["n"] < c["js"]["n"], [a, c])
    k = await pg.evaluate(KEPT); check("and_none_is_kept", not [p for v in k.values() for p in v if p.startswith(tuple(SKIP))], k.keys()); s.down = True
    check("nor_answered_with_no_signal", [(await pg.evaluate(GET, p))["st"] for p in ("/api/me", "/switches.json", "/data/other/x.json")] == [0, 0, 0]); s.down = False
    await pg.evaluate("caches.open('sfc-push').then(c => c.put('/push.json', new Response('{\"k\":\"secret\"}')))"); check("the_notifications_keys_are_never_an_answer", (await pg.evaluate(GET, "/push.json"))["st"] == 404)
    s.say["/receipt"] = (200, "text/html", b"<!doctype html>Ann", {"Cache-Control": "private, no-store"}); a = await pg.evaluate(GET, "/receipt"); await pg.wait_for_timeout(300); s.down = True; check("nor_a_page_marked_private", "Ann" in a["head"] and (await pg.evaluate(GET, "/receipt"))["st"] == 0); s.down = False
    s.say["/nope.json"] = (200, "text/html", b"<!doctype html>home", {}); s.say["/nope.js"] = (200, "text/html", b"<!doctype html>home", {}); [await pg.evaluate(GET, p) for p in ("/nope.json", "/nope.js")]; await pg.wait_for_timeout(300)
    check("a_page_in_place_of_a_file_isnt_kept", not [p for v in (await pg.evaluate(KEPT)).values() for p in v if "nope" in p]); await ctx.close(); s.srv.shutdown()

async def refused(b):
    s = Site(); ctx, pg, _ = await start(b, s); A = "/data/app.json"; good = await pg.evaluate(GET, A); await pg.wait_for_timeout(400); check("todays_file_comes", good["st"] == 200 and good["saved"] is None and good["js"], good["st"]); size = good["n"]; await pg.evaluate(GET, "/data/wind.json"); await pg.wait_for_timeout(300)
    for st in (401, 402):
        s.say[A] = (st, "application/json", b'{"error":"no"}', {}); r = await pg.evaluate(GET, A); check(f"{st}_reaches_the_app", r["st"] == st and r["saved"] is None, r)
    # after a no, a kept copy is no answer, whatever the reason the server isn't heard: until it next sends the day's data
    W = "/data/wind.json"; no = lambda r: r["st"] == 0
    s.down = True; r = [await pg.evaluate(GET, x) for x in (A, W)]; check("after_a_no_no_copy_shows_with_no_signal", no(r[0]) and no(r[1]), [x["st"] for x in r]); s.down = False
    s.say[A] = (503, "application/json", b'{"error":"x"}', {}); r = await pg.evaluate(GET, A); check("a_fault_doesnt_take_the_no_back", r["st"] == 503 and r["saved"] is None, r["st"]); s.say[W] = (402, "application/json", b'{"error":"no"}', {})
    s.say.clear(); r = await pg.evaluate(GET, A); check("then_the_data_comes", r["st"] == 200 and r["saved"] is None, r["st"]); s.down = True; r = [await pg.evaluate(GET, x) for x in (A, W)]
    check("and_from_then_on_the_copies_show_again", [x["st"] for x in r] == [200, 200] and r[0]["saved"] == "1" and r[0]["n"] == size, [x["st"] for x in r]); s.down = False
    s.say[W] = (402, "application/json", b'{"error":"no"}', {}); await pg.evaluate(GET, W); s.down = True; r = await pg.evaluate(GET, A); check("a_no_to_another_file_isnt_one_to_the_day", r["st"] == 200, r["st"]); s.down = False; s.say.clear()
    for name, say in (("a_fault", (502, "application/json", b'{"error":"x"}', {})), ("the_home_page_instead", (200, "text/html; charset=utf-8", b"<!doctype html><title>Home</title>", {}))):
        s.say[A] = say; r = await pg.evaluate(GET, A); await pg.wait_for_timeout(200); check(f"{name}_gives_the_marked_copy", r["st"] == 200 and r["saved"] == "1" and r["n"] == size, [r["st"], r["saved"], r["n"]])
    s.say[A] = (200, "application/json", b'{"built": "2026', {}); await pg.evaluate(GET, A); await pg.wait_for_timeout(300); s.down = True; r = await pg.evaluate(GET, A); check("half_a_file_isnt_kept", r["js"] and r["n"] == size, r["n"]); s.down = False
    s.say[A] = (200, "application/json", b'{"old": 1}', {"X-SFC-Saved": "1"}); r = await pg.evaluate(GET, A); await pg.wait_for_timeout(300); s.down = True; r2 = await pg.evaluate(GET, A)
    check("the_servers_old_copy_is_passed_on_as_old", r["js"] == {"old": 1} and r["saved"] == "1", r); check("and_doesnt_replace_a_newer_one", r2["n"] == size, r2["n"]); s.down = False
    s.say[A] = (200, "application/json", b'{"built": "2099-01-01T10:00Z", "old": 2}', {"X-SFC-Saved": "1"}); await pg.evaluate(GET, A); await pg.wait_for_timeout(300); s.down = True; r = await pg.evaluate(GET, A); check("unless_it_is_the_newer_one", r["js"] and r["js"].get("old") == 2, r["n"]); s.down = False
    W = "/data/kelp.json"; s.say[W] = (200, "text/html", b"<!doctype html>home", {}); r = await pg.evaluate(GET, W); check("a_page_for_data_with_no_copy_is_a_failure", r["st"] == 0, r); await ctx.close(); s.srv.shutdown()

async def a_slow_no(b):   # (1 second stands in for the 9) the first one comes too late to hold the copy back; the next time it's known
    s = Site(); s.swap = [("DATA_WAIT = 9000", "DATA_WAIT = 1000")]; A = "/data/app.json"; ctx, pg, _ = await start(b, s); await pg.evaluate(GET, A); await pg.wait_for_timeout(300)
    def late(x): time.sleep(2.5); return 402, "application/json", b'{"error":"plan"}', {}
    s.say[A] = late; r = await pg.evaluate(GET, A); await pg.wait_for_timeout(2500); r2 = await pg.evaluate(GET, A); check("a_slow_no_is_waited_for_the_next_time", r["saved"] == "1" and r2["st"] == 402, [r["st"], r["saved"], r2["st"]])
    def late_yes(x): time.sleep(2.5); return x
    s.say[A] = late_yes; r = await pg.evaluate(GET, A); check("and_so_is_a_slow_yes_after_it", r["st"] == 200 and r["saved"] is None, [r["st"], r["saved"]]); s.say.clear(); await ctx.close(); s.srv.shutdown()

async def one_set(b):
    s = Site(); ctx, pg, _ = await start(b, s); sets = lambda: pg.evaluate(f"async () => Promise.all(['/app.js', '/home.js'].map(async p => (await ({GET})(p)).set))")
    check("first_set", await sets() == ["b1", "b1"], await sets()); s.build = "b2"; await sets(); await pg.wait_for_timeout(500); check("one_file_never_changes_alone", await sets() == ["b1", "b1"], await sets())
    s.say["/data/mpa.json"] = (503, "text/plain", b"busy", {}); s.say["/data/spots.json"] = (200, "text/html", b"<!doctype html>home", {}); r = await pg.evaluate(UPD); check("a_failed_data_file_doesnt_hold_it_back", r == "activated", r); check("the_new_set_whole", await sets() == ["b2", "b2"], await sets())
    k = await pg.evaluate(KEPT); check("the_old_one_is_gone", len([x for x in k if x.startswith("sfc-shell-")]) == 1 and shell(k).endswith("-b2"), list(k)); s.down = True; r = [(await pg.evaluate(GET, p)) for p in ("/data/mpa.json", "/data/spots.json")]; check("and_the_data_files_from_before_are_kept", all(x["st"] == 200 and x["js"] for x in r), [x["st"] for x in r]); s.down = False; s.say.clear()
    for name, say in (("missing", (404, "text/plain", b"no", {})), ("answered_with_a_page", (200, "text/html", b"<!doctype html>home", {}))):
        s.build = "b3"; s.say["/home.js"] = say; r = await pg.evaluate(UPD); s.down = True; check(f"a_file_{name}_stops_the_update", r in ("redundant", "no") and await sets() == ["b2", "b2"], [r, await sets()]); s.down = False; s.say.clear()
    s.build, s.after = "b4", "b5"; r = await pg.evaluate(UPD); check("a_site_that_changed_meanwhile_isnt_mixed", r in ("redundant", "no") and await sets() == ["b2", "b2"], [r, await sets()]); r = await pg.evaluate(UPD); check("and_the_next_check_gets_it", r == "activated" and await sets() == ["b5", "b5"], [r, await sets()])
    await ctx.close(); s.srv.shutdown()

async def weak_signal(b):   # (3 seconds stand in for the 30) the day's data trickles in, or stops halfway, for longer than that: the files after it still arrive
    FAST = [("STALL = 30000", "STALL = 3000")]
    for name, slow in (("slow_data", lambda p: (len(free(p)[2]) // 12 + 1, .5) if p.startswith("/data/") and p != "/data/app.json" else None), ("data_that_stops", lambda p: (len(free(p)[2]) // 2 + 1, 9) if p.startswith("/data/") else None)):
        s = Site(); s.swap = FAST; ctx, pg, ok = await start(b, s); s.build, s.slow = "b2", slow; r = await pg.evaluate(UPD); check(f"{name}_doesnt_stop_an_update", ok and r == "activated", r); await ctx.close(); s.slow = None; s.srv.shutdown()

async def sent_again(b):   # an install cut short, then the same version sent out again with other files
    s = Site(); s.sums = True; s.say["/pages.js"] = (500, "text/plain", b"x", {}); ctx = await b.new_context(); pg = await ctx.new_page(); pg.set_default_timeout(60000); await pg.goto(s.url + BLANK); r = await pg.evaluate(INST); s.say.clear(); s.rev = "again"; r2 = await pg.evaluate(INST)
    s.down = True; t = await pg.evaluate("async () => Promise.all(['/app.js', '/home.js'].map(async p => (await (await fetch(p)).text()).endsWith('again*/')))"); check("an_install_cut_short_is_never_a_mix", r == "redundant" and r2 == "activated" and t == [True, True], [r, r2, t]); await ctx.close(); s.srv.shutdown()

async def pages_that_vary(b):   # a delivery server that writes something of its own into pages: the set isn't fetched anew at every opening
    s = Site(); s.swap = [("RECHECK = 15 * 60000", "RECHECK = 1000")]
    def vary(x): s.n += 1; return x[0], x[1], x[2] + f"<!-- {s.n} -->".encode(), x[3]
    s.say["/"] = vary; ctx, pg, ok = await start(b, s); n = []
    async def again(): await pg.wait_for_timeout(1200); s.asked.clear(); await pg.goto(s.url + BLANK); await pg.wait_for_timeout(5000); n.append(s.asked.count("/fish.js")); return await pg.evaluate(INUSE)
    for _ in range(8):   # until the one new set is in and compared (a slow machine needs more than one opening), then two more openings: nothing
        k = await again()
        if k and k["n"] >= 2 and k["ok"]: break
    first = len(n); k = [await again(), await again()][1]; check("pages_that_vary_dont_bring_the_set_again_and_again", ok and n[first:] == [0, 0] and k and k["n"] == 2 and k["ok"], [n, first, k]); await ctx.close(); s.srv.shutdown()

async def this_app(b):   # with its own settings: the same files as always, one set, nothing new asked but the worker itself once more
    s = Site(plain=True); sw = free("sw.js")[2].decode(); check("the_marked_line_is_there_once", sw.count(LINE) == 1, sw.count(LINE)); ctx, pg, ok = await start(b, s); k = await pg.evaluate(KEPT)
    ns = {}; files = [f for x in re.findall(r"const (?:FISH|FILES) = \[(.*?)\]", sw, re.S) for f in re.findall(r"'([^']+)'", x)]; want = {("/" + f).replace("/./", "/") for f in files}
    check("the_same_set_as_always", ok and re.fullmatch(r"sfc-shell-v\d+", shell(k)) and set(k[shell(k)]) == want | {"/sfc-set.json"}, [shell(k), sorted(set(k.get(shell(k), [])) ^ want)[:8]])
    asked = [p for p in s.asked if p not in ("/blank", "/favicon.ico")]; twice = {p for p in asked if asked.count(p) > 1}; check("each_file_asked_once", twice <= {"/sw.js"} and set(asked) - {"/sw.js"} <= want, [twice, sorted(set(asked) - want)[:6]])
    num = re.search(r"'sfc-shell-v\d+'", sw).group(0); s.say["/sw.js"] = (200, "text/javascript", sw.replace(num, "'sfc-shell-v9999'").encode(), {}); s.say["/data/mpa.json"] = (503, "text/plain", b"busy", {}); r = await pg.evaluate(UPD); check("here_a_release_waits_for_its_data_files", r == "redundant", r)
    s.say.clear()
    r = await pg.evaluate("async () => { for (const k of ['sfc-tiles2', 'sfc-keep', 'sfc-keep-all']) await (await caches.open(k)).put('/tiles/rock/' + k, new Response(k)); }"); s.down = True
    check("rock_tiles_saved_for_the_boat_still_open", [(await pg.evaluate(GET, f"/tiles/rock/{k}"))["head"] for k in ("sfc-tiles2", "sfc-keep", "sfc-keep-all")] == ["sfc-tiles2", "sfc-keep", "sfc-keep-all"], ""); s.down = False
    s.down = True; p2 = await ctx.new_page(); errs = []; p2.on("pageerror", lambda e: errs.append(str(e))); await p2.goto(s.url + "index.html#map", wait_until="domcontentloaded")
    try: await p2.wait_for_selector("body[data-ready='1']", timeout=60000); up = True
    except Exception as e: up = repr(e)[:200]
    check("the_app_starts_with_no_signal", up is True and not errs, [up, errs[:3]]); await ctx.close(); s.srv.shutdown()

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(args=["--no-sandbox"])
        async def part(f):
            try: await f(b)
            except Exception as e: check(f.__name__, False, repr(e))
        for f in (pages, first_install, wiped, right_files, the_sums_line, never_kept, refused, a_slow_no, one_set, weak_signal, sent_again, pages_that_vary, this_app): await part(f)
        await b.close()
    for k, v in sorted(out.items(), key=lambda x: x[1] != "PASS"): print(k, v)
    print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
