"""NOAA-21's water color from NOAA's public archive on Amazon (Dec 23, 2026; the spec's "Fresher water color from NOAA's Amazon copy").
fetch.py calls update() for its v_N21 feed when SFC_N21_AWS=1 (daily.yml's default). CoastWatch's ERDDAP copy of the same product stopped at Dec 10, 2026.

The data: NOAA/NESDIS VIIRS chlorophyll (chlor_a, OCI algorithm, near real time), West Coast sector WC05, bucket noaa-nesdis-n21-pds, no
login, U.S. public domain. About 12 files a day of 85 seconds each, 834 m pixels on one fixed grid, posted 9 to 15 hours after the pass.
One listing request a build; then each file is read once, only the parts over our chart (HTTP ranges), and kept in in/n21/ as a small
array on the lattice fetch.py asks ERDDAP for (0.0225 degree). A file NOAA re-posts has a new name (its c-time) and replaces the old one.
Written as the same CSV ERDDAP gives, one map a day: where two passes saw a spot, the pass that saw more of the chart that day wins.
Needs h5py besides numpy (l3s_nasa.ensure_h5py installs it on a build that has a new file to read).
"""
import contextlib, concurrent.futures as cf, datetime as dt, io, json, multiprocessing, os, re, sys, time, urllib.parse, urllib.request
import numpy as np
from big_cfg import LON0, LAT0, LON1, LAT1
import polite; polite.install()

SWITCH = "SFC_N21_AWS"   # "1" turns it on (daily.yml sets it unless the repository variable says "0")
HOST = "https://noaa-nesdis-n21-pds.s3.amazonaws.com/"
PREFIX = "VR2UCW_WC05_chlora_nc/"
NAME = re.compile(r"OC-WC05-VU750-CHLORA-GRN_v\w+_n21_s(\d{14})\d_e\d{15}_c(\d{14})\d\.nc$")
DAYS = 16                 # as fetch.py asks ERDDAP
BUDGET_S, MIN_S = 150, 30
TOPUP_S = 60   # the same once a day's passes are in hand: a few new files, and the feeds after this one need the time
WORKERS = 4               # files read at once (h5py reads one at a time in a process)
MAX_BYTES = 12_000_000    # of one file: the four big chunks of a map, compressed, are 1 to 4 MB
LIST_S = 30               # the listing's hard end
TRIES = 3                 # a file whose content is wrong or damaged is asked for in this many builds, then left alone
GIVE_UP = 5               # failures in a row with nothing read: the archive is having a bad hour, the rest wait for the next build
OLD_H = 96                # a newest pass older than this: ERDDAP is asked too
STEP = 0.0225
LATS = [round(round(LAT1 + 0.00625, 5) - STEP * k, 5) for k in range(int((LAT1 - LAT0 + 0.01) / STEP) + 1)]
LONS = [round(round(LON0 - 0.00625, 5) + STEP * k, 5) for k in range(int((LON1 - LON0 + 0.01) / STEP) + 1)]
C_MIN, C_MAX = 0.005, 60.0   # mg/m3, as big_chl.to_grid keeps
MED_MIN, MED_MAX = 0.02, 10.0   # a file's median over the chart: past these the units or the file are wrong
HEADER = "time,altitude,latitude,longitude,chlor_a\nUTC,m,degrees_north,degrees_east,mg m^-3\n"

class N21Error(Exception): pass
on = lambda env=None: (os.environ if env is None else env).get(SWITCH, "0") == "1"
when = lambda s: dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc)

