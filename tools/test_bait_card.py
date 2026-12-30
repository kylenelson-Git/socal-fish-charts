"""The bait report as a card (owner's request, Dec 12: "a better way to read the bait report when clicking the bait boat icon").
Tapping a bait boat opens a card at the bottom (not the old note at the top): the barge's name, each bait BIG as "Sardine · 5–7 inch", when the
report is from ("As of 8:14 AM"; an old one says its day and age in the warning color), one plain line, the source link, and two buttons:
"➤ Go to" and "All bait reports". It stays until closed or until another thing on the map opens its own card. A barge with no bait says so.
A landing's sportboat pin already opens a card (#landCard), so it is only checked here, not changed.
The deploy runs this on the minified build: nothing here depends on app.js's exact text.
    python3 tools/run_gate.py --only test_bait_card.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_bait_card.py)"""
import asyncio, json, os, re, sys, urllib.request
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
from plan_steps import plan_form, plan_ready
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('BAIT_SHOTS', '/tmp/bait-card'); os.makedirs(OUT, exist_ok=True)
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'log.txt'), 'w')
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}")
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}")
    LOG.write(f"{'PASS' if ok else 'FAIL'} {name} {json.dumps(info, default=str)[:900] if not ok else ''}\n"); LOG.flush()
DP = "Dana Point bait barge"
# the clock is pinned at 2026-12-11 20:15 UTC = 12:15 PM in San Diego; the pinned report says 8:14 AM that day (4 hours old)
def bait(edit=None):
    d = json.load(urllib.request.urlopen(BASE + "data/bait.json"))
    if edit: edit(d)
    return json.dumps(d)
def dana(d): return next(b for b in d["barges"] if b["id"] == "dp")
def two_kinds(d): dana(d)["bait"] = ["5-7 inch Sardine", "3-5 inch Anchovy", "Live Squid (market squid, ask on the dock)"]; dana(d)["hours"] = "Open 24 hours"
def yesterday(d): dana(d).update(asof="12/10 - 8:14a", asofIso="2026-12-10T08:14:00-08:00")      # 28 hours old, an earlier day
def this_morning(d): dana(d).update(asof="12/11 - 5:30a", asofIso="2026-12-11T05:30:00-08:00")  # today, but 6 h 45 min old
def none_listed(d): dana(d)["bait"] = []
def link_only(d): d.update(linkOnly=True); two_kinds(d)      # the mark for "show the report as a link"; a report left in the file must not show
def link_only_bare(d): d.update(linkOnly=True, barges=[{k: b[k] for k in ("id", "name", "port", "lat", "lon")} for b in d["barges"]])
def nothing_at_all(d): dana(d).update(bait=[]); dana(d).pop("asofIso"); dana(d).pop("asof")
STATE_PRESS = """(() => { const c = document.querySelector('#baitCard'), r = c.getBoundingClientRect(), t = document.querySelector('#top').getBoundingClientRect();
  const q = s => [...c.querySelectorAll(s)].map(x => x.innerText.replace(/\\s+/g, ' ').trim());
  return { open: !c.hidden, top: r.top, bottom: r.bottom, left: r.left, right: r.right, vh: innerHeight, vw: innerWidth, topBarBottom: t.bottom, title: (c.querySelector('.lf-head strong') || {}).innerText,
    bait: q('.bcbait li'), none: q('.bcbait.none'), when: q('.bcwhen')[0], whenOld: !!c.querySelector('.bcwhen.old'), note: q('.bcnote')[0], src: c.querySelector('.bcsrc a') ? { t: c.querySelector('.bcsrc a').innerText, h: c.querySelector('.bcsrc a').href, tg: c.querySelector('.bcsrc a').target, rel: c.querySelector('.bcsrc a').rel } : null,
    btns: [...c.querySelectorAll('button')].map(b => ({ t: b.innerText.trim(), ic: (i => i ? [...i.classList].find(k => k.startsWith('ic-')) : null)(b.querySelector('.ic')), a: b.getAttribute('aria-label'), w: b.getBoundingClientRect().width, h: b.getBoundingClientRect().height })),
    fs: (s => { const e = c.querySelector(s); return e ? [parseFloat(getComputedStyle(e).fontSize), getComputedStyle(e).fontWeight] : null; })('.bcbait li'),
    live: c.getAttribute('aria-live'), toast: !document.querySelector('#toast').hidden, sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, bodySw: document.body.scrollWidth,
    cardFits: r.left >= 0 && r.right <= innerWidth }; })()"""
