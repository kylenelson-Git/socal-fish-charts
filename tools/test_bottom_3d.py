"""Offline Chromium checks for the standalone WebGL 1 terrain renderer.

Run with python tools/test_bottom_3d.py. BOTTOM3D_SHOTS can name an output directory.
"""
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from statistics import median
import struct
from threading import Thread
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import TimeoutError as PictureTimeout, sync_playwright

SOURCE = Path(__file__).resolve().parents[1] / "web" / "bottom3d.js"
PAGE = b"""<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<style>html,body{margin:0;background:#111d22} canvas{display:block;width:100vw;height:100vh}</style>
<canvas></canvas><script src="/bottom3d.js"></script>"""
CSP = "default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; base-uri 'none'"

HELPERS = r"""() => {
  window.B = window.SFCBottom3D;
  window.c = document.querySelector('canvas');
  window.frames = 0;
  window.ready = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  window.grid = (w, h, fn = () => 200, opt = {}) => {
    const d = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) d[x + y * w] = fn(x, y);
    return {d, w, h, mx: 100, my: 100, stretch: 6,
      color: () => [100, 150, 200], land: [110, 120, 90], ...opt};
  };
  window.start = o => {
    window.v = B.view(c, {...o, skin: B.skin(o), onmove: () => frames++});
    return v.look();
  };
  window.rgb = (gl, p) => {
    const a = new Uint8Array(4);
    gl.readPixels(Math.floor(p.x * devicePixelRatio),
      gl.drawingBufferHeight - 1 - Math.floor(p.y * devicePixelRatio),
      1, 1, gl.RGBA, gl.UNSIGNED_BYTE, a);
    return Array.from(a.slice(0, 3));
  };
  window.inFrame = fn => new Promise((resolve, reject) => {
    requestAnimationFrame(() => {
      try { resolve(fn(c.getContext('webgl'))); } catch (err) { reject(err); }
    });
  });
  // Independently project metric coordinates with a pinhole camera and a level target.
  window.project = (o, l, x, y, feet) => {
    const a = l.turn * Math.PI / 180, t = l.tilt * Math.PI / 180;
    const width = c.clientWidth, height = c.clientHeight;
    const f = height * 1850 / 1900;
    const dist = .61 * Math.max((o.w - 1) * o.mx, (o.h - 1) * o.my) / l.zoom;
    const east = (x - l.x) * o.mx, north = (l.y - y) * o.my;
    const up = -feet / 3.28084 * o.stretch;
    const forward = east * Math.sin(a) + north * Math.cos(a);
    const side = east * Math.cos(a) - north * Math.sin(a);
    const depth = dist + forward * Math.cos(t) - up * Math.sin(t);
    return {x: width / 2 + f * side / depth,
      y: height * .5 - f * (forward * Math.sin(t) + up * Math.cos(t)) / depth};
  };
  window.deepFixture = () => {
    const gauss = (t, q) => Math.exp(-((t / q) ** 2));
    const hash = (x, y) => {
      let n = Math.imul(x, 1183186591) ^ Math.imul(y, 458671337);
      n = Math.imul(n ^ (n >>> 15), 668265263);
      return (n >>> 0) / 2147483648 - 1;
    };
    const mix = (a, b, t) => a * (1-t) + b * t;
    const noise = (x, y, scale) => {
      const a = x * scale, b = y * scale, i = Math.floor(a), j = Math.floor(b);
      const u = a-i, v = b-j, s = u*u*(3-2*u), t = v*v*(3-2*v);
      return mix(mix(hash(i,j), hash(i+1,j), s), mix(hash(i,j+1), hash(i+1,j+1), s), t);
    };
    const depths = [0,30,60,120,240,480,900,1500,2600,4200];
    const colors = [[205,60,50],[236,120,60],[246,190,80],[236,226,110],[140,205,110],
      [80,190,170],[70,150,205],[60,110,185],[45,75,150],[30,45,105]];
    const palette = (_, __, ft) => {
      let i = 1;
      while (i < depths.length - 1 && ft > depths[i]) i++;
      const t = Math.min(1, Math.max(0, (ft - depths[i-1]) / (depths[i] - depths[i-1])));
      return colors[i].map((v, j) => colors[i-1][j] * (1 - t) + v * t);
    };
    return grid(768, 768, (i, j) => {
      const x = i / 767, y = j / 767;
      const shore = .72 - .15 * y + .055 * Math.sin(7 * y) + .07 * gauss(y - .43, .095)
        + .009 * noise(.8,y,38) + .012 * noise(.6,y,12);
      const inland = x - shore;
      if (inland > 0) {
        const hills = .48 + .23 * noise(x,y,18) + .19 * noise(x,y,47)
          + .12 * noise(x,y,107) + .05 * noise(x,y,233);
        return -245 * (1 - Math.exp(-inland * 55)) * hills;
      }
      const sea = -inland, deep = 4400 * (1 - Math.exp(-4.5 * sea));
      const canyonAxis = .25 + .67 * sea + .035 * Math.sin(23 * sea) + .017 * noise(x,y,13);
      const channel = gauss(y - canyonAxis, .017 + .039 * sea) * 1650
        * Math.min(1, sea * 13) * Math.exp(-sea * 1.7);
      const bankAxis = .65 + .55 * (x - .38) ** 2 + .22 * (x - .38) + .02 * noise(x,y,11);
      const bankCover = gauss(x - .34, .20);
      const bank = gauss(y - bankAxis, .064) * bankCover * Math.min(2220,.82 * deep);
      const gullies = gauss(y - bankAxis - .067, .063) * bankCover
        * (165 * noise(x + .35*y, .14*y, 85) + 70 * noise(x, .28*y, 135));
      const rough = 78 * noise(x,y,28) + 34 * noise(x,y,72) + 14 * noise(x,y,146);
      return Math.max(8, deep + channel - bank + gullies + rough * Math.min(1, sea * 20));
    }, {mx: 88, my: 88, color: palette, land: [112,122,92]});
  };
}"""

# Check the WebGL call boundary without requiring renderer internals in the public API.
TRACK = r"""() => {
  const notes = window.notes = {contexts: [], adds: new Map(), draws: [], uploads: [],
    lost: 0, created: 0, deleted: 0, scheduled: 0, texts: 0};
  const get = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (type, ...args) {
    const gl = get.call(this, type, ...args);
    if (gl && !notes.contexts.includes(gl)) notes.contexts.push(gl);
    return gl;
  };
  const add = EventTarget.prototype.addEventListener, del = EventTarget.prototype.removeEventListener;
  const id = (type, opt) => type + ' ' + (typeof opt === 'boolean' ? opt : !!opt?.capture);
  EventTarget.prototype.addEventListener = function (type, fn, opt) {
    if (fn) {
      if (!notes.adds.has(this)) notes.adds.set(this, new Map());
      const byType = notes.adds.get(this), key = id(type, opt);
      if (!byType.has(key)) byType.set(key, new Set());
      byType.get(key).add(fn);
    }
    return add.call(this, type, fn, opt);
  };
  EventTarget.prototype.removeEventListener = function (type, fn, opt) {
    notes.adds.get(this)?.get(id(type, opt))?.delete(fn);
    return del.call(this, type, fn, opt);
  };
  const gp = WebGLRenderingContext.prototype;
  const wrap = (name, count) => {
    const fn = gp[name];
    gp[name] = function (...args) { count(args); return fn.apply(this, args); };
  };
  const ext = gp.getExtension;
  gp.getExtension = function (name) {
    const e = ext.call(this, name);
    if (e && name === 'WEBGL_lose_context' && !e.tracked) {
      const lose = e.loseContext;
      e.loseContext = function () { notes.lost++; return lose.call(this); };
      e.tracked = true;
    }
    return e;
  };
  for (const kind of ['Buffer', 'Texture', 'Program', 'Shader']) {
    wrap('create' + kind, () => notes.created++);
    wrap('delete' + kind, () => notes.deleted++);
  }
  wrap('drawElements', ([kind, n]) => notes.draws.push(kind === 4 ? n / 3 : Infinity));
  wrap('drawArrays', ([kind, , n]) => notes.draws.push(kind === 4 ? n / 3 : Infinity));
  wrap('texImage2D', a => notes.uploads.push(a.length === 9 ?
    [a[3], a[4], a[8]?.length] : [a[5]?.width, a[5]?.height, a[5]?.data?.length]));
  const raf = window.requestAnimationFrame;
  window.requestAnimationFrame = fn => { notes.scheduled++; return raf.call(window, fn); };
  const text = CanvasRenderingContext2D.prototype.fillText;
  CanvasRenderingContext2D.prototype.fillText = function (...args) {
    notes.texts++; return text.apply(this, args);
  };
}"""


