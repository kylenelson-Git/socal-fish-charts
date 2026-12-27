"""Measure text at normal and double size on two mobile layouts, offline.

Run python3 tools/test_big_text.py with the app served on 127.0.0.1:8796.
Uses Chromium's accessibility tree for names. This does not synthesize speech.
"""
import asyncio
import base64
import re
import sys
from datetime import datetime, timezone
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8796/').rstrip('/') + '/'
NOW = '2026-12-26T22:51:00Z'
DAY = NOW[:10]
DATA = {
    'spots.json': {'ports': [{'n': 'Fixture Harbor', 'lat': 33.225, 'lon': -117.785,
                              'z': ['PZZ740', 'PZZ745']}], 'spots': []},
    'app.json': {
        'v': 1, 'built': NOW, 'asof': NOW,
        'grid': {'lat0': 30, 'lon0': -120, 'res': 1, 'nx': 7, 'ny': 6},
        'temp': 't8:' + base64.b64encode(bytes([120]) * 42).decode(),
        'depth': 'q8:' + base64.b64encode(bytes([50]) * 42).decode(),
        'range': [60, 72], 'days': [DAY], 'sdays': [DAY],
        'brk': [], 'iso': [], 'contFm': [], 'land': [], 'rings': [], 'buoys': [], 'heads': [],
        'stats': {'fromSharp': DAY, 'buoyEnd': NOW, 'w': 0, 'loo': 0, 'looMax': 0, 'nbuoy': 0},
        'headline': {'h1': 'Fixture', 'lede': 'Layout sample', 'buoyEnd': 'Sat Dec 26, 2:51 PM'},
    },
    'now.json': {'stations': [], 'built': NOW, 'asof': NOW},
    'storms.json': {'storms': [], 'built': NOW, 'asof': NOW},
}
ADVISORY = {'type': 'FeatureCollection', 'features': [{
    'id': 'urn:fixture:advisory', 'type': 'Feature', 'geometry': None, 'properties': {
        'id': 'urn:fixture:advisory', 'event': 'Small Craft Advisory',
        'sent': '2026-12-26T22:46:00Z', 'effective': '2026-12-26T21:00:00Z',
        'onset': '2026-12-26T21:00:00Z', 'ends': '2026-12-27T04:00:00Z',
        'expires': '2026-12-27T04:00:00Z', 'status': 'Actual', 'messageType': 'Alert',
        'headline': 'Fixture Small Craft Advisory', 'description': 'Local test',
        'severity': 'Minor', 'certainty': 'Likely', 'urgency': 'Expected',
        'geocode': {'UGC': ['PZZ740']},
    },
}]}

# Sample all computed sizes before changing any. Doubling inherited values one
# node at a time would scale descendants more than once. Leave line heights alone.
SIZE = """async factor => {
  for (const [e, style] of window.originalSizes || []) {
    if (style) e.style.fontSize = style;
    else e.style.removeProperty('font-size');
  }
  window.originalSizes = [];
  if (factor !== 1) {
    const sizes = [...document.querySelectorAll('html,body,body *')]
      .filter(e => e instanceof HTMLElement && e.getClientRects().length)
      .map(e => [e, parseFloat(getComputedStyle(e).fontSize)]);
    for (const [e, size] of sizes) {
      window.originalSizes.push([e, e.style.fontSize]);
      e.style.setProperty('font-size', size * factor + 'px', 'important');
    }
  }
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
}"""

# Measure the text itself. A button box can fit even when its label does not.
MEASURE = """selector => {
  const boxes = [], issues = new Set();
  const elements = [...document.querySelectorAll(selector)].filter(e => e.getClientRects().length);
  for (const el of elements) {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let node; node = walker.nextNode();) {
      if (!node.textContent.trim() || node.parentElement.closest('svg,[hidden]')) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      for (const r of range.getClientRects()) {
        if (!r.width || !r.height) continue;
        const label = node.textContent.trim().slice(0, 36);
        let left = 0, right = innerWidth;
        for (let p = node.parentElement; p; p = p.parentElement) {
          if (['hidden', 'clip'].includes(getComputedStyle(p).overflowX)) {
            const box = p.getBoundingClientRect();
            left = Math.max(left, box.left); right = Math.min(right, box.right);
          }
        }
        if (r.left < left - 1 || r.right > right + 1) issues.add(label + ' clipped');
        for (const b of boxes) {
          if (el === b.el) continue;
          if (Math.min(b.r.bottom, r.bottom) - Math.max(b.r.top, r.top) > 2 &&
              Math.min(b.r.right, r.right) - Math.max(b.r.left, r.left) > 2)
            issues.add(b.label + ' overlaps ' + label);
        }
        boxes.push({el, r, label});
      }
    }
  }
  if (!boxes.length) issues.add('no visible text measured');
  return [...issues];
}"""


