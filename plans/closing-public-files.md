# Closing the public data files

Requirement: "Ocean data only for people who paid", part 3 (criteria 17 to 21; Kyle's yes to the plan, Dec 25, 2026). The day is the day the free app ends; it isn't set.
Tools: `tools/private_copy.py` (`pull`, `keep`, `kept`), `tools/sealed.py`, `tools/live_check.py closed`, `pipeline/lanes.py` (`SFC_LIVE_BASE`, `age`), `pipeline/watch.py`
(`SFC_LAST`). Tests: `tools/test_closing.py`, `tools/test_data_watch.py` (K). The rehearsal: `plans/closing-rehearsal.md`, `tools/rehearse_closing.py`. The build files as they would be: `plans/closing-workflows.patch`. Needs part 2 (`plans/private-copy.md`) on and proven first.

State, Dec 26, 2026: the pieces are built and tested with made-up storage. **Nothing calls them.** No workflow or setting is changed, no key exists.

## One switch

The repository variable `SFC_PUBLIC_DATA`: `0` closes the files. Not set, or anything else: public, as today. Closed, a build still makes everything; it saves the data in our private
storage, then publishes the app's address with only what is free for everyone (names, coastline, depth, protected areas, rules) and the time file `data/stamps.json`, which says
when each build ran and holds no ocean data.

In the build files it is always read as `(vars.SFC_PUBLIC_DATA || '1')`. GitHub takes a setting nobody made for nothing at all, and nothing equals `'0'` there (both count as the number 0), so read as it
is, the files would have closed by themselves with the release of step 3. Checked with GitHub's own code for these conditions (`@actions/expressions` 0.3.62); `tools/test_closing.py` H14 keeps it so.

What other jobs add to over time (past days, the accuracy log, kelp) is kept in the private storage too, from the release that has the steps, whenever `SFC_PRIVATE_COPY` is `1`. While the
files are public the branches and the cache go on as now, and a build takes whichever was built last (`private_copy.py later`). After the way back that is the private one, until the branches have caught up.

## Who reads a public copy today, and where each reads next

| Reader | Reads | Closed |
|---|---|---|
| `daily.yml`, job `fresh` | the site's `now.json`, for its age | the public time file (`lanes.py age`) |
| `daily.yml`, the live chart when a build fails | the site's `app.json` | the pulled copy (`SFC_LIVE_BASE`) |
| `check.py`, `bait.py`, `baja.py`, `currents.py`, `forecast_currents.py`, `landings.py`, `now.py`, `storms.py`, `wind.py` | their own last file on the site | the pulled copy |
| `lanes.py carry`, `stamp` | the files a quick or hourly build doesn't make | the pulled copy |
| `daily.yml`: accuracy scores, past days | branches `accuracy-log`, `past-days` | `private_copy.py kept` |
| `daily.yml`: kelp | GitHub's build cache | `private_copy.py kept` |
| `daily.yml`: sea height (new in 0.37.7) | the site's `sea-height.json`, then the build cache | the pulled copy (`SFC_LIVE_BASE`): not written yet |
| `daily.yml`: 20 days with Play (new in 0.37.x) | the site's `temp-loop/carry.zip`, then the build cache | the pulled copy (`SFC_LIVE_BASE`): not written yet; `private_copy.py pull` doesn't bring that pack today, so it changes too |
| `accuracy.yml`: the log, the daily check | the live app | the same app served on that machine, with the pulled copy and the kept past days |
| `past.yml` (off by hand since Dec 24), or what follows it | its own branch | the job is off while closed (it pushes to a public branch); what follows it uses `kept`, then `keep` |
| `kelp.yml` | nothing; keeps its result in the cache | `keep` |
| the build's own caches (`pipeline/in`, `pipeline/buoys`) | the last builds' files | the same caches, sealed |
| `data-timer-check.yml` (`watch.py`; `lanes.py timer-check`) | the site's files | the pulled copy; the time file |
| the outside data timer (`data-timer/`) | `stamps.json` | no change, that file stays |
| `pace.py`, by hand only | the site's `app.json` | no change: it says so and stops |
| `ios.yml`, `web/native.js` | the site's address | the iPhone app is a matter of its own (not in the stores) |

Readers in our private repositories are listed in the paid app's repository, `docs/closing-public-files.md`.

## Who keeps a public copy

| Copy | Who can open it | Closed |
|---|---|---|
| the site | everyone | `sealed.py public` takes the files out before publishing; `live_check.py closed` looks afterwards |
| each build's copy, `github-pages-N` (1 day) | anyone signed in to GitHub | holds only what is published; the data travels sealed |
| the caches `feeds-` (finished wind, wave and count files, 48 days of radar, our own past forecasts), `buoys-` (weeks of readings), `kelp-` | anyone who can open a pull request, by GitHub's own page | the first two go on sealed; kelp isn't cached any more |
| branches `past-days`, `accuracy-log` | everyone | nothing is added any more |
| `past-days-rehearsal` and other one-off build copies (up to 14 days) | anyone signed in to GitHub | no more are made |
| each run's log | everyone | today it names readings (the coolest and warmest spot, the chart's words, storms, buoys against the chart). Closed, what these steps say goes into a sealed file; the public log gets their warnings, each number but dates, times and error codes left out (`sealed.py said`). To be read once in the rehearsal, line by line |

