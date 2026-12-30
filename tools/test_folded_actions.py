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
    ctx, page, errors = setup(browser)
    page.evaluate("""() => {
      sfcT.drift.set({cur: {u: .25, v: 0, from: 'test'}, wind: {kt: 0, dir: 270, made: ''}});
      sfcT.drift.api().plan(L.latLng(33.421, -117.73));
    }""")
    page.locator('[data-dp=go-start]').evaluate('b => b.click()')
    page.keyboard.press('Escape')  # dismiss the temporary Undo prompt
    page.wait_for_selector('#driftBack')
    fix(page, 33.423, -117.736)
    failures = []
    for width, height in ((844, 390), (320, 568), (390, 844)):
        for scale in (150, 200):
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("z => document.documentElement.style.webkitTextSizeAdjust = z + '%'", scale)
            page.wait_for_timeout(750)
            case = (width, height, scale)
            assert page.is_visible('#navDash') and 'Gale' in page.inner_text('#stamp'), case
            bad, x, y = page.evaluate(inspect_actions)
            if bad:
                failures.append((case, bad))
                print('FAIL', case, bad, flush=True)
                continue
            page.touchscreen.tap(x, y)
            page.wait_for_selector('#readout.dp')
            assert not page.is_visible('#logForm') and page.is_visible('#dpT'), case
            page.locator('[data-dp=x]').evaluate('b => b.click()')
            page.wait_for_selector('#driftBack')
            print('PASS', case, 'Drift reopened', flush=True)
    ctx.close()
    assert not errors, errors
    assert not failures, failures


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = launch(pw)
        folded_actions(browser)
        browser.close()
