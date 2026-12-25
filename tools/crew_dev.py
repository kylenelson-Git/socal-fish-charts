"""Test helper: the group server (server/src/index.js) running on this computer (tools/crew_dev_server.mjs), with a browser
context's calls to the real API address sent there instead, so the app tests exercise the real server code."""
import json, os, pathlib, socket, subprocess, time, urllib.request
API = "https://scb-api.socalbight.workers.dev"
ROOT = pathlib.Path(__file__).resolve().parent.parent


class DevServer:
    def __init__(self):
        s = socket.socket(); s.bind(("127.0.0.1", 0)); self.port = s.getsockname()[1]; s.close()
        # the gate pins the clock with FAKETIME, and every new process begins again at the pin: a server started later in a test would be behind the phones
        env = dict(os.environ, **({"FAKETIME": time.strftime("@%Y-%m-%d %H:%M:%S")} if os.environ.get("FAKETIME", "").startswith("@") else {}))
        self.p = subprocess.Popen(["node", str(ROOT / "tools" / "crew_dev_server.mjs"), str(self.port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
        self.base, self.calls = f"http://127.0.0.1:{self.port}", []
        for _ in range(100):
            try: urllib.request.urlopen(self.base + "/v1/health", timeout=1).read(); break
            except Exception: time.sleep(.1)  # noqa: BLE001

    def dump(self):   # everything the server stores: {group id: {key: value}}
        return json.loads(urllib.request.urlopen(self.base + "/__dump", timeout=5).read())

    def call(self, method, path, body=None, token=None):   # straight to the server, as another phone would
        h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + token} if token else {})}
        req = urllib.request.Request(self.base + path, method=method, headers=h, data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=5) as r: return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"null")

    def days_later(self, n):   # move the server's clock ahead
        return json.loads(urllib.request.urlopen(f"{self.base}/__clock?days={n}", timeout=5).read())

    def pushes(self):   # v0.23: the pushes the server sent to the stand-in push service since the last look: [{path, headers, body (base64)}]
        return json.loads(urllib.request.urlopen(self.base + "/__pushes", timeout=5).read())

    async def route(self, ctx):
        async def handler(route):
            if getattr(ctx, "_scb_offline", False): await route.abort("internetdisconnected"); return   # v0.23.1: no signal (routed calls skip the browser's own offline mode)
            req = route.request; u = req.url[len(API):]; self.calls.append((req.method, u.split("?")[0]))
            await route.fulfill(response=await route.fetch(url=self.base + u))
        await ctx.route(API + "/**", handler)

    async def offline(self, ctx, on=True):   # a phone with no signal: the server can't be reached, and the page knows it's offline
        ctx._scb_offline = on; await ctx.set_offline(on)

    def close(self): self.p.terminate()
