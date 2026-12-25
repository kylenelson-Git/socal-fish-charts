"""The Groups page (spec: "Groups and Settings pages: the requirement", Groups criteria 1 to 4 and 8 to 12; Kyle Dec 14, 9:52 AM; layout A,
one page of cards, picked 11:46 AM). The bottom bar's Groups, Home's Groups tile, the map's chat bubble, #groups, [data-grp] buttons and a
notification tap open Groups as a full page in the Settings page's look: a big title with the accent mark, + New group at the header's
right, the bottom bar with Groups marked, and cards in this order: Your groups, Friends, Newest, Live now, Join a group. Every part of
today's sheet is on the page with the same buttons and words. A chat (or any group card) opens as a view inside the page; the back swipe
returns to the list. No groups and no friends: one card says what a group is, with New group, Add a friend and Join a group. Its own
switch (CFG.pages.groups): off is today's sheet; a mistake in the page puts the sheet back and leaves the rest working (the own-piece rule).
Invented names only; pinned data and clock (the gate).
    python3 tools/run_gate.py --only test_groups_page.py      (or: python3 -m http.server 8796 -d web &  python3 tools/test_groups_page.py)"""
import asyncio, base64, datetime, json, os, re, sys
from playwright.async_api import async_playwright
import patient   # waits count the page's own time
BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8796/"
OUT = os.environ.get('GROUPS_SHOTS', '/tmp/groups-shots'); os.makedirs(OUT, exist_ok=True)
FIX = datetime.datetime(2026, 12, 11, 20, 15, tzinfo=datetime.timezone.utc)   # the pinned data's moment, where the gate starts the clock
MS = int(FIX.timestamp() * 1000)
H = 3600000
def b64u(n): return base64.urlsafe_b64encode(os.urandom(n)).decode().rstrip("=")
G1, G2, F1 = "A" * 22, "B" * 22, "C" * 22
def seed(**kv): return "".join(f"localStorage.setItem('sfc.{k}', {json.dumps(json.dumps(v))});" for k, v in kv.items())
CREWS = [{"i": G1, "k": b64u(32), "j": b64u(16), "n": "Test boat", "at": MS - 5 * 86400000, "own": True},
         {"i": G2, "k": b64u(32), "j": b64u(16), "n": "The club", "at": MS - 9 * 86400000},
         {"i": F1, "k": b64u(32), "j": b64u(16), "n": "A friend", "at": MS - 3 * 86400000, "own": True, "pr": 1, "fm": "D" * 22, "kp": 1}]
POSTS = {G1: [{"id": "p1", "ts": MS - 2 * H, "t": "bite", "sp": "Yellowtail", "la": 32.85, "lo": -117.35, "by": "A friend"}],
         G2: [{"id": "p2", "ts": MS - 26 * H, "t": "spot", "n": "Spot shared", "la": 32.7, "lo": -117.3, "by": "A friend"}]}
CHAT = {G1: [{"id": "m1", "ts": MS - 3 * H, "by": "A friend", "x": "Leaving the dock at 5"}], G2: [{"id": f"c{i}", "ts": MS - (60 - i) * 60000, "by": "A friend", "x": ("Last one in" if i == 39 else f"Chat line {i}")} for i in range(40)]}
FULL = seed(crews=CREWS, crewMe="Me", crewPosts=POSTS, crewChat=CHAT, crewSeen={G1: MS - 86400000, G2: MS, F1: MS}, chatSeen={G1: MS, G2: MS, F1: MS})
EMPTY = seed(crews=[], crewMe="Me")
ON = r"(?:true|!0)"   # the switches as served, plain or minified
GRP_OFF = (r"(pages:\s*\{[^}]*?groups:\s*)" + ON, r"\1false")
FRIENDS_OFF = (r"(friends:\s*)" + ON, r"\1false")
BANNED = [r"no[- ]?go\b", r"go for it", r"\bsafe\b", r"\bAI\b"]
def banned(text): t = re.sub(r"(?i)\bGo to\b", "", text); return [w for w in BANNED if re.search(w, t, re.I)]
LOOKS = {"day": {"screen": "day"}, "sun": {"screen": "sun"}, "night": {"screen": "night", "nightRed": False}, "nv": {"screen": "night", "nightRed": True}}
ORDER = ["Your groups", "Friends", "Newest", "Live now", "Join a group"]
OLD_PARTS = ["friendSec", "friendAdd", "friendList", "crewNew", "crewList", "liveRow", "liveOpen", "grpLiveBox", "grpLive", "grpFeedBox", "grpFeed", "grpTell", "crewPaste", "crewPasteGo"]
fails, passes = [], 0
LOG = open(os.path.join(OUT, 'test_groups_page.log'), 'w')
def say(line): print(line, flush=True); LOG.write(line + "\n"); LOG.flush()
def check(name, ok, info=None):
    global passes
    if ok: passes += 1; say(f"PASS {name}")
    else: fails.append(name); say(f"FAIL {name}: {json.dumps(info, default=str)[:900] if info is not None else ''}")

