#!/usr/bin/env python3
"""The private copy of the hourly data (requirement "Ocean data only for people who paid", part 2, criteria 12, 13 and 16): tools/private_copy.py
  A. the signature on each request: Amazon's own published examples (R2 speaks the same language)
  B. a first save: every data file of the build is in the storage byte for byte, the list of them written last; nothing else of the site
  C. the next saves: only what changed is sent
  D. a build that isn't whole is not saved, and the storage isn't touched
  E. storage that fails: the last good copy stays whole, whatever goes wrong and whenever
  F. old files go once neither this list nor the last names them; nothing else is ever deleted
  G. a re-run of an older build doesn't replace a newer copy
  H. the key: never printed, never sent, no other address accepted
  I. the record of saves, and what it says about the last 7 days (criterion 16)
  J. the job in daily.yml (before it's connected: the planned one, plans/private-copy-job.yml)
Made-up files and a made-up storage on this machine: no network.        python3 tools/test_private_copy.py
"""
import contextlib, datetime as dt, gzip, hashlib, http.server, io, json, os, re, shutil, sys, tempfile, threading, time, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"): os.environ.pop(k, None)
fails = []
def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else "\n     " + str(info)[-900:]))
    if not cond: fails.append(name)

try: import private_copy as PC
except ImportError as e:
    check("the tool exists (tools/private_copy.py)", False, e); print(f"FAILS: {fails}"); sys.exit(1)

# ---------- A. the signature (docs.aws.amazon.com, "Examples: Signature Calculations in AWS Signature Version 4") ----------
AK, SK = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"   # Amazon's published made-up key
sig = lambda method, url, body=b"", **h: PC.sign(method, url, body, AK, SK, "20130524T000000Z", region="us-east-1", extra={k.replace("_", "-"): v for k, v in h.items()})["Authorization"].rsplit("Signature=", 1)[1]
B = "https://examplebucket.s3.amazonaws.com"
check("A1. reading a file", sig("GET", B + "/test.txt", range="bytes=0-9") == "f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")
check("A2. saving a file", sig("PUT", B + "/test%24file.text", b"Welcome to Amazon S3.", date="Fri, 24 May 2013 00:00:00 GMT", x_amz_storage_class="REDUCED_REDUNDANCY") == "98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd")
check("A3. listing", sig("GET", B + "/?max-keys=2&prefix=J") == "34b48302e7b5fa45bde8084f4b7868a86f0a534bc59db6670ed5711ef69dc6f7")

# ---------- a made-up storage ----------
KEY, SECRET = "made-up-key-id-0123456789", "made-up-secret-9876543210abcdef"
class Store:
    def __init__(self): self.items, self.seen, self.fault, self.page = {}, [], None, 1000
    def names(self, prefix="f/"): return {k for k in self.items if k.startswith(prefix)}
    def puts(self): return [k for m, k in self.seen if m == "PUT"]
