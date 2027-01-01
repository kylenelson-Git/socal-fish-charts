# The deploy's tests on several machines: the requirement (Dec 25, 2026)

**Job.** The second half of plans/tests-in-parts.md. A release's deploy (`daily.yml` on a push) builds the data in about 8 minutes and then runs
the whole gate, 63 to 75 minutes, on the same machine. Until it ends no hourly data goes out, and what it publishes is over an hour old.

**What changes.** The gate runs on five machines beside the build instead of after it, on the minified code, and a job adds the parts up. The
deploy job waits for both.

**It must**
1. publish only if the gate passed: every listed file ran exactly once on this commit in this attempt, none failed, and none was skipped but
   `test_pipeline_fixes.py`, which leaves out its reading of the app's source on minified code, as it always has;
2. publish only what was tested: the build's commit and the bytes of its code files are the same as on the gate's machines, or nothing goes out;
3. leave the hourly runs as they are: a run whose commit already passed starts no gate, and builds and publishes as before;
4. run the gate for a data run whenever it did before: when no commit is known to have passed, and on the build's own machine when the picked
   commit had passed but couldn't be fetched;
5. leave `tools/gated_commit.py` as it is: its proof that a commit passed is still a step called "The test gate before a code deploy" that
   succeeded in a run that succeeded, and that step now is the one that adds the parts up;
6. keep what a refused commit wrote away from the hourly runs: a run with a gate reads the feeds' and buoys' saved copies and saves none
   (GitHub saves them when the build job ends well, which it now can while the gate fails);
7. publish only a build and a gate of the same attempt, so a gate run again can't put an earlier attempt's data out. (Running only a failed deploy job again
   still publishes that run's own build, as it always has: do it at once or not at all);
   and after a red gate "Re-run all jobs" must be able to publish: each attempt's upload has its own name;
8. keep one deploy at a time, and the live site as it is whenever anything fails.

**How it's tested.** `tools/test_safety_net.py` (the join on minified parts) and `tools/test_gated_commit.py` (every combination of event, pick and
job results against the conditions in the workflow file); then a trial on GitHub of the same jobs without the publishing.

**Changed on purpose.** If minifying fails on the build's machine the code used to go out as written; now it isn't what was tested, so a push
publishes nothing and is run again. Data runs without a gate still go out as before.

**Way back.** Revert the commit. `run_gate.py` without `--part` is unchanged.

**Trials (Dec 25, 2026: the workflow's own jobs and conditions, nothing published, no data fetched).** An hourly run whose commit had passed:
built and would have published, no gate started. A firing with fresh data: nothing ran. A build with other code than was tested: refused
(51859929034). A failing file: red, nothing published; "Re-run all jobs" then went through (51860428772). All 133 files on the minified code: 18
minutes; it found one check that didn't yet allow for jobs beside the build (test_polite_fetch.py, 3g), changed since to say what it guards: only
the build job asks for data (51860710451).

# A release isn't tested twice: the requirement (Jan 1, 2027)

**Why.** A release passed the whole gate on its branch (`tests.yml`, about 30 minutes) and then again here (about 40), on slower machines. Four
publishes of 0.37.15 and one of 0.37.16 were stopped by a test that was too quick for a slow machine, never by the app. Kyle's yes by card,
Jan 1, 2027, 8:49 AM Pacific: "Yes, use the passed run" ("Tests check the exact build your phone gets. Publishing skips repeating them only if that
same version passed them all.").

**It must**
1. make `tests.yml` test what goes out: the compressed code, the publishing step's Python and pinned versions. No check is dropped: what
   `test_pipeline_fixes.py` can only read in the code as written runs on that too, on machine 1;
2. skip the publishing step's machines only for a push whose exact files have a green Tests run started by hand (`tools/tested_already.py`, unchanged:
   the merge's tree is the branch head's tree). The tree holds both workflow files, so an older `tests.yml` can never be the proof;
3. test everything here, as before, on any doubt: an error, no answer, another word than "no", a push that isn't such a merge;
4. publish such a push only as compressed code. If compressing fails, nothing goes out;
5. leave the smoke test, the data checks, the live check and every hourly run as they are.

**What it gives up.** The build's bytes are not compared with a gate machine's, because there is none: same commit, same pinned esbuild, as for the
hourly runs since Dec 12, 2026. And a fault that shows only now and then has one whole run to show up in, not two.

**Way back.** Revert the commit.
