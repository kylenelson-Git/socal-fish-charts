"""WCOFS answers kept between builds (Dec 15, 2026; plans/wcofs-cache.md). NOAA runs WCOFS once a day (the 03z run, the only
cycle model_currents.py asks for), and a run's files don't change once posted. So each OPeNDAP answer of a run is asked once
and kept in pipeline/in/wcofs/<run>/ (pipeline/in rides from build to build in daily.yml's actions/cache step, as the feeds'
last good copies do). A build asks NOAA only for what the cache doesn't hold: the hours that slid into its window, and a newer
run when one can exist. The data is never older than without the cache: the newest run is still looked for on every build
until it is found (model_currents.latest_run), and an answer is reused only for the exact same address (run, file, variables,
cells), so the bytes are the same as a fresh download's.

A kept answer that is missing, cut short or changed on disk (its sha256 doesn't match) is asked again. Only answers that read
as OPeNDAP data are kept (an error page is never kept). Keeping only the newest run: an older run's folder is removed when a
newer run is found. SFC_WCOFS_CACHE: the folder (default pipeline/in/wcofs); "off" turns the cache off.
"""
import hashlib, math, os, re, shutil, threading, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_RE = re.compile(r"/wcofs\.t03z\.(\d{8})\.")
MARK = "run.ok"   # in a run's folder: NOAA answered for this run (latest_run found it)


def root():
    v = os.environ.get("SFC_WCOFS_CACHE", "")
    if v == "off": return None
    return v or os.path.join(HERE, "in", "wcofs")


def run_of(url):
    m = RUN_RE.search(url or ""); return m.group(1) if m else None


def expected(url):
    """What the address asked for: {variable: dimension sizes}, the selectors URL-decoded (production sends %5B / %5D). None if any
    part can't be parsed (then nothing is kept: without knowing what was asked, an answer can't be checked)."""
    if ".ascii?" not in (url or ""): return None
    q = urllib.parse.unquote(url.split(".ascii?", 1)[1])
    out = {}
    for part in q.split(","):
        m = re.fullmatch(r"([A-Za-z_]\w*)((?:\[\d+(?::\d+){0,2}\])+)", part)
        if not m: return None
        dims = []
        for sl in re.findall(r"\[([\d:]+)\]", m.group(2)):
            n = [int(x) for x in sl.split(":")]
            a, st, b = (n[0], 1, n[0]) if len(n) == 1 else (n[0], 1, n[1]) if len(n) == 2 else (n[0], n[1], n[2])
            if st < 1 or b < a: return None
            dims.append((b - a) // st + 1)
        if len(dims) < 2 or m.group(1) in out: return None
        out[m.group(1)] = tuple(dims)
    return out or None


def cacheable(url):
    """Only OPeNDAP data answers (.ascii) of one run whose selectors parse are kept: not the .das probe that asks whether a run exists."""
    return root() is not None and run_of(url) is not None and ".nc.ascii?" in url and expected(url) is not None


def _path(url):
    return os.path.join(root(), run_of(url), hashlib.sha256(url.encode()).hexdigest()[:32] + ".txt")


NUM = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|[-+]?(?:nan|NaN|NAN|inf|Inf|INF|Infinity)")   # a number OPeNDAP writes, or its missing-value forms


def valid(url, text):
    """The whole answer to url: every variable asked for is there, with the dimensions asked for (a singleton dimension may be
    dropped, nothing else), and every row of numbers is there at its full length."""
    exp = expected(url)
    if not exp or not text: return False
    seen, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^([A-Za-z_][\w.]*)((?:\[\d+\])+)\s*$", line)
        if m:
            name = m.group(1).split(".")[-1]
            cur = None
            if name in exp and name not in seen:
                cur = seen[name] = [tuple(int(x) for x in re.findall(r"\d+", m.group(2))), 0, True]
            continue
        if cur is not None and line.startswith("["):
            cur[1] += 1
            vals = line.split(",")[1:]
            if len(vals) != cur[0][-1] or not all(NUM.fullmatch(v.strip()) for v in vals): cur[2] = False
    for name, dims in exp.items():
        if name not in seen: return False
        hd, rows, ok = seen[name]
        if [d for d in hd if d != 1] != [d for d in dims if d != 1] or not ok: return False
        if rows != math.prod(hd[:-1]): return False
    return True


def read(url):
    """The kept answer for url, or None (none kept, or it doesn't check out: then it's removed and asked again)."""
    if not cacheable(url): return None
    p = _path(url)
    try:
        with open(p, "rb") as f: raw = f.read()
        head, _, body = raw.partition(b"\n")
        tag, digest, kept_url = head.decode("utf-8").split(" ", 2)
        if tag != "sfc-wcofs-1" or kept_url != url or hashlib.sha256(body).hexdigest() != digest: raise ValueError("doesn't check out")
        text = body.decode("utf-8")
        if not valid(url, text): raise ValueError("not OPeNDAP data")
        return text
    except FileNotFoundError:
        return None
    except Exception:  # noqa: BLE001   (cut short, changed, unreadable: ask NOAA again)
        try: os.remove(p)
        except OSError: pass
        return None


def write(url, text):
    """Keep an answer (only a valid one, only for a cacheable url). Never fails the build."""
    if not cacheable(url) or not valid(url, text): return False
    p = _path(url)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        body = text.encode("utf-8")
        tmp = f"{p}.{os.getpid()}.{threading.get_ident()}.part"
        with open(tmp, "wb") as f: f.write(f"sfc-wcofs-1 {hashlib.sha256(body).hexdigest()} {url}\n".encode("utf-8") + body)
        os.replace(tmp, p); return True
    except OSError:
        return False


def newest_run():
    """The newest run NOAA answered for that the cache holds ("YYYYMMDD"), or None."""
    r = root()
    if r is None: return None
    try: runs = sorted(d for d in os.listdir(r) if re.fullmatch(r"\d{8}", d) and os.path.isfile(os.path.join(r, d, MARK)))
    except OSError: return None
    return runs[-1] if runs else None


def found(run):
    """latest_run found `run` on NOAA's server: mark it, and remove every older run's folder (only the newest is kept)."""
    r = root()
    if r is None: return
    try:
        os.makedirs(os.path.join(r, run), exist_ok=True)
        with open(os.path.join(r, run, MARK), "w") as f: f.write(run + "\n")
        for d in os.listdir(r):
            p = os.path.join(r, d)
            if d < run and re.fullmatch(r"\d{8}", d) and os.path.isdir(p) and not os.path.islink(p): _drop(p)
    except OSError:
        pass


def _drop(p):
    """Remove a run folder this module made: only its own files (run.ok, <32 hex>.txt, .part leftovers), then the folder if empty.
    A folder holding anything else is not ours (or not only ours): what isn't ours stays."""
    for f in os.listdir(p):
        if re.fullmatch(r"run\.ok|[0-9a-f]{32}\.txt|[0-9a-f]{32}\.txt\.\d+\.\d+\.part", f) and os.path.isfile(os.path.join(p, f)):
            try: os.remove(os.path.join(p, f))
            except OSError: pass
    try: os.rmdir(p)
    except OSError: pass
