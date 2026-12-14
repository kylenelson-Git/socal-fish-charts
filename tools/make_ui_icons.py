"""The app's printmaker icons in web/icons/ui/: one-color masks (WebP, transparent background, square) made from the owner's
Gemini cut-outs (plans/gemini-theme/icons/cut/, navy ink on transparent; the choices are in plans/gemini-theme/icons/choices.md).
The app never shows these files as pictures: CSS uses each one as a mask over the text color (web/home.css, ".ic"), so one file
follows every look (Day ink, Night bone, Bright sun near-black, Night vision red) and a selected button's light ink.
Each icon is written at 48 and 96 px (48 for 1x screens and small chips, 96 for phones at 2x and 3x); the rod also as a large
illustration (rod-400, for Log a catch and the empty Log book). Only the alpha matters; the color channels are the ink, so the
files look right when opened.
It also writes the icon rules into web/home.css (between the ICONS:BEGIN and ICONS:END lines): one ".ic-<name>" rule per icon, the
printmaker ones pointing at these files (48 px for 1x screens, 96 px for 2x and up), and the Lucide line icons (lucide-static, ISC, the
same set the Log book uses; credited in licenses.html) as small SVG masks written into the rule, for the emoji Kyle's set doesn't cover.
    python3 tools/make_ui_icons.py --cut <folder of cut-outs> --fish <folder with yellowtail-silhouette.png> --lucide <lucide-static/icons>
The names in ICONS and LUCIDE are the ones the app uses (class "ic ic-<name>"); tools/test_icons.py checks files, rules and tool agree.
"""
import argparse, io, re, sys, urllib.parse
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
    'bait': 'bait.png',   # Kyle's Gemini bait boat (Dec 14), lines already thickened for map size; the bait barge marks
}
SMALL = {'fishing': 'fishing-small.png'}   # the icon sizes use a slightly thickened copy of the same drawing (choices.md, 10:00 PM); the large drawing (rod-400) the original
SIZES = (48, 96)
BIG = {'rod': ('fishing.png', 400)}
# the rest: app name -> Lucide icon (lucide-static 1.91.0)
LUCIDE = {
    'alert': 'triangle-alert', 'ban': 'ban', 'stop': 'octagon-x', 'lock': 'lock', 'share': 'share', 'import': 'import', 'folder': 'folder-open',
    'plus': 'plus', 'minus': 'minus', 'help': 'circle-help', 'hand': 'hand', 'live': 'radio', 'ruler': 'ruler', 'sparkles': 'sparkles', 'save': 'save',
    'shell': 'shell', 'palette': 'palette', 'hash': 'hash', 'house': 'house', 'keep': 'pin', 'eye': 'eye', 'bug': 'bug', 'idea': 'lightbulb',
    'thumbs': 'thumbs-up', 'friends': 'handshake', 'download': 'download', 'calendar': 'calendar', 'leaf': 'leaf', 'storm': 'tornado', 'flag': 'flag',
    'target': 'target', 'ok': 'circle-check', 'todo': 'square', 'crown': 'crown', 'mute': 'bell-off', 'mail': 'mail', 'user': 'user', 'hourglass': 'hourglass',
    'play': 'play', 'pause': 'pause', 'fog': 'cloud-fog', 'rain': 'umbrella', 'zap': 'zap', 'nobite': 'bed', 'rules': 'clipboard-list', 'buoy': 'life-buoy',
    'tidy': 'brush-cleaning', 'signal': 'signal', 'phone': 'smartphone', 'book': 'notebook', 'search': 'search', 'files': 'folder', 'scroll': 'scroll-text',
    'tag': 'tag', 'island': 'tree-palm', 'timer': 'timer', 'sunrise': 'sunrise', 'moon': 'moon', 'waves': 'waves', 'rock': 'mountain', 'go': 'navigation',
    'moon-new': 'circle-dashed', 'moon-half': 'contrast', 'moon-full': 'circle', 'fish': 'fish',
}
BEGIN, END = '/* ICONS:BEGIN (written by tools/make_ui_icons.py: do not edit by hand) */', '/* ICONS:END */'


def lucide_url(folder, name):
    svg = (folder / f'{name}.svg').read_text()
    body = re.sub(r'\s+', ' ', ''.join(re.findall(r'<(?:path|circle|rect|line|polyline|polygon|ellipse)\b[^>]*/>', svg)))
    body = re.sub(r'\s*/>', '/>', body)
    full = f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23000' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{body.replace(chr(34), chr(39))}</svg>"
    return 'url("data:image/svg+xml,' + full.replace('<', '%3C').replace('>', '%3E').replace('#', '%23').replace('%2523', '%23') + '")'


def css_block(lucide):
    out = [BEGIN, '/* Kyle\'s printmaker icons (icons/ui, masks: 48 px on 1x screens, 96 px on 2x and up) */']
    for n in ICONS:
        out.append(f'.ic-{n} {{ --icx: -webkit-image-set(url(icons/ui/{n}-48.webp) 1x, url(icons/ui/{n}-96.webp) 2x); }}')
    for n, (src, side) in BIG.items():
        out.append(f'.ic-{n} {{ --icx: url(icons/ui/{n}-{side}.webp); }}')
    out.append('/* Lucide line icons (lucide-static 1.91.0, ISC; licenses.html) for everything else */')
    for n, f in LUCIDE.items():
        out.append(f'.ic-{n} {{ --icx: {lucide_url(lucide, f)}; }}')
    out.append(END)
    return '\n'.join(out)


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
    ap.add_argument('--lucide', required=True, type=Path)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for name, src in ICONS.items():
        for side in SIZES:
            data = webp(load(a.cut, a.fish, SMALL.get(name, src)), side, thicken=side == 48 and name not in SMALL)
            (OUT / f'{name}-{side}.webp').write_bytes(data); total += len(data)
    for name, (src, side) in BIG.items():
        data = webp(load(a.cut, a.fish, src), side); (OUT / f'{name}-{side}.webp').write_bytes(data); total += len(data)
    print(f'{len(list(OUT.glob("*.webp")))} files, {total / 1024:.1f} KB in {OUT.relative_to(ROOT)}')
    css = (ROOT / 'web/home.css').read_text(); block = css_block(a.lucide)
    if BEGIN not in css: sys.exit('web/home.css has no ICONS:BEGIN line: add the icon section first')
    css = css[:css.index(BEGIN)] + block + css[css.index(END) + len(END):]
    (ROOT / 'web/home.css').write_text(css); print(f'web/home.css: {len(ICONS) + len(BIG) + len(LUCIDE)} icon rules, {len(block) / 1024:.1f} KB')
    return 0


if __name__ == '__main__':
    sys.exit(main())
