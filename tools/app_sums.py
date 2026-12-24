"""Writes the SUMS line of the offline code: a checksum (SHA-256) of every code file, style file and page a phone keeps, so a phone never keeps an
old file under a new version's number (web/sw.js, keepSet). Run on the folder that is sent out, after its last change to any of those files:

    python3 tools/app_sums.py web

In the repository the line stays empty, and nothing is compared. A second run on the same files changes nothing.
"""
import hashlib, json, re, sys
from pathlib import Path

web = Path(sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: python3 tools/app_sums.py <web folder>"))
sw = web / "sw.js"; text = sw.read_text(encoding="utf-8")
lists = re.findall(r"const (?:FISH|FILES) = \[(.*?)\]", text, re.S); files = sorted({f for x in lists for f in re.findall(r"'([^']+)'", x) if f.endswith((".js", ".css", ".html"))})
if len(lists) != 2 or not files: sys.exit(f"{sw}: no lists of files found")
missing = [f for f in files if not (web / f).is_file()]
if missing: sys.exit(f"{sw} lists files that aren't there: {', '.join(missing)}")
line = "const SUMS = " + json.dumps({f: hashlib.sha256((web / f).read_bytes()).hexdigest() for f in files}) + ";"
new, n = re.subn(r"^const SUMS = \{.*\};$", lambda m: line, text, flags=re.M)
if n != 1: sys.exit(f"{sw} has {n} SUMS lines, not one")
sw.write_text(new, encoding="utf-8"); print(f"{len(files)} files summed in {sw}")
