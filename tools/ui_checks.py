"""Reusable checks for a Playwright page of the app (async). Each returns a list of problems (empty: clean), so a test can say
precisely what and where. Used by tools/test_conditions.py.

  watch(page)                    start collecting console errors and page errors; returns the list they go into
  await bad_words(page)          visible text reading NaN, undefined, null or Infinity
  await overflow(page)           the page wider than the screen, or a visible element passing its right edge
  await dark_water(page, ...)    Home's map card picture: the share of its water pixels darker than a luminance floor
"""
import re

BAD_WORDS = ('NaN', 'undefined', 'null', 'Infinity')

# Console messages that are not the app's: the test blocks every outside server (as the gate's network does), and a variant may
# answer 404 on purpose; the browser logs each such load as "Failed to load resource". A page error or any other console error counts.
NOISE = [re.compile(r'^Failed to load resource\b')]


def watch(page):
    """Collects the page's errors from now on: [('pageerror' | 'console', text), ...]."""
    errs = []
    page.on('pageerror', lambda e: errs.append(('pageerror', str(e)[:300])))

    def con(m):
        if m.type == 'error' and not any(p.search(m.text) for p in NOISE):
            errs.append(('console', m.text[:300]))
    page.on('console', con)
    return errs


# every text node of a rendered, visible element (not display:none, not visibility:hidden, not in [hidden], not transparent), in
# or out of the viewport (a scrolled-away card still counts); the input values too
_WORDS = r"""(words => {
  const re = new RegExp('(^|[^A-Za-z0-9_])(' + words.join('|') + ')(?![A-Za-z0-9_])');
  const shown = el => { if (!el || !el.getClientRects().length || el.closest('[hidden]')) return false;
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return false; } return true; };
  const out = [], tw = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = tw.nextNode(); n; n = tw.nextNode()) {
    const t = n.textContent; if (!t || !re.test(t)) continue; const el = n.parentElement;
    if (!el || ['SCRIPT', 'STYLE', 'NOSCRIPT', 'TEMPLATE'].includes(el.tagName) || !shown(el)) continue;
    out.push({ where: (el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.className && typeof el.className === 'string' ? '.' + el.className.split(' ')[0] : '')),
               text: t.trim().slice(0, 120) }); }
  for (const el of document.querySelectorAll('input, textarea')) if (shown(el) && re.test(el.value || '')) out.push({ where: (el.id ? '#' + el.id : el.tagName), text: el.value.slice(0, 120) });
  return out.slice(0, 12); })"""


async def bad_words(page):
    return [f'visible text "{r["text"]}" at {r["where"]}' for r in await page.evaluate(_WORDS, list(BAD_WORDS))]


# An element passes the right edge when its box ends more than 1 px past the viewport and nothing between it and the page clips it
# there: an ancestor (not html or body, whose overflow-x: hidden would only hide the problem) with overflow other than visible, whose own
# right edge is inside the screen. Left out: elements parked wholly off screen (a closed drawer), the map's own panes (map tiles run past
# the screen by design), elements with no size.
_OVER = r"""(() => {
  const W = window.innerWidth, out = [], sw = document.documentElement.scrollWidth;
  const shown = el => { for (let e = el; e && e.nodeType === 1; e = e.parentElement) { const cs = getComputedStyle(e); if (cs.visibility === 'hidden' || cs.display === 'none' || +cs.opacity === 0) return false; } return true; };
  const name = el => (el.id ? '#' + el.id : el.tagName.toLowerCase()) + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const path = el => { const p = []; for (let e = el; e && e !== document.body && p.length < 4; e = e.parentElement) p.unshift(name(e)); return p.join(' > '); };
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('.leaflet-pane, .leaflet-tile-container, [hidden]')) continue;
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1 || r.right <= W + 1 || r.left >= W - 1) continue;
    let clipped = false;
    for (let a = el.parentElement; a && a !== document.body && a !== document.documentElement; a = a.parentElement) {
      const cs = getComputedStyle(a); if (cs.overflowX !== 'visible' || cs.contain.includes('paint')) { if (a.getBoundingClientRect().right <= W + 1) { clipped = true; break; } }
    }
    if (clipped || !shown(el) || el.closest('[aria-hidden="true"]') && !el.textContent.trim()) continue;
    out.push({ el: path(el), right: Math.round(r.right), text: (el.textContent || '').trim().slice(0, 40) });
  }
  // report the outermost of nested offenders only (a wide card's children all pass the edge with it)
  const tops = out.filter((o, i) => !out.some((p, j) => j !== i && o.el.startsWith(p.el + ' > ')));
  return { W, sw, items: tops.slice(0, 8) }; })()"""


