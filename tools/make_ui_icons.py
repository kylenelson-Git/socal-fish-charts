"""The app's printmaker icons in web/icons/ui/: one-color masks (WebP, transparent background, square) made from the owner's
Gemini cut-outs (plans/gemini-theme/icons/cut/, navy ink on transparent; the choices are in plans/gemini-theme/icons/choices.md).
The app never shows these files as pictures: CSS uses each one as a mask over the text color (web/home.css, ".ic"), so one file
follows every look (Day ink, Night bone, Bright sun near-black, Night vision red) and a selected button's light ink.
Each icon is written at 48 and 96 px (48 for 1x screens and small chips, 96 for phones at 2x and 3x); the rod also as a large
illustration (rod-400, for Log a catch and the empty Log book). Only the alpha matters; the color channels are the ink, so the
files look right when opened.
    python3 tools/make_ui_icons.py --cut <folder of cut-outs> --fish <folder with yellowtail-silhouette.png>
Which icons exist is read from ICONS below and must match web/home.css's ".ic-<name>" rules (tools/test_icons.py checks both ways).
"""
import argparse, io, sys
from pathlib import Path
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'web/icons/ui'
INK = (18, 30, 50)
# app name -> cut-out file (choices.md, latest lines win)
ICONS = {
    'chart': 'chart-2.png', 'bottom': 'bottom-2.png', 'satellite': 'satellite.png', 'temps': 'temps.png', 'wind': 'wind-2.png', 'water': 'water.png',
    'layers': 'layers.png', 'locate': 'locate.png', 'more': 'more.png', 'mark': 'pin.png', 'catch': 'fish:yellowtail-silhouette.png',
    'settings': 's3-settings.png', 'groups': 'groups.png', 'chat': 's3-chat.png', 'alerts': 's3-alerts.png', 'tripplan': 's3-tripplan.png',
    'spot': 's3-spot.png', 'fishing': 'fishing.png', 'hotbite': 's3-hotbite.png', 'boat': 'boat.png', 'tide': 's3-tide.png', 'sun': 's3-sun.png',
    'camera': 's3-camera.png',
}
SMALL = {'fishing': 'fishing-small.png'}   # the small sizes use a slightly thickened copy of the same drawing (choices.md, 10:00 PM)
SIZES = (48, 96)
BIG = {'rod': ('fishing.png', 400)}


def square(a):
    """the alpha, trimmed to the drawing and centered on a square with a 2% margin"""
    a = a.crop(a.getbbox())
    w, h = a.size; s = round(max(w, h) * 1.04)
    sq = Image.new('L', (s, s), 0); sq.paste(a, ((s - w) // 2, (s - h) // 2)); return sq


def webp(alpha, side, thicken=False):
    a = alpha
    if thicken:   # 48 px: keep the finest lines from vanishing (one pass of a 3 px max filter at 4x the size, then down)
        a = a.resize((side * 4, side * 4), Image.LANCZOS).filter(ImageFilter.MaxFilter(3))
    a = a.resize((side, side), Image.LANCZOS)
    im = Image.new('RGBA', (side, side), INK + (0,)); im.putalpha(a)
    b = io.BytesIO(); im.save(b, 'WEBP', lossless=True, method=6, exact=False); return b.getvalue()


def load(cut, fish, name):
    p = fish / name[5:] if name.startswith('fish:') else cut / name
    im = Image.open(p).convert('RGBA'); return square(im.getchannel('A'))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--cut', required=True, type=Path)
    ap.add_argument('--fish', required=True, type=Path)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for name, src in ICONS.items():
        for side in SIZES:
            data = webp(load(a.cut, a.fish, SMALL.get(name, src) if side == 48 else src), side, thicken=side == 48 and name not in SMALL)
            (OUT / f'{name}-{side}.webp').write_bytes(data); total += len(data)
    for name, (src, side) in BIG.items():
        data = webp(load(a.cut, a.fish, src), side); (OUT / f'{name}-{side}.webp').write_bytes(data); total += len(data)
    print(f'{len(list(OUT.glob("*.webp")))} files, {total / 1024:.1f} KB in {OUT.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
