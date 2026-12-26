# Closing the public data files

Requirement: "Ocean data only for people who paid", part 3 (criteria 17 to 21; Kyle's yes to the plan, Dec 25, 2026). The day is the day the free app ends; it isn't set.
Tools: `tools/private_copy.py` (`pull`, `keep`, `kept`), `tools/sealed.py`, `tools/live_check.py closed`, `pipeline/lanes.py` (`SFC_LIVE_BASE`, `age`), `pipeline/watch.py`
(`SFC_LAST`). Tests: `tools/test_closing.py`, `tools/test_data_watch.py` (K). Planned steps: `plans/closing-jobs.yml`. Needs part 2 (`plans/private-copy.md`) on and proven first.

State, Dec 26, 2026: the pieces are built and tested with made-up storage. **Nothing calls them.** No workflow or setting is changed, no key exists.

## One switch

The repository variable `SFC_PUBLIC_DATA`: `0` closes the files. Not set, or anything else: public, as today. Closed, a build still makes everything; it saves the data in our private
storage, then publishes the app's address with only what is free for everyone (names, coastline, depth, protected areas, rules) and the time file `data/stamps.json`, which says
when each build ran and holds no ocean data.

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
| `accuracy.yml`: the log, the daily check | the live app | the same app served on that machine, with the pulled copy and the kept past days |
| `past.yml` (off by hand since Dec 24), or what follows it | its own branch | `kept`, then `keep` |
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
| each run's log | everyone | today it names readings (the coolest and warmest spot, the chart's words, storms, buoys against the chart). Closed, what these steps say goes into a sealed file; the public log gets their warnings (`sealed.py said`). To be read once in the rehearsal, line by line |

What was public before the day stays public: anyone may have it already. The promise is about that day and later.

## Order of changes, and the way back from each

1. **Merge the pieces** (a normal release). Nothing changes. Back: revert the pull request.
2. **A read-only key** (Kyle): for the same storage, "Object Read only". GitHub environment `private-read`, only `main`: `PRIVATE_COPY_URL`, `PRIVATE_READ_KEY_ID`,
   `PRIVATE_READ_SECRET`; the last one also in `private-copy`. Back: delete the key.
3. **Fill what is kept**, weeks before: past days, the accuracy log and kelp, once each, by a run that reads today's branches and cache and calls `keep`: from the past-days branch the
   folder `past`, from the accuracy-log branch the folder `accuracy` (not its README or `.git`: refused), kelp as `data/kelp.json` and `tiles/kelp`. The branches stay. It must be done before 7: a job
   that finds nothing kept once the files are closed stops, so that a log is never started again by itself. Back: nothing to undo, nobody reads it yet.
4. **The workflow steps** of `plans/closing-jobs.yml`, with the switch not set (a release, with the tests that pin `daily.yml`). Back: revert.
5. **Our hourly backup** reads the private storage first and the site second. Weeks before the day, so that no hour depends on it. Back: take the storage's connection out.
6. **Rehearsal** (criterion 18): a full build on a branch of its own, closed, publishing nowhere, with a storage and a read-only key made for it (the real environment lets only `main` in): recorded inputs, the public address unreachable, one source failing. Its log and its build
   copy are read for anything paid. Then a day with both: closed steps running, files still public. Back: nothing changed.
7. **The day** (Kyle): the free app's own ending goes out first, then `SFC_PUBLIC_DATA` = `0`, then one full build by hand. `live_check.py closed` must pass. When that build and the next
   have kept their caches sealed, the old `feeds-`, `buoys-` and `kelp-` are deleted (not before: 20 days of our own forecasts can't be fetched again). A phone without an account looks at the old address, and the paid app is opened. Back: below.
8. **30 days later**: remove the branches or leave them (Kyle). Back: a private copy of both is kept first.

**The way back on the day (criterion 21):** set `SFC_PUBLIC_DATA` to anything but `0` and start one full build by hand. A full build publishes in under an hour when no test gate runs with it. That first
build, and any before it, falls back on the private copy, because the site has no `app.json` yet. Past days, the accuracy log and kelp come from the private storage until their branches have
caught up. If the old `feeds-` and `buoys-` caches are still there (step 7 not finished), delete them first: they are older than the sealed ones.

## Rules the pieces keep

- The deploy doesn't wait for the private save, so a storage that is out never makes builds repeat (each one asks NOAA again). When builds ran is read from the public time file, also then, so
  the timer doesn't start the full build again and again; what wasn't saved comes with the next one (hourly files within the hour, the chart within 3 hours). Two failed saves in a row: `watch.py` says so.
- The key that may write is only on a machine where nothing is installed. The machine that builds has the read-only key, in three steps, two of them before anything is installed.
- A copy is whole (every fingerprint checked) or isn't used. An old copy never passes for the last one.
- A file nobody has decided on isn't published.
- What is kept never loses a file or a line of a log, isn't replaced by a file that isn't whole, and two jobs at once can't undo each other (the storage itself refuses the later one).

## Not proven yet

- Nothing ran on GitHub or against real storage. A full build with recorded satellite inputs is step 6: the tests here run
  five scripts with their source refusing, both small builds, the publish checks and the time file, not the main work of `wind.py`, `currents.py` or `baja.py`.
- `live_check.py closed` looks at every data file and the list of past days. It can't list kelp squares: `sealed.py public` takes that folder out, and `kelp.json`, which names them, is looked at.
- A package installed for the build could, if it were hostile, read the read-only key when the data is sealed: it could read the paid data, never change it.
- "Under an hour" for the way back is worked out from today's build times, not measured.
- The accuracy check reads the app on GitHub's machine instead of signing in to the paid app with a test account, as the requirement has it. No password then sits on GitHub; it doesn't
  test the paid app's sign-in. That is a change to the requirement and is asked separately.
- If GitHub says its free builds can't serve a paid service, building in a private repository closes build copies, caches, logs and branches at once, for money. Most of this then isn't needed.
