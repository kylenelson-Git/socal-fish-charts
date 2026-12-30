# fixes-nav: navigation bugs from the Dec 14 code-reading hunt (branch fixes-nav, from origin/map-cells-320)

Tests first (Playwright not run here: the PC is short on memory; the lead runs them). Each bug was read in the code before fixing.

1. "Show on map" from a page opened from the map could land back on the page. toMap() steps back with history.back(), which lands a
   moment later; meanwhile a second go('map') pushed a new step (Groups: the safety net when the readout un-hides; Log book: My spots'
   Go, Spot match's Show on chart, the list's Show on chart). Behavior: one navigation. While toMap's step back to the map is pending,
   go('map') does nothing (home.js toMapPending, cleared when the step lands).
   Checks: test_groups_page.py show_on_map_from_groups_opened_from_the_map_lands_on_that_maps_step, and_back_from_that_map_is_home;
   test_logbook2.py my_spots_go_from_a_log_book_opened_from_the_map_steps_back_to_that_map. (The Live now row's path is the same
   code, not tested: it needs live spots seeded.)
2. Groups left a dead 'card' step: a chat closed by leaving Groups (bar Map/Plan/Home) left its step; Back landed on the list on that
   step, and the next Back did nothing. Behavior: a step that lands on a page's sub-screen the page can't show (the card is gone; a
   catch that was deleted) is skipped in the direction of travel (home.js popped: history.go(dir)), so Back always shows something new.
   Reopening the card was not chosen: the card can be a chat, a group's card, New group, Join, the hot-bite form or Live now, and the
   step doesn't know which.
   Checks: test_groups_page.py back_to_groups_after_leaving_from_a_chat_shows_the_list_off_the_chats_step, and_the_next_back_is_home_never_a_dead_step.
3. The same catch tapped on the map twice opened the Log list, not its details (LG.openEntry never changes for the same catch). Behavior:
   app.js counts each catch tap on the map (openAsk, exposed as LG.openAsk); the page opens the details whenever the count moves.
   Check: test_logbook2.py the_same_catch_tapped_on_the_map_again_opens_its_details_again.
4. Deleting a catch from its details left the details' step (drawDetail fell back to the list without stepping back). Behavior: the
   list shows at once and the details' step is stepped back off, so the next Back leaves the Log book.
   Checks: test_logbook2.py deleting_a_catch_from_its_details_returns_to_the_list_off_the_details_step, and_the_next_back_after_deleting_leaves_the_log_book.
5. A reload on a sub-step didn't restore it (start() never asked the page). Behavior: start() asks the page to show the step's screen;
   Log book restores a catch's details (once the log has loaded) and Bring in, save out; a screen that can't come back (a Groups chat, a
   catch no longer there) is stepped back off, so the list shows on its own step and Back works.
   Checks: test_groups_page.py a_reload_on_a_chat_lands_on_the_groups_list_off_the_chats_step, and_back_after_that_reload_is_home;
   test_logbook2.py a_reload_on_a_catchs_details_shows_those_details_again, and_back_after_that_reload_is_the_list_then_home,
   a_reload_on_bring_in_save_out_shows_it_again, and_back_after_that_reload_is_the_list.
6. Settings page buttons that call setClose() (Restore, Back up everything, What's new, Location help, feedback, accuracy). SKIPPED:
   not a bug in the code as specified. The Settings page was built to "return to where Settings was opened" for a button that sends the
   angler somewhere (tools/test_settings_page.py's docstring), and three existing checks guard it:
   location_help_from_plan_returns_to_plan_with_the_help_showing, whats_new_from_plan_returns_to_plan_with_whats_new_showing,
   location_help_from_home_shows_over_the_map_as_today. Opened from the map it returns to the map; from Home it goes to the map
   because those cards show over the map. Changing it is a product call for Kyle (Backup and Restore, which show no card, are the
   strongest case for staying on the page).

the own-piece rule: everything added is inside home.js's router, pages.js's page objects or logpage.js; nothing new outside a page needs undoing.
