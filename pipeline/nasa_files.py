"""Only the needed pieces of one of NASA's whole-world files, read straight from its file archive (Dec 28, 2026; the spec's "Stop asking
NOAA's West Coast server: the requirement"). For when NASA would rather we didn't use its cutting service (OPeNDAP), whose robots.txt
bars programs from the path its own catalog sends them to; NASA was asked on Dec 27.

Off unless SFC_NASA_WAY=files. Then l3s_nasa.py, mur_nasa.py and baja_nasa.py get each day's box here instead of from the service:
the file (660 MB for the blend, 408 for the sharp map) is opened over byte ranges, so what travels is its index and the few compressed
blocks our box lies in. The cut is saved with the names and attributes of the service's answer, so each map's own checks read it unchanged.

The login's token goes to NASA's hosts only (pace.py). The archive answers with a signed address elsewhere; that address is used for the rest
of the file and is never printed: every error below is in our own words.

    python3 nasa_files.py --probe DIR    read-only: the blend's newest day both ways -> DIR/summary.json (same cells? requests, MB, seconds)
"""
import contextlib, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
import polite
from pace import PaceError

BLOCK = 1 << 18      # small reads (the file's index) come in pieces of this size and are kept; larger ones (a map block) exactly
MOST_ASKS = 80       # per file; about 10 to 20 are expected
capped = False       # a file needed more than that: its layout isn't what we count on, so nothing more is tried in this build (l3s_nasa.get_box)
MOST_AGAIN = 2       # new signed addresses for one file
WAYS = ("", "service", "files")
way = lambda: os.environ.get("SFC_NASA_WAY", "").strip()
on = lambda: way() == "files"
def warning(): return "" if way() in WAYS else f"::warning::SFC_NASA_WAY={way()!r} was ignored: only \"files\" and \"service\" mean something, so NASA's cutting service is used"

class Changed(PaceError): pass   # the file came broken: worth another try next build

