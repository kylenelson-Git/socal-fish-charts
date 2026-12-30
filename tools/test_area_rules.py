"""Protected areas say their own rule, in plain words (spec: "Protected-area wording", approved Dec 22, 2026).
Each line was read on CDFW's page for the area and in 14 CCR 632(b) on Dec 22, 2026; the federal Anacapa area in 15 CFR 922.73(b).
  1. the reserve file: 24 areas carry their own line, word for word; boundaries, names and no-take flags are the ones before the change
  2. the pipeline gives the same lines, and an area it doesn't know keeps "check the CDFW rules", never a blank or another area's rule
  3. a tap in each area shows its line with CDFW's link; where Anacapa's closure and its conservation area overlap, a tap shows both
  4. the trip plan and its share carry Salt Creek's line
  5. Farnsworth Bank's and Coronado Canyon's notes, and in Plan's Spots list every place's own (Mexican waters, protected areas)
  6. the longest line and the longest card fit a 320-pixel phone in all four looks
  7. without the reserve file the tap still says the spot isn't checked

    python3 -m http.server 8796 -d web &   then   python3 tools/test_area_rules.py http://127.0.0.1:8796/"""
import asyncio
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys

from playwright.async_api import async_playwright
import patient   # waits count the page's own time

BASE = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].startswith("http") else "http://127.0.0.1:8796/"
ROOT = Path(__file__).resolve().parent.parent
SHOTS = os.getenv("AREA_SHOTS")
NOW = dt.datetime(2026, 12, 11, 20, 15, tzinfo=dt.timezone.utc)
GENERIC = "limited take: check the CDFW rules for what's allowed"