ST = """(() => { const p = document.querySelector('#hgrp'), bar = document.querySelector('#hbar'), vis = e => !!e && !e.hidden && getComputedStyle(e).display !== 'none' && e.getClientRects().length > 0;
  const cc = document.querySelector('#crewCard');
  return { sec: document.body.dataset.sec, hash: location.hash, home: vis(document.querySelector('#home')), page: vis(p), plan: vis(document.querySelector('#hpage')), log: vis(document.querySelector('#hlog')), set: vis(document.querySelector('#hset')),
    title: p ? ((p.querySelector('h1') || {}).textContent || '').trim() : '', bar: vis(bar), mark: bar ? [...bar.querySelectorAll('[aria-current=page], button.on')].map(b => b.dataset.bar) : [],
    sheet: document.querySelector('#sheet').dataset.state, oldPanel: vis(document.querySelector('#p-groups')) && document.querySelector('#sheet').dataset.state !== 'closed',
    card: vis(cc), cardIn: !!(p && cc && p.contains(cc)), kind: cc ? cc.dataset.kind || '' : '', list: vis(document.querySelector('#hgrpCards')), back: vis(document.querySelector('#hgrpBack')),
    focus: document.activeElement ? document.activeElement.id : '', sub: (history.state || {}).sub || null }; })()"""
CARDS = """[...document.querySelectorAll('#hgrp .hgrpcard')].filter(c => c.getClientRects().length && getComputedStyle(c).display !== 'none').map(c => ((c.querySelector('h2') || {}).textContent || '').trim())"""
BADGE = """(() => { const b = document.querySelector('#hbar [data-bar="groups"] .hbadge'); return b && !b.hidden ? b.textContent : ''; })()"""
CONTRAST = """(sel => { const lum = c => { const [r, g, b] = c.match(/[\\d.]+/g).slice(0, 3).map(v => { v = v / 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
  const alpha = c => { const m = c.match(/[\\d.]+/g); return m.length > 3 ? +m[3] : 1; };
  const bg = el => { for (let e = el; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor; if (alpha(c) > .5) return c; } return 'rgb(255, 255, 255)'; };
  const out = []; for (const el of document.querySelectorAll(sel)) { if (!el.offsetParent && getComputedStyle(el).position !== 'fixed') continue;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || ((el.tagName === 'INPUT' && el.type !== 'checkbox') || el.tagName === 'SELECT');
    if (!own) continue;
    const a = lum(getComputedStyle(el).color), b = lum(bg(el)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05);
    if (r < 4.5) out.push([el.id || el.className || el.tagName, (el.value || el.textContent).trim().slice(0, 30), r.toFixed(2)]); } return out; })"""
TARGETS = """(sel => [...document.querySelectorAll(sel)].filter(e => e.offsetParent !== null)
  .map(e => { const r = e.getBoundingClientRect(); return [e.id || e.className || e.tagName, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w > 0 && (w < 44 || h < 44)))"""
NAMED = """[...document.querySelectorAll('#hgrp :is(button, a, select, input)')].filter(e => e.offsetParent !== null).filter(e => {
  const n = (e.getAttribute('aria-label') || '').trim() || (e.innerText || '').trim() || (e.getAttribute('placeholder') || '').trim() || (e.labels && [...e.labels].map(l => l.innerText).join('').trim()) || ''; return !n; }).map(e => e.id || e.outerHTML.slice(0, 60))"""
FIT = """(() => { const p = document.querySelector('#hgrp'); if (!p) return ['no page']; const out = [];
  if (p.scrollWidth > p.clientWidth + 1) out.push(['page scrolls sideways', p.scrollWidth, p.clientWidth]);
  if (document.documentElement.scrollWidth > innerWidth + 1) out.push(['document scrolls sideways', document.documentElement.scrollWidth, innerWidth]);
  for (const c of p.querySelectorAll('.hgrpcard')) { if (!c.offsetParent) continue; const cr = c.getBoundingClientRect();
    for (const e of [...c.querySelectorAll('button, a, input, p, h2, b, small')].filter(e => e.offsetParent && e.getClientRects().length)) { const r = e.getBoundingClientRect();
      if (r.width && (r.right > cr.right + 1 || r.left < cr.left - 1)) out.push(['past its card', e.id || e.className || e.tagName, Math.round(r.left), Math.round(r.right), Math.round(cr.right)]); }
    const ctl = [...c.querySelectorAll('button, a, input')].filter(e => e.offsetParent);
    for (let i = 0; i < ctl.length; i++) for (let j = i + 1; j < ctl.length; j++) { if (ctl[i].contains(ctl[j]) || ctl[j].contains(ctl[i])) continue;
      const a = ctl[i].getBoundingClientRect(), b = ctl[j].getBoundingClientRect();
      if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push(['overlap', ctl[i].id || ctl[i].className, ctl[j].id || ctl[j].className]); } }
  const h = p.querySelector('.hgrphead'), t = h && h.querySelector('h1'), nb = h && h.querySelector('#crewNew');
  if (t && nb) { const a = t.getBoundingClientRect(), b = nb.getBoundingClientRect(); if (a.right > b.left + 1 && a.bottom > b.top + 1 && b.bottom > a.top + 1) out.push(['title under New group']); }
  return out; })()"""
