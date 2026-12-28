"""Writes web/data/chart.json: the part of the day's chart file (web/data/app.json) that never changes from day to day, the same for everyone.
The grid, the coastline and islands, the fathom lines and the rough depths come from pipeline/make_base.py's files. The app reads this file only
when the day's ocean data is refused (tools/test_not_included.py), so the map keeps its names, coastline and depth lines. It never holds a
temperature or anything else that is made new each day. Run again only when make_base.py's files change; the test then fails until it is:

    python3 tools/chart_file.py
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "web" / "data"
day = json.loads((DATA / "app.json").read_text(encoding="utf-8"))
(DATA / "chart.json").write_text(json.dumps({k: day[k] for k in ("grid", "depth", "contFm", "land", "rings")}, separators=(",", ":")), encoding="utf-8")
print((DATA / "chart.json").stat().st_size, "bytes")
