#!/usr/bin/env bash
# The tests' old entry point, kept so the workflows keep working:   bash tools/run_tests.sh [core|all] [run_gate.py options, e.g. --shard 2/4]
# Since step 0 of the rebuild plan (Dec 2026), "core" and "all" both run the test gate, tools/run_gate.py: every file in
# the gate list of tools/suites.json, on the pinned data in tools/fixtures/, with the clock pinned and the network blocked.
set -u
cd "$(dirname "$0")/.."
shift || true   # "core" or "all"; anything after it goes to run_gate.py (tests.yml: --shard I/4)
exec python3 tools/run_gate.py --list gate "$@"
