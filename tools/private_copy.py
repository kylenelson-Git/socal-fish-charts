#!/usr/bin/env python3
"""Saves a finished build's data files in our private storage, for the paid app (requirement "Ocean data only for people who paid",
part 2; plans/private-copy.md). The storage is a Cloudflare R2 bucket without any public address.

  python3 tools/private_copy.py save SITE --expect MANIFEST_JSON [--carry past,kelp,accuracy]
      SITE: the site's folder as the build handed it over. MANIFEST_JSON: the build's own count, {file: bytes} (tools/live_check.py manifest).
      Reads PRIVATE_URL (https://<account>.r2.cloudflarestorage.com/<bucket>), PRIVATE_KEY_ID and PRIVATE_SECRET, and GITHUB_RUN_ID, GITHUB_SHA.
      --carry: these come to a build from a storage or a branch that it may fail to read for an hour. One that the build doesn't have goes on from the last
      list, with a ::warning:: line, and the new list says since when ("carried"). When the last list can't be read just then, nothing is saved.
      Exit 0: saved, or the storage already holds a newer build. Exit 1 with a ::warning:: line: not saved, and the last copy is as it was.

  python3 tools/private_copy.py pull FOLDER [--only stamps,now]
      The other way: the hourly files of the build saved last, into FOLDER/data/, for the next build to fall back on. Whole (every fingerprint looked
      at, FOLDER/whole.json written) or no FOLDER at all, and exit 1. A read-only key is enough.
  python3 tools/private_copy.py keep past|accuracy|kelp FOLDER
  python3 tools/private_copy.py kept past|accuracy|kelp FOLDER
  python3 tools/private_copy.py later past|accuracy|kelp OUT KEPT OPEN
      What other jobs make and add to: saved as one packed file, and read back into a new FOLDER. keep refuses to lose anything: a file fewer (kelp
      may), a file that isn't whole, a line of a log changed, or what another job saved in the meantime. kept: exit 3 when nothing was ever kept.
      later: while the files are public there are two copies, KEPT (what kept read) and OPEN (the branch or cache). It copies the one built last into OUT,
      or the only one; exit 3 when there is neither, exit 1 when each has something the other lacks (but for runs of the accuracy log: they are joined). No key needed. Nothing calls these yet (plans/closing-public-files.md).

Whole or not at all: each file is stored under its own fingerprint (f/<sha256>), so nothing in use is ever overwritten. When every one of
them is there, and the storage's own checksums say so, one small file (now.json) that names them all is replaced, in one step. Until then
the paid app reads the last build. Files that neither this list nor the one before names go away once they are 3 hours old.

  now.json   {"v", "built", "saved", "run", "commit", "files": {path: [sha256, bytes]}, "rest": [sha256, bytes]}: the hourly files by name, and
             the fingerprint of a second list in the same form (past days and kelp squares: long, and rarely asked for)
  k/past.json   {"v", "saved", "pack": [sha256, bytes], "before": [...], "files": {path: [sha256, bytes]}}: what is kept under that name, k/past/<sha256>
  log.json   one line a save, to show that no copy was ever more than 2 hours behind

Python's own parts only: nothing installed runs where the key is. Only the storage is asked, never a data source or our own site.
Tested by tools/test_private_copy.py
"""
import concurrent.futures, datetime as dt, gzip, hashlib, hmac, io, json, os, re, shutil, sys, tarfile, time, urllib.error, urllib.parse, urllib.request, zipfile
import xml.etree.ElementTree as ET

