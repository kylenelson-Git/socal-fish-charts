"""The app's icons, all from one master: mobile/assets/icon-1024.png (since v0.35.0 the printmaker stack, "fit B": the drawn border
off, on paper color 247,243,232; RGB with no transparency, as the App Store requires). To change the icon, replace that file and run
    python3 tools/make_app_icons.py
It redoes the launch screen (mobile/assets/splash-2732.png), the website's icon-512, icon-192 and apple-touch-icon, the Android
maskable icon (the art at 0.9 on the same paper, so the whole stack sits inside the safe circle) and the browser tab icon (tab-32.png).
Older note: before Dec 12 the master was traced from web/icons/icon-512.png (the old navy rings icon); --retrace still does that.
"""
import sys
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / 'web/icons/icon-512.png', ROOT / 'mobile/assets'
BG = np.array([11, 34, 57.]); PINK = np.array([255, 61, 154.]); WHITE = np.array([255, 255, 255.])
RINGS = [np.array(c, float) for c in ((60, 95, 130), (90, 123, 155), (120, 151, 180), (150, 179, 205))]
UP = 8   # 512 -> 4096 working size

def soft(mask):   # closes the 1-2 px ticks along the strokes, then enlarges smoothly and thresholds at the half-way line
    im = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8))
    im = im.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    big = im.resize((im.width * UP, im.height * UP), Image.BICUBIC)
    return np.asarray(big) >= 128

def main():
    if (OUT / 'icon-1024.png').exists() and '--retrace' not in sys.argv:   # the traced master already exists: keep it (re-tracing drifts a hair)
        return finish(Image.open(OUT / 'icon-1024.png').convert('RGB'))
    px = np.asarray(Image.open(SRC).convert('RGB'), float); H, W, _ = px.shape
    d = px - BG
    layers, ring_off = [], np.full((H, W), np.inf)
    for c in RINGS:   # share of ring color along the background-to-ring line, and how far the pixel sits off that line
        v = c - BG; a = (d @ v) / (v @ v)
        off = np.linalg.norm(d - a[..., None] * v, axis=-1)
        off = np.where((a > .12) & (a < 1.3), off, np.inf)
        layers.append((c, a, off)); ring_off = np.minimum(ring_off, off)
    M = np.stack([PINK - BG, WHITE - BG], axis=1)                     # pink and white weights for the line and its edge
    ab, *_ = np.linalg.lstsq(M, d.reshape(-1, 3).T, rcond=None); ab = ab.T.reshape(H, W, 2)
    res = np.linalg.norm(d - ab @ M.T, axis=-1)
    line = (res < 30) & (res + 3 < ring_off)                           # the light inner ring is close to "pale pink-white", so it must lose to the ring test
    a, b = np.where(line, ab[..., 0], 0), np.where(line, ab[..., 1], 0)
    layers = [(c, np.where((off < 18) & (off <= ring_off) & ~line, ar, 0)) for c, ar, off in layers]
    big = np.empty((H * UP, W * UP, 3), np.uint8); big[:] = BG.astype(np.uint8)
    for c, m in layers: big[soft(m)] = c.astype(np.uint8)
    big[soft(a + b)] = WHITE.astype(np.uint8)
    big[soft(a)] = PINK.astype(np.uint8)
    icon = Image.fromarray(big).resize((1024, 1024), Image.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    icon.save(OUT / 'icon-1024.png', optimize=True)
    finish(icon)

def finish(icon):
    paper = icon.getpixel((4, 4))   # the icon's own background: the launch screen and the maskable icon use the same color
    # launch screen: the icon as a rounded square, centred on the icon's paper (v0.35.0: the printmaker look opens on paper too),
    # sized for iOS's aspect-fill crop of a square image
    S, s = 2732, 640
    sp = Image.new('RGB', (S, S), paper)
    mask = Image.new('L', (s * 4, s * 4), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, s * 4 - 1, s * 4 - 1), radius=int(s * 4 * .2237), fill=255)
    sp.paste(icon.resize((s, s), Image.LANCZOS), ((S - s) // 2, (S - s) // 2), mask.resize((s, s), Image.LANCZOS))
    sp.save(OUT / 'splash-2732.png', optimize=True)
    # the website's icons too, from the same drawing (home-screen and browser icons)
    # (stored as 128-color PNGs: the four inks and their print texture need no more, and the files come out about half the size)
    web = lambda im, name: im.quantize(128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE).save(ROOT / f'web/icons/{name}.png', optimize=True)
    for name, px in (('apple-touch-icon', 180), ('icon-192', 192), ('icon-512', 512), ('tab-32', 32)):
        web(icon.resize((px, px), Image.LANCZOS), name)
    # Android's maskable icon: it may be cut to a circle of 80% of its width, so the art is scaled to 0.9 on the same paper
    # (the stack's farthest corner then sits at about 77% of the half-width, inside the circle)
    k = round(1024 * .9); mk = Image.new('RGB', (1024, 1024), paper)
    mk.paste(icon.resize((k, k), Image.LANCZOS), ((1024 - k) // 2, (1024 - k) // 2))
    web(mk.resize((512, 512), Image.LANCZOS), 'maskable-512')
    print('wrote', OUT / 'splash-2732.png', 'and web/icons/ from', OUT / 'icon-1024.png')

if __name__ == '__main__':
    main()