def http_get(url, span=None, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": polite.UA, **({"Range": f"bytes={span[0]}-{span[1]}"} if span else {})})
    host = urllib.parse.urlsplit(url).hostname
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: status, body = r.status, r.read(MAX_BYTES + 1)
    except Exception as e: polite.note(host, False, type(e).__name__); raise
    polite.note(host, True)   # counted like NOAA's own servers
    if span and status != 206: raise N21Error("the archive ignored a range request")
    return body

class Remote(io.RawIOBase):
    """A file on the archive, read in blocks by HTTP range as h5py asks for them."""
    BLOCK = 1 << 18
    def __init__(self, url, size): self.url, self.size, self.pos, self.blocks, self.got, self.net = url, size, 0, {}, 0, False
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self, off, whence=0): self.pos = off if whence == 0 else self.pos + off if whence == 1 else self.size + off; return self.pos
    def readinto(self, b):
        end = min(self.pos + len(b), self.size)
        if end <= self.pos: return 0
        first, last = self.pos // self.BLOCK, (end - 1) // self.BLOCK
        need = [k for k in range(first, last + 1) if k not in self.blocks]
        if need:
            a, z = need[0] * self.BLOCK, min((need[-1] + 1) * self.BLOCK, self.size)
            if self.got + z - a > MAX_BYTES: raise N21Error("file asks for too much")
            self.net = True; d = http_get(self.url, (a, z - 1)); self.got += len(d)
            if len(d) != z - a: raise N21Error("a part of the file didn't arrive whole")
            self.net = False
            for k in range(need[0], need[-1] + 1): self.blocks[k] = d[k * self.BLOCK - a:(k + 1) * self.BLOCK - a]
        d = b"".join(self.blocks[k] for k in range(first, last + 1))[self.pos - first * self.BLOCK:end - first * self.BLOCK]
        b[:len(d)] = d; self.pos += len(d); return len(d)

def nearest(axis, wanted):
    order = np.argsort(axis); a = axis[order]; k = np.clip(np.searchsorted(a, wanted), 1, len(a) - 1)
    k = np.where(np.abs(a[k - 1] - wanted) <= np.abs(a[k] - wanted), k - 1, k)
    if np.abs(a[k] - wanted).max() > 0.006: raise N21Error("the file's grid doesn't cover the chart")
    return order[k]

def read_file(f):
    """An open file -> the lattice (NaN: not seen), or None when the pass missed the chart. Anything not as the contract says is an error."""
    import h5py
    with h5py.File(f, "r") as h:
        text = lambda v: v.decode() if isinstance(v, bytes) else str(np.ravel(v)[0].decode() if isinstance(np.ravel(v)[0], bytes) else np.ravel(v)[0]) if isinstance(v, np.ndarray) else str(v)
        if text(h.attrs.get("platform", "")) != "NOAA-21": raise N21Error("not a NOAA-21 file")
        v = h["chlor_a"]
        if text(v.attrs.get("units", "")) != "mg m^-3": raise N21Error("unexpected units")
        la, lo = h["latitude"][:, 0].astype(float), h["longitude"][0, :].astype(float)
        if v.shape != (1, 1, len(la), len(lo)): raise N21Error(f"unexpected shape {v.shape}")
        i, j = nearest(la, np.array(LATS)), nearest(lo, np.array(LONS))
        box = (0, 0, slice(i.min(), i.max() + 1), slice(j.min(), j.max() + 1)); pick = np.ix_(i - i.min(), j - j.min())
        if not (h["footmask_chlora"][box] > 0).any(): return None
        c = np.asarray(v[box], float)[pick]
    c = np.where((c >= C_MIN) & (c <= C_MAX), c, np.nan); seen = c[np.isfinite(c)]
    if seen.size >= 200 and not MED_MIN <= np.median(seen) <= MED_MAX: raise N21Error(f"values out of range (median {np.median(seen):.3g})")
    return c.astype("f4")

def read_one(job):
    """-> (key, did it see the chart, the error or None, was it the connection rather than the file). The lattice goes to `keep`, never back
    through the pool's pipe: a worker stopped at the hard end halfway through sending one would leave the build waiting for the rest at exit."""
    key, size, host, keep = job; f = Remote(host + key, size)
    open(keep + ".open", "w").close()   # still there after a crash: this file, or one read beside it, brought its worker down
    try:
        c = read_file(io.BufferedReader(f, 1 << 16))
        if c is not None: np.save(keep + ".part.npy", c)
        return key, c is not None, None, False
    except Exception as e: return key, None, (str(e) if isinstance(e, N21Error) else f"{type(e).__name__}: {e}")[:160], f.net   # noqa: BLE001  (h5py raises OSError, KeyError, ValueError on a damaged file)
    finally:
        with contextlib.suppress(FileNotFoundError): os.remove(keep + ".open")