What was public before the day stays public: anyone may have it already. The promise is about that day and later.

## Order of changes, and the way back from each

1. **Merge the pieces** (a normal release). Nothing changes. Back: revert the pull request.
2. **A read-only key** (Kyle): for the same storage, "Object Read only". GitHub environment `private-read`, first the rule that only `main` may use it, then the keys (GitHub makes a named
   environment by itself, with no rule, the first time a run asks for it): `PRIVATE_COPY_URL`, `PRIVATE_READ_KEY_ID`,
   `PRIVATE_READ_SECRET`; the last one also in `private-copy`. Back: delete the key.
3. **The build files** of `plans/closing-workflows.patch`, with the switch not set (a release, with the tests that pin `daily.yml`; the patch goes with it). Back: revert.
4. **Fill what is kept**, weeks before: "Fill the private storage (once, by hand)", with `SFC_PRIVATE_COPY` on: past days, the accuracy log and kelp from today's branches and cache. They stay. It must be done
   before 7: a job that finds nothing kept once the files are closed stops, so that a log is never started again by itself. Back: nothing to undo, nobody reads it yet.
5. **Our hourly backup** reads the private storage first and the site second. Weeks before the day, so that no hour depends on it. Back: take the storage's connection out.
6. **Rehearsal** (criterion 18): `plans/closing-rehearsal.md`. First here, then on GitHub on a branch of its own that publishes nothing, with a storage and keys made for it, then a day with both: storage on,
   files still public. The paid sign-in gets a check of its own: on the real address a test account signs in and sees that hour's data, a signed-out phone doesn't. Back: nothing changed.
