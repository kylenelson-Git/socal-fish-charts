# Dec 14 follow-ups, branch map-cells-320 (after #43)

1. Map card at 320 px: the current value ("SLIGHT UPHILL") was cut. At <=380 px the cells may shrink and a value wraps. Test first in
   test_home (each .hval fits: failed 163/2 before, 165/0 after).
2. Second Fable review (Dec 14, ~11 PM) of the Groups notification fix:
   - Already on the Groups list, a chat notification: Back must return to the list (the no-step rule applies only when the notification opened the page).
   - window.sfcNoteAt set right before the chat/card opens (not before a network sync), so Back doesn't depend on signal speed.
   - show() adds no 'card' step for a card a notification just opened.
   - test_bait_card: the bait note shows again after a far harbor.
- Review follow-ups done: test_groups_page 106/0 (new: on the list, a notification's chat, Back is the list); test_bait_card's 7 bait_at checks pass (the 6 other failures are the clock-dependent ones, local only).
