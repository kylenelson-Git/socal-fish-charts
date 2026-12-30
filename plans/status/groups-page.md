# Groups page (slice 2 of "Groups and Settings pages"), branch groups-page

Spec: the spec doc's section "Groups and Settings pages: the requirement" (Groups criteria 1 to 4 and 8 to 12), Kyle's layout A
(Dec 14, 11:46 AM), mockups handoff/plans/groups-settings/1-groups-options.png (A) and 2-groups-more.png (chat view, empty state).

## Build decisions (within the spec; nothing new added)
- Switch CFG.pages.groups (needs frame). Off: today's sheet, exactly. A mistake in the page puts every part back in #crewSec in its
  order and takes only this page out (the own-piece rule); the other pages go on.
- The page is #hgrp, in the Settings page's look: big title "Groups" with the accent mark, "+ New group" (today's #crewNew, moved) at
  the header's right, as in mockup A.
- Cards, in this order: Your groups (#crewList), Friends (#friendSec: heading, + Add, list; no card with Friends off), Newest (#grpFeedBox
  and the hot-bite how-to line), Live now (Share my location #liveRow and #grpLiveBox; hidden when both are), Join a group (paste box,
  Join, and today's privacy paragraph, word for word).
- The heading "Code groups" becomes the card title "Your groups" (mockup A); no "Code groups" on the page.
- "＋" characters on the moved buttons become the plus icon (spec 11).
- Empty (no groups and no friends): one card "No groups yet" says what a group is, with New group, Add a friend (only with Friends on)
  and Join a group (the paste box and Join move into it; the privacy paragraph with them). The other cards hide.
- A group's or a friend's chat, and every other group card (#crewCard: a group's card, New group, Add a friend, Share my location),
  opens as a view inside the page: #crewCard moves into the page, the list cards hide, a "Groups" back button sits above it. It is a
  step in the phone's history (home.js step), so the back swipe returns to the list; the page's Back steps back the same way; the
  card's own close works as before. Leaving Groups closes it, as today.
- What's new counts as seen while the page shows (app.js's renderCrews asks the page through window.sfcGrpUp, one line).
- Privacy words: today's paragraph is moved unchanged. A reading of the code (Dec 14, 5 PM) supports it: the group key is only after
  the "#" of the invite link, and posts, chat, names and live positions are sealed with AES-GCM on the phone before they're sent. The
  end-to-end check before launch stays open (OPEN-ITEMS); the page adds no new claim.

## Tests
tools/test_groups_page.py (new): every way in, card order, every old part on the page, empty states, chat as a view with the back
swipe, leaving closes the chat, unread seen, the switch off, a mistake puts the sheet back, four looks, 390 and 320 px with large
text, 44 px targets, contrast, no emoji, banned words. Invented names only ("Test boat", "The club", "A friend").

## Log
- Tests first: tools/test_groups_page.py before any page code: 40 passed, 58 failed (every new-page check fails; the passes are today's-behaviour guards and checks with nothing to look at yet). Local run on Kyle's PC (Windows, direct server, no gate harness).
- Built: pages.js buildGroups() (moves #crewSec's parts into five cards plus the empty card, #crewNew to the header, #crewCard into the page while it shows, own undo), CFG.pages.groups in app.js, renderCrews counts what's new as seen while the page shows (window.sfcGrpUp), #hgrp styles in home.css. tools/test_groups_page.py: 98 passed, 0 failed (local, direct server).
- Empty card keeps the hot-bite how-to line (test_icons found it missing: today's sheet shows it with no groups; nothing of today's help is lost).
- Existing checks follow the page: test_pages (the chat bubble and the bar's Groups open the page, bar up with Groups marked; Home through the bar, since the map's Home button is under the page), test_icons (emoji and icon checks include #hgrp), test_friends (the clear-of-the-bar check measures #hgrp when the page is on).
- Local runs against the pinned fixture (scratch server mapping /data to tools/fixtures/data-2026-12-11; Kyle's PC, no gate harness): test_groups_page 98/0, test_home 161/0, test_pages 126/0, test_icons 113/0, test_printmaker 105/0. test_friends and test_v230_chat can't run on Windows (they launch /usr/bin/google-chrome): GitHub Tests is their check.
- Dec 14 review (second read): a chat in the page now scrolls the page (#hgrp) to its newest line; a mistake while the page shows brings Groups back the old way with the map in reach (same for Settings, via H.reshow). test_groups_page 102/0 (4 new checks failed first), test_settings_page 83/0. Left for later: a 'card' history step can be left behind when a card closes by leaving Groups (minor).
- GitHub Tests 49462051777 failed in smoke.py (taps #brandHome, which the page covers) and test_friends (taps #friendAdd, hidden by the empty card). Fixed both tests. Running test_friends locally (Playwright's Chromium; push checks can't run here) found: a chat opened by a notification link closed itself (the link's own history step closed the card), and Back from it went to the list. Now a notification's chat adds no step and isn't closed by its link's step: Back returns where you were (v0.29.1). test_friends' VIS looks at the on-screen part of a chat (it opens scrolled to the newest line). test_groups_page 104/0, test_pages 126/0.