@contextlib.contextmanager
def loopback():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_CONNECT(self):
            self.send_error(403)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            if self.path == "/":
                code, data, mime = 200, PAGE, "text/html"
            elif self.path == "/bottom3d.js" and SOURCE.is_file():
                code, data, mime = 200, SOURCE.read_bytes(), "text/javascript"
            else:
                code, data, mime = 404, b"", "text/plain"
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


# The gate pins the clock with libfaketime, and Chromium hangs under it once a page slows the processor down. These pages use made-up depths and set their own day.
REAL_CLOCK = {k: v for k, v in os.environ.items() if k not in ("LD_PRELOAD", "FAKETIME")}


def picture(page, say=print, **kw):
    """A picture gets 30 seconds and, after a stall, one more try. Twice on Dec 29, 2026 the browser stood still on one for
    5 seconds though the page was drawn and judged (the second time at normal speed, publish run 52688287825). What the
    picture must be is still checked by the caller, and anything but a stall is not tried again."""
    try:
        return page.screenshot(timeout=30000, **kw)
    except PictureTimeout:
        say("NOTE a picture stalled for 30 s; one more try", flush=True)
        return page.screenshot(timeout=30000, **kw)


class Bottom3D(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = contextlib.ExitStack()
        cls.addClassCleanup(stack.close)
        cls.base = stack.enter_context(loopback())
        pw = stack.enter_context(sync_playwright())
        cls.browser = pw.chromium.launch(env=REAL_CLOCK, args=[
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader",
            "--disable-background-networking", "--disable-quic",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
            "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
            "--proxy-server=" + cls.base,
        ])
        stack.callback(cls.browser.close)

    def setUp(self):
        self.page, self.ctx, self.denied, self.errors = self.open_page()

    def open_page(self, w=390, h=633, dpr=1):
        ctx = self.browser.new_context(
            viewport={"width": w, "height": h}, device_scale_factor=dpr,
            has_touch=True, service_workers="block")
        self.addCleanup(ctx.close)
        wanted = urlsplit(self.base)
        denied, errors = [], []

        def route(r):
            u = urlsplit(r.request.url)
            if (u.scheme, u.netloc, u.path, u.query, r.request.method) in {
                (wanted.scheme, wanted.netloc, "/", "", "GET"),
                (wanted.scheme, wanted.netloc, "/bottom3d.js", "", "GET"),
            }:
                r.continue_()
            else:
                denied.append(r.request.url)
                r.abort("blockedbyclient")

        ctx.route("**/*", route)

        def deny_socket(ws):
            denied.append(ws.url)
            ws.close(code=1008, reason="No socket access")

        ctx.route_web_socket("**/*", deny_socket)
        ctx.on("weberror", lambda error: errors.append(str(error.error)))
        page = ctx.new_page()
        page.set_default_timeout(5000)
        page.goto(self.base + "/", wait_until="load")
        page.evaluate(HELPERS)
        return page, ctx, denied, errors

    def js(self, expr, arg=None):
        return self.page.evaluate(expr, arg)

    def tearDown(self):
        if self._testMethodName != "test_network_guard":
            self.assertEqual(self.denied, [])
        self.assertEqual(self.errors, [])

    def test_a_stalled_picture_gets_one_more_try_and_no_third(self):
        class Stalls:
            def __init__(self, stalls): self.stalls, self.asked = stalls, []
            def screenshot(self, **kw):
                self.asked.append(kw)
                if len(self.asked) <= self.stalls:
                    raise PictureTimeout("Page.screenshot: Timeout exceeded.")
                return b"png"
        said = []
        once = Stalls(1)
        self.assertEqual(picture(once, say=lambda *a, **k: said.append(a), path=None, animations="disabled"), b"png")
        self.assertEqual(len(said), 1)   # the log says that a picture stalled
        self.assertEqual(once.asked, [dict(timeout=30000, path=None, animations="disabled")] * 2)
        twice = Stalls(2)
        with self.assertRaises(PictureTimeout):
            picture(twice, say=lambda *a, **k: None)
        self.assertEqual(len(twice.asked), 2)
        class Broken:
            def screenshot(self, **kw): raise ValueError("not a stall")
        with self.assertRaises(ValueError):   # only a stall is tried again
            picture(Broken())

    def test_network_guard(self):
        probe = self.ctx.new_page()
        for url in ("http://offline-probe.invalid/", "https://offline-probe.invalid/",
                    "http://127.0.0.1:1/", self.base + "/unexpected-data"):
            with self.subTest(url=url), self.assertRaisesRegex(Exception, "ERR_BLOCKED_BY_CLIENT"):
                probe.goto(url, timeout=2500)
        self.assertEqual(len(self.denied), 4)

    def test_can_and_context_release(self):
        actual = self.js("""() => {
          const create = document.createElement.bind(document);
          const canvas = create('canvas');
          const gl = canvas.getContext('webgl');
          if (!gl) throw Error('Chromium WebGL setup failed');
          gl.getExtension('WEBGL_lose_context').loseContext();
          document.createElement = () => canvas;
          const native = HTMLCanvasElement.prototype.getContext;
          const actual = B.can();
          const cases = [1024, 2047, 2048, 4096, null, 'throw'].map(limit => {
            let calls = 0, losses = 0;
            canvas.getContext = type => {
              if (type !== 'webgl' && type !== 'experimental-webgl') throw Error(type);
              calls++;
              if (limit === 'throw') throw Error('disabled');
              if (limit === null) return null;
              return {MAX_TEXTURE_SIZE: 3379, getParameter: key => key === 3379 && limit,
                getExtension: name => name === 'WEBGL_lose_context' ?
                  {loseContext: () => losses++} : null};
            };
            return [B.can(), losses, calls > 0];
          });
          canvas.getContext = native.bind(canvas);
          document.createElement = create;
          let probe;
          HTMLCanvasElement.prototype.getContext = function (...args) {
            probe = native.apply(this,args);
            return probe;
          };
          const supported = B.can(), released = probe.isContextLost();
          return {actual, cases, supported, released};
        }""")
        self.assertFalse(actual["actual"])
        self.assertTrue(actual["supported"])
        self.assertTrue(actual["released"])
        self.assertEqual(actual["cases"], [[False, 1, True], [False, 1, True],
            [True, 1, True], [True, 1, True], [False, 0, True], [False, 0, True]])

    def test_gather_native_samples_and_coordinates(self):
        info = self.js("""async () => {
          const z = 12, n = 256 * 2 ** z, R = 6378137;
          const lat = 17, lon = 360 * 200 / 4096 - 180, nm = 12;
          const asked = [];
          const value = (gx, gy) => ((3 * gx + 5 * gy) % 509) - 254;
          const m = await B.gather({lat, lon, nm, z, get: async (zz, xx, yy) => {
            asked.push([zz, xx, yy]);
            const g = new Int16Array(258 * 258).fill(31000);
            for (let y = 0; y < 256; y++) for (let x = 0; x < 256; x++) {
              g[(y+1)*258+x+1] = value(xx*256+x, yy*256+y);
            }
            return g;
          }});
          const fx = l => (l+180)/360*n;
          const fy = a => (1-Math.asinh(Math.tan(a*Math.PI/180))/Math.PI)/2*n;
          const x0 = Math.round(fx(m.lon0)-.5), y0 = Math.round(fy(m.lat1)-.5);
          let worst = 0;
          for (let y=0; y<m.h; y++) for (let x=0; x<m.w; x++)
            worst = Math.max(worst, Math.abs(m.d[y*m.w+x] + value(x+x0,y+y0)*3.28084/4));
          return {asked, missing:m.missing, worst, w:m.w,h:m.h, mx:m.mx,my:m.my,
            meters: 2*Math.PI*R*Math.cos(lat*Math.PI/180)/n, typed:m.d instanceof Float32Array,
            edges: [fx(m.lon0)-x0, fy(m.lat1)-y0, fx(m.lon1)-x0-m.w+1, fy(m.lat0)-y0-m.h+1],
            center: [Math.abs(fx(lon)-x0-m.w/2), Math.abs(fy(lat)-y0-m.h/2)],
            span: [(fx(m.lon1)-fx(m.lon0))*m.mx, (fy(m.lat0)-fy(m.lat1))*m.my]};
        }""")
        self.assertEqual(info["missing"], 0)
        self.assertTrue(info["typed"])
        self.assertLess(info["worst"], 0.0001)
        self.assertEqual(len({tuple(k) for k in info["asked"]}), len(info["asked"]))
        self.assertEqual(len(info["asked"]), 12)
        self.assertEqual({t[0] for t in info["asked"]}, {12})
        for pitch in ("mx", "my"):
            self.assertAlmostEqual(info[pitch], info["meters"], places=5)
        for edge in info["edges"]:
            self.assertAlmostEqual(edge, .5, places=6)
        self.assertTrue(all(e <= .51 for e in info["center"]), info)
        self.assertTrue(all(abs(s - 12 * 1852) <= 2 * info["mx"] for s in info["span"]), info)

    def test_gather_auto_limit_partial_and_all_failed(self):
        results = self.js("""async () => {
          const go = async (nm, fail, extra = {}) => {
            const calls = [];
            try {
              const m = await B.gather({lat: 3, lon: 179.97, nm, ...extra, get: async (z,x,y) => {
                calls.push([z,x,y]);
                if (fail === 'all' || (fail === 'some' && calls.length === 1)) throw Error('tile');
                if (fail === 'some' && calls.length === 2) return new Int16Array(3);
                const a = new Int16Array(258 * 258).fill(-40);
                if (fail === 'nodata') a.fill(-32768);
                return a;
              }});
              const empty = m.d.reduce((n,e) => n + Number(Number.isNaN(e)),0);
              return {calls, missing:m.missing, empty, total:m.d.length, lon:[m.lon0,m.lon1],
                bad: m.d.some(e => Number.isFinite(e) && Math.abs(e - 32.8084) > .0001)};
            } catch(e) { return {calls, failure:e.message}; }
          };
          return {small:await go(.8), big:await go(100),
            partial:await go(16,'some'), all:await go(16,'all'),
            nodata:await go(1,'nodata'), impossible:await go(180),
            explicit:await go(.1,'',{z:14}), over:await go(100,'',{z:13})};
        }""")
        for k, z in (("small", 13), ("big", 9), ("partial", 12), ("explicit", 14)):
            with self.subTest(k=k):
                item = results[k]
                self.assertLessEqual(len(item["calls"]), 16, item)
                self.assertEqual({t[0] for t in item["calls"]}, {z}, item)
                self.assertEqual(len({tuple(t) for t in item["calls"]}), len(item["calls"]))
                self.assertFalse(item["bad"])
        self.assertIn(0, {t[1] for t in results["partial"]["calls"]})
        self.assertEqual(len(results["big"]["calls"]), 12)
        self.assertGreater(results["partial"]["lon"][1], 180)
        item = results["partial"]
        self.assertEqual(item["missing"], 2)
        self.assertTrue(0 < item["empty"] < item["total"], item)
        self.assertTrue(results["all"]["calls"] and results["all"]["failure"])
        self.assertEqual(results["nodata"]["missing"], 0)
        self.assertEqual(results["nodata"]["empty"], results["nodata"]["total"])
        for k in ("impossible", "over"):
            self.assertTrue(results[k]["failure"])
            self.assertEqual(results[k]["calls"], [])

    def test_gather_explicit_zoom_beyond_auto_tile_budget(self):
        out = self.js("""async () => {
          const calls = [], lat = 3, lon = 179.97, nm = 16, z = 12;
          let active = 0, concurrency = 0, oversizeCalls = 0;
          const get = async (zoom, x, y) => {
            calls.push([zoom,x,y]);
            const first = calls.length === 1;
            concurrency = Math.max(concurrency, ++active);
            await new Promise(resolve => setTimeout(resolve, 1));
            active--;
            if (first) throw Error('synthetic missing tile');
            return new Int16Array(258 * 258).fill(-80);
          };
          let rejected = false;
          try {
            await B.gather({lat,lon,nm:45,z,get:async () => { oversizeCalls++; }});
          } catch (e) {
            rejected = e instanceof RangeError;
          }
          const m = await B.gather({lat,lon,nm,z,get});
          const blank = m.d.reduce((n,ft) => n + Number(Number.isNaN(ft)), 0);
          return {calls, concurrency, rejected, oversizeCalls, missing:m.missing, blank,
            size:[m.w,m.h], east:m.lon1, firstBlank:Number.isNaN(m.d[0]), b:m.d[m.d.length-1],
            wrong:m.d.some(ft => Number.isFinite(ft) && Math.abs(ft-65.6168)>1e-4)};
        }""")
        self.assertTrue(out["rejected"])
        self.assertEqual(out["oversizeCalls"], 0)
        self.assertEqual(len(out["calls"]), 16)
        self.assertEqual(len({tuple(t) for t in out["calls"]}), 16)
        self.assertEqual({t[0] for t in out["calls"]}, {12})
        self.assertIn(0, {t[1] for t in out["calls"]})
        self.assertGreater(out["east"], 180)
        self.assertLessEqual(out["concurrency"], 12)
        self.assertEqual(out["missing"], 1)
        self.assertGreater(out["blank"], 0)
        self.assertTrue(out["firstBlank"])
        self.assertAlmostEqual(out["b"], 65.6168, places=4)
        self.assertFalse(out["wrong"])
        print("EXPLICIT_GATHER", json.dumps(out), flush=True)

    def test_gather_auto_uses_sixteen_tiles_twelve_at_once(self):
        out = self.js("""async () => {
          const lat = Math.atan(Math.sinh(Math.PI * (1-2*824/2048))) * 180 / Math.PI;
          const calls = [], tile = new Int16Array(258*258).fill(-40);
          let active = 0, maximum = 0;
          const m = await B.gather({lat, lon:0, nm:20, get:async (z,x,y) => {
            calls.push([z,x,y]);
            maximum = Math.max(maximum, ++active);
            await new Promise(r => setTimeout(r, 1));
            active--;
            return tile;
          }});
          return {calls, maximum, width:m.w, height:m.h, missing:m.missing,
            wrong:m.d.some(ft => Math.abs(ft-32.8084) > .0001 || !Number.isFinite(ft))};
        }""")
        print("AUTO_SIXTEEN", json.dumps(out), flush=True)
        self.assertEqual(len(out["calls"]), 16)
        self.assertEqual(len({tuple(t) for t in out["calls"]}), 16)
        self.assertEqual({t[0] for t in out["calls"]}, {11})
        self.assertEqual(len({t[1] for t in out["calls"]}), 4)
        self.assertEqual(len({t[2] for t in out["calls"]}), 4)
        self.assertLessEqual(out["maximum"], 12)
        self.assertGreater(out["width"], 570)
        self.assertGreater(out["height"], 570)
        self.assertEqual(out["missing"], 0)
        self.assertFalse(out["wrong"])

    def test_lone_needles_use_raw_neighbors_before_doubt(self):
        result = self.js("""() => {
          const ft=3.28084;
          const points=[
            [8,8,320-212*ft,312], [13,9,320+212*ft,339],
            [18,12,320-10*ft,320-10*ft], [22,8,320-16*ft,320-16*ft],
            [0,17,320-80*ft,320], [30,0,320+80*ft,320+80*ft],
            [7,20,320+100*ft,320], [0,0,320+80*ft,320], [13,21,320-100*ft,320],
          ];
          const changes=new Map(points.map(([x,y,value])=>[x+','+y,value]));
          for (const [x,y,value] of [[7,8,312],[14,9,339],[30,1,NaN],[7,19,NaN]])
            changes.set(x+','+y,value);
          const o=grid(31,31,(x,y)=>changes.get(x+','+y) ?? 320,{mx:16,my:16});
          // Make the stored Float32 control exactly one sample's spacing away.
          o.mx=(320-o.d[8*31+22])/ft;
          const raw=o.d.slice(), seen=new Map();
          const color=(x,y,feet)=>{seen.set(x+','+y,feet);return [100,150,200];};
          const l=start({...o,color});
          const rows=points.slice(0,-1).map(([x,y,_,expected])=>{
            // The exact-threshold input is rounded to Float32, as a gathered grid is.
            const p=v.at(x,y), q=project(o,l,x,y,expected);
            return {x,y,expected,paint:seen.get(x+','+y) ?? null,error:Math.hypot(p.x-q.x,p.y-q.y)};
          });
          const doubtful={...o,doubt:[[11,21,19,27]]};
          const clean=raw.slice(); clean[21*31+13]=320;
          const cleanImage=B.skin({...doubtful,d:clean}), image=B.skin(doubtful);
          v.free(); c.replaceWith(c=c.cloneNode());
          const look=start(doubtful), point=v.at(13,23), want=project(o,look,13,23,320);
          return {rows,immutable:o.d.every((v,i)=>Object.is(v,raw[i])),
            doubtfulError:Math.hypot(point.x-want.x,point.y-want.y),
            sameSkin:image.data.every((v,i)=>v===cleanImage.data[i])};
        }""")
        print("NEEDLES", json.dumps(result), flush=True)
        self.assertTrue(result["immutable"])
        for row in result["rows"]:
            with self.subTest(x=row["x"], y=row["y"]):
                self.assertIsNotNone(row["paint"])
                self.assertAlmostEqual(row["paint"], row["expected"], delta=.001)
                if (row["x"], row["y"]) != (30,0):
                    self.assertLess(row["error"], .001)
        self.assertLess(result["doubtfulError"], .001)
        self.assertTrue(result["sameSkin"])

    def test_doubt_edge_needles_use_only_trusted_neighbors(self):
        out = self.js("""() => {
          const x = 20, y = 32;
          return [
            {interior:320, trusted:5, feet:320},
            {interior:700, trusted:5, feet:320},
            {interior:320, trusted:2, feet:700},
          ].map(({interior, trusted, feet}) => {
            const o = grid(65, 65, (i, j) => {
              if (j === y && i === x) return 700;
              if (trusted === 2 && i === x - 1 && Math.abs(j - y) <= 1) return NaN;
              if (i === x + 1 && j === y) return interior;
              return 320;
            }, {mx:32, my:32, doubt:[[20,20,44,44]]});
            start(o);
            const look = v.look({x, y, turn:0, tilt:85});
            const error = (i, j, ft) => {
              const actual = v.at(i, j), expected = project(o, look, i, j, ft);
              return actual.out ? null : Math.hypot(actual.x - expected.x, actual.y - expected.y);
            };
            const edgeError = error(x, y, feet);
            const insideError = trusted === 5 ? error(x + 5, y, 320) : 0;
            v.free();
            c.replaceWith(c = c.cloneNode());
            return {interior, trusted, feet, edgeError, insideError};
          });
        }""")
        for row in out:
            with self.subTest(interior=row["interior"], trusted=row["trusted"]):
                self.assertIsNotNone(row["edgeError"], row)
                self.assertLess(row["edgeError"], .05, row)
                self.assertIsNotNone(row["insideError"], row)
                self.assertLess(row["insideError"], .05, row)

    def test_doubt_clipped_at_model_corner_uses_known_ends(self):
        out = self.js("""() => {
          const depth=(x,y)=>450+2*(x-150)+4*(y-150), edge=150, end=260;
          const o=grid(200,200,(x,y)=>x>edge&&y>edge?1600:depth(x,y),
            {mx:32,my:32,doubt:[[edge,edge,end,end]]});
          const image=B.skin(o), stripe = [], blank = [];
          for (let y=151;y<200;y++) for(let x=151;x<200;x++) {
            const i=4*(y*200+x);
            if (!image.data[i+3]) blank.push([x,y]);
            if (x===199) stripe.push(Array.from(image.data.slice(i,i+4)));
          }
          start(o);
          const l=v.look({turn:180,tilt:85,zoom:2,x:188,y:188});
          const pts=[[161,172],[198,199],[199,199],[179,199]];
          const offsets=pts.map(([x,y])=>{
            const a=(y-edge)/(end-edge), b=(x-edge)/(end-edge);
            const h=a*(1-a), k=b*(1-b);
            const ft=(h*depth(edge,y)+k*depth(x,edge))/(h+k);
            const p=v.at(x,y), ref=project(o,l,x,y,ft);
            return {x,y,out:p.out,error:Math.hypot(p.x-ref.x,p.y-ref.y)};
          });
          const strip = B.skin({...o,doubt:[[-5,150,260,260]]});
          const cover = B.skin({...o,doubt:[[-5,-5,260,260]]});
          return {blank:blank.length,stripe,offsets,strip:strip.data[4*(199*200+199)+3],
            empty:cover.data.every(x=>x===0)};
        }""")
        print("CLIPPED_DOUBT", json.dumps({k:v for k,v in out.items() if k != "stripe"}), flush=True)
        self.assertEqual(out["blank"], 0)
        self.assertTrue(all(r == g == b and a == 255 for r,g,b,a in out["stripe"]))
        self.assertEqual({p[0] for p in out["stripe"]}, {96,147})
        self.assertEqual(out["strip"], 255)
        self.assertTrue(out["empty"])
        for p in out["offsets"]:
            self.assertFalse(p["out"], p)
            self.assertLess(p["error"], .05, p)

    def test_doubt_carries_a_known_end_to_the_edge_of_a_missing_tile(self):
        out = self.js("""async () => {
          const lat = Math.atan(Math.sinh(Math.PI * 2 * 128 / 131072)) * 180 / Math.PI;
          const tile = new Int16Array(258 * 258).fill(-400);
          // A no-data sample in the loaded tile is separate from the absent tile.
          tile[141 * 258 + 247] = -32768;
          const g = await B.gather({lat, lon:0, nm:20, z:9, get:async (_, x) => {
            if (x === 256) throw Error('Missing tile');
            return tile;
          }});
          const seam = g.d.findIndex(Number.isNaN), x = seam - 10, y = Math.floor(g.h / 2);
          const o = {...g, stretch:6, color:() => [100,150,200],
            doubt:[[seam - 20, -5, seam, g.h + 5]]};
          const paint = B.skin(o);
          const alpha = (x, y) => paint.data[4 * (y * g.w + x) + 3];
          const blank = g.d.reduce((n, ft, i) => n + (Number.isFinite(ft) && !paint.data[4 * i + 3]), 0);
          start(o);
          const look = v.look({x, y, turn:0, tilt:85});
          const ft = g.d[y * g.w + x], expected = project(o, look, x, y, ft);
          const actual = v.at(x, y), gap = project(o, look, x + .5, y + 12.5, ft);
          const drawn = await inFrame(gl => [rgb(gl, expected), rgb(gl, gap)]);
          const hit = v.pick(expected.x, expected.y);
          return {missing:g.missing, blank, outsideAlpha:alpha(seam - 22, y),
            missingAlpha:alpha(seam + 2, y), holeAlpha:alpha(x, y + 12),
            hole:v.at(x, y + 12).out, holePick:v.pick(gap.x, gap.y), drawn,
            out:actual.out, error:Math.hypot(actual.x - expected.x, actual.y - expected.y),
            pickError:hit ? Math.hypot(hit.x - x, hit.y - y) : null};
        }""")
        self.assertEqual(out["missing"], 1)
        self.assertEqual(out["outsideAlpha"], 255)
        self.assertEqual(out["missingAlpha"], 0)
        self.assertEqual(out["holeAlpha"], 0)
        self.assertTrue(out["hole"])
        self.assertIsNone(out["holePick"])
        self.assertEqual(out["drawn"][1], [17, 29, 34])
        self.assertEqual(out["blank"], 0, out)
        self.assertFalse(out["out"], out)
        self.assertLess(out["error"], .05)
        self.assertEqual(len(set(out["drawn"][0])), 1)
        self.assertIn(out["drawn"][0][0], range(96, 148))
        self.assertIsNotNone(out["pickError"])
        self.assertLess(out["pickError"], .05)

    def test_deep_view_starts_over_a_gap(self):
        result = self.js("""() => {
          const o = grid(65,65,(x,y) => x===32 && y===32 ? NaN : 5000,
                         {mx:290, my:290, centerDepth:true});
          start(o);
          v.look({zoom:8});
          const p=v.at(33,32);
          return [v.at(32,32).out, Number.isNaN(o.d[32*65+32]), p.y/c.clientHeight];
        }""")
        self.assertEqual(result[:2], [True, True])
        self.assertTrue(.25 <= result[2] <= .75, result)

    def test_deep_bank_stays_in_view(self):
        for nm in (40, 10):
            for feet in (1092, 1254, 5000):
                with self.subTest(nm=nm, feet=feet):
                    result = self.js("""async ([nm,feet]) => {
                        const node = c.cloneNode(false);
                        c.replaceWith(node);
                        window.c = node;
                        const spacing = nm * 1852 / 64;
                        const o = grid(65,65,(x,y) => x===12 && y===12 ? NaN : feet,
                            {mx:spacing, my:spacing, centerDepth:true});
                        const terrain = B.view(node,{...o,skin:B.skin(o)});
                        try {
                            const a=[];
                            for(const zoom of [1,3,8]){
                                terrain.look({zoom});
                                const p=terrain.at(32,32), hit=terrain.pick(p.x,p.y);
                                a.push([p.x/node.clientWidth,p.y/node.clientHeight,hit?.x,hit?.y,o.d[32*65+32]]);
                            }
                            terrain.look({x:12,y:12});
                            const neighbor=terrain.at(14,14);
                            return [a,Number.isFinite(neighbor.x+neighbor.y),terrain.at(12,12).out];
                        } finally { terrain.free(); }
                    }""",[nm,feet])
                    self.assertEqual(result[1:], [True, True])
                    for x,y,hit_x,hit_y,stored in result[0]:
                        self.assertTrue(.25 <= x <= .75 and .25 <= y <= .75, result)
                        self.assertAlmostEqual(hit_x,32,places=4)
                        self.assertAlmostEqual(hit_y,32,places=4)
                        self.assertEqual(stored,feet)

    def test_projection_peak_plain_and_canyon_at_nine_angles(self):
        out = self.js("""() => {
          const places = [[21,20,90],[30,24,510],[38,29,1190]];
          const o = grid(61, 51, (x,y) => Math.abs(x-21) <= 1 && Math.abs(y-20) <= 1 ? 90 :
            Math.abs(x-38) <= 1 && Math.abs(y-29) <= 1 ? 1190 : 510, {mx: 170, my: 125, stretch: 7});
          const startLook = start(o);
          const checks = [];
          for (const turn of [30,147,267]) for (const tilt of [17,34,71]) {
            const l = v.look({turn,tilt});
            for (const [x,y,d] of places) {
              const p = project(o,l,x,y,d), actual = v.at(x,y);
              checks.push({turn, tilt, x, err:Math.hypot(p.x-actual.x,p.y-actual.y), out:actual.out});
            }
          }
          const outside = v.at(-1,12);
          return {startLook, checks, outside};
        }""")
        self.assertEqual(out["startLook"], dict(turn=30, tilt=34, zoom=1, x=30, y=25))
        for c in out["checks"]:
            with self.subTest(c=c):
                self.assertFalse(c["out"])
                self.assertLessEqual(c["err"], 2)
        self.assertTrue(out["outside"]["out"])
        print("PROJECTION", json.dumps(dict(points=len(out["checks"]),
            max_css_error=max(c["err"] for c in out["checks"]))), flush=True)

    def test_subsampled_broad_hills_and_canyons(self):
        out = self.js("""() => {
          const bump=(x,y,cx,cy,rx,ry)=>Math.exp(-(((x-cx)/rx)**2+((y-cy)/ry)**2));
          const depth=(x,y)=>860-620*bump(x,y,344,369,24,33)
            +1130*bump(x,y,427,400,19,51)+320*bump(x,y,371,438,34,20);
          const o=grid(768,768,depth,{mx:20,my:20});
          const upload=WebGLRenderingContext.prototype.bufferData;
          let vertices;
          WebGLRenderingContext.prototype.bufferData=function(target,data,...args) {
            if (target===this.ARRAY_BUFFER) vertices=data;
            return upload.call(this,target,data,...args);
          };
          start(o);
          const axis=Array.from({length:633},(_,i)=>Math.round(i*767/632));
          const even=vertices.length===axis.length**2*3 && axis.every((y,j)=>
            axis.every((x,i)=>vertices[3*(j*axis.length+i)]===x &&
              vertices[3*(j*axis.length+i)+1]===y));
          const pts=[];
          for(let y=284;y<=484;y+=11) for(let x=295;x<=460;x+=9) pts.push([x,y]);
          for (const [cx,cy] of [[344,369],[427,400],[371,438]]) {
            for(let dy=-14;dy<=14;dy+=4) for(let dx=-14;dx<=14;dx+=4)
              pts.push([cx+dx,cy+dy]);
          }
          for(const j of [119,123,128,132,137]) for(const i of [110,116,127,139,146])
            pts.push([axis[i],axis[j]]);
          const onAxis=new Set(axis), views=[];
          for(const turn of [30,147,267]) for(const tilt of [17,34,71]) {
            const l=v.look({turn,tilt});
            let visible=0, mesh=0, hidden=0, out=0, max=0, meshMax=0, pickMax=0;
            for(const [x,y] of pts) {
              const p=v.at(x,y);
              if (p.out) {out++;continue;}
              if (p.hidden) {hidden++;continue;}
              visible++;
              const ref=project(o,l,x,y,o.d[y*o.w+x]), error=Math.hypot(p.x-ref.x,p.y-ref.y);
              max=Math.max(max,error);
              if(onAxis.has(x)&&onAxis.has(y)) {mesh++;meshMax=Math.max(meshMax,error);}
              const hit=v.pick(p.x,p.y);
              pickMax=Math.max(pickMax,hit ? Math.hypot(hit.x-x,hit.y-y) : Infinity);
            }
            views.push({turn,tilt,visible,mesh,hidden,out,max,meshMax,pickMax});
          }
          return {even,views,places:pts.length};
        }""")
        print("BROAD_PROJECTION", json.dumps(out), flush=True)
        self.assertTrue(out["even"])
        for view in out["views"]:
            with self.subTest(turn=view["turn"], tilt=view["tilt"]):
                self.assertGreater(view["visible"], 100)
                self.assertGreater(view["mesh"], 5)
                self.assertLessEqual(view["max"], 4)
                self.assertLessEqual(view["meshMax"], 2)
                self.assertLessEqual(view["pickMax"], 1)

    def test_gap_exact_four_native_cells_pixels_and_pick(self):
        out = self.js("""async () => {
          const o = grid(21,21,(x,y) => x === 10 && y === 10 ? NaN : 100);
          start(o);
          const l = v.look({tilt:85,turn:0,zoom:2});
          const missing = [], sound = [];
          for (let y=8;y<12;y++) for (let x=8;x<12;x++)
            (x>=9&&x<=10&&y>=9&&y<=10 ? missing : sound).push(project(o,l,x+.5,y+.5,100));
          const pixels = await inFrame(gl => [...missing,...sound].map(p=>rgb(gl,p)));
          return {empty:missing.map(p=>v.pick(p.x,p.y)), full:sound.map(p=>v.pick(p.x,p.y)),
            pixels, alpha:B.skin(o).data[(10*21+10)*4+3], absent:v.at(10,10).out};
        }""")
        self.assertEqual(out["empty"], [None] * 4)
        self.assertTrue(all(out["full"]))
        self.assertEqual(out["pixels"][:4], [[17, 29, 34]] * 4)
        self.assertTrue(all(p != [17, 29, 34] for p in out["pixels"][4:]))
        self.assertEqual(out["alpha"], 0)
        self.assertTrue(out["absent"])

    def test_gap_subsampled_and_no_light_across_gap(self):
        out = self.js("""async () => {
          const o = grid(768,768,(x,y) => x===387&&y===382 ? NaN : 100, {mx:20,my:20});
          const l = (start(o), v.look({tilt:85,turn:0,zoom:8,x:386.5,y:381.5}));
          const pts = [[386.5,381.5],[385.5,381.5],[388.5,382.5],[387.5,383.5]];
          const pixels = pts.map(([x,y]) => project(o,l,x,y,100));
          const hit = pixels.map(p => v.pick(p.x,p.y));
          const image = await inFrame(gl => pixels.map(p=>rgb(gl,p)));
          const a = B.skin(grid(9,9,(x,y)=>x===4 ? NaN : x>4 ? 1000 : 100)).data;
          return {hit, image, neighbor:Array.from(a.slice(4*(4*9+3),4*(4*9+3)+4)),
            flat:Array.from(a.slice(4*(4*9+2),4*(4*9+2)+4))};
        }""")
        self.assertIsNone(out["hit"][0])
        self.assertTrue(all(out["hit"][1:]))
        self.assertEqual(out["image"][0], [17, 29, 34])
        self.assertTrue(all(p != [17, 29, 34] for p in out["image"][1:]))
        self.assertEqual(out["neighbor"], out["flat"])

    def test_doubt_preserves_edges_ignores_cliff_and_keeps_gap(self):
        out = self.js("""async () => {
          const plane = (x,y) => 230 + 4*x + 7*y;
          const f = (x,y) => x===16 && y===16 ? NaN :
            x>8&&x<24&&y>8&&y<24 ? (x%2 ? 9800 : -1800) : plane(x,y);
          const o = grid(35,35,f,{doubt:[[8,8,24,24]]}), l = start(o);
          const pts = [[8,12],[24,12],[12,8],[12,24],[13.4,12.8],[18,17.5]];
          const offsets = pts.map(([x,y]) => {
            const p=v.at(x,y), q=project(o,l,x,y,plane(x,y));
            return Math.hypot(p.x-q.x,p.y-q.y);
          });
          const p = v.at(16,16), image = B.skin(o), stripes = [];
          for (let x=9;x<23;x++) stripes.push(Array.from(image.data.slice(4*(12*35+x),4*(12*35+x)+4)));
          const other=B.skin({...o, d:grid(35,35,(x,y)=>x===16&&y===16?NaN:plane(x,y)).d});
          const same = image.data.every((a,i) => a===other.data[i]);
          return {offsets, p, stripes, same};
        }""")
        self.assertLess(max(out["offsets"]), .05, out)
        self.assertTrue(out["p"]["out"])
        self.assertTrue(out["same"])
        stripes = out["stripes"]
        self.assertTrue(all(r == g == b and a == 255 for r, g, b, a in stripes))
        self.assertGreaterEqual(len({p[0] for p in stripes}), 2)

    def test_overlapping_doubt_never_uses_another_boxes_interior(self):
        out = self.js("""() => {
          const boxes = [[4,4,15,15],[9,7,20,19]];
          const plane = (x,y) => 320 + 2*x + 5*y;
          const inDoubt = (x,y) => boxes.some(([a,b,c,d]) => a<x&&b<y&&c>x&&d>y);
          const o = grid(25,25,(x,y) => inDoubt(x,y) ? (x%2 ? 8000 : -5000) : plane(x,y),
            {doubt:boxes});
          const l=start(o), points=[[5,6],[10,6],[18,13],[22,12]];
          const errors=points.map(([x,y])=>{
            const a=v.at(x,y), b=project(o,l,x,y,plane(x,y));
            return Math.hypot(a.x-b.x,a.y-b.y);
          });
          const original=B.skin(o);
          const changed=B.skin({...o,d:grid(25,25,(x,y)=>inDoubt(x,y)?9999:plane(x,y)).d});
          const unsupported=B.skin({...o,doubt:[[-1,-1,25,25]]});
          // In line with no trusted edge, but not without depths: a hole would say
          // "no depth here". Gray, and level with what surrounds it.
          const mid=v.at(10,8), low=project(o,l,10,8,plane(20,19)), high=project(o,l,10,8,plane(4,4)), at=4*(8*25+10);
          return {errors, overlapFilled:!mid.out && mid.y>=high.y && mid.y<=low.y, overlapGray:original.data[at+3]===255 && original.data[at]===original.data[at+2],
            independent:original.data.every((v,i)=>v===changed.data[i]),
            unsupported:unsupported.data.every(v=>v===0)};
        }""")
        self.assertTrue(out["independent"] and out["unsupported"] and out["overlapFilled"] and out["overlapGray"], out)
        self.assertTrue(all(e is not None and e < .05 for e in out["errors"]), out)

    def test_land_cap_callback_and_light_direction(self):
        out = self.js("""async () => {
          const o = grid(41,41,()=>-1500,{land:[90,122,80],color:()=>[12,2,220]});
          const l = start(o);
          const at = v.at(20,20), cap = project(o,l,20,20,-50*3.28084);
          const drawn = await inFrame(gl=>rgb(gl,at));
          const shade = (dx,dy) => {
            const z=grid(11,11,(x,y)=>600+dx*x+dy*y,{color:()=>[130,130,130]});
            return B.skin(z).data[4*(5*11+5)];
          };
          return {at,cap, drawn, flat:shade(0,0), nw:shade(-40,-40), se:shade(40,40)};
        }""")
        self.assertAlmostEqual(out["at"]["y"], out["cap"]["y"], delta=.05)
        light = .72 + .69 * .62   # flat ground: all the sky, and the soft sun
        for got, want in zip(out["drawn"], (90, 122, 80)): self.assertAlmostEqual(got, want * light, delta=1)
        self.assertEqual(out["flat"], round(130 * light))
        self.assertGreater(out["nw"], out["flat"])
        self.assertLess(out["se"], out["flat"])

    def test_pick_roundtrip_on_edges_and_corners(self):
        out = self.js("""() => {
          const o = grid(65,65,() => 200);
          start(o);
          const groups = {
            edge:[[0,32],[64,32],[32,0],[32,64]],
            corner:[[0,0],[64,0],[0,64],[64,64]],
            inner:[[1,32],[63,32],[32,1],[32,63]],
          };
          const results = {};
          for (const [name, points] of Object.entries(groups)) {
            const result = results[name] = {checked:0, missed:0, outsideHits:0};
            for (const zoom of [1,2,4]) for (const tilt of [12,34,62,85]) {
              for (let turn = 0; turn < 360; turn += 5) for (const [x,y] of points) {
                const look = v.look({x,y,turn,tilt,zoom}), p = v.at(x,y);
                const hit = p.out || p.hidden ? null : v.pick(p.x,p.y);
                result.checked++;
                if (!hit || Math.hypot(hit.x - x, hit.y - y) > .01) result.missed++;
                if (name !== 'inner') {
                  const outside = x === 0 || x === 64 ?
                    project(o, look, x === 0 ? -.1 : 64.1, y, 200) :
                    project(o, look, x, y === 0 ? -.1 : 64.1, 200);
                  if (v.pick(outside.x, outside.y)) result.outsideHits++;
                }
              }
            }
          }
          return results;
        }""")
        print("BOUNDARY_PICK", json.dumps(out), flush=True)
        for name, result in out.items():
            with self.subTest(name=name):
                self.assertEqual(result["checked"], 3456)
                self.assertEqual(result["outsideHits"], 0)
                self.assertEqual(result["missed"], 0, result)

    def test_pick_roundtrip_hidden_and_out(self):
        out = self.js("""() => {
          const o = grid(81,81,(x,y)=>y>=47&&y<=52 ? 30 : 730,{mx:55,my:55});
          start(o);
          const errors=[], hidden=[], outside=[];
          for (const turn of [0,32,180]) for (const tilt of [15,36,78]) {
            v.look({turn,tilt});
            for (let y=15;y<=65;y+=5) for (let x=22;x<=57;x+=6) {
              const p=v.at(x+.17,y+.27);
              if (p.out) {outside.push(p); continue;}
              const q=v.pick(p.x,p.y);
              if (p.hidden) hidden.push(q && Math.hypot(q.x-x-.17,q.y-y-.27) > 1);
              else errors.push(q ? Math.hypot(q.x-x-.17,q.y-y-.27) : 1e6);
            }
          }
          return {visible:errors.length, worst:Math.max(...errors),
            hidden:hidden.length,bad:hidden.filter(x=>!x).length,
            offscreen:v.pick(-1,200), outside:outside.length};
        }""")
        self.assertGreater(out["visible"], 100)
        self.assertLessEqual(out["worst"], 1, out)
        self.assertGreater(out["hidden"], 0)
        self.assertEqual(out["bad"], 0)
        self.assertIsNone(out["offscreen"])
        print("PICK", json.dumps(out), flush=True)

    def test_close_view_zoom_floor(self):
        floor = 3 * 10.34 / 40
        result = self.js("""floor => {
          const o = grid(41,41,()=>200,{minZoom:floor});
          const initial = start(o), low = v.look({zoom:.1});
          const p = v.at(20.75,21.25), hit = v.pick(p.x,p.y);
          const expected = project(o,{...low,zoom:floor},20.75,21.25,200);
          // The same ground offset on the wide grid at the transition.
          const wide = project({...o,mx:100*40/10.34,my:100*40/10.34},
              {...low,zoom:3},20+.75*10.34/40,20+1.25*10.34/40,200);
          const high = v.look({zoom:12}).zoom;
          v.look({zoom:1});
          c.dispatchEvent(new WheelEvent('wheel',{deltaY:500}));
          const wheel = v.look().zoom;
          v.look({zoom:.8});
          c.dispatchEvent(new KeyboardEvent('keydown',{key:'-'}));
          return {initial,low,high,p,hit,expected,wide,wheel,key:v.look().zoom};
        }""", floor)
        self.assertEqual((result["initial"]["zoom"], result["high"]), (1, 8))
        for zoom in (result["low"]["zoom"], result["wheel"], result["key"]):
            self.assertAlmostEqual(zoom, floor)
        for axis, value in (("x", 20.75), ("y", 21.25)):
            self.assertAlmostEqual(result["p"][axis], result["expected"][axis], delta=.01)
            self.assertAlmostEqual(result["p"][axis], result["wide"][axis], delta=.01)
            self.assertAlmostEqual(result["hit"][axis], value, delta=.01)
        self.js("() => v.look({zoom:1})")
        cdp = self.ctx.new_cdp_session(self.page)
        for kind, span in (("touchStart", 72), ("touchMove", 27), ("touchEnd", 0)):
            cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [
                dict(x=195 + i * span, y=230, id=i+2) for i in (-1, 1) if span]})
            self.js("() => ready()")
        self.assertAlmostEqual(self.js("() => v.look().zoom"), floor)

    def test_invalid_zoom_floors_use_default(self):
        bounds = self.js("""() => [0,-1,1.1,NaN,Infinity,'0.6',null,1].map(minZoom=>{
          if (window.v) {v.free(); c.replaceWith(c=c.cloneNode());}
          start(grid(9,9,()=>200,{minZoom}));
          return v.look({zoom:0}).zoom;
        })""")
        self.assertEqual(bounds, [1] * 8)

    def test_mouse_wheel_keyboard_and_look_limits(self):
        initial = self.js("() => start(grid(41,31))")
        self.page.mouse.move(195, 275)
        self.page.mouse.down()
        self.page.mouse.move(255, 315, steps=3)
        self.page.mouse.up()
        drag = self.js("() => v.look()")
        self.assertNotEqual(initial["turn"], drag["turn"])
        self.assertNotEqual(initial["tilt"], drag["tilt"])
        self.page.keyboard.down("Shift")
        self.page.mouse.down()
        self.page.mouse.move(280, 345)
        self.page.mouse.up()
        self.page.keyboard.up("Shift")
        pan = self.js("() => v.look()")
        self.assertNotEqual((pan["x"],pan["y"]), (drag["x"],drag["y"]))
        self.assertEqual((pan["turn"],pan["tilt"]), (drag["turn"],drag["tilt"]))
        self.page.mouse.wheel(0, -250)
        self.page.wait_for_function(f"() => (v.look().zoom > {drag['zoom']})")
        self.page.locator("canvas").focus()
        before = self.js("() => v.look()")
        self.page.keyboard.press("Shift+ArrowLeft")
        pan = self.js("() => v.look()")
        self.assertNotEqual(pan["x"], before["x"])
        self.assertEqual(pan["turn"], before["turn"])
        for key, name in (("ArrowLeft", "turn"), ("ArrowUp", "tilt"),
                          ("+", "zoom"), ("ArrowRight", "turn"),
                          ("ArrowDown", "tilt"), ("-", "zoom")):
            before = self.js("() => v.look()")
            self.page.keyboard.press(key)
            self.assertNotEqual(self.js("() => v.look()")[name], before[name], key)
        hi = self.js("() => v.look({tilt:120,zoom:30,x:-100,y:1000})")
        lo = self.js("() => v.look({tilt:-20,zoom:.2,x:1000,y:-100})")
        self.assertEqual([hi[k] for k in ("tilt","zoom","x","y")], [85,8,0,30])
        self.assertEqual([lo[k] for k in ("tilt","zoom","x","y")], [12,1,40,0])

    def test_touch_pinch_pan_rebase_and_cancel(self):
        self.js("() => start(grid(81,81))")
        cdp = self.ctx.new_cdp_session(self.page)

        def touch(kind, *coords):
            cdp.send("Input.dispatchTouchEvent", {
                "type": kind, "touchPoints": [dict(x=x, y=y, id=i) for i, x, y in coords]})
            self.js("() => ready()")
            return self.js("() => v.look()")

        initial = self.js("() => v.look()")
        self.assertEqual(touch("touchStart", (1,140,220)), initial)
        drag = touch("touchMove", (1,161,265))
        self.assertNotEqual(drag["tilt"], initial["tilt"])
        self.assertNotEqual(drag["turn"], initial["turn"])
        self.assertEqual(touch("touchStart", (1,161,265), (2,211,265)), drag)
        pinch = touch("touchMove", (1,129,265), (2,259,265))
        self.assertGreater(pinch["zoom"], drag["zoom"])
        self.assertNotEqual(pinch["x"], drag["x"])
        pan = touch("touchMove", (1,138,295), (2,268,295))
        self.assertAlmostEqual(pan["zoom"], pinch["zoom"], delta=.015)
        self.assertNotEqual(pan["y"], pinch["y"])
        self.assertEqual(touch("touchEnd", (2,268,295)), pan)
        after = touch("touchMove", (1,155,296))
        self.assertNotEqual(after["turn"], pan["turn"])
        self.assertEqual(after["zoom"], pan["zoom"])
        self.assertEqual(touch("touchCancel"), after)
        self.assertEqual(touch("touchStart", (3,335,328)), after)
        touch("touchEnd")
        self.js("() => v.look({zoom:1,x:40,y:40})")
        touch("touchStart", (4,115,205), (5,215,205))
        translated = touch("touchMove", (4,135,205), (5,235,205))
        self.assertAlmostEqual(translated["zoom"], 1, delta=.001)
        self.assertNotEqual(translated["x"], 40)
        touch("touchEnd")

    def test_draw_only_on_change_and_swap_skin_without_geometry(self):
        self.js(TRACK)
        out = self.js("""async () => {
          const o=grid(51,51);
          start(o);
          const initial=await inFrame(gl=>rgb(gl,v.at(25,25)));
          await ready();
          const count=()=>[frames,notes.draws.length,notes.scheduled];
          const a=count();
          await new Promise(r=>setTimeout(r,120));
          const idle=count();
          const l=v.look();
          v.look(l); v.size();
          await new Promise(r=>setTimeout(r,80));
          const unchanged=count();
          v.look({turn:59}); v.look({turn:60}); v.look({tilt:55});
          await ready();
          const moved=count();
          const before=v.at(25,25);
          const image=B.skin({...o,color:()=>[22,30,40]});
          v.skin(image);
          const changed=await inFrame(gl=>rgb(gl,v.at(25,25)));
          const color=count();
          image.data.fill(225);
          v.skin(image);
          const edited=await inFrame(gl=>rgb(gl,v.at(25,25)));
          return {initial,changed,a,idle,unchanged,moved,color,before,after:v.at(25,25),
            edited, editedCount:count(),
            text:document.body.innerText.trim(), canvas:document.querySelectorAll('canvas').length,
            canvasText:c.textContent, textDraws:notes.texts};
        }""")
        self.assertEqual(out["a"][:2], [1, 1])
        self.assertEqual(out["idle"], out["a"])
        self.assertEqual(out["unchanged"], out["a"])
        self.assertEqual(out["moved"][:2], [2, 2])
        self.assertEqual(out["color"][:2], [3, 3])
        self.assertEqual(out["editedCount"][:2], [4, 4])
        self.assertEqual(out["edited"], [225, 225, 225])
        self.assertNotEqual(out["initial"], out["changed"])
        self.assertEqual(out["before"], out["after"])
        self.assertEqual([out["text"], out["canvas"], out["canvasText"], out["textDraws"]],
                         ["", 1, "", 0])

    def test_context_restore_with_same_look_and_pixels(self):
        out = self.js("""async () => {
          const o=grid(81,81,(x,y)=>x*2+y*3+290);
          start(o);
          v.look({turn:178,tilt:62,zoom:1.8,x:37,y:39});
          v.skin(B.skin({...o,color:()=>[230,60,100]}));
          const at=v.at(37,39);
          const pixel=await inFrame(gl=>rgb(gl,at)), controls=v.look();
          const gl=c.getContext('webgl'), ext=gl.getExtension('WEBGL_lose_context');
          const event = name => new Promise(resolve=>c.addEventListener(name,resolve,{once:true}));
          const lost=event('webglcontextlost');
          ext.loseContext();
          const cancelled=(await lost).defaultPrevented;
          const count=frames;
          await ready();
          const stopped=frames===count;
          // The testing extension requires the simulator to declare the device available again.
          const restored=event('webglcontextrestored');
          ext.restoreContext();
          await restored;
          const nextPixel=await inFrame(gl=>rgb(gl,at));
          const after=v.look(), contextLost=gl.isContextLost(), frameAfter=frames-count;
          v.free();
          return {at, pixel, nextPixel, controls, after,
            frameAfter, cancelled, stopped, contextLost, released:gl.isContextLost()};
        }""")
        self.assertTrue(out["cancelled"] and out["stopped"])
        self.assertFalse(out["contextLost"])
        self.assertTrue(out["released"])
        self.assertEqual(out["frameAfter"], 1)
        self.assertEqual(out["after"], out["controls"])
        self.assertEqual(out["pixel"], out["nextPixel"])
        self.assertNotEqual(out["pixel"], [17, 29, 34])

    def test_free_thirty_resources_listeners_and_pending_draw(self):
        self.js(TRACK)
        out = self.js("""async () => {
          const o=grid(12,12), s=B.skin(o);
          const held=[];
          for (let i=0;i<30;i++) {
            const canvas=document.createElement('canvas');
            canvas.style.width='200px';canvas.style.height='150px';
            document.body.append(canvas);
            const instance=B.view(canvas,{...o,skin:s,onmove:()=>frames++});
            held.push(canvas);
            if (i%2) await ready();
            instance.free(); instance.free();
            instance.look({turn:90});
            await ready();
            canvas.remove();
          }
          const active=[...notes.adds.values()].reduce((n,m)=>n+[...m.values()].reduce((n,s)=>n+s.size,0),0);
          return {active,frames,contexts:notes.contexts.length,
            live:notes.contexts.filter(gl=>!gl.isContextLost()).length, lost:notes.lost,
            created:notes.created,deleted:notes.deleted,
            style:held.every(c=>c.style.touchAction===''&&!c.hasAttribute('tabindex'))};
        }""")
        self.assertEqual(out["frames"], 15)
        self.assertEqual(out["active"], 0, out)
        self.assertEqual(out["contexts"], 30)
        self.assertEqual(out["lost"], 30)
        self.assertEqual(out["live"], 0)
        self.assertEqual(out["created"], out["deleted"])
        self.assertGreater(out["created"], 0)
        self.assertTrue(out["style"])
        print("FREE", json.dumps(out), flush=True)

    def test_small_and_wide_at_dpr_three_and_resize(self):
        page, _, denied, errors = self.open_page(320, 400, 3)
        page.evaluate("() => start(grid(65,65))")
        for w, h in ((320,400),(844,300)):
            with self.subTest(w=w, h=h):
                page.set_viewport_size({"width":w, "height":h})
                out = page.evaluate("""async () => {
                  v.size();
                  return inFrame(gl=>{
                    const at=v.at(32,32), hit=v.pick(at.x,at.y);
                    return {pixels:rgb(gl,at), size:[c.width,c.height],at,hit,
                      error:gl.getError()};
                  });
                }""")
                self.assertEqual(out["size"], [w*3,h*3])
                self.assertNotEqual(out["pixels"], [17,29,34])
                self.assertFalse(out["at"]["out"] or out["at"]["hidden"])
                self.assertAlmostEqual(out["hit"]["x"],32,delta=.01)
                self.assertAlmostEqual(out["hit"]["y"],32,delta=.01)
                self.assertEqual(out["error"], 0)
        self.assertEqual(denied + errors, [])

    def test_no_slope_is_black_and_hollows_are_darker(self):
        out = self.js("""() => {
          const shade=(f,x=30)=>{const z=grid(61,61,f,{mx:8,my:8,color:()=>[200,200,200]});return B.skin(z).data[4*(30*61+x)];};
          const wall=[];
          for (const [a,b] of [[1,0],[-1,0],[0,1],[0,-1],[1,1],[-1,-1],[1,-1],[-1,1]]) wall.push(shade((x,y)=>2000+40*(a*(x-30)+b*(y-30))));
          return {wall, flat:shade(()=>900), pit:shade((x,y)=>900+90*Math.exp(-((x-30)**2+(y-30)**2)/40)), top:shade((x,y)=>900-90*Math.exp(-((x-30)**2+(y-30)**2)/40))};
        }""")
        self.assertGreater(min(out["wall"]), 45, out)   # five feet down for every three across, whichever way it faces
        self.assertLess(out["pit"], out["flat"] - 20, out)
        self.assertGreater(out["top"], out["flat"], out)

    def test_mesh_without_large_indices_keeps_its_old_budget(self):
        self.js(TRACK)
        n = self.js("""async () => {
          const ask=WebGLRenderingContext.prototype.getExtension;
          WebGLRenderingContext.prototype.getExtension=function(n) { return n === 'OES_element_index_uint' ? null : ask.call(this,n); };
          start(deepFixture()); await ready();
          return notes.draws.reduce((a,b)=>a+b,0);
        }""")
        self.assertTrue(100000 < n <= 130000, n)

    def test_mesh_budget_and_full_resolution_texture(self):
        self.js(TRACK)
        out = self.js("""async () => {
          const o=deepFixture();
          const original=o.color;
          let count=0;
          o.color=(...args)=>{count++;return original(...args);};
          start(o);
          await ready();
          const gl=c.getContext('webgl');
          return {count, triangles:notes.draws.reduce((a,b)=>a+b,0), uploads:notes.uploads,
            error:gl.getError()};
        }""")
        self.assertEqual(out["error"], 0)
        self.assertGreater(out["triangles"], 100000)
        self.assertLessEqual(out["triangles"], 1000000)   # as many squares as the closer look has
        self.assertEqual(out["triangles"] % 2, 0)
        self.assertIn([768,768,768*768*4], out["uploads"])
        # On this fixture, at least one third of the samples are above water.
        self.assertGreater(out["count"], 250000)
        print("MESH", json.dumps(out), flush=True)

    def test_performance_and_three_synthetic_views(self):
        startup = """async () => {
          const fixture=deepFixture();
          window.turnTimes=[];
          window.frameRequest=window.requestAnimationFrame;
          window.requestAnimationFrame=fn=>frameRequest.call(window,t=>{
            const begin=performance.now(); fn(t); turnTimes.push(performance.now()-begin);
          });
          let firstFrame=true;
          return new Promise(resolve=>{
            const begin=performance.now();
            const surface=B.skin(fixture);
            window.v=B.view(c,{...fixture,skin:surface,onmove:()=>{
              if (!firstFrame) return;
              firstFrame=false;
              const gl=c.getContext('webgl');
              const color=rgb(gl,v.at(385,385));
              resolve({ms:performance.now()-begin,color});
            }});
          });
        }"""
        first = []
        extra_guards = []
        for attempt in range(3):
            if attempt == 0:
                page, ctx = self.page, self.ctx
            else:
                page, ctx, denied, errors = self.open_page()
                extra_guards.append((denied, errors))
            cdp = ctx.new_cdp_session(page)
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
            first.append(page.evaluate(startup))
            if attempt < 2:
                page.evaluate("() => v.free()")

        times = page.evaluate("""async () => {
          const times=[];
          for(let i=0;i<36;i++) {
            const begin=performance.now();
            v.look({turn:32+i*7});
            const look=performance.now()-begin;
            await new Promise(r=>frameRequest.call(window,r));
            times.push(look+turnTimes.at(-1));
          }
          v.look({turn:30,tilt:34,zoom:1,x:383.5,y:383.5});
          return times;
        }""")
        best, middle = min(t["ms"] for t in first), median(times)
        print("PERF_4X", json.dumps(dict(first=first,times=times,best=best,median=middle)), flush=True)
        for t in first:
            self.assertNotEqual(t["color"],[17,29,34])
        self.assertEqual(len(times), 36)
        self.assertLess(best, 1000, first)
        self.assertLess(middle, 6, times)
        # The speed is judged. The pictures are taken at normal speed: on Dec 29, 2026 the browser stalled
        # on one for 5 seconds while it was still slowed down, and the numbers above were never seen.
        cdp.send("Emulation.setCPUThrottlingRate", {"rate": 1})
        page.evaluate("() => ready()")
        shots = os.environ.get("BOTTOM3D_SHOTS")
        for name, look in (("opening", {}), ("south", {"turn":180}),
                           ("zoomed", {"turn":30,"zoom":2.35,"x":365,"y":463})):
            page.evaluate("l => { v.look(l); return ready(); }", look)
            path = None
            if shots:
                Path(shots).mkdir(parents=True, exist_ok=True)
                path = str(Path(shots) / f"{name}.png")
            png = picture(page, path=path, animations="disabled")
            self.assertEqual(struct.unpack(">II", png[16:24]), (390,633))
        for denied, errors in extra_guards:
            self.assertEqual(denied + errors, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
