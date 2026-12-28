"""A made-up private storage on this machine (Cloudflare R2's side of tools/private_copy.py: it checks every signature) and a made-up build to save in it.
Used by tools/test_private_copy.py and tools/test_closing.py. No network, no real key."""
import contextlib, datetime as dt, gzip, hashlib, http.server, io, json, re, tempfile, threading, urllib.parse
from pathlib import Path
import private_copy as PC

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
        if m == "PUT" and (im := self.headers.get("If-Match")) and (key not in S.items or im.strip('"') != hashlib.md5(S.items[key][0]).hexdigest()) or m == "PUT" and self.headers.get("If-None-Match") == "*" and key in S.items: return self.say(412, b"<Error><Code>PreconditionFailed</Code></Error>")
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
def save(d, expect=None, url=None, env=None, now=None, more=()):
    if now: NOW[0] = now
    S.seen.clear(); out = io.StringIO()
    e = {"PRIVATE_URL": url or URL, "PRIVATE_KEY_ID": KEY, "PRIVATE_SECRET": SECRET, "GITHUB_RUN_ID": "77", "GITHUB_SHA": "c" * 40, **(env or {})}
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        rc = PC.main(["private_copy.py", "save", str(d), "--expect", json.dumps(sizes(d) if expect is None else expect), *more], e, now=lambda: NOW[0], pause=lambda s: None)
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
