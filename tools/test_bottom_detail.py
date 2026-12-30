"""Offline close-survey colors, lighting and real WebGL draws on invented terrain."""
from contextlib import ExitStack
from io import BytesIO
from pathlib import Path
import unittest

from PIL import Image
from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / "web"

SETUP = """() => {
  window.grid = (n, sample) => ({
    detail: true, w: n, h: n, mx: 4, my: 4,
    d: Float32Array.from({length: n*n}, (_, i) => sample(i%n, Math.floor(i/n)))
  });
  const data = {
    depth: {
      range: [30, 3000], ramp: 'linear-gradient(90deg, red, blue)',
      color: ft => {
        const t = Math.log(ft / 30) / Math.log(100);
        return [200 - 160*t, 120, 30 + 160*t];
      }
    },
    temp: {day: 'Jan 1', range: [50, 70], ramp: 'linear-gradient(90deg, green, yellow)',
      sample: () => 60, color: () => [100, 140, 160]}
  };
  const layer = SFCBottomLayer.create({terrain: SFCBottom3D, data,
    signal: new AbortController().signal, toLatLng: (_, x, y) => ({lat:y, lng:x})});
  window.paint = (g, mode='depth', doubt=[]) => layer.paint(g, {doubt}, mode);
  window.rgba = (image, x, y) => {
    const p = 4*(image.width*y+x);
    return Array.from(image.data.slice(p, p+4));
  };
}"""