NAMES = re.compile(r"data/[A-Za-z0-9._-]+\.json|data/past/index\.json|data/past/(\d{4})/\1-\d\d-\d\d\.json\.gz|data/temp-loop/(?:carry\.zip|(?:main|baja|color|color-baja)/(?:index|\d{4}-\d\d-\d\d\.[0-9a-f]{16})\.json)|data/fine/(?:main|baja-\d+-\d+)\.json|tiles/kelp/14/\d{1,5}/\d{1,5}\.png")
CORE = ("data/app.json", "data/now.json")   # a build without its chart or its buoys isn't one
OURS = re.compile(r"f/[0-9a-f]{64}")
ADDRESS = re.compile(r"https://[a-z0-9]+(\.[a-z]+)?\.r2\.cloudflarestorage\.com/[a-z0-9][a-z0-9-]+/?|http://127\.0\.0\.1:\d+/[a-z]+")   # (the second: the tests' made-up storage)
TRIES, WAITS, TIMEOUT_S, LIMIT_S, LAST_S, AT_ONCE = 3, (3, 10), 45, 360, 60, 8   # (LIMIT_S: under the step's own limit in daily.yml, so a save that hangs ends here, with a reason)
PNG_END = b"\0\0\0\0IEND\xaeB`\x82"
# (what the build only passes on: the file without which there is none of it, everything that belongs to it, its name in the log)
CARRY = {"past": ("data/past/index.json", r"data/past/.*", "past days"), "kelp": ("data/kelp.json", r"data/kelp\.json|tiles/kelp/.*", "kelp"), "accuracy": ("data/accuracy.json", r"data/accuracy\.json", "accuracy scores")}
YOUNG_H, FUTURE_MIN, KEEP_LOG = 3, 20, 1500
KEPT, KEPT_DAYS = {"past": "past/index.json", "accuracy": "accuracy/summary.json", "kelp": "data/kelp.json"}, 3   # (each older version stays 3 days; the last two always)


class NotSaved(Exception): """Why, in words that may go in a public log: never an address, a header or an answer's text."""


# ---------- the storage ----------
def sign(method, url, body, key_id, secret, stamp, region="auto", extra=None):
    """The headers of one signed request (AWS Signature Version 4, which R2 takes). The secret itself is never sent."""
    u = urllib.parse.urlsplit(url); digest = hashlib.sha256(body).hexdigest()
    h = {"host": u.netloc, "x-amz-content-sha256": digest, "x-amz-date": stamp, **{k.lower(): v for k, v in (extra or {}).items()}}
    names = ";".join(sorted(h)); query = "&".join(sorted(p if "=" in p else p + "=" for p in u.query.split("&") if p))
    asked = "\n".join([method, u.path or "/", query, *(f"{k}:{h[k].strip()}" for k in sorted(h)), "", names, digest])
    scope = f"{stamp[:8]}/{region}/s3/aws4_request"; k = ("AWS4" + secret).encode()
    for part in scope.split("/"): k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(k, "\n".join(["AWS4-HMAC-SHA256", stamp, scope, hashlib.sha256(asked.encode()).hexdigest()]).encode(), hashlib.sha256).hexdigest()
    return {**{n: v for n, v in h.items() if n != "host"}, "Authorization": f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={names}, Signature={sig}"}


def address(url): return url.rstrip("/") if ADDRESS.fullmatch(url) else None


class Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k): return None   # an answer that points elsewhere is a failure: a signed request goes to the storage only


