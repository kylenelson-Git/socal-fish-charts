#!/usr/bin/env python3
"""What the rehearsal of the closing day needs on GitHub's machines (plans/closing-rehearsal.md; the build files are written by tools/rehearse_closing.py branch). Python's
own parts only. Not in the test gate; tools/rehearse_closing.py runs it here first.

  python3 tools/rehearsal_helper.py proxy PORT REFUSED     lets a build reach what it installs from, GitHub's own caches and our storage (LETS). Every other address, the
                                                           data sources and our own public site among them, is refused, and its name written into the file REFUSED
  python3 tools/rehearsal_helper.py site WEB               before the rehearsal's first build: today's public data files, once, from our own site into WEB/data
  python3 tools/rehearsal_helper.py look SITE.tar          what the build would have published: exit 1 when a paid file is in it, or the time file isn't
"""
import json, os, re, select, socket, socketserver, sys, tarfile, urllib.error, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sealed

SITE = "https://kylenelson-git.github.io/socal-fish-charts/"
LETS = re.compile(r"(^|\.)(pypi\.org|pythonhosted\.org|npmjs\.org|playwright\.dev|playwright\.download\.prss\.microsoft\.com|ubuntu\.com|microsoft\.com|github\.com|githubusercontent\.com|blob\.core\.windows\.net|actions\.githubusercontent\.com|r2\.cloudflarestorage\.com)$")


class One(socketserver.StreamRequestHandler):
    def handle(self):
        first = self.rfile.readline(4096).decode("latin-1").split()
        while self.rfile.readline(4096).strip(): pass
        if len(first) < 2: return
        way, where = first[0], first[1]; host, _, port = where.partition(":") if way == "CONNECT" else (re.sub(r"^https?://([^/:]+).*", r"\1", where), "", "80")
        if way != "CONNECT" or not self.server.lets.search(host):
            with open(self.server.refused, "a") as f: f.write(host + "\n")
            self.wfile.write(b"HTTP/1.1 403 Refused by the rehearsal\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"); return
        try: far = socket.create_connection((host, int(port or 443)), timeout=30)
        except OSError: self.wfile.write(b"HTTP/1.1 502 Not reached\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"); return
        self.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n"); near = self.connection
        with far:
            while True:
                ready = select.select([near, far], [], [], 300)[0]
                if not ready: return
                for s in ready:
                    b = s.recv(65536)
                    if not b: return
                    (far if s is near else near).sendall(b)


class Proxy(socketserver.ThreadingTCPServer): allow_reuse_address, daemon_threads, lets, refused = True, True, LETS, os.devnull


def site(web):
    got = []
    for n in sorted(sealed.BUILT):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{SITE}data/{n}", headers={"User-Agent": "saltwater-dashboard-rehearsal (support@saltwaterdashboard.com)"}), timeout=60) as r: b = r.read()
            json.loads(b)
        except (urllib.error.HTTPError, ValueError) as e: print(f"{n}: {e}"); continue
        with open(os.path.join(web, "data", n), "wb") as f: f.write(b)
        got.append(n)
    print(f"{len(got)} of {len(sealed.BUILT)} files read from our own site."); return 0 if {"app.json", "now.json"} <= set(got) else 1


def look(tar):
    with tarfile.open(tar) as t: names = [m.name.removeprefix("./") for m in t.getmembers() if m.isfile()]
    bad = [n for n in names if n.startswith(("data/", "tiles/kelp/")) and n.removeprefix("data/") not in sealed.PUBLIC]
    for n in bad[:20]: print(f"::error::Would be public: {n}")
    if "data/stamps.json" not in names or "index.html" not in names: print("::error::The app's page or the time file isn't in it"); return 1
    print(f"{len(names)} files would be published, {len(bad)} of them paid."); return 1 if bad else 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["proxy"] and len(a) == 3: s = Proxy(("127.0.0.1", int(a[1])), One); s.refused = a[2]; s.serve_forever()
    elif a[:1] == ["site"] and len(a) == 2: sys.exit(site(a[1]))
    elif a[:1] == ["look"] and len(a) == 2: sys.exit(look(a[1]))
    else: print(__doc__); sys.exit(2)
