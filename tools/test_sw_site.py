"""The offline code on a server that behaves as Cloudflare Pages does (Dec 24, 2026: criteria 15 to 18, 40 and 41), and with this app's own settings.
A small server here passes on the app's files: privacy.html is sent on to privacy, pages carry a policy header, and the test can change any answer.
- every page opens with no signal, at each address it can have
- a new version comes as one set or not at all; nothing in the set changes after that; a data file that fails never holds it back
- a refused data file (401, 402) reaches the app as refused, and the last good copy is neither shown nor lost
- a page in place of a data file, or half a file, is never kept; path starts the site names are never kept or answered here

    python3 tools/run_gate.py --only test_sw_site.py
"""
import asyncio, http.server, json, re, sys, threading, urllib.error, urllib.request
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
out, fails = {}, []
def check(name, ok, detail=""):
    out[name] = "PASS" if ok else f"FAIL {str(detail)[:700]}"
    if not ok: fails.append(name)
LINE = "const SITE = { build: '', files: [], skip: [] };"
EXTRA = ["signin", "terms", "licenses.html", "other/app.js"]
SKIP = ["/api/", "/switches.json", "/data/other/"]
POLICY = "default-src 'self'; frame-ancestors 'none'"

def free(path):
    try:
        with urllib.request.urlopen(BASE + path.lstrip("/")) as r: return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e: return e.code, "text/plain", b"not found"

class Site:   # one site: `say` changes answers, path -> (status, type, body, headers) or a function of the usual one
    def __init__(s, plain=False):
        s.build, s.say, s.asked, s.down, s.plain, s.after = "b1", {}, [], False, plain, None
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
                try: self.wfile.write(body)
                except OSError: pass
        class S(http.server.ThreadingHTTPServer):
            daemon_threads = True
            def handle_error(self, *a): pass
        s.srv = S(("127.0.0.1", 0), H); s.url = f"http://127.0.0.1:{s.srv.server_address[1]}/"; threading.Thread(target=s.srv.serve_forever, daemon=True).start()
    def usual(s, p):
        if s.plain: return (*free(p), {})
        if p.endswith("/index.html"): return 308, "text/plain", b"", {"Location": "/"}
        if p.endswith(".html"): return 308, "text/plain", b"", {"Location": p[:-5]}
        pol = {"Content-Security-Policy": POLICY}
        if p in ("/signin", "/terms"): return 200, "text/html; charset=utf-8", f"<!doctype html><title>{p[1:]}</title><h1>{p[1:]} {s.build}</h1>".encode(), pol
        if p == "/other/app.js": return 200, "text/javascript", f"window.__other = '{s.build}';".encode(), {}
        if p.startswith("/api/") or p == "/switches.json" or p.startswith("/data/other/"): return 200, "application/json", json.dumps({"n": len(s.asked)}).encode(), {}
        if p == "/sw.js":
            t = free(p)[2].decode().replace(LINE, f"const SITE = {json.dumps({'build': s.build, 'files': EXTRA, 'skip': SKIP})};"); r = 200, "text/javascript", t.encode(), {}
            if s.after: s.build, s.after = s.after, None
            return r
        if p in ("/", "/privacy", "/licenses"): return (*free(p if p == "/" else p + ".html"), {})
        st, ty, body = free(p)
        if p in ("/app.js", "/home.js"): body += f"\n/* set {s.build} */".encode()
        return st, ty, body, {}
    def answer(s, p):
        if p == "/blank": return 200, "text/html", b"<!doctype html><title>blank</title>", {}
        x = s.say.get(p); return x(s.usual(p)) if callable(x) else x or s.usual(p)

GET = """async p => { try { const r = await fetch(p, { cache: 'no-cache' }), t = await r.text(); return { st: r.status, saved: r.headers.get('X-SFC-Saved'), set: (/set (b\\d)/.exec(t) || [])[1] || null, n: t.length, head: t.slice(0, 60), js: (() => { try { return JSON.parse(t); } catch (e) { return null; } })() }; } catch (e) { return { st: 0 }; } }"""
KEPT = "async () => { const o = {}; for (const k of await caches.keys()) o[k] = (await (await caches.open(k)).keys()).map(r => new URL(r.url).pathname); return o; }"
REG = """async () => { await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }); await Promise.race([navigator.serviceWorker.ready, new Promise(f => setTimeout(f, 20000))]); for (let i = 0; i < 100 && !navigator.serviceWorker.controller; i++) await new Promise(f => setTimeout(f, 100)); return !!navigator.serviceWorker.controller; }"""
UPD = """async () => { const r = await navigator.serviceWorker.getRegistration(), was = r.active; try { await r.update(); } catch (e) { return 'no'; } const w = r.installing || r.waiting; if (!w) return r.active === was ? 'none' : 'activated';
  return new Promise(f => { const l = () => { if (w.state === 'activated' || w.state === 'redundant') f(w.state); }; w.onstatechange = l; l(); setTimeout(() => f('waiting: ' + w.state), 60000); }); }"""