# text colors against what's behind them (the card's panel, or the button's own color), WCAG ratio
CONTRAST = """(() => { const c = document.querySelector('#baitCard'); const lin = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
  const rgb = s => (s.match(/[\\d.]+/g) || []).map(Number), lum = a => .2126 * lin(a[0]) + .7152 * lin(a[1]) + .0722 * lin(a[2]);
  const bg = el => { for (let e = el; e; e = e.parentElement) { const a = rgb(getComputedStyle(e).backgroundColor); if (a.length === 3 || (a.length === 4 && a[3] === 1)) return a; } return [255, 255, 255]; };
  const out = []; for (const e of c.querySelectorAll('strong, li, small, p, a, button')) { if (!e.innerText.trim() || e.closest('svg')) continue;
    const f = rgb(getComputedStyle(e).color), b = bg(e), L1 = lum(f), L2 = lum(b); out.push([e.innerText.trim().slice(0, 24), +((Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05)).toFixed(2)]); }
  return out; })()"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(edit=None, vp=(390, 844), state=None, screen=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True)
            await ctx.add_init_script("try { localStorage.setItem('sfc.test', '1');" + (f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(state))});" if state else "") + " } catch (e) {}")
            pg = await ctx.new_page(); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            body = bait(edit)
            await pg.route("**/data/bait.json*", lambda r: r.fulfill(status=200, content_type='application/json', body=body))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.evaluate("sfcT.map.setView([32.69532, -117.23837], 12, { animate: false }); 0"); await pg.wait_for_selector(".baiticon", state="attached", timeout=20000)   # bait boats show from zoom 11 (label rules)
            if screen: await pg.evaluate(f"(() => {{ sfcT.S.screen = '{screen}'; sfcT.screenApply(); }})()")
            return ctx, pg, errs
        async def tap(pg, name=DP):   # the icon's place comes from the app's own marker; the map is moved to it first
            bar = json.loads(bait())["barges"]; bg = next(x for x in bar if x["name"] == name)
            await pg.evaluate(f"sfcT.map.setView([{bg['lat']}, {bg['lon']}], 14, {{ animate: false }}); 0"); await pg.wait_for_timeout(500)
            await pg.locator(f'.baiticon[title="{name}"]').tap(); await pg.wait_for_timeout(400)
        S = lambda pg: pg.evaluate(STATE_PRESS)

        # ---- 1. the card, with several kinds of bait
        ctx, pg, errs = await page(two_kinds)
        await tap(pg); s = await S(pg)
        check("tapping_the_bait_boat_opens_a_card_at_the_bottom", s["open"] and s["bottom"] >= s["vh"] - 24 and s["top"] > s["vh"] * .3 and s["cardFits"], s)
        check("it_does_not_cover_the_top_bar_and_the_old_note_is_not_used", s["top"] > s["topBarBottom"] + 100 and not s["toast"], s)
        check("title_has_the_barge_name", s["title"] and s["title"].strip() == DP, s["title"])
        check("one_big_bold_line_per_kind_of_bait_kind_first_then_size_and_a_squid_note", s["bait"][:2] == ["Sardine · 5–7 inch", "Anchovy · 3–5 inch"] and len(s["bait"]) == 3 and s["bait"][2].startswith("Live Squid")
              and "market squid, ask on the dock" in s["bait"][2] and s["fs"][0] >= 19.5 and int(s["fs"][1]) >= 700, s)
        check("as_of_line_on_its_own_and_not_warning_when_fresh", s["when"] == "As of 8:14 AM" and not s["whenOld"], s["when"])
        check("one_plain_line_and_the_barges_hours", s["note"].startswith("Bait can change during the day. Boat access only.") and "Open 24 hours" in s["note"], s["note"])
        check("source_link_opens_in_a_new_tab_safely", s["src"] and s["src"]["t"] == "Everingham Bros. Bait Co. report" and s["src"]["h"] == "https://baitbarge.com/bait-report"
              and s["src"]["tg"] == "_blank" and "noopener" in s["src"]["rel"] and "noreferrer" in s["src"]["rel"], s["src"])
        check("two_full_size_buttons_and_a_44px_close", [x["t"] for x in s["btns"] if x["a"] != "Close bait report"] == ["Go to", "All bait reports"] and [x["ic"] for x in s["btns"] if x["a"] != "Close bait report"] == ["ic-go", None]   # (Dec 13 evening: ➤ is the app's go icon)
              and all(x["h"] >= 44 and x["w"] > 120 for x in s["btns"] if x["a"] != "Close bait report") and any(x["a"] == "Close bait report" and x["w"] >= 44 and x["h"] >= 44 for x in s["btns"]), s["btns"])
        check("announced_when_it_opens", s["live"] == "polite", s["live"])
        await pg.wait_for_timeout(5500); s2 = await S(pg)
        check("it_is_still_there_after_5_seconds", s2["open"], s2)
        await pg.screenshot(path=f"{OUT}/card-day-several.png")
        await pg.click('#baitCard [data-bx]'); await pg.wait_for_timeout(200)
        check("the_x_closes_it", not (await S(pg))["open"])
        check("no_page_errors_card", not errs, errs); await ctx.close()

        # ---- 2. the pinned report: one line, then Go to, All bait reports, and another thing on the map
        ctx, pg, errs = await page()
        await tap(pg); s = await S(pg)
        check("the_pinned_report_reads_anchovy_3_5_inch", s["bait"] == ["Anchovy · 3–5 inch"] and s["when"] == "As of 8:14 AM", s)
        await pg.click('#baitCard [data-ball]'); await pg.wait_for_timeout(900)
        v = await pg.evaluate("""(() => { const x = document.querySelector('#baitBox'), r = x.getBoundingClientRect(), sh = document.querySelector('#sheet').getBoundingClientRect();
          return { card: !document.querySelector('#baitCard').hidden, hidden: x.hidden, top: r.top, bottom: r.bottom, vh: innerHeight, sheetTop: sh.top, panel: [...document.querySelectorAll('.panel')].filter(p => !p.hidden).map(p => p.id),
            state: document.querySelector('#sheet').dataset.state, txt: x.innerText.slice(0, 80) }; })()""")
        # v0.31.0: with Plan as a page (pages.js), Today is on the page, not in the panel: the bait list is in view there instead
        onpage = await pg.evaluate("!!document.querySelector('#hpage:not([hidden])')")
        check("all_bait_reports_shows_the_today_panel_with_the_bait_list_in_view", not v["card"] and v["panel"] == ["p-today"] and not v["hidden"] and v["top"] < v["vh"] - 40
              and ((onpage and v["state"] == "closed" and v["top"] >= 0) or (not onpage and v["state"] != "closed" and v["top"] >= v["sheetTop"] - 1)), {**v, "page": onpage})
        await pg.screenshot(path=f"{OUT}/all-bait-reports.png"); check("no_page_errors_all", not errs, errs); await ctx.close()

        ctx, pg, errs = await page(state={"port": 0})   # a home port far from every barge: the Today panel's bait list is normally hidden there
        await tap(pg); await pg.click('#baitCard [data-ball]'); await pg.wait_for_timeout(900)
        v = await pg.evaluate("(() => { const x = document.querySelector('#baitBox'), r = x.getBoundingClientRect(); return { hidden: x.hidden, top: r.top, vh: innerHeight, n: x.querySelectorAll('.bait').length }; })()")
        check("all_bait_reports_works_even_when_no_barge_is_near_the_home_port", not v["hidden"] and v["n"] >= 3 and 0 < v["top"] < v["vh"] - 40, v); await ctx.close()
        # Kyle, Dec 14: "We are missing bait reports for Oceanside harbor (if possible) and all the harbors north of Dana". No source posts them (the
        # Dec 14 search found none), so a harbor with no barge in reach says so instead of its bait list going missing: no far barge, no far links
        ctx, pg, errs = await page()
        for far in ("Santa Barbara", "Ventura", "Marina del Rey"):
            await pg.evaluate("n => { const s = document.querySelector('#port'), o = [...s.options].find(x => x.textContent === n); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }", far); await pg.wait_for_timeout(500)
            fb = await pg.evaluate("""(() => ({ hidden: document.querySelector('#baitBox').hidden, list: document.querySelector('#baitList').textContent, rows: document.querySelectorAll('#baitList .bait').length,
                note: document.querySelector('#baitNote').hidden ? '' : document.querySelector('#baitNote').textContent }))()""")
            check(f"bait_at_{far.lower().replace(' ', '_')}_says_no_report_instead_of_going_missing", not fb["hidden"] and f"{far} doesn’t post its bait online" in fb["list"] and fb["rows"] == 0 and "Everingham" not in fb["note"], fb)
        for near in ("Oceanside Harbor", "San Pedro"):   # within a run of a barge: as before, the barges that post their bait
            await pg.evaluate("n => { const s = document.querySelector('#port'), o = [...s.options].find(x => x.textContent === n); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }", near); await pg.wait_for_timeout(500)
            oc = await pg.evaluate("document.querySelector('#baitList').textContent")
            check(f"bait_at_{near.split()[0].lower()}_still_lists_the_barges_in_reach", "doesn’t post its bait online" in oc and "Dana Point bait barge" in oc, oc[:200])
            nt = await pg.evaluate("(() => { const n = document.querySelector('#baitNote'); return { hidden: n.hidden, text: n.textContent.slice(0, 80) }; })()")
            check(f"bait_at_{near.split()[0].lower()}_shows_the_bait_note_again_after_a_far_harbor", not nt["hidden"] and "Bait can change" in nt["text"], nt)
        check("no_page_errors_far_harbors", not errs, errs); await ctx.close()

        ctx, pg, errs = await page()
        await tap(pg); await pg.click('#baitCard [data-bgo]'); await pg.wait_for_timeout(600)
        v = await pg.evaluate("({ card: !document.querySelector('#baitCard').hidden, nav: !document.querySelector('#navbar').hidden, saved: JSON.parse(localStorage.getItem('sfc.navTo') || 'null'), txt: document.querySelector('#navbar').innerText.slice(0, 120) })")
        check("go_to_starts_navigation_to_the_barge", not v["card"] and v["nav"] and v["saved"] and abs(v["saved"]["lat"] - 33.45825) < 1e-4 and abs(v["saved"]["lon"] + 117.6907) < 1e-4 and v["saved"]["name"] == DP, v); await ctx.close()

        ctx, pg, errs = await page()
        await tap(pg); await pg.mouse.click(60, 400); await pg.wait_for_timeout(500)
        v = await pg.evaluate("({ card: !document.querySelector('#baitCard').hidden, ro: !document.querySelector('#readout').hidden })")
        check("tapping_the_map_elsewhere_opens_its_own_card_and_closes_the_bait_card", not v["card"] and v["ro"], v)
        await pg.click('#readout .x'); await tap(pg); v = await pg.evaluate("({ card: !document.querySelector('#baitCard').hidden, ro: !document.querySelector('#readout').hidden })")
        check("and_a_bait_tap_closes_that_readout", v["card"] and not v["ro"], v); await ctx.close()

        # ---- 3. an old report
        for nm, ed, want in (("yesterday", yesterday, r"^As of yesterday 8:14 AM · 28 hours old$"), ("today_but_six_hours_old", this_morning, r"^As of 5:30 AM · 7 hours old$")):
            ctx, pg, errs = await page(ed); await tap(pg); s = await S(pg)
            check(f"old_report_{nm}_says_its_day_and_age_in_the_warning_style", s["whenOld"] and re.match(want, s["when"] or ""), s["when"])
            cl = await pg.evaluate("getComputedStyle(document.querySelector('#baitCard .bcwhen')).color"); fr = await pg.evaluate("getComputedStyle(document.querySelector('#baitCard .bcsrc')).color")
            check(f"old_report_{nm}_is_a_different_color_from_a_fresh_one", cl != fr, [cl, fr]); await ctx.close()
        ctx, pg, errs = await page(yesterday); await tap(pg); await pg.screenshot(path=f"{OUT}/card-day-old.png"); await ctx.close()

        # ---- 4. no bait listed
        for nm, ed in (("with_a_time", none_listed), ("and_no_time", nothing_at_all)):
            ctx, pg, errs = await page(ed); await tap(pg); s = await S(pg)
            check(f"no_bait_{nm}_says_so_and_keeps_the_buttons", s["none"] == ["No bait report right now"] and not s["bait"] and s["when"] and len([x for x in s["btns"] if x["a"] != "Close bait report"]) == 2
                  and (s["when"] == "As of 8:14 AM" if nm == "with_a_time" else s["when"].startswith("Last read")), s)
            if nm == "with_a_time": await pg.screenshot(path=f"{OUT}/card-day-none.png")
            check(f"no_page_errors_no_bait_{nm}", not errs, errs); await ctx.close()

        # ---- 5. readable in every screen mode, and on a small phone
        for scr in ("day", "sun", "night"):
            ctx, pg, errs = await page(yesterday, screen=scr); await tap(pg); cr = await pg.evaluate(CONTRAST); low = [x for x in cr if x[1] < 4.5]
            check(f"{scr}_mode_every_line_has_contrast_of_4_5_or_more", cr and not low, low or cr)
            await pg.screenshot(path=f"{OUT}/card-{scr}.png"); await ctx.close()
        ctx, pg, errs = await page(two_kinds, vp=(375, 667)); await tap(pg); s = await S(pg)
        check("on_a_375_px_screen_nothing_runs_off_the_side_and_the_card_stays_below_the_top_bar", s["cardFits"] and s["sw"] <= s["cw"] and s["bodySw"] <= s["cw"] and s["top"] > s["topBarBottom"] + 20 and s["open"], s)
        await pg.screenshot(path=f"{OUT}/card-375.png"); check("no_page_errors_375", not errs, errs); await ctx.close()

        # ---- 7. the bait barge marks (Kyle, Dec 28: his new color drawing of the bait boat replaces the Dec 14 one-ink icon on the map, in Layers and on the
        # bait card; the cream background cut away; a wider slot so the drawing keeps its own shape; the dark hull visible on the night map; spec: "Bait barge
        # marks: the requirement", Dec 28 update). Dec 14 still holds: a plate in paper with an ink ring (now a wide pill, not a disc); in Night the plate is the
        # light bone, so the dark hull and its outline read on the dark map; Night vision turns the drawing red like the rest of the screen.
        HULL = "rgb(30, 45, 60)"   # the drawing's dark navy hull and outline
        MARKS = """(([hull, bars]) => { const rgb = c => { const d = document.createElement('i'); d.style.color = c; document.body.append(d); const v = getComputedStyle(d).color; d.remove(); return v; };
          const L = v => { const n = (v.match(/[\\d.]+/g) || []).slice(0, 3).map(x => +x / 255).map(c => c <= .03928 ? c / 12.92 : ((c + .055) / 1.055) ** 2.4); return .2126 * n[0] + .7152 * n[1] + .0722 * n[2]; };
          const cr = (a, b) => { const x = L(a), y = L(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };
          const R = getComputedStyle(document.documentElement), page = rgb(R.getPropertyValue('--sd-page').trim()), ink = rgb(R.getPropertyValue('--sd-ink').trim());
          const mk = document.querySelector('.baiticon:not(.far)'), bm = mk && mk.querySelector('.bm'), img = bm && bm.querySelector('img.baitboat'), cs = bm && getComputedStyle(bm);
          const box = bm && bm.getBoundingClientRect(), pt = mk && mk.getBoundingClientRect(), ir = img && img.getBoundingClientRect();
          const shot = el => { const r = el && el.getBoundingClientRect(); return r ? { w: r.width, h: r.height, src: el.getAttribute('src'), done: el.complete && el.naturalWidth > 0, nat: el.naturalWidth / el.naturalHeight, filt: getComputedStyle(el).filter } : null; };
          const lay = document.querySelector('#lBait + .baitsvg img.baitboat'), card = document.querySelector('#baitCard .baitsvg'), cimg = card && card.querySelector('img.baitboat');
          return { sd: document.documentElement.dataset.sd, page, ink, old: !!(bm && bm.querySelector('svg, .ic-bait')), img: shot(img),
            bg: cs && cs.backgroundColor, ring: cs && cs.borderTopColor, ringW: cs && parseFloat(cs.borderTopWidth), box: box && [box.width, box.height], mid: box && (() => { const b = sfcT.map.getContainer().getBoundingClientRect(), bar = bars.find(x => x.name === mk.title); if (!bar) return null; const p = sfcT.map.latLngToContainerPoint([bar.lat, bar.lon]); return [box.left + box.width / 2 - b.left - p.x, box.top + box.height / 2 - b.top - p.y]; })(),
            hullCr: cs ? cr(hull, cs.backgroundColor) : 0, inside: !!(ir && box && ir.left >= box.left && ir.right <= box.right && ir.top >= box.top && ir.bottom <= box.bottom),
            lay: shot(lay), card: shot(cimg), cardBox: card && [card.getBoundingClientRect().width, card.getBoundingClientRect().height], cardBg: card && getComputedStyle(card).backgroundColor,
            cardHullCr: card ? cr(hull, getComputedStyle(card).backgroundColor) : 0 }; })"""
        wide = lambda x: bool(x) and x["done"] and "bait-boat" in (x["src"] or "") and x["w"] > x["h"] * 1.6 and abs(x["w"] / x["h"] - x["nat"]) < .08   # its own shape, never squeezed
        for scr in ("day", "night", "sun", "nv"):
            ctx, pg, errs = await page(screen=None if scr == "nv" else scr)
            if scr == "nv": await pg.evaluate("(() => { sfcT.S.screen = 'night'; sfcT.S.nightRed = true; sfcT.screenApply(); })()")
            await tap(pg); await pg.wait_for_timeout(500); m = await pg.evaluate(MARKS, [HULL, json.loads(bait())["barges"]])
            check(f"{scr}_bait_mark_is_the_new_color_drawing_in_its_own_shape", m["sd"] == scr and not m["old"] and wide(m["img"]) and m["img"]["w"] >= 40 and m["inside"], m)
            check(f"{scr}_bait_mark_sits_in_a_wide_slot_centred_on_the_barge", m["box"] and m["box"][0] >= 50 and m["box"][0] > m["box"][1] * 1.5 and m["mid"] and abs(m["mid"][0]) <= 1 and abs(m["mid"][1]) <= 1, m)
            if scr == "nv":
                check("nv_bait_mark_drawing_turns_red_like_the_screen", bool(m["img"] and m["card"]) and "sdnv" in (m["img"]["filt"] or "") and "sdnv" in (m["card"]["filt"] or "") and m["bg"] == m["page"], m)
            else:
                plate = m["ink"] if scr == "night" else m["page"]
                check(f"{scr}_bait_mark_plate_and_ink_ring_with_the_dark_hull_readable", m["bg"] == plate and m["ring"] == (m["page"] if scr == "night" else m["ink"]) and m["ringW"] >= (2.5 if scr == "sun" else 2)
                      and m["hullCr"] >= 3 and m["cardHullCr"] >= 3, m)
            check(f"{scr}_layers_line_and_bait_card_show_the_same_drawing_unsqueezed", wide(m["lay"]) and wide(m["card"]) and bool(m["cardBox"]) and m["cardBox"][0] > m["cardBox"][1] * 1.4, m)
            await pg.screenshot(path=f"{OUT}/mark-{scr}.png"); check(f"no_page_errors_mark_{scr}", not errs, errs); await ctx.close()
        # the wide slot is what the map keeps clear: no label is placed over it (the mark's shape is its whole drawn box)
        ctx, pg, errs = await page()
        await tap(pg); await pg.evaluate("document.querySelector('#baitCard [data-bx]').click()"); await pg.wait_for_timeout(300)
        lap = await pg.evaluate("""(() => { const b = document.querySelector('.baiticon:not(.far) .bm'); if (!b) return { none: true }; const r = b.getBoundingClientRect(), hit = [];
          for (const e of document.querySelectorAll('.leaflet-tags-pane .lmt, .leaflet-tags-pane .buoytag, .leaflet-places-pane .plc span, .leaflet-tags-pane .lbl')) { const q = e.getBoundingClientRect();
            if (q.width && q.left < r.right - 1 && q.right > r.left + 1 && q.top < r.bottom - 1 && q.bottom > r.top + 1) hit.push(e.textContent.slice(0, 40)); }
          return { hit, box: [r.width, r.height] }; })()""")
        check("no_label_sits_on_the_wide_bait_mark", not lap.get("none") and not lap["hit"], lap)
        check("no_page_errors_mark_labels", not errs, errs); await ctx.close()
        try: icon = urllib.request.urlopen(BASE + "icons/bait-boat.webp"); got = (icon.status, len(icon.read()))
        except Exception as e: got = (str(e)[:80], 0)
        check("the_bait_boat_drawing_is_served", got[0] == 200 and got[1] > 2000, got)

        # ---- 6. a landing's sportboat pin already opens a card (not a note): the same checks as before, nothing changed
        ctx, pg, errs = await page()
        await pg.evaluate("(() => { const m = sfcT.countsL.getLayers()[0]; sfcT.map.setView(m.getLatLng(), 10, { animate: false }); sfcT.map.panBy([0, 120], { animate: false }); })()"); await pg.wait_for_timeout(600)
        n = await pg.evaluate("document.querySelectorAll('.landicon').length"); await pg.locator('.landicon .lmc').first.tap(); await pg.wait_for_timeout(500)
        v = await pg.evaluate("(() => { const c = document.querySelector('#landCard'); return { n: " + str(n) + ", open: !c.hidden, head: (c.querySelector('.lf-head strong') || {}).innerText, x: !!c.querySelector('[data-lx]'), toast: !document.querySelector('#toast').hidden, bait: !document.querySelector('#baitCard').hidden }; })()")
        check("a_landing_pin_opens_its_own_card_with_a_close_button_and_no_note", v["n"] > 0 and v["open"] and v["x"] and not v["toast"] and not v["bait"] and "landings" in v["head"], v)
        check("no_page_errors_landing", not errs, errs); await ctx.close()
        # ---- 8. the report as a link only ("linkOnly": true in bait.json; spec: "Credits and the bait link: the requirement"): the barges, the link and the
        # hours stay; no word of a report and no time shows anywhere, also when the file still holds one
        REPORT = re.compile(r"sardine|anchov|squid|inch|as of|last read|nothing listed|no bait (?:report|avail)|didn’t load", re.I)
        PLAN_BAIT = "[...document.querySelectorAll('#planOut li')].map(l => l.textContent).filter(t => /bait (at|stop)/i.test(t)).filter(t => /barge/i.test(t))"
        port = "n => { const s = document.querySelector('#port'), o = [...s.options].find(x => x.textContent === n); s.value = o.value; s.dispatchEvent(new Event('change', { bubbles: true })); }"
        for nm, ed in (("a_report_still_in_the_file", link_only), ("only_the_barges_in_the_file", link_only_bare)):
            ctx, pg, errs = await page(ed); await tap(pg); s = await S(pg)
            card = await pg.evaluate("document.querySelector('#baitCard').innerText")
            check(f"link_only_{nm}_the_card_points_to_the_barges_own_report", s["open"] and s["none"] == ["Today’s bait is in the barge’s own report"] and not s["bait"] and not REPORT.search(card.replace("Today’s bait is", "")), card)
            check(f"link_only_{nm}_the_card_keeps_the_link_the_note_and_go_to", s["src"] and s["src"]["h"] == "https://baitbarge.com/bait-report" and s["note"].startswith("Bait can change during the day. Boat access only.")
                  and [x["t"] for x in s["btns"] if x["a"] != "Close bait report"] == ["Go to", "All bait barges"] and (nm != "a_report_still_in_the_file" or "Open 24 hours" in s["note"]), s)
            if nm == "a_report_still_in_the_file": await pg.screenshot(path=f"{OUT}/card-link-only.png")
            await pg.evaluate(port, DP.replace(" bait barge", " Harbor")); await pg.click('#baitCard [data-ball]'); await pg.wait_for_timeout(900)
            v = await pg.evaluate("""(() => ({ sum: (document.querySelector('[data-card=bait] .hcsum') || {}).innerText, list: document.querySelector('#baitList').innerText, note: document.querySelector('#baitNote').innerText,
              link: [...document.querySelectorAll('#baitNote a')].map(a => a.getAttribute('href')), rows: document.querySelectorAll('#baitList .bait').length }))()""")
            check(f"link_only_{nm}_plans_card_names_the_barge_and_says_where_the_report_is", v["sum"] and "See today’s bait in its report" in v["sum"] and DP in v["sum"] and not REPORT.search(v["sum"]), v)
            check(f"link_only_{nm}_the_list_has_the_barges_and_the_link_and_no_report", v["rows"] == 3 and DP in v["list"] and not REPORT.search(v["list"]) and "https://baitbarge.com/bait-report" in v["link"] and v["note"].startswith("Today’s bait is in Everingham Bros. Bait Co.’s own report. Bait can change many times a day, and the barges are open around the clock, by boat only. Bait report ·") and not REPORT.search(v["note"]), v)
            if nm == "a_report_still_in_the_file": await pg.screenshot(path=f"{OUT}/plan-link-only.png")
            for harbor, want in (("Santa Barbara", "doesn’t post its bait online, and no bait barge within a run of it does"), ("Oceanside Harbor", "doesn’t post its bait online. The barges that do:")):
                await pg.evaluate(port, harbor); await pg.evaluate("0"); await pg.wait_for_timeout(400); l = await pg.evaluate("[document.querySelector('#baitList').textContent, document.querySelector('[data-card=bait] .hcsum').textContent]")
                check(f"link_only_{nm}_{harbor.split()[0].lower()}_reads_as_before", want in l[0] and not REPORT.search(l[0]) and l[1] == "No bait report near this harbor", l)
            check(f"no_page_errors_link_only_{nm}", not errs, errs); await ctx.close()
        for nm, ed, said in (("with_the_report", two_kinds, True), ("link_only", link_only, False)):   # the Trip Plan and what it shares
            ctx, pg, errs = await page(ed); await pg.evaluate("(() => { navigator.share = async d => { window.__shared = d.text; }; })()")
            await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(400)
            await pg.evaluate(port, "Dana Point Harbor"); await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15")
            n0 = await pg.evaluate("sfcT.plan.stamp()"); await pg.click("#planGo"); await plan_ready(pg, n0); await pg.wait_for_timeout(700)
            got = await pg.evaluate(PLAN_BAIT); await pg.click("#planShare"); await pg.wait_for_timeout(500); sh = await pg.evaluate("window.__shared || ''")
            check(f"trip_plan_{nm}_{'names_the_bait' if said else 'has_no_line_about_the_barges_bait'}", len(got) == 2 and "Bait at the Dana Point bait barge" in got[0] and "Bait stop" in got[1] if said else not got, got)
            check(f"shared_plan_{nm}_{'names_the_bait' if said else 'has_no_line_about_the_barges_bait'}", "Saltwater Dashboard" in sh and ("Bait (Dana Point bait barge)" in sh) == said and ("squid" in sh.lower()) == said, sh[-700:])
            check(f"no_page_errors_trip_plan_{nm}", not errs, errs); await ctx.close()
        # ---- 9. the mark comes while the app is open: an open card and a finished plan let go of the report too (review, Dec 28)
        ctx, pg, errs = await page(two_kinds); await pg.evaluate("(() => { navigator.share = async d => { window.__shared = d.text; }; })()")
        await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(400)
        await pg.evaluate(port, "Dana Point Harbor"); await plan_form(pg); await pg.select_option("#planFish", "Calico bass"); await pg.select_option("#planRange", "15")
        n0 = await pg.evaluate("sfcT.plan.stamp()"); await pg.click("#planGo"); await plan_ready(pg, n0); await pg.wait_for_timeout(700); had = await pg.evaluate(PLAN_BAIT)
        await pg.evaluate("location.hash = '#map'"); await pg.wait_for_timeout(700); await tap(pg); s = await S(pg); check("mark_arrives_first_there_is_a_report_on_the_card_and_in_the_plan", s["open"] and len(s["bait"]) == 3 and len(had) == 2, [s["bait"], had])
        await pg.evaluate("sfcT.refresh()"); await pg.wait_for_timeout(1500); s = await S(pg); kept = await pg.evaluate(PLAN_BAIT)
        check("mark_arrives_a_refresh_with_the_same_report_changes_neither", s["open"] and len(s["bait"]) == 3 and kept == had, [s["bait"], kept])
        body = bait(link_only); await pg.route("**/data/bait.json*", lambda r: r.fulfill(status=200, content_type="application/json", body=body))
        await pg.evaluate("sfcT.refresh()"); await pg.wait_for_timeout(1500); s = await S(pg); card = await pg.evaluate("document.querySelector('#baitCard').innerText")
        check("mark_arrives_the_open_card_drops_the_report", s["open"] and s["none"] == ["Today’s bait is in the barge’s own report"] and not s["bait"] and not s["when"] and not REPORT.search(card.replace("Today’s bait is", "")), card)
        out = await pg.evaluate("document.querySelector('#planOut').textContent"); check("mark_arrives_the_plan_made_with_the_report_goes_and_says_so", not await pg.evaluate(PLAN_BAIT) and "The bait report has changed. Make a new plan." in out and not await pg.evaluate("!!document.querySelector('#planShare')"), out[:400])
        await pg.click("#baitCard [data-bx]"); await pg.evaluate("sfcT.refresh()"); await pg.wait_for_timeout(1500); await pg.evaluate("(document.querySelector('.tabs [data-tab=trip]') || document.querySelector('.tabs [data-tab=today]')).click()"); await pg.wait_for_timeout(400); await plan_form(pg)
        n0 = await pg.evaluate("sfcT.plan.stamp()"); await pg.click("#planGo"); await plan_ready(pg, n0); await pg.wait_for_timeout(700); await pg.evaluate("sfcT.refresh()"); await pg.wait_for_timeout(1500); await pg.click("#planShare"); await pg.wait_for_timeout(500); sh = await pg.evaluate("window.__shared || ''")
        check("mark_arrives_a_new_plan_stays_and_shares_no_report", "Saltwater Dashboard" in sh and "Bait (Dana Point bait barge)" not in sh and "squid" not in sh.lower(), sh[-500:])
        check("no_page_errors_mark_arrives", not errs, errs); await ctx.close()
        await b.close()
    print(f"{passes} passed, {len(fails)} failed" + (f": {fails}" if fails else "")); sys.exit(1 if fails else 0)
asyncio.run(main())
