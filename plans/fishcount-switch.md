# Fish counts switch (Dec 15)

Kyle's request: one switch to pause the automated reading of sportboat fish counts (Sportfishing Report / Fish Reports
Network) for the beta and the paid app. Off: no requests to those sites; the app keeps the last counts with their date and
says they're paused, with no errors. Ready before the paid launch in case the data license isn't signed. **On for now.**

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

Why one place covers both apps: the beta site, the iPhone app and the paid app all show counts from the one file this
pipeline publishes (`data/landings.json` on the live site), and only this pipeline reads the count sites. The paid app (repo
`scb`, checked at `origin/main` v0.12.2) does not show fish counts yet and has no code
that reads those sites; its data comes from this site (`src/config.ts`, `LIVE_BASE`). When it adds counts it should read
`data/landings.json` from this site and honor its `paused` flag, so this switch covers it too.

## What "off" does

- `landings.py` makes no request to either site (not even robots.txt), including `--probe`.
- It takes the last published `landings.json` from our live site and publishes it again unchanged (same counts, same dates,
  same `built` time), with `"paused": true` added. Our own site is tried three
  times, and each paused run keeps a copy in the actions cache for a run that can't reach it. With neither, an empty file marked paused goes out, so the app says the counts are paused and not that they
  didn't load.
- `check.py` doesn't reject a paused file for being old (its "newest count" and "built" age limits are for a running feed).
  Without this, a pause longer than 3 hours would drop the counts from the site.
- Turning it back on: the next run reads the sites as before (a paused copy is never reused by the 2-hour pace). The day the pause began
  and the day before it are read again, since they may be half counted. If the sites can't be read on that first run, a pause
  shorter than 3 hours just ends; after a longer one the paused copy and its line stay until the first good read, because
  check.py refuses counts that old from a running feed.
- A phone still holding an app from before this release shows the last counts with their date but no paused line.

What the app shows when paused, everywhere counts show:

- One line: "Fish counts are paused. Showing the last report from Dec 14." (the newest count's date).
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