async def overflow(page):
    r = await page.evaluate(_OVER)
    probs = []
    if r['sw'] > r['W'] + 1:
        probs.append(f'page scrolls sideways: scrollWidth {r["sw"]} > width {r["W"]}')
    for o in r['items']:
        probs.append(f'{o["el"]} ends at x={o["right"]} past the {r["W"]} px screen' + (f' ("{o["text"]}")' if o['text'] else ''))
    return probs


# Home's map card picture (#homePic), its own pixels (the chips over it are not in the canvas): a water pixel is one that is not the
# land, coast, no-data, harbor dot or ring color (within 40 in RGB), and not within 12 CSS px of the harbor dot. Luminance is luma:
# Rec. 709 weights on the sRGB values as stored, 0-1 (the deepest end of the temperature ramp, #2a0b6e, is 9.7%; its next stop,
# #1d3fb8, 25%). In a light look that deep end reads near-black on the cream page, so more than max_share of the water under the floor
# is a dark hole (as San Diego Bay was on the owner's phone, Dec 15). Calibrated on the pinned day: 0.1-0.5% of the water is under 12%
# where the bay sits inside the scale, 1.5-2.3% where the bay is clipped to the deep end. (luma=False: WCAG relative luminance, linear,
# under which the ramp's whole bottom fifth is under 12%, so it flags every picture.)
_DARK = r"""(([floor, luma]) => {
  const cv = document.getElementById('homePic'); if (!cv || !cv.width || !cv.height || cv.hidden || !cv.getClientRects().length) return null;
  const x = cv.getContext('2d'); if (!x) return null;
  const cs = getComputedStyle(document.documentElement), g = n => cs.getPropertyValue(n).trim();
  const rgb = c => { const m = String(c || '').trim(), h = /^#([0-9a-f]{6})$/i.exec(m); if (h) return [0, 2, 4].map(i => parseInt(h[1].slice(i, i + 2), 16));
    const r = /rgba?\(([^)]+)\)/.exec(m); return r ? r[1].split(',').slice(0, 3).map(v => Math.round(+v)) : null; };
  const skip = ['--hpic-land', '--hpic-coast', '--hpic-nodata', '--hpic-dot', '--hpic-ring'].map(n => rgb(g(n))).filter(Boolean);
  const lin = v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; };
  const dpr = cv.width / (cv.clientWidth || cv.width), [dx, dy] = String(cv.dataset.dot || '').split(',').map(Number);
  const d = x.getImageData(0, 0, cv.width, cv.height).data, hist = new Array(16).fill(0); let water = 0, dark = 0, minL = 1, sx = 0, sy = 0;
  for (let py = 0; py < cv.height; py++) for (let px = 0; px < cv.width; px++) {
    const o = (py * cv.width + px) * 4, r = d[o], gg = d[o + 1], b = d[o + 2];
    if (skip.some(c => Math.abs(c[0] - r) + Math.abs(c[1] - gg) + Math.abs(c[2] - b) < 40)) continue;
    if (Number.isFinite(dx) && Math.hypot(px / dpr - dx, py / dpr - dy) < 12) continue;
    water++; const L = luma ? (.2126 * r + .7152 * gg + .0722 * b) / 255 : .2126 * lin(r) + .7152 * lin(gg) + .0722 * lin(b); if (L < minL) minL = L;
    hist[Math.min(15, Math.floor(L * 50))]++;
    if (L < floor) { dark++; sx += px / dpr; sy += py / dpr; } }
  return { water, dark, minL, hist, at: dark ? [Math.round(sx / dark), Math.round(sy / dark)] : null, scale: [document.querySelector('#picScale .hslo')?.textContent, document.querySelector('#picScale .hshi')?.textContent] }; })"""


async def dark_water(page, floor=0.12, max_share=0.01):
    """Problems when more than max_share of the Home picture's water is under the luma floor (call in a light look only)."""
    r = await page.evaluate(_DARK, [floor, True])
    if r is None:
        return ['Home map card picture (#homePic) not drawn']
    if not r['water']:
        return ['Home map card picture has no water pixels']
    share = r['dark'] / r['water']
    if share > max_share:
        return [f'Home map card: {share:.1%} of its water ({r["dark"]} of {r["water"]} px) is darker than {floor:.0%} luma '
                f'(darkest {r["minL"]:.3f}, centered near x={r["at"][0]}, y={r["at"][1]} CSS px; scale {r["scale"][0]} to {r["scale"][1]})']
    return []


async def dark_water_stats(page, floor=0.12, luma=True):
    return await page.evaluate(_DARK, [floor, luma])
