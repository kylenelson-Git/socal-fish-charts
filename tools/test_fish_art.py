"""v0.35.0: the fish drawings (web/fish.js, web/fish/, web/fish.css; requirement: "The printmaker look", change of 11:30 AM Dec 13).
  1. every fish name the app can show maps to a drawing that exists, or on purpose (fish.js PLAIN) to the plain fish, never to another
     fish's drawing. The names come from the app's own code and data: the counts in the pinned data (landings.json) and the names
     pipeline/landings.py gives them, Log a catch's species list, Trip plan's fish list and Layers › Target species (the rules list);
  2. the files: two WebP sizes per fish (longer side 96 and 360 px, with transparency), the folder under 2 MB, and every one of them in
     the service worker's list; with the worker installed and the phone offline, every drawing still loads (no 404, no broken image);
  3. on screen, each drawing has its fish's common name as alt text, in the places a fish shows: Log a catch's chips, a Log book row
     with no photo, the fish counts (the landing card, the Plan page's card, the label on the map), Trip plan's picker and title;
  4. Night: no plate behind a drawing (Kyle, 12:41 AM Dec 14: no white around the fish); a thin light edge round its own outline keeps it readable; Day has neither;
     Night vision keeps its red filter over them.
    python3 tools/run_gate.py --only test_fish_art.py"""
import asyncio, datetime, json, os, re, struct, sys
from plan_steps import plan_form
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
WEB = os.path.join(ROOT, 'web')
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
passes, fails = 0, []
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}", flush=True)

def webp_info(p):   # (width, height, has alpha) from the file's own header
    b = open(p, 'rb').read(40)
    if b[:4] != b'RIFF' or b[8:12] != b'WEBP': return None
    k = b[12:16]
    if k == b'VP8X': return (1 + int.from_bytes(b[24:27], 'little'), 1 + int.from_bytes(b[27:30], 'little'), bool(b[20] & 0x10))
    if k == b'VP8L': v = int.from_bytes(b[21:25], 'little'); return (1 + (v & 0x3FFF), 1 + ((v >> 14) & 0x3FFF), bool((v >> 28) & 1))
    if k == b'VP8 ': w, h = struct.unpack('<HH', b[26:30]); return (w & 0x3FFF, h & 0x3FFF, False)
    return None

