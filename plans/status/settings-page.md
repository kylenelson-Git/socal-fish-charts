# Settings page (slice 1 of "Groups and Settings pages"), branch settings-page

- Read pages.js, logpage.js/.css, home.js routing (setOpen/setClose, setClosed), #setCard, the mockups and mock.py.
- Wrote tools/test_settings_page.py first (390x844 and 320x568 with large text, pinned clock, invented names). Run before any page code: 37 passed, 46 failed. Every new-page check failed (page opens from tile/wheels/address/data-set, bar with nothing marked, title focus, card order, Groups only when on, Backup link, licenses, Screen redraw, four looks' colors, NV, contrast/targets on the page, 320 px fit, Back at the header's right, accent mark, banned words). The 37 that passed are today's-behaviour guards (switch off = old card, back paths, location help/What's new returns, controls save, Bennett fallbacks).
- Browser note: Playwright 1.66 wants chromium build 1259; /opt/pw-browsers has 1243. Ran with PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers (symlinks 1259 -> 1243).