class Storage:
    def __init__(self, url, key_id, secret, now, pause):
        self.url, self.key_id, self.secret, self.now, self.pause = url, key_id, secret, now, pause
        self.end, self.open = now() + dt.timedelta(seconds=LIMIT_S), urllib.request.build_opener(Stay).open

    def ask(self, method, key="", body=b"", query="", only=None, good=lambda st, body, etag: st in (200, 204)):
        """(status, body, etag) of an answer that is good; a 404 on a read is an answer too. No answer, a 5xx or a "yes" that isn't good is asked again."""
        why = "no answer"
        for n in range(TRIES):
            if n: self.pause(WAITS[n - 1])
            if self.now() > self.end: raise NotSaved(f"it took longer than {LIMIT_S // 60} minutes (last: {why})")
            url = f"{self.url}/{key}" + (f"?{query}" if query else "")
            late = NotSaved(f"it took longer than {LIMIT_S // 60} minutes (last: an answer too slow to wait for)")
            h = {"User-Agent": "saltwater-dashboard-private-copy", **sign(method, url, body, self.key_id, self.secret, self.now().strftime("%Y%m%dT%H%M%SZ"), extra={"content-type": "application/octet-stream", **(only or {})} if method == "PUT" else None)}
            try:
                with self.open(urllib.request.Request(url, method=method, data=body if method == "PUT" else None, headers=h), timeout=TIMEOUT_S) as r:
                    st, got, etag, parts, long = r.status, b"", (r.headers.get("ETag") or "").strip('"'), [], r.headers.get("Content-Length")
                    while part := r.read1(1 << 20):   # as it comes: the time limit counts inside an answer too
                        parts.append(part)
                        if self.now() > self.end: raise late
                    got = b"".join(parts)
                    if long and len(got) != int(long) or method == "GET" and not got: why = "an answer cut off in the middle"; continue
            except NotSaved: raise
            except urllib.error.HTTPError as e:
                if e.code == 404 and method == "GET" and key: return 404, b"", ""
                why = f"HTTP {e.code}"
                if e.code < 500 and e.code not in (408, 429): break   # asking again won't change a refusal
                continue
            except Exception as e: why = f"no answer ({type(e).__name__})"; continue  # noqa: BLE001
            if good(st, got, etag): return st, got, etag
            why = "an answer that isn't right"
        what = {"PUT": "saving", "GET": "reading", "DELETE": "deleting"}[method]
        raise NotSaved(f"{what} {'the listing' if not key else key if not key.startswith('f/') else 'a file'} failed: {why}")

    def get(self, key):
        st, body, _ = self.ask("GET", key); return None if st == 404 else body

    def put(self, key, body, only=None):   # the storage answers with the checksum of what it holds. only: a condition it looks at in the same step (R2: If-Match, If-None-Match)
        md5 = hashlib.md5(body).hexdigest(); self.ask("PUT", key, body, only=only, good=lambda st, got, etag: st == 200 and etag == md5)

    def names(self, under="f/"):
        """{name: (md5, bytes, saved)} of every file under f/ (or k/<name>/)"""
        out, token = {}, None
        while True:
            q = urllib.parse.urlencode({"list-type": "2", "prefix": under, **({"continuation-token": token} if token else {})}, quote_via=urllib.parse.quote)
            page = {}
            def read(st, body, etag):
                try:
                    x = ET.fromstring(body); ns = x.tag[:x.tag.index("}") + 1] if x.tag.startswith("{") else ""
                    if x.tag != ns + "ListBucketResult": return False
                    t = lambda e, n: e.findtext(ns + n) or ""
                    page.update(more=t(x, "IsTruncated") == "true", token=t(x, "NextContinuationToken"),
                                files={t(c, "Key"): (t(c, "ETag").strip('"'), int(t(c, "Size")), dt.datetime.fromisoformat(t(c, "LastModified").replace("Z", "+00:00"))) for c in x.iter(ns + "Contents")})
                    return not page["more"] or bool(page["token"])
                except (ET.ParseError, ValueError): return False
            self.ask("GET", query=q, good=read); out.update(page["files"])
            if not page["more"]: return out
            token = page["token"]


# ---------- the build ----------
def when(s):
    try: t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, AttributeError, TypeError): return None
    return t if t.tzinfo else None


def readable(p, b):
    """A picture from its first byte to its last, JSON (packed or not), a log with one JSON value a line, or a pack whose every file is whole."""
    try:
        if p.endswith(".png"): return b[:8] == b"\x89PNG\r\n\x1a\n" and b.endswith(PNG_END)
        if p.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(b)) as z: return bool(z.namelist()) and z.testzip() is None
        if p.endswith(".jsonl"): return b.endswith(b"\n") and all(isinstance(json.loads(x), dict) for x in b.splitlines())
        return isinstance(json.loads(gzip.decompress(b) if p.endswith(".gz") else b), (dict, list))
    except (ValueError, OSError, EOFError, zipfile.BadZipFile, __import__("zlib").error): return False