7. **The day** (Kyle). Not before the paid app's own gate is ticked, line by line (the paid app's repository, `docs/closing-public-files.md`): a phone with a real pass sees each feed from the private copy, on both of its sites.
   Two more things it waits for, each with an owner: the successor of `past.yml` keeps its days privately and has made one new day by itself (thread "Fill in past catches"; without it the dates after the day never come), and
   the free app's last screen tells people how to take their spots and catches along (the free app's ending). A few days ahead the thread that records the buoy 46054 forecast hears the date: its recorder reads `now.json` first. The free app's own ending goes out first. Nothing is merged that day.
   "Fill the private storage" runs once more, so that nothing kept is behind its branch. Then, with no build running, `SFC_PUBLIC_DATA` = `0` and one full build by hand. Look that it started: GitHub keeps
   one waiting run and drops an older one, so the timer can push it out; then start it again, though any build closes the files. (Turned while a build is on its way, that build isn't published.)
   **From then on no run from before that day is started again** ("Re-run"): one from before step 3 has none of these steps and would put the files back. The paid files, `now.json` among them, are then gone from the address (a 404), never left up unchanged or in a new form. `live_check.py closed` must pass. The plain address can still give an old copy for about 10 minutes (GitHub Pages lets copies live that long). When that build and the next
   have kept their caches sealed, the old `feeds-`, `buoys-` and `kelp-` are deleted (not before: 20 days of our own forecasts can't be fetched again). A phone without an account looks at the old address, and the paid app is opened. Back: below.
8. **30 days later**: remove the branches or leave them (Kyle). Back: a private copy of both is kept first.

**The way back repairs the free app and our jobs, not the paid app.** Once real money is taken, the paid app never reads the public files again. When it has no data, the repairs are in its own repository, same page.

**The way back on the day (criterion 21):** set `SFC_PUBLIC_DATA` to anything but `0` and start one full build by hand. A full build publishes in under an hour when no test gate runs with it; a merge's own run, with the gate, can take 90 minutes and holds the others up, so nothing is
merged then, and one on its way is cancelled first. That first
build, and any before it, falls back on the private copy, because the site has no `app.json` yet. Past days, the accuracy log and kelp come from the private storage until their branches have
caught up. If the old `feeds-` and `buoys-` caches are still there (step 7 not finished), delete them first: they are older than the sealed ones.

## Rules the pieces keep

- A build made while the files were open is never published once they are closed, also when only its last job is started again. Closed without `SFC_PRIVATE_COPY` = `1`, a build stops: its data would be saved nowhere.
- A run of the accuracy log whose private save failed isn't lost: after the way back, the two logs are joined by the runs' times.
- While the files are open, a storage that is out or a missing key turns no run red but the watcher's; closed, a log or kelp that isn't kept does.
- The deploy doesn't wait for the private save, so a storage that is out never makes builds repeat (each one asks NOAA again). When builds ran is read from the public time file, also then, so
  the timer doesn't start the full build again and again; what wasn't saved comes with the next one (hourly files within the hour, the chart within 3 hours). Two failed saves in a row: `watch.py` says so. It also looks at
  the copy's own age, from 3 hours on while builds go on (by the public time file), because a save that was skipped or cut off isn't a failed one. How old each feed in it is, is judged one by one, as on the site today.
- Past days, kelp or accuracy scores that a build couldn't read (the storage refused for a moment): the save goes on with the last ones (`private_copy.py save --carry`), says so in the log and in the list (`carried`). When the last list can't be
  read either, nothing is saved, so the last whole copy stays. After a day of it the watcher ends red.
- The key that may write is only on a machine where nothing is installed. The machine that builds has the read-only key, in three steps, two of them before anything is installed.
- A copy is whole (every fingerprint checked) or isn't used. An old copy never passes for the last one.
- A file nobody has decided on isn't published.
- What is kept never loses a file or a line of a log, isn't replaced by a file that isn't whole, and two jobs at once can't undo each other (the storage itself refuses the later one).

## Not proven yet

- Nothing ran on GitHub or against real storage. Every step of the planned build files ran here, with stand-ins for both and made-up maps (`plans/closing-rehearsal.md`); the main work of `wind.py`,
  `currents.py` and `baja.py` didn't, because their sources refuse there.
- `live_check.py closed` looks at every data file, the lists of the folders of maps (`tools/sealed.py`, FOLDERS) and the list of past days. It can't list kelp squares: `sealed.py public` takes that folder out, and `kelp.json`, which names them, is looked at.
- A package installed for the build could, if it were hostile, read the read-only key when the data is sealed: it could read the paid data, never change it.
- "Under an hour" for the way back is worked out from today's build times, not measured: the rehearsal on GitHub measures it.
- The accuracy check reads the app on GitHub's machine instead of signing in to the paid app with a test account, as the requirement has it. No password then sits on GitHub; it doesn't
  test the paid app's sign-in. That is a change to the requirement and is asked separately.
- If GitHub says its free builds can't serve a paid service, building in a private repository closes build copies, caches, logs and branches at once, for money. Most of this then isn't needed.