SPEAR = "limited take: white seabass and pelagic fish other than salmon and swordfish, by spear only; no hook and line"
LOBSTER = "limited take: lobster and pelagic fish only; no calico or sand bass, bottom fish or white seabass"
OFFSHORE = "limited take: pelagic fish by hook and line or spear (no salmon or swordfish by spear), white seabass by spear only, market squid by dip net; no calico or sand bass, no bottom fish"
HOOK = "limited take: fish by hook and line or spear (no salmon or swordfish by spear), plus lobster and urchin; nothing else may be taken"
CLOSURE = "Anacapa Island Special Closure"
LINES = {
    CLOSURE: "special closure: no entry Jan 1–Oct 31 on the north side of West Anacapa, from Portuguese Rock to Frenchy’s Cove, out to 120 ft of water (brown pelicans); no nets or traps in water under 20 ft around the island; check the CDFW rules",
    "San Miguel Island Special Closure": "special closure: boats must stay at least 300 yards off this shore (100 yards Mar 15–Apr 30 and Oct 1–Dec 15); landing, anchoring and speed limits also apply; check the CDFW rules",
    "Kashtayit SMCA": "limited take: fish and most invertebrates under normal rules; no rock scallops or mussels",
    "Naples SMCA": SPEAR,
    "Painted Cave SMCA": LOBSTER,
    "Anacapa Island SMCA": LOBSTER,
    "Anacapa Island FMCA": LOBSTER,
    "Point Dume SMCA": SPEAR,
    "Abalone Cove SMCA": "limited take: white seabass and pelagic fish other than salmon and swordfish, by spear only; market squid by dip net; no hook and line",
    "Arrow Point to Lion Head Point SMCA": "limited take: normal fishing rules, but no lobster, squid or other invertebrates",
    "Blue Cavern Offshore SMCA": OFFSHORE,
    "Lover's Cove SMCA": "limited take: hook and line from the Cabrillo Mole only; no fishing from boats",
    "Farnsworth Onshore SMCA": "limited take: white seabass and pelagic fish other than salmon and swordfish, by spear only; marlin, tuna and dorado by trolling; market squid by dip net; no other hook and line",
    "Farnsworth Offshore SMCA": OFFSHORE,
    "Cat Harbor SMCA": "limited take: fish by hook and line or spear (no salmon or swordfish by spear), market squid by hook and line, plus lobster and urchin; nothing else may be taken",
    "Bolsa Bay SMCA": "limited take: finfish by hook and line from shore in marked areas only; no boats, swimming, wading or diving; closed 8 p.m. to 6 a.m.",
    "Upper Newport Bay SMCA": "limited take: fish by hook and line from shore only; no fishing from boats",
    "Crystal Cove SMCA": HOOK,
    "Dana Point SMCA": HOOK,
    "Swami's SMCA": "limited take: hook and line from shore only; white seabass and pelagic fish other than salmon and swordfish by spear; no hook and line from boats",
    "San Dieguito Lagoon SMCA": "limited take: finfish by hook and line from shore only; no boats, swimming, wading or diving; closed 8 p.m. to 5 a.m.; the reserve’s shoreline is currently closed to the public",
    "San Diego-Scripps Coastal SMCA": "limited take: only anchovy, sardine, Pacific mackerel and jack mackerel, by hook and line",
    "South La Jolla SMCA": "limited take: pelagic fish by hook and line only; no calico or sand bass, bottom fish or white seabass, no spearfishing",
    "Tijuana River Mouth SMCA": "limited take: only anchovy, sardine, Pacific mackerel and jack mackerel, by hand-held dip net; no hook and line",
}
FARNSWORTH = "NOAA’s depth grid reads 18 fm on top, but its chart shows 57 ft a fifth of a mile away, and the pinnacles can come shallower still. Inside Farnsworth Offshore SMCA: pelagic fish such as yellowtail and tuna by hook and line or spear (no salmon or swordfish by spear), white seabass by spear only, market squid by dip net, no calico or sand bass, no bottom fish."
CORONADO = "Canyon edges in Mexican waters: each person needs a Mexican fishing permit. Check Mexico’s boat and entry paperwork before you cross."
# The reserve file and the spots before this change (v0.36.47), everything but the wording
SHAPES = "4c4c757f1e483cdce72190088584df6b02217288498844b48f99713627893c14"
PINS = "aa2027bbae4ad89fc92b85d78201b9e283c61387ca8702b04c3bcdfa9aa5d168"
OVERLAP = [CLOSURE, "Anacapa Island SMCA"]   # the longest card: two rules, one of them the longest line
errors = []


def said(name):
    """How a card reads: the line as a sentence, with one period even after "6 a.m."."""
    return f"Inside {name}: {LINES[name]}" + ("" if LINES[name].endswith(".") else ".") + " "


def check(name, passed, detail=""):
    print("PASS" if passed else "FAIL", name, "" if passed else str(detail)[:700], flush=True)
    if not passed:
        errors.append(name)


def crosses(ring, la, lo):
    odd = False
    for (a, b), (c, d) in zip(ring, ring[1:] + ring[:1]):
        if (a > la) != (c > la) and lo < (d - b) * (la - a) / (c - a) + b:
            odd = not odd
    return odd


def within(area, la, lo):
    return sum(crosses(r, la, lo) for r in area["rings"]) % 2 == 1


