# Telling Kyle when ocean data stops

Requirement: the spec, "Tell Kyle when ocean data stops: the requirement" (Dec 23, 2026). Code: `pipeline/watch.py`, run by
`.github/workflows/data-timer-check.yml` only while the repository variable `SFC_DATA_ALERTS` is `1`. Off by default.

## What already warned us before this

| What | Who hears | What it misses |
| --- | --- | --- |
| The app's Heads up lines (`pipeline/heads.py`) and "old" marks | the person using the app | nobody is told, so someone has to look |
| A failed data build or deploy | GitHub emails Kyle | a source that stops: the build carries on with the last good copy and passes |
| The timer check, every 3 hours | GitHub emails Kyle | everything but the timer. It also speaks when a long release holds the builds back (three times on Dec 21 and 22) |
| The accuracy log, every 3 hours | GitHub emails Kyle | it scores what the app says, not whether a source is late |
| The past-day files, daily | GitHub emails Kyle | only the Log book's past days |

## Replayed over real builds

The finished check, run over the 595 data builds and the accuracy log from Dec 13 to 23, 2026, sends 4 messages about new problems (times are the first look; the
message goes out 75 minutes later):

- Dec 13, 2:40 PM: both radar grids (they were up to 41 hours behind on Dec 14)
- Dec 18, 2:20 AM: both radar grids. The 6 km one was 45 hours behind by Dec 20, then left the map until Dec 22
- Dec 22, 11:29 AM: the sharp temperature map (24 hours into NOAA's outage, before NASA's copy was switched on)
- Dec 22, 8:28 PM: water color from Sentinel-3 (still out on Dec 23)

Storms, bait, fish counts, Baja, kelp and the ocean model aren't in those records, so their limits come from the build's own rules, not a replay.

## Each source: when it speaks, when people lose it, what to do

These are the words in `watch.py`; change them there first.

| Source | Speaks after | People lose it at | What people see at first | What to do |
| --- | --- | --- | --- | --- |
| The app's data updates | 5 hours | no set time | Every reading in the app is as old as this, and is getting older. The app marks old readings. | Tell Claude today: "the site stopped updating". The place to look is GitHub, Actions, "Daily data and deploy". |
| The timer that starts data builds | 4 hours | no set time | Little or nothing. GitHub's own slower timer keeps the data building. | If a new app version has been going out for hours, this can be that, and it passes. Otherwise its GitHub key may have expired. The steps for a new one are in data-timer/README.md, under "Switching it on". Never paste the key in a chat. |
| The build's list of satellite downloads | 9 hours | no set time | Probably nothing. The app's Heads up lines about old satellite maps may be missing or out of date. | Tell Claude this week: "status.json isn't being written". |
| The temperature chart | 9 hours | no set time | The last good chart, with a line saying a new one couldn't be built. | Tell Claude today: "the temperature chart isn't building". This one is usually ours to fix, not NOAA's. |
| The sharp temperature map | 24 hours | 72 hours | The last good copy, with its date and a line saying so. | Nothing today. NOAA's outages have usually ended by themselves. If this is still open the day before that date, ask Claude to check whether NOAA moved the file and why NASA's copy didn't stand in. |
| NASA's gap-free temperature map | 24 hours | 72 hours | The last good copy, with a line saying so. | Nothing today. If this is still open the day before that date, ask Claude for another source for it. The chart can't do without it. |
| The buoys that tune the temperature chart | 6 hours | 24 hours | A chart tuned to older buoy readings, with a line saying so. | Tell Claude today: "the chart's buoys stopped". Two NOAA servers have them, so both are out or something changed. |
| The water color map (Sentinel-3) | 24 hours | 72 hours | The last good copy, with a line saying so. | Nothing today. If this is still open after that date, ask Claude to check whether NOAA moved the files. An email to NOAA's help desk needs your yes. |
| Radar currents near San Diego (2 km) | 12 hours | 48 hours | The last measured currents, marked old. | Nothing today. If this is still open a day from now, ask Claude to check NOAA's two copies of the radar. |
| Radar currents offshore (6 km) | 12 hours | 48 hours | The last measured currents, marked old. | Nothing today. If this is still open a day from now, ask Claude to check NOAA's two copies of the radar. |
| NOAA's ocean model currents | 54 hours | no set time | An older model run for currents past the radar and below the surface. | Nothing today. If this is still open two days from now, ask Claude to check NOAA's model page. |
| The current forecast | 12 hours | 40 hours | The last forecast, which gets less useful each hour. | Tell Claude today: "the current forecast stopped, and it isn't only the radar". That points at our own build. |
| The wind and seas forecast | 12 hours | 30 hours | The last good forecast, with a line saying when it's from. | Tell Claude today: "the wind forecast stopped". People plan trips on this one. |
| The buoy and shore readings | 6 hours | 12 hours | Older readings, each with its time. | Tell Claude today: "the buoy readings stopped". |
| The hurricane check | 6 hours | 12 hours | The last storm list. | Tell Claude today: "the hurricane check stopped". Between June and November, treat it as urgent. |
| The bait report | 24 hours | 168 hours | The last bait report, with its date. | Nothing today. If this is still open in two days, ask Claude to check whether the bait site changed its page. |
| The landings' fish counts | 24 hours | 168 hours | The last fish counts, each with its date. | Nothing today. If this is still open in two days, ask Claude to check whether the count sites changed their pages or refuse our build. |
| The Baja temperature map | 72 hours | no set time | An older map south of Ensenada, with its date. | Nothing today. The map comes from NASA, or from NOAA's stand-in. If this is still open in two days, ask Claude to check both. |
| This season's kelp map | 240 hours | no set time | Kelp as it was seen in the last weekly build. | Nothing urgent. Ask Claude to run "Kelp canopy (weekly)" again. |
| The paid app's private copy of the data | 3 hours while builds go on, or 2 saves in a row that failed | no set time | In the free app, nothing changes. The paid app shows the last copy that was saved, with its real times. | Tell Claude today: "the private copy isn't being saved". If its storage key was changed or deleted in Cloudflare, it needs a new one (plans/private-copy.md). Never paste the key in a chat. |