def collect(site, expect):
    """{path: bytes} of the build's data files. NotSaved names the first thing that isn't whole."""
    out, other = {}, []
    if not isinstance(expect, dict) or not expect: raise NotSaved("the build's own count of its data files is missing")
    for top in ("data", os.path.join("tiles", "kelp")):
        for folder, dirs, files in os.walk(os.path.join(site, top)):
            for n in sorted(files) + [d for d in dirs if os.path.islink(os.path.join(folder, d))]:
                full = os.path.join(folder, n); path = os.path.relpath(full, site).replace(os.sep, "/")
                if os.path.islink(full): raise NotSaved(f"{path!r} is a link, not a file")
                if not NAMES.fullmatch(path): other.append((path, os.path.getsize(full))); continue
                with open(full, "rb") as f: out[path] = f.read()
    mine = {p[5:]: len(b) for p, b in out.items() if re.fullmatch(r"data/[^/]+", p)}
    mine.update({p[5:]: n for p, n in other if re.fullmatch(r"data/[^/]+\.json", p)})   # (the build counted these too)
    if mine != expect:
        n = sorted(k for k in {*mine, *expect} if mine.get(k) != expect.get(k))[0]
        raise NotSaved(f"{n!r} is {mine.get(n, 'not here')} and the build counted {expect.get(n, 'none')} (bytes)")
    for n in CORE:
        if n not in out: raise NotSaved(f"the build has no {n}")
    for p, b in out.items():
        if not readable(p, b): raise NotSaved(f"{p} isn't whole")
    if other: print(f"::warning::Private copy: left out, because their names are new here (tools/private_copy.py, NAMES): {', '.join(repr(p) for p, _ in sorted(other)[:5])}")
    return out


def built(files):
    """When this build was made: its stamp file's time, or the buoy file's (each build writes both)."""
    for n in ("data/stamps.json", "data/now.json"):
        try: t = when(json.loads(files[n]).get("built"))
        except (KeyError, ValueError, AttributeError): t = None
        if t: return t
    raise NotSaved("the build doesn't say when it was made")


# ---------- saving ----------
pack = lambda d: json.dumps(d, separators=(",", ":"), sort_keys=True).encode()
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
span = lambda s: f"{int(s) // 3600} h {int(s) % 3600 // 60} min"
name_of = lambda b: hashlib.sha256(b).hexdigest()


def named(store, raw):
    """Every file a list names (None when the list can't be read as one: nothing is deleted on its word)."""
    try:
        d = json.loads(raw); rest = store.get("f/" + d["rest"][0])   # (it doesn't come: the save goes on, and deletes nothing)
        return {"f/" + x[0] for x in [*d["files"].values(), d["rest"], *json.loads(rest).values()]}
    except (NotSaved, ValueError, KeyError, TypeError, IndexError, AttributeError): return None


def carry(names, files, raw, store, have, now):
    """What this build doesn't have of `names`, from the list saved last: ({path: [fingerprint, bytes]}, {name: since when}). Takes what is left of such a set
    out of `files`, so that two weeks are never mixed. NotSaved when the storage doesn't answer; a list or a file that is gone for good is only left out."""
    out, since, gone = {}, {}, [n for n in names if CARRY[n][0] not in files]
    if not gone or raw is None: return out, since
    last = before = None
    try: d = json.loads(raw); long = "f/" + d["rest"][0]
    except (KeyError, TypeError, IndexError, ValueError): long = None
    long = long and store.get(long)   # (it doesn't answer: NotSaved)
    if long:
        try: last = {**as_list(raw, "the last list")["files"], **as_list(b'{"v":1,"files":%s}' % long, "the last list")["files"]}; before = d.get("carried")
        except NotSaved: pass
    for n in gone:
        first, mine, word = CARRY[n]; old = {p: e for p, e in (last or {}).items() if re.fullmatch(mine, p)}
        if last is None or first not in old and old: print(f"::warning::Private copy: this build has no {word}, and the last list can't be read, so the paid app has none until a build has them."); continue
        if not old: continue
        if any((have.get("f/" + h) or (0, -1))[1] != size for h, size in old.values()): print(f"::warning::Private copy: this build has no {word}, and the last ones aren't in the storage whole, so the paid app has none until a build has them."); continue
        for p in [p for p in files if re.fullmatch(mine, p)]: del files[p]
        out.update(old); since[n] = (before.get(n) if isinstance(before, dict) else None) or iso(now())
        print(f"::warning::Private copy: this build has no {word}; the last ones saved go on (since {since[n]}).")
    return out, since