S = Store()
NOW = [dt.datetime(2027, 2, 1, 12, 0, tzinfo=dt.timezone.utc)]
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def say(self, st, body=b"", **h):
        self.send_response(st); self.send_header("Content-Length", str(len(body)))
        for k, v in h.items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def go(self):
        u = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(u.query)); key = urllib.parse.unquote(u.path)[len("/ocean/"):]
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)); m = self.command
        S.seen.append((m, key or "list"))
        f = S.fault(m, key, body) if S.fault else None
        if f == "corrupt": body = body[:-1] + b"?"
        elif f == "lie" and m == "PUT": S.items[key] = (b"lost", NOW[0]); return self.say(200, ETag='"%s"' % hashlib.md5(body).hexdigest())
        elif f == "half": self.send_response(200); self.send_header("Content-Length", str(len(S.items[key][0]))); self.end_headers(); self.wfile.write(S.items[key][0][:len(S.items[key][0]) // 2]); self.close_connection = True; return
        elif f == "drop": self.close_connection = True; return
        elif isinstance(f, tuple): return self.say(*f[:2], **(f[2] if len(f) > 2 else {}))
        elif f: return self.say(f, b"<Error><Code>MadeUp</Code></Error>")
        want = PC.sign(m, f"http://{self.headers['Host']}{self.path}", body if f != "corrupt" else b"", KEY, SECRET, self.headers["x-amz-date"],
                       extra={k: self.headers[k] for k in re.search("SignedHeaders=([^,]*)", self.headers.get("Authorization", "SignedHeaders=")).group(1).split(";") if k not in ("", "host", "x-amz-date", "x-amz-content-sha256")})
        if f != "corrupt" and (self.headers.get("Authorization") != want["Authorization"] or self.headers.get("x-amz-content-sha256") != hashlib.sha256(body).hexdigest()): return self.say(403, b"<Error><Code>SignatureDoesNotMatch</Code></Error>")
        if m == "PUT": S.items[key] = (body, NOW[0]); return self.say(200, ETag='"%s"' % hashlib.md5(body).hexdigest())
        if m == "DELETE": S.items.pop(key, None); return self.say(204)
        if q.get("list-type") == "2":
            names = sorted(k for k in S.items if k.startswith(q.get("prefix", "")) and k > q.get("continuation-token", "")); page = names[:S.page]
            x = "".join(f"<Contents><Key>{k}</Key><LastModified>{S.items[k][1]:%Y-%m-%dT%H:%M:%S.000Z}</LastModified><ETag>&quot;{hashlib.md5(S.items[k][0]).hexdigest()}&quot;</ETag><Size>{len(S.items[k][0])}</Size></Contents>" for k in page)
            more = f"<IsTruncated>true</IsTruncated><NextContinuationToken>{page[-1]}</NextContinuationToken>" if len(names) > S.page else "<IsTruncated>false</IsTruncated>"
            return self.say(200, f'<?xml version="1.0" encoding="UTF-8"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/"><Name>ocean</Name>{more}{x}</ListBucketResult>'.encode())
        if key in S.items: return self.say(200, S.items[key][0])
        return self.say(404, b"<Error><Code>NoSuchKey</Code></Error>")
    do_GET = do_PUT = do_DELETE = go
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/ocean"

# ---------- a made-up build ----------
iso = lambda t: t.strftime("%Y-%m-%dT%H:%MZ")
PNG = b"\x89PNG\r\n\x1a\n" + b"k" * 60 + b"\0\0\0\0IEND\xaeB`\x82"
def build(built=None, **over):
    """A site folder as the build hands it over. over: path -> bytes (None: left out)."""
    d = Path(tempfile.mkdtemp(prefix="site-")); built = built or iso(NOW[0])
    files = {"index.html": b"<html>", "app.js": b"//", "data/app.json": b'{"temp":"' + b"A" * 4000 + b'"}', "data/now.json": json.dumps({"built": built, "stations": []}).encode(), "data/wind.json": b'{"t":[1,2,3]}\n',
             "data/stamps.json": json.dumps({"v": 1, "built": built}).encode(), "data/past/index.json": b'{"v":1,"have":[["2026-01-01","2026-01-02"]]}',
             "data/past/2026/2026-01-01.json.gz": gzip.compress(b'{"d":1}', mtime=0), "data/past/2026/2026-01-02.json.gz": gzip.compress(b'{"d":2}', mtime=0),
             "tiles/kelp/14/2700/6513.png": PNG, "tiles/other/1.png": b"\x89PNG\r\n\x1a\n", "vendor/ocr/core.wasm": b"\0asm"}
    files.update(over)
    for n, b in files.items():
        if b is None: continue
        (d / n).parent.mkdir(parents=True, exist_ok=True); (d / n).write_bytes(b)
    return d
MINE = re.compile(r"^(data/|tiles/kelp/)")
sizes = lambda d: {p.name: p.stat().st_size for p in (d / "data").glob("*.json")}
def save(d, expect=None, url=None, env=None, now=None):
    if now: NOW[0] = now
    S.seen.clear(); out = io.StringIO()
    e = {"PRIVATE_URL": url or URL, "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET, "GITHUB_RUN_ID": "77", "GITHUB_SHA": "c" * 40, **(env or {})}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = PC.main(["private_copy.py", "save", str(d), "--expect", json.dumps(sizes(d) if expect is None else expect)], e, now=lambda: NOW[0], pause=lambda s: None)
    return rc, out.getvalue()
def held(items=None):
    """{path: bytes} as the server would read it: the list, the longer list it names, then each file."""
    it = items if items is not None else S.items
    top = json.loads(it["now.json"][0]); names = dict(top["files"]); names.update(json.loads(it["f/" + top["rest"][0]][0]))
    out = {}
    for p, (h, n) in names.items():
        b = it["f/" + h][0]; assert hashlib.sha256(b).hexdigest() == h and len(b) == n, p
        out[p] = b
    return out
def of(d): return {str(p.relative_to(d)): p.read_bytes() for p in d.rglob("*") if p.is_file() and MINE.match(str(p.relative_to(d)))}
def fresh(): S.__init__(); NOW[0] = dt.datetime(2027, 2, 1, 12, 0, tzinfo=dt.timezone.utc)
def same(f):
    """Whether f holds, as text when it breaks."""
    try: return f() is True
    except Exception as e: print("    ", type(e).__name__, e); return False  # noqa: BLE001
later = lambda m: dt.datetime(2027, 2, 1, 12, 0, tzinfo=dt.timezone.utc) + dt.timedelta(minutes=m)

# ---------- B ----------
fresh(); d = build(); rc, out = save(d)
check("B1. a first save ends well", rc == 0, out)
check("B2. every data file of the build is there, byte for byte, and nothing else of the site", same(lambda: held() == of(d)), out)
check("B3. the list is written after every file it names", same(lambda: S.puts().index("now.json") > max(i for i, k in enumerate(S.puts()) if k.startswith("f/"))), S.puts())
check("B4. what is stored is looked at again before the list names it", same(lambda: S.seen[S.seen.index(("PUT", "now.json")) - 1] == ("GET", "list")), S.seen)
top = json.loads(S.items["now.json"][0]) if "now.json" in S.items else {}
check("B5. the list says when the build was made, when it was saved, and from which run", top.get("v") == 1 and (top.get("built") or "")[:16] + "Z" == iso(later(0)) and top.get("saved", "").startswith("2027-02-01T12:00") and top.get("run") == "77", top)
check("B6. the hourly files are in the short list, the past days and kelp squares in the long one", set(top.get("files", {})) == {"data/app.json", "data/now.json", "data/wind.json", "data/stamps.json"}, top)
fresh(); S.page = 2; rc, out = save(build()); check("B7. a storage that answers its listing in pages", rc == 0 and same(lambda: len(held()) == 8), out)

# ---------- C ----------
fresh(); save(build()); a = build(iso(later(60)), **{"data/wind.json": b'{"t":[4]}'}); rc, out = save(a, now=later(60))
check("C1. the next build: only its changed files are sent", rc == 0 and len([k for k in S.puts() if k.startswith("f/")]) == 3 and same(lambda: held() == of(a)), S.puts())
gone = build(iso(later(120)), **{"data/past/index.json": None, "data/past/2026/2026-01-01.json.gz": None, "data/past/2026/2026-01-02.json.gz": None}); rc, out = save(gone, now=later(120))
check("C2. what the build leaves out, as the free app then does, is left out", rc == 0 and same(lambda: held() == of(gone)), out)

# ---------- D ----------
def refused(name, over, expect=None, tweak=None):
    fresh(); d = build(**over); man = sizes(d) if expect is None else expect(sizes(d))
    if tweak: tweak(d)
    rc, out = save(d, man); check(name, rc == 1 and not S.puts() and not S.items and "::warning::" in out, (rc, S.seen, out))
refused("D1. a file with other bytes than the build counted", {}, lambda m: {**m, "wind.json": m["wind.json"] + 1})
refused("D2. a file the build counted isn't here", {}, lambda m: {**m, "bait.json": 90})
refused("D3. a file here that the build didn't count", {}, lambda m: {k: v for k, v in m.items() if k != "wind.json"})
refused("D4. no count at all", {}, lambda m: {})
refused("D5. a file cut off in the middle", {"data/wind.json": b'{"t":[1,2'})
refused("D6. an empty file", {"data/wind.json": b""})
refused("D7. a web page in place of data", {"data/wind.json": b"<html>Not found</html>"})
refused("D8. a past day cut off in the middle", {"data/past/2026/2026-01-02.json.gz": gzip.compress(b'{"d":' + b"2" * 900 + b"}", mtime=0)[:-9]})
refused("D9. a past day that isn't the data inside", {"data/past/2026/2026-01-02.json.gz": gzip.compress(b"oops", mtime=0)})
refused("D10. a kelp square that isn't a picture", {"tiles/kelp/14/2700/6513.png": b"nope"})
refused("D10b. a kelp square cut off in the middle", {"tiles/kelp/14/2700/6513.png": PNG[:-5]})
refused("D11. no temperature chart", {"data/app.json": None})
refused("D12. no buoy file", {"data/now.json": None})
refused("D13. a link in place of a file", {}, tweak=lambda d: ((d / "data/wind.json").rename(d / "w"), (d / "data/wind.json").symlink_to(d / "w")))
fresh(); d = build(**{"data/past/2026/2026 01 03.json.gz": gzip.compress(b"{}")}); rc, out = save(d)
check("D14. a file whose name is new here is left out and named; the rest is saved", rc == 0 and "2026 01 03" in out and "::warning::" in out and same(lambda: len(held()) == 8), out)
fresh(); d = build(**{"data/Usgs.v2.json": b"{}"}); rc, out = save(d); check("D14b. a new kind of name in the data folder doesn't stop the saves", rc == 0 and same(lambda: held() == of(d)), out)
fresh(); d = build(**{"data/a b.json": b"{}", "data/caf\u00e9.json": b"{}"}); rc, out = save(d); check("D14d. nor does a name with a space or an accent: it's left out and named", rc == 0 and "a b.json" in out and same(lambda: len(held()) == 8), out)
check("D14c. every data file in the repository has a name it takes", all(PC.NAMES.fullmatch(f"data/{p.name}") for p in (ROOT / "web" / "data").iterdir() if p.is_file()))
fresh(); rc, out = save(Path(tempfile.mkdtemp())); check("D15. an empty folder", rc == 1 and not S.items, out)
fresh(); d = build(); e = {"PRIVATE_SECRET": ""}; rc, out = save(d, env=e); check("D16. no key saved: says so, touches nothing", rc == 1 and not S.seen and "PRIVATE_SECRET" in out, out)

# ---------- E ----------
def broken(name, fault, ok=None, tries=None):
    fresh(); one = build(); save(one); before = dict(S.items); two = build(iso(later(60)), **{"data/wind.json": b'{"t":[9]}', "data/app.json": b'{"temp":"B"}'})
    S.fault = fault; rc, out = save(two, now=later(60)); S.fault = None
    if ok: check(name, rc == 0 and same(lambda: held() == of(two)), (rc, out)); return
    check(name, rc == 1 and same(lambda: held() == of(one)) and "::warning::" in out, (rc, out))
    if tries: check(name + f" (asked at most {tries} times)", len(S.seen) <= tries, S.seen)
    rc, out = save(build(iso(later(120)), **{"data/wind.json": b'{"t":[10]}'}), now=later(120)); check(name + ": the save after it works", rc == 0 and same(lambda: b"[10]" in held()["data/wind.json"]), out)
n = {}
def first(times, what, when_):
    n.clear()
    def f(m, k, b):
        if not when_(m, k): return None
        n[k] = n.get(k, 0) + 1; return what if n[k] <= times else None
    return f
isf = lambda m, k: m == "PUT" and k.startswith("f/")
broken("E1. a file refused twice and then taken", first(2, 503, isf), ok=True)
broken("E2. a connection lost once", first(1, "drop", isf), ok=True)
broken("E3. a file that is never taken", lambda m, k, b: 500 if isf(m, k) else None)
broken("E4. a file stored with other bytes, though the storage said yes", lambda m, k, b: "corrupt" if isf(m, k) else None)
broken("E4b. ... and gave the right checksum when it took it", lambda m, k, b: "lie" if isf(m, k) else None)
broken("E5. the list is never taken", lambda m, k, b: 500 if (m, k) == ("PUT", "now.json") else None)
broken("E6. the key is refused", lambda m, k, b: 403, tries=2)
broken("E7. the storage doesn't answer the listing", lambda m, k, b: 500 if m == "GET" and not k else None)
broken("E8. the listing isn't readable", lambda m, k, b: (200, b"<html>") if m == "GET" and not k else None)
broken("E9. the list now in place can't be read just now", lambda m, k, b: 500 if (m, k) == ("GET", "now.json") else None)
broken("E10. old files can't be deleted: the save still counts", lambda m, k, b: 500 if m == "DELETE" else None, ok=True)
broken("E11. the record of saves can't be written: the save still counts", lambda m, k, b: 500 if k == "log.json" else None, ok=True)
fresh(); save(build()); S.items["now.json"] = (b"{oops", NOW[0]); S.items["f/" + "a" * 64] = (b"x", later(-9999)); a = build(iso(later(60))); rc, out = save(a, now=later(60))
check("E12. a list that can't be read as one is replaced, and nothing is deleted on its word", rc == 0 and same(lambda: held() == of(a)) and not [1 for m, k in S.seen if m == "DELETE"], out)
fresh(); one = build(); save(one); h = json.loads(S.items["now.json"][0])["files"]["data/app.json"][0]; S.items["f/" + h] = (b"spoiled", NOW[0]); rc, out = save(build(iso(later(60))), now=later(60))
check("E13. a stored file that has gone bad is sent again", rc == 0 and same(lambda: held()["data/app.json"] == of(one)["data/app.json"]), out)
fresh(); S.fault = lambda m, k, b: "drop"; t = [later(0)]
def slow(s): t[0] += dt.timedelta(seconds=300)
with contextlib.redirect_stdout(io.StringIO()) as o: rc = PC.main(["x", "save", str(build()), "--expect", json.dumps(sizes(build()))], {"PRIVATE_URL": URL, "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET}, now=lambda: t[0], pause=slow)
check("E14. a storage that never answers ends the save within its time", rc == 1 and len(S.seen) < 6, (rc, S.seen, o.getvalue()))

broken("E15. the last list's long half can't be read: nothing is deleted this time, and the save goes on", (lambda seen: lambda m, k, b: 500 if m == "GET" and k == seen.setdefault("k", "f/" + json.loads(S.items["now.json"][0])["rest"][0]) else None)({}), ok=True)
fresh(); one = build(); save(one); two = build(iso(later(60)), **{"data/wind.json": b'{"t":[9]}'}); lost = []
def reply_lost(m, k, b):   # the list is written, and every answer to it is lost
    if (m, k) == ("PUT", "now.json"): S.items[k] = (b, NOW[0]); lost.append(1); return "drop"
S.fault = reply_lost; rc, out = save(two, now=later(60)); check("E16. the list is in place though its answer never came: that is a save", rc == 0 and len(lost) == PC.TRIES and same(lambda: held() == of(two)), out)
def reply_late(m, k, b):   # the same, and the time runs out over it
    if (m, k) == ("PUT", "now.json"): S.items[k] = (b, NOW[0]); clock[0] += dt.timedelta(seconds=PC.LIMIT_S); return "drop"
fresh(); clock = [later(0)]; S.fault = reply_late; d = build()
with contextlib.redirect_stdout(io.StringIO()) as o: rc = PC.main(["x", "save", str(d), "--expect", json.dumps(sizes(d))], {"PRIVATE_URL": URL, "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET}, now=lambda: clock[0], pause=lambda s: None)
check("E16b. ... also when its time ran out meanwhile", rc == 0 and same(lambda: held() == of(d)), o.getvalue())
broken("E17. no such storage: a 404 isn't taken for a yes", lambda m, k, b: 404)
broken("E17b. nor on the list alone", lambda m, k, b: 404 if (m, k) == ("PUT", "now.json") else None)
broken("E18. a listing that says there is more, but not where", lambda m, k, b: (200, b"<ListBucketResult><IsTruncated>true</IsTruncated></ListBucketResult>") if m == "GET" and not k else None)
fresh(); t = [later(0)]; S.fault = lambda m, k, b: 503
def slow2(s): t[0] += dt.timedelta(seconds=PC.LIMIT_S + 1)
with contextlib.redirect_stdout(io.StringIO()) as o: rc = PC.main(["x", "save", str(build()), "--expect", json.dumps(sizes(build()))], {"PRIVATE_URL": URL, "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET}, now=lambda: t[0], pause=slow2)
check("E19. past its time it doesn't try again", rc == 1 and len(S.seen) == 1 and "minutes" in o.getvalue(), (S.seen, o.getvalue()))
class Drip(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        self.send_response(200); self.send_header("Content-Length", "400"); self.end_headers()
        try:
            for _ in range(400): self.wfile.write(b"x"); self.wfile.flush(); time.sleep(.05)
        except OSError: pass
o3 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Drip); o3.daemon_threads = True; threading.Thread(target=o3.serve_forever, daemon=True).start()
keep, PC.LIMIT_S = PC.LIMIT_S, 1; began = time.time(); out = io.StringIO()
with contextlib.redirect_stdout(out): rc = PC.main(["x", "save", str(build()), "--expect", json.dumps(sizes(build()))], {"PRIVATE_URL": f"http://127.0.0.1:{o3.server_address[1]}/ocean", "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET}, now=lambda: later(0) + dt.timedelta(seconds=time.time() - began), pause=lambda s: None)
PC.LIMIT_S = keep; check("E20. nor does it wait on an answer that comes a byte at a time", rc == 1 and time.time() - began < 6, (time.time() - began, out.getvalue()))

# ---------- F ----------
fresh(); save(build(**{"data/wind.json": b'{"t":"one"}'})); w1 = "f/" + hashlib.sha256(b'{"t":"one"}').hexdigest()
S.items["notes.txt"] = (b"not ours", later(-9999)); S.items["f/readme"] = (b"not ours", later(-9999)); half = "f/" + "a" * 64; S.items[half] = (b"left by a save that broke off", later(-9999)); young = "f/" + "b" * 64; S.items[young] = (b"x", later(50))
save(build(iso(later(60)), **{"data/wind.json": b'{"t":"two"}'}), now=later(60))
check("F1. a file just replaced stays for the save before (a phone may be reading it)", w1 in S.items)
check("F2. what a broken-off save left goes; a file of the last hours stays", half not in S.items and young in S.items, S.names())
save(build(iso(later(200)), **{"data/wind.json": b'{"t":"three"}'}), now=later(200))
check("F3. at a later save, once it's over 3 hours old, it's gone", w1 not in S.items)
save(build(iso(later(900)), **{"data/wind.json": b'{"t":"four"}'}), now=later(900)); w3 = "f/" + hashlib.sha256(b'{"t":"three"}').hexdigest()
check("F3b. however old the replaced file is, it stays for the save before", w3 in S.items)
check("F4. nothing but its own files is ever deleted", "notes.txt" in S.items and "f/readme" in S.items)
check("F5. both the present and the last copy are whole", same(lambda: len(held()) == 8))

# ---------- G ----------
fresh(); new = build(iso(later(60))); save(new, now=later(60)); rc, out = save(build(iso(later(0)), **{"data/wind.json": b'{"t":"old"}'}), now=later(90))
check("G1. an older build changes nothing, and isn't a failure", rc == 0 and not S.puts() and same(lambda: held() == of(new)) and "newer" in out, (rc, out))
rc, out = save(build(iso(later(60)), **{"data/wind.json": b'{"t":"again"}'}), now=later(95)); check("G2. the same build again is saved", rc == 0 and same(lambda: b"again" in held()["data/wind.json"]), out)
fresh(); d = build(**{"data/stamps.json": None}); rc, out = save(d); check("G3. a build without its stamp file goes by the buoy file's time", rc == 0 and json.loads(S.items["now.json"][0])["built"][:16] + "Z" == iso(later(0)), out)
fresh(); d = build(**{"data/stamps.json": b'{"v":1,"built":"2031-01-01T00:00Z"}'}); rc, out = save(d); check("G4. a build from the future isn't saved (it would shut out every one after it)", rc == 1 and not S.items, out)

fresh(); save(build(iso(later(0))), now=later(0)); top = json.loads(S.items["now.json"][0]); top["built"] = "2031-01-01T00:00:00Z"; S.items["now.json"] = (json.dumps(top).encode(), NOW[0]); a = build(iso(later(60))); rc, out = save(a, now=later(60))
check("G5. a stored list dated in the future (a wrong clock once) doesn't shut out the builds after it", rc == 0 and same(lambda: held() == of(a)), out)
fresh(); save(build(iso(later(0))), now=later(50)); a = build(iso(later(30))); rc, out = save(a, now=later(55))
check("G6. newer goes by when a build was made, not by when it was saved", rc == 0 and same(lambda: held() == of(a)), out)

# ---------- H ----------
said = []
fresh(); said.append(save(build())[1])
for f in (lambda m, k, b: 403, lambda m, k, b: "drop", lambda m, k, b: (500, SECRET.encode()), lambda m, k, b: (302, b"", {"Location": "http://127.0.0.1:9/" + SECRET})):
    fresh(); S.fault = f; said.append(save(build())[1])
bad_url = [save(build(), url=u) for u in ("https://example.com/ocean", "http://abc.r2.cloudflarestorage.com/ocean", "https://abc.r2.cloudflarestorage.com.example.com/ocean", "https://abc.r2.cloudflarestorage.com", f"https://{KEY}:{SECRET}@abc.r2.cloudflarestorage.com/ocean", "https://pub-abc.r2.dev/ocean")]
check("H1. neither half of the key is ever printed, whatever goes wrong", all(KEY not in s and SECRET not in s for s in said + [o for _, o in bad_url]), said)
check("H2. only Cloudflare's private storage address is accepted, with its storage's name", all(rc == 1 for rc, _ in bad_url) and not S.seen, bad_url)
check("H3. ... in either form Cloudflare gives", all(PC.address(u) for u in ("https://abc123.r2.cloudflarestorage.com/ocean", "https://abc123.us.r2.cloudflarestorage.com/ocean/")))
fresh(); hits = []
class Other(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): hits.append(dict(self.headers)); self.send_response(200); self.end_headers()
    do_PUT = do_GET
o2 = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Other); o2.daemon_threads = True; threading.Thread(target=o2.serve_forever, daemon=True).start()
S.fault = lambda m, k, b: (302, b"", {"Location": f"http://127.0.0.1:{o2.server_address[1]}/x"}); rc, out = save(build())
check("H4. an answer that points somewhere else isn't followed", rc == 1 and not hits, (rc, hits))
src = (ROOT / "tools" / "private_copy.py").read_text()
fresh(); agents = []; S.fault = None; send = H.go
def noted(self): agents.append(self.headers["User-Agent"]); send(self)
H.do_GET = H.do_PUT = H.do_DELETE = noted; save(build()); H.do_GET = H.do_PUT = H.do_DELETE = send
check("H4b. it says what it is, and nothing about who", set(agents) == {"saltwater-dashboard-private-copy"}, set(agents))
check("H5. nothing but Python's own parts are used where the key is", set(re.findall(r"^(?:import|from) (.+)$", src, re.M)) and not re.search(r"boto|requests|subprocess|os\.system", src), "")
check("H6. nothing here asks NOAA or anyone else", not re.search(r"noaa|nasa|github\.io", src, re.I))

# ---------- I ----------
fresh(); t0 = later(0); outs = []
for k in range(0, 8 * 24): rc, out = save(build(iso(t0 + dt.timedelta(hours=k))), now=t0 + dt.timedelta(hours=k)); assert rc == 0, out
log = json.loads(S.items["log.json"][0])
check("I1. each save adds one line: when, which build, how many files, all looked at", len(log["saves"]) == 192 and log["saves"][-1]["files"] == 8 and log["saves"][-1]["whole"] is True, log["saves"][-1:])
check("I2. the save says what the last 7 days were like", "7 days" in out and "1 h 0 min" in out and "168" in out, out)
rc, out = save(build(iso(t0 + dt.timedelta(hours=195))), now=t0 + dt.timedelta(hours=195))
check("I3. a gap of over 2 hours is named", rc == 0 and "4 h 0 min" in out and "more than 2 hours" in out, out)
fresh(); rc, out = save(build()); check("I4. before 7 days have passed it doesn't claim them", "7 days" not in out or "not yet" in out, out)
fresh(); S.items["log.json"] = (b"{oops", NOW[0]); rc, out = save(build()); check("I5. a record that can't be read starts again", rc == 0 and len(json.loads(S.items["log.json"][0])["saves"]) == 1, out)
fresh(); S.items["log.json"] = (json.dumps({"v": 1, "saves": [{"saved": iso(later(-60 * i)), "built": iso(later(-60 * i)), "run": "1", "files": 8, "whole": True} for i in range(3000, 0, -1)]}).encode(), NOW[0]); save(build())
check("I6. the record doesn't grow without end", len(json.loads(S.items["log.json"][0])["saves"]) <= 1500)

fresh(); [save(build(iso(later(60 * i))), now=later(60 * i)) for i in range(3)]; S.fault = first(1, "half", lambda m, k: (m, k) == ("GET", "log.json")); save(build(iso(later(180))), now=later(180))
check("I7. an answer cut in half doesn't start the record again", len(json.loads(S.items["log.json"][0])["saves"]) == 4, S.items["log.json"][0][-300:])
S.fault = first(1, (200, b""), lambda m, k: (m, k) == ("GET", "log.json")); save(build(iso(later(240))), now=later(240)); S.fault = None
check("I8. nor does an empty one", len(json.loads(S.items["log.json"][0])["saves"]) == 5)

# ---------- J ----------
yml = (ROOT / ".github" / "workflows" / "daily.yml").read_text(); on = "\n  private:\n" in yml
job = yml[yml.index("\n  private:\n"):yml.index("\n  deploy:\n")] if on else (ROOT / "plans" / "private-copy-job.yml").read_text()
print("     (the job is in daily.yml)" if on else "     (not connected yet: the job as it is planned, plans/private-copy-job.yml)")
dep = re.search(r"needs\.build\.outputs\.pages == 'true' && (\(.*\)) \}\}", yml[yml.index("\n  deploy:\n"):]).group(1)
steps = re.split(r"\n      - ", job); keyed = [s for s in steps if "secrets." in s]
check("J1. only while the switch is 1, and only when the build and the gate passed, as the deploy asks", "vars.SFC_PRIVATE_COPY == '1' && !cancelled() && needs.build.result == 'success' && " + dep in job, dep)
check("J2. it can't fail or hold up the run", re.search(r"^    continue-on-error: true", job, re.M) and re.search(r"^    timeout-minutes: \d+", job, re.M) and "private" not in yml[yml.index("\n  deploy:\n"):].split("\n")[2], job)
check("J3. the key reaches one step, which runs our tool alone, on a machine where nothing was installed", len(keyed) == 1 and "run: python3 tools/private_copy.py save" in keyed[0] and not re.search(r"\b(pip|npm|npx|apt|apt-get)\b|setup-", job), keyed)
check("J4. its secrets belong to main only, and it may write nothing on GitHub", "name: private-copy" in job and re.search(r"permissions:\n      contents: read\n    [a-z]", job) and "persist-credentials: false" in job, job)
limits = [int(x) for x in re.findall(r"timeout-minutes: (\d+)", job)]
check("J4b. the save is stopped as a failed step, which counts, before the job is cut off, which doesn't; and the tool stops itself before that", PC.LIMIT_S / 60 < int(re.search(r"timeout-minutes: (\d+)", keyed[0]).group(1)) < limits[0], (limits, PC.LIMIT_S))
check("J4c. nor can another step use up the job's time: each has a limit of its own", all("timeout-minutes" in s for s in steps[1:] if "uses:" in s or "tar -xf" in s) and sum(limits[1:]) <= limits[0], limits)
check("J5. it isn't started by anyone else's copy of the repository", not re.search(r"^  pull_request", yml, re.M))
check("J6. the build's own count goes with it", "DATA: ${{ needs.build.outputs.data }}" in job and '--expect "$DATA"' in job)
sys.path.insert(0, str(ROOT / "pipeline")); import watch  # noqa: E402
check("J7. watch.py looks for this job and this step by name", f"name: {watch.SAVE_JOB}\n" in job and re.search(rf"name: {watch.SAVED}\n        if: steps\.save\.outcome == 'success'", job))

print("ALL PASS" if not fails else f"FAILS: {fails}")
sys.exit(1 if fails else 0)