class Detail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        pw = stack.enter_context(sync_playwright())
        browser = pw.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader", "--disable-background-networking",
            "--host-resolver-rules=MAP * ~NOTFOUND"])
        stack.callback(browser.close)
        cls.page = browser.new_page()
        cls.page.route("**/*", lambda route: route.abort())
        cls.page.set_content('<div id="key" style="width:601px;height:8px"></div>')
        for file in ("depth.js", "relief.js", "bottom3d.js", "bottomlayer.js"):
            cls.page.add_script_tag(path=WEB / file)
        cls.page.evaluate(SETUP)

    def test_key_matches_paint_and_returns_to_wide(self):
        key, rgb, before, after, temp = self.page.evaluate("""() => {
          const g = grid(240, x => [100, 150, 200][Math.floor(x/80)]);
          const wide = {...g, detail: false};
          const before = paint(wide).key;
          const {key, image} = paint(g);
          document.querySelector('#key').style.background = key.ramp;
          const water = paint(g, 'temp'), old = paint(wide, 'temp');
          return [key, [40,120,200].map(x => rgba(image, x, 40).slice(0,3)), before,
            paint(wide).key, JSON.stringify(water.key) === JSON.stringify(old.key) &&
              water.image.data.every((v, i) => v === old.image.data[i])];
        }""")
        self.assertEqual((key['low'], key['high']), ('100', '200+ ft'))
        self.assertEqual((before['low'], before['high']), ('30', '3,000 ft'))
        self.assertEqual(before, after)
        self.assertTrue(temp)
        self.assertGreater(rgb[0][0] - rgb[2][0], 120)
        ramp = Image.open(BytesIO(self.page.locator('#key').screenshot()))
        for x, pixel in zip((0, 300, 600), rgb):
            # Only the light on flat ground separates key and paint: all the sky, and the soft sun.
            for swatch, channel in zip(ramp.getpixel((x, 4)), pixel):
                self.assertAlmostEqual(channel, min(255, swatch * (.72 + .69 * .62)), delta=2)

    def test_flat_shallow_sand_land_gap_and_stripes(self):
        key, land, gap, stripe, same = self.page.evaluate("""() => {
          const g = grid(60, x => x < 10 ? -150 : x < 20 ? NaN : x < 40 ? 8 : 5000);
          const {key, image} = paint(g, 'depth', [[40, -1, 70, 70]]);
          return [key, rgba(image, 4, 5), rgba(image, 14, 5), rgba(image, 45, 5),
            JSON.stringify(key) === JSON.stringify(paint(grid(60, () => 8)).key)];
        }""")
        self.assertEqual((key['low'], key['high']), ('0', '60+ ft'))
        self.assertTrue(same)
        self.assertEqual(land, [129, 140, 106, 255])
        self.assertEqual(gap, [0, 0, 0, 0])
        self.assertEqual(stripe, [147, 147, 147, 255])

    def test_light_lifts_rock_without_rings_or_gap_ridges(self):
        gain, rings, edge, changed = self.page.evaluate("""() => {
          const ft = 3.28084, color = () => [120, 120, 120];
          const light = (g, detail) => SFCBottom3D.skin({...g, detail, color});
          const rock = grid(60, (x, y) => (x >= 30 && x < 32 && y >= 30 && y < 32 ? 27 : 30)*ft);
          const orig = rock.d.slice(), sharp = light(rock, true);
          const n = SFCDepth.M;
          const steps = Int16Array.from({length:n*n}, (_, i) =>
            -120 - Math.floor(Math.hypot(i%n-129, Math.floor(i/n)-129)/18));
          const smooth = SFCRelief.dequant(steps, 6);
          const sand = grid(n, (x, y) => -smooth[y*n+x]*ft/4);
          const b = light(sand, true);
          const hole = grid(60, x => x < 30 ? 100+x : x < 32 ? NaN : 300+x);
          const c = light(hole, true), d = light(hole, false);
          return [rgba(sharp,30,30)[0] - rgba(sharp,50,50)[0],
            b.data.some((v,i) => i%4 !== 3 && v !== b.data[0]), c.data.some((v,i) => v !== d.data[i]),
            rock.d.some((v,i) => v !== orig[i])];
        }""")
        self.assertGreater(gain, 5)
        self.assertFalse(rings)
        self.assertFalse(edge)
        self.assertFalse(changed)

    def test_native_rock_and_16_bit_fallback(self):
        native, fallback, wide = self.page.evaluate("""async () => {
          async function draw(detail, extension) {
            const n = 520;
            const g = grid(n, (x,y) => (x >= 260 && x < 262 && y >= 260 && y < 262 ? 27 : 30)*3.28084);
            g.detail = detail;
            const canvas = document.body.appendChild(document.createElement('canvas'));
            const gl = canvas.getContext('webgl');
            const ext = gl.getExtension.bind(gl), draw = gl.drawElements.bind(gl);
            const upload = gl.bufferData.bind(gl);
            let asked = false, count, bits, rise;
            gl.getExtension = name => {
              if (name === 'OES_element_index_uint') {
                asked = true;
                if (!extension) return null;
              }
              return ext(name);
            };
            gl.bufferData = (target, values, usage) => {
              if (target === gl.ARRAY_BUFFER && values.length === n*n*3)
                rise = values[3*(260*n+260)+2] - values[2];
              upload(target, values, usage);
            };
            gl.drawElements = (mode, size, type, offset) => {
              count = size/6;
              bits = type === gl.UNSIGNED_INT ? 32 : 16;
              draw(mode, size, type, offset);
            };
            const view = SFCBottom3D.view(canvas, {...g, centerDepth:true, skin:paint(g).image});
            await new Promise(requestAnimationFrame);
            const result = {asked, count, bits, rise, error:gl.getError()};
            view.free();
            canvas.remove();
            return result;
          }
          return [await draw(true,true), await draw(true,false), await draw(false,true)];
        }""")
        self.assertTrue(native['asked'] and fallback['asked'])
        self.assertTrue(wide['asked'])
        self.assertEqual((native['bits'], native['count']), (32, 519**2))
        self.assertAlmostEqual(native['rise'], 12, places=3)   # three meters, stretched four times
        self.assertEqual(fallback['bits'], 16)
        self.assertEqual((wide['bits'], wide['count']), (32, 519**2))   # every view draws all its depths, up to half a million squares
        self.assertTrue(0 < fallback['count'] <= 65000)
        self.assertEqual([d['error'] for d in (native, fallback, wide)], [0, 0, 0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
