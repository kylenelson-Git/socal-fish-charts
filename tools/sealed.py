#!/usr/bin/env python3
"""Closing the public data files (requirement "Ocean data only for people who paid", part 3; plans/closing-public-files.md). Nothing calls this yet.

GitHub lets anyone signed in download a public repository's build copies ("artifacts"), and anyone who opens a pull request read its caches. Its logs are
public too. So from the day on, what one machine or build hands to the next is sealed, and what is published is cut down to what is free for everyone.

  python3 tools/sealed.py seal FILE FOLDER PATH...   the named files and folders in FOLDER, packed and sealed into FILE
  python3 tools/sealed.py open FILE FOLDER           the same parts, into a new FOLDER. Exit 1 and no folder when a single byte isn't as it was sealed
  python3 tools/sealed.py public WEB                 takes out of WEB every data file that isn't on the list of free ones (PUBLIC), past days and kelp
  python3 tools/sealed.py said FILE                  of what a step wrote into FILE, prints the lines for people (::warning::, ::error::), their numbers left out, and how many there were

The caches (pipeline/in, pipeline/buoys) are sealed too: finished files, days of radar and our own past forecasts lie in them.

The seal is made from PRIVATE_SECRET, the read-only key of our private storage, which both machines have anyway: AES-256 (the runner's openssl), then a
SHA-256 mark over all of it (HMAC), looked at before anything is opened. Python's own parts otherwise. Tested by tools/test_closing.py
"""
import hashlib, hmac, io, os, re, shutil, subprocess, sys, tarfile

# Free for everyone, and the same every day (charts, places, rules), but for the tide file (highs and lows, free by the requirement; new once a week) and the time file: that
# one says when each build ran, and holds no ocean data.
# A file that isn't here isn't published. So a new one has to be decided on (test D1).
PUBLIC = {"blocks.json", "bottom.json", "chart.json", "grounds.json", "mpa.json", "pipes.json", "places.json", "rock.json", "spots.json", "stamps.json", "structure.json", "tides.json", "usgs.json", "zones.json"}
FOLDERS = {"temp-loop": ("carry.zip", *(f"{r}/index.json" for r in ("main", "baja", "color", "color-baja"))), "fine": ("main.json",)}   # folders of maps, with files that are always in them (live_check.py closed asks for these)
BUILT = {f"{n}.json" for n in ("app", "currents", "curfc", "pastcur", "now", "history", "wind", "bait", "landings", "kelp", "baja", "storms", "accuracy", "status", "sea-height", "daypass", "daypass-baja")} | set(FOLDERS)   # what the jobs make: closed
MAGIC = b"SEALED1\n"


class Refused(Exception): """Why, in words that may go in a public log."""


def keys(env, salt):
    s = (env.get("PRIVATE_SECRET") or "").strip()
    if len(s) < 32: raise Refused("PRIVATE_SECRET isn't set, or is too short to be a storage key")
    k = lambda use: hmac.new(s.encode(), b"saltwater-dashboard sealed 1 " + use + salt, hashlib.sha256).hexdigest()
    return k(b"text "), k(b"mark ").encode()


def aes(way, text, word):   # the word goes by environment, never on the command line
    p = subprocess.run(["openssl", "enc", way, "-aes-256-ctr", "-pbkdf2", "-iter", "10000", "-md", "sha256", "-pass", "env:SEALED_WORD"], input=text, capture_output=True, env={**os.environ, "SEALED_WORD": word})
    if p.returncode: raise Refused("openssl couldn't do it")
    return p.stdout


def seal(out, folder, parts, env):
    salt = os.urandom(16); word, mark = keys(env, salt); buf = io.BytesIO(); n = 0
    with tarfile.open(fileobj=buf, mode="w") as t:
        for part in parts:
            one = os.path.join(folder, part)
            if not os.path.lexists(one): print(f"::warning::Not there to seal: {part}")
            for top, dirs, files in [(os.path.dirname(one), [], [os.path.basename(one)])] if os.path.isfile(one) or os.path.islink(one) else os.walk(one):
                for f in sorted(files) + [d for d in dirs if os.path.islink(os.path.join(top, d))]:
                    full = os.path.join(top, f); name = os.path.relpath(full, folder)
                    if os.path.islink(full): raise Refused(f"{name!r} is a link, not a file")
                    t.add(full, arcname=name, recursive=False); n += 1
    if not n: raise Refused("there is nothing to seal")
    body = salt + aes("-e", buf.getvalue(), word)
    with open(out, "wb") as f: f.write(MAGIC + hmac.new(mark, body, hashlib.sha256).digest() + body)
    print(f"Sealed: {n} files, {os.path.getsize(out):,} bytes.")