LOOK = """(() => { const p = document.querySelector('#hgrp'); if (!p) return { bad: ['no page'] }; const tok = n => { const d = document.createElement('i'); d.style.color = `var(${n})`; p.appendChild(d); const c = getComputedStyle(d).color; d.remove(); return c; };
  const T = ['--pg-page', '--pg-panel', '--pg-chip', '--pg-accent', '--pg-bar'].map(tok), INK = ['--pg-ink', '--pg-ink-2', '--pg-ink-3', '--pg-on-accent', '--pg-link', '--pg-accent-ink'].map(tok), EDGE = ['--pg-line', '--pg-ink', '--pg-ink-2', '--pg-accent', '--pg-focus'].map(tok);
  const clear = c => /rgba\\(.*,\\s*0\\)$/.test(c) || c === 'transparent'; const bad = [];
  for (const e of p.querySelectorAll('.btn, input, .cwrow, .hgrpbtn')) { if (!e.offsetParent) continue; const s = getComputedStyle(e);
    if (!clear(s.backgroundColor) && !T.includes(s.backgroundColor)) bad.push([e.id || e.className, 'background', s.backgroundColor]);
    if (!INK.includes(s.color)) bad.push([e.id || e.className, 'text', s.color]);
    if (parseFloat(s.borderTopWidth) > 0 && !clear(s.borderTopColor) && !EDGE.includes(s.borderTopColor)) bad.push([e.id || e.className, 'edge', s.borderTopColor]); }
  return { bad, page: getComputedStyle(p).backgroundColor, want: tok('--pg-page') }; })()"""
NV = """(() => { const out = []; const rgb = c => (c.match(/[\\d.]+/g) || []).map(Number);
  for (const e of document.querySelectorAll('#hgrp, #hgrp *')) { if (!e.getClientRects().length) continue; const s = getComputedStyle(e);
    for (const k of ['color', 'backgroundColor', 'borderTopColor']) { const [r, g, b, a] = rgb(s[k]); if (a === 0 || (k === 'borderTopColor' && !(parseFloat(s.borderTopWidth) > 0))) continue;
      if (k === 'color' && !([...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) || e.tagName === 'INPUT')) continue;
      if (b > 0 || g > .42 * r + 1) out.push([e.id || e.className || e.tagName, k, s[k]]); } }
  return out; })()"""