BLANK = "blank"   # a page with nothing on it: the worker alone is tested

async def start(b, site):
    ctx = await b.new_context(); pg = await ctx.new_page(); pg.set_default_timeout(60000)
    await pg.goto(site.url + BLANK); ok = await pg.evaluate(REG); return ctx, pg, ok
shell = lambda k: next((x for x in k if x.startswith("sfc-shell-")), "")

async def pages(b):
    s = Site(); s.say["/data/app.json"] = (401, "application/json", b'{"error":"signin"}', {}); s.say["/data/zones.json"] = (500, "text/plain", b"x", {})
    ctx, pg, ok = await start(b, s); check("it_installs_though_two_data_files_failed", ok, "")
    k = await pg.evaluate(KEPT); check("the_set_is_named_from_the_build", shell(k).endswith("-b1"), list(k))
    kept = k[shell(k)]; check("the_sites_own_files_are_in_it", {"/signin", "/terms", "/licenses.html", "/other/app.js", "/app.js", "/data/mpa.json"} <= set(kept), kept[-20:]); check("and_no_refused_or_failed_one", not {"/data/app.json", "/data/zones.json"} & set(kept), "")
    s.down = True
    for a, want in (("", "Saltwater"), ("index.html", "Saltwater"), ("?pay=done", "Saltwater"), ("privacy.html", "rivacy"), ("privacy", "rivacy"), ("licenses.html", "icenses"), ("licenses", "icenses"), ("signin", "signin"), ("signin.html", "signin"), ("terms", "terms")):
        p2 = await ctx.new_page(); t = ""
        try: r = await p2.goto(s.url + a, wait_until="domcontentloaded", timeout=15000); t = await p2.title(); h = r.headers.get("content-security-policy")
        except Exception as e: t, h = repr(e)[:160], None
        check(f"no_signal_opens_/{a}", want in t, t)
        if a == "signin": check("with_its_own_policy", h == POLICY, h)
        await p2.close()
    s.down = False; s.say.clear(); r = await pg.evaluate(GET, "/data/zones.json"); await pg.wait_for_timeout(300); s.down = True; r2 = await pg.evaluate(GET, "/data/zones.json")
    check("a_failed_data_file_comes_when_asked_for", r["st"] == 200 and r2["st"] == 200 and r2["js"], [r["st"], r2["st"]]); await ctx.close(); s.srv.shutdown()

async def never_kept(b):
    s = Site(); ctx, pg, _ = await start(b, s)
    for p in ("/api/me", "/switches.json", "/data/other/x.json"):
        a, c = await pg.evaluate(GET, p), await pg.evaluate(GET, p); check(f"{p}_always_asks", a["js"] and c["js"] and a["js"]["n"] < c["js"]["n"], [a, c])
    k = await pg.evaluate(KEPT); check("and_none_is_kept", not [p for v in k.values() for p in v if p.startswith(tuple(SKIP))], k.keys()); s.down = True
    check("nor_answered_with_no_signal", [(await pg.evaluate(GET, p))["st"] for p in ("/api/me", "/switches.json", "/data/other/x.json")] == [0, 0, 0]); s.down = False
    await pg.evaluate("caches.open('sfc-push').then(c => c.put('/push.json', new Response('{\"k\":\"secret\"}')))"); check("the_notifications_keys_are_never_an_answer", (await pg.evaluate(GET, "/push.json"))["st"] == 404)
    s.say["/nope.json"] = (200, "text/html", b"<!doctype html>home", {}); s.say["/nope.js"] = (200, "text/html", b"<!doctype html>home", {}); [await pg.evaluate(GET, p) for p in ("/nope.json", "/nope.js")]; await pg.wait_for_timeout(300)
    check("a_page_in_place_of_a_file_isnt_kept", not [p for v in (await pg.evaluate(KEPT)).values() for p in v if "nope" in p]); await ctx.close(); s.srv.shutdown()

