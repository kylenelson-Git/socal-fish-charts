"""A backup says which photos aren't in it, and is never a file the app itself would refuse (Dec 28, 2026).
A photo that couldn't be read was left out without a word, and "Backup saved" came up for a file over the size a restore takes. The spots, catches
and pictures here are invented.
    python3 tools/run_gate.py --only test_backup_photos.py"""
import asyncio, json, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
passes, fails = 0, []
def check(name, ok, info=""):
    global passes
    if ok: passes += 1; print("PASS", name, flush=True)
    else: fails.append(name); print("FAIL", name + ":", json.dumps(info, default=str)[:600], flush=True)
PIC = lambda i: "data:image/jpeg;base64," + ("ABC" + str(i)) * 2000   # 8,000 letters: 6,000 bytes
FILE = {"app": "socal-fish-charts", "v": 1, "marks": [{"name": "Gull Rock", "lat": 32.81, "lon": -117.35, "type": "reef", "t": "2026-11-02T15:00:00.000Z"}],
        "log": [{"id": f"c{i}", "v": 1, "t": f"2026-11-{10 + i}T15:20:00.000Z", "lat": 32.8, "lon": -117.3, "species": "Calico bass", "count": 1, "kept": "kept", "photo": f"p{i}", "cond": {}} for i in (3, 1, 2)], "photos": {f"p{i}": PIC(i) for i in (1, 2, 3)}}
