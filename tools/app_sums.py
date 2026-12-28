"""Writes the SUMS line of the offline code: a checksum (SHA-256) of every code file, style file and page a phone keeps, so a phone never keeps an
old file under a new version's number (web/sw.js, keepSet). Run on the folder that is sent out, after its last change to any of those files:

    python3 tools/app_sums.py web
    python3 tools/app_sums.py web --no-pages      where the delivery server adds something of its own to pages: they would never match
    python3 tools/app_sums.py min --rest web      min holds only some of the files (the gate's minified copies): the others are read from web

In the repository the line stays empty, and nothing is compared. A second run on the same files changes nothing.
"""
import hashlib, json, re, sys
from pathlib import Path

args = [a for a in sys.argv[1:] if a != "--no-pages"]; rest = Path(args.pop()) if args[-2:-1] == ["--rest"] else None; args = [a for a in args if a != "--rest"]; kinds = (".js", ".css") if "--no-pages" in sys.argv else (".js", ".css", ".html")
if len(args) != 1: sys.exit("usage: python3 tools/app_sums.py <web folder> [--no-pages] [--rest <web folder>]")
web = Path(args[0])
sw = web / "sw.js"; text = sw.read_text(encoding="utf-8")
lists = re.findall(r"const (?:FISH|FILES) = \[(.*?)\]", text, re.S)
own = re.findall(r"""^const SITE = \{.*?files"?: \[(.*?)\]""", text, flags=re.M)   # another site's own files
listed = [f for x in lists + own for f in re.findall(r"""['"]([^'"]+)['"]""", x)]
at = lambda f: web / f if rest is None or (web / f).is_file() else rest / f
disk = lambda f: f if at(f).is_file() or not re.search(r"(^|/)[^/.]+$", f) else f + ".html"   # a page listed as it is served: signin is signin.html
files = sorted({f for f in listed if disk(f).endswith(kinds)})
if len(lists) != 2 or not files: sys.exit(f"{sw}: no lists of files found")
missing = [f for f in files if not at(disk(f)).is_file()]
if missing: sys.exit(f"{sw} lists files that aren't there: {', '.join(missing)}")
line = "const SUMS = " + json.dumps({f: hashlib.sha256(at(disk(f)).read_bytes()).hexdigest() for f in files}) + ";"
new, n = re.subn(r"^const SUMS = \{.*\};$", lambda m: line, text, flags=re.M)
if n != 1: sys.exit(f"{sw} has {n} SUMS lines, not one")
sw.write_text(new, encoding="utf-8"); print(f"{len(files)} files summed in {sw}")