async def run(browser, name, width, height, arrival):
    context = await browser.new_context(viewport={'width': width, 'height': height},
                                        is_mobile=True, has_touch=True, service_workers='block',
                                        timezone_id='America/Los_Angeles')
    ready = asyncio.Event()

    async def fixture(route):
        url = route.request.url
        path = urlsplit(url).path
        if url.startswith(BASE) and '/data/' in path:
            await route.fulfill(json=DATA.get(path.split('/')[-1], {}))
        elif url.startswith(BASE):
            await route.continue_()
        elif path == '/alerts/active':
            await ready.wait()
            await route.fulfill(json=ADVISORY, headers={'Access-Control-Allow-Origin': '*'})
        else:
            await route.abort()

    await context.route('**/*', fixture)
    page = await context.new_page()
    page.set_default_timeout(40000)
    await page.clock.set_fixed_time(datetime(2026, 12, 26, 22, 51, tzinfo=timezone.utc))
    await page.add_init_script("""
      localStorage.setItem('sfc.test','1');
      localStorage.setItem('sfc.state',JSON.stringify({port:0,screen:'day'}));
      localStorage.setItem('sfc.portSet','1');
      localStorage.setItem('sfc.ver',JSON.stringify('9.9.9'));
      localStorage.setItem('sfc.tipsSeen','1');
    """)
    failures = []

    def check(label, problems):
        if problems:
            failures.append(label)
        print('FAIL' if problems else 'PASS', name, label, ', '.join(problems), flush=True)

    async def screen(label, *selectors):
        for factor in (1, 2):
            await page.evaluate(SIZE, factor)
            prefix = f'{label} {factor * 100}% '
            for selector in selectors:
                check(prefix + selector, await page.evaluate(MEASURE, selector))
            if label == 'Plan':
                check(prefix + 'selected harbor', await page.locator('#port2').evaluate("""e => {
                  const ctx = document.createElement('canvas').getContext('2d');
                  const style = getComputedStyle(e);
                  ctx.font = [style.fontWeight, style.fontSize, style.fontFamily].join(' ');
                  const text = e.selectedOptions[0]?.text || '';
                  const available = e.clientWidth - parseFloat(style.paddingLeft) -
                    Math.max(18, parseFloat(style.paddingRight));
                  return text && ctx.measureText(text).width <= available + 1 ? [] : ['harbor name clipped'];
                }"""))
            if label == 'Map':
                check(prefix + 'map footer and key', await page.evaluate("""() => {
                  const misses = [];
                  for (const css of ['#credits .nfn', '#crAll', '#legend .keystrip']) {
                    const e = document.querySelector(css);
                    if (!e?.getClientRects().length) {
                      if (!css.includes('legend')) misses.push(css + ' missing');
                      continue;
                    }
                    const bounds = e.closest('#credits, #legend').getBoundingClientRect();
                    const range = document.createRange();
                    range.selectNodeContents(e);
                    const text = range.getBoundingClientRect();
                    if (text.bottom > Math.min(innerHeight, bounds.bottom) + 1 ||
                        text.top < Math.max(0, bounds.top) - 1) misses.push(css + ' clipped vertically');
                  }
                  return misses;
                }"""))
            unnamed = page.get_by_role('button', name='', exact=True)
            check(prefix + 'button names', await unnamed.evaluate_all(
                "els => els.map(e => e.id || e.outerHTML.slice(0, 60))"))
        await page.evaluate(SIZE, 1)
        semantics = await page.evaluate("""screen => {
          const errors = [];
          const groups = {Layers: '#ovPick, #srcPick', Spots: '.tabs', Map: '#modes'};
          for (const bar of document.querySelectorAll(groups[screen] || ':not(*)')) {
            if (bar.getAttribute('role') !== 'tablist') continue;
            if (bar.getClientRects().length && !bar.querySelector('[role=tab]') &&
                !bar.hasAttribute('aria-owns'))
              errors.push((bar.id || bar.className) + ' has no tabs');
          }
          const map = document.querySelector('div#map[aria-label]:not([role])');
          if (screen === 'Map' && map && map.getClientRects().length)
            errors.push('generic map has a label without a role');
          return errors;
        }""", label)
        check(label + ' roles', semantics)

    async def section(key):
        await page.evaluate('s => { location.hash = s; }', key)
        await page.locator(f'body[data-sec="{key}"]').wait_for(state='attached')

    try:
        await page.goto(BASE, wait_until='domcontentloaded')
        await page.wait_for_selector('body[data-ready="1"]', state='attached')
        await page.locator('#portBtn .hpn').filter(has_text='Fixture').wait_for()
        if arrival == 'Map':
            await page.locator('#mapTile').click()
            await page.locator('#btnLayers').focus()
        elif arrival == 'Plan':
            await section('plan')
            await page.locator('#hch-now').focus()
        target = {'Home': '#warnChip', 'Map': '#stamp', 'Plan': '#hch-warn'}[arrival]
        ready.set()
        await page.locator(target).filter(has_text=re.compile('small craft', re.I)).wait_for()
        # Check live or focused text separately from accessible button names.
        announced = await page.evaluate("""() => {
          const live = document.querySelectorAll(
            '[aria-live=polite],[aria-live=assertive],[role=alert],[role=status],[role=log]');
          const active = document.activeElement;
          const candidates = active && active !== document.body ? [...live, active] : [...live];
          return candidates.some(e => !e.closest('[hidden],[aria-hidden=true],[inert],[aria-live=off]') &&
              e.getClientRects().length && getComputedStyle(e).visibility === 'visible' &&
              /small craft/i.test(e.innerText + ' ' + (e.getAttribute('aria-label') || '')));
        }""")
        check(f'new {arrival} advisory', [] if announced else ['no live or focused advisory'])
        if arrival != 'Home':
            return len(failures)
        await screen('Home', '#portBtn .hpn', '.htrow .htsub', '#warnChip', '#ageChip, #picScale')
        await page.locator('#styleBtn').click()
        await screen('Screen style', '#styleMenuTitle')
        await page.locator('#styleBtn').click()
        await page.locator('#portBtn').click()
        await screen('Harbor', '#portsTitle')
        await page.locator('#portsClose').click()
        await page.locator('#mapTile').click()
        await page.locator('#stamp .sl small').wait_for()
        await screen('Map', '#stamp .sl b, #stamp .sl small', '#modes [data-mode]', '#waterBtns button')
        await page.locator('#btnFc').click()
        await screen('Forecast', '#btnFc')
        await page.locator('#btnFc').click()
        await page.locator('#btnLayers').click()
        await page.locator('#optClose').wait_for()
        await screen('Layers', '#ovPick button', '#srcPick button', '#opTools button')
        await page.locator('#optClose').click()
        await section('plan')
        await page.locator('[data-pt=trip]').first.wait_for()
        await screen('Plan', '[data-pt]', '#hbar [data-bar]')
        await page.locator('[data-pt=trip]').first.click()
        await page.locator('#planGo').wait_for()
        await screen('Trip', '#planGo', '#hbar [data-bar]')
        await page.locator('[data-pt=spots]').first.click()
        await page.locator('#p-spots').wait_for()
        await screen('Spots', '.tabs [data-tab]')
        await section('log')
        await page.locator('#hlogBackup').wait_for()
        await screen('Log book', '#hlogBackup', '[data-lt]', '#hbar [data-bar]')
    finally:
        ready.set()
        await context.close()
    return len(failures)


async def main():
    if urlsplit(BASE).scheme not in ('http', 'https') or urlsplit(BASE).hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('Use a local server')
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        failures = 0
        try:
            for device in [('iPhone SE', 375, 667), ('Pixel 7', 412, 915)]:
                for arrival in ('Home', 'Map', 'Plan'):
                    failures += await run(browser, *device, arrival)
        finally:
            await browser.close()
    if failures:
        raise SystemExit(f'{failures} layout or accessibility checks failed')


if __name__ == '__main__':
    asyncio.run(main())
