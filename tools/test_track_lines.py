"""Track lines stay on the map until the track is deleted (spec: "Track lines stay until deleted"; Kyle, Dec 23, 2026).
Also that nothing drops a track or cuts it short: a full phone, a database that won't open, the app killed while recording, very long tracks,
backup and restore; and that no track ever leaves the phone. Every track here is made up.
Run in two halves, so neither runs into its time limit on a slow computer: this file, and test_track_store.py, which runs the parts named in STORE.
    python3 tools/run_gate.py --only test_track_lines.py --only test_track_store.py        (ONLY=iphone,late in front: just those parts, of either half)"""
import asyncio, datetime, json, os, sys, time
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
HALF = os.environ.get('TRACK_HALF', 'lines')   # 'store' from test_track_store.py
STORE = ('iphone', 'refused', 'restarts', 'late', 'store', 'broken', 'tabs')   # the phone's storage fails, or two things use it at once; every other part is in 'lines'
OUT = os.environ.get('TRACK_SHOTS', '/tmp/track-shots') + ('-store' if HALF == 'store' else ''); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
GPS = """(() => { let ok = null, bad = null; const g = { watchPosition(a, b) { ok = a; bad = b; return 7; }, clearWatch() { ok = bad = null; }, getCurrentPosition(a, b) { b({ code: 2 }); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g });
  window.__fix = (lat, lon, speed = 9, accuracy = 6) => { if (ok) ok({ coords: { latitude: lat, longitude: lon, accuracy, speed, heading: 0 }, timestamp: Date.now() }); return !!ok; }; })();"""
# the lines and dots really drawn in the tracks' own colors, the switch and the list, as a person sees them
STATE = """(() => { const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden', $ = s => document.querySelector(s);
  const p = [...document.querySelectorAll('.leaflet-trk-pane path')].filter(e => (e.getAttribute('d') || '').length > 6), line = p.filter(e => (e.getAttribute('stroke') || '').toLowerCase() === '#ff7a1a').flatMap(e => e.getAttribute('d').split('M').filter(x => x.length > 5).map(() => e)), dots = p.filter(e => ['#0f8a5f', '#d61f45'].includes((e.getAttribute('fill') || '').toLowerCase()));
  const b = document.querySelector('#optPanel [data-opt=lTracks]');
  return { lines: line.length, widths: line.map(e => +e.getAttribute('stroke-width')).sort(), dots: dots.length, chip: b ? { hidden: b.hidden || getComputedStyle(b).display === 'none', on: b.classList.contains('on'), pressed: b.getAttribute('aria-pressed'), text: b.textContent.trim() } : null,
    rows: [...document.querySelectorAll('#trackList li')].map(li => ({ t: li.textContent.replace(/\\s+/g, ' ').trim(), b: [...li.querySelectorAll('button')].map(x => x.textContent.trim()) })), toast: vis($('#toast')) ? $('#toast').textContent : '', n: sfcT.tracksNow.length, pts: sfcT.tracksNow.map(t => t.pts.length), sheet: $('#sheet').dataset.state }; })()"""
# what's really in the phone's larger database, read straight from it
STORED = """() => new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onupgradeneeded = () => q.transaction.abort(); q.onerror = () => r(null); q.onsuccess = () => { const db = q.result, tx = db.transaction(['tracks', 'live']), a = tx.objectStore('tracks').getAll(), l = tx.objectStore('live').getAll(); tx.oncomplete = () => { db.close(); r({ tracks: a.result.map(t => ({ id: t.id, n: t.pts.length })), live: l.result.length }); }; }; })"""
SMALL = "() => ({ tracks: (JSON.parse(localStorage.getItem('sfc.tracks') || '[]')).map(t => [t.id, t.pts.length]), live: localStorage.getItem('sfc.trackLive') || Object.keys(localStorage).filter(k => k.startsWith('sfc.tail.')).join() })"
FILL = "() => { let i = 0, size = 200000; while (size > 50) { try { localStorage.setItem('junk' + i, 'x'.repeat(size)); i++; } catch (e) { size = Math.floor(size / 2); } } return i; }"
UNFILL = "() => { for (const k of Object.keys(localStorage)) if (k.startsWith('junk')) localStorage.removeItem(k); }"
# a database that misbehaves on cue, set before a start through localStorage 'fault' or while the app runs through __f: failOpen, hangOpen (never answers) and lateOpen
# (answers when __late() is called) are how many opens do that; putFail refuses writes as a full phone does. The older NODB: it never opens until __dbok
CTL = """(() => { const o = IDBFactory.prototype.open, f = window.__f = { failOpen: 0, hangOpen: 0, lateOpen: 0, putFail: 0, readFail: 0 }, held = []; try { Object.assign(f, JSON.parse(localStorage.getItem('fault') || '{}')); localStorage.removeItem('fault'); } catch (e) {}
  window.__late = () => { const n = held.length; held.splice(0).forEach(g => g()); return n; };
  IDBFactory.prototype.open = function (n, v) { if (n !== 'sfc-tracks' || !v) return o.call(this, n, v); if (f.failOpen > 0) { f.failOpen--; throw new DOMException('blocked for the test', 'UnknownError'); } if (f.hangOpen > 0) { f.hangOpen--; return {}; }
    if (f.lateOpen > 0) { f.lateOpen--; const fake = {}; held.push(() => { const r = o.call(this, n, v); r.onupgradeneeded = () => { fake.result = r.result; fake.onupgradeneeded && fake.onupgradeneeded(); }; r.onsuccess = () => { fake.result = r.result; fake.onsuccess && fake.onsuccess(); }; }); return fake; } return o.call(this, n, v); };
  const p = IDBObjectStore.prototype.put; IDBObjectStore.prototype.put = function (...a) { const r = p.apply(this, a), t = this.transaction; if (f.putFail && t.db.name === 'sfc-tracks') queueMicrotask(() => { try { t.abort(); } catch (e) {} }); return r; }; })();"""
FAULT = "f => localStorage.setItem('fault', JSON.stringify(f))"
NODB = CTL.replace("failOpen: 0", "failOpen: 1e9")
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:900] if info is not None else ''}", flush=True)
def np36(n):   # the id the app gives a recording: its start in base 36
    out = ""
    while n: n, r = divmod(n, 36); out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
    return out
def track(i, n=60, lat=33.40, day=1, **more):
    start = int(datetime.datetime(2026, 12, day, 14, tzinfo=datetime.timezone.utc).timestamp() * 1000)
    return {"id": f"t{i}", "name": f"Track Dec {day}", "start": start, "pts": [[round(lat + k * .0008, 6), round(-117.74 + (k % 7) * .0012 + i * .01, 6), k * 20, 9.1] for k in range(n)], "dist": 3.21, "dur": (n - 1) * 20, **more}

