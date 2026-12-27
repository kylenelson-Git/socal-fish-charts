"""Groups: every message reaches every phone, a deleted post leaves them all, typed text is kept (requirements G1, G2 and G3 of
"Tester faults found Dec 23, 2026"; also a half-filled hot bite that a check replaced, and the way back in after being removed).
Made-up phones against the group server's own code, run here (tools/crew_dev.py). Every name, position and message is invented.
    python3 tools/run_gate.py --only test_group_delivery.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_group_delivery.py)"""
import asyncio, functools, json, pathlib, sys, time
from urllib.parse import parse_qs, urlsplit
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent)); from crew_dev import API, DevServer
from playwright.async_api import async_playwright
import patient  # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
DEV = DevServer()
fails, passes = [], 0
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; print(f"PASS {name}", flush=True)
    else: fails.append(name); print(f"FAIL {name}: {json.dumps(info, default=str, ensure_ascii=False)[:600] if info is not None else ''}", flush=True)
BACK = "document.dispatchEvent(new Event('visibilitychange'))"   # the app comes back on screen: a routine check
TOAST = "document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent"
MSGS = "sfcT.chat.list().map(m => m.x)"
SHOWN = "[...document.querySelectorAll('#chList li[data-c] p')].map(p => p.textContent)"
ONMAP = "[...document.querySelectorAll('.cwm')].length"
FEED = "[...document.querySelectorAll('#grpFeed li b')].map(b => b.textContent)"
CLOSE = "document.querySelector('#crewCard').hidden || document.querySelector('#crewCard [data-cx]').click()"
DOT = "document.querySelector('#grpDot').hidden ? '' : document.querySelector('#grpDot').textContent"
posts = lambda pg: pg.evaluate("Object.values(JSON.parse(localStorage['sfc.crewPosts'] || '{}')).flat().map(p => p.n || p.sp)")


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()

        async def phone(name):   # a phone in signal; ctx.hook(route, method, path, query) may answer a call itself (returns True)
            ctx = await b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles', service_workers='block')
            await DEV.route(ctx); ctx.hook, ctx.calls = None, []
            async def seen(route):
                u = urlsplit(route.request.url); m, path, q = route.request.method, u.path.split('/', 4)[-1], parse_qs(u.query)
                ctx.calls.append((m, path, int(q['since'][0]) if 'since' in q else None))
                if ctx.hook and await ctx.hook(route, m, path, q): return
                await route.fallback()
            await ctx.route(API + '/**', seen)
            state = json.dumps(json.dumps({"screen": "day", "port": 0}))
            await ctx.add_init_script("Object.defineProperty(Navigator.prototype, 'onLine', { configurable: true, get: () => true });"
                f"if (!localStorage.getItem('sfc.test')) {{ localStorage.setItem('sfc.test', '1'); localStorage.setItem('sfc.state', {state}); localStorage.setItem('sfc.ver', '\"9.9.9\"');"
                f" localStorage.setItem('sfc.portSet', '1'); localStorage.setItem('sfc.tipsSeen', '1'); localStorage.setItem('sfc.lastBackup', String(Date.now())); localStorage.setItem('sfc.crewMe', JSON.stringify('{name}')); }}")
            pg = await ctx.new_page(); pg.set_default_timeout(8000); pg.errs = []; pg.on('pageerror', lambda e: pg.errs.append(str(e)[:300]))
            await pg.route(lambda u: not u.startswith(BASE) and not u.startswith(API), lambda r: r.abort())
            await start(pg); return ctx, pg

        async def start(pg):
            await (pg.reload if pg.url.startswith(BASE) else functools.partial(pg.goto, BASE + "index.html#map"))(wait_until="domcontentloaded", timeout=60000); await pg.wait_for_selector("body[data-ready='1']", timeout=60000)

        async def until(pg, js, want=True, ms=6000, *, match=None):
            match = match or f"value => JSON.stringify(value) === JSON.stringify({json.dumps(want)})"
            await patient.until(pg, f"({match})({js})", ms)
            return await pg.evaluate(js)

        async def make(pg, name):
            await pg.evaluate("document.querySelector('#crewNew').click()"); await pg.fill('#cwName', name); await pg.evaluate("document.querySelector('#cwMake').click()")
            await patient.until(pg, "!!document.querySelector('#cwLink')?.value")
            link = await pg.input_value('#cwLink'); await pg.evaluate(CLOSE); return link

        async def join(pg, link):
            await pg.evaluate("l => { location.hash = l.slice(l.indexOf('#')); }", link)
            await pg.click('#cwJoin'); await pg.wait_for_selector('#cwLeave', state='attached'); await pg.evaluate(CLOSE)

        async def chat(pg, i=None, *, refresh=True):
            # The first paint uses stored messages. A successful read paints the list again.
            await pg.evaluate("""id => {
                sfcT.chat.open(id);
                window.chatBeforeRead = document.querySelector('#chList').firstElementChild;
            }""", i)
            if refresh: await patient.until(pg, "!window.chatBeforeRead.isConnected")

        async def say(pg, text, *, wait=True):
            await pg.fill('#chText', text); await pg.evaluate("document.querySelector('#chGo').click()")
            if wait: await send_finished(pg)

        async def send_finished(pg):
            await patient.until(pg, '!!document.querySelector("#chGo:enabled")')

        REMEMBER_GROUPS = "window.groupsBeforeCheck = document.querySelector('#crewList').firstElementChild"
        GROUPS_PAINTED = "!window.groupsBeforeCheck?.isConnected"

        async def back(pg):
            # Visibility starts an asynchronous check. Its results redraw the group rows.
            await pg.evaluate(f"{BACK}; {REMEMBER_GROUPS}")
            await patient.until(pg, GROUPS_PAINTED)

        async def whole(pg): await pg.evaluate("sfcT.chat.sync(true)")   # every post read again, as when Groups is opened

        async def tell(pg, spot, la=33.4, lo=-118.1):
            await pg.evaluate("a => sfcT.tellAt(...a)", [la, lo]); await pg.evaluate("document.querySelector('#cwKind [data-k=spot]').click()"); await pg.fill('#cwSpot', spot)
            await pg.evaluate("document.querySelector('#cwSend').click()"); await pg.wait_for_selector('#cwLeave', state='attached'); await pg.evaluate(CLOSE)

        async def open_group(pg, gid):
            await pg.evaluate("""id => {
                document.querySelector(`#crewList [data-crew="${id}"]`).click();
                window.groupBeforeRead = document.querySelector('#cwLeave');
            }""", gid)
            await patient.until(pg, "!window.groupBeforeRead?.isConnected && !!document.querySelector('#cwLeave')")

        async def delete_message(pg):
            last = pg.locator('#chList li.me [data-cdel]').last
            mid = await last.evaluate("b => b.closest('li').dataset.c")
            button = pg.locator(f'#chList li[data-c="{mid}"] [data-cdel]')
            await button.evaluate('b => b.click()')
            await pg.wait_for_selector(f'#chList li[data-c="{mid}"] [data-cdel][data-armed="1"]', state='attached')
            await button.evaluate('b => b.click()')
            await pg.wait_for_selector(f'#chList li[data-c="{mid}"]', state='detached')

        def hold_request(ctx, method, path, *, snapshot=False, fail=False):
            reached, release, finished = asyncio.Event(), asyncio.Event(), asyncio.Event()

            async def held(route, m, p, q):
                if (m, p) != (method, path): return False
                ctx.hook = None
                try:
                    response = await route.fetch(url=DEV.base + route.request.url[len(API):]) if snapshot else None
                    reached.set()
                    await release.wait()
                    if fail: await route.abort('timedout'); return True
                    if response: await route.fulfill(response=response); return True
                    return False
                finally:
                    finished.set()

            ctx.hook = held
            return reached, release, finished

        async def pending(event): await asyncio.wait_for(event.wait(), 9)
        async def clear_toast(pg): await pg.evaluate("document.querySelector('#toast').hidden = true")

        ca, A = await phone('Ann'); cb, B = await phone('Bob')
        link = await make(A, 'Boys'); await join(B, link); gid = await A.evaluate("sfcT.chat.crews[0].i")

        # ---------- G1: every message reaches every phone ----------
        await chat(A); await chat(B); await say(B, 'B1 warden at the ramp'); await say(A, 'A1 anyone out?')
        await A.evaluate("sfcT.chat.tick()"); got = await until(A, MSGS, ['B1 warden at the ramp', 'A1 anyone out?'], 3000)
        check("G1_a_message_sent_just_before_yours_arrives", got == ['B1 warden at the ramp', 'A1 anyone out?'] and await A.evaluate(SHOWN) == got, got)
        check("G1_and_yours_reaches_the_other_phone", (await B.evaluate("sfcT.chat.tick()"), await until(B, MSGS, ['B1 warden at the ramp', 'A1 anyone out?'], 3000))[1] == ['B1 warden at the ramp', 'A1 anyone out?'], await B.evaluate(MSGS))
        # Ann sends with the chat then closed: Bob's message, sent before hers and fetched after, still counts as new
        await say(B, 'B2 birds at the 14'); await say(A, 'A2 on my way'); await A.evaluate(CLOSE); await clear_toast(A); await back(A)
        t, dot = await until(A, TOAST, ms=3000, match="text => text.includes('B2')"), await A.evaluate(DOT)
        check("G1_it_counts_as_new_when_the_chat_is_closed", 'B2 birds' in t and dot == '1', [t, dot])
        await clear_toast(A); await back(A); check("G1_and_is_announced_once", await A.evaluate(TOAST) == '' and await A.evaluate(DOT) == '1', [await A.evaluate(TOAST), await A.evaluate(DOT)])
        await chat(A); check("G1_reading_the_chat_clears_the_count", await until(A, DOT, '', 2000) == '', await A.evaluate(DOT))
        n = len(ca.calls); await A.evaluate(CLOSE); await back(A); await back(A)
        check("G1_with_nothing_new_the_chat_isnt_asked_again", not [c for c in ca.calls[n:] if c[1] == 'chat'], ca.calls[n:])
        # deleted for everyone: gone, and it stays gone
        await chat(B); await delete_message(B)
        await chat(A); await A.evaluate("sfcT.chat.tick()"); await A.evaluate("sfcT.chat.tick()"); got = await A.evaluate(MSGS)
        check("G1_a_deleted_message_goes_and_stays_gone", got == ['B1 warden at the ramp', 'A1 anyone out?', 'A2 on my way'], got)

        # a phone updating to this version with a list that already misses one: found again, once, with no toast and no count
        await A.evaluate("""() => { const c = JSON.parse(localStorage['sfc.crewChat']), i = Object.keys(c).find(k => k !== 'got'); c[i] = c[i].filter(m => !m.x.startsWith('B1')); delete c.got; localStorage['sfc.crewChat'] = JSON.stringify(c); }""")
        ca.calls.clear(); await start(A); await back(A); got = await until(A, MSGS, ['B1 warden at the ramp', 'A1 anyone out?', 'A2 on my way'], 5000)
        check("G1_after_the_update_a_missing_message_comes_back", got == ['B1 warden at the ramp', 'A1 anyone out?', 'A2 on my way'], got)
        check("G1_with_no_toast_and_no_count_for_old_messages", await A.evaluate(TOAST) == '' and await A.evaluate(DOT) == '', [await A.evaluate(TOAST), await A.evaluate(DOT)])
        await back(A); await chat(A); await A.evaluate("sfcT.chat.tick()"); q = [c[2] for c in ca.calls if c[1] == 'chat']
        check("G1_the_whole_14_days_are_asked_for_once", q[:1] == [0] and len(q) > 1 and all(x > 0 for x in q[1:]), q)
        await A.evaluate(CLOSE)

        # someone who joins later and writes before anything was fetched still gets what the server keeps
        cc, C = await phone('Cal'); await join(C, link)
        blocked_chat = asyncio.Event()
        async def nochat(route, m, path, q):
            if m == 'GET' and path == 'chat': await route.abort('internetdisconnected'); blocked_chat.set(); return True
        cc.hook = nochat; await chat(C, refresh=False); await pending(blocked_chat); await say(C, 'C1 just joined'); cc.hook = None; await C.evaluate("sfcT.chat.tick()")
        want = ['B1 warden at the ramp', 'A1 anyone out?', 'A2 on my way', 'C1 just joined']; got = await until(C, MSGS, want, 3000)
        check("G1_a_member_who_joined_later_and_wrote_first_gets_the_rest", got == want, got)
        await back(A); await chat(A)   # (Ann is up to date again)

        # equal times (made here from real messages: two in one thousandth of a second, the second stored after the phone's check)
        sim = {'n': 1, 'fail': None, 'now': 0}   # now: the server's own time in its answer, still that same thousandth the first time
        real = (await A.evaluate("([u, m]) => fetch(u, { headers: { Authorization: 'Bearer ' + m } }).then(r => r.json())", [f"{API}/v1/crews/{gid}/chat?since=0", await A.evaluate("sfcT.chat.crews[0].m")]))
        base = real['chat'][-1]['ts'] + 1000; mid = await A.evaluate("sfcT.chat.crews[0].mid"); one = next(x for x in real['chat'] if x['m'] != mid)
        at = lambda i: base + i if i < 199 else base + 198 if i == 199 else base + i   # number 199 (the 200th) and 200 straddle an answer's end with one time
        sim['ts'] = lambda i: base
        async def twins(route, m, path, q):
            if m != 'GET' or path != 'chat': return False
            since = int(q['since'][0]); items = [{**one, 'id': f'twin{i:012d}', 'ts': sim['ts'](i)} for i in range(sim['n'])]; items = sorted([x for x in items if x['ts'] > since], key=lambda x: x['ts'])
            if sim['fail'] is not None and since >= sim['fail']: await route.abort('timedout'); return True
            await route.fulfill(json={'now': base + sim['now'], 'chat': items[:200], 'gone': []}, headers={'Access-Control-Allow-Origin': '*'}); return True
        ca.hook = twins; kept_ = await A.evaluate("localStorage['sfc.crewChat']"); IDS = "sfcT.chat.list().map(m => m.id).filter(i => i.startsWith('twin'))"
        await A.evaluate("sfcT.chat.tick()"); await until(A, IDS + ".length", 1, 2000); sim.update(n=2, now=5000); await A.evaluate("sfcT.chat.tick()"); got = await until(A, IDS + ".length", 2, 2000)
        check("G1_two_messages_with_the_same_time_both_arrive", got == 2, got)
        # more than one answer's worth, the same time on both sides of the cut; and the second answer lost on the way
        base += 100000; sim.update(n=230, fail=base + 100); sim['ts'] = lambda i: base + (i if i < 200 else i - 1)
        await A.evaluate("() => { const c = JSON.parse(localStorage['sfc.crewChat']), i = Object.keys(c).find(k => k !== 'got'); c[i] = c[i].filter(m => !m.id.startsWith('twin')); localStorage['sfc.crewChat'] = JSON.stringify(c); }")
        held = await A.evaluate(MSGS); await A.evaluate("sfcT.chat.tick()"); lost = await A.evaluate(MSGS)
        check("G1_an_answer_cut_short_takes_nothing_away", all(x in lost for x in held), lost[:5])
        sim['fail'] = None; await A.evaluate("sfcT.chat.tick()"); got = await A.evaluate(IDS)
        check("G1_equal_times_at_the_end_of_a_full_answer_both_arrive", len(got) == len(set(got)) == 200 and got[-1] == 'twin%012d' % 229 and {'twin%012d' % 199, 'twin%012d' % 200} <= set(got), [len(got), got[-1:]])
        # a full phone: the list couldn't be saved, so the next check asks again
        base += 100000; sim['n'] = 1; sim['ts'] = lambda i: base; one['id'] = 'x'
        await A.evaluate("() => { window.__set = Storage.prototype.setItem; Storage.prototype.setItem = function (k, v) { if (k === 'sfc.crewChat') throw new Error('full'); return __set.call(this, k, v); }; const c = JSON.parse(localStorage['sfc.crewChat']), i = Object.keys(c).find(k => k !== 'got'); c[i] = c[i].filter(m => !m.id.startsWith('twin')); __set.call(localStorage, 'sfc.crewChat', JSON.stringify(c)); }")
        await A.evaluate("sfcT.chat.tick()"); no = await A.evaluate(IDS); await A.evaluate("() => { Storage.prototype.setItem = __set; }"); await A.evaluate("sfcT.chat.tick()"); got = await until(A, IDS + ".length", 1, 2000)
        check("G1_a_message_a_full_phone_couldnt_save_comes_with_the_next_check", no == [] and got == 1, [no, got])
        ca.hook = None; await A.evaluate("v => { localStorage['sfc.crewChat'] = v; }", kept_)   # (the made-up times are ahead of the clock)
        # a check on its way while this phone sends: its answer, from before, doesn't take the new message away, and a message deleted here meanwhile stays gone
        reached, release, _ = hold_request(ca, 'GET', 'chat', snapshot=True)
        tick = asyncio.create_task(A.evaluate("sfcT.chat.tick()"))
        await pending(reached); await say(A, 'A3 sent meanwhile'); release.set(); await tick; got = await A.evaluate(MSGS)
        check("G1_a_message_sent_while_a_check_was_out_stays", got[-1:] == ['A3 sent meanwhile'] and await A.evaluate(SHOWN) == got, got)
        await A.evaluate("sfcT.chat.tick()"); await A.evaluate("() => { const c = JSON.parse(localStorage['sfc.crewChat']); for (const i in c.got) c.got[i] = 0; localStorage['sfc.crewChat'] = JSON.stringify(c); }")
        reached, release, _ = hold_request(ca, 'GET', 'chat', snapshot=True)
        tick = asyncio.create_task(A.evaluate("sfcT.chat.tick()"))
        await pending(reached); await delete_message(A); release.set(); await tick; got = await A.evaluate(MSGS)
        check("G1_a_message_deleted_while_a_check_was_out_stays_gone", 'A3 sent meanwhile' not in got and 'A2 on my way' in got, got)
        async def empty(route, m, path, q):
            if m == 'GET' and path == 'chat': await route.fulfill(json={}, headers={'Access-Control-Allow-Origin': '*'}); return True
        await say(B, 'B3 after the empty one'); ca.hook = empty; await A.evaluate("sfcT.chat.tick()"); ca.hook = None; await A.evaluate("sfcT.chat.tick()"); got = await until(A, MSGS, ms=2500, match="messages => messages.includes('B3 after the empty one')")
        check("G1_an_empty_answer_doesnt_count_as_read", 'B3 after the empty one' in got and 'A2 on my way' in got, got); await A.evaluate(CLOSE)

        # ---------- G2: a post deleted for the group leaves the other phones ----------
        await tell(B, 'Private reef'); await tell(B, 'Kelp edge', 33.42, -118.12); await clear_toast(A); await back(A)
        check("G2_two_spots_arrive", await until(A, ONMAP, 2, 3000) == 2 and 'Private reef (and 1 more in Groups)' in await A.evaluate(TOAST), [await A.evaluate(ONMAP), await A.evaluate(TOAST)])
        # answers that failed or came cut off: nothing is dropped
        html = lambda r: r.fulfill(status=200, body='<html>Sign in to the harbor Wi-Fi</html>', headers={'Access-Control-Allow-Origin': '*', 'Content-Type': 'text/html'})
        bad = {'server_error': lambda r: r.fulfill(status=500, json={'error': 'server error'}, headers={'Access-Control-Allow-Origin': '*'}), 'no_signal': lambda r: r.abort('internetdisconnected'), 'a_wifi_sign_in_page': html,
               'an_empty_answer': lambda r: r.fulfill(json={}, headers={'Access-Control-Allow-Origin': '*'}), 'half_an_answer': lambda r: r.fulfill(status=200, body='{"now":1,"posts":[', headers={'Access-Control-Allow-Origin': '*', 'Content-Type': 'application/json'})}
        for k, f in bad.items():
            async def broken(route, m, path, q, f=f):
                if m == 'GET' and path == 'posts': await f(route); return True
            ca.hook = broken; await back(A); await A.evaluate("sfcT.crew.poll()"); got = await posts(A)
            check(f"G2_{k}_drops_nothing", sorted(got) == ['Kelp edge', 'Private reef'], got)
        ca.hook = None
        async def drop(pg, name, *, close=True):
            await open_group(pg, gid)
            row = pg.locator('.cwlist li').filter(has_text=name)
            button = row.locator('[data-del]')
            await button.evaluate('b => b.click()')
            await row.locator('[data-del][data-armed="1"]').wait_for(state='attached')
            await button.evaluate('b => b.click()')
            await row.wait_for(state='detached')
            if close: await pg.evaluate(CLOSE)

        await drop(B, 'Private reef', close=False)
        await clear_toast(A); ca.calls.clear(); await back(A); got = await until(A, ONMAP, 1, 2500)
        check("G2_the_other_phones_next_check_takes_it_off_the_map", got == 1, got)
        check("G2_and_out_of_the_newest_list_and_the_phone", await A.evaluate(FEED) == ['Kelp edge'] and await posts(A) == ['Kelp edge'], [await A.evaluate(FEED), await posts(A)])
        q = [c for c in ca.calls if c[1] == 'posts']; check("G2_with_one_request_as_before_and_no_toast", len(q) == 1 and await A.evaluate(TOAST) == '', [q, await A.evaluate(TOAST)])
        # at the start, and when Groups is opened; the timed ones ask for everything at most every few minutes, else only for what's new
        await tell(B, 'Second reef', 33.41, -118.13); await tell(B, 'Third reef', 33.4, -118.14); await back(A); three = sorted(await posts(A)); await drop(B, 'Second reef'); ca.calls.clear()
        await A.evaluate("sfcT.chat.sync()"); q = [c[2] for c in ca.calls if c[1] == 'posts']
        check("G2_a_check_right_after_a_whole_one_asks_only_for_whats_new", three == ['Kelp edge', 'Second reef', 'Third reef'] and len(q) == 1 and q[0] > 0 and sorted(await posts(A)) == three, [three, q])
        await A.evaluate("() => { const f = Date.now; window.__now = f; Date.now = () => f() + 5 * 60000; }"); await A.evaluate("sfcT.chat.sync()"); got = await until(A, "Object.values(JSON.parse(localStorage['sfc.crewPosts'])).flat().length", 2, 2500); await A.evaluate("() => { Date.now = __now; }")
        check("G2_a_timed_check_minutes_later_drops_it_too", got == 2 and sorted(await posts(A)) == ['Kelp edge', 'Third reef'], await posts(A))
        await drop(B, 'Third reef'); await start(A); got = await until(A, "Object.values(JSON.parse(localStorage['sfc.crewPosts'])).flat().map(p => p.n)", ['Kelp edge'], 6000); check("G2_the_check_at_the_start_drops_it", got == ['Kelp edge'], got)
        # one kept by a version that didn't keep who sent it: it goes the same way
        await A.evaluate("() => { const c = JSON.parse(localStorage['sfc.crewPosts']), i = Object.keys(c)[0], { m, ...x } = c[i][0]; c[i].push({ ...x, id: 'oldpost1', n: 'Old one' }); localStorage['sfc.crewPosts'] = JSON.stringify(c); }")
        await start(A); got = await until(A, "Object.values(JSON.parse(localStorage['sfc.crewPosts'])).flat().map(p => p.n)", ['Kelp edge'], 6000); check("G2_a_deleted_post_kept_by_an_older_version_goes_too", got == ['Kelp edge'], got)
        await tell(B, 'Fourth reef', 33.4, -118.15); await back(A); n = await posts(A); await drop(B, 'Fourth reef'); await A.evaluate("document.querySelector('#tabGroups').click()"); got = await until(A, "Object.values(JSON.parse(localStorage['sfc.crewPosts'])).flat().map(p => p.n)", ['Kelp edge'], 3000)
        check("G2_opening_groups_drops_it", 'Fourth reef' in n and got == ['Kelp edge'], [n, got])
        # back in the app while a timed check is out: the whole check still comes, after it
        await tell(B, 'Fifth reef', 33.4, -118.16); await back(A); n = await posts(A); await drop(B, 'Fifth reef')
        reached, release, _ = hold_request(ca, 'GET', 'posts')
        check_posts = asyncio.create_task(A.evaluate("sfcT.chat.sync()"))
        await pending(reached); await A.evaluate(BACK); release.set(); await check_posts
        got = await until(A, "Object.values(JSON.parse(localStorage['sfc.crewPosts'])).flat().map(p => p.n)", ['Kelp edge'], 4000); check("G2_coming_back_while_a_timed_check_is_out_still_drops_it", 'Fifth reef' in n and got == ['Kelp edge'], [n, got])
        # a check that was on its way while this phone posted keeps the new post
        reached, release, _ = hold_request(ca, 'GET', 'posts', snapshot=True)
        await A.evaluate(BACK); await pending(reached); await tell(A, 'Mine meanwhile', 33.44, -118.14)
        await A.evaluate(REMEMBER_GROUPS); release.set(); await patient.until(A, GROUPS_PAINTED); got = await posts(A)
        check("G2_a_post_made_while_a_check_was_out_stays", sorted(got) == ['Kelp edge', 'Mine meanwhile'], got)
        # a busy group: more posts than one answer holds, and the second answer is lost
        rp = (await A.evaluate("([u, m]) => fetch(u, { headers: { Authorization: 'Bearer ' + m } }).then(r => r.json())", [f"{API}/v1/crews/{gid}/posts?since=0", await A.evaluate("sfcT.chat.crews[0].m")])); p0 = rp['posts'][0]
        now = int(time.time() * 1000); many = [{**p0, 'id': f'many{i:012d}', 'ts': now - 400000 + (i if i < 200 else i - 1) * 1000} for i in range(260)]; cut = {'at': None}
        async def busy(route, m, path, q):
            if m != 'GET' or path != 'posts': return False
            since = int(q['since'][0]); it = [x for x in many if x['ts'] > since][:200]
            if cut['at'] and since > cut['at']: await route.abort('timedout'); return True
            await route.fulfill(json={**rp, 'posts': it}, headers={'Access-Control-Allow-Origin': '*'}); return True
        PIDS = "Object.values(JSON.parse(localStorage['sfc.crewPosts'])).flat().map(p => p.id)"
        ca.hook = busy; await whole(A); got = await A.evaluate(PIDS); check("G2_a_busy_groups_posts_all_arrive", len(set(got)) == len(got) == 260, len(got))
        gone = many.pop(3), many.pop(-3); cut['at'] = many[0]['ts'] + 1000; await whole(A); got = await A.evaluate(PIDS)
        check("G2_the_second_answer_lost_drops_nothing", len(got) == 260, len(got))
        cut['at'] = None; ca.calls.clear(); await whole(A); got = await A.evaluate(PIDS); n = len([c for c in ca.calls if c[1] == 'posts'])
        check("G2_the_whole_answer_drops_just_the_deleted_ones", sorted(got) == sorted(x['id'] for x in many) and n == 2, [len(got), n])
        # a weak signal that never brings the whole list of a busy group: what's new still comes
        sincewas = many[-1]['ts']; many.append({**p0, 'id': 'new000000001', 'ts': now - 1000})
        async def weak(route, m, path, q):
            if m == 'GET' and path == 'posts' and int(q['since'][0]) < sincewas: await route.abort('timedout'); return True
            return await busy(route, m, path, q)
        ca.hook = weak; await whole(A); got = await A.evaluate(PIDS); check("G2_a_busy_group_on_a_weak_signal_still_gets_whats_new", 'new000000001' in got and len(got) == 259, len(got))
        # more posts than a phone keeps (the newest 400): a whole check reads no further back than those
        many[:] = [{**p0, 'id': f'lots{i:012d}', 'ts': now - 500000 + i * 1000} for i in range(450)]; ca.hook = busy; await whole(A); got = await A.evaluate(PIDS); many.pop(-3); ca.calls.clear(); await whole(A); q = [c[2] for c in ca.calls if c[1] == 'posts']; now_ = await A.evaluate(PIDS)
        check("G2_a_very_busy_groups_check_reads_only_what_the_phone_keeps", len(got) == 400 and 'lots%012d' % 447 in got and 'lots%012d' % 447 not in now_ and len(now_) == 399 and q[0] == now - 500000 + 50000 - 1 and len(q) == 3, [len(got), len(now_), q]); ca.hook = None
        # back from another app within a minute: a busy group's whole list isn't read again, but what's new is, and a small group's is (above)
        many[:] = [{**p0, 'id': f'some{i:012d}', 'ts': now - 400000 + i * 1000} for i in range(120)]; ca.hook = busy; await whole(A); many.append({**p0, 'id': 'new000000002', 'ts': now - 1000}); ca.calls.clear(); await back(A); q = [c[2] for c in ca.calls if c[1] == 'posts']; got = await A.evaluate(PIDS)
        check("G2_a_glance_at_another_app_doesnt_read_a_busy_group_whole_again", q == [now - 400000 + 119000] and 'new000000002' in got, [q, len(got)])
        await A.evaluate("() => { const f = Date.now; window.__now = f; Date.now = () => f() + 70000; }"); ca.calls.clear(); await back(A); q = [c[2] for c in ca.calls if c[1] == 'posts']; await A.evaluate("Date.now = window.__now"); check("G2_a_minute_later_it_does", q == [0], q); ca.hook = None
        await whole(A); await A.evaluate(CLOSE)

        # a chat message deleted for everyone: the others' phones drop it at a whole check too, with the chat closed and nobody writing
        TXT = "JSON.stringify(Object.values(JSON.parse(localStorage['sfc.crewChat'])).flat())"
        await chat(B); await say(B, 'gone soon'); await back(A); had = 'gone soon' in await A.evaluate(TXT); await delete_message(B); await B.evaluate(CLOSE)
        await A.evaluate("() => { const f = Date.now; window.__now = f; Date.now = () => f() + 5 * 60000; }"); await back(A); got = await A.evaluate(TXT); await A.evaluate("Date.now = window.__now"); check("G2_a_deleted_message_leaves_the_other_phones_too", had and 'gone soon' not in got, [had, got[-300:]])

        # ---------- G3: typed text is kept ----------
        BOX = "document.querySelector('#chText').value"
        await make(B, 'Second'); two = await B.evaluate("sfcT.chat.crews.find(c => c.n === 'Second').i")
        await chat(B, gid); await B.fill('#chText', 'half a thought'); await B.evaluate(CLOSE); await chat(B, two); other = await B.evaluate(BOX); await B.fill('#chText', 'for the second'); await B.evaluate(CLOSE)
        await chat(B, gid); one_, _ = await B.evaluate(BOX), await B.evaluate(CLOSE); await chat(B, two); two_ = await B.evaluate(BOX)
        check("G3_text_stays_when_the_chat_closes_each_group_its_own", [other, one_, two_] == ['', 'half a thought', 'for the second'], [other, one_, two_])
        await say(B, 'for the second'); check("G3_a_sent_message_leaves_the_box", await B.evaluate(BOX) == '' and await B.evaluate(SHOWN) == ['for the second'], [await B.evaluate(BOX), await B.evaluate(SHOWN)])
        await B.evaluate(CLOSE); await chat(B, two); check("G3_and_doesnt_come_back", await B.evaluate(BOX) == '', await B.evaluate(BOX))
        await chat(B, gid); reached, release, _ = hold_request(cb, 'POST', 'chat', fail=True)
        await say(B, 'net in the prop', wait=False); await pending(reached); await B.evaluate(CLOSE); release.set()
        t = await until(B, TOAST, ms=4000, match="text => text.includes('Couldn’t send')"); await chat(B, gid); got = await B.evaluate(BOX)
        check("G3_a_send_that_fails_after_the_chat_was_closed_gives_the_text_back", got == 'net in the prop' and 'still there' in t, [got, t])
        reached, release, _ = hold_request(cb, 'POST', 'chat', fail=True)
        await B.evaluate("document.querySelector('#chGo').click()"); await pending(reached); await B.evaluate(CLOSE); await chat(B, gid); b2 = await B.evaluate("[document.querySelector('#chGo').disabled, document.querySelector('#chGo').textContent]")
        release.set(); await send_finished(B); got = [await B.evaluate(BOX), await B.evaluate("document.querySelector('#chGo').disabled")]
        check("G3_a_chat_opened_again_while_sending_says_so_and_gets_the_text_back", b2 == [True, 'Sending…'] and got == ['net in the prop', False], [b2, got])
        reached, release, _ = hold_request(cb, 'POST', 'chat')
        await say(B, 'first', wait=False); await pending(reached); await B.fill('#chText', 'second, typed meanwhile'); release.set(); await send_finished(B); got = [await B.evaluate(BOX), (await B.evaluate(SHOWN))[-1]]
        check("G3_words_typed_while_one_goes_out_stay", got == ['second, typed meanwhile', 'first'], got)
        reached, release, _ = hold_request(cb, 'POST', 'chat', fail=True)
        await say(B, 'third', wait=False); await pending(reached); await B.fill('#chText', 'and a fourth'); release.set(); await send_finished(B); got = await B.evaluate(BOX)
        check("G3_a_failed_one_comes_back_before_whats_typed_since", got == 'third and a fourth', got)
        reached, release, _ = hold_request(cb, 'POST', 'chat', fail=True)
        await B.evaluate("document.querySelector('#chGo').click()"); await pending(reached); await chat(B, two); await B.fill('#chText', 'other chat'); await clear_toast(B); release.set()
        await patient.until(B, f"({TOAST}).includes('Couldn’t send to')"); here, t = await B.evaluate(BOX), await B.evaluate(TOAST); await chat(B, gid); got = await B.evaluate(BOX)
        check("G3_a_failed_one_never_lands_in_another_groups_box", [here, got] == ['other chat', 'third and a fourth'] and 'Boys' in t, [here, got, t])
        # a send that gets no answer lets go after 20 seconds, and sent again the group has it once
        await B.evaluate("() => { const t = window.setTimeout; window.__st = t; window.setTimeout = (f, ms, ...a) => t(f, ms === 20000 ? 1500 : ms, ...a); }")
        reached, release, finished = hold_request(cb, 'POST', 'chat', fail=True)
        await B.fill('#chText', ''); await say(B, 'engine is out', wait=False); await pending(reached); await B.evaluate(CLOSE); await chat(B, gid)
        got = await until(B, "[document.querySelector('#chGo').disabled, document.querySelector('#chText').value]", [False, 'engine is out'], 4000)
        release.set(); await pending(finished); await B.evaluate("window.setTimeout = window.__st"); await B.evaluate("document.querySelector('#chGo').click()")
        n = await until(B, SHOWN, ms=3000, match="messages => messages.filter(x => x === 'engine is out').length === 1")
        check("G3_a_send_with_no_answer_lets_go_and_goes_once", got == [False, 'engine is out'] and n.count('engine is out') == 1, [got, n[-3:]])
        # sent again more than 5 minutes later the app looks first whether it did go through: with no answer to that either, it lets go too
        async def fail_send(route, m, path, q):
            if m == 'POST' and path == 'chat': await route.abort('timedout'); return True
        cb.hook = fail_send; await B.fill('#chText', ''); await say(B, 'call me later')
        reached, release, finished = hold_request(cb, 'GET', 'chat', fail=True)
        await B.evaluate("() => { const f = Date.now; window.__now = f; Date.now = () => f() + 6 * 60000; const t = window.setTimeout; window.__st = t; window.setTimeout = (f, ms, ...a) => t(f, ms === 20000 ? 1500 : ms, ...a); document.querySelector('#chGo').click(); }")
        await pending(reached); b2 = await B.evaluate("document.querySelector('#chGo').disabled")
        got = await until(B, "[document.querySelector('#chGo').disabled, document.querySelector('#chText').value]", [False, 'call me later'], 4000); check("G3_the_look_before_a_late_second_try_lets_go_too", b2 is True and got == [False, 'call me later'], [b2, got])
        release.set(); await pending(finished); await B.evaluate("window.setTimeout = window.__st; Date.now = window.__now"); await B.fill('#chText', '')
        # two open copies on one phone: sent in one, it leaves the other's box
        B2 = await cb.new_page(); await B2.route(lambda u: not u.startswith(BASE) and not u.startswith(API), lambda r: r.abort()); await start(B2); await B.fill('#chText', 'from two copies'); await chat(B2, gid); b2 = await B2.evaluate(BOX); await say(B, 'from two copies'); got = await until(B2, BOX, '', 2500)
        check("G3_sent_in_one_copy_it_leaves_the_others_box", [b2, got] == ['from two copies', ''], [b2, got])
        reached, release, _ = hold_request(cb, 'POST', 'chat')
        await B.fill('#chText', 'hello'); await until(B2, BOX, 'hello', 2500); await B.evaluate("document.querySelector('#chGo').click()")
        await pending(reached); await B2.fill('#chText', 'hello and bring ice'); release.set()
        n = await until(B, SHOWN, match="messages => messages.at(-1) === 'hello'"); await until(B2, BOX, 'and bring ice', 2500); got = [n[-1:], await B2.evaluate(BOX), await B.evaluate(BOX)]
        check("G3_words_typed_on_in_the_other_copy_while_it_goes_stay", got == [['hello'], 'and bring ice', 'and bring ice'], got); cb.hook = None; await B2.close(); await B.fill('#chText', '')
        cb.hook = None; long_ = 'x' * 490; await B.evaluate("v => { const f = document.querySelector('#chText'); f.value = v; f.dispatchEvent(new Event('input')); }", long_ + ' ' + 'y' * 30); await B.evaluate("document.querySelector('#chGo').click()"); await send_finished(B); got = await B.evaluate(BOX)
        check("G3_whats_past_the_longest_message_stays_in_the_box", got == 'y' * 21, got)
        await B.evaluate("document.querySelector('#chText').value = ''; document.querySelector('#chText').dispatchEvent(new Event('input'))"); await B.evaluate(CLOSE)

        # typed on in the same box while it goes out: only what went leaves; an app closed and opened again still has the text, which is in no backup and goes with the group
        await chat(B, gid); reached, release, _ = hold_request(cb, 'POST', 'chat')
        await say(B, 'at the dock', wait=False); await pending(reached); await B.fill('#chText', 'at the dock by six'); release.set(); await send_finished(B); got = [await B.evaluate(BOX), (await B.evaluate(SHOWN))[-1]]
        check("G3_only_what_was_sent_leaves_the_box", got == ['by six', 'at the dock'], got)
        async with B.expect_request_finished(
            lambda r: r.method == 'GET' and f'/crews/{gid}/posts?' in r.url,
            timeout=60000,  # The startup request shares the page load's budget.
        ):
            await start(B)
        await chat(B, gid)
        got = await B.evaluate(BOX); out = await B.evaluate("JSON.stringify(sfcT.chat.out())"); check("G3_text_is_still_there_after_the_app_was_closed", got == 'by six', got); check("G3_and_in_no_backup", 'by six' not in out and 'Boys' in out, out)
        # the answer was lost, the chat closed: a check finds the message, says so, and it isn't in the box any more
        async def lost(route, m, path, q):
            if m == 'POST' and path == 'chat': await route.fetch(url=DEV.base + route.request.url[len(API):]); await route.abort('timedout'); return True
        cb.hook = lost; await say(B, 'lost on the way'); cb.hook = None; had = await B.evaluate(BOX); await B.fill('#chText', 'lost on the way and more'); await B.evaluate(CLOSE); await clear_toast(B); await back(B); t = await until(B, TOAST, ms=2500, match="text => text.includes('did go through')"); await chat(B, gid); got = [had, await B.evaluate(BOX)]
        check("G3_one_that_did_go_through_leaves_the_box_with_the_chat_closed", got == ['lost on the way', 'and more'] and 'did go through' in t, [got, t])
        async def leave_group(pg, gid):
            await open_group(pg, gid)
            await pg.evaluate("document.querySelector('#cwLeave').click()")
            await pg.wait_for_selector('#cwLeave[data-armed="1"]', state='attached')
            async with pg.expect_response(lambda r: r.request.method == 'DELETE' and r.url.endswith(f'/crews/{gid}/members/me')):
                await pg.evaluate("document.querySelector('#cwLeave').click()")
            await pg.wait_for_selector('#crewCard', state='hidden')

        await B.fill('#chText', ''); await B.evaluate(CLOSE); await open_group(B, two)
        await B.evaluate("document.querySelector('#cwChat').click()"); await B.fill('#chText', 'secret words'); on = await B.evaluate("JSON.stringify(localStorage).includes('secret words')")
        await B.evaluate(CLOSE); await leave_group(B, two)
        off = await B.evaluate("JSON.stringify(localStorage).includes('secret words')"); check("G3_the_text_leaves_the_phone_with_the_group", on is True and off is False, [on, off])

        # ---------- a half-filled hot bite stays (GR8) ----------
        await tell(A, 'Shown spot'); await back(B); await open_group(B, gid)
        shown_spot = B.locator('#crewCard .cwlist li[data-p]').filter(has_text='Shown spot')
        await shown_spot.locator('[data-show]').evaluate('button => button.click()')
        await B.wait_for_selector('#readout:not([hidden])', timeout=60000)
        await B.evaluate("sfcT.tellAt(33.47, -118.06)"); await B.fill('#cwNote', 'squid, 90 feet'); await back(B)
        got = await B.evaluate("(document.querySelector('#cwNote') || {}).value"); check("GR8_a_half_filled_hot_bite_stays_through_a_check", got == 'squid, 90 feet', got)
        await open_group(B, gid); await B.evaluate("document.querySelector('#crewNew').click()"); await B.fill('#cwName', 'Third'); await back(B)
        got = await B.evaluate("(document.querySelector('#cwName') || {}).value"); check("GR8_so_does_a_new_groups_name", got == 'Third', got); await B.evaluate(CLOSE)

        # ---------- back in after being removed (GR11) ----------
        await chat(B, gid); await B.evaluate("document.querySelector('#chList [data-keep]').click()"); await patient.until(B, "!!document.querySelector('#chList .chkd')"); await B.evaluate(CLOSE); had = await B.evaluate(f"sfcT.chat.list('{gid}').length")
        async def remove_member(pg, name):
            await open_group(pg, gid)
            link = await pg.input_value('#cwLink')
            row = pg.locator('#cwMemList li[data-m]').filter(has_text=name)
            await row.locator('[data-rm]').evaluate('b => b.click()')
            await row.locator('[data-rm][data-armed="1"]').wait_for(state='attached')
            await row.locator('[data-rm]').evaluate('b => b.click()')
            await patient.until(pg, f"!!document.querySelector('#cwLink')?.value && document.querySelector('#cwLink').value !== {json.dumps(link)}")
            new_link = await pg.input_value('#cwLink'); await pg.evaluate(CLOSE); return new_link

        link2 = await remove_member(A, 'Bob')
        await chat(A); await say(A, 'A9 while Bob was out'); await A.evaluate(CLOSE)
        await back(B); t = await B.evaluate(TOAST); GONE = f"!!sfcT.crew.list().find(c => c.i === '{gid}').gone"; check("GR11_removed_the_app_says_to_ask_for_the_new_link", 'new invite link' in t and link2 != link and await B.evaluate(GONE), t)
        async def paste(v):
            await clear_toast(B); await B.evaluate("v => { document.querySelector('#crewPaste').value = v; document.querySelector('#crewPasteGo').click(); }", v)
            await patient.until(B, f"(!document.querySelector('#crewCard').hidden && !!document.querySelector('#cwJoin')) || ({TOAST}).includes('already in')")
            j = await B.evaluate("!document.querySelector('#crewCard').hidden && !!document.querySelector('#cwJoin')")
            if j:
                await B.evaluate("document.querySelector('#cwJoin').click()")
                await patient.until(B, f"({TOAST}).includes('You’re in') || ({TOAST}).includes('doesn’t work')")
            return j, await B.evaluate(TOAST)
        j, t = await paste(link); got = [await B.evaluate(f"sfcT.chat.list('{gid}').length"), await B.evaluate(f"sfcT.chat.kept('{gid}').length"), await B.evaluate(GONE)]
        check("GR11_the_old_link_says_it_doesnt_work_and_takes_nothing_away", j and 'doesn’t work' in t and got == [had, 1, True], [j, t, got]); await B.evaluate(CLOSE)
        j, t = await paste(link2); got = await B.evaluate(GONE); check("GR11_the_new_link_lets_you_back_in", j and 'Boys' in t and got is False, [j, t, got]); await B.evaluate(CLOSE)
        await back(B); await chat(B, gid); got = await B.evaluate(f"sfcT.chat.list('{gid}').map(m => m.x)"); check("GR11_with_what_was_said_meanwhile", got[-1:] == ['A9 while Bob was out'], got[-3:]); await say(B, 'B9 back'); await B.evaluate(CLOSE)
        await chat(A); got = await until(A, MSGS, ms=3000, match="messages => messages.includes('B9 back')"); check("GR11_and_can_write_again", 'B9 back' in got, got[-2:]); await A.evaluate(CLOSE)
        j, t = await paste(link2); check("GR11_someone_still_in_is_told_so", not j and 'already in' in t, [j, t])
        # taken out again, and the new link tapped before this phone has heard of it: Join is offered at once; what this phone shared before is still its own
        await B.evaluate(CLOSE); await tell(B, 'My reef', 33.4, -118.1); link2 = await remove_member(A, 'Bob')
        j, t = await paste(link2); got = await B.evaluate(GONE); check("GR11_the_new_link_works_before_the_phone_has_heard", j and 'Boys' in t and got is False, [j, t, got])
        t = await until(B, "(document.querySelector('#crewCard .cwlist') || {}).innerText || ''", ms=2000, match="text => text.includes('My reef')"); check("GR11_what_i_shared_before_is_still_mine", 'My reef' in t and 'left the group' not in t, t); await B.evaluate(CLOSE)
        # leaving takes the place in the list with it: a phone that leaves and joins again gets everything
        await B.evaluate(CLOSE); await leave_group(B, gid)
        await join(B, link2); await chat(B, gid); got = await B.evaluate(f"sfcT.chat.list('{gid}').map(m => m.x)"); check("G1_after_leaving_and_joining_again_all_of_it_comes", got[:2] == ['B1 warden at the ramp', 'A1 anyone out?'] and got[-1:] == ['B9 back'], got)
        check("no_errors", not A.errs + B.errs + C.errs, A.errs + B.errs + C.errs)
        await b.close()
try: asyncio.run(asyncio.wait_for(main(), 860))
except Exception as e: fails.append('stopped'); print(f"FAIL stopped: {type(e).__name__}: {str(e)[:500]}", flush=True)   # noqa: BLE001
finally: DEV.close()
print(f"{passes} passed, {len(fails)} failed" if fails else f"{passes} passed", flush=True)
sys.exit(1 if fails else 0)
