"""Two open copies of the app keep each other's catches and tracks (Dec 24, 2026): an edit saves only what was changed in its own form, a deleted catch doesn't come back without a question,
no photo is lost or left over, and a backup holds the tracks as the phone has them now. A copy that's "asleep" hears nothing from the other one, as a phone's sleeping tab does.
Every catch, track and position here is invented.
    python3 tools/run_gate.py --only test_catch_two_tabs.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_catch_two_tabs.py)"""
import asyncio, base64, datetime, json, sys, time
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment
fails, passes, errs = [], 0, []
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str)[:700] if info is not None else ''}", flush=True)
PIC = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
def entry(i, ago=30, photo=None, **k):
    return {"id": i, "v": 1, "t": (FIX - datetime.timedelta(hours=ago)).strftime("%Y-%m-%dT%H:%M:%S.000Z"), "lat": 33.29, "lon": -118.27, "src": "gps", "species": "Yellowtail", "count": 2, "kept": "kept", "size": {"v": 18, "u": "lb"}, "bait": "Sardine", "method": "", "notes": "first", "photo": photo,
            "cond": {"live": True, "sst": {"f": 50.5, "day": "2026-12-09"}, "moon": {"name": "Full moon", "lit": 99}, "sun": {"phase": "day", "txt": "midday"}, "tide": {"station": "made up", "ft": 1, "rising": True, "since": "low", "sinceMin": 5, "next": {"type": "high", "t": 0, "ft": 2}, "swing": 3}}, **k}
def track(i, name, n): return {"id": i, "name": name, "start": 1796900000000 + n * 1000, "pts": [[33.5, -118.4, 0, 5], [33.6, -118.5, 600, 5]], "dist": 5, "dur": 600}
def spot(name, lat): return {"name": name, "lat": lat, "lon": -118.3, "type": "pin", "t": "2026-12-01T00:00:00.000Z"}
def backup(**k): return json.dumps({"app": "socal-fish-charts", "v": 1, "marks": [], "routes": [], "tracks": [], "log": [], "photos": {"p1": "data:image/png;base64," + PIC}, **k})
SEED = {'sfc.test': '1', 'sfc.state': json.dumps({"screen": "day", "port": 0}), 'sfc.ver': '"9.9.9"', 'sfc.portSet': '1', 'sfc.tipsSeen': '1', 'sfc.lastBackup': str(int(FIX.timestamp() * 1000)), 'sfc.bkNudge': str(int(FIX.timestamp() * 1000))}
INIT = """(() => { for (const [t, e] of [[window, 'storage'], [window, 'pageshow'], [document, 'visibilitychange']]) t.addEventListener(e, x => { if (window.__asleep) x.stopImmediatePropagation(); }, true);
  // The sleeping tab must also miss the new catch-change broadcast.
  if (window.BroadcastChannel) window.BroadcastChannel = class extends BroadcastChannel {
    constructor(name) {
      super(name);
      if (name === 'sfc-log-change') this.addEventListener('message', e => {
        if (window.__asleep) e.stopImmediatePropagation();
      }, true);
    }
  };
  try { Object.defineProperty(navigator, 'canShare', { configurable: true, value: undefined }); if (!localStorage.getItem('sfc.test')) for (const [k, v] of Object.entries(SEED)) localStorage.setItem(k, v); } catch (e) {} })();""".replace("SEED", json.dumps(SEED))