def save(site, expect, store, env, now, names=()):
    files = collect(site, expect); t = built(files)
    if t > now() + dt.timedelta(minutes=FUTURE_MIN): raise NotSaved("the build says it was made in the future")
    raw = store.get("now.json"); before = None
    if raw is not None:
        try: before = when(json.loads(raw)["built"])
        except (ValueError, KeyError, TypeError): pass
    if before and t < before and before <= now() + dt.timedelta(minutes=FUTURE_MIN):
        print(f"Private copy: the storage already holds a newer build ({iso(before)}; this one is from {iso(t)}), so it stays."); return
    have = store.names(); on, since = carry(names, files, raw, store, have, now)
    short = lambda p: re.fullmatch(r"data/[^/]+", p); entry = lambda b: [name_of(b), len(b)]; every = {**{p: entry(b) for p, b in files.items()}, **on}
    rest = pack({p: e for p, e in every.items() if not short(p)})
    top = pack({"v": 1, "built": iso(t), "saved": iso(now()), "run": env.get("GITHUB_RUN_ID", ""), "commit": env.get("GITHUB_SHA", ""),
                "files": {p: e for p, e in every.items() if short(p)}, "rest": entry(rest), **({"carried": since} if since else {})})
    want = {"f/" + name_of(b): b for b in [*files.values(), rest]}; sums = {k: (hashlib.md5(b).hexdigest(), len(b)) for k, b in want.items()}
    missing = lambda have: [k for k in want if (have.get(k) or ())[:2] != sums[k]]
    todo = missing(have)
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        try: list(pool.map(lambda k: store.put(k, want[k]), todo))
        except BaseException: pool.shutdown(cancel_futures=True); raise
    have = store.names()   # what the storage itself says it holds, before anything points at it
    if missing(have): raise NotSaved(f"{len(missing(have))} files aren't in the storage as they were sent")
    if any("f/" + h not in have for h, _ in on.values()): raise NotSaved("a file of the last build went away meanwhile")
    old = named(store, raw) if raw is not None else set()
    try: store.put("now.json", top)
    except NotSaved:   # perhaps only the answer was lost: what the storage holds now decides
        store.end = max(store.end, store.now() + dt.timedelta(seconds=LAST_S))   # (also when the time ran out over it)
        try: there = store.get("now.json") == top
        except NotSaved: there = False
        if not there: raise
    print(f"Private copy: the build of {iso(t)} is saved whole: {len(files)} files, {len(todo)} of them new, {sum(len(want[k]) for k in todo):,} bytes sent.")
    try: tidy(store, have, None if old is None else old | set(want) | {"f/" + h for h, _ in on.values()}, now)
    except NotSaved as e: print(f"Private copy: old files stay until the next save ({e}).")
    try: print(note(store, {"saved": iso(now()), "built": iso(t), "run": env.get("GITHUB_RUN_ID", ""), "files": len(files), "whole": True}, now()))
    except NotSaved as e: print(f"::warning::Private copy: saved, but its line in the record isn't ({e}).")


def tidy(store, have, keep, now):
    """What neither this list nor the one before names, once it's a few hours old."""
    if keep is None: return
    for k, (_, _, saved) in have.items():
        if k not in keep and OURS.fullmatch(k) and now() - saved > dt.timedelta(hours=YOUNG_H): store.ask("DELETE", k)