async def refused(b):
    s = Site(); ctx, pg, _ = await start(b, s); A = "/data/app.json"; good = await pg.evaluate(GET, A); await pg.wait_for_timeout(400); check("todays_file_comes", good["st"] == 200 and good["saved"] is None and good["js"], good["st"]); size = good["n"]
    for st in (401, 402):
        s.say[A] = (st, "application/json", b'{"error":"no"}', {}); r = await pg.evaluate(GET, A); check(f"{st}_reaches_the_app", r["st"] == st and r["saved"] is None, r)
    s.down = True; r = await pg.evaluate(GET, A); check("the_good_copy_is_still_there", r["st"] == 200 and r["saved"] == "1" and r["n"] == size, r["st"]); s.down = False
    for name, say in (("a_fault", (502, "application/json", b'{"error":"x"}', {})), ("the_home_page_instead", (200, "text/html; charset=utf-8", b"<!doctype html><title>Home</title>", {}))):
        s.say[A] = say; r = await pg.evaluate(GET, A); await pg.wait_for_timeout(200); check(f"{name}_gives_the_marked_copy", r["st"] == 200 and r["saved"] == "1" and r["n"] == size, [r["st"], r["saved"], r["n"]])
    s.say[A] = (200, "application/json", b'{"built": "2026', {}); await pg.evaluate(GET, A); await pg.wait_for_timeout(300); s.down = True; r = await pg.evaluate(GET, A); check("half_a_file_isnt_kept", r["js"] and r["n"] == size, r["n"]); s.down = False
    s.say[A] = (200, "application/json", b'{"old": 1}', {"X-SFC-Saved": "1"}); r = await pg.evaluate(GET, A); await pg.wait_for_timeout(300); s.down = True; r2 = await pg.evaluate(GET, A)
    check("the_servers_old_copy_is_passed_on_as_old", r["js"] == {"old": 1} and r["saved"] == "1", r); check("and_doesnt_replace_a_newer_one", r2["n"] == size, r2["n"]); s.down = False
    W = "/data/kelp.json"; s.say[W] = (200, "text/html", b"<!doctype html>home", {}); r = await pg.evaluate(GET, W); check("a_page_for_data_with_no_copy_is_a_failure", r["st"] == 0, r); await ctx.close(); s.srv.shutdown()

async def one_set(b):
    s = Site(); ctx, pg, _ = await start(b, s); sets = lambda: pg.evaluate(f"async () => Promise.all(['/app.js', '/home.js'].map(async p => (await ({GET})(p)).set))")
    check("first_set", await sets() == ["b1", "b1"], await sets()); s.build = "b2"; await sets(); await pg.wait_for_timeout(500); check("one_file_never_changes_alone", await sets() == ["b1", "b1"], await sets())
    s.say["/data/mpa.json"] = (503, "text/plain", b"busy", {}); s.say["/data/spots.json"] = (200, "text/html", b"<!doctype html>home", {}); r = await pg.evaluate(UPD); check("a_failed_data_file_doesnt_hold_it_back", r == "activated", r); check("the_new_set_whole", await sets() == ["b2", "b2"], await sets())
    k = await pg.evaluate(KEPT); check("the_old_one_is_gone", len([x for x in k if x.startswith("sfc-shell-")]) == 1 and shell(k).endswith("-b2"), list(k)); s.down = True; r = [(await pg.evaluate(GET, p)) for p in ("/data/mpa.json", "/data/spots.json")]; check("and_the_data_files_from_before_are_kept", all(x["st"] == 200 and x["js"] for x in r), [x["st"] for x in r]); s.down = False; s.say.clear()
    for name, say in (("missing", (404, "text/plain", b"no", {})), ("answered_with_a_page", (200, "text/html", b"<!doctype html>home", {}))):
        s.build = "b3"; s.say["/home.js"] = say; r = await pg.evaluate(UPD); s.down = True; check(f"a_file_{name}_stops_the_update", r in ("redundant", "no") and await sets() == ["b2", "b2"], [r, await sets()]); s.down = False; s.say.clear()
    s.build, s.after = "b4", "b5"; r = await pg.evaluate(UPD); check("a_site_that_changed_meanwhile_isnt_mixed", r in ("redundant", "no") and await sets() == ["b2", "b2"], [r, await sets()]); r = await pg.evaluate(UPD); check("and_the_next_check_gets_it", r == "activated" and await sets() == ["b5", "b5"], [r, await sets()])
    await ctx.close(); s.srv.shutdown()

async def this_app(b):   # with its own settings: the same files as always, one set, nothing new asked but the worker itself once more
    s = Site(plain=True); sw = free("sw.js")[2].decode(); check("the_marked_line_is_there_once", sw.count(LINE) == 1, sw.count(LINE)); ctx, pg, ok = await start(b, s); k = await pg.evaluate(KEPT)
    ns = {}; files = [f for x in re.findall(r"const (?:FISH|FILES) = \[(.*?)\]", sw, re.S) for f in re.findall(r"'([^']+)'", x)]; want = {("/" + f).replace("/./", "/") for f in files}
    check("the_same_set_as_always", ok and re.fullmatch(r"sfc-shell-v\d+", shell(k)) and set(k[shell(k)]) == want, [shell(k), sorted(set(k.get(shell(k), [])) ^ want)[:8]])
    asked = [p for p in s.asked if p not in ("/blank", "/favicon.ico")]; twice = {p for p in asked if asked.count(p) > 1}; check("each_file_asked_once", twice <= {"/sw.js"} and set(asked) - {"/sw.js"} <= want, [twice, sorted(set(asked) - want)[:6]])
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
        for f in (pages, never_kept, refused, one_set, this_app): await part(f)
        await b.close()
    for k, v in sorted(out.items(), key=lambda x: x[1] != "PASS"): print(k, v)
    print("FAILS", fails or "none"); sys.exit(1 if fails else 0)
asyncio.run(main())