async def main():
    only = os.environ.get('ONLY', '')
    GPX, BACK = "async t => { await sfcT.imp.gpx(t); }", "async t => { await sfcT.imp.restore(t); }"
    WPT = "<?xml version='1.0'?><gpx version='1.1'><wpt lat='33.%s' lon='-117.7'><name>A made-up spot with a good long name for this test</name></wpt></gpx>"
    def bak(ts): return json.dumps({"app": "socal-fish-charts", "v": 1, "tracks": ts})
    async def saved(pg):   # the backup file the button makes
        async with pg.expect_download(timeout=9000) as dl: await pg.evaluate("document.querySelector('#setBackup').click()")
        path = f"{OUT}/backup-{id(pg)}.json"; await (await dl.value).save_as(path); return path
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
        async def said(pg, word, most=9000): return await patient.heard(pg, word, most)   # every message a person could see since patient.hear(), once one with this word has shown (or the time is up)
        async def reopen(pg): await pg.goto("about:blank"); await pg.goto(BASE); await ready(pg); return await st(pg)   # the page is gone at once, as when the phone kills the app
        async def js(pg, sel, ms=300): await pg.evaluate("s => document.querySelector(s).click()", sel); return await st(pg, ms)
        async def drive(pg, n, lat=33.40, lon=-117.70):
            for i in range(n): await pg.clock.run_for(1000); await pg.evaluate("a => window.__fix(...a)", [lat + i * .0004, lon])
        async def record(pg, n, **k): await js(pg, "#btnTrack", 100); await drive(pg, n, **k)
        async def rowbtn(pg, name, row=0, ms=400, *, native=False):
            r = await pg.evaluate("""([row, name]) => { const li = document.querySelectorAll('#trackList li')[row], b = li && [...li.querySelectorAll('button')].find(x => (x.getAttribute('aria-label') || '').startsWith(name + ' ') && x.getAttribute('aria-label').endsWith(li.querySelector('.t').firstChild.data)); if (b) b.click(); return !!b; }""", [row, name])
            if not r: check(f"a_{name}_button_in_the_tracks_list", False, (await st(pg, 0))["rows"])
            if r and name == "Delete" and native:
                # The iPhone app deletes from the row and offers Undo. Only the web app confirms first.
                assert not await pg.locator("#deleteAsk[open]").count()
            elif r and name == "Delete":
                await pg.locator("#deleteAsk[open]").get_by_role("button", name="Delete", exact=True).click(timeout=8000)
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
            ctx, pg = await page(init="window.__said = []; document.addEventListener('DOMContentLoaded', () => { const t = document.querySelector('#toast'); if (t) new MutationObserver(() => __said.push(t.textContent)).observe(t, { childList: true, subtree: true, characterData: true }); });")
            await record(pg, 14); s = await reopen(pg)
            for _ in range(40):   # the note comes a moment after the start and goes again by itself, so every note since the start is looked at
                if (said := await pg.evaluate("__said.some(x => x.includes('unfinished'))")): break
                await pg.wait_for_timeout(100)
            check("killed_while_recording_keeps_every_point", s["pts"] == [14] and s["lines"] == 1 and said, s)
            await record(pg, 87, lat=33.36); s = await reopen(pg); check("also_a_longer_one", sorted(s["pts"]) == [14, 87] and s["lines"] == 2, s); d = await pg.evaluate(STORED); m = await pg.evaluate(SMALL); check("and_leaves_nothing_behind", d and d["live"] == 0 and not m["live"], [d, m])
            s = await reopen(pg); check("saved_once_only", len(s["pts"]) == 2, s["pts"]); t = await pg.evaluate("(() => { const t = sfcT.tracksNow[1]; return [t.dist, t.dur, t.pts[t.pts.length - 1][2], t.pts.every((p, i, a) => !i || p[2] > a[i - 1][2])]; })()"); check("with_its_distance_and_time", abs(t[0] - 86 * .024) < .05 and t[1] == t[2] and t[3], t); await close(ctx, pg, "killed")
            old = {"start": 1796900000000, "pts": track(1, 23)["pts"], "dist": 1.5}; ctx, pg = await page(small={"sfc.trackLive": json.dumps(old)}); s = await st(pg); check("one_left_by_the_previous_version_is_saved_too", s["pts"] == [23] and s["lines"] == 1, s); await close(ctx, pg, "old_live")

        async def full():
            ctx, pg = await page([track(1)]); await pg.evaluate(FILL); await record(pg, 60); await patient.hear(pg); s = await js(pg, "#btnTrack", 700); r = await said(pg, "Saved", 3000); f = await patient.flashed(pg); s = await st(pg, 0); check("a_full_small_store_still_saves_the_track", s["n"] == 2 and "Not saved" not in f and "Saved" in r, [r, f]); s = await reopen(pg); check("whole_after_a_restart", sorted(s["pts"]) == [60, 60], s["pts"]); await close(ctx, pg, "full")
            ctx, pg = await page(init=NODB); await record(pg, 40); await patient.hear(pg); await js(pg, "#btnTrack", 700); r = await said(pg, "Saved", 3000); f = await patient.flashed(pg); check("no_database_uses_the_small_store", "Saved" in r and "Not saved" not in f, [r, f]); s = await reopen(pg); check("and_the_line_stays", s["pts"] == [40] and s["lines"] == 1, s); await record(pg, 31, lat=33.35); s = await reopen(pg); check("killed_with_no_database_too", sorted(s["pts"]) == [31, 40], s["pts"])
            r = await pg.evaluate("(document.querySelector('#trackList').textContent + '')"); check("the_list_says_it_couldnt_open_them", "Couldn’t open" in r and "aren’t deleted" in r, r[:200]); await pg.evaluate("window.__f.failOpen = 0; document.dispatchEvent(new Event('visibilitychange'))"); s = await st(pg, 900); check("it_tries_again_when_the_app_is_looked_at", "Couldn’t open" not in s["rows"][0]["t"] and s["n"] == 2, s["rows"][:1]); await close(ctx, pg, "nodb")
            ctx, pg = await page(init=NODB); await pg.evaluate(FILL); await record(pg, 8); s = await st(pg); await drive(pg, 22, lat=33.41); pill = await pg.evaluate("document.querySelector('#recPill').innerText"); check("neither_store_works_and_it_says_so_while_recording", "isn’t being saved" in s["toast"] and "not saving" in pill, [s["toast"], pill]); s = await js(pg, "#btnTrack", 700); check("and_at_the_end", "Not saved" in s["toast"] and s["n"] == 1 and s["lines"] == 1, s)
            await pg.evaluate(UNFILL); await record(pg, 12, lat=33.35); s = await js(pg, "#btnTrack", 700); check("once_there_is_room_both_are_saved", s["n"] == 2, s); s = await reopen(pg); check("the_first_wasnt_overwritten_by_the_second", sorted(s["pts"]) == [12, 30], s["pts"]); await close(ctx, pg, "neither")
            ctx, pg = await page([track(1)], init=CTL.replace("hangOpen: 0", "hangOpen: 1e9")); await pg.clock.run_for(20000); s = await st(pg, 500); check("a_database_that_never_answers_doesnt_hold_the_tracks_up", s["lines"] == 1, s); await close(ctx, pg, "hang")

            # room for the recording's own pieces but not for a second copy of it beside them, then the app is killed before anything else
            ctx, pg = await page(init=NODB); await pg.evaluate(FILL); await pg.evaluate("() => { const k = Object.keys(localStorage).filter(x => x.startsWith('junk')).pop(); for (const j of Object.keys(localStorage)) if (j.startsWith('junk') && localStorage[j].length < 3200) localStorage.removeItem(j); localStorage.setItem('junkz', 'x'); const n = (() => { let a = 0; for (let s = 6000; s > 20; s = Math.floor(s / 2)) { try { localStorage.setItem('junkz', 'x'.repeat(a + s)); a += s; } catch (e) {} } return a; })(); localStorage.setItem('junkz', 'x'.repeat(Math.max(1, n - 2600))); }")
            await record(pg, 50); s = await js(pg, "#btnTrack", 700); s = await reopen(pg); check("room_for_one_copy_is_enough", s["pts"] == [50], [s["pts"], s["toast"]]); await close(ctx, pg, "one_copy")

        async def broken():   # iPhones drop the database's connection now and then while an app is open. The small store is full here, so nothing else can hide it
            ctx, pg = await page(); await pg.evaluate(FILL); await record(pg, 30); await pg.evaluate("sfcT.trk.cut()"); await drive(pg, 60, lat=33.43); await pg.wait_for_timeout(400); await js(pg, "#btnTrack", 700); s = await reopen(pg); check("a_dropped_connection_loses_nothing", s["pts"] == [90], s["pts"])
            await pg.evaluate("sfcT.trk.cut()"); await rowbtn(pg, "Delete"); s = await reopen(pg); check("nor_does_it_bring_a_deleted_one_back", s["n"] == 0, s["pts"]); await close(ctx, pg, "broken")

        async def again(pg, fault, wait=True, fill=False):   # killed, then started with a database that misbehaves
            await pg.evaluate(FAULT, fault)
            if fill: await pg.evaluate(FILL)   # install the fixture before exhausting storage
            await pg.goto("about:blank"); await pg.goto(BASE)
            if wait: await ready(pg)
            else: await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            return await st(pg)
        async def look(pg, ms=700): await pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); return await st(pg, ms)
        TIGHT = "() => { localStorage.setItem('hold', 'x'.repeat(1700)); let i = 0, size = 200000; while (size > 50) { try { localStorage.setItem('junk' + i, 'x'.repeat(size)); i++; } catch (e) { size = Math.floor(size / 2); } } localStorage.removeItem('hold'); }"   # room for the pieces of a short recording, not for the finished track

        async def restarts():   # killed while recording, then the first start can't read the database: the pieces in it must not be written over by the few points beside them
            for name, fault, hang in (("fails_twice", {"failOpen": 2}, 0), ("fails", {"failOpen": 99}, 0), ("never_answers", {"hangOpen": 1}, 21000), ("is_full", {"putFail": 1}, 0)):
                ctx, pg = await page(init=CTL); await record(pg, 60); s = await again(pg, fault, not hang)
                if hang: await pg.clock.run_for(hang); s = await st(pg, 900)
                bad = s["pts"] not in ([], [60]); s = await reopen(pg); check(f"killed_then_the_database_{name}: every point comes back", s["pts"] == [60] and not bad, [bad, s["pts"]]); await close(ctx, pg, f"restart_{name}")
            ctx, pg = await page(init=CTL); await record(pg, 60); await again(pg, {"failOpen": 2}); s = await look(pg, 900); check("or_as_soon_as_the_app_is_looked_at_again", s["pts"] == [60] and s["lines"] == 1, s["pts"]); await close(ctx, pg, "restart_look")

        async def store():   # the store's own promises, asked directly: a shorter copy never replaces a longer one, and only pieces the finished track covers are cleared
            ctx, pg = await page([track(1)]); r = await pg.evaluate("""async () => { const db = sfcT.trk.db, p = n => Array.from({ length: n }, (_, k) => [33.4, -117.7 - k * 1e-4, k, 5]), t = n => ({ id: 'z', name: 'Z', start: 5, dist: 1, pts: p(n) });
              await db.put([t(40)]); await db.put([t(12)]); const kept = (await db.all()).tracks.find(x => x.id === 'z').pts.length; await db.piece({ start: 5, from: 0, pts: p(25), dist: 1 }); await db.piece({ start: 5, from: 40, pts: p(25), dist: 1 });
              await db.put([t(41)]); const left = (await db.all()).live.map(x => x.from), more = (await db.put([t(70)]), await db.all()); return [kept, left, more.tracks.find(x => x.id === 'z').pts.length, more.live.length]; }""")
            check("a_shorter_copy_never_replaces_a_longer_one", r[0] == 40, r); check("only_pieces_the_track_covers_are_cleared", r[1] == [40] and r[2:] == [70, 0], r); await close(ctx, pg, "store")
            ctx, pg = await page(init=CTL); await record(pg, 60); await again(pg, {"putFail": 1}); await pg.evaluate("window.__f.failOpen = 1e9; sfcT.trk.cut()"); await rowbtn(pg, "Delete"); s = await reopen(pg); check("a_deleted_unfinished_track_isnt_rebuilt_from_its_pieces", s["n"] == 0 and s["lines"] == 0, s["pts"]); s = await reopen(pg); check("nor_the_time_after", s["n"] == 0, s["pts"]); await close(ctx, pg, "store_gone")

        async def late():   # an answer that comes after the app gave up on it must change nothing
            ctx, pg = await page(init=CTL); await record(pg, 40); await js(pg, "#btnTrack", 500); await pg.evaluate("sfcT.trk.cut(); window.__f.lateOpen = 1"); await rowbtn(pg, "Delete"); await js(pg, "#toast .undo"); await pg.clock.run_for(9000); s = await st(pg, 600); n = await pg.evaluate("__late()"); await pg.wait_for_timeout(500); d = await pg.evaluate(STORED)
            check("a_late_delete_doesnt_undo_an_undo", n == 1 and s["n"] == 1 and [t["n"] for t in d["tracks"]] == [40], [n, d]); s = await reopen(pg); check("and_the_track_is_there_after_a_restart", s["pts"] == [40], s["pts"])
            await record(pg, 10, lat=33.36); await pg.evaluate("sfcT.trk.cut(); window.__f.lateOpen = 1"); await patient.hear(pg); await js(pg, "#btnTrack", 100); await pg.clock.run_for(9000); s = await st(pg, 500); r = await patient.flashed(pg); check("a_save_that_timed_out_used_the_small_store", "Not saved" not in r and s["n"] == 2, r); await rowbtn(pg, "Delete"); await pg.evaluate("__late()"); await pg.wait_for_timeout(500); s = await reopen(pg); check("a_late_save_doesnt_bring_a_deleted_track_back", s["pts"] == [40], s["pts"]); await close(ctx, pg, "late")
            ctx, pg = await page([track(1), track(2, day=3)], init=CTL); await pg.wait_for_timeout(500); await again(pg, {"lateOpen": 1}, False); await rowbtn(pg, "Delete"); await pg.evaluate("__late()"); s = await st(pg, 700); check("deleted_while_the_tracks_were_still_opening_stays_deleted", s["n"] == 1, s["rows"]); await rowbtn(pg, "Hide"); s = await reopen(pg); check("also_after_a_restart", s["n"] == 1 and s["lines"] == 0, s["rows"]); await close(ctx, pg, "late_load")

        async def refused():   # neither store takes the finished track; its pieces are the only copy
            ctx, pg = await page(init=NODB); await pg.evaluate(TIGHT); await record(pg, 110); s = await js(pg, "#btnTrack", 700); k = await pg.evaluate("Object.keys(localStorage).filter(k => k.startsWith('sfc.tail.')).reduce((n, k) => Math.max(n, JSON.parse(localStorage[k]).from + JSON.parse(localStorage[k]).pts.length), 0)")
            check("a_track_no_store_can_take_says_so", "Not saved" in s["toast"] and k >= 25, [s["toast"], k]); await look(pg); s = await reopen(pg); check("looking_at_the_app_again_keeps_its_pieces", s["pts"] and s["pts"][0] >= k, [k, s["pts"]]); await close(ctx, pg, "refused")
            ctx, pg = await page(init=NODB); await pg.evaluate(TIGHT); await record(pg, 60); s = await js(pg, "#btnTrack", 700); was = s["toast"]; s = await reopen(pg); check("its_own_pieces_make_room_for_the_finished_track", "Saved" in was and s["pts"] == [60], [was, s["pts"]]); await close(ctx, pg, "refused_room")
            ctx, pg = await page(init=CTL); await pg.evaluate("window.__f.putFail = 1"); await pg.evaluate(TIGHT); await record(pg, 110); await js(pg, "#btnTrack", 700); await rowbtn(pg, "Delete"); s = await reopen(pg); check("one_that_couldnt_be_saved_can_be_deleted", s["n"] == 0, s["pts"]); await close(ctx, pg, "refused_delete")
            ctx, pg = await page(init=CTL); await pg.evaluate("window.__f.putFail = 1"); await pg.evaluate(FILL); await record(pg, 20); s = await js(pg, "#btnTrack", 700); was = "Not saved" in s["toast"]; await pg.evaluate("window.__f.putFail = 0"); await look(pg); s = await reopen(pg); check("one_that_couldnt_be_saved_is_tried_again_when_looked_at", was and s["pts"] == [20], [was, s["pts"]]); await close(ctx, pg, "refused_retry")
            ctx, pg = await page(init=CTL); await record(pg, 12); await js(pg, "#btnTrack", 500); await pg.evaluate("window.__f.putFail = 1"); await rowbtn(pg, "Hide"); s = await reopen(pg); check("hide_doesnt_need_the_database", s["lines"] == 0 and s["n"] == 1, s["lines"]); await close(ctx, pg, "refused_hide")
            ctx, pg = await page([track(1), track(2, day=3)], init=CTL); await pg.wait_for_timeout(500); await again(pg, {"failOpen": 1e9}); await rowbtn(pg, "Delete", 1); s = await st(pg); check("deleting_works_with_no_database", s["n"] == 1 and "Deleted" in s["toast"], s["toast"]); s = await reopen(pg); s = await reopen(pg); d = await pg.evaluate(STORED); check("and_holds_when_it_is_back", s["n"] == 1 and [t["id"] for t in d["tracks"]] == ["t1"] and not await pg.evaluate("localStorage.getItem('sfc.tracksGone')"), [s["n"], d]); await close(ctx, pg, "refused_nodb")
            ctx, pg = await page(init=NODB); await record(pg, 224); s = await reopen(pg); check("224_points_with_no_database_all_come_back", s["pts"] == [224], s["pts"]); await close(ctx, pg, "refused_tail")
            ctx, pg = await page(init=CTL); await pg.evaluate(FILL); await pg.evaluate("sfcT.trk.cut(); window.__f.lateOpen = 1; window.__said = []; new MutationObserver(() => __said.push(document.querySelector('#toast').textContent)).observe(document.querySelector('#toast'), { childList: true, subtree: true, characterData: true })")
            await pg.evaluate("t => void sfcT.imp.gpx(t)", "<?xml version='1.0'?><gpx version='1.1'><wpt lat='33.44' lon='-117.7'><name>Spot</name></wpt><trk><name>L</name><trkseg><trkpt lat='33.1' lon='-117.7'/><trkpt lat='33.2' lon='-117.7'/></trkseg></trk></gpx>"); await pg.clock.run_for(300); await pg.wait_for_timeout(500); await pg.evaluate("__late()"); await pg.wait_for_timeout(700); r = await pg.evaluate("__said"); check("a_file_that_came_in_only_partly_never_says_added", any("Not saved" in x for x in r) and not any("Added" in x for x in r), r[-3:]); await close(ctx, pg, "refused_gpx")

        async def tabs():   # two tabs of the website on one phone
            ctx, pg = await page(); await record(pg, 60); B = await ctx.new_page(); B.errs = []; await B.clock.install(time=FIX); await B.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await B.goto(BASE); await ready(B); await drive(pg, 60, lat=33.43); await js(pg, "#btnTrack", 600); await rowbtn(B, "Hide"); s = await reopen(pg); check("hiding_in_a_second_tab_never_shortens_a_track", s["pts"] == [120] and s["lines"] == 0, [s["pts"], s["lines"]])
            await B.evaluate("sfcT.trk.db.all = () => Promise.reject(new Error('asleep')); 0"); await rowbtn(pg, "Delete"); await rowbtn(B, "Show"); s = await reopen(pg);   # (B still shows it: it couldn't read what changed)
            check("nor_brings_a_deleted_one_back", s["n"] == 0, s["pts"]); await close(ctx, pg, "tabs")

        async def rollback():   # the version before this one keeps its own recording in sfc.trackLive and knows nothing of the pieces
            ctx, pg = await page(); await record(pg, 60); check("the_older_versions_own_entry_isnt_used", await pg.evaluate("localStorage.getItem('sfc.trackLive')") is None); await pg.evaluate("t => { document.addEventListener('x', () => 0); localStorage.setItem('sfc.trackLive', JSON.stringify({ start: 1796900000000, pts: t, dist: 1 })); }", track(1, 23)["pts"]); s = await reopen(pg); check("back_and_forward_again_loses_no_recording", sorted(s["pts"]) == [23, 60], s["pts"]); await close(ctx, pg, "rollback")

        async def iphone():   # the iPhone app keeps its own copy of everything in a file: a tracks database that won't open mustn't stop it, or take the tracks out of it
            CAP = "if (location.protocol !== 'about:') window.__files = JSON.parse(localStorage.getItem('files') || '{}'); window.Capacitor = { isNativePlatform: () => true, getPlatform: () => 'ios', nativePromise: async (p, m, o) => { if (p === 'Filesystem') { if (m === 'writeFile') { __files[o.path] = o.data; localStorage.setItem('files', JSON.stringify(__files)); return {}; } if (m === 'readFile') { if (o.path.endsWith('backup.json') && window.__f && __f.readFail > 0) { __f.readFail--; throw new Error('read failed for the test'); } if (!(o.path in __files)) throw new Error('File does not exist.'); return { data: __files[o.path] }; } if (m === 'readdir') return { files: Object.keys(__files).filter(f => f.startsWith(o.path + '/') && !f.slice(o.path.length + 1).includes('/')).map(f => ({ name: f.slice(o.path.length + 1), type: 'file' })) }; if (m === 'rename') { __files[o.to] = __files[o.from]; delete __files[o.from]; } if (m === 'deleteFile') delete __files[o.path]; localStorage.setItem('files', JSON.stringify(__files)); } return {}; }, nativeCallback: () => '1' };"
            COPY = "(() => { const k = Object.keys(__files).find(x => x.endsWith('backup.json')); let d = k && __files[k]; if (!d) return null; try { d = JSON.parse(d); } catch (e) { d = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(d), c => c.charCodeAt(0)))); } return { tracks: d.tracks.map(t => [t.id, t.pts.length, !!t.off]), marks: d.marks.length }; })()"
            ctx, pg = await page(init=CTL + CAP); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", json.dumps({"app": "socal-fish-charts", "v": 1, "tracks": [track(1), track(2, day=3, off=True)]})); await pg.clock.run_for(9000); await pg.wait_for_timeout(900); c = await pg.evaluate(COPY); check("the_iphone_copy_holds_the_tracks", c and c["tracks"] == [["t1", 60, False], ["t2", 60, True]], c)
            await again(pg, {"failOpen": 1e9}); await pg.evaluate("t => sfcT.imp.gpx(t)", "<?xml version='1.0'?><gpx version='1.1'><wpt lat='33.44' lon='-117.7'><name>Spot</name></wpt></gpx>"); await pg.clock.run_for(9000); await pg.wait_for_timeout(1200); c = await pg.evaluate(COPY); check("with_no_database_new_spots_are_still_copied_and_tracks_stay_in_it", c and c["marks"] == 1 and len(c["tracks"]) == 2, c); await close(ctx, pg, "iphone")
            async def wipe(ctx, pg, fault=None, small=None):
                await pg.goto("about:blank"); p2 = await ctx.new_page(); await p2.route('**/*', lambda r: r.fulfill(status=200, content_type='text/html', body='x')); await p2.goto(BASE); await p2.evaluate(FAULT, fault or {})
                for k, v in (small or {}).items(): await p2.evaluate("([k, v]) => localStorage.setItem(k, v)", [k, v]) if k != "FILL" else await p2.evaluate(FILL.replace("size > 50", "size >= 1"))
                ok = await p2.evaluate("() => new Promise(r => { const q = indexedDB.deleteDatabase('sfc-tracks'); q.onsuccess = () => r(1); q.onerror = q.onblocked = () => r(0); })"); await p2.close(); return ok
            async def tick(pg, s=9): await pg.clock.run_for(s * 1000); await pg.wait_for_timeout(700)
            MANY = json.dumps({"app": "socal-fish-charts", "v": 1, "tracks": [track(i, day=i) for i in (1, 2, 3)], "marks": [{"name": f"m{i}", "lat": 33.3 + i * .01, "lon": -117.7, "type": "pin"} for i in range(10)]})
            # the loss is noticed late (the first open failed), or the copy can't be read at first: nothing is written over the copy before its tracks are back
            for name, fault in (("noticed_when_looked_at_again", {"failOpen": 2}), ("noticed_at_a_backup", {"failOpen": 2}), ("copy_unreadable_at_first", {"readFail": 1}), ("copy_unreadable_for_a_whole_start", {"readFail": 2})):
                ctx, pg = await page(init=CTL + CAP); await pg.evaluate(BACK, MANY); await tick(pg); ok = await wipe(ctx, pg, fault); await pg.goto(BASE); await ready(pg); await tick(pg)
                if "again" in name: await look(pg); await tick(pg)
                elif "backup" in name: await pg.evaluate("window.__share = 0; navigator.canShare = () => false"); await js(pg, "#setBackup", 900)
                elif name.endswith("at_first"): await tick(pg, 31)
                n = await pg.evaluate("sfcT.tracksNow.length"); await reopen(pg); await tick(pg); s = await st(pg); c = await pg.evaluate(COPY); check(f"lost_database_{name}: the tracks come back", ok and s["n"] == 3 and len(c["tracks"]) == 3 and (n == 3 or "whole" in name), [ok, n, s["n"], c]); await close(ctx, pg, f"iphone_{name}")
            async def lost(fault, small=None):
                ctx, pg = await page(init=CTL + CAP); await pg.evaluate(BACK, MANY); await tick(pg); await wipe(ctx, pg, fault, small); await pg.goto(BASE); await ready(pg); await tick(pg, 4); return ctx, pg
            async def after(ctx, pg, name, want, said, starts=1):
                for _ in range(starts): await reopen(pg); await tick(pg)
                s = await st(pg); c = await pg.evaluate(COPY); check(said, s["n"] == want and len(c["tracks"]) == want, [s["n"], s["pts"], c]); await close(ctx, pg, name)
            ctx, pg = await lost({"failOpen": 2}); await pg.evaluate("void delete navigator.geolocation"); await record(pg, 40, lat=33.5); await js(pg, "#btnTrack", 500); await tick(pg); await after(ctx, pg, "iphone_new_one", 4, "lost_database_then_a_new_track_then_killed: all four are there")
            ctx, pg = await lost({"readFail": 9})
            for i in range(6): await pg.evaluate(GPX, WPT % (50 + i)); await tick(pg, 3)
            await after(ctx, pg, "iphone_spots", 3, "saving_spots_while_the_copy_cant_be_read_doesnt_give_it_up")
            ctx, pg = await lost({"readFail": 1000}); await pg.evaluate(GPX, WPT % 50)
            for _ in range(3): await tick(pg, 240)
            c = await pg.evaluate("(() => { __f.readFail = 0; const x = " + COPY + "; __f.readFail = 1000; return x; })()"); check("after_ten_minutes_new_spots_are_copied_again", c and c["marks"] == 11, c); await after(ctx, pg, "iphone_aside", 3, "and_the_copy_put_aside_still_brings_the_tracks_back_later")
            # put aside, then a new track, then iOS clears the database again: the new copy and the one put aside both count
            ctx, pg = await lost({"readFail": 1000}); await pg.evaluate("void delete navigator.geolocation"); await record(pg, 20, lat=33.5); await js(pg, "#btnTrack", 500)
            for _ in range(3): await tick(pg, 240)
            await wipe(ctx, pg); await after(ctx, pg, "iphone_twice", 4, "lost_twice: the new track and the ones put aside all come back", 2)
            # the database goes while the app is open and is made again by the next save: what's on the screen is saved again
            ctx, pg = await page(init=CTL + CAP); await pg.evaluate(BACK, MANY); await tick(pg); await pg.evaluate("sfcT.trk.cut()"); gone = await pg.evaluate("() => new Promise(r => { const q = indexedDB.deleteDatabase('sfc-tracks'); q.onsuccess = () => r(1); q.onerror = q.onblocked = () => r(0); })")
            await pg.evaluate(BACK, bak([track(7, day=7)])); await tick(pg); check("the_database_went_while_open", gone == 1, gone); await after(ctx, pg, "iphone_open", 4, "lost_while_the_app_is_open: all four are there", 2)
            # a leftover last part of a recording doesn't hide the whole track in the copy
            ctx, pg = await page(init=CTL + CAP); long = {**track(1, n=400), "id": np36(track(1)["start"])}; await pg.evaluate(BACK, bak([long])); await tick(pg); await wipe(ctx, pg, {}, {f"sfc.tail.{long['start']}.0": json.dumps({"start": long["start"], "from": 0, "dist": 1, "pts": long["pts"][:90]})})
            await pg.goto(BASE); await ready(pg); await tick(pg); s = await st(pg); check("a_leftover_piece_never_shortens_a_track_in_the_copy", max(s["pts"] or [0]) == 400 and s["n"] == 1, s["pts"]); await close(ctx, pg, "iphone_part")
            ctx, pg = await lost({"readFail": 9}, {"sfc.tracks": json.dumps([track(1), track(2, day=2)])}); await rowbtn(pg, "Delete", native=True); await tick(pg); await after(ctx, pg, "iphone_deleted", 2, "a_track_deleted_before_the_copy_is_read_stays_deleted", 2)
            ctx, pg = await lost({}, {"FILL": "1"}); await after(ctx, pg, "iphone_full", 3, "lost_database_on_a_full_phone: the tracks come back")
            # only the tracks database is lost (iOS can clear one and leave the rest): the tracks come back from the copy; a deleted one doesn't
            ctx, pg = await page(init=CTL + CAP); await pg.evaluate(BACK, bak([track(1), track(2, day=3, off=True), track(3, day=5)])); await pg.clock.run_for(9000); await pg.wait_for_timeout(900)
            before = await pg.evaluate("sfcT.tracksNow.map(t => t.id).sort()")
            await rowbtn(pg, "Delete", native=True)
            await pg.locator("#toast:not([hidden]) .undo").click(timeout=8000)
            await tick(pg)
            copied = await pg.evaluate(COPY)
            check("iphone_undo_restores_the_same_tracks_in_both_copies", len(before) == 3 and
                  await pg.evaluate("sfcT.tracksNow.map(t => t.id).sort()") == before and
                  copied and sorted(t[0] for t in copied["tracks"]) == before, copied)
            await rowbtn(pg, "Delete", native=True); await tick(pg)
            ok = await wipe(ctx, pg)
            await pg.goto(BASE); await ready(pg); await pg.clock.run_for(9000); s = await st(pg, 900); c = await pg.evaluate(COPY); check("a_lost_tracks_database_is_filled_again_from_the_copy", ok and s["n"] == 2 and s["lines"] == 1 and len(c["tracks"]) == 2, [ok, s["n"], s["lines"], c]); s = await reopen(pg); check("and_they_stay", s["n"] == 2, s["n"])
            await rowbtn(pg, "Delete", native=True); s = await reopen(pg); await pg.clock.run_for(9000); s = await st(pg, 900); check("one_deleted_just_before_a_restart_isnt_brought_back_by_the_copy", s["n"] == 1, s["n"]); await close(ctx, pg, "iphone_lost")

        async def long():
            n = 60000; ctx, pg = await page(); gpx = "<?xml version='1.0'?><gpx version='1.1'><trk><name>Long</name><trkseg>" + "".join(f"<trkpt lat='{33.0 + i * 9e-6:.6f}' lon='{-117.74 + (i % 40) * 2e-5 + (i // 6000 % 2) * .01:.6f}'/>" for i in range(n)) + "</trkseg></trk></gpx>"
            await pg.evaluate("async t => { await sfcT.imp.gpx(t); }", gpx); s = await st(pg, 800); check("a_60000_point_file_comes_in_whole", s["pts"] == [n], [s["pts"], s["toast"]]); s = await reopen(pg); check("and_is_whole_after_a_restart", s["pts"] == [n] and s["lines"] == 1, s["pts"])
            v = await pg.evaluate("sfcT.trk ? sfcT.trk.drawn() : null"); check("only_the_points_you_could_see_are_drawn", v and 2 <= v[0] <= 20000, v)
            async with pg.expect_download() as dl: await pg.evaluate("document.querySelector('#setBackup').click()")
            path = f"{OUT}/backup.json"; await (await dl.value).save_as(path); bk = json.load(open(path)); check("a_backup_holds_every_point", [len(t["pts"]) for t in bk["tracks"]] == [n], [len(t["pts"]) for t in bk["tracks"]]); os.remove(path); await close(ctx, pg, "long")

        async def backup():
            ctx, pg = await page([track(1, day=1), track(2, day=3)], small={"sfc.tracksOff": '["t1"]'}); await pg.wait_for_timeout(500)
            async with pg.expect_download() as dl: await pg.evaluate("document.querySelector('#setBackup').click()")
            path = f"{OUT}/backup2.json"; await (await dl.value).save_as(path); text = open(path).read(); os.remove(path); await close(ctx, pg, "backup_a")
            ctx, pg = await page(); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", text); s = await st(pg, 600); check("a_restore_brings_tracks_and_what_was_hidden", s["n"] == 2 and s["lines"] == 1 and "2 tracks" in s["toast"], s); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", text); s = await reopen(pg); check("twice_adds_nothing_and_it_lasts", s["n"] == 2 and s["lines"] == 1, s); await close(ctx, pg, "backup_b")
            # the tracks can't be opened: a backup holds everything else and the track that isn't saved yet, says what it lacks, and doesn't quiet the reminder; never "close the app" while something isn't saved
            ctx, pg = await page(init=NODB, small={"sfc.lastBackup": "5"}); await pg.evaluate(GPX, WPT % 44); await pg.evaluate(FILL); await record(pg, 30); await js(pg, "#btnTrack", 700); lis = (await st(pg))["rows"]
            path = await saved(pg); s = await st(pg, 300); bk = json.load(open(path)); check("a_backup_is_made_from_what_is_here", len(bk["marks"]) == 1 and [len(t["pts"]) for t in bk["tracks"]] == [30], [len(bk["marks"]), len(bk["tracks"])])
            check("and_says_tracks_are_missing", "aren’t in it" in s["toast"] and await pg.evaluate("localStorage.getItem('sfc.lastBackup')") == "5", s["toast"]); check("nothing_says_close_the_app_while_a_track_isnt_saved", lis and not any("Close the app" in str(x) for x in lis) and "Close the app" not in s["toast"], [lis, s["toast"]]); await close(ctx, pg, "backup_c")
            ctx, pg = await page([track(1)], init=CTL); await pg.wait_for_timeout(500); await pg.evaluate("localStorage.removeItem('sfc.tracks')"); await again(pg, {"failOpen": 2}); path = await saved(pg); s = await st(pg, 300); bk = json.load(open(path)); check("a_backup_first_tries_the_tracks_once_more", len(bk["tracks"]) == 1 and "aren’t in it" not in s["toast"], [len(bk["tracks"]), s["toast"]]); await close(ctx, pg, "backup_d")

        async def private():   # nothing the app sends holds a track's place
            seen, lat, lon = [], "33.417", "-117.717"; t = track(1); t["pts"] = [[33.4171 + k * 1e-5, -117.7171 - k * 1e-5, k * 9, 3.1] for k in range(60)]; ctx, pg = await page([t], seen=seen, init="window.__shared = []; Navigator.prototype.share = async d => { window.__shared.push(JSON.stringify(d)); }; Navigator.prototype.canShare = () => false; navigator.clipboard && (navigator.clipboard.writeText = async d => { window.__shared.push(d); });")
            await pg.evaluate("void sfcT.map.setView([32.9, -117.6], 9, { animate: false })"); await record(pg, 5, lat=33.4171, lon=-117.7171); await js(pg, "#btnTrack", 500); await pg.evaluate("void sfcT.map.setView([32.9, -117.6], 9, { animate: false })"); await pg.evaluate("document.querySelector('[data-fb]').click()"); await pg.wait_for_timeout(300); await pg.fill("#fbText", "a made-up note"); await js(pg, "#fbKind button"); await js(pg, "#fbSend", 900)
            g = await pg.evaluate("JSON.stringify(sfcT.chat.out())"); sh = await pg.evaluate("window.__shared.join(' ')"); fb = [x for x in seen if "web3forms" in x]; check("feedback_was_really_sent", len(fb) == 1, len(fb)); bad = [x[:200] for x in [*seen, g, sh] if lat in x and lon in x or "Track Dec" in x or '"pts"' in x]; check("no_track_in_anything_sent_or_shared", not bad, bad[:3]); await close(ctx, pg, "private")

        async def fits():
            async def one(w, h, k):
                ctx, pg = await page([track(1, day=1), track(2, day=3)], state=LOOKS[k], vp=(w, h), small={"sfc.tracksOff": '["t2"]'}); await js(pg, "#btnLayers", 400); await pg.screenshot(path=f"{OUT}/layers-{w}-{k}.png")
                r = await pg.evaluate("""[...document.querySelectorAll('#tempOpts button')].map(b => { const q = b.getBoundingClientRect(), t = document.createRange(); t.selectNodeContents(b); const x = t.getBoundingClientRect(); return [b.textContent, Math.round(q.left), Math.round(q.right), Math.round(q.height), +(x.left - q.left).toFixed(1), +(q.right - x.right).toFixed(1)]; })""")
                check(f"layers_row_fits_{w}_{k}", len(r) == 5 and all(x[1] >= 0 and x[2] <= w and x[3] >= 44 and x[4] >= 2 and x[5] >= 2 for x in r), r); await js(pg, "#optClose"); await pg.evaluate("document.querySelector('.tabs [data-tab=marks]').click()"); await pg.wait_for_timeout(500); await pg.evaluate("document.querySelector('#trackList').previousElementSibling.scrollIntoView()"); await pg.wait_for_timeout(200); await pg.screenshot(path=f"{OUT}/list-{w}-{k}.png")
                r = await pg.evaluate("""(() => { const rgb = s => s.match(/[\\d.]+/g).map(Number), lum = c => { const [r, g, b] = c.slice(0, 3).map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
                  return [...document.querySelectorAll('#trackList li')].map(li => { const bs = [...li.querySelectorAll('button')], q = bs.map(b => b.getBoundingClientRect()), a = bs.map(b => { const c = getComputedStyle(b), x = lum(rgb(c.color)), y = lum(rgb(c.backgroundColor)); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); });
                    return { n: bs.length, right: Math.max(...q.map(x => x.right)), hit: Math.min(...bs.map((b, i) => { let up = 0, dn = 0; const x = q[i].left + q[i].width / 2, m = q[i].top + q[i].height / 2; while (up < 40 && b.contains(document.elementFromPoint(x, m - up - 1))) up++; while (dn < 40 && b.contains(document.elementFromPoint(x, m + dn + 1))) dn++; return up + dn; })), w: Math.min(...q.map(x => x.width)), gap: Math.min(...q.slice(1).map((x, i) => x.left - q[i].right)), ink: Math.min(...a), name: li.querySelector('.t').getBoundingClientRect().width }; }); })()""")
                check(f"track_list_fits_{w}_{k}", len(r) == 2 and all(x["n"] == 4 and x["right"] <= w and x["hit"] >= 42 and x["w"] >= 40 and x["gap"] >= 6 and x["ink"] >= 4.5 and x["name"] > w * .6 for x in r), r); await close(ctx, pg, f"fits_{w}_{k}")
            for w, h, k in ((320, 568, "day"), (320, 568, "nv"), (375, 667, "sun"), (390, 844, "night"), (430, 932, "day")): await one(w, h, k)

        async def many():
            def big(i): t = track(i, day=1 + i % 20); t["pts"] = [[round(33.2 + (k % 1500) * 2e-4 + i * .003, 6), round(-117.8 + (k // 1500) * .02 + (k * 7 % 13) * 4e-6, 6), k, 15.0] for k in range(6000)]; t["id"] = f"b{i}"; return t
            # the same page with the lines on and off, by turns, so a slow moment of the machine counts for both; the quicker quarter of 30 moves, since most of a slow one is the machine's
            MOVE = """async () => { const m = sfcT.map, b = document.querySelector('#obTracks'), t = { on: [], off: [] }, low = a => Math.round(a.sort((x, y) => x - y)[a.length >> 2]);
              for (let r = 0; r < 10; r++) { b.click(); await new Promise(f => setTimeout(f, 60)); const k = document.querySelectorAll('.leaflet-trk-pane path[stroke="#ff7a1a"]').length ? 'on' : 'off';
                for (let i = 0; i < 7; i++) { const t0 = performance.now(); m.setView([33.4 + i * .01, -117.7], 10 + i % 2, { animate: false }); m.panBy([60, 40], { animate: false }); document.body.offsetHeight; if (i) t[k].push(performance.now() - t0); } }
              return [low(t.off), low(t.on), t.off.length, t.on.length]; }"""
            ctx, pg = await page(); await pg.evaluate("async t => { await sfcT.imp.restore(t); }", json.dumps({"app": "socal-fish-charts", "v": 1, "tracks": [big(i) for i in range(50)]})); s = await st(pg, 800); s = await reopen(pg); check("fifty_long_tracks_are_kept", s["n"] == 50 and s["lines"] >= 45, [s["n"], s["lines"]])
            for _ in range(3):   # a slow moment of the machine: the best of three tries, the limit unchanged
                off, on, a, b = await pg.evaluate(MOVE)
                if a == b == 30 and on - off < 60: break
                print("  a slow try, ms: lines off", off, "lines on", on)
            check("fifty_long_tracks_dont_slow_the_map", a == b == 30 and on - off < 60, [off, on, a, b]); print("  one map move, ms: lines off", off, "lines on", on); d = await pg.evaluate("sfcT.trk ? sfcT.trk.time() : null"); print("  first drawing, ms:", d); await close(ctx, pg, "many")

        async def second():   # the second fresh review's faults
            ctx, pg = await page(init=CTL); await pg.evaluate("window.__f.putFail = 1; localStorage.setItem('hold', 'x'.repeat(1500))"); await pg.evaluate(FILL); await pg.evaluate("localStorage.removeItem('hold')"); T = [track(1), track(2, day=3)]
            await patient.hear(pg); await pg.evaluate(BACK, bak(T)); s = await said(pg, "Not saved"); await pg.wait_for_timeout(500); await patient.hear(pg); await pg.evaluate(BACK, bak(T)); r = await said(pg, "Not saved"); check("a_second_restore_of_unsaved_tracks_doesnt_claim_success", "Not saved" in s and "Not saved" in r, [s, r])
            g = "<?xml version='1.0'?><gpx version='1.1'><trk><name>L</name><trkseg><trkpt lat='33.1' lon='-117.7'/><trkpt lat='33.2' lon='-117.7'/></trkseg></trk></gpx>"; await pg.evaluate(FILL); await pg.evaluate(GPX, g); await pg.wait_for_timeout(400); await patient.hear(pg); await pg.evaluate(GPX, g); r = await said(pg, "Not saved"); check("nor_does_a_second_import_say_it_is_already_here", "Not saved" in r, r); await close(ctx, pg, "second_restore")
            ctx, pg = await page(init=CTL); await pg.evaluate(BACK, bak([track(1, n=300), track(2, day=3)])); await pg.wait_for_timeout(300); await pg.evaluate("t => localStorage.setItem('sfc.tracks', JSON.stringify([t]))", track(1, n=300)); await again(pg, {"lateOpen": 1, "putFail": 1}, False, fill=True); await rowbtn(pg, "Delete", 0, 100); await pg.evaluate(FILL); await js(pg, "#toast .undo", 100); await pg.evaluate("__late()"); await pg.wait_for_timeout(800)
            await pg.evaluate(UNFILL); await pg.evaluate("window.__f.putFail = 0"); await rowbtn(pg, "Delete", 1, 600); await look(pg); s = await reopen(pg); check("deleted_undone_and_deleted_again_stays_deleted", s["n"] == 1 and s["pts"] == [60], s["pts"]); await close(ctx, pg, "second_undo")
            ctx, pg = await page(); await pg.evaluate(GPX, "<?xml version='1.0'?><gpx version='1.1'>" + "".join(f"<trk><name>L{i}</name><trkseg><trkpt lat='{33 + i * .001:.3f}' lon='-117.7'/><trkpt lat='33.9' lon='-117.7'/></trkseg></trk>" for i in range(230)) + "</gpx>"); s = await st(pg, 700); check("a_file_of_230_tracks_brings_them_all", s["n"] == 230, [s["n"], s["toast"]]); await close(ctx, pg, "second_gpx")
            ctx, pg = await page(); await record(pg, 12); await js(pg, "#btnTrack", 500); await pg.evaluate(FILL); await pg.evaluate(GPX, WPT % 44); s = await st(pg, 400); check("a_spot_that_wont_save_never_says_delete_a_track_that_wouldnt_help", "Not saved" in s["toast"] and "delete" not in s["toast"].replace("Nothing was deleted", ""), s["toast"]); await close(ctx, pg, "second_words")
            ctx, pg = await page(init=CTL); await pg.evaluate("window.__f.putFail = 1; localStorage.setItem('hold', 'x'.repeat(30000))"); await pg.evaluate(FILL); await pg.evaluate("localStorage.removeItem('hold')"); await pg.evaluate(BACK, bak([track(1, n=3000)])); await pg.wait_for_timeout(400); await record(pg, 12); s = await js(pg, "#btnTrack", 700); was = s["toast"]; s = await reopen(pg); check("a_big_track_that_wont_fit_doesnt_hold_back_the_next_one", "Saved" in was and s["pts"] == [12], [was, s["pts"]]); await close(ctx, pg, "second_big")
            ctx, A = await page(); await record(A, 60); B = await ctx.new_page(); B.errs = []; await B.clock.install(time=FIX); await B.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); await B.goto(BASE); await ready(B); await rowbtn(B, "Delete"); await drive(A, 41, lat=33.42); await A.close(); seen = []
            for _ in range(3): await reopen(B); seen.append(await B.evaluate("sfcT.tracksNow.map(t => [t.pts.length, new Set(t.pts.map(p => p[2])).size])"))
            ctx2, pg = await page(init=CTL); await pg.evaluate("""s => new Promise(r => { const q = indexedDB.open('sfc-tracks'); q.onsuccess = () => { const d = q.result, x = d.transaction('live', 'readwrite'), P = Array.from({ length: 100 }, (_, k) => [33.4 + k * .0004, -117.7, k * 5, 9]); for (const f of [50, 75]) x.objectStore('live').put({ start: s, from: f, dist: 1, pts: P.slice(f, f + 25) }); x.oncomplete = () => { d.close(); r(); }; }; })""", 1796900000000)
            await again(pg, {"putFail": 1}, fill=True); await pg.evaluate(UNFILL); await pg.evaluate("window.__f.putFail = 0"); await look(pg); await reopen(pg); s = await reopen(pg); check("nor_one_saved_only_on_a_later_try", s["pts"] == [50], s["pts"]); await close(ctx2, pg, "second_gap")
            check("a_recording_with_a_gap_is_never_doubled", len(seen[0]) == 1 and seen[0][0][0] == seen[0][0][1] and seen[0] == seen[1] == seen[2], seen); await close(ctx, B, "second_tabs")

        jobs = [("iphone", iphone), ("second", second), ("stays", stays), ("before", before), ("switch", switch), ("killed", killed), ("full", full), ("broken", broken), ("restarts", restarts), ("store", store), ("late", late), ("refused", refused), ("tabs", tabs), ("rollback", rollback), ("long", long), ("backup", backup), ("private", private), ("fits", fits)]   # (the longest first)
        assert set(STORE) <= {n for n, _ in jobs}, STORE
        gate = asyncio.Semaphore(4)
        async def run(name, f):
            if name not in only.split(',') if only else (name in STORE) != (HALF == 'store'): return
            async with gate:
                t0 = time.monotonic()
                try: await f()
                except Exception as e: check(f"{name}_ran_to_the_end", False, str(e)[:500])
                print(f"  {name}: {time.monotonic() - t0:.0f} s", flush=True)
        await asyncio.gather(*[run(n, f) for n, f in jobs]); await run("many", many); await b.close()   # (the timing on its own)
    print(f"{passes} passed, {len(fails)} failed"); print("ALL PASS" if not fails else f"FAILED: {fails}"); return 1 if fails else 0
sys.exit(asyncio.run(main()))