def note(store, line, now):
    """Adds the save to the record; returns what the last 7 days were like (criterion 16: 7 days, never more than 2 hours behind)."""
    try: saves = [s for s in json.loads(store.get("log.json") or b"{}").get("saves", []) if isinstance(s, dict) and when(s.get("saved"))]
    except (ValueError, AttributeError, TypeError): saves = []
    saves = (saves + [line])[-KEEP_LOG:]; store.put("log.json", pack({"v": 1, "saves": saves}))
    times = sorted(when(s["saved"]) for s in saves); start = now - dt.timedelta(days=7); inside = [t for t in times if t > start]
    if times[0] > start: return f"Private copy: not yet 7 days of saves (since {iso(times[0])}, {len(times)} saves)."
    line_up = [max(t for t in times if t <= start), *inside]; gap = max((b - a).total_seconds() for a, b in zip(line_up, line_up[1:]))
    return (f"Private copy, last 7 days: {len(inside)} saves, every file checked against its build. Longest time between two: {span(gap)}"
            + (" (more than 2 hours: was the free app's data newer in between?)." if gap > 7200 else "."))


# ---------- reading it back ----------
def whole(store, key, entry):
    b = store.get(key)
    if b is None or name_of(b) != entry[0] or len(b) != entry[1]: raise NotSaved(f"{key if not key.startswith('f/') else 'a file'} isn't there whole")
    return b


def as_list(raw, where):
    """A list's {name: [fingerprint, bytes]}, or NotSaved."""
    try:
        d = json.loads(raw)
        if d["v"] != 1 or not isinstance(d["files"], dict): raise ValueError
        for p, (h, n) in d["files"].items():
            if not re.fullmatch(r"[0-9a-f]{64}", h) or type(n) is not int: raise ValueError
        return d
    except (ValueError, KeyError, TypeError): raise NotSaved(f"{where} can't be read")


def pull(folder, only, store):
    part = folder.rstrip("/") + ".part"; shutil.rmtree(part, ignore_errors=True); shutil.rmtree(folder, ignore_errors=True)   # an older copy never passes for the last one
    raw = store.get("now.json")
    if raw is None: raise NotSaved("nothing is saved there yet")
    d = as_list(raw, "the list"); files = {p: e for p, e in d["files"].items() if not only or p[5:-5] in only}
    if not all(re.fullmatch(r"data/[A-Za-z0-9._-]+\.json", p) for p in files): raise NotSaved("the list names something that isn't a data file")
    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool: got = dict(zip(files, pool.map(lambda e: whole(store, "f/" + e[0], e), files.values())))
    os.makedirs(os.path.join(part, "data"))
    for p, b in got.items():
        with open(os.path.join(part, p), "wb") as f: f.write(b)
    with open(os.path.join(part, "whole.json"), "w") as f: json.dump({"built": d.get("built"), "saved": d.get("saved"), "carried": d.get("carried") or {}}, f)
    os.rename(part, folder); print(f"Private copy: {len(got)} files read, of the build of {d.get('built')}.")


# ---------- what other jobs make and add to ----------
def fewer(name, old, files):
    """What of an older version ({name: [fingerprint, bytes]}) is missing from files, or changed where it may only grow."""
    return sorted(p for p, (h, n) in old.items() if name != "kelp" and p not in files or p.endswith(".jsonl") and p in files and name_of(files[p][:n]) != h)


def all_there(old, new):
    """Every line of old is in new, in the same order. (Lines may have come in between: a run whose private save had failed, from the public branch: later.)"""
    rest = iter(new.splitlines()); return all(any(x == y for y in rest) for x in old.splitlines())


