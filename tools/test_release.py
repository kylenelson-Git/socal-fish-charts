"""Release checks read from the files themselves (no browser), so the gate holds every release to them (v0.35.0):
  - What's new (NEWS in web/app.js) lists each version once, newest first, and the first is the app's own VERSION
    (moved here from test_v130.py, which the gate doesn't run);
  - the icons: every icon index.html and the manifest name exists, at the size it claims; the browser tab icon is PNG (the old
    icons/icon.svg is gone everywhere); the maskable icon keeps the whole stack inside Android's safe circle, on the icon's paper;
    the manifest's and the iPhone shell's colors are the printmaker Night surface #0E1519 (Kyle, Dec 13: the navy strips went);
  - the service worker's file list: every file in it exists (one missing file fails the whole offline install).
    python3 tools/test_release.py"""
import json, os, re, sys
from PIL import Image

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WEB = os.path.join(ROOT, 'web')
passes, fails = 0, []
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")
read = lambda p: open(os.path.join(WEB, p), encoding='utf-8').read()

def news_versions(s):
    """VERSION and the version of every NEWS entry, in order, read from app.js as served, plain or minified (each entry is ['x.y.z', [lines]])."""
    k = re.search(r"const NEWS\s*=\s*\[", s).end() - 1; depth, prev, vs = 0, "", []   # as written or minified (the gate runs both)
    while True:
        c = s[k]
        if c in "'\"`":   # a string: skip it; the first item of an entry (one level in, right after its "[") is the version
            j = k + 1
            while s[j] != c: j += 2 if s[j] == "\\" else 1
            if depth == 2 and prev == "[": vs.append(s[k + 1:j])
            k, prev = j + 1, c; continue
        if c == "[": depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0: break
        if not c.isspace(): prev = c
        k += 1
    return {"version": re.search(r"""\bVERSION\s*=\s*['"]([\d.]+)['"]""", s).group(1), "news": vs}

# ---- What's new
app = read('app.js')
nv = news_versions(app); vn = lambda v: tuple(int(x) for x in v.split("."))
check("whats_new_versions_once_newest_first_and_the_first_is_the_apps_version", nv["news"] and nv["news"][0] == nv["version"] and all(vn(a) > vn(b) for a, b in zip(nv["news"], nv["news"][1:])),
      {"version": nv["version"], "first": nv["news"][:8], "out_of_order": [(a, b) for a, b in zip(nv["news"], nv["news"][1:]) if vn(a) <= vn(b)]})

# ---- icons
html = read('index.html')
links = re.findall(r'<link rel="(icon|apple-touch-icon)" href="([^"]+)"([^>]*)>', html)
def size_of(p):
    try: return Image.open(os.path.join(WEB, p)).size
    except Exception as e: return str(e)
bad = [(h, a, size_of(h)) for _, h, a in links if not os.path.isfile(os.path.join(WEB, h))
       or (re.search(r'sizes="(\d+)x(\d+)"', a) and size_of(h) != tuple(int(x) for x in re.search(r'sizes="(\d+)x(\d+)"', a).groups()))]
check("every_icon_index_html_links_exists_at_the_size_it_says", links and not bad, {"links": links, "bad": bad})
tab = [h for r, h, a in links if r == 'icon']
check("the_browser_tab_icon_is_png_with_a_32_px_one_first", tab and tab[0].endswith('.png') and size_of(tab[0]) == (32, 32) and all(h.endswith('.png') for h in tab), tab)
svg_refs = [f for f in os.listdir(WEB) if f.endswith(('.html', '.js', '.webmanifest')) and 'icon.svg' in read(f)]
check("the_old_svg_tab_icon_is_gone_everywhere", not os.path.exists(os.path.join(WEB, 'icons/icon.svg')) and not svg_refs, svg_refs)
man = json.loads(read('manifest.webmanifest'))
mbad = [(i['src'], i['sizes'], size_of(i['src'])) for i in man['icons'] if size_of(i['src']) != tuple(int(x) for x in i['sizes'].split('x'))]
check("every_manifest_icon_exists_at_its_size_and_one_is_maskable", not mbad and any(i.get('purpose') == 'maskable' for i in man['icons']), mbad)
check("manifest_colors_are_the_printmaker_night_surface_never_the_old_navy", man['background_color'].upper() == '#0E1519' and man['theme_color'].upper() == '#0E1519', {k: man[k] for k in ('background_color', 'theme_color')})
mk = Image.open(os.path.join(WEB, 'icons/maskable-512.png')).convert('RGB'); W, H = mk.size; paper = mk.getpixel((2, 2)); px = mk.load()
out = [(x, y) for y in range(0, H, 2) for x in range(0, W, 2) if sum(abs(a - b) for a, b in zip(px[x, y], paper)) > 40 and ((x - W / 2 + .5) ** 2 + (y - H / 2 + .5) ** 2) ** .5 > .4 * W]
check("maskable_icon_the_whole_stack_inside_the_safe_circle_on_paper", not out and sum(abs(a - b) for a, b in zip(paper, (247, 243, 232))) <= 6, {"paper": paper, "outside": out[:10], "n": len(out)})
master = Image.open(os.path.join(ROOT, 'mobile/assets/icon-1024.png'))
check("the_iphone_master_icon_is_1024_rgb_with_no_transparency", master.size == (1024, 1024) and master.mode == 'RGB', [master.size, master.mode])
sp = Image.open(os.path.join(ROOT, 'mobile/assets/splash-2732.png')).convert('RGB')
check("the_launch_screen_is_on_the_icons_paper", sp.size == (2732, 2732) and sp.getpixel((10, 10)) == master.convert('RGB').getpixel((4, 4)), [sp.size, sp.getpixel((10, 10))])
cap = json.load(open(os.path.join(ROOT, 'mobile/capacitor.config.json')))
check("the_iphone_shell_background_is_the_night_surface_never_the_old_navy", cap.get('backgroundColor', '').upper() == '#0E1519' and cap.get('ios', {}).get('backgroundColor', '').upper() == '#0E1519' and '0b2239' not in json.dumps(cap).lower(), cap)

# ---- the service worker's file list
sw = read('sw.js')
fish = re.findall(r"'([^']+)'", re.search(r"^const FISH = \[(.*?)\];", sw, re.M).group(1))
files = re.findall(r"'([^']+)'", re.search(r"^const FILES = \[(.*?)\]", sw, re.M | re.S).group(1)) + fish
missing = [f for f in files if f != './' and not os.path.isfile(os.path.join(WEB, f))]
check("every_file_in_the_service_workers_list_exists", files and not missing, missing)
check("the_service_worker_keeps_every_icon_index_html_and_the_manifest_name", all(h in files for _, h, _ in links) and all(i['src'] in files for i in man['icons']), [h for _, h, _ in links if h not in files])

print(f"\n{passes} passed, {len(fails)} failed")
print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.exit(1 if fails else 0)
