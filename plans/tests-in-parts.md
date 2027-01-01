# The tests on several machines at once: the requirement (Dec 25, 2026)

**Job.** Kyle: "Anything we can do to make GitHub faster without sacrificing quality". A release waits for GitHub's Tests run twice in a
row (the branch, then main), 63 to 75 minutes each on Dec 25: 133 files, 186 to 217 minutes of testing, three at a time on one machine.

**What changes.** Tests (`tests.yml`) runs the same gate on five machines, each with its own part of the list, and a last job adds them up.
The deploy's gate (`daily.yml`), the hourly data and `run_gate.py` without `--part` stay as they are.

**It must**
1. run every file in the gate list exactly once, each the way it runs today: its own blocked network, pinned clock, pinned data, site copy,
   server and time limit, three at a time on a machine;
2. be green only if the last job has, for this commit and this attempt, an answer from every part, and every listed file is in them exactly
   once and passed. A file that is missing, ran twice, failed, was skipped, timed out or isn't in the list turns the run red, and so
   does a machine that died, was stopped or gave no answer;
3. never run a file again by itself, and never accept "re-run failed jobs" (that would mix two attempts): the whole run is done again;
4. let every machine finish when another one has a failure, so one run shows every failure, as today;
5. not depend on how long files are thought to take. `tools/gate_times.json` only balances the parts: a new file, an old name, a wrong time
   or no such file at all changes how long the run takes, never what runs.

**How it's tested.** `tools/test_safety_net.py`, on small made-up repositories, each case in 2 seen red; the workflow file read as text; then a
trial on GitHub, one run as it is and one with a failing file and a left-out file.

**Out of scope here.** The deploy's gate in `daily.yml` (the next change), and skipping a run because the same content already passed.

**Way back.** Revert the commit: `tests.yml` runs `tools/run_tests.sh all` again, which this change leaves working.

**Trials (Dec 25, 2026, the same workflow under another name).** All 133 files on five machines: green in 16 min 7 s from start to end (run
51853440539; the slowest machine's tests 15 min). A file made to fail: red, naming it (51851753569). Its failed jobs alone run again: red, the
other parts were from the first attempt. A file left out of one answer: red, "never ran" (51852047197).

# No repeat run on main, and two branches at once: the requirement (Dec 29, 2026)

**Job.** Kyle, Dec 28: "Yes, drop middle run". Kyle, Dec 29, on the card "Let GitHub test two branches at once, on eight machines?":
"Yes, build it and show me first". Measured Dec 29: a Tests run takes 31 to 39 minutes; of the 378 minutes the one queue was busy, 138 went to
running main again after a merge on files the branch had just passed, and 9 runs in two days were cancelled by another branch's start.

**What changes, in `tests.yml` only.** `daily.yml` stays byte for byte: the publishing step keeps its whole gate on the compressed code.

**Part 1, no repeat run. It must**
1. still start by hand on any branch, and then always run every part;
2. on a push to main, run every part as today UNLESS all of this is proven: the pushed commit is a merge; its files are exactly the files of
   the merged branch's newest commit (same git tree, so that commit already held everything main had); and GitHub lists a finished, green
   Tests run, started by hand, for that exact commit. Then the parts are skipped and the run says which earlier run stands for it;
3. run the parts whenever the answer can't be had: no second parent, different files, no such run, a run that failed, was cancelled or was
   itself a push run, GitHub not answering, a wrong or missing token, an error in the script. Doubt always means: test;
4. keep what only this run checks: seven checks in `test_pipeline_fixes.py` skip themselves on the compressed code, so the publishing step
   never makes them. They were made on the branch's run, on the same files.

**Part 2, two branches at once, seven machines. It must**
5. give every branch (and main) a queue of its own: a new start cancels only an older run of the same branch;
6. share the list between seven machines. Why seven: GitHub's free plan runs 20 machines at once and a publish uses 6 (five parts and the
   build), so two branch runs and a publish are exactly 20. Eight would make 22, and the gain over seven is about a minute and a half,
   because `test_map_bars.py` alone takes 20 minutes;