class Web(io.RawIOBase):
    """A file at NASA's archive, readable like one on disk. `error`: what went wrong (h5py turns an error in here into its own words)."""
    def __init__(s, link, token, http, clock, most):
        s.link, s.token, s.http, s.clock, s.most = link, token, http, clock, most
        s.at, s.pos, s.got, s.asks, s.blocks, s.error, s.size, s.tag, s.again = link, 0, 0, 0, {}, None, None, None, 0
        s.block(0)
    def readable(s): return True
    def seekable(s): return True
    def tell(s): return s.pos
    def seek(s, n, how=0): s.pos = {0: 0, 1: s.pos, 2: s.size}[how] + n; return s.pos
    def ask(s, a, b):
        """Bytes a to b, the last one included."""
        global capped
        if s.asks >= MOST_ASKS: capped = True; raise PaceError(f"over {MOST_ASKS} requests for one file")
        if s.got + b - a + 1 > s.most + BLOCK: raise PaceError(f"file over {s.most // 1_000_000} MB")
        head = {"Range": f"bytes={a}-{b}", "User-Agent": polite.UA}
        if s.at == s.link: head["Authorization"] = "Bearer " + s.token
        s.asks += 1
        with contextlib.closing(s.http(urllib.request.Request(s.at, headers=head), s.clock.left(60))) as r:
            m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", str(r.headers.get("Content-Range", "")))
            if getattr(r, "status", None) != 206 or not m or int(m[1]) != a: raise PaceError("NASA's archive sent the whole file or a login page, not the piece asked for")
            want, size, tag = int(m[2]) - a + 1, int(m[3]), r.headers.get("ETag")
            if s.size is not None and (size, tag) != (s.size, s.tag): raise Changed("the file changed while it was being read")
            if int(m[2]) != min(b, size - 1): raise Changed("a piece came up short")
            body = b""
            while len(body) < want:   # (a slow server: the clock is looked at between parts)
                part = r.read(min(1 << 20, want - len(body)))
                if not part: raise Changed("a piece came up short")
                body += part; s.clock.left()
            s.size, s.tag, s.got = size, tag, s.got + want
            new = r.geturl() if hasattr(r, "geturl") else ""
            if s.at == s.link and str(new).startswith("https://"): s.at = new
        return body
    def fetch(s, a, b):
        try:
            try: return s.ask(a, b)
            except urllib.error.HTTPError:
                if s.at == s.link or s.again >= MOST_AGAIN: raise
                s.again += 1; s.at = s.link; return s.ask(a, b)   # the signed address lasts a while only: the archive gives a new one
        except urllib.error.HTTPError as e:
            raise PaceError(f"NASA answered HTTP {e.code}" + (" (login refused)" if e.code in (401, 403) else "")) from None
    def block(s, k):
        if k not in s.blocks: s.blocks[k] = s.fetch(k * BLOCK, (k + 1) * BLOCK - 1 if s.size is None else min((k + 1) * BLOCK, s.size) - 1)
        return s.blocks[k]
    def readinto(s, buf):
        try:
            if s.error: raise s.error
            out = memoryview(buf).cast("B"); a, b = s.pos, min(s.pos + len(out), s.size)
            if b <= a: return 0
            if b - a >= BLOCK: out[:b - a] = s.fetch(a, b - 1)
            else:
                for k in range(a // BLOCK, (b - 1) // BLOCK + 1):
                    x, y = max(a, k * BLOCK), min(b, (k + 1) * BLOCK); out[x - a:y - a] = s.block(k)[x - k * BLOCK:y - k * BLOCK]
            s.pos = b; return b - a
        except BaseException as e:
            s.error = s.error or e; raise

def cut(link, dest, parts, token, http, clock, most):
    """The box out of the file at `link`, saved at `dest`. parts: [(name, None for all of it, or a (first, last, step) for each dimension,
    a slice where the dimension is taken as it is)]. -> {requests, bytes}."""
    import h5py
    web = None
    try:
        web = Web(link, token, http, clock, most)
        with h5py.File(web, "r") as f, h5py.File(dest, "w") as o:
            for name, box in parts:
                v = f[name]; box = box or (slice(None),) * v.ndim
                raw = v[tuple(b if isinstance(b, slice) else slice(b[0], b[1] + 1) for b in box)]   # in one piece, thinned here: the blocks travel whole either way
                d = o.create_dataset(name, data=raw[tuple(slice(None) if isinstance(b, slice) else slice(None, None, b[2]) for b in box)])
                for k in ("units", "scale_factor", "add_offset", "_FillValue"):
                    if k in v.attrs: d.attrs[k] = v.attrs[k]
    except PaceError: raise
    except BaseException as e:
        if web is not None and web.error is not None: raise web.error from None
        if isinstance(e, (KeyError, OSError, ValueError, RuntimeError)) and web is not None: raise Changed(f"unreadable file ({type(e).__name__})") from None
        raise
    return {"requests": web.asks, "bytes": web.got}

def probe(outdir):
    import datetime as dt, numpy as np, l3s_nasa as L, mur_nasa as M, pace
    os.makedirs(outdir, exist_ok=True); s = {"checked": pace.iso(dt.datetime.now(dt.timezone.utc)), "pass": False}; user, pw = (os.environ.get(k, "") for k in ("EARTHDATA_USERNAME", "EARTHDATA_PASSWORD"))
    try:
        with L.wall(240):
            http, clock = pace.default_http(), pace.Clock(240); L.ensure_h5py(clock)
            d = L.catalog(dt.datetime.now(dt.timezone.utc), http, clock, M)[-1]; token = pace.get_token(user, pw, http, clock); p = os.path.join(outdir, "cut.nc4"); s["day"] = d["day"]
            t = time.monotonic(); n = cut(d["file"], p, M.parts(), token, http, clock, M.MAX_BYTES); s["files"] = {**n, "seconds": round(time.monotonic() - t, 1)}; a = M.read_day(p, d["day"])
            t = time.monotonic(); pace.download(M.box_url(d["url"]), p, token, http, clock, M.MAX_BYTES); s["service"] = {"requests": 1, "bytes": os.path.getsize(p), "seconds": round(time.monotonic() - t, 1)}; b = M.read_day(p, d["day"])
            s["cells"], s["differ"] = len(a), sum(x != y for x, y in zip(a, b)); s["pass"] = len(a) == len(b) and not s["differ"]
    except Exception as e: s["error"] = L.why(e, user, pw)  # noqa: BLE001
    json.dump(s, open(os.path.join(outdir, "summary.json"), "w"), indent=1); print(json.dumps(s, indent=1)); return s

if __name__ == "__main__" and sys.argv[1:2] == ["--probe"]:
    polite.install(); sys.exit(0 if probe(sys.argv[2]).get("pass") else 1)
