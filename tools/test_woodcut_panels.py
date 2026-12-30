#!/usr/bin/env python3
"""The woodcut look, second half: Go To, the cards, changing a catch, the boat's position, the anchor watch and the tips.
The checks are in test_woodcut.py; this file runs its PANELS jobs. ONLY=name (goto_390_nv) runs one of them.
Run: python3 tools/test_woodcut_panels.py [base-url]"""
import os, runpy
os.environ['WOODCUT_PART'] = 'panels'
runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_woodcut.py'), run_name='__main__')
