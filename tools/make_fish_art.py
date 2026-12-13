"""The fish drawings in web/fish/: two small WebP files per fish (longer side 96 px and 360 px, transparent background), made from
the cut-outs of the owner's drawings. Which fish get a file is read from web/fish.js (its ART table: name -> file name), so the
app and this folder can't drift apart. For each fish an original wins over a stand-in:
  originals:  <originals>/<slug>-1200.png (or <slug>.png), the cut-outs of the owner's single-fish originals
  stand-ins:  <standins>/<file>.png, earlier cut-outs from the printed sheets, for fish with no original yet (STANDIN below)
Set aside on purpose: SKIP (never used, even if a file is there). Rebuild after more originals arrive:
    python3 tools/make_fish_art.py --originals <folder of original cut-outs> --standins <folder of sheet cut-outs>
The plain fish (web/fish/fish.svg, the fallback for a fish with no drawing) is drawn by hand and is not made here.
It also writes the service worker's FISH line (web/sw.js), so every drawing works offline.
"""
import argparse, io, json, re, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'web/fish'
SIZES = (96, 360)
SKIP = {'flatfish-dark'}   # the owner set it aside (Dec 13)
# fish with no original yet: the sheet cut-out that stands in (the right-hand, "polished" version where a sheet had two)
STANDIN = {'yellowfin-tuna': 'yellowfin-tuna-polished', 'skipjack': 'skipjack', 'albacore': 'albacore', 'dorado': 'dorado-polished',
           'striped-marlin': 'striped-marlin', 'swordfish': 'swordfish', 'opah': 'opah', 'wahoo': 'wahoo', 'chinook-salmon': 'chinook-salmon',
           'coho-salmon': 'coho-salmon', 'spiny-lobster': 'spiny-lobster', 'bonefish': 'bonefish', 'striped-bass': 'striped-bass',
           'mackerel': 'mackerel', 'sardine': 'sardine', 'squid': 'squid'}


def slugs_in_app():
    src = (ROOT / 'web/fish.js').read_text()
    block = src[src.index('const ART = {'):src.index('};', src.index('const ART = {'))]
    return sorted(set(re.findall(r":\s*'([a-z0-9-]+)'", block)))


def webp(im, side):
    w, h = im.size; k = side / max(w, h)
    small = im.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
    b = io.BytesIO(); small.save(b, 'WEBP', quality=82, alpha_quality=90, method=6); return b.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--originals', required=True, type=Path)
    ap.add_argument('--standins', required=True, type=Path)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    made, missing, total = {}, [], 0
    for slug in slugs_in_app():
        if slug in SKIP:
            continue
        src = next((p for p in (a.originals / f'{slug}-1200.png', a.originals / f'{slug}.png') if p.is_file()), None)
        kind = 'original'
        if not src and slug in STANDIN and (a.standins / f'{STANDIN[slug]}.png').is_file():
            src, kind = a.standins / f'{STANDIN[slug]}.png', 'stand-in'
        if not src:
            missing.append(slug); continue
        im = Image.open(src).convert('RGBA')
        for side in SIZES:
            data = webp(im, side); (OUT / f'{slug}-{side}.webp').write_bytes(data); total += len(data)
        made[slug] = kind
    for f in OUT.glob('*.webp'):   # a fish no longer in the app's table leaves no file behind
        if f.stem.rsplit('-', 1)[0] not in made:
            f.unlink()
    total += (OUT / 'fish.svg').stat().st_size if (OUT / 'fish.svg').is_file() else 0
    # the service worker keeps every drawing for offline use: its FISH line lists exactly the files in web/fish/
    sw = ROOT / 'web/sw.js'; text = sw.read_text()
    names = sorted(f.name for f in OUT.iterdir() if f.suffix in ('.webp', '.svg'))
    line = 'const FISH = [' + ', '.join(f"'fish/{n}'" for n in names) + '];   // the fish drawings, kept for offline use; this line is written by tools/make_fish_art.py'
    text, n = re.subn(r'^const FISH = \[.*$', lambda m: line, text, count=1, flags=re.M)
    if n != 1:
        sys.exit('web/sw.js has no "const FISH = [...]" line to write')
    sw.write_text(text)
    print(json.dumps({'originals': sorted(k for k, v in made.items() if v == 'original'), 'stand_ins': sorted(k for k, v in made.items() if v == 'stand-in'),
                      'bytes': total}, indent=1))
    if missing:
        print('NO SOURCE for', ', '.join(missing), '(web/fish.js names them: add a cut-out or take them out of ART)', file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
