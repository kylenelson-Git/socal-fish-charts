# An old temperature chart never stops the rest (Dec 28, 2026)

## The fault

When no new chart can be made, each update sends the live site's last good chart (`data/app.json`) out again. `pipeline/check.py`
refused that chart once its newest satellite day was over ten days old, and with no chart to publish it ended the run: buoys, wind,
currents and fish counts stopped too. The old chart stays on the site whether or not a run publishes, so stopping protected nobody.

## What it must do

1. The live site's own chart goes out again however old its newest satellite day is, and the rest of the update with it, in every lane
   (full, hourly, quick).
2. It goes out byte for byte, apart from the "Heads up" lines a full build writes as before. Its satellite day and its built time never
   move, so the app shows its true age everywhere, as it does today (`tempsLook()` in `web/app.js`). No words or pictures change.
3. A new chart is held to the same limits as before (newest satellite day 7 days old at most, built within 6 hours).
4. A live copy that is damaged, incomplete or fails any other check is still refused, and so is one that can't be had: nothing is
   published in that run and the site keeps what it has.
5. Past ten days each run warns with the chart's day in its log. The message about a stopped chart (`pipeline/watch.py`, after 9 hours)
   says an old chart doesn't hold up the rest; it used to say everything would stop.

## Fish counts switched on again after a long pause

Once the switch is on, a copy marked paused is never put back. Until a site answers, the last counts go out as they were, each with its
date and without the paused line, however old, as they did during the pause. Before, a pause of over ten days followed by both sites
refusing left the app saying "paused" for good.

- `landings.py` marks that file `"held": true`. The first read that works drops the mark, and the ordinary limits for running counts hold again.
- While no site has answered, a file goes out in every run that finishes. With none, a phone goes back to the copy it saved (`web/sw.js`, `web/native.js`), and that one says paused. With no
  counts to carry, an empty file that isn't marked paused does it, and the app shows no counts, as when they didn't load.
- If the first new file fails the publish check, the last counts go out this way too.
- The message about stopped counts goes by the newest count's day, and says they stay until a site answers.
- If our own site doesn't answer the build, it uses the copy kept in the actions cache.

Known and left as they were:

- Once a site has answered, the ordinary limits hold: if both then refuse for weeks, the counts leave the app about 17 days after the newest
  one. A phone last opened during the pause, and not since, then shows its saved copy, which says paused, until a site answers.
- A run whose `landings.py` is killed at its time limit sends the last counts out again: they're written before any site is asked. If our own
  site can't be read in that run either, the counts can be gone until a later run. And if every run is cut off that way, running counts leave
  the app after 7 days (counts on again after a pause stay), and the message about them can say that a site answers when none did.
- Counts that had left the app come back, with their dates, if the switch is turned off and on again.

## Not included

Hiding a very old chart, new words in the app, any new request to any server.

## Tests

`tools/test_check_gate.py` (the chart), `tools/test_fishcount_switch.py` (the counts), `tools/test_data_watch.py` G14 (the message).
