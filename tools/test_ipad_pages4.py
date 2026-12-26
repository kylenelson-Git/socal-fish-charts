"""The iPad pages, part 4: the four looks, wide letters, larger text, and no or old data. The checks are in test_ipad_pages.py.
    python3 tools/run_gate.py --only test_ipad_pages4.py"""
import os, runpy
os.environ["IPAD_PART"] = "4"; runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_ipad_pages.py"), run_name="__main__")
