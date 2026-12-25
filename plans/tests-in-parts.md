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