def together(a, b):
    """Two copies of one month's log, each with runs the other lacks, as one: every run once, by its time. None when that can't be told."""
    both = [{}, {}]
    for runs, text in zip(both, (a, b)):
        for line in text.splitlines():
            try: at = json.loads(line)["at"]
            except (ValueError, KeyError, TypeError): return None
            if not when(at): return None
            runs.setdefault(at, []).append(line)
    out = []
    for at in sorted({*both[0], *both[1]}, key=when):   # (two runs in one minute: fine when one copy has all that the other has)
        x, y = sorted((runs.get(at, []) for runs in both), key=len)
        if not all_there(b"\n".join(x), b"\n".join(y)): return None
        out += y
    out = b"".join(line + b"\n" for line in out); return out if all_there(a, out) and all_there(b, out) else None


def gather(name, folder):
    files = {}
    for top, dirs, names in os.walk(folder):
        for n in sorted(names) + [x for x in dirs if os.path.islink(os.path.join(top, x))]:
            full = os.path.join(top, n); p = os.path.relpath(full, folder).replace(os.sep, "/")
            if os.path.islink(full): raise NotSaved(f"{p!r} is a link, not a file")
            with open(full, "rb") as f: files[p] = f.read()
    if not files: raise NotSaved("there is nothing in the folder")
    for p, b in files.items():
        if p.startswith(".") or "/." in p or not re.search(r"\.(json|jsonl|json\.gz|png)$", p): raise NotSaved(f"{p!r} doesn't belong here")
        if not readable(p, b): raise NotSaved(f"{p} isn't whole")
    if KEPT[name] not in files: raise NotSaved(f"{KEPT[name]} isn't there")
    return files


def later(name, out, *folders):
    """The copy built last, of the two; never one that lacks something the other has. Runs of the accuracy log that only the older copy has come in at their time."""
    if os.path.exists(out): raise NotSaved("the folder is there already")
    both = [(f, gather(name, f)) for f in folders if os.path.isdir(f)]
    if not both: print(f"Kept ({name}): in neither place yet."); return 3
    time_of = lambda x: when(json.loads(x[1][KEPT[name]]).get("built")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    best = max(both, key=time_of)   # (the same time: the first, which is ours)
    joined = {}
    for f, files in both:
        lost = [p for p in fewer(name, {p: [name_of(b), len(b)] for p, b in files.items()}, best[1])]
        for p in [p for p in lost if p.endswith(".jsonl")]:   # (a month only the older copy has is taken whole)
            one = together(files[p], best[1][p]) if p in best[1] else files[p]
            if one is not None: joined[p] = one; lost.remove(p)
        if lost: raise NotSaved(f"the private copy and the public one ({name}) each have something the other lacks ({lost[0]!r} first), so neither is taken")
    shutil.copytree(best[0], out)
    for p, b in joined.items():
        with open(os.path.join(out, p), "wb") as f: f.write(b)
    print(f"Kept ({name}): the {'private' if best[0] == folders[0] else 'public'} copy goes on, {len(best[1])} files{', with runs that only the other one had' if joined else ''}."); return 0


def keep(name, folder, store, now):
    files = gather(name, folder); index = {p: [name_of(b), len(b)] for p, b in files.items()}; raw = store.get(f"k/{name}.json"); old = as_list(raw, "the list of what is kept") if raw is not None else None
    if old:
        if old["files"] == index: print(f"Kept ({name}): nothing new."); return
        lost = fewer(name, old["files"], files)
        if any(p in files for p in lost):   # a log that isn't simply longer: every line of it must still be there
            had = unpacked(whole(store, f"k/{name}/{old['pack'][0]}", old["pack"])) if isinstance(old.get("pack"), list) and len(old["pack"]) == 2 else {}
            lost = [p for p in lost if p not in files or p not in had or not all_there(had[p], files[p])]
        if lost: raise NotSaved(f"{len(lost)} kept files would be lost or changed ({lost[0]!r} first)")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:   # (no times or owners in it: the same files make the same pack)
        for p in sorted(files): i = tarfile.TarInfo(p); i.size = len(files[p]); t.addfile(i, io.BytesIO(files[p]))
    body = gzip.compress(buf.getvalue(), 6, mtime=0); entry = [name_of(body), len(body)]; store.put(f"k/{name}/{entry[0]}", body)
    top = pack({"v": 1, "saved": iso(now()), "pack": entry, "before": (old or {}).get("pack"), "files": index})
    try: store.put(f"k/{name}.json", top, {"if-match": f'"{hashlib.md5(raw).hexdigest()}"'} if raw is not None else {"if-none-match": "*"})   # only over the list just looked at: another job may have saved since
    except NotSaved as e:   # perhaps only the answer was lost: what the storage holds now decides
        store.end = max(store.end, store.now() + dt.timedelta(seconds=LAST_S)); there = store.get(f"k/{name}.json")
        if there != top: raise NotSaved("another job saved at the same time, so this one's work isn't kept: run it again") if there != raw else e
    print(f"Kept ({name}): {len(files)} files, {len(body):,} bytes.")
    mine = {f"k/{name}/{e[0]}" for e in (entry, (old or {}).get("pack")) if e}
    try:
        for k, (_, _, saved) in store.names(f"k/{name}/").items():
            if k not in mine and now() - saved > dt.timedelta(days=KEPT_DAYS): store.ask("DELETE", k)
    except NotSaved as e: print(f"Kept ({name}): older versions stay until the next time ({e}).")


def unpacked(body):
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(body))) as t: return {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}