def spot_in(areas, want):
    """A point inside exactly the areas named, as far from their corners as a coarse grid finds."""
    pts = [p for a in areas if a["name"] == want[0] for r in a["rings"] for p in r]
    s, n, w, e = min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts)
    grid = [(s + (n - s) * i / 60, w + (e - w) * j / 60) for i in range(1, 60) for j in range(1, 60)]
    near = [a for a in areas if any(s <= p[0] <= n and w <= p[1] <= e for r in a["rings"] for p in r) or a["name"] in want or within(a, s, w)]
    good = [p for p in grid if {a["name"] for a in near if within(a, *p)} == set(want)]
    return max(good, key=lambda p: min((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 for q in pts))


def files():
    M = json.loads((ROOT / "web/data/mpa.json").read_text())
    by = {a["name"]: a for a in M["areas"]}
    for name, line in LINES.items():
        check(f"file: {name} says its own rule", by.get(name, {}).get("rule") == line, by.get(name, {}).get("rule"))
    check("file: every other area is no-take and says so", all(a["noTake"] and a["rule"] == "no fishing of any kind" for a in M["areas"] if a["name"] not in LINES))
    shapes = hashlib.sha256(json.dumps([[a[k] for k in ("name", "full", "type", "noTake", "rings")] for a in M["areas"]],
                                       ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    check("file: names, boundaries and no-take flags did not change", shapes == SHAPES, shapes)
    words = " ".join(LINES.values()) + FARNSWORTH + CORONADO
    check("no line mentions tidepools, or says go or safe", not re.search(r"tide ?pool|\bgo\b|\bsafe", words, re.I))
    spots = json.loads((ROOT / "web/data/spots.json").read_text())["spots"]
    note = {s["id"]: s.get("note") for s in spots}
    check("Farnsworth Bank's note says what's allowed", note["farns"] == FARNSWORTH, note["farns"])
    check("Cortes Bank's note has the chart's own shallower depth, and Bishop Rock", "chart shows 54 ft" in note["cortes"] and "Bishop Rock" in note["cortes"], note["cortes"])   # NOAA's chart, read Dec 26, 2026: 16.4 m, 0.09 nm off; Farnsworth 17.5 m, 0.18 nm off
    check("Coronado Canyon's note says it's in Mexican waters", note["coronadocyn"] == CORONADO, note["coronadocyn"])
    TIDE = {"f175": ("≈175 fm top", "≈176 fm top"), "osborn": ("≈20 fm top", "≈26 fm top")}   # Dec 24, 2026: two bank tops' depths corrected with the depth fix; everything else is as it was
    check("the two corrected bank tops", all(s["dep"] == TIDE[s["id"]][0] for s in spots if s["id"] in TIDE), [s["dep"] for s in spots if s["id"] in TIDE])
    MOVED = {"coronadocyn": {"lat": (32.5222, 32.4915), "lon": (-117.337, -117.4386), "src": ("NOAA chart named area; set on the canyon floor in NOAA’s depths", "NOAA chart named area (center)")}}   # Dec 28, 2026: one of NOAA's charts writes the name over open bottom, 5 nm west of the canyon in its depths (tools/test_v088.py, NAMED)
    check("the one corrected position", all(s[k] == now for s in spots for k, (now, _) in MOVED.get(s["id"], {}).items()), [s for s in spots if s["id"] in MOVED])
    was = lambda s, k: TIDE[s["id"]][1] if k == "dep" and s["id"] in TIDE else MOVED[s["id"]][k][1] if k in MOVED.get(s["id"], {}) else s[k]
    pins = hashlib.sha256(json.dumps([[was(s, k) for k in s if k != "note"] for s in spots]).encode()).hexdigest()
    check("no spot moved or changed besides notes", pins == PINS, pins)

    sys.path.insert(0, str(ROOT / "pipeline"))
    import static_layers
    rule = getattr(static_layers, "area_rule", None)
    check("pipeline: has one place that picks an area's rule", rule)
    if not rule:
        return M["areas"]
    wrong = [a["name"] for a in M["areas"] if rule(a["name"], a["type"]) != a["rule"]]
    check("pipeline: a rebuild gives every area the line in the file", not wrong, wrong)
    check("pipeline: an area it doesn't know keeps the generic line", rule("Carpinteria SMCA", "SMCA") == GENERIC and rule(None, "SMCA") == GENERIC, rule("Carpinteria SMCA", "SMCA"))
    check("pipeline: an unknown closure keeps its generic line", "check the CDFW rules" in rule("New Island Special Closure", "Special Closure") and rule("New Island Special Closure", "Special Closure").startswith("special closure"))
    check("pipeline: a known area that becomes no-take says no fishing, not its old line", rule("Dana Point SMCA", "SMCA (No-Take)") == "no fishing of any kind")
    seen = {}
    static_layers.get = lambda url, params: seen.update(params) or {"features": [
        {"attributes": {"NAME": n, "FULLNAME": n, "Type": t}, "geometry": {"rings": [[[-118, 33], [-118, 34], [-117, 33]]]}}
        for n, t in (("Dana Point SMCA", "SMCA"), ("Brand New SMCA", "SMCA"), ("Laguna Beach SMR", "SMR"))]}
    built = [(a["rule"], a["noTake"]) for a in static_layers.mpas()["areas"]]
    check("pipeline: a rebuilt file uses them", built == [(HOOK, False), (GENERIC, False), ("no fishing of any kind", True)], built)
    return M["areas"]


async def open_app(b, width=390, look="day", no_mpa=False, extra=None):
    ctx = await b.new_context(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True,
                              device_scale_factor=2 if SHOTS else 1, timezone_id="America/Los_Angeles")
    pg = await ctx.new_page()
    patient.limit(pg, 15000)
    pg.on("pageerror", lambda e: errors.append(str(e)[:150]))
    await pg.clock.set_fixed_time(NOW)
    await pg.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    await pg.route("**/sw.js", lambda r: r.abort())
    await pg.route("https://api.weather.gov/alerts/active*", lambda r: r.fulfill(json={"features": []}, headers={"Access-Control-Allow-Origin": "*"}))
    if no_mpa:
        await pg.route("**/data/mpa.json*", lambda r: r.abort())
    if extra:
        async def add(route):
            response = await route.fetch()
            data = await response.json()
            data["areas"].extend(extra if isinstance(extra, list) else [extra])
            await route.fulfill(response=response, json=data)
        await pg.route("**/data/mpa.json*", add)
    state = {"port": 2, "screen": "night" if look == "nv" else look, "nightRed": look == "nv"}
    await pg.add_init_script("localStorage.setItem('sfc.test','1'); localStorage.setItem('sfc.ver', JSON.stringify('0.28.0'));"
                             f"localStorage.setItem('sfc.state', {json.dumps(json.dumps(state))});")
    await pg.goto(BASE + "index.html", wait_until="domcontentloaded")
    await pg.wait_for_selector("body[data-ready='1']", timeout=55000)
    await pg.evaluate("window.sfcHome('show', 'map')")
    await pg.wait_for_timeout(300)
    return pg


async def tap(pg, la, lo):
    """What the card says about protected areas after a tap there: one string a row, and its links."""
    return await pg.evaluate("""async ([la, lo]) => { sfcT.num.tap(la, lo);
      await new Promise(r => setTimeout(r, 60));
      return [...document.querySelectorAll('#readout .mparow')].map(x => ({ text: x.textContent.replace(/\\s+/g, ' ').trim(),
        links: [...x.querySelectorAll('a')].map(a => a.href), nt: x.classList.contains('nt') })); }""", [la, lo])


async def taps(b, areas):
    pg = await open_app(b)
    for _ in range(40):   # the first tap asks for the reserve file
        rows = await tap(pg, 33.46, -117.72)
        if rows and "hasn’t loaded" not in rows[0]["text"]:
            break
        await pg.wait_for_timeout(250)
    for name in LINES:
        rows = await tap(pg, *spot_in(areas, [name]))
        text = " ".join(r["text"] for r in rows)
        check(f"tap: {name} shows its line and CDFW's link", said(name) in text and ".." not in text and any("wildlife.ca.gov" in l for r in rows for l in r["links"]), text)
    both = spot_in(areas, OVERLAP)
    rows = await tap(pg, *both)
    text = " ".join(r["text"] for r in rows)
    check("tap: Anacapa's overlap shows the closure and the conservation area", all(said(n).strip() in text for n in OVERLAP), text)
    check("tap: the overlap says the boundary note once", text.count("aren’t the legal lines") == 1, text)
    for want in ([CLOSURE, "Anacapa Island SMR"], ["San Miguel Island Special Closure", "Judith Rock SMR"]):
        rows = await tap(pg, *spot_in(areas, want))
        text = " ".join(r["text"] for r in rows)
        check(f"tap: {want[1]} still answers no fishing under the closure", f"Inside {want[1]}: no fishing of any kind." in text and rows[0]["nt"] and "limited take" not in text, text)
        check(f"tap: and {want[0]}'s own rule shows with it", said(want[0]).strip() in text and text.index(want[1]) < text.index(want[0]), text)
    check("open water shows no protected-area row", not await tap(pg, 33.0, -117.9))
    if SHOTS:
        for name, at in (("anacapa-overlap", both), ("dana-point", (33.46, -117.72)), ("farnsworth-onshore", spot_in(areas, ["Farnsworth Onshore SMCA"]))):
            await tap(pg, *at)
            await pg.wait_for_timeout(700)
            await pg.screenshot(path=str(Path(SHOTS) / f"{name}.png"))
        for sid in ("farns", "coronadocyn"):
            await pg.evaluate("id => document.querySelector(`#spotList [data-spot=\"${id}\"]`).click()", sid)
            await pg.wait_for_timeout(1500)
            await pg.screenshot(path=str(Path(SHOTS) / f"spot-{sid}.png"))
    await pg.context.close()

    box = [[33.0, -117.95], [33.0, -117.85], [33.05, -117.85], [33.05, -117.95]]
    pg = await open_app(b, extra={"name": "Brand New SMCA", "full": "Brand New", "type": "SMCA", "noTake": False, "rule": GENERIC, "rings": [box]})
    await tap(pg, 33.02, -117.9)
    await pg.wait_for_timeout(1500)
    text = " ".join(r["text"] for r in await tap(pg, 33.02, -117.9))
    check("tap: an area with no line of its own says to check the CDFW rules", f"Inside Brand New SMCA: {GENERIC}." in text, text)
    await pg.context.close()

    pg = await open_app(b, no_mpa=True)
    text = " ".join(r["text"] for r in await tap(pg, 33.46, -117.72))
    check("tap: without the reserve file it says the spot isn't checked", "The reserve map hasn’t loaded, so this spot isn’t checked against the reserves." in text, text)
    await pg.context.close()


async def spot_notes(b):
    pg = await open_app(b)
    for sid, note in (("farns", FARNSWORTH), ("coronadocyn", CORONADO)):
        r = await pg.evaluate("""id => { document.querySelector(`#spotList [data-spot="${id}"]`).click(); const r = document.querySelector('#readout');
          return { note: (r.querySelector('.snote') || {}).textContent, mx: !!r.querySelector('.mxrow') }; }""", sid)
        check(f"{sid}: its card shows the note", r["note"] == note, r)
        if sid == "coronadocyn":
            check("the Coronado Canyon pin is south of the boundary the app draws, as its note says", r["mx"], r)
    await pg.context.close()


def in_mexico(la, lo, line):   # south of the treaty line, straight between its points on the map
    merc = lambda y: math.log(math.tan(math.pi / 4 + math.radians(y) / 2))
    if lo >= line[0][1]: return la < line[0][0]
    for (a1, o1), (a2, o2) in zip(line, line[1:]):
        if o2 <= lo <= o1: return merc(la) < merc(a1) + (lo - o1) / (o2 - o1) * (merc(a2) - merc(a1))
    return la < line[-1][0]


async def list_notes(b, areas):
    """Plan's Spots list names no place in Mexican waters or a protected area without its note (Kyle's rule; 7 stood there bare, Dec 26)."""
    sp = json.loads((ROOT / "web/data/spots.json").read_text()); spots = [s for s in sp["spots"] if not s.get("private")]
    one = next(s for s in spots if s["n"] == "The 267"); la, lo = one["lat"], one["lon"]; box = [[la - .02, lo - .02], [la - .02, lo + .02], [la + .02, lo + .02], [la + .02, lo - .02]]
    new = {"name": "Brand New SMCA", "full": "Brand New", "type": "SMCA", "noTake": False, "rule": GENERIC, "rings": [box]}
    over = {**new, "name": "Second Special Closure", "full": "Second", "type": "SpecialClosure", "rule": "no entry from January 1 to October 31"}   # two limited areas over one spot: both rules show, as on its card
    two = next(s for s in spots if s["n"] == "The 209"); la, lo = two["lat"], two["lon"]; box = [[la - .02, lo - .02], [la - .02, lo + .02], [la + .02, lo + .02], [la + .02, lo - .02]]
    none, shut = {"name": "Third SMR", "full": "Third", "type": "SMR", "noTake": True, "rule": "no fishing of any kind", "rings": [box]}, {**over, "name": "Fourth Special Closure", "type": "Special Closure", "rings": [box]}   # and a no-fishing area doesn't hide the closure's no-entry rule
    pg = await open_app(b, extra=[new, over, shut, none]); await patient.until(pg, "document.querySelector('#spotList').textContent.includes('Farnsworth')", 9000)
    await pg.wait_for_timeout(1500)
    rows = await pg.evaluate("Object.fromEntries([...document.querySelectorAll('#spotList li')].map(li => [li.querySelector('[data-spot]').dataset.spot, li.textContent.replace(/\\s+/g, ' ')]))")
    mx = [s for s in spots if in_mexico(s["lat"], s["lon"], sp["boundary"])]
    bare = [s["n"] for s in mx if "Mexican waters: fishing permit for each person; check boat and entry papers" not in rows.get(s["id"], "")]
    check("the Spots list: every place in Mexican waters carries its note", len(mx) >= 5 and not bare, bare or len(mx))
    check("the Spots list: and no other place does", rows and not [s["n"] for s in spots if s not in mx and "Mexican waters" in rows.get(s["id"], "")])
    prot = [(s, a) for s in spots for a in [*areas, new, over, shut, none] if within(a, s["lat"], s["lon"])]
    bare = [(s["n"], a["name"]) for s, a in prot if f"nside {a['name']}: {a['rule']}" not in rows.get(s["id"], "")]
    check("the Spots list: every place in a protected area names it and its rule", len(prot) >= 5 and not bare, bare or len(prot))
    said = "The reserve map hasn’t loaded, so these spots aren’t checked against the reserves."
    check("the Spots list: with the reserve map there it says nothing of it", said not in await pg.evaluate("document.querySelector('#spotsNote').textContent"))
    await pg.context.close()
    pg = await open_app(b, no_mpa=True); await patient.until(pg, "document.querySelector('#spotList').textContent.includes('Farnsworth')", 9000); await pg.wait_for_timeout(800)
    t = await pg.evaluate("document.querySelector('#spotsNote').textContent"); check("the Spots list: without the reserve map it says the reserves aren't checked", said in t, t)
    await pg.unroute("**/data/mpa.json*"); await pg.evaluate("dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(1500)
    t = await pg.evaluate("document.querySelector('#spotsNote').textContent"); check("the Spots list: and stops saying so once it has loaded", said not in t and "spots" in t, t)
    await pg.context.close()


async def plan(b):
    pg = await open_app(b)
    await pg.evaluate("() => { navigator.share = async d => { window.__shared = d.text; }; }")
    await pg.evaluate("document.querySelector('#brandHome').click()")
    await pg.evaluate("document.querySelector('#tiles [data-go=plan]').click()")
    await pg.evaluate("document.querySelector('#hpage [data-pt=trip]').click()")
    await pg.evaluate("sfcT.plan.fix({t:67, chl:0.5, cur:{u:0.12,v:0.12}, wx:{}})")
    await pg.select_option("#planPort", label="Dana Point Harbor")
    n = await pg.evaluate("sfcT.plan.stamp()")
    await pg.evaluate("""() => { const q = s => document.querySelector(s); q('#planFish').value = 'Yellowtail'; q('#planRange').value = '15';
      q('#planFish').dispatchEvent(new Event('change', { bubbles: true })); q('#planGo').click(); }""")
    await pg.wait_for_function("n => sfcT.plan.stamp() > n", arg=n)
    await pg.wait_for_timeout(300)
    r = await pg.evaluate("""() => { document.querySelector('#planShare').click();
      return { plan: document.querySelector('#planOut').textContent, share: window.__shared || '', spots: sfcT.plan.last().spots.map(s => [s.n, s.why]) }; }""")
    check("plan: Salt Creek is still offered", any(s[0] == "Salt Creek" for s in r["spots"]), r["spots"])
    check("plan: Salt Creek carries Dana Point's line", "Dana Point SMCA" in r["plan"] and HOOK in r["plan"], r["plan"][:900])
    check("share: Salt Creek reads as the spec has it", f"inside Dana Point SMCA: {HOOK}" in r["share"], r["share"][:1200])
    check("plan and share: no tidepools", "tidepool" not in (r["plan"] + r["share"]).lower())
    if SHOTS:
        await pg.locator("#planOut .planspots").first.scroll_into_view_if_needed()
        await pg.wait_for_timeout(500)
        await pg.screenshot(path=str(Path(SHOTS) / "plan-salt-creek.png"))
    await pg.context.close()


async def small(b, areas, look):
    pg = await open_app(b, 320, look)
    for names in (["Farnsworth Onshore SMCA"], OVERLAP):   # the longest rule for what may be taken, and the longest card
        await fits(pg, areas, look, names)
    await pg.context.close()


async def fits(pg, areas, look, names):
    at = spot_in(areas, names)
    await tap(pg, *at)
    await pg.wait_for_timeout(1500)
    await tap(pg, *at)
    r = await pg.evaluate("""() => { const box = document.querySelector('#readout'), x = [...box.querySelectorAll('.mparow')].at(-1);
      x.scrollIntoView({ block: 'end' }); const range = document.createRange(); range.selectNodeContents(x);
      const rects = [...range.getClientRects()], b = box.getBoundingClientRect(), last = rects.at(-1), y = (last.top + last.bottom) / 2;
      const hit = document.elementFromPoint((last.left + last.right) / 2, y);
      return { look: document.documentElement.dataset.sd, text: x.textContent, left: Math.min(...rects.map(q => q.left)), right: Math.max(...rects.map(q => q.right)),
        box: [b.left, b.right, b.top, b.bottom], last: [last.top, last.bottom], seen: !!hit && x.contains(hit), clip: getComputedStyle(x).textOverflow, over: x.scrollWidth - x.clientWidth }; }""")
    check(f"320 px, {look}: {' and '.join(names)} show whole", r["look"] == look and all(LINES[n] in r["text"] for n in names) and r["left"] >= max(0, r["box"][0]) and r["right"] <= min(320, r["box"][1])
          and r["over"] <= 0 and r["seen"] and r["clip"] != "ellipsis", r)
    if SHOTS:
        await pg.wait_for_timeout(500)
        await pg.screenshot(path=str(Path(SHOTS) / f"320-{look}-{len(names)}.png"))


async def main():
    areas = files()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        limit = asyncio.Semaphore(2)

        async def one(job):
            async with limit:
                try:
                    await job
                except Exception as e:   # one broken part doesn't hide the rest
                    check(f"{job.__name__} ran to the end", False, e)
        await asyncio.gather(*(one(j) for j in [taps(b, areas), spot_notes(b), list_notes(b, areas), plan(b), *(small(b, areas, look) for look in ("day", "night", "sun", "nv"))]))
        await b.close()
    if errors:
        raise SystemExit("FAILED: " + ", ".join(errors))
    print("ALL PASS")


asyncio.run(main())
