"""Since Dec 12 the master, mobile/assets/icon-1024.png, is the Pelagic SD icon, drawn by the new build's tools/make_icons.py
(kylenelson-Git/scb). Older note: builds the iPhone app's icon (1024 px, no transparency, as the App Store requires), its launch screen and the website's icons
from web/icons/icon-512.png. Once mobile/assets/icon-1024.png exists it is the master: later runs only redo the launch screen and
the website's icons from it (add --retrace to trace again).

The 512 px icon is traced rather than stretched: each color (background, the four depth rings, the pink temperature break and its
white edge) becomes a soft mask, small gaps are closed, and the masks are enlarged 8x before being drawn and shrunk to 1024, so the
edges come out sharp instead of blurry.   python3 tools/make_app_icons.py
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
    # launch screen: the icon as a rounded square on the icon's own near-black (Pelagic, Dec 12: the app opens on the dark Home),
    # sized for iOS's aspect-fill crop of a square image
    S, s = 2732, 640
    sp = Image.new('RGB', (S, S), icon.getpixel((4, 4)))
    mask = Image.new('L', (s * 4, s * 4), 0); ImageDraw.Draw(mask).rounded_rectangle((0, 0, s * 4 - 1, s * 4 - 1), radius=int(s * 4 * .2237), fill=255)
    sp.paste(icon.resize((s, s), Image.LANCZOS), ((S - s) // 2, (S - s) // 2), mask.resize((s, s), Image.LANCZOS))
    sp.save(OUT / 'splash-2732.png', optimize=True)
    # the website's icons too, from the same sharp drawing (home-screen and browser icons)
    for name, px in (('apple-touch-icon', 180), ('icon-192', 192), ('icon-512', 512)):
        icon.resize((px, px), Image.LANCZOS).save(ROOT / f'web/icons/{name}.png', optimize=True)
    print('wrote', OUT / 'splash-2732.png', 'and web/icons/ from', OUT / 'icon-1024.png')

if __name__ == '__main__':
    main()
