"""Weather Service warnings: which hours of a trip they cover, and how a refreshed list replaces the last one.
Runs two Node checks on the Safety section of web/app.js, as written or minified, whichever build is being tested:
  check_warning_timing.cjs   the pre-dawn gap, a missing clock, a lost warning ID and a missing return time
  check_alert_updates.cjs    updates, cancellations, partial lists, late revisions and the date rolling over

    python3 tools/test_warning_timing.py"""
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
SOURCE = TOOLS.parent / "web" / "app.js"

failed = []
for name in ("check_warning_timing.cjs", "check_alert_updates.cjs"):
    p = subprocess.run(["node", str(TOOLS / name), str(SOURCE)], capture_output=True, text=True, timeout=60)
    print(p.stdout + p.stderr, end="", flush=True)
    if p.returncode or "PASS" not in p.stdout:
        failed.append(name)
        print("FAIL", name, f"(exit {p.returncode})", flush=True)
if failed:
    sys.exit("FAILED: " + ", ".join(failed))
print("ALL PASS")