LOOK = """new Promise(r => { const o = indexedDB.open('sfc'); o.onupgradeneeded = () => o.transaction.abort(); o.onerror = () => r([[], []]); o.onsuccess = () => { const d = o.result, tx = d.transaction(['log', 'photos']), a = tx.objectStore('log').getAll(), b = tx.objectStore('photos').getAllKeys(); tx.oncomplete = () => { d.close(); r([a.result, b.result]); }; }; })"""


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(**k):   # one phone, two copies of the app open on it
            ctx = await b.new_context(service_workers="block", viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, timezone_id="America/Los_Angeles"); await ctx.add_init_script(INIT)
            await ctx.route(lambda u: not u.startswith(BASE), lambda r: r.abort()); one = await copy(ctx); await one.evaluate("t => sfcT.imp.restore(t)", backup(**k)); await one.wait_for_timeout(200); return ctx, one, await copy(ctx)
        async def copy(ctx):
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.on("pageerror", lambda e: errs.append(str(e)[:300])); await pg.clock.set_system_time(FIX)
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(500); return pg
        async def sleep(pg): await pg.evaluate("window.__asleep = true")
        async def wake(pg): await pg.evaluate("window.__asleep = false; document.dispatchEvent(new Event('visibilitychange'))"); await pg.wait_for_timeout(400)
        async def until(fn, s=6):
            end = time.monotonic() + s
            while time.monotonic() < end:
                if await fn(): return True
                await asyncio.sleep(.1)
            return False
        async def look(pg): log, ph = await pg.evaluate(LOOK); return {e["id"]: e for e in log}, ph
        toast = lambda pg: pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').innerText.replace(/\\s+/g, ' ').trim()")
        T = lambda pg, sel: pg.evaluate("s => { const e = document.querySelector(s); return e && e.checkVisibility() ? e.innerText.replace(/\\s+/g, ' ').trim() : ''; }", sel)
        shut = lambda pg: pg.evaluate("document.querySelector('#logForm').hidden")
        async def tap(pg, sel): await pg.evaluate("s => document.querySelector(s)?.click()", sel)
        listed = lambda pg: pg.evaluate("[...document.querySelectorAll('#logList li[data-id]')].map(l => l.dataset.id).sort()")
        async def edit(pg, i):   # the Log's own Edit button; True when the form opened
            await pg.evaluate("""i => { const q = s => document.querySelector(`#logList ${s}="${i}"]`); if (!q('[data-edit')) q('[data-open')?.click(); }""", i)
            await until(lambda: pg.evaluate("i => !!document.querySelector(`#logList [data-edit=\"${i}\"]`)", i), 3); await tap(pg, f'#logList [data-edit="{i}"]'); await until(lambda: opened(pg), 2); return await opened(pg)
        async def opened(pg): return not await shut(pg)
        async def photo(pg): await pg.set_input_files('#lfPhoto', files=[{"name": "a.png", "mimeType": "image/png", "buffer": base64.b64decode(PIC)}]); await pg.wait_for_timeout(300)
        async def save(pg): await tap(pg, '#lfSave'); return await until(lambda: shut(pg), 5)
        async def confirm_delete(pg):
            ask = pg.locator('#deleteAsk[open]')
            await ask.get_by_role('button', name='Delete', exact=True).click()
            await pg.wait_for_selector('#toast:not([hidden]) .undo')
        async def erase(pg, i):
            await edit(pg, i)
            await tap(pg, '#lfDelete')
            await confirm_delete(pg)
            assert await until(lambda: shut(pg))
            assert i not in (await look(pg))[0]
        async def calm(pg):   # the app gives the log 1.5 s before it opens a form on what it has: wait for a moment when the phone reads it well inside that
            async def quick(): t0 = time.monotonic(); await look(pg); return time.monotonic() - t0 < .3
            for _ in range(60):
                if await quick() and await quick(): return
                await asyncio.sleep(.5)
        whole = lambda log, ph: sorted(e["photo"] for e in log.values() if e["photo"]) == sorted(ph)   # each photo belongs to a catch, and each catch has its own
        note = lambda pg: pg.evaluate("document.querySelector('#lfNotes').value")

        async def split_photo():
            ctx, one, two = await phone(log=[entry('c1',30,'p1')])
            try:
                await one.evaluate("sfcT.v036.edit('c1')")
                await photo(one)
                await one.wait_for_function("()=>document.querySelector('#lfThumb').src.startsWith('blob:')")
                await one.evaluate('''() => {
                    const proto = IDBObjectStore.prototype, put = proto.put;
                    window.halfWrites = 0;
                    proto.put = function(item,...args) {
                      if (this.name === 'log' && item.photo && item.photo !== 'p1') {
                        halfWrites++;
                        throw new DOMException('Synthetic full phone','QuotaExceededError');
                      }
                      return put.call(this,item,...args);
                    };
                }''')
                await tap(one, '#lfSave')
                await one.wait_for_function("()=>window.halfWrites && !document.querySelector('#lfSave').disabled && document.querySelector('#toast.saveError:not([hidden])')")
                log, photos = await look(two)
                check('photo_and_catch_rollback_edit',
                      sorted(log)==['c1'] and log['c1']['photo']=='p1' and photos==['p1'] and await opened(one),
                      [list(log),photos])
            finally:
                await ctx.close()

        await split_photo()

        async def saves():
            ctx, one, two = await phone(log=[entry('c1', 30, 'p1'), entry('c2', 31), entry('c3', 32)]); was = (await look(one))[0]
            await sleep(two); await edit(two, 'c1'); await edit(one, 'c1'); await photo(one); await one.fill('#lfBait', 'Squid'); await save(one); new = (await look(one))[0]['c1']['photo']
            await two.fill('#lfNotes', 'typed in the other'); await save(two); log, ph = await look(two)
            check("a_new_photo_from_the_other_copy_stays", new != was['c1']['photo'] and log['c1']['photo'] == new and whole(log, ph), [log['c1']['photo'], new, ph])
            check("each_copys_own_change_is_there", (log['c1']['notes'], log['c1']['bait']) == ('typed in the other', 'Squid'), log['c1'])
            check("nothing_else_changed", {k: v for k, v in log['c1'].items() if k not in ('notes', 'bait', 'photo')} == {k: v for k, v in was['c1'].items() if k not in ('notes', 'bait', 'photo')}, [was['c1'], log['c1']])
            await wake(two); await sleep(two); await edit(one, 'c2'); await edit(two, 'c2'); await photo(one); await save(one); await photo(two); await save(two); log, ph = await look(two); check("a_photo_from_both_the_last_one_stays_and_none_is_left_over", whole(log, ph) and log['c2']['photo'], [log['c2']['photo'], ph])
            await wake(two); await sleep(two); await edit(two, 'c3'); await edit(one, 'c3'); await one.fill('#lfNotes', 'A long note typed on the boat'); await tap(one, '#lfStep [data-d="1"]'); await save(one); await two.fill('#lfSize', '26'); await tap(two, '#lfKept [data-k=released]'); await save(two); e = (await look(two))[0]['c3']
            check("a_note_from_one_and_a_size_from_the_other", (e['notes'], e['count'], e['size']['v'], e['kept']) == ('A long note typed on the boat', 3, 26, 'released'), e)
            await wake(one); await sleep(two); await edit(one, 'c3'); await one.fill('#lfNotes', 'newer still'); await save(one); ok = await edit(two, 'c3'); check("the_edit_form_opens_with_what_is_stored_now", ok and await note(two) == 'newer still', [ok, await note(two)]); await tap(two, '#lfClose')
            # its place changed in one copy and its time in the other: it keeps no other place's or time's readings as its own
            await edit(two, 'c3'); await edit(one, 'c3'); await tap(one, '#lfMove'); await tap(one, '#lfWays [data-way=type]'); await one.fill('#lfLL', '33.60, -118.60'); await tap(one, '#lfLLUse'); await save(one)
            await two.evaluate("(() => { const t = document.querySelector('#lfTime'); t.value = '2026-12-08T08:00'; t.dispatchEvent(new Event('change', { bubbles: true })); })()"); await save(two); e = (await look(two))[0]['c3']; c = e['cond']
            check("moved_in_one_and_a_new_time_in_the_other", (e['lat'], e['lon'], e['t'], e['src']) == (33.6, -118.6, '2026-12-08T16:00:00.000Z', 'typed') and 'sst' not in c and (c.get('tide') or {}).get('sinceMin') != 5 and (c.get('was') or {}).get('sst') == was['c3']['cond']['sst'], e)
            await sleep(one); await wake(two); await edit(two, 'c1'); await photo(two); await save(two)
            # The old photo has been replaced. Never delete a different snapshot.
            latest, photos = await look(two)
            assert latest['c1']['photo'] != new and latest['c1']['photo'] in photos and new not in photos
            await one.evaluate("i => sfcT.v036.edit(i)", 'c1')
            await tap(one, '#lfDelete')
            await one.wait_for_selector('#toast.saveError:not([hidden])')
            check("stale_photo_delete_refused", await opened(one) and "photo is unavailable" in await toast(one)
                  and not await one.locator('#deleteAsk[open]').count()
                  and await look(one) == (latest, photos), await toast(one))
            await tap(one, '#lfClose')
            await wake(one)
            await one.wait_for_selector('#toast.saveError', state='hidden', timeout=15000)
            await erase(one, 'c1')
            log, ph = await look(one)
            check("deleted_with_a_photo_added_elsewhere_none_is_left_over", 'c1' not in log and whole(log, ph), [list(log), ph]); await ctx.close()

        async def gone():
            ctx, one, two = await phone(log=[entry('c1', 30, 'p1'), entry('c2', 31, 'p1'), entry('c3', 32), entry('c4', 33)])
            await sleep(two); await edit(two, 'c1'); await two.fill('#lfNotes', 'half typed'); await erase(one, 'c1'); await wake(two)
            check("back_on_screen_the_deleted_one_is_gone_from_the_list", await listed(two) == ['c2', 'c3', 'c4'], await listed(two)); check("and_what_was_typed_in_the_open_form_is_there", await opened(two) and await note(two) == 'half typed', await note(two))
            await tap(two, '#lfSave'); await until(lambda: asks(two)); await two.wait_for_timeout(100); log, ph = await look(two); ask = await T(two, '#lfAsk')
            check("saving_a_deleted_catch_asks_first", 'c1' not in log and ask == 'This catch was deleted in another window. Leave it deleted Save it again' and await note(two) == 'half typed' and whole(log, ph), [list(log), ask, await toast(two), ph])
            await two.screenshot(path='/tmp/catch-gone.png'); await two.wait_for_timeout(800); await tap(two, '#lfAskOld'); await two.wait_for_timeout(300); check("leave_it_deleted_does", await shut(two) and 'c1' not in (await look(two))[0], list((await look(two))[0]))
            await sleep(two); await edit(two, 'c2'); await two.wait_for_timeout(300); await two.fill('#lfNotes', 'still mine'); await erase(one, 'c2'); await tap(two, '#lfSave'); await until(lambda: asks(two)); await two.wait_for_timeout(800); await tap(two, '#lfAskNew'); await until(lambda: shut(two)); log, ph = await look(two)
            new = [e for k, e in log.items() if k not in ('c3', 'c4')]; check("save_it_again_keeps_what_was_typed_and_the_photo", len(new) == 1 and (new[0]['notes'], new[0]['species'], new[0]['src'], new[0]['cond'].get('sst', {}).get('f')) == ('still mine', 'Yellowtail', 'gps', 50.5) and new[0]['photo'] and whole(log, ph), [new, ph])
            await wake(one); check("the_other_copy_shows_it", len(await listed(one)) == 3, await listed(one))
            await wake(two); await sleep(two); await two.evaluate("document.querySelector('#logList [data-open=\"c3\"]').click()"); await two.wait_for_timeout(300); await erase(one, 'c3'); await calm(two); ok = await edit(two, 'c3')
            check("edit_on_a_deleted_one_says_so", not ok and 'c3' not in await listed(two) and await toast(two) == 'That catch was deleted in another window.', [ok, await toast(two), await listed(two)])
            await sleep(one); await edit(one, 'c4'); await one.fill('#lfNotes', 'mine'); await wake(two); await edit(two, 'c4'); await two.fill('#lfBait', 'Squid'); await save(two); await wake(one)
            check("a_change_elsewhere_leaves_an_open_form_alone", await opened(one) and await note(one) == 'mine' and await one.evaluate("document.querySelector('#lfBait').value") == 'Sardine', await note(one)); await save(one); e = (await look(one))[0]['c4']; check("and_both_are_saved", (e['notes'], e['bait']) == ('mine', 'Squid'), e); await ctx.close()
        async def asks(pg): return bool(await T(pg, '#lfAsk')) or await shut(pg)

        async def tracks():
            ctx, one, two = await phone(tracks=[track('t1', 'Morning run', 1), track('t2', 'Evening run', 2)]); await sleep(one); await sleep(two)
            async def saved(pg):
                async with pg.expect_download() as d: await tap(pg, '#setBackup')
                j = json.loads(open(await (await d.value).path()).read())
                await pg.click("#bkConfirm")
                return [t["name"] for t in j["tracks"]], await toast(pg)
            await one.evaluate("t => sfcT.imp.restore(t)", backup(tracks=[track('t3', 'Night run', 3)])); await one.wait_for_timeout(300); got, say = await saved(two)
            check("a_track_from_the_other_copy_is_in_the_backup", got == ['Morning run', 'Evening run', 'Night run'] and '3 tracks' in say, [got, say])
            await tap(one, '#trackList [data-tdel=t1]')
            await confirm_delete(one)
            got, say = await saved(two); check("a_deleted_track_isnt", got == ['Evening run', 'Night run'] and '2 tracks' in say, [got, say])
            await one.evaluate("document.querySelector('#toast .undo')?.click()"); await one.wait_for_timeout(400); got, say = await saved(two); check("brought_back_by_undo_it_is", got == ['Morning run', 'Evening run', 'Night run'], [got, say])
            s = await ctx.new_cdp_session(one); await s.send('Storage.clearDataForOrigin', {'origin': BASE.rstrip('/'), 'storageTypes': 'indexeddb'}); await one.wait_for_timeout(300); got, say = await saved(two); check("a_database_the_phone_cleared_is_no_delete", len(got) == 3, [got, say]); await ctx.close()

        async def undo():
            both = [spot('X', 33.1), spot('Y', 33.2)]; ctx, one, two = await phone(marks=both); names = lambda pg: pg.evaluate("JSON.parse(localStorage.getItem('sfc.marks')).map(m => m.name)"); rows = lambda pg: pg.evaluate("document.querySelectorAll('#markList li').length")
            cut = lambda pg: pg.evaluate("[...document.querySelectorAll('#markList li')].find(l => l.textContent.includes('X')).querySelector('[data-del]').click()"); back = lambda pg: pg.evaluate("document.querySelector('#toast .undo')?.click()")
            for how in ('', '_asleep'):
                await cut(one); await confirm_delete(one); await one.wait_for_timeout(200)
                if how: await sleep(one)
                await two.evaluate("t => sfcT.imp.restore(t)", backup(marks=both)); await two.wait_for_timeout(300); mid = await names(two); await back(one); await one.wait_for_timeout(300)
                check(f"undo_of_a_spot_thats_back_already_doesnt_double_it{how}", sorted(mid) == ['X', 'Y'] and sorted(await names(one)) == ['X', 'Y'] and await rows(one) == 2 and await toast(one) == 'X is back', [mid, await names(one), await rows(one)])
            await cut(one); await confirm_delete(one); await one.wait_for_timeout(200); await back(one); await one.wait_for_timeout(200); check("undo_still_brings_one_back", sorted(await names(one)) == ['X', 'Y'], await names(one)); await ctx.close()

        await asyncio.gather(saves(), gone()); await asyncio.gather(tracks(), undo())
        check("no_page_errors", not errs, errs); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (': ' + ', '.join(fails) if fails else '')); sys.exit(1 if fails else 0)
asyncio.run(main())
