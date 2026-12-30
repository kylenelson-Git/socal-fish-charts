"""Drift must reopen without hitting Log catch after the text size changes."""
from test_goto_note import fix, launch, setup, sync_playwright


# Check the visible text and five hit points before any locator can scroll the controls.
inspect_actions = """() => {
  const bad = [], drift = document.querySelector('#driftBack').getBoundingClientRect();
  for (const id of ['driftBack', 'ndCatch', 'ndSpot']) {
    const e = document.getElementById(id), r = e.getBoundingClientRect();
    if (Math.min(r.width, r.height) < 44 || r.left < 0 || r.right > innerWidth ||
        r.top < 0 || r.bottom > innerHeight) bad.push([id, 'bounds']);
    for (const [u, v] of [[.5,.5],[.2,.2],[.2,.8],[.8,.2],[.8,.8]]) {
      const hit = document.elementFromPoint(r.left + u*r.width, r.top + v*r.height);
      if (!e.contains(hit)) bad.push([id, 'hit', hit?.closest('button')?.id]);
    }
    const range = document.createRange();
    range.selectNodeContents(e.querySelector('b, span'));
    const t = range.getBoundingClientRect();
    if (!t.width || t.left < r.left-1 || t.right > r.right+1 ||
        t.top < r.top-1 || t.bottom > r.bottom+1) bad.push([id, 'text']);
  }
  return [bad, drift.left + drift.width/2, drift.top + drift.height/2];
}"""


def folded_actions(browser):
    failures = []
    for width, height in ((844, 390), (320, 568), (390, 844)):
        for scale in (150, 200):
            case = (width, height, scale)
            ctx, page, errors = setup(browser)
            bad = reopen(page, *case)
            ctx.close()
            assert not errors, errors
            if bad:
                failures.append((case, bad))
            print('FAIL' if bad else 'PASS', case, bad or 'Drift reopened', flush=True)
    assert not failures, failures


def reopen(page, width, height, scale):
    page.evaluate("""() => {
      sfcT.drift.set({cur: {u: .25, v: 0, from: 'test'}, wind: {kt: 0, dir: 270, made: ''}});
      sfcT.drift.api().plan(L.latLng(33.421, -117.73));
    }""")
    page.locator('[data-dp=go-start]').evaluate('b => b.click()')
    page.keyboard.press('Escape')  # dismiss the temporary Undo prompt
    page.wait_for_selector('#driftBack')
    fix(page, 33.423, -117.736)
    page.set_viewport_size(dict(width=width, height=height))
    page.evaluate("z => document.documentElement.style.webkitTextSizeAdjust = z + '%'", scale)
    page.wait_for_timeout(750)
    assert page.is_visible('#navbar.largeCopy') and 'Gale' in page.inner_text('#stamp')
    assert page.locator('#navDash:not([hidden])').count() == 1
    bad, x, y = page.evaluate(inspect_actions)
    if bad:
        return bad
    page.touchscreen.tap(x, y)
    page.wait_for_selector('#readout.dp')
    assert not page.is_visible('#logForm') and page.is_visible('#dpT')


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = launch(pw)
        folded_actions(browser)
        browser.close()