def unseal(src, folder, env):
    with open(src, "rb") as f: raw = f.read()
    m = len(MAGIC); mark, body = raw[m:m + 32], raw[m + 32:]
    if raw[:m] != MAGIC or len(body) < 32: raise Refused("this isn't a sealed file")
    word, key = keys(env, body[:16])
    if not hmac.compare_digest(mark, hmac.new(key, body, hashlib.sha256).digest()): raise Refused("it was sealed with another key, or changed on the way")
    if os.path.exists(folder): raise Refused("the folder to open it in is there already")
    part = folder.rstrip("/") + ".part"; shutil.rmtree(part, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(aes("-d", body[16:], word))) as t: t.extractall(part, filter="data"); n = len(t.getmembers())
    os.rename(part, folder); print(f"Opened: {n} files.")


def public(web):
    data = os.path.join(web, "data"); kelp = os.path.join(web, "tiles", "kelp")
    for d in (data, os.path.join(web, "tiles"), kelp):
        if os.path.islink(d): raise Refused(f"{os.path.relpath(d, web)} is a link, not a folder")
    out, asked = 0, []
    for n in sorted(os.listdir(data)):
        full = os.path.join(data, n)
        if n in PUBLIC and os.path.isfile(full) and not os.path.islink(full): continue
        if n not in BUILT and n != "past": asked.append(n)
        shutil.rmtree(full) if os.path.isdir(full) and not os.path.islink(full) else os.remove(full); out += 1
    if os.path.isdir(kelp): shutil.rmtree(kelp); out += 1
    if asked: print(f"::warning::Not published, because nobody has decided whether they're free (tools/sealed.py, PUBLIC): {', '.join(map(repr, asked[:5]))}")
    print(f"Taken out before publishing: {out} (files of the day, past days, kelp). Left in data/: {', '.join(sorted(os.listdir(data)))}")


# A warning can carry a reading (check.py names the buoy that is off, and by how much). In a public log it keeps dates, times and error codes; every other number is "#".
MAY_STAY = re.compile(r"\d{4}-\d\d-\d\d(?:T\d\d(?::\d\d){0,2}(?:Z|\+00:00)?)?|\b(?:exit|HTTP Error|HTTP) \d{1,3}\b")
def no_numbers(x):
    out, at = [], 0
    for m in MAY_STAY.finditer(x): out += [re.sub(r"\d+(?:[.,]\d+)*", "#", x[at:m.start()]), m[0]]; at = m.end()
    return "".join(out) + re.sub(r"\d+(?:[.,]\d+)*", "#", x[at:])


def said(path):
    if not os.path.exists(path): print("Nothing was written."); return
    with open(path, encoding="utf-8", errors="replace") as f: lines = f.read().splitlines()
    for x in lines:
        if x.startswith(("::warning::", "::error::")): print(no_numbers(x))
    print(f"({len(lines)} lines in all; the rest, and the warnings' own numbers (#), aren't for a public log. They are in the sealed file.)")


def main(argv, env=os.environ):
    cmd, a = (argv[1] if len(argv) > 1 else ""), argv[2:]
    try:
        if cmd == "seal" and len(a) >= 3: seal(a[0], a[1], a[2:], env)
        elif cmd == "open" and len(a) == 2: unseal(a[0], a[1], env)
        elif cmd == "public" and len(a) == 1: public(a[0])
        elif cmd == "said" and len(a) == 1: said(a[0])
        else: print(__doc__); return 2
        return 0
    except Refused as e: why = str(e)
    except (OSError, tarfile.TarError) as e: why = f"{type(e).__name__}"
    print(f"::error::{cmd}: {why}"); return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