OPEN = "(() => new Promise(r => { const q = indexedDB.open('sfc'); q.onsuccess = () => r(q.result); }))()"
DROP = "async ids => { const db = await " + OPEN + "; await new Promise(r => { const t = db.transaction('photos', 'readwrite'); for (const i of ids) t.objectStore('photos').delete(i); t.oncomplete = r; }); db.close(); }"
GET_FAILS = "id => { const g = IDBObjectStore.prototype.get; IDBObjectStore.prototype.get = function (k) { if (k === id) throw new DOMException('damaged', 'UnknownError'); return g.call(this, k); }; }"
READ_FAILS = "() => { const f = FileReader.prototype.readAsDataURL; let n = 0; FileReader.prototype.readAsDataURL = function (b) { if (n++) return f.call(this, b); setTimeout(() => this.onerror && this.onerror(new Event('error'))); }; }"
SHARE = "() => { navigator.canShare = () => true; navigator.share = async d => { window.__file = d.files[0]; }; }"


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def phone():
            ctx = await b.new_context(viewport={"width": 390, "height": 844}, timezone_id="America/Los_Angeles", service_workers="block", accept_downloads=True)
            seed = {"sfc.test": "1", "sfc.portSet": "1", "sfc.tipsSeen": "1", "sfc.ver": '"9.9.9"', "sfc.state": json.dumps({"port": 0, "screen": "day"})}
            await ctx.add_init_script(f"try {{ for (const [k, v] of Object.entries({json.dumps(seed)})) if (!localStorage.getItem(k)) localStorage.setItem(k, v); localStorage.setItem('sfc.bkNudge', String(Date.now())); }} catch (e) {{}}")
            await ctx.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort()); pg = await ctx.new_page(); pg.errs = []; pg.on("pageerror", lambda e: pg.errs.append(str(e)[:300]))
            await pg.goto(BASE + "index.html#map", wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(700); return ctx, pg
        said = lambda pg: pg.evaluate("document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent")
        async def restore(pg, d): await pg.evaluate("async t => { await sfcT.imp.restore(t); }", json.dumps(d)); await pg.wait_for_timeout(200); return await said(pg)
        last = lambda pg: pg.evaluate("!!localStorage.getItem('sfc.lastBackup')")
        async def backup(pg):
            async with pg.expect_download(timeout=20000) as d: await pg.evaluate("document.querySelector('#setBackup').click()")
            f = open(await (await d.value).path()).read(); await pg.wait_for_timeout(200); return json.loads(f), await said(pg), len(f.encode())

        # what each phone's photos are like, what's in the file, what the message says, and whether it counts as a backup made
        for tag, js, arg, there, words, counts in (
                ("all_there", None, None, ["p1", "p2", "p3"], "", True),
                ("one_gone", DROP, ["p2"], ["p1", "p3"], "1 photo is no longer on this phone and isn’t in it.", True),
                ("two_gone", DROP, ["p2", "p3"], ["p1"], "2 photos are no longer on this phone and aren’t in it.", True),
                ("one_unreadable", GET_FAILS, "p1", ["p2", "p3"], "1 photo couldn’t be read and isn’t in it.", False),
                ("one_that_breaks_while_it_is_read", READ_FAILS, None, ["p1", "p2"], "1 photo couldn’t be read and isn’t in it.", False)):
            ctx, pg = await phone(); await restore(pg, FILE)
            if js: await pg.evaluate(js, arg)
            try: d, t, _ = await backup(pg)
            except Exception as e: check(f"{tag}_a_file_is_made", False, [str(e)[:120], await said(pg)]); await ctx.close(); continue
            check(f"{tag}_the_rest_is_in_the_file", sorted(d["photos"]) == there and len(d["log"]) == 3 and len(d["marks"]) == 1, sorted(d["photos"]))
            check(f"{tag}_the_message_says_so", words in t and ("⚠️" in t or "Keep your older backups" in t) if words else ("Keep it somewhere private" in t and "photo" not in t), t); check(f"{tag}_{'it_counts' if counts else 'it_doesnt_count'}_as_done", await last(pg) == counts, t); check(f"{tag}_no_page_errors", not pg.errs, pg.errs); await ctx.close()

        # the share menu's card says it too, before anything is shared
        ctx, pg = await phone(); await restore(pg, FILE); await pg.evaluate(DROP, ["p1"]); await pg.evaluate(SHARE); await pg.evaluate("document.querySelector('#setBackup').click()"); await pg.wait_for_selector("#bkCard:not([hidden])", timeout=20000)
        t = await pg.evaluate("document.querySelector('#bkInfo').textContent"); check("the_card_says_it", "1 photo is no longer on this phone and isn’t in it." in t, t); await pg.evaluate("document.querySelector('#bkShare').click()"); await pg.wait_for_timeout(400); t = await said(pg); check("and_the_message_after_sharing", "1 photo is no longer on this phone" in t, t); await ctx.close()

        # too big for one file: the oldest photos stay out, the app says so, and it opens what it saved
        ctx, pg = await phone(); await restore(pg, FILE); await pg.evaluate("sfcT.bkMax = 20000"); d, t, size = await backup(pg)
        check("too_big_the_oldest_photo_stays_out", sorted(d["photos"]) == ["p2", "p3"] and len(d["log"]) == 3, sorted(d["photos"])); check("too_big_it_says_so", "1 photo of your oldest catches doesn’t fit in one file and isn’t in it." in t and "older backups" in t, t); check("too_big_the_file_is_one_the_app_opens", size <= 20000, size); await ctx.close()
        ctx, pg = await phone(); await pg.evaluate("sfcT.bkMax = 20000"); t = await restore(pg, d); check("too_big_it_comes_back_and_names_the_missing_photo", "Restored 1 mark" in t and "3 catches" in t and "1 photo wasn’t in the file" in t, t); await ctx.close()
        ctx, pg = await phone(); await restore(pg, FILE); await pg.evaluate("sfcT.bkMax = 300"); d, t, _ = await backup(pg); check("too_big_without_any_photo_it_is_no_backup_to_rely_on", d["photos"] == {} and "too big for the app to open again" in t and not await last(pg), t)
        t = await restore(pg, d); check("and_the_app_does_refuse_it", "too big" in t, t); await ctx.close()

        # restoring: a file that names photos it doesn't hold says how many; the second time, and with every photo in it, it says nothing
        ctx, pg = await phone(); part = {**FILE, "photos": {"p1": PIC(1)}}; t = await restore(pg, part); check("restore_says_how_many_photos_were_missing", "3 catches" in t and "2 photos weren’t in the file" in t, t)
        t = await restore(pg, FILE); check("the_whole_file_fills_them_in", "weren’t in the file" not in t, t); n = len((await backup(pg))[0]["photos"]); check("and_all_three_are_there", n == 3, n); check("restore_no_page_errors", not pg.errs, pg.errs); await ctx.close(); await b.close()
    print(f"\n{passes} passed, {len(fails)} failed" + (f": {', '.join(fails)}" if fails else ""), flush=True); sys.exit(1 if fails else 0)

if __name__ == "__main__": asyncio.run(main())