def listing(now, host):
    """{pass start: (key, size)} of the last DAYS days, the newest posting of each."""
    q = {"list-type": "2", "prefix": PREFIX, "start-after": f"{PREFIX}{now - dt.timedelta(days=DAYS):%Y/%m/%d}"}; best = {}
    for _ in range(3):   # about 200 files: one page of 1,000
        body = http_get(host + "?" + urllib.parse.urlencode(q)).decode("utf-8", "replace")
        if "<ListBucketResult" not in body: raise N21Error("the archive's listing is unreadable")
        for key, size in re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>", body, re.S):
            m = NAME.search(key)
            if m and int(size) > 0 and (m[1] not in best or m[2] > best[m[1]][2]): best[m[1]] = (key, int(size), m[2])
        more = re.search(r"<NextContinuationToken>([^<]+)<", body)
        if not more: break
        q = {"list-type": "2", "prefix": PREFIX, "continuation-token": more[1].replace("&amp;", "&")}
    return {s: (k, z) for s, (k, z, _) in best.items()}

def load_index(folder):
    try:
        ix = json.load(open(os.path.join(folder, "index.json")))
        return ix if isinstance(ix, dict) and ix.get("lattice") == [LATS[0], LONS[0], len(LATS), len(LONS)] and isinstance(ix.get("files"), dict) else {}
    except (OSError, ValueError): return {}

def kept(folder, s):
    """A kept pass, or None when its file is missing or damaged."""
    try: c = np.load(os.path.join(folder, s + ".npy"))
    except (OSError, ValueError, EOFError): return None
    return c if c.shape == (len(LATS), len(LONS)) else None

def day_maps(folder, files):
    """[(time, lattice)] a day, oldest first, from the kept passes: files = {pass start: {"key", "sees"}}"""
    days = {}
    for s, e in sorted(files.items()):
        if not e["sees"]: continue
        c = kept(folder, s)
        if c is not None: days.setdefault(s[:8], []).append((s, c))
    out = []
    for _, parts in sorted(days.items()):
        passes = []   # files of one pass are 85 seconds apart
        for s, c in parts:
            if passes and (when(s) - when(passes[-1][2])).total_seconds() < 600: p = passes[-1]; p[1] = np.where(np.isfinite(p[1]), p[1], c); p[2] = s
            else: passes.append([s, c, s])
        passes.sort(key=lambda p: -int(np.isfinite(p[1]).sum())); m = passes[0][1]
        for p in passes[1:]: m = np.where(np.isfinite(m), m, p[1])
        out.append((when(passes[0][0]), m))
    return out

def write_csv(dest, maps):
    with open(dest, "w") as f:
        f.write(HEADER)
        for t, m in maps:
            ts = f"{t:%Y-%m-%dT%H:%M:%SZ}"
            for la, row in zip(LATS, m): f.writelines(f"{ts},0.0,{la},{lo},{'NaN' if v != v else format(v, '.5g')}\n" for lo, v in zip(LONS, row.tolist()))

def finished(jobs, stop):
    """The pool's jobs as they finish, until `stop` (time.monotonic); then TimesUp. No alarm (l3s_nasa.wall) around a pool: one that rings while it
    starts a reader leaves Python waiting for that reader for good. And it looks 20 times a second: under the gate's shifted clock a lock's own time limit never comes."""
    import l3s_nasa
    left = list(jobs)
    while left:
        done = [j for j in left if j.done()]; yield from done; out = set(done); left = [j for j in left if j not in out]
        if left and time.monotonic() >= stop: raise l3s_nasa.TimesUp("time ran out")
        if left and not done: time.sleep(0.05)

