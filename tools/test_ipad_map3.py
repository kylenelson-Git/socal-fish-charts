"""The iPad map, part 3: a tapped spot, turning, a map moved by hand and the looks. The checks are in test_ipad_map.py.
    python3 tools/run_gate.py --only test_ipad_map3.py"""
import os, runpy
os.environ["IPAD_PART"] = "3"; runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_ipad_map.py"), run_name="__main__")
