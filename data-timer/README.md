# The outside data timer (saltwater-dashboard-data-timer)

GitHub's own timer starts the data build about once an hour by day and every 1.5 to 2 hours at night (counted Dec 12 to 13, 2026:
13 starts of about 111 firings). This small Cloudflare Worker wakes every 10 minutes, works out what is due, and starts the
"Daily data and deploy" workflow with one lane. It keeps nothing of its own: each time it reads what the live site has, decides,
and logs one line.

| Lane | Rebuilds | Due when |
|---|---|---|
| quick | buoys and shore stations | the last build started 18 minutes ago or more (every 20 minutes) |
| hourly | quick, plus radar currents, the ocean model, wind and seas, the current forecast, hurricanes, bait and fish counts | the last hourly or full build started 58 minutes ago or more |
| full | everything, the satellite chart and Baja included | the last full build started 178 minutes ago or more (every 3 hours) |

A bigger lane includes the smaller ones, so the one lane sent always carries everything due. The build takes what its lane doesn't
rebuild from the live site, exactly as it is there (pipeline/lanes.py), and every build publishes data/stamps.json, which is what
the timer reads next time.

## What it asks, and how often

Each tick: the stamp file from our own site (1 request); GitHub's list of runs, only when something is due (1); one dispatch when it
starts a build (1). At most 3 requests a tick. A day: 144 stamp reads and at most 288 GitHub calls (the token allows 5,000 an hour).

It asks NOAA and NASA for nothing. Until Dec 25, 2026 it asked coastwatch.noaa.gov and coastwatch.pfeg.noaa.gov for a dataset
listing at :00 and :30 (up to 48 a day each) and started a full build early when a newer satellite day was posted. Both listings are
under paths those servers' robots.txt bars to programs, so they were removed. The price: a new satellite day can reach the site up to
about 2 hours later than before, at the next 3-hour full build.

## Safety nets

- No token (GITHUB_DISPATCH_TOKEN not set): a dry run. Every line starts "dry run:" and says what it would start; GitHub isn't called.
- A build already queued or running: it waits for the next tick (GitHub keeps only one waiting run and would drop the older one).
- GitHub refuses the token (expired, revoked, wrong permission), rate-limits or errors: one line saying so, nothing started, the
  next tick decides again. GitHub's own timer keeps building meanwhile. The guard (.github/workflows/data-timer-check.yml, every 3
  hours) turns red, and GitHub emails Kyle, when the timer hasn't started a build that published for 2 hours.
- The stamp file missing or unreadable: a full build only at the :00 tick (at most 24 a day, the old pace).

## Deploy (Cloudflare, free plan)

- Script name saltwater-dashboard-data-timer; folder data-timer/ (wrangler.toml); main src/index.js; no bindings; no public address
  (workers_dev = false); one cron trigger, `*/10 * * * *` (UTC); compatibility date 2025-11-01; Workers Logs on.
- `cd data-timer && npx wrangler@4.172.1 deploy`, then `npx wrangler@4.172.1 tail saltwater-dashboard-data-timer` (or the
  dashboard's Logs): one line every 10 minutes, starting "dry run:".
- Tests: `node --test test/*.test.js` here; tools/test_data_timer.py runs them in the repository's test gate too.

## Switching it on (Kyle; never paste the token in a chat)

When: after two days of dry run, and after the ocean model cache change (until then each hourly build downloads the model again,
and all NOAA requests would come to about 7% more than today instead of about 43% fewer; estimated before the NOAA listings were removed).

1. On GitHub: your picture > Settings > Developer settings > Personal access tokens > Fine-grained tokens > Generate new token.
   Name it saltwater-dashboard-data-timer, expiration 90 days, resource owner kylenelson-Git, "Only select repositories":
   socal-fish-charts. Under Repository permissions set Actions to "Read and write" and nothing else. Generate, and copy it.
2. In Cloudflare: Workers & Pages > saltwater-dashboard-data-timer > Settings > Variables and secrets > Add. Type Secret, name
   GITHUB_DISPATCH_TOKEN, paste the token as the value, Deploy.
3. Within 20 minutes GitHub's Actions page shows a "Daily data and deploy" run started by workflow_dispatch, and the Worker's log
   says "started quick" (or "waiting" or "nothing due"). If it says "GitHub refused the token", make the token again (step 1).
4. Then the switch-on commit: daily.yml's timer goes to once an hour (the backup) and pipeline/lanes.py TIMER_ON to True (the guard
   then also speaks up if the timer never starts). It needs your yes, like any merge.
5. Every 90 days GitHub emails before the token expires: regenerate it and paste the new value into the same secret.

Cost: $0. One of the free plan's 5 cron triggers, 144 of 100,000 daily invocations, at most 3 of 50 outside requests a run, a few
milliseconds of the 10 ms of computer time a run. GitHub Actions runners are free for a public repository.
