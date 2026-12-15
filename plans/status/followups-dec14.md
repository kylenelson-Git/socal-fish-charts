# Dec 14 follow-ups, branch map-cells-320 (after #43)

1. Map card at 320 px: the current value ("SLIGHT UPHILL") was cut. At <=380 px the cells may shrink and a value wraps. Test first in
   test_home (each .hval fits: failed 163/2 before, 165/0 after).
2. Second Fable review (Dec 14, ~11 PM) of the Groups notification fix:
   - Already on the Groups list, a chat notification: Back must return to the list (the no-step rule applies only when the notification opened the page).
   - window.sfcNoteAt set right before the chat/card opens (not before a network sync), so Back doesn't depend on signal speed.
   - show() adds no 'card' step for a card a notification just opened.
   - test_bait_card: the bait note shows again after a far harbor.
- Review follow-ups done: test_groups_page 106/0 (new: on the list, a notification's chat, Back is the list); test_bait_card's 7 bait_at checks pass (the 6 other failures are the clock-dependent ones, local only).
3. Groups privacy (Kyle's yes, Dec 14, after a Fable audit of app.js, sw.js, server/src): the Groups page paragraph now says what the
   server sees and that anyone who had the link holds the key; the group and friend card notes drop "not even our server". Relay: a chat
   push's Topic is a hash of the group and that phone's push address, so push services can't see the group or which phones share it.
   Tests: test_groups_page (privacy words) 107/0; test_crew_server (topic hides the group, differs per phone) passes, except the
   time-of-day health check that fails without this change too; test_icons 113/0.
4. Dec 12 small bug (tracker mapchrome/code-checks b): Home's temps chip stayed green while the map warned that a temperature feed was on its last good copy. tempsOld() now also counts a D.heads line about temperature (A.tempsNote). Test first (failed before), test_home 166/0. (Item a, Home's wind forecast fallback, was already shipped in v0.36 with tests in test_v036.)