def update(dest, folder="in/n21", now=None, budget=BUDGET_S, host=None):
    """Brings the kept passes up to date and writes `dest`. -> {"new": files read, "left": files still to read, "bad": [...]}. Raises when the
    archive can't be listed or nothing usable is in hand: `dest` is then not written."""
    host = host or HOST; end = time.monotonic() + budget; now = now or dt.datetime.now(dt.timezone.utc)
    if budget < MIN_S: raise N21Error("no time left in this build")
    os.makedirs(folder, exist_ok=True)
    import types, l3s_nasa
    try:
        with l3s_nasa.wall(min(LIST_S, budget)): listed = listing(now, host)   # a hard end: a server that sends a byte a second never trips a socket timeout
    except N21Error: raise
    except Exception as e: raise N21Error(f"the archive didn't answer ({type(e).__name__})") from None   # noqa: BLE001
    if not listed: raise N21Error("the archive lists no files")
    ix = load_index(folder); names = {k for k, _ in listed.values()}
    old = {s: e for s, e in ix.get("files", {}).items() if s in listed and (not e["sees"] or kept(folder, s) is not None)}
    tries = {k: n for k, n in (ix.get("tries") or {}).items() if k in names}
    files = {s: e for s, e in old.items() if e.get("key") == listed[s][0]}
    if any(e["sees"] for s, e in old.items() if (now - when(s)).days < 3): end = min(end, time.monotonic() + TOPUP_S)
    todo = sorted((s for s in listed if s not in files and tries.get(listed[s][0], 0) < TRIES), reverse=True); new, bad, row = 0, [], 0   # newest first
    if todo:
        l3s_nasa.ensure_h5py(types.SimpleNamespace(left=lambda cap=60: max(5, min(cap, end - time.monotonic()))))
        try: import h5py  # noqa: F401
        except Exception as e: raise N21Error(f"h5py doesn't load ({type(e).__name__})") from None   # noqa: BLE001  (never blamed on the files)
        for fn in os.listdir(folder):   # left by a build that was killed
            if fn.endswith(".open"): os.remove(os.path.join(folder, fn))
        def read(names, workers):
            """Reads them into `files`. -> the ones being read when h5py itself crashed (none, normally)."""
            nonlocal new, row
            start = {listed[s][0]: s for s in names}; ex = cf.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork"))
            try:
                jobs = [ex.submit(read_one, (*listed[s], host, os.path.join(folder, s))) for s in names]
                for j in finished(jobs, stop):
                    key, sees, err, net = j.result(); s = start[key]
                    if err:
                        bad.append(f"{s}: {err}"); row += 1; failed.add(s)
                        if not net: tries[key] = tries.get(key, 0) + 1
                        if row >= GIVE_UP and not new: break
                        continue
                    if sees: os.replace(os.path.join(folder, s + ".part.npy"), os.path.join(folder, s + ".npy"))
                    files[s] = {"key": key, "sees": sees}; new += 1
            except cf.process.BrokenProcessPool:
                down = [s for s in names if os.path.exists(os.path.join(folder, s + ".open"))]
                for s in down: os.remove(os.path.join(folder, s + ".open"))
                return down or names[:1]
            finally:
                procs = list((ex._processes or {}).values()); ex.shutdown(wait=False, cancel_futures=True)
                for p in procs: p.terminate()
                for p in procs: p.join(1)
            return []
        failed, crashed = set(), []; stop = max(end, time.monotonic() + 1)
        try:
            while True:
                down = read([s for s in todo if s not in files and s not in failed], WORKERS)
                for s in down:   # one of these crashed the reader: each again alone, so only that one is blamed
                    if read([s], 1): crashed.append(s); failed.add(s); bad.append(f"{s}: the reader crashed")
                if not down or len(crashed) >= GIVE_UP or row >= GIVE_UP and not new or not set(todo) - set(files) - failed: break
        except l3s_nasa.TimesUp: pass   # the rest are read next build
        if new:   # (when every file crashes it, the reader is at fault)
            for s in crashed: tries[listed[s][0]] = tries.get(listed[s][0], 0) + 1
    # a re-posted file that couldn't be read yet: the copy we had stays until it can
    for s, e in old.items():
        files.setdefault(s, e)
    with open(os.path.join(folder, "index.part"), "w") as f: json.dump({"lattice": [LATS[0], LONS[0], len(LATS), len(LONS)], "files": files, "tries": tries}, f)
    os.replace(os.path.join(folder, "index.part"), os.path.join(folder, "index.json"))
    for fn in os.listdir(folder):
        if fn.endswith(".open") or fn.endswith(".npy") and fn[:-4] not in files:
            with contextlib.suppress(FileNotFoundError): os.remove(os.path.join(folder, fn))
    maps = day_maps(folder, files)
    if not maps: raise N21Error("no pass over the chart could be read" + (f" ({bad[0]})" if bad else ""))
    write_csv(dest, maps)
    return {"new": new, "left": sum(1 for s in listed if files.get(s, {}).get("key") != listed[s][0]), "bad": bad[:3], "days": len(maps)}

if __name__ == "__main__":   # by hand: python3 n21_aws.py OUT.csv FOLDER
    print(update(sys.argv[1], sys.argv[2], budget=int(sys.argv[3]) if len(sys.argv) > 3 else 600))
