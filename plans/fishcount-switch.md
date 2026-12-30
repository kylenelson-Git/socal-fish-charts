# Fish counts switch (Dec 15)

Kyle's request: one switch to pause the automated reading of sportboat fish counts (Sportfishing Report / Fish Reports
Network) for the beta and the paid app. Off: no requests to those sites; the app keeps the last counts with their date and
says they're paused, with no errors. **On for now.**

## Every place that reads those sites

- `pipeline/landings.py`: the only code that requests them. It reads `www.sandiegofishreports.com` and
  `www.socalfishreports.com` (robots.txt, then `/dock_totals/boats.php`, a page per day). `--probe` reads them too.
- `.github/workflows/daily.yml`: runs `landings.py` in the "Surface currents, ... the landings' fish counts" step (every lane
  but quick). No other workflow runs it. The quick lane (`pipeline/lanes.py carry`) copies `landings.json` from our own live
  site, not from those sites.
- `pipeline/check.py`: checks `landings.json` before publishing; it reads only our live site, never theirs.
- `pipeline/throttle.py`: the 2-hour pace for `landings.py`; no requests of its own.
- `web/` (the beta site, and the iPhone app, which is the same `web/` folder in Capacitor): reads only `data/landings.json`
  from our own site. The only mentions of those sites are links a person taps (a landing's "counts" link and the source
  names in the card's fine print). These are not automated reads; they stay.
- The relay (`server/src`) and the data timer (`data-timer/`): no reads of those sites.
- No code reads sportfishingreport.com or 976-tuna.com.

## Where the switch lives

The repository variable `SFC_FISH_COUNTS` (GitHub > Settings > Secrets and variables > Actions > Variables), handed to the build in
one line of `.github/workflows/daily.yml`, for the step that runs `landings.py` only (the test gate runs in the same job):

    SFC_FISH_COUNTS: ${{ vars.SFC_FISH_COUNTS || '1' }}

`landings.py` reads it. Not set (as now, or in a local run) means on. Only `"0"` turns it off, from the next hourly build. No release is
needed either way: add the variable with the value 0 to pause, delete it or set it to 1 to read the sites again. (Dec 23: it was a fixed
value in the file, which would have needed a release to change. The other data switches already work this way.)

Why one place is enough: every app that shows counts reads the one file this pipeline publishes (`data/landings.json` on the live site), and
only this pipeline reads the count sites. Any later app must read that file too and honor its `paused` flag.

## What "off" does

**`KEEP_LAST` in `landings.py` is False: "off" shows no counts at all.** An empty file marked paused goes out, no request is made to anyone, and the
copy kept in the actions cache is removed. The app then shows no counts on the map, says "Fish counts are paused" in Plan, and makes Trip Plans
without counts. What follows is how "off" works with `KEEP_LAST = True`.

- `landings.py` makes no request to either site (not even robots.txt), including `--probe`.
- It takes the last published `landings.json` from our live site and publishes it again unchanged (same counts, same dates,
  same `built` time), with `"paused": true` added. Our own site is tried three
  times, and every run that reads the sites, and every paused run with counts, keeps a copy in the actions cache for a run that can't reach it. With neither, an empty file marked paused goes out, so the app says the counts are paused and not that they
  didn't load.
- `check.py` doesn't reject a paused file for being old (its "newest count" and "built" age limits are for a running feed).
  Without this, a pause longer than 3 hours would drop the counts from the site.
- Turning it back on: the next run reads the sites as before (a paused copy is never reused by the 2-hour pace). The day the pause began
  and the day before it are read again, since they may be half counted. If the sites can't be read then, the last
  counts stay up without the paused line, each with its date, however old, until a site answers (the file carries `"held": true`;
  `plans/old-chart.md`). check.py never puts a copy marked paused back while the switch is on (Dec 28, 2026; before, it did after 10 days,
  and "paused" stayed for good). The sites are tried again as below.
- A phone still holding an app from before this release shows the last counts with their date but no paused line.

## How often a site is asked (Dec 28, 2026)

- A site that answers is read at most every 2 hours, as before.
- A site that refuses, or can't be read for any other reason, is asked again after 2 hours, then after as long again as it has been
  refusing, and at most once a day: about 0, 2, 4, 8, 16 and 32 hours after the first refusal, then every 24. Before, a site that
  refused was asked every 2 hours, and every hour once the counts were over 10 days old. No request of any kind is made in between,
  robots.txt included. Each site has its own pace.
- A site whose robots.txt answers 401, 403, 429 or 500 and up counts as refusing, and its pages aren't asked for.
- The first read that works ends it. Switching the counts off and on doesn't.
- When each site was last asked is kept in the actions cache (`in/landings_asked.json`), and for a site that refuses also in
  `landings.json` (`since` and `tried`, times only). The later of the
  two counts, because a push run reads the cache and doesn't save it. A try is noted before the reading, so a run that is cut off counts too, if it saves the cache.
- Cost: once a site has refused for days, it can be up to a day after it answers again before the app has its counts.
- Between tries the last file goes out as it is, for up to a day (`check.py` allows 26 hours when both sites refuse).

## What the app shows when paused, everywhere counts show

- One line: "Fish counts are paused. Showing the last report from Dec 14." (the date of the
  counts beside it; where counts from different days stand together, "Each count here shows its own date.")
- Map pins: the last counts, with the date ("· Dec 14") on the pin; the landing's card shows the counts with the paused line.
- Home's Fish counts card and the Today page's counts box: the last counts, with their date and the paused line.
- Trip Plan's Fish counts row: counts four days old or newer are still used, with the paused line beside them. Older ones are
  not used to pick (as today), and the plan says, without a tap, that the counts are paused and when the last report was.
- With no last counts to show: "Fish counts are paused" in the same places, and no pins.
- No error state, no empty cards, no warning colors beyond the existing "old" date style.

## Tests (written first)

- `tools/test_fishcount_switch.py` (plain Python, gate, args "none"): with the switch off, a run makes zero requests to those
  hosts (the HTTP layer is replaced; any request to them fails the test) and writes the previous counts unchanged with
  `paused: true`; `check.py` accepts it; `--probe` makes no request. With the switch on (and unset), the sites are read as before
  and the file has no `paused`. A paused live copy isn't reused by the 2-hour pace when it's on again.
- `tools/test_fishcount_paused.py` (browser, gate): with paused data, the map pins, the landing card, the Today counts box,
  Home's Fish counts card and Plan's What's biting (recent and old counts) show the last counts with their date and the paused
  line, with no page errors. With unpaused data no paused line shows anywhere.
