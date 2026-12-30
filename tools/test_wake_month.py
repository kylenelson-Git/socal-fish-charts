"""After a month asleep the tides are there, and an old buoy reading isn't saved with a catch (requirement: the spec's "Tester faults found Dec 23, 2026", W5 and W6; the
review of Dec 24, findings 9 and 4). The two parts are written in test_wake_up.py, beside the phone and the made-up services they use; they run here to keep both files short.
    python3 tools/run_gate.py --only test_wake_month.py   (or: python3 -m http.server 8796 -d web &  python3 tools/test_wake_month.py)"""
import asyncio
import test_wake_up
if __name__ == "__main__": asyncio.run(test_wake_up.main(more=True))