7. change nothing in what runs: every rule of the Dec 25 requirement above holds for seven parts as for five.

**Part 3, `tools/gate_times.json`** gets the times of four green runs of Dec 29 (the slowest each), because 81 of 215 files had none and the
machines came out uneven (21 to 35 minutes). It only balances; rule 5 of Dec 25 holds.

**How it's tested.** `tools/test_safety_net.py`: the workflow file word for word; the script that answers rule 2 on small made-up
repositories with a made-up GitHub answer, every case of rule 3 seen answering "test"; the real list in seven parts. Then, once the queue is
free, one run started by hand on the branch (seven machines, green) and one beside another branch's run (neither cancels the other).
The skip in rule 2 can only be seen on main, at the first merge after this one.

**Out of scope.** `daily.yml`, the publishing step, how long single files take, splitting `test_map_bars.py`.

**Way back.** Revert the commits: `tests.yml` is as on Dec 25 again.

# A second try for a test file that failed by chance: the requirement (Dec 30, 2026)

The trial is disabled while its file list is empty. Keep all checks of data, warnings, steering, privacy, rules and money out of this list.

**Job.** On Dec 28 and 29, 20 of 64 finished runs went red on one or two files, most on a crowded machine and not on a fault. Each cost a
whole new run of about half an hour. A file that only draws the screen may run once more in the same run instead.

**The rules.**
1. **Which files.** Only a file named in `tools/suites.json` under `second_try`, `files`. Every other file never has a second try, and so
   does every new file until a reviewer puts its name there. A file is named only if all it checks is how the screen is drawn or how fast:
   nothing about saved things, privacy, groups, chat, friends, warnings, closed areas, the age of a reading or a forecast, tides, the data
   build, steering, GPS, the boat's position, fishing rules or money, and never the gate's own tests or the manners of our requests to
   NOAA. `tools/test_safety_net.py` holds the names word for word, so a new name takes a change in two files and a review.
2. **Which runs.** A run of the gate's whole list where files run side by side: GitHub's parts (Tests and the publishing step) and a whole
   gate run here. Never with `--only`, `--list`, `--repeat` or `--allow-network`, and never where files run one at a time.
3. **When, in a part.** After every file of the part has run, and only if every file that failed there is named in rule 1 and there are at
   most two. One never-file among them, or three failures, and nobody gets a second try: that isn't chance.
4. **How.** Alone on the machine, same commit, same build, same time limit, once.
5. **What counts.** The file passes only if the second try passes. A file that fails twice has failed, and the run says both failures. A
   second try that is skipped has failed.
6. **In the whole run** at most two files may have passed on a second try. With three the join says NOT A PASS. The join also refuses a
   second-try pass for a file that isn't named in rule 1, whatever a part said.
7. **Written down.** Each second try that passed is a warning at the top of the run's page, a line in the part's and the join's summary and
   a line under GATE SUMMARY: the file and the first check that failed. Failed second tries appear as errors with the file and both reasons, including in the joined report.
   The summary gives separate counts for recoveries and second failures.
8. **It ends by itself.** `second_try`, `until` is `2027-01-11`. After that day (by the UTC date, so from 4 PM Pacific on January 11) no
   file has a second try until the trial is explicitly renewed and the date is changed. A date that can't be read means no second try.
9. **Twice in seven days.** A file that needed a second try twice in seven days is taken off the list by the release lead until the cause
   is written down. The runner can't see earlier runs, so this is done by hand, from the warnings.

**Out of scope.** No workflow file changes. No second try for a whole run. Counting the trial on January 11 is done from GitHub's saved
warnings.

**How it's tested.** `tools/test_safety_net.py`, on small made-up repositories whose test files fail the first time and pass the second:
every rule above seen both ways, and the real list held by name.

**Way back.** Empty the list in `tools/suites.json` (and in `tools/test_safety_net.py`), or revert the commit.
