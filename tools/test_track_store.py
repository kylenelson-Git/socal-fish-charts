"""The second half of test_track_lines.py: its parts named in STORE, where the phone's storage fails or two things use it at once (a database
that won't open, a full phone, the iPhone app's own copy, two tabs). The parts and what they share are all in that file.
    python3 tools/run_gate.py --only test_track_store.py"""
import os, runpy
os.environ['TRACK_HALF'] = 'store'
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_track_lines.py'), run_name='__main__')
