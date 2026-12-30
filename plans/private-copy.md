# The paid app's private copy of the hourly data

Requirement: "Ocean data only for people who paid", part 2 (criteria 12 to 16; Kyle's yes, Dec 25, 2026). Tool: `tools/private_copy.py`.
Message when it stops: `pipeline/watch.py`, source "copy". The reading side is the paid app's server, in its own repository.

State: built and tested here with made-up storage. **Not connected**: nothing runs it, there is no storage and no key.

## How it works

- After a build has passed the checks that guard the free app's own files, a job of its own takes the finished site's data files, checks them again
  (the byte counts the build wrote down, readable JSON, unbroken past days and pictures) and saves them in private storage.
- Every file goes in under its fingerprint. The one file that says which files make up the present build is replaced last, in one step, after the
  storage itself has confirmed every checksum. A save that breaks off anywhere leaves the last whole copy in use.
- An older build never replaces a newer one. Files no longer named by this list or the one before go once they're 3 hours old.
- It asks nothing of NOAA, NASA or anyone else, and nothing of our own site.
- Past days, kelp and the accuracy scores come to a build from a branch or a cache that it may fail to read for an hour. The free app then goes without; the private copy goes on with the last ones (`--carry`), and its list says since when.
  To take one of the three out of the app on purpose, take its name out of `--carry` in the same change; else the last one stays.
- The free app doesn't depend on it: a failed save changes nothing there. One that hangs is cut off within 15 minutes; until then the next build waits (builds go one at a time).

## Connecting it (changes for the release, two of them in workflows)

One ready patch was made and tested on Dec 28 on this branch joined with the paid app's connection points (0733d13a): the project's folder
`one-app/handover/private-copy-release.patch`. Since then 0.37.8 was joined in here (Dec 30), so the patch is made again before the release. What it holds:

1. `daily.yml`: the job in `plans/private-copy-job.yml`, just before `deploy:`.
2. `daily.yml`, build job: `if: steps.pages.outputs.on == 'true'` goes out of the step with `id: manifest` and of the `actions/upload-pages-artifact`
   step. Without this, closing the free app's site would also stop the private copy. The deploy job still asks for `pages == 'true'`.
3. `data-timer-check.yml`, job `watch`: `actions: read` under its permissions, to see whether the last saves worked, and
   `SFC_PRIVATE_COPY: ${{ vars.SFC_PRIVATE_COPY }}` beside `CMD`: while saving is on and the builds can't be read, the check ends red once a day.
4. `tools/suites.json`: `test_private_copy.py` and `test_closing.py` in the gate list. A test file in no list stops the whole run.
5. `tools/test_gated_commit.py` pins the workflow word for word in two places, and `tools/test_polite_fetch.py` the list of jobs. They change with it, staying exact.
6. Done on this branch, Dec 30: `pipeline/tides.py` takes its last copy from `lanes.live_base()`, like every other script, and `tools/test_closing.py` looks at it too.
7. Done on this branch, Dec 30: the files 0.37.x added are saved too (`tools/private_copy.py`, NAMES): the 20 days with Play and the build's own pack of them
   (`data/temp-loop/`), the finer grids (`data/fine/`), a satellite pass and sea height. `tools/sealed.py` counts them as closed after the free app's last day.
   A new kind of folder in `data/` needs its name here, in `tools/sealed.py`, and in the paid server's list.

`plans/closing-workflows.patch` no longer fits the build files (0.36.86 and the connection points changed them). It is for the free app's last day only: write it anew once both releases are in main.

## Switching it on (Kyle)

1. Cloudflare: a storage (R2 bucket) named `saltwater-ocean-data`, jurisdiction United States (it can't be changed later), with no public address: no r2.dev address, no domain of its own.
2. Cloudflare: an R2 key for that one storage only, "Object Read & Write".
3. GitHub, this repository, Settings, Environments: `private-copy`, "Deployment branches": only `main`. In it, three secrets: `PRIVATE_COPY_URL`
   (`https://<account>.us.r2.cloudflarestorage.com/saltwater-ocean-data`), `PRIVATE_COPY_KEY_ID`, `PRIVATE_COPY_SECRET`. Never in a chat.
4. The repository variable `SFC_PRIVATE_COPY` = `1`. Undo: `0`. The storage then keeps its last copy, and `watch.py` stops looking at the saves (a message already open is closed by hand).
   The environment gets no "Required reviewers" and no "Wait timer": every build after it would wait for them.

## Before anyone is charged

- 7 days of saves. Each run's log ends with what the last 7 days were like: how many saves, and the longest time between two. Over 2 hours is named;
  then look whether the free app's data was newer in between.
- One failure on purpose (an address that ends in `-wrong`, until the message arrives), then the right address again. The 7 days count from there.

## Limits

- While the free app is open, its public files hold the same data. Part 3 closes them.
- When the free app's site is off, builds started by the outside timer stop (they take the rest of the data from that site); GitHub's own timer still
  starts full builds. Part 3 moves those reads to the private copy.
- `watch.py` looks back a few hours of builds, and says so when two tries in a row have failed or the last good save is over 3 hours old while builds go on. Were no save at all in the last 40 builds, that way would see nothing: with the read-only
  key (step 2 of `plans/closing-public-files.md`, best made together with this one) it asks the storage itself, `python3 tools/private_copy.py pull FOLDER --only stamps`, and needs no list of builds.