It also speaks when:

- a satellite map downloads but holds nothing newer than 84 hours (temperatures) or 120 hours (water color)
- neither fish count site could be read (each is marked `stale` in `landings.json`) for more than 24 hours past the newest day with counts. Added Dec 27,
  2026: both sites had refused the build since the evening before, and nothing would have been said, because each build writes the file anew with the last counts in it
- the fish count sites answer but the newest counts are over 96 hours past their day (boats can stay in for days in winter wind)
- fewer than 5 stations have waves, wind or water temperature from the last 6 hours (about 20 have each on an ordinary day)
- a source is missing from the app's files altogether

**A second look first.** Nothing is said about a new problem until it is still there 75 minutes later, in the same run, so one failed build
(the ocean model failed in 3 of 273) says nothing. A source that is missing also needs a newer build to have tried it: the check looks up
to 3 times, 75 minutes apart, then leaves it for the next check.

**One cause, one message.** The site, the chart's inputs and the radar don't set off the sources that follow from them. A message that few buoys report
is followed by one more if they all stop.

**Paused on purpose is not stopped.** While the fish counts are paused (`SFC_FISH_COUNTS` is `0`), nothing is said about them. A message
already open about them stays open until the counts are back and have worked for 24 hours; close it by hand to be done with it.

## Turning it on

1. Repository variable `SFC_DATA_ALERTS` = `1` (Settings, Secrets and variables, Actions, Variables). It needs Kyle's yes. Undo: `0`.
2. Actions, "Outside data timer check", Run workflow, with "Send the test message" ticked: one issue opens and closes a minute later.
   Two emails should reach Kyle. This has not been tried: only GitHub's emails about failed runs have been seen to arrive.
3. If no email arrives: GitHub, Settings, Notifications, "Participating, @mentions and custom", with Email on. Or set the variable back to `0`.

## Limits

- The issues are public, like the repository. They hold only times from the app's public data files and the words above.
- It runs on GitHub, about every 3 hours (up to 3.7 hours apart in December). If GitHub Actions itself is down, nothing is sent.
- If GitHub refuses the message, the run fails when the problem starts and once or twice a day after that, and GitHub's own email about it goes out.
- Fish counts: both sites must fail at two reads, about 2 hours apart. If no boat fished for a whole day before that, the message can go out within hours of the first failure.
  Otherwise it takes 1 to 2 days, since it counts from the end of the newest day with counts.
- Fish counts paused for over 10 days, then switched on while both sites refuse: the publish check (`pipeline/check.py`) puts the paused copy back, so the app goes on
  saying "paused" and nothing is said here. Known, not fixed: it needs a change to the publish check.
- Paused with no counts to carry, and our own site failing to give the file at two looks: it could say the counts are missing.
- It reads its newest 100 issues. After 100 newer ones by GitHub Actions it could repeat a message. Nothing else here writes issues.
- Not watched: a kelp file or the deeper ocean model currents going missing while the rest is fine, one of the two fish count sites stopping while the other works, live weather warnings and tides (each phone asks for those itself), the Navy's Baja currents, wave period and direction on their
  own, NOAA-20, NOAA-21 and Aqua water color (they fill in for Sentinel-3), and whether NASA's stand-in for the sharp map is ready.
- While NASA's copy stands in for the sharp map, nothing is said: people see the same map.
