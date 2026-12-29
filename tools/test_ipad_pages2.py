"""The iPad pages, part 2: Trip plan, Settings and Groups. The checks are in test_ipad_pages.py.
    python3 tools/run_gate.py --only test_ipad_pages2.py"""
import os, runpy
os.environ["IPAD_PART"] = "2"; runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_ipad_pages.py"), run_name="__main__")