EMOJI = r"""(() => [...document.querySelectorAll('#hgrp *')].filter(e => e.offsetParent).flatMap(e => [...e.childNodes].filter(n => n.nodeType === 3 && /[\p{Extended_Pictographic}＋]/u.test(n.textContent)).map(n => n.textContent.trim().slice(0, 30))))()"""
PRIV = "(() => { const ps = [...document.querySelectorAll('p.fine')].filter(p => /scrambled on (the|your) phone/.test(p.textContent)); return ps.map(p => p.textContent.replace(/\\s+/g, ' ').trim()); })()"
PARTS = "(ids => ids.filter(i => { const e = document.getElementById(i), p = document.querySelector('#hgrp'); return !e || !p || !p.contains(e); }))"

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def page(state=None, vp=(390, 844), patch=(), extra=FULL, hash="", wait=900, big=False, routes=()):
            ctx = await b.new_context(viewport={'width': vp[0], 'height': vp[1]}, device_scale_factor=2, is_mobile=True, has_touch=True, timezone_id='America/Los_Angeles')
            init = "try { localStorage.setItem('sfc.test', '1');" + seed(state=state or {"port": 2}, portSet=1, ver="0.36.4", tipsSeen=1) + extra + " } catch (e) {}"
            await ctx.add_init_script(init)
            if big: await ctx.add_init_script("document.addEventListener('DOMContentLoaded', () => { document.documentElement.style.fontSize = '125%'; const s = document.createElement('style'); s.textContent = 'body{font-size:125%}'; document.head.appendChild(s); });")
            pg = await ctx.new_page(); errs = []; patient.limit(pg, 15000)
            pg.on('pageerror', lambda e: errs.append(str(e)[:200]))
            await pg.clock.set_system_time(FIX)
            await pg.route("**/sw.js", lambda r: r.abort())
            await pg.route('**/*', lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
            for pat, fn in routes: await pg.route(pat, fn)   # stand-in relay answers (later routes come first)
            if patch:
                async def served(route):
                    resp = await route.fetch(); body = await resp.text()
                    for pat, to in patch:
                        body, n = re.subn(pat, to, body, count=1)
                        if n != 1: errs.append(f"switch not found in app.js as served: {pat}")
                    await route.fulfill(response=resp, body=body)
                await pg.route("**/app.js", served)
            await pg.goto(BASE + "index.html" + hash, wait_until="domcontentloaded")
            await pg.wait_for_selector("body[data-ready='1']", timeout=60000)
            await pg.wait_for_timeout(wait)
            return ctx, pg, errs
        async def ev(pg, js, arg=None):   # a page that navigated away before its page existed is a failed check, never a crash
            try: return await (pg.evaluate(js, arg) if arg is not None else pg.evaluate(js))
            except Exception as e: say(f"NOTE evaluate failed: {str(e)[:120]}"); return None
        async def st(pg): return (await ev(pg, ST)) or {k: None for k in ('sec', 'hash', 'home', 'page', 'plan', 'log', 'set', 'title', 'bar', 'mark', 'sheet', 'oldPanel', 'card', 'cardIn', 'kind', 'list', 'back', 'focus', 'sub')}
        async def tap(pg, sel, ms=500):   # a missing control is a failed check later, never a crash here
            try: await patient.click(pg, sel, 4000)
            except Exception as e: say(f"NOTE could not tap {sel}: {str(e)[:120]}")
            await pg.wait_for_timeout(ms)
        async def back(pg, ms=700): await ev(pg, "history.back()"); await pg.wait_for_timeout(ms)
        ok_page = lambda s: s["page"] and s["sec"] == "groups" and s["hash"] == "#groups" and s["title"] == "Groups" and not s["oldPanel"] and not s["home"] and not s["plan"] and not s["log"] and not s["set"]

        # ---- the switch off first: today's sheet over the map, exactly as now
        ctx, pg, errs = await page(patch=[GRP_OFF])
        await tap(pg, '#tiles [data-go="groups"]', 800); s = await st(pg)
        off_text = await ev(pg, PRIV)
        check("switch_off_groups_opens_todays_sheet", s["oldPanel"] and s["sec"] == "groups" and not await ev(pg, "!!document.querySelector('#hgrp')"), s)
        check("switch_off_the_sheet_still_says_code_groups", await ev(pg, "document.querySelector('#p-groups').textContent.includes('Code groups')"))
        check("switch_off_no_page_errors", not errs, errs)
        await ctx.close()

        # ---- 1. every way in opens the full page, with the bar and Groups marked
        ctx, pg, errs = await page()
        check("unread_shows_on_the_bar_before_groups_opens", (await ev(pg, BADGE)) not in ("", "0"), await ev(pg, BADGE))
        await tap(pg, '#tiles [data-go="groups"]', 900); s = await st(pg)
        check("homes_groups_tile_opens_the_groups_page", ok_page(s), s)
        check("the_bottom_bar_shows_with_groups_marked", s["bar"] and s["mark"] == ["groups"], s)
        check("a_screen_reader_starts_at_the_pages_title", s["focus"] == "hgrpTitle", s["focus"])
        await pg.screenshot(path=f"{OUT}/groups-day.png")
        check("what_is_new_counts_as_seen_while_the_page_shows", await ev(pg, BADGE) == "", await ev(pg, BADGE))
        # 2. every part of today's sheet is on the page, in layout A's order
        check("every_part_of_todays_sheet_is_on_the_page", await ev(pg, PARTS, OLD_PARTS) == [], await ev(pg, PARTS, OLD_PARTS))
        cards = await ev(pg, CARDS)
        check("cards_in_layout_As_order", [c for c in cards] == [c for c in ORDER if c in cards] and all(c in cards for c in ("Your groups", "Friends", "Newest", "Join a group")), cards)
        check("new_group_sits_at_the_headers_right", await ev(pg, "!!document.querySelector('#hgrp .hgrphead #crewNew')"))
        txt = await ev(pg, "(document.querySelector('#hgrp') || {}).innerText || ''")
        check("no_code_groups_heading_on_the_page", "Code groups" not in txt, re.findall(r".{0,30}Code groups.{0,30}", txt))
        # Kyle, Dec 14 (privacy audit, his yes): the paragraph says what the server sees and that the link holds the key; never "not even our server"
        pw = " ".join(await ev(pg, PRIV) or [])
        check("the_privacy_words_say_what_the_server_sees", all(w in pw for w in ("AES-256-GCM", "never sent to our server", "whether a post is a hot bite", "including a member who was later removed")) and "not even our server" not in pw, pw[:300])
        # Kyle, Dec 15 (decisions log): and the rest it sees, in plain words, and that a group quiet for 6 months is deleted
        check("the_privacy_words_say_the_rest_the_server_sees", all(w in pw for w in ("notification address", "link one phone across its groups", "which member sent each post and chat message", "who leads", "the day each member last checked in", "who is sharing their live location and when", "whether a group is just two friends", "no activity for 6 months is deleted", "cleaned up the first time anyone opens it")), pw)
        check("the_privacy_words_are_todays_word_for_word", await ev(pg, PRIV) == off_text and len(off_text) == 1, {"on": await ev(pg, PRIV), "off": off_text})
        txt = txt or ""
        check("both_groups_and_the_friend_are_listed", all(n in txt for n in ("Test boat", "The club", "A friend")), txt[:400])
        check("the_newest_hot_bite_is_listed", "Yellowtail" in txt, txt[:600])
        check("plus_signs_are_the_plus_icon", await ev(pg, EMOJI) == [] and await ev(pg, "['#crewNew', '#friendAdd'].every(s => !!document.querySelector(s + ' svg, ' + s + ' .ic-plus'))"), await ev(pg, EMOJI))
        check("no_banned_words", banned(txt) == [], banned(txt))
        check("every_control_has_a_name", await ev(pg, NAMED) == [], await ev(pg, NAMED))
        # 3. a chat opens as its own view inside the page; the back swipe returns to the list
        await tap(pg, f'#crewList [data-chat="{G1}"]', 800); s = await st(pg)
        check("a_groups_chat_opens_inside_the_page", s["card"] and s["cardIn"] and s["kind"] == "chat" and not s["list"] and s["page"] and s["sec"] == "groups", s)
        check("the_chat_view_has_a_back_to_groups_button", s["back"] and await ev(pg, "/Groups/.test(document.querySelector('#hgrpBack').textContent)"), s)
        check("the_chat_shows_its_messages", await ev(pg, "document.querySelector('#crewCard').innerText.includes('Leaving the dock at 5')"))
        check("the_bar_stays_up_under_the_chat", s["bar"] and s["mark"] == ["groups"], s)
        await pg.screenshot(path=f"{OUT}/groups-chat.png")
        # review, Dec 14: inside the page #hgrp scrolls, not #crewCard; a long chat opens at its newest line with the send box above the bar
        await back(pg); await tap(pg, f'#crewList [data-chat="{G2}"]', 1000)
        lc = await ev(pg, """(() => { const g = document.querySelector('#hgrp'), b = document.querySelector('#hbar'), sd = document.querySelector('#crewCard .chsend');
          const last = [...document.querySelectorAll('#crewCard #chList *')].filter(e => e.textContent.trim() === 'Last one in').pop();
          const top = b && getComputedStyle(b).display !== 'none' ? b.getBoundingClientRect().top : innerHeight, lr = last && last.getBoundingClientRect(), sr = sd && sd.getBoundingClientRect();
          return { long: g.scrollHeight > g.clientHeight + 200, end: g.scrollHeight - g.scrollTop - g.clientHeight < 80, last: !!lr && lr.bottom <= top + 1 && lr.top >= 0 && (!sr || lr.bottom <= sr.top + 1), send: !!sr && sr.bottom <= top + 1 && sr.top >= 0 }; })()""") or {}
        check("a_long_chat_opens_at_its_newest_line", lc.get("long") and lc.get("end") and lc.get("last"), lc)
        check("the_chats_send_box_sits_above_the_bar", lc.get("send"), lc)
        await back(pg); await tap(pg, f'#crewList [data-chat="{G1}"]', 800)
        await back(pg); s = await st(pg)
        check("the_back_swipe_returns_to_the_groups_list", ok_page(s) and not s["card"] and s["list"], s)
        await tap(pg, f'#crewList [data-chat="{G1}"]', 800)
        await tap(pg, '#hgrpBack', 700); s = await st(pg)
        check("the_pages_back_button_returns_to_the_list", ok_page(s) and not s["card"] and s["list"] and s["sub"] is None, s)
        await back(pg); s = await st(pg)
        check("no_extra_step_is_left_behind", s["home"] and s["sec"] == "home", s)
        await tap(pg, '#tiles [data-go="groups"]', 800)
        await tap(pg, f'#friendList [data-fchat]', 800); s = await st(pg)
        check("a_friends_chat_opens_inside_the_page", s["card"] and s["cardIn"] and s["kind"] == "chat", s)
        await ev(pg, "(document.querySelector('#crewCard [data-cx]') || { click() {} }).click()"); await pg.wait_for_timeout(700); s = await st(pg)
        check("the_cards_own_close_returns_to_the_list", ok_page(s) and not s["card"] and s["sub"] is None, s)
        await tap(pg, f'#crewList [data-crew="{G2}"]', 800); s = await st(pg)
        check("a_groups_card_opens_inside_the_page_too", s["card"] and s["cardIn"] and not s["list"], s)
        await tap(pg, '#hbar [data-bar="plan"]', 900); s = await st(pg)
        check("leaving_groups_closes_its_card", not s["card"] and s["plan"], s)
        await tap(pg, '#hbar [data-bar="groups"]', 900); s = await st(pg)
        check("the_bottom_bars_groups_opens_the_page", ok_page(s) and not s["card"], s)
        await tap(pg, '#crewNew', 700); s = await st(pg)
        check("new_group_opens_inside_the_page", s["card"] and s["cardIn"] and not s["list"], s)
        await back(pg)
        await tap(pg, '#hbar [data-bar="map"]', 900)
        await tap(pg, '#hchat', 900); s = await st(pg)
        check("the_maps_chat_bubble_opens_the_page", ok_page(s), s)
        # a place shown from Newest goes to the map, as today
        await ev(pg, "(document.querySelector('#grpFeed [data-show]') || { click() {} }).click()"); await pg.wait_for_timeout(900); s = await st(pg)
        check("show_on_the_map_leaves_the_page_for_the_map", s["sec"] == "map" and not s["page"], s)
        await tap(pg, '#brandHome', 700)
        await ev(pg, "document.querySelector('[data-grp]').click()"); await pg.wait_for_timeout(900); s = await st(pg)
        check("a_data_grp_button_opens_the_page", ok_page(s), s)
        check("no_page_errors", not errs, errs)
        await ctx.close()

        # ---- 8. links: #groups and a notification tap (#chat=)
        ctx, pg, errs = await page(hash="#groups", wait=1200); s = await st(pg)
        check("the_groups_link_opens_the_page", ok_page(s), s)
        await ctx.close()
        ctx, pg, errs = await page(hash=f"#chat={G1}", wait=1500); s = await st(pg)
        check("a_notification_tap_opens_the_chat_inside_the_page", s["page"] and s["card"] and s["cardIn"] and s["kind"] == "chat" and s["sec"] == "groups", s)
        await back(pg); s = await st(pg)
        check("back_from_a_notifications_chat_returns_where_you_were", (s["home"] or s["sec"] == "map") and not s["card"] and not s["page"], s)   # v0.29.1: a notification adds no step of its own
        await ctx.close()
        # the app already open on Home: a notification tap (the service worker's message) opens the chat in the page; Back is Home again
        ctx, pg, errs = await page()
        await ev(pg, f"navigator.serviceWorker.dispatchEvent(new MessageEvent('message', {{ data: {{ sfc: 'open', url: location.origin + location.pathname + '#chat={G1}' }} }}))"); await pg.wait_for_timeout(1500); s = await st(pg)
        check("a_notification_while_on_home_opens_the_chat_in_the_page", s["page"] and s["card"] and s["cardIn"] and s["kind"] == "chat", s)
        await back(pg); s = await st(pg)
        check("and_back_from_it_is_home", s["home"] and not s["card"] and not s["page"], s)
        # review, Dec 14: already on the Groups list, a notification's chat: Back is the list again
        await tap(pg, '#tiles [data-go="groups"]', 900)
        await ev(pg, f"navigator.serviceWorker.dispatchEvent(new MessageEvent('message', {{ data: {{ sfc: 'open', url: location.origin + location.pathname + '#chat={G1}' }} }}))"); await pg.wait_for_timeout(1500); s = await st(pg)
        check("on_the_list_a_notification_opens_the_chat_in_the_page", s["page"] and s["card"] and s["kind"] == "chat", s)
        await back(pg); s = await st(pg)
        check("and_back_from_it_is_the_list", ok_page(s) and not s["card"] and s["list"], s)
        check("links_no_page_errors", not errs, errs)
        await ctx.close()

        # ---- fixes-nav (Dec 14 code-reading hunt; plans/status/fixes-nav.md)
        ctx, pg, errs = await page()
        # bug 1: Show on map from Groups opened from the map is one step back to that map: never a second step, never back on the page
        await tap(pg, '#mapTile', 700); await tap(pg, '#hchat', 900)
        await ev(pg, "(document.querySelector('#grpFeed [data-show]') || { click() {} }).click()"); await pg.wait_for_timeout(1500); s = await st(pg)
        d = await ev(pg, "(history.state || {}).d")
        check("show_on_map_from_groups_opened_from_the_map_lands_on_that_maps_step", s["sec"] == "map" and not s["page"] and d == 1, {"s": s, "d": d})
        await back(pg); s = await st(pg)
        check("and_back_from_that_map_is_home", s["home"] and s["sec"] == "home", s)
        # bug 2: a chat closed by leaving Groups leaves no dead step: Back lands on the list, and the next Back leaves Groups
        await tap(pg, '#tiles [data-go="groups"]', 900); await tap(pg, f'#crewList [data-chat="{G1}"]', 800)
        await tap(pg, '#hbar [data-bar="map"]', 900)
        await back(pg, 900); s = await st(pg)
        check("back_to_groups_after_leaving_from_a_chat_shows_the_list_off_the_chats_step", ok_page(s) and not s["card"] and s["list"] and s["sub"] is None, s)
        await back(pg); s = await st(pg)
        check("and_the_next_back_is_home_never_a_dead_step", s["home"] and s["sec"] == "home", s)
        # bug 5: a reload on a chat's step (the chat can't come back): the list, off the chat's step, so Back still leaves Groups
        await tap(pg, '#tiles [data-go="groups"]', 900); await tap(pg, f'#crewList [data-chat="{G1}"]', 800)
        await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_selector("body[data-ready='1']", timeout=60000); await pg.wait_for_timeout(1500); s = await st(pg)
        check("a_reload_on_a_chat_lands_on_the_groups_list_off_the_chats_step", ok_page(s) and not s["card"] and s["sub"] is None, s)
        await back(pg); s = await st(pg)
        check("and_back_after_that_reload_is_home", s["home"] and s["sec"] == "home", s)
        check("fixes_nav_no_page_errors", not errs, errs)
        await ctx.close()

        # ---- 4. empty states
        ctx, pg, errs = await page(extra=EMPTY)
        await tap(pg, '#tiles [data-go="groups"]', 900); s = await st(pg)
        cards = await ev(pg, CARDS)
        check("no_groups_and_no_friends_shows_one_card", ok_page(s) and cards == ["No groups yet"], cards)
        e = await ev(pg, "(() => { const c = [...document.querySelectorAll('#hgrp .hgrpcard')].find(c => c.getClientRects().length); if (!c) return null; return { text: c.innerText, add: !!c.querySelector('#hgrpAddFriend'), make: !!c.querySelector('#hgrpNewGroup'), paste: !!c.querySelector('#crewPaste'), join: !!c.querySelector('#crewPasteGo') }; })()")
        check("the_empty_card_says_what_a_group_is_with_its_three_ways", bool(e) and "private" in e["text"] and e["make"] and e["add"] and e["paste"] and e["join"], e)
        await pg.screenshot(path=f"{OUT}/groups-empty.png")
        await tap(pg, '#hgrpNewGroup', 700); s = await st(pg)
        check("the_empty_cards_new_group_opens_new_group", s["card"] and s["cardIn"], s)
        await back(pg)
        await tap(pg, '#hgrpAddFriend', 700); s = await st(pg)
        check("the_empty_cards_add_a_friend_opens_add_a_friend", s["card"] and s["cardIn"] and "friend" in ((await ev(pg, "document.querySelector('#crewCard').innerText")) or "").lower(), s)
        check("empty_no_page_errors", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await page(patch=[FRIENDS_OFF])
        await tap(pg, '#tiles [data-go="groups"]', 900); cards = await ev(pg, CARDS)
        check("friends_switched_off_shows_no_friends_card", "Friends" not in cards and "Your groups" in cards, cards)
        await ctx.close()
        ctx, pg, errs = await page(patch=[FRIENDS_OFF], extra=EMPTY)
        await tap(pg, '#tiles [data-go="groups"]', 900)
        check("friends_off_the_empty_card_has_no_add_a_friend", not await ev(pg, "!!document.querySelector('#hgrpAddFriend') && document.querySelector('#hgrpAddFriend').getClientRects().length > 0"))
        await ctx.close()

        # ---- a mistake in the page: the sheet comes back, the rest goes on
        ctx, pg, errs = await page()
        await ev(pg, "window.sfcT && window.sfcT.grppage && window.sfcT.grppage.uninstall()"); await pg.wait_for_timeout(300)
        await tap(pg, '#tiles [data-go="groups"]', 900); s = await st(pg)
        check("a_mistake_puts_todays_sheet_back", s["oldPanel"] and not s["page"] and await ev(pg, PARTS, ["crewList"]) == ["crewList"] and await ev(pg, "!!document.querySelector('#p-groups #crewList')"), s)
        await ev(pg, "location.hash = '#plan'"); await pg.wait_for_timeout(900); s = await st(pg)   # (the old sheet covers the bar, as today)
        check("after_a_mistake_the_other_pages_still_work", s["plan"], s)
        await ctx.close()
        # review, Dec 14: a mistake while the page is showing: Groups comes back the old way and the map is not left out of reach
        ctx, pg, errs = await page()
        await tap(pg, '#tiles [data-go="groups"]', 900)
        await ev(pg, "window.sfcT && window.sfcT.grppage && window.sfcT.grppage.uninstall()"); await pg.wait_for_timeout(600); s = await st(pg)
        reach = await ev(pg, "!document.getElementById('map').inert && !document.getElementById('sheet').inert && !document.getElementById('map').hasAttribute('aria-hidden')")
        check("a_mistake_while_showing_brings_groups_back_the_old_way", s["oldPanel"] and not s["page"] and s["sec"] == "groups", s)
        check("a_mistake_while_showing_leaves_the_map_in_reach", reach, reach)
        await ctx.close()

        # ---- Dec 15: the relay's answers a phone must say plainly
        TOAST = "document.querySelector('#toast').hidden ? '' : document.querySelector('#toast').textContent"
        CREWS_NOW = "JSON.parse(localStorage.getItem('sfc.crews') || '[]')"
        def answer(status, body):
            async def fn(route): await route.fulfill(status=status, content_type="application/json", headers={"Access-Control-Allow-Origin": "*"}, body=json.dumps(body))
            return fn
        # a join the relay holds back (429: lots joined this hour): it says so, and keeps the group to join on a later check
        G4 = "E" * 22
        link = "#crew=" + base64.urlsafe_b64encode(json.dumps({"i": G4, "k": b64u(32), "j": b64u(32), "n": "Busy club"}).encode()).decode().rstrip("=")
        ctx, pg, errs = await page(hash=link, wait=1500, routes=[("**/v1/crews/*/join", answer(429, {"error": "slow down"}))])
        await tap(pg, "#cwJoin", 1500)
        t = await ev(pg, TOAST) or ""
        check("a_join_held_back_says_lots_joined_just_now", "Lots of people joined" in t and "few minutes" in t and "reach" not in t, t)
        kept = [c for c in (await ev(pg, CREWS_NOW) or []) if c.get("i") == G4]
        check("a_join_held_back_keeps_the_group_to_join_later", len(kept) == 1 and not kept[0].get("mid") and not kept[0].get("gone"), kept)
        check("a_join_held_back_no_page_errors", not errs, errs)
        await pg.unroute_all(behavior="ignoreErrors"); await ctx.close()
        # a group the relay deleted after 6 months with nothing (it answers 401, as for a group that never existed)
        D = 86400000
        for tag, at, ok, want, never in (("idle", MS - 200 * D, None, "hadn’t checked “Old boat” for 6 months", "stays here"),
                                         ("idle_seen_before", MS - 400 * D, MS - 190 * D, "hadn’t checked “Old boat” for 6 months", "stays here"),
                                         ("recent", MS - 200 * D, MS - 2 * D, "no longer in", "6 months")):
            G5 = "F" * 22
            c5 = {"i": G5, "k": b64u(32), "j": b64u(16), "n": "Old boat", "at": at, "m": b64u(32), "mid": "M" * 16, **({"ok": ok} if ok else {})}
            ctx, pg, errs = await page(extra=seed(crews=[c5], crewMe="Me"), wait=600, routes=[(f"**/v1/crews/{G5}/**", answer(401, {"error": "not allowed"}))])
            await ev(pg, "window.sfcT.crew.poll()"); await pg.wait_for_timeout(1200)
            t = await ev(pg, TOAST) or ""
            check(f"{tag}: a_deleted_group_is_told_plainly" if tag != "recent" else "recent: a_group_seen_lately_still_says_no_longer_in", want in t and never not in t, t)
            check(f"{tag}: no_page_errors", not errs, errs)
            await pg.unroute_all(behavior="ignoreErrors"); await ctx.close()

        # ---- looks, small screen and large text
        for name, look in LOOKS.items():
            for vp, big in (((390, 844), False), ((320, 568), True)):
                ctx, pg, errs = await page(state={"port": 2, **look}, vp=vp, big=big)
                await tap(pg, '#tiles [data-go="groups"]', 900)
                tag = f"{name}_{vp[0]}{'_big' if big else ''}"
                lk = await ev(pg, LOOK)
                check(f"{tag}: the_page_and_its_controls_take_the_looks_colors", bool(lk) and lk["bad"] == [] and lk.get("page") == lk.get("want"), lk)
                check(f"{tag}: text_contrast_at_least_4_5", await ev(pg, CONTRAST, "#hgrp *") == [], await ev(pg, CONTRAST, "#hgrp *"))
                check(f"{tag}: targets_at_least_44px", await ev(pg, TARGETS, "#hgrp :is(button, a, input)") == [], await ev(pg, TARGETS, "#hgrp :is(button, a, input)"))
                check(f"{tag}: nothing_cut_off_or_overlapping", await ev(pg, FIT) == [], await ev(pg, FIT))
                if name == "nv": check(f"{tag}: no_blue_green_or_white_in_the_page", await ev(pg, NV) == [], await ev(pg, NV))
                await tap(pg, f'#crewList [data-chat="{G1}"]', 800)
                check(f"{tag}: the_chat_view_fits", await ev(pg, "document.documentElement.scrollWidth <= innerWidth + 1 && document.querySelector('#hgrp').scrollWidth <= document.querySelector('#hgrp').clientWidth + 1"))
                if vp[0] == 390: await pg.screenshot(path=f"{OUT}/groups-chat-{name}.png")
                await back(pg)
                if vp[0] == 390: await pg.screenshot(path=f"{OUT}/groups-{name}.png")
                else: await pg.screenshot(path=f"{OUT}/groups-{name}-320.png", full_page=False)
                check(f"{tag}: no_page_errors", not errs, errs)
                await ctx.close()
        await b.close()
    say(f"{passes} passed, {len(fails)} failed")
    if fails: say("FAILED: " + json.dumps(fails))
    sys.exit(1 if fails else 0)

asyncio.run(main())
