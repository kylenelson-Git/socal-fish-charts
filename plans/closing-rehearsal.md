# The rehearsal of the day the public files close, and of the way back

Requirement: "Ocean data only for people who paid", part 3, criteria 18, 19 and 21. The plan it rehearses is `plans/closing-public-files.md`; the build files as they would be are
`plans/closing-workflows.patch` (not applied). There are three rehearsals, each nearer to the real thing. Only the first has run.

| | Where | What is real | What isn't |
|---|---|---|---|
| 1. Here | one machine, no account | every step of the planned build files, in GitHub's order, with GitHub's conditions, caches, build copies, branches and logs; the whole chart; the app opening in a browser | the maps are made up; GitHub and the storage are stand-ins; all other sources refuse |
| 2. On GitHub, publishing nowhere | the branch `rehearsal/closing` of this repository | GitHub's machines, caches and logs; Cloudflare's storage; the last ordinary build's maps | nothing is deployed; the other sources refuse, so wind, currents and counts go on with their last copies |
| 3. A day with both | the live app, files still public | everything, with the private storage switched on | the files don't close |

## 1. Here: `python3 tools/rehearse_closing.py`

About 15 minutes and 2 GB of disk; one at a time on a machine (the build files use fixed folders in `/tmp`). It applies the patch to a copy of the repository and runs the build files' own steps. Nothing outside the machine is asked: a proxy knows one address, a copy of the public
site, and refuses and lists all others. Scenes, in order:

| Scene | What happens | A pass is |
|---|---|---|
| off (A) | today's build files and the planned ones side by side, nothing switched on | the same steps run, the same files are published, nothing goes to the private storage |
| open (O) | private storage on, files public; the storage is filled once | all as today, and each build, the past days, the accuracy log and kelp are kept privately too |
| github (G) | rehearsal 2's own build file | it starts by hand only, can't deploy, write to the repository or reach any key but the rehearsal's; its four runs pass |
| day (D) | the switch is turned while a build is on its way; a small build comes first; then the full one by hand; the refused run is started again | the build on its way isn't published, nor when started again; from the first build that starts closed: no paid file on the site, in a build copy, in a cache or on a branch, and in a log no line but the ones the tool names one by one; a new chart, privately, with past days, scores and kelp; the app opens |
| closed (C) | hourly and quick builds, kelp, the accuracy log, the watcher | the same, and what a build doesn't make is carried on from the private copy |
| trouble (T) | the satellite maps can't be had; the storage is out; reading works and saving doesn't; the saving job alone is run again; GitHub has deleted every cache; what is kept can't be read for one build; closed without the private storage on | the last good chart, past days, scores and kelp go on, nothing paid gets out, the last private copy stays whole, the next build catches up |
| back (B) | the switch is taken away; a quick build, a full one, the accuracy log | every paid file is public again, none older than on the closed days, and the log's branch catches up, a run that was on the branch alone included |

## 2. On GitHub

`python3 tools/rehearse_closing.py branch FOLDER` writes the one build file for it, in place of "Fill the private storage" on that branch, and takes the others out. Not in `daily.yml`'s place: the outside data
timer starts nothing while any run of that file, on any branch, is on its way. Its steps are the planned ones with these differences: closed is written in, not read from the repository's variable; the
keys come from environments of the rehearsal's own, and no other secret is named; there is no timer and no deploy; a small proxy refuses every address but GitHub, the package sites and the storage, the public site and
all data sources among them; the satellite maps are the last ordinary build's, from GitHub's cache. A job at the end looks at what would have been published.

It needs the release with the planned build files on `main` first (step 4 of the plan), so that what is rehearsed is what will run.

Runs, all by hand on the branch, about an hour in all with nobody waiting:
1. `what` = `fill`: past days, the accuracy log and kelp from their branches and cache, and the public files once from our own site.
2. `build`, `full`. 3. `build`, `quick`. 4. `build`, `full`, with `maps` = `none`. 5. `accuracy` (without its daily check, which compares with outside sources).

A pass is all of these:
- Every run is green, and its list of refused addresses names no address that a step couldn't do without.
- The job "look" finds no paid file. The build copy `github-pages-N` is downloaded and opened by hand once: the same.
- All five logs are read line by line, signed out, for a temperature, a current, a count or a key. There is none.
- The rehearsal's storage holds each build whole within 2 hours of its start: its time is that build's, run 4 has run 2's chart, and nothing kept has fewer files or lines than before.
- The caches made on the branch are all `sealed-`. The public site, the branches `past-days` and `accuracy-log` and the real storage have not changed.
- How long run 2 took from start to its last job is written down. The way back is the same full build plus the deploy, about 2 minutes; the two together must stay well under an hour (criterion 21).

One thing stops it at once: a paid reading in a log or a build copy. While the free app is up that gives away nothing new, which is why it is rehearsed before the day.

### What Kyle approves for it

1. A storage of its own in Cloudflare, `saltwater-closing-rehearsal`, with two keys that open only it: one that reads, one that reads and writes. Free at this size.
2. Two GitHub environments, `rehearsal-read` and `rehearsal-copy`, that only the branch `rehearsal/closing` may use, with those keys. Kyle puts them in; about 15 minutes with the steps written out.
3. The five runs on that branch. They ask no data source anything.
4. Afterwards: the storage, both keys, both environments and the branch are deleted.

## 3. A day with both

After 2 has passed: `SFC_PRIVATE_COPY` = `1` on the live app, files still public, as part 2 asks for anyway (7 days of saves before anyone is charged). A pass: the seven days part 2 asks for, our hourly
backup reading the private storage with no hour missed, `Fill the private storage` run once, and the accuracy log's branch and private copy the same.

## Separate, before the day

The paid sign-in is not in any of these. It gets a check of its own (criterion 22 as suggested): on the real address a test account signs in and sees that hour's data, and a signed-out phone doesn't.

## Not covered by any rehearsal

- The main work of `wind.py`, `currents.py` and `baja.py` in closed form: their sources refuse in 1 and 2. In 3 they run for real, open. Closed changes only where their last copy is read and where their
  words go; `tools/test_closing.py` covers that.
- The real switch, and the real deploy after it. The day has its own checks (`live_check.py closed`, a phone, the paid app), and the way back.
- How the app looks at the old address once the data is gone: that is the free app's own ending, another job.
- Whether a GitHub job, or a job started again, sees a variable that changed after its run started. The plan doesn't lean on it: no build is running when the switch is turned, and no run from before that is started again.
- The switch not set, on GitHub: rehearsal 2 has closed written in. Rehearsal 1 reads a missing setting by GitHub's own rule (every condition of the planned files was compared with GitHub's code for them, 111 of them, Dec 26), and
  the first build after step 3 of the plan is looked at: `Closed, but no private storage to save in` must be skipped, and the paid files still be there.
- A merge's own run with the test gate in it. Nothing is merged on the day.

## Last runs of rehearsal 1

Dec 27, 2026 (Pacific): all seven scenes in one run, all passed, with the saves that carry the last past days, kelp and scores and with the watcher that looks at the copy's own age. One small change to `watch.py` came
after it (closed, storage unreadable and two failed saves: it names the copy, not the site); `tools/test_data_watch.py` covers that. The whole is run once more when the patch is applied for real.