def kept(name, folder, store):
    if os.path.exists(folder): raise NotSaved("the folder is there already")
    raw = store.get(f"k/{name}.json")
    if raw is None: print(f"Kept ({name}): nothing yet."); return 3
    d = as_list(raw, "the list of what is kept"); entry = d.get("pack")
    if not isinstance(entry, list) or len(entry) != 2: raise NotSaved("the list of what is kept can't be read")
    body = whole(store, f"k/{name}/{entry[0]}", entry); part = folder.rstrip("/") + ".part"; shutil.rmtree(part, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(gzip.decompress(body))) as t: t.extractall(part, filter="data")
    os.rename(part, folder); print(f"Kept ({name}): {len(d['files'])} files read, saved {d.get('saved')}."); return 0


def main(argv, env=os.environ, now=lambda: dt.datetime.now(dt.timezone.utc), pause=time.sleep):
    cmd, a = (argv[1] if len(argv) > 1 else ""), argv[2:]
    if not (cmd == "save" and len(a) in (3, 5) and a[1] == "--expect" and (len(a) == 3 or a[3] == "--carry" and set(a[4].split(",")) <= set(CARRY)) or cmd == "pull" and (len(a) == 1 or len(a) == 3 and a[1] == "--only") or cmd in ("keep", "kept") and len(a) == 2 and a[0] in KEPT or cmd == "later" and len(a) == 4 and a[0] in KEPT): print(__doc__); return 2
    try:
        if cmd == "later": return later(*a)
        got = {k: (env.get(k) or "").strip() for k in ("PRIVATE_URL", "PRIVATE_KEY_ID", "PRIVATE_SECRET")}
        for k, v in got.items():
            if not v: raise NotSaved(f"{k} isn't set")
        url = address(got["PRIVATE_URL"])
        if not url: raise NotSaved("PRIVATE_URL isn't a private storage address (https://<account>.r2.cloudflarestorage.com/<bucket>)")
        store = Storage(url, got["PRIVATE_KEY_ID"], got["PRIVATE_SECRET"], now, pause)
        if cmd == "pull": pull(a[0], a[2].split(",") if a[2:] else None, store); return 0
        if cmd == "keep": keep(a[0], a[1], store, now); return 0
        if cmd == "kept": return kept(a[0], a[1], store)
        try: expect = json.loads(a[2])
        except ValueError: expect = None
        save(a[0], expect, store, env, now, a[4].split(",") if a[4:] else ()); return 0
    except NotSaved as e: why = str(e)
    except Exception as e: why = f"something in the tool itself broke ({type(e).__name__})"  # noqa: BLE001
    print(f"::warning::Private copy: not saved, {why}. The paid app keeps the last whole copy." if cmd == "save" else f"::warning::Private copy ({cmd}): {why}."); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