# the names pipeline/landings.py gives the counts (its SPECIES table)
LANDINGS_PY = open(os.path.join(ROOT, 'pipeline/landings.py'), encoding='utf-8').read()
PIPE_NAMES = sorted(set(re.findall(r'\(r"[^"]*", "([^"]+)"\)', LANDINGS_PY[LANDINGS_PY.index('SPECIES = ['):LANDINGS_PY.index(']\n', LANDINGS_PY.index('SPECIES = ['))])))
LAND = json.load(open(os.path.join(WEB, 'data/landings.json')))
COUNT_NAMES = sorted({x[0] for t in LAND.get('trips', []) for x in t.get('f', []) if isinstance(x, list) and x and isinstance(x[0], str)})

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(screen='day', red=False, sw=False):
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', JSON.stringify({ port: 2, screen: '%s', nightRed: %s }));"
                                      " localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.ver', JSON.stringify('9.9.9')); localStorage.setItem('sfc.lastBackup', String(Date.now())); } catch (e) {}"
                                      % (screen, 'true' if red else 'false'))
            pg = await ctx.new_page(); errs, bad = [], []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            pg.on('response', lambda r: bad.append(f"{r.status} {r.url}") if '/fish/' in r.url and r.status >= 400 else None)
            await pg.clock.set_system_time(FIX)
            if not sw: await pg.route("**/sw.js", lambda r: r.abort())
            await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
            return ctx, pg, errs, bad
        loaded = "(sel => [...document.querySelectorAll(sel)].filter(i => !(i.complete && i.naturalWidth > 0)).map(i => i.currentSrc || i.src))"
        async def new_catch(pg):   # Log book's Log a catch (the empty log's own button when there are no catches)
            await pg.evaluate("(() => { const b = [...document.querySelectorAll('#hlogNew, #hlogEmpty [data-act=new]')].find(x => x.offsetParent !== null); b.click(); })()"); await pg.wait_for_timeout(1200)
        async def settle(pg, sel='img.fishart'):
            for _ in range(40):
                if not await pg.evaluate(f"{loaded}('{sel}').length"): return
                await pg.wait_for_timeout(150)

        # ---- 1. every name the app can show maps to a drawing or, on purpose, to the plain fish
        ctx, pg, errs, bad = await page()
        FA = await pg.evaluate("(() => { const F = window.sfcFish; return F && { art: F.ART, alias: F.ALIAS, plain: F.PLAIN, fb: F.FALLBACK, files: F.files() }; })()")
        check("fish_js_loads_with_its_table", FA and len(FA["art"]) >= 30 and FA["fb"] == "fish/fish.svg", FA and list(FA)[:5])
        await pg.evaluate("document.querySelector('#tiles [data-go=log]').click()"); await pg.wait_for_timeout(700); await new_catch(pg)
        log_names = await pg.evaluate("[...document.querySelectorAll('#lfSpecies button[data-s]')].map(b => b.dataset.s)")
        await pg.evaluate("document.querySelector('#logForm').hidden = true")
        trip = await pg.evaluate("[...document.querySelectorAll('#planFish option')].filter(o => o.value !== 'best').flatMap(o => [o.value, o.textContent.trim()])")
        regs = await pg.evaluate("[...document.querySelectorAll('[data-preset]')].filter(b => b.closest('.chips') && !b.querySelector('.ic') && !/[\\u{1F300}-\\u{1FAFF}\\u2600-\\u27BF]/u.test(b.textContent)).map(b => b.textContent.trim())")
        # (the quick views lead with a symbol, the species don't: an emoji until Dec 13, the app's icon since)
        names = sorted(set(COUNT_NAMES + PIPE_NAMES + log_names + trip + regs))
        where = {"counts in the pinned data": COUNT_NAMES, "landings.py names": PIPE_NAMES, "Log a catch": log_names, "Trip plan": trip, "Target species": regs}
        check("the_name_lists_were_read_from_the_app", all(len(v) >= 10 for v in where.values()), {k: len(v) for k, v in where.items()})
        res = await pg.evaluate("ns => ns.map(n => [n, window.sfcFish.find(n), window.sfcFish.src(n)])", names)
        plain = set(FA["plain"])
        unmapped = [n for n, f, s in res if f is None and n not in plain]
        check("every_fish_name_the_app_shows_maps_to_a_drawing_or_on_purpose_to_the_plain_fish", not unmapped, {"unmapped": unmapped, "from": {k: [n for n in v if n in unmapped] for k, v in where.items()}})
        own = sorted(set(log_names + trip + regs))   # the app's own fish lists: every one has its own drawing (only names the counts bring in may fall back)
        noart = [n for n, f, s in res if n in own and f is None]
        check("every_fish_in_the_apps_own_lists_has_its_own_drawing_none_falls_back", not noart, noart)
        nofile = [(n, s) for n, f, s in res if f is not None and not os.path.isfile(os.path.join(WEB, s))]
        check("every_drawing_named_exists", not nofile, nofile)
        wrong = [(n, s) for n, f, s in res if n in plain and s != FA["fb"]]
        check("a_name_with_no_drawing_gets_the_plain_fish_never_another_fishs", not wrong and not (plain & set(FA["art"])), {"wrong": wrong, "both": sorted(plain & set(FA["art"]))})
        dup = sorted({v for v in FA["art"].values() if list(FA["art"].values()).count(v) > 1})
        check("no_two_fish_share_a_drawing", not dup, dup)
        check("the_set_aside_flatfish_is_never_used", 'flatfish-dark' not in FA["art"].values() and not any('flatfish' in f for f in os.listdir(os.path.join(WEB, 'fish'))), None)
        typed = await pg.evaluate("[window.sfcFish.img('Opaleye'), window.sfcFish.img('other ROCKFISH'), window.sfcFish.img('Vermilion')]")
        check("a_fish_typed_by_hand_with_no_drawing_shows_the_plain_fish_with_its_name", 'src="fish/fish.svg"' in typed[0] and 'alt="Opaleye"' in typed[0], typed[0])
        check("other_words_for_a_known_fish_find_its_drawing", 'rockfish-96.webp' in typed[1] and 'alt="Rockfish"' in typed[1] and 'vermilion-rockfish-96.webp' in typed[2], typed[1:])
        # Lobster and crab marks (spec "Lobster and crab marks: the requirement", Kyle Dec 14): one crab drawing for every crab name
        crabs = await pg.evaluate("['Rock crab', 'Dungeness crab', 'Crab', 'red rock crab', '  Yellow Rock  Crab '].map(n => [n, window.sfcFish.find(n), window.sfcFish.img(n)])")
        check("every_crab_name_shows_the_one_crab_drawing_named_crab", all(f == 'Crab' and 'src="fish/crab-96.webp"' in h and 'alt="Crab"' in h for n, f, h in crabs), crabs)
        notcrab = await pg.evaluate("['Crabapple', 'Crab bait', 'Lobster'].map(n => window.sfcFish.src(n))")
        check("only_names_ending_in_crab_get_the_crab_lobster_keeps_its_own", notcrab[0] == FA["fb"] and notcrab[1] == FA["fb"] and notcrab[2] == 'fish/spiny-lobster-96.webp', notcrab)
        check("no_crab_name_is_left_on_the_plain_fish_list", not [n for n in FA["plain"] if n.lower().endswith('crab')], FA["plain"])
        print("names:", len(names), "plain:", sorted(n for n, f, s in res if f is None), flush=True)
        await ctx.close()

        # ---- 2. the files: two WebP sizes each, small, all kept by the service worker
        fdir = os.path.join(WEB, 'fish'); files = sorted(os.listdir(fdir))
        slugs = sorted(set(FA["art"].values()))
        sizes = {f: webp_info(os.path.join(fdir, f)) for f in files if f.endswith('.webp')}
        badsz = [(f, i) for f, i in sizes.items() if not i or not i[2] or max(i[:2]) != int(re.search(r'-(\d+)\.webp$', f).group(1))]
        check("two_webp_sizes_per_fish_longer_side_96_and_360_with_transparency", not badsz and all(f"{s}-{n}.webp" in sizes for s in slugs for n in (96, 360)), badsz[:6])
        want = {f"{s}-{n}.webp" for s in slugs for n in (96, 360)} | {"fish.svg"}
        check("no_drawing_file_is_missing_or_unused", set(files) == want, {"missing": sorted(want - set(files)), "unused": sorted(set(files) - want)})
        total = sum(os.path.getsize(os.path.join(fdir, f)) for f in files)
        check("the_drawings_folder_stays_under_2_mb", total < 2_000_000, total)
        print("fish folder bytes:", total, flush=True)
        swsrc = open(os.path.join(WEB, 'sw.js'), encoding='utf-8').read(); SHELL = re.search(r"const SHELL = '([^']+)'", swsrc).group(1)
        swlist = set(re.findall(r"'(fish/[^']+)'", swsrc)) | set(re.findall(r"'(fish\.(?:js|css))'", swsrc))
        miss = [f for f in [f"fish/{f}" for f in files] + ['fish.js', 'fish.css'] if f not in swlist]
        check("every_drawing_fish_js_and_fish_css_are_in_the_service_workers_list", not miss and set(FA["files"]) <= swlist, miss)
        ctx, pg, errs, bad = await page(sw=True)
        await pg.evaluate("navigator.serviceWorker.register('sw.js', { updateViaCache: 'none' }).then(() => navigator.serviceWorker.ready)")
        ok = False
        for _ in range(120):
            ok = await pg.evaluate("s => caches.open(s).then(c => c.keys()).then(ks => ks.some(r => r.url.endsWith('fish/yellowtail-360.webp')))", SHELL)
            if ok: break
            await pg.wait_for_timeout(500)
        check("the_worker_installs_with_every_drawing", ok, None)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
        await ctx.set_offline(True)
        off = await pg.evaluate("fs => Promise.all(fs.map(f => fetch(f).then(r => r.ok ? null : f + ' ' + r.status, e => f + ' ' + e)))", [f"fish/{f}" for f in files])
        off = [x for x in off if x]
        check("offline_every_drawing_still_loads", not off, off[:6])
        await pg.evaluate("document.querySelector('#tiles [data-go=log]').click()"); await pg.wait_for_timeout(700); await new_catch(pg); await settle(pg)
        broken = await pg.evaluate(f"{loaded}('#lfSpecies img.fishart')")
        check("offline_the_log_a_catch_drawings_show", not broken and await pg.evaluate("document.querySelectorAll('#lfSpecies img.fishart').length") >= 30, broken[:5])
        await ctx.close()

        # ---- 3. on screen, with alt text: Log a catch, Log book, counts, Trip plan
        SEED = open(os.path.join(ROOT, 'tools/test_logbook.py'), encoding='utf-8').read()
        ns = {}; exec(SEED[:SEED.index('async def main')], ns)
        ctx, pg, errs, bad = await page()
        await pg.evaluate(ns['SEED'], [ns['SEASON'], True]); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(900)
        await pg.evaluate("document.querySelector('#tiles [data-go=log]').click()"); await pg.wait_for_timeout(900); await settle(pg)
        rows = await pg.evaluate("[...document.querySelectorAll('#hlogList .hlrow')].map(r => ({ sp: r.querySelector('.hlt b').textContent.replace(/ ×\\d+$/, ''), photo: !!r.querySelector('.hlph[data-pid]'), alt: (r.querySelector('.hlph img.fishart') || {}).alt || null, fit: (r.querySelector('.hlph img.fishart') ? getComputedStyle(r.querySelector('.hlph img.fishart')).objectFit : null) }))")
        art_rows = [r for r in rows if not r["photo"]]
        check("log_book_a_row_with_no_photo_shows_its_fishs_drawing_named_in_alt_never_cropped", art_rows and all(r["alt"] == r["sp"] and r["fit"] == "contain" for r in art_rows), art_rows[:4])
        check("log_book_a_row_with_a_photo_keeps_the_photo", all(not r["alt"] for r in rows if r["photo"]) and any(r["photo"] for r in rows), [r for r in rows if r["photo"]][:2])
        await new_catch(pg); await settle(pg)
        chips = await pg.evaluate("[...document.querySelectorAll('#lfSpecies button[data-s]')].map(b => { const i = b.querySelector('img.fishart'), r = i && i.getBoundingClientRect(), br = b.getBoundingClientRect(); return { s: b.dataset.s, alt: i && i.alt, txt: b.textContent.trim(), h: r && Math.round(r.height), inside: !!r && r.left >= br.left && r.right <= br.right && r.top >= br.top && r.bottom <= br.bottom }; })")
        badc = [c for c in chips if c["alt"] != c["s"] or c["txt"] != c["s"] or not c["inside"] or not (12 <= (c["h"] or 0) <= 24)]
        check("log_a_catch_each_species_chip_shows_its_drawing_named_in_alt_inside_the_chip", chips and not badc, badc[:4])
        await pg.evaluate("document.querySelector('#logForm').hidden = true")
        await pg.evaluate("document.querySelector('#hbar [data-bar=map]').click()"); await pg.wait_for_timeout(900)
        await pg.evaluate("sfcT.map.setView([33.0, -117.45], 10, { animate: false }); 0"); await pg.wait_for_timeout(600)   # the fish's name joins its count from zoom 10
        mk = await pg.evaluate("[...document.querySelectorAll('.landicon .lml')].map(l => ({ t: l.textContent.trim(), alt: (l.querySelector('img.fishart') || {}).alt || null }))")
        badm = [m for m in mk if re.match(r'\d', m["t"]) and not m["alt"] and not re.fullmatch(r"\d landings", m["t"])]   # (several landings under one boat: their number, never a fish)
        check("map_count_labels_show_the_headline_fishs_drawing", mk and any(m["alt"] for m in mk) and not badm and all(not m["alt"] or m["alt"].lower() in m["t"] or m["alt"] == "Whitefish" for m in mk), mk[:6])
        await pg.evaluate("sfcT.landOpen('dp')"); await pg.wait_for_timeout(700); await settle(pg)
        card = await pg.evaluate("[...document.querySelectorAll('#landCard .cntfish')].map(s => ({ t: s.textContent.trim(), alt: (s.querySelector('img.fishart') || {}).alt || null }))")
        badl = [c for c in card if not c["alt"] or c["alt"].lower() not in c["t"].lower()]
        check("landing_card_every_count_has_its_fishs_drawing_named_in_alt", card and not badl, {"bad": badl[:4], "n": len(card)})
        text = await pg.evaluate("document.querySelector('#landCard').innerText")
        check("the_counts_still_read_as_counts_kept_and_released", re.search(r"\d+ \w", text) and 'Dock totals' in text and not re.search(r"(?i)\b(fished|caught) (at|near|off)\b", text), text[:300])
        await pg.evaluate("document.querySelector('#landCard [data-lx]').click()")
        await pg.evaluate("document.querySelector('#hbar [data-bar=plan]').click()"); await pg.wait_for_timeout(1200)
        hc = await pg.evaluate("(() => { const i = [...document.querySelectorAll('#hpage img.hcart')]; return i.map(x => ({ alt: x.alt, line: x.closest('.hcline') && x.closest('.hcline').textContent.trim() })); })()")
        check("plan_page_fish_counts_card_shows_the_top_fishs_drawing", len(hc) == 1 and hc[0]["alt"] and re.search(r"\d+ ", hc[0]["line"] or ''), hc)
        await pg.click('#hpage button:has-text("Trip plan")'); await pg.wait_for_timeout(1200)
        await plan_form(pg); await pg.select_option('#planFish', 'Halibut'); await pg.wait_for_timeout(300)
        pf = await pg.evaluate("(document.querySelector('#planFishArt img.fishart') || {}).alt || null")
        await plan_form(pg); await pg.select_option('#planFish', 'best'); await pg.wait_for_timeout(200)
        pf0 = await pg.evaluate("document.querySelectorAll('#planFishArt img').length")
        check("trip_plan_picker_shows_the_chosen_fishs_drawing_and_none_for_best_bet", pf == "Halibut" and pf0 == 0, [pf, pf0])
        await plan_form(pg); await pg.select_option('#planFish', 'Calico bass'); await pg.click('#planGo'); await pg.wait_for_timeout(3500); await settle(pg)
        tt = await pg.evaluate("(() => { const t = document.querySelector('#planOut .plantitle'); return t && { alt: [...t.querySelectorAll('img.fishart')].map(i => i.alt), txt: t.innerText }; })()")
        check("trip_plan_title_shows_the_fishs_drawing_by_its_name", tt and tt["alt"][:1] == ["Calico bass"] and 'Calico bass' in tt["txt"], tt)
        broken = await pg.evaluate(f"{loaded}('img.fishart')")
        check("no_drawing_on_these_screens_is_broken", not broken and not bad, {"broken": broken[:5], "http": bad[:5]})
        check("no_page_errors", not errs, errs[:3])
        await ctx.close()

        # ---- 4. Night: a bone plate behind each drawing; Day: none; Night vision: its red filter over them
        plates = {}
        for scr, red in (("day", False), ("night", False), ("night", True)):
            ctx, pg, errs, bad = await page(scr, red)
            await pg.evaluate(ns['SEED'], [ns['SEASON'], False]); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700)
            await pg.evaluate("document.querySelector('#tiles [data-go=log]').click()"); await pg.wait_for_timeout(900)
            sd = await pg.evaluate("document.documentElement.dataset.sd")
            lb = await pg.evaluate("(() => { const s = document.querySelector('#hlogList .hlph.art'), i = s && s.querySelector('img.fishart'); return s && { box: getComputedStyle(s).backgroundColor, filter: getComputedStyle(i).filter }; })()")
            await new_catch(pg)
            ch = await pg.evaluate("(() => { const i = document.querySelector('#lfSpecies button:not(.on) img.fishart'), f = document.querySelector('#logForm'); return i && { bg: getComputedStyle(i).backgroundColor, filter: getComputedStyle(f).filter, edge: getComputedStyle(i).filter }; })()")
            plates[sd] = {"log": lb, "chip": ch}; await ctx.close()
        d, n, v = plates.get("day", {}), plates.get("night", {}), plates.get("nv", {})
        check("day_no_plate_behind_the_chip_drawings", d.get("chip") and d["chip"]["bg"] == "rgba(0, 0, 0, 0)", d)
        lum = lambda c: (lambda v: (.2126 * v[0] + .7152 * v[1] + .0722 * v[2]) / 255 if len(v) == 3 else 0)([float(x) for x in re.findall(r'[\d.]+', c or '')][:3])
        # (Kyle, 12:41 AM Dec 14: "where I don't see white around it": v0.35.0's pale plate is gone; a thin edge in the look's light ink instead)
        edge = lambda f: [float(x) for x in re.findall(r'[\d.]+', (re.search(r'drop-shadow\((rgba?\([^)]*\))', f or '') or [None, ''])[1])][:3]
        check("day_no_edge_round_the_drawings_on_paper", d.get("chip") and d["chip"]["edge"] == "none", d)
        check("night_no_plate_behind_a_drawing_and_no_light_box_in_the_log_book", n.get("chip") and n["chip"]["bg"] == "rgba(0, 0, 0, 0)" and n.get("log") and lum(n["log"]["box"]) < .3, n)
        check("night_a_thin_light_edge_round_each_drawing_the_looks_own_ink", n.get("chip") and "drop-shadow" in n["chip"]["edge"] and len(edge(n["chip"]["edge"])) == 3
              and sum(edge(n["chip"]["edge"])) / 765 > .8 and n.get("log") and "drop-shadow" in n["log"]["filter"], n)
        rgb = lambda c: [float(x) for x in re.findall(r'[\d.]+', c or '')][:3]
        redonly = lambda c: len(rgb(c)) == 3 and rgb(c)[2] == 0 and rgb(c)[1] <= .42 * rgb(c)[0] + .5
        e = edge(v.get("chip", {}).get("edge")) if v.get("chip") else []
        check("night_vision_no_plate_and_its_edge_is_red_only_like_every_night_vision_color", v.get("chip") and v["chip"]["bg"] == "rgba(0, 0, 0, 0)" and len(e) == 3
              and redonly("rgb(%d, %d, %d)" % tuple(e)) and v.get("log") and redonly(v["log"]["box"]), v)
        check("night_vision_keeps_its_red_filter_over_the_drawings", v.get("log") and 'sdnv' in v["log"]["filter"] and v.get("chip") and 'sdnv' in v["chip"]["filter"], v)
        await b.close()
    print(f"\n{passes} passed, {len(fails)} failed")
    print("ALL PASS" if not fails else f"FAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
