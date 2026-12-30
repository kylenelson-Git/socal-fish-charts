#!/usr/bin/env python3
"""The hour slider while something changes under it: a newer chart, the turning hour, no chart, the phone on its side, a server error (test_hour_slider.py's part "changes").
    python3 tools/run_gate.py --only test_hour_changes.py"""
import os, runpy
os.environ['ONLY'] = 'changes'
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_hour_slider.py'), run_name='__main__')
