"""Track lines stay on the map until the track is deleted (spec: "Track lines stay until deleted"; Kyle, Dec 23, 2026).
Also that nothing drops a track or cuts it short: a full phone, a database that won't open, the app killed while recording, very long tracks,
backup and restore; and that no track ever leaves the phone. Every track here is made up.
    python3 tools/run_gate.py --only test_track_lines.py"""
import asyncio, datetime, json, os, sys
from playwright.async_api import async_playwright
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('TRACK_SHOTS', '/tmp/track-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
GPS = """(() => { let ok = null, bad = null; const g = { watchPosition(a, b) { ok = a; bad = b; return 7; }, clearWatch() { ok = bad = null; }, getCurrentPosition(a, b) { b({ code: 2 }); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 9, accuracy = 6) => { if (ok) ok({ coords: { latitude: lat, longitude: lon, accuracy, speed, heading: 0 }, timestamp: Date.now() }); return !!ok; }; })();"""
# the lines and dots really drawn in the tracks' own colors, the switch and the list, as a person sees them
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', $ = s => document.querySelector(s);
  const p = [...document.querySelectorAll('.leaflet-trk-pane path')].filter(e => (e.getAttribute('d') || '').length > 6), line = p.filter(e => (e.getAttribute('stroke') || '').toLowerCase() === '#ff7a1a'), dots = p.filter(e => ['#0f8a5f', '#d61f45'].includes((e.getAttribute('fill') || '').toLowerCase()));
  const b = document.querySelector('#optPanel [data-opt=lTracks]');
  return { lines: line.length, widths: line.map(e => +e.getAttribute('stroke-width')).sort(), dots: dots.length, len: line.map(e => e.getAttribute('d').length), chip: b ? { hidden: b.hidden || getComputedStyle(b).display === 'none', on: b.classList.contains('on'), pressed: b.getAttribute('aria-pressed'), text: b.textContent.trim() } : null,
    rows: [...document.querySelectorAll('#trackList li')].map(li => ({ t: li.textContent.replace(/\\s+/g, ' ').trim(), b: [...li.querySelectorAll('button')].map(x => (x.getAttribute('aria-label') || x.textContent).trim()) })), toast: vis($('#toast')) ? $('#toast').textContent : '', n: sfcT.tracksNow.length, pts: sfcT.tracksNow.map(t => t.pts.length), sheet: $('#sheet').dataset.state }; })()"""
# what's really in the phone's larger database, read straight from it
STORED = """() => new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onupgradeneeded = () => q.transaction.abort(); q.onerror = () => r(null); q.onsuccess = () => { const db = q.result, tx = db.transaction(['tracks', 'live']), a = tx.objectStore('tracks').getAll(), l = tx.objectStore('live').getAll(); tx.oncomplete = () => { db.close(); r({ tracks: a.result.map(t => ({ id: t.id, n: t.pts.length, off: !!t.off })), live: l.result.length }); }; }; })"""
SMALL = "() => ({ tracks: (JSON.parse(localStorage.getItem('sfc.tracks') || '[]')).map(t => [t.id, t.pts.length]), live: localStorage.getItem('sfc.trackLive') })"
FILL = "() => { let i = 0, size = 200000; while (size > 50) { try { localStorage.setItem('junk' + i, 'x'.repeat(size)); i++; } catch (e) { size = Math.floor(size / 2); } } return i; }"
UNFILL = "() => { for (const k of Object.keys(localStorage)) if (k.startsWith('junk')) localStorage.removeItem(k); }"
NODB = "(() => { const o = IDBFactory.prototype.open; IDBFactory.prototype.open = function (n, v) { if (n === 'sfc-tracks' && !window.__dbok) throw new DOMException('blocked for the test', 'UnknownError'); return o.call(this, n, v); }; })();"
HANG = "(() => { const o = IDBFactory.prototype.open; IDBFactory.prototype.open = function (n, v) { if (n === 'sfc-tracks') return {}; return o.call(this, n, v); }; })();"
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def track(i, n=60, lat=33.40, day=1, **more):
    start = int(datetime.datetime(2026, 12, day, 14, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    return {"id": f"t{i}", "name": f"Track Dec {day}", "start": start, "pts": [[round(lat + k * .0008, 6), round(-117.74 + (k % 7) * .0012 + i * .01, 6), k * 20, 9.1] for k in range(n)], "dist": 3.21, "dur": (n - 1) * 20, **more}

async def main():
    only = os.environ.get('ONLY', '')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        class Page: pass
        async def ready(pg):
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            for _ in range(100):
                if await pg.evaluate("() => !sfcT.trk || sfcT.trk.ready()"): break
                await pg.wait_for_timeout(100)
            await pg.evaluate("document.querySelector('#mapTile').click()"); await pg.evaluate("void sfcT.map.setView([33.42, -117.72], 11, { animate: false })"); await pg.wait_for_timeout(500)
        async def page(tracks=(), state=None, vp=(390, 844), init="", small=None, seen=None):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=vp[0] < 1000, has_touch=vp[0] < 1000, reduced_motion='reduce', timezone_id='America/Los_Angeles', service_workers='block', accept_downloads=True)
            put = {"sfc.test": "1", "sfc.portSet": "1", "sfc.ver": '"9.9.9"', "sfc.tipsSeen": "1", "sfc.bkNudge": "9999999999999", "sfc.lastBackup": "9999999999999", "sfc.state": json.dumps({'port': 2, 'mode': 'temps', 'counts': False, **(state or {})}), **({"sfc.tracks": json.dumps(list(tracks))} if tracks else {}), **(small or {})}
            await ctx.add_init_script(GPS + init + f"if (location.protocol !== 'about:' && !localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries({json.dumps(put)})) localStorage.setItem(k, v);")
            pg = await ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:200])); await pg.clock.install(time=FIX)
            async def net(r):
                q = r.request
                if q.url.startswith(BASE): await r.continue_(); return
                if seen is not None: seen.append(q.url + " " + (q.post_data or ""))
                if "web3forms" in q.url: await r.fulfill(status=200, content_type="application/json", body='{"success":true}', headers={"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*"})
                else: await r.abort()
            await pg.route('**/*', net); await pg.goto(BASE); await ready(pg); return ctx, pg
        async def st(pg, ms=300): await pg.wait_for_timeout(ms); return await pg.evaluate(STATE)
        async def reopen(pg): await pg.goto("about:blank"); await pg.goto(BASE); await ready(pg); return await st(pg)   # the page is gone at once, as when the phone kills the app
        async def js(pg, sel, ms=300): await pg.evaluate("s => document.querySelector(s).click()", sel); return await st(pg, ms)
        async def drive(pg, n, lat=33.40, lon=-117.70):
            for i in range(n): await pg.clock.run_for(1000); await pg.evaluate("a => window.__fix(...a)", [lat + i * .0004, lon])
        async def record(pg, n, **k): await js(pg, "#btnTrack", 100); await drive(pg, n, **k)
        async def rowbtn(pg, name, row=0, ms=400):
            r = await pg.evaluate("""([row, name]) => { const li = document.querySelectorAll('#trackList li')[row], b = li && [...li.querySelectorAll('button')].find(x => (x.getAttribute('aria-label') || x.textContent).trim() === name); if (b) b.click(); return !!b; }""", [row, name])
            if not r: check(f"a_{name}_button_in_the_tracks_list", False, (await st(pg, 0))["rows"])
            return await st(pg, ms)
        async def close(ctx, pg, name): check(f"{name}_no_page_errors", not pg.errs, pg.errs[:3]); await ctx.close()

        async def stays():
            ctx, pg = await page(); s = await st(pg); check("no_tracks_no_lines_and_no_switch", s["lines"] == 0 and (not s["chip"] or s["chip"]["hidden"]), [s["lines"], s["chip"]])
            await record(pg, 12); s = await js(pg, "#btnTrack", 500); check("a_finished_track_is_drawn", s["lines"] == 1 and s["dots"] == 2, s); check("its_switch_is_there_and_on", s["chip"] and not s["chip"]["hidden"] and s["chip"]["on"] and s["chip"]["text"] == "Tracks", s["chip"])
            s = await reopen(pg); check("its_line_is_there_after_a_restart", s["lines"] == 1 and s["pts"] == [12] and s["dots"] == 2, s); d = await pg.evaluate(STORED); check("it_is_in_the_larger_database", d and [t["n"] for t in d["tracks"]] == [12] and d["live"] == 0, d)
            m = await pg.evaluate(SMALL); check("nothing_of_it_left_in_the_small_store", not m["tracks"] and not m["live"], m)
            s = await rowbtn(pg, "Hide"); check("hide_takes_the_line_off", s["lines"] == 0 and s["n"] == 1, s); s = await reopen(pg); check("a_hidden_line_stays_hidden", s["lines"] == 0 and s["n"] == 1 and "Show" in s["rows"][0]["b"], s)
            s = await rowbtn(pg, "Show"); check("show_brings_it_back", s["lines"] == 1, s); s = await reopen(pg); check("and_it_stays_back", s["lines"] == 1 and "Hide" in s["rows"][0]["b"], s)
            s = await rowbtn(pg, "Delete"); check("delete_takes_it_away_and_offers_undo", s["lines"] == 0 and s["n"] == 0 and "Undo" in s["toast"], s); s = await js(pg, "#toast .undo"); check("undo_brings_it_back", s["lines"] == 1 and s["pts"] == [12], s)
            s = await reopen(pg); check("an_undone_delete_is_there_after_a_restart", s["lines"] == 1 and s["pts"] == [12], s); await rowbtn(pg, "Delete"); s = await reopen(pg); check("a_deleted_track_never_comes_back", s["lines"] == 0 and s["n"] == 0, s); await close(ctx, pg, "stays")

        async def before():   # tracks saved by the app before this update
            ts = [track(1, day=1), track(2, day=3), track(3, day=5)]; ctx, pg = await page(ts); s = await st(pg); check("older_tracks_are_drawn_after_the_update", s["lines"] == 3 and s["n"] == 3, s)
            check("the_newest_is_bold_with_dots_the_others_thin", s["dots"] == 2 and len(s["widths"]) == 3 and s["widths"][2] >= 3 and s["widths"][1] < 2.2, [s["widths"], s["dots"]]); check("the_newest_is_first_in_the_list", s["rows"] and "Dec 5" in s["rows"][0]["t"] and "Dec 1" in s["rows"][2]["t"], s["rows"])
            await pg.wait_for_timeout(600); d = await pg.evaluate(STORED); check("they_are_copied_to_the_larger_database", d and sorted(t["id"] for t in d["tracks"]) == ["t1", "t2", "t3"], d); m = await pg.evaluate(SMALL); check("the_older_copy_stays_for_the_previous_version", [x[0] for x in m["tracks"]] == ["t1", "t2", "t3"], m)
            s = await reopen(pg); check("not_doubled_after_a_restart", s["n"] == 3 and s["lines"] == 3, s)
            await pg.evaluate("void sfcT.map.setView([32.6, -117.3], 9, { animate: false })"); s = await rowbtn(pg, "Go", 2, 900); c = await pg.evaluate("[sfcT.map.getCenter().lat, sfcT.map.getCenter().lng]")
            check("go_moves_the_map_to_the_track", abs(c[0] - 33.4236) < .02 and abs(c[1] + 117.726) < .02 and s["sheet"] == "closed", [c, s["sheet"]]); await pg.evaluate("void sfcT.map.setView([33.42, -117.72], 11, { animate: false })"); s = await st(pg); check("and_makes_it_the_bold_one", s["widths"][2] >= 3 and s["dots"] == 2, s["widths"])
            s = await rowbtn(pg, "Hide", 1); await rowbtn(pg, "Delete", 2); s = await reopen(pg); check("hide_and_delete_hold_for_older_tracks_too", s["n"] == 2 and s["lines"] == 1, s); m = await pg.evaluate(SMALL); check("the_deleted_one_left_the_older_copy", [x[0] for x in m["tracks"]] == ["t2", "t3"], m); await close(ctx, pg, "before")

        async def switch():
            ctx, pg = await page([track(1, day=1), track(2, day=3)]); s = await js(pg, "#optPanel [data-opt=lTracks]"); check("one_switch_hides_every_line", s["lines"] == 0 and s["n"] == 2 and not s["chip"]["on"] and s["chip"]["pressed"] == "false", s); s = await reopen(pg); check("the_switch_is_remembered", s["lines"] == 0 and not s["chip"]["on"], s)
            await record(pg, 8, lat=33.41); s = await st(pg); check("the_line_being_recorded_still_shows", s["lines"] == 1, s); s = await js(pg, "#btnTrack", 500); check("saved_with_the_switch_off_says_so", s["lines"] == 0 and s["n"] == 3 and "Track lines are off" in s["toast"], s)
            await rowbtn(pg, "Go"); await pg.evaluate("void sfcT.map.setView([33.42, -117.72], 11, { animate: false })"); s = await st(pg); check("go_turns_the_switch_back_on", s["lines"] == 3 and s["chip"]["on"], s); box = await pg.evaluate("[document.querySelector('#lTracks').checked, document.querySelector('#lMarks').checked]"); check("all_layers_has_its_own_box", box == [True, True], box)
            s = await js(pg, "#lMarks"); check("spots_and_routes_off_leaves_tracks", s["lines"] == 3, s); await pg.evaluate("document.querySelector('#hideBtn').click()"); s = await st(pg); check("hide_my_stuff_hides_them_too", s["lines"] == 0, s); await close(ctx, pg, "switch")
            ctx, pg = await page([track(1)], state={"marks": False}); s = await st(pg); check("someone_who_had_the_old_box_off_starts_off", s["lines"] == 0 and not s["chip"]["on"], s); await close(ctx, pg, "old_box")

        async def killed():
            ctx, pg = await page(); await record(pg, 14); s = await reopen(pg); check("killed_while_recording_keeps_every_point", s["pts"] == [14] and s["lines"] == 1 and "unfinished" in s["toast"], s)
            await record(pg, 87, lat=33.36); s = await reopen(pg); check("also_a_longer_one", sorted(s["pts"]) == [14, 87] and s["lines"] == 2, s); d = await pg.evaluate(STORED); m = await pg.evaluate(SMALL); check("and_leaves_nothing_behind", d and d["live"] == 0 and not m["live"], [d, m])
            s = await reopen(pg); check("saved_once_only", len(s["pts"]) == 2, s["pts"]); t = await pg.evaluate("(() => { const t = sfcT.tracksNow[1]; return [t.dist, t.dur, t.pts[t.pts.length - 1][2], t.pts.every((p, i, a) => !i || p[2] > a[i - 1][2])]; })()"); check("with_its_distance_and_time", abs(t[0] - 86 * .024) < .05 and t[1] == t[2] and t[3], t); await close(ctx, pg, "killed")
            old = {"start": 1796900000000, "pts": track(1, 23)["pts"], "dist": 1.5}; ctx, pg = await page(small={"sfc.trackLive": json.dumps(old)}); s = await st(pg); check("one_left_by_the_previous_version_is_saved_too", s["pts"] == [23] and s["lines"] == 1, s); await close(ctx, pg, "old_live")

        async def full():
            ctx, pg = await page([track(1)]); await pg.evaluate(FILL); await record(pg, 60); s = await js(pg, "#btnTrack", 700); check("a_full_small_store_still_saves_the_track", s["n"] == 2 and "Not saved" not in s["toast"] and "Saved" in s["toast"], s["toast"]); s = await reopen(pg); check("whole_after_a_restart", sorted(s["pts"]) == [60, 60], s["pts"]); await close(ctx, pg, "full")
            ctx, pg = await page(init=NODB); await record(pg, 40); s = await js(pg, "#btnTrack", 700); check("no_database_uses_the_small_store", "Saved" in s["toast"] and "Not saved" not in s["toast"], s["toast"]); s = await reopen(pg); check("and_the_line_stays", s["pts"] == [40] and s["lines"] == 1, s); await record(pg, 31, lat=33.35); s = await reopen(pg); check("killed_with_no_database_too", sorted(s["pts"]) == [31, 40], s["pts"])
            r = await pg.evaluate("(document.querySelector('#trackList').textContent + '')"); check("the_list_says_it_couldnt_open_them", "Couldn’t open" in r and "aren’t deleted" in r, r[:200]); await pg.evaluate("window.__dbok = 1; document.dispatchEvent(new Event('visibilitychange'))"); s = await st(pg, 900); check("it_tries_again_when_the_app_is_looked_at", "Couldn’t open" not in s["rows"][0]["t"] and s["n"] == 2, s["rows"][:1]); await close(ctx, pg, "nodb")
            ctx, pg = await page(init=NODB); await pg.evaluate(FILL); await record(pg, 8); s = await st(pg); await drive(pg, 22, lat=33.41); pill = await pg.evaluate("document.querySelector('#recPill').innerText"); check("neither_store_works_and_it_says_so_while_recording", "isn’t being saved" in s["toast"] and "not saving" in pill, [s["toast"], pill]); s = await js(pg, "#btnTrack", 700); check("and_at_the_end", "Not saved" in s["toast"] and s["n"] == 1 and s["lines"] == 1, s)
            await pg.evaluate(UNFILL); await record(pg, 12, lat=33.35); s = await js(pg, "#btnTrack", 700); check("once_there_is_room_both_are_saved", s["n"] == 2, s); s = await reopen(pg); check("the_first_wasnt_overwritten_by_the_second", sorted(s["pts"]) == [12, 30], s["pts"]); await close(ctx, pg, "neither")
            ctx, pg = await page([track(1)], init=HANG); await pg.clock.run_for(20000); s = await st(pg, 500); check("a_database_that_never_answers_doesnt_hold_the_tracks_up", s["lines"] == 1, s); await close(ctx, pg, "hang")

            # room for the recording's own pieces but not for a second copy of it beside them, then the app is killed before anything else
            ctx, pg = await page(init=NODB); await pg.evaluate(FILL); await pg.evaluate("() => { const k = Object.keys(localStorage).filter(x => x.startsWith('junk')).pop(); for (const j of Object.keys(localStorage)) if (j.startsWith('junk') && localStorage[j].length < 3200) localStorage.removeItem(j); localStorage.setItem('junkz', 'x'); const n = (() => { let a = 0; for (let s = 6000; s > 20; s = Math.floor(s / 2)) { try { localStorage.setItem('junkz', 'x'.repeat(a + s)); a += s; } catch (e) {} } return a; })(); localStorage.setItem('junkz', 'x'.repeat(Math.max(1, n - 2600))); }")
            await record(pg, 50); s = await js(pg, "#btnTrack", 700); s = await reopen(pg); check("room_for_one_copy_is_enough", s["pts"] == [50], [s["pts"], s["toast"]]); await close(ctx, pg, "one_copy")

        async def broken():   # iPhones drop the database's connection now and then while an app is open
            ctx, pg = await page(); await record(pg, 60); n = await pg.evaluate("sfcT.trk ? sfcT.trk.cut() : -1"); await drive(pg, 60, lat=33.43); await pg.wait_for_timeout(400); s = await js(pg, "#btnTrack", 700); s = await reopen(pg); check("a_dropped_connection_loses_nothing", s["pts"] == [120], [n, s["pts"]]); await close(ctx, pg, "broken")

        async def long():
            n = 60000; ctx, pg = await page(); gpx = "<?xml version='1.0'?><gpx version='1.1'><trk><name>Long</name><trkseg>" + "".join(f"<trkpt lat='{33.0 + i * 9e-6:.6f}' lon='{-117.74 + (i % 40) * 2e-5 + (i // 6000 % 2) * .01:.6f}'/>" for i in range(n)) + "</trkseg></trk></gpx>"
            await pg.evaluate("async t => { await sfcT.imp.gpx(t); }", gpx); s = await st(pg, 800); check("a_60000_point_file_comes_in_whole", s["pts"] == [n], [s["pts"], s["toast"]]); s = await reopen(pg); check("and_is_whole_after_a_restart", s["pts"] == [n] and s["lines"] == 1, s["pts"])
            v = await pg.evaluate("sfcT.trk ? sfcT.trk.drawn() : null"); check("only_the_points_you_could_see_are_drawn", v and 2 <= v[0] <= 20000, v)
            async with pg.expect_download() as dl: await pg.evaluate("document.querySelector('#setBackup').click()")
            path = f"{OUT}/backup.json"; await (await dl.value).save_as(path); bk = json.load(open(path)); check("a_backup_holds_every_point", [len(t["pts"]) for t in bk["tracks"]] == [n], [len(t["pts"]) for t in bk["tracks"]]); os.remove(path); await close(ctx, pg, "long")

        async def backup():
            ctx, pg = await page([track(1, day=1, off=True), track(2, day=3)]); await pg.wait_for_timeout(500)
            async with pg.expect_download() as dl: await pg.evaluate("document.querySelector('#setBackup').click()")
            path = f"{OUT}/backup2.json"; await (await dl.value).save_as(path); text = open(path).read(); os.remove(path); await close(ctx, pg, "backup_a")
            ctx, pg = await page(); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", text); s = await st(pg, 600); check("a_restore_brings_tracks_and_what_was_hidden", s["n"] == 2 and s["lines"] == 1 and "2 tracks" in s["toast"], s); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", text); s = await reopen(pg); check("twice_adds_nothing_and_it_lasts", s["n"] == 2 and s["lines"] == 1, s); await close(ctx, pg, "backup_b")
            ctx, pg = await page(init=NODB); got = []; pg.on("download", lambda d: got.append(d)); await pg.evaluate("document.querySelector('#setBackup').click()"); s = await st(pg, 1200); check("no_backup_when_the_tracks_cant_be_read", not got and "Couldn’t read your tracks" in s["toast"], [len(got), s["toast"]]); await close(ctx, pg, "backup_c")

        async def private():   # nothing the app sends holds a track's place
            seen, lat, lon = [], "33.417", "-117.717"; t = track(1); t["pts"] = [[33.4171 + k * 1e-5, -117.7171 - k * 1e-5, k * 9, 3.1] for k in range(60)]; ctx, pg = await page([t], seen=seen, init="window.__shared = []; Navigator.prototype.share = async d => { window.__shared.push(JSON.stringify(d)); }; Navigator.prototype.canShare = () => false; navigator.clipboard && (navigator.clipboard.writeText = async d => { window.__shared.push(d); });")
            await pg.evaluate("void sfcT.map.setView([32.9, -117.6], 9, { animate: false })"); await record(pg, 5, lat=33.4171, lon=-117.7171); await js(pg, "#btnTrack", 500); await pg.evaluate("void sfcT.map.setView([32.9, -117.6], 9, { animate: false })"); await pg.evaluate("document.querySelector('[data-fb]').click()"); await pg.wait_for_timeout(300); await pg.fill("#fbText", "a made-up note"); await js(pg, "#fbKind button"); await js(pg, "#fbSend", 900)
            g = await pg.evaluate("JSON.stringify(sfcT.chat.out())"); sh = await pg.evaluate("window.__shared.join(' ')"); fb = [x for x in seen if "web3forms" in x]; check("feedback_was_really_sent", len(fb) == 1, len(fb)); bad = [x[:200] for x in [*seen, g, sh] if lat in x and lon in x or "Track Dec" in x or '"pts"' in x]; check("no_track_in_anything_sent_or_shared", not bad, bad[:3]); await close(ctx, pg, "private")

        async def fits():
            async def one(w, h, k):
                ctx, pg = await page([track(1, day=1), track(2, day=3, off=True)], state=LOOKS[k], vp=(w, h)); await js(pg, "#btnLayers", 400); await pg.screenshot(path=f"{OUT}/layers-{w}-{k}.png")
                r = await pg.evaluate("""[...document.querySelectorAll('#tempOpts button')].map(b => { const q = b.getBoundingClientRect(), t = document.createRange(); t.selectNodeContents(b); const x = t.getBoundingClientRect(); return [b.textContent, Math.round(q.left), Math.round(q.right), Math.round(q.height), +(x.left - q.left).toFixed(1), +(q.right - x.right).toFixed(1)]; })""")
                check(f"layers_row_fits_{w}_{k}", len(r) == 5 and all(x[1] >= 0 and x[2] <= w and x[3] >= 44 and x[4] >= 2 and x[5] >= 2 for x in r), r); await js(pg, "#optClose"); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#trackList').previousElementSibling.scrollIntoView()"); await pg.wait_for_timeout(200); await pg.screenshot(path=f"{OUT}/list-{w}-{k}.png")
                r = await pg.evaluate("""(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
                  return [...document.querySelectorAll('#trackList li')].map(li => { const bs = [...li.querySelectorAll('button')], q = bs.map(b => b.getBoundingClientRect()), a = bs.map(b => { const c = getComputedStyle(b), x = lum(rgb(c.color)), y = lum(rgb(c.backgroundColor)); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); });
                    return { n: bs.length, right: Math.max(...q.map(x => x.right)), hit: Math.min(...bs.map((b, i) => { let up = 0, dn = 0; const x = q[i].left + q[i].width / 2, m = q[i].top + q[i].height / 2; while (up < 40 && b.contains(document.elementFromPoint(x, m - up - 1))) up++; while (dn < 40 && b.contains(document.elementFromPoint(x, m + dn + 1))) dn++; return up + dn; })), w: Math.min(...q.map(x => x.width)), gap: Math.min(...q.slice(1).map((x, i) => x.left - q[i].right)), ink: Math.min(...a), name: li.querySelector('.t').getBoundingClientRect().width }; }); })()""")
                check(f"track_list_fits_{w}_{k}", len(r) == 2 and all(x["n"] == 4 and x["right"] <= w and x["hit"] >= 42 and x["w"] >= 40 and x["gap"] >= 6 and x["ink"] >= 4.5 and x["name"] > w * .6 for x in r), r); await close(ctx, pg, f"fits_{w}_{k}")
            for w, h, k in ((320, 568, "day"), (320, 568, "nv"), (375, 667, "sun"), (390, 844, "night"), (430, 932, "day")): await one(w, h, k)

        async def many():
            def big(i): t = track(i, day=1 + i % 20); t["pts"] = [[round(33.2 + (k % 1500) * 2e-4 + i * .003, 6), round(-117.8 + (k // 1500) * .02 + (k * 7 % 13) * 4e-6, 6), k, 15.0] for k in range(6000)]; t["id"] = f"b{i}"; return t
            MOVE = "() => { const m = sfcT.map, t0 = performance.now(); for (let i = 0; i < 6; i++) m.setView([33.4 + i * .01, -117.7], 10 + i % 2, { animate: false }); return Math.round((performance.now() - t0) / 6); }"
            ctx, pg = await page(); none = await pg.evaluate(MOVE); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", json.dumps({"app": "socal-fish-charts", "v": 1, "tracks": [big(i) for i in range(50)]})); s = await st(pg, 800); s = await reopen(pg); check("fifty_long_tracks_are_kept", s["n"] == 50 and s["lines"] >= 45, [s["n"], s["lines"]]); await pg.evaluate(MOVE); lots = await pg.evaluate(MOVE)
            check("fifty_long_tracks_dont_slow_the_map", lots - none < 120, [none, lots]); print("  one map move, ms: none", none, "fifty", lots); d = await pg.evaluate("sfcT.trk ? sfcT.trk.time() : null"); print("  first drawing, ms:", d); await close(ctx, pg, "many")

        jobs = [("stays", stays), ("before", before), ("switch", switch), ("killed", killed), ("full", full), ("broken", broken), ("long", long), ("backup", backup), ("private", private), ("fits", fits)]
        gate = asyncio.Semaphore(4)
        async def run(name, f):
            if only and name not in only.split(','): return
            async with gate:
                try: await f()
                except Exception as e: check(f"{name}_ran_to_the_end", False, str(e)[:500])
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await run("many", many); await b.close()   # (the timing on its own)
    print(f"{passes} passed, {len(fails)} failed"); print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0
sys.exit(asyncio.run(main()))
