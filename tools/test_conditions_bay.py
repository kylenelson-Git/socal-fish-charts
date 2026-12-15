"""Known bug (tools/suites.json "known_bugs"): tools/test_conditions.py on the pinned day and the cold-bay variant, Day and Bright sun,
with its Home dark-water check counted as a failure. Water colder than Home's scale (San Diego Bay: really colder; the cold-bay variant
puts San Diego Bay and Mission Bay at 55°F against 70°F open water) takes the ramp's deepest indigo, near-black on the light looks' cream
page (Kyle's iPhone, Dec 15). Fails until the Home bay wash fix (plans/home-bay-and-latest-dates.md, option A) lands; then move this file
to the gate list.
    python3 tools/run_gate.py --list known_bugs --only test_conditions_bay.py   (or: python3 tools/test_conditions_bay.py URL)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_conditions

if __name__ == '__main__':
    test_conditions.main(sys.argv[1:2] + ['--looks', 'day,sun'], only=['pinned', 'coldbay'], strict_known=True)
