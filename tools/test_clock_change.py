"""Local calendar checks using the app's own JavaScript and invented dates."""
import json
import os
from pathlib import Path
import subprocess
import unittest

WEB = Path(__file__).resolve().parents[1] / "web"
APP = (WEB / "app.js").read_text()


def part(start, end, src=APP):
    left = src.index(start)
    return src[left:src.index(end, left)]


def run_js(code, zone):
    return json.loads(subprocess.check_output(
        ["node", "-"], text=True, input=code, env=dict(os.environ, TZ=zone)))


class CatchClock(unittest.TestCase):
    def sample(self, instant, typed="", edit=False, details=False, zone="Asia/Tokyo"):
        init = part("function details()", "async function fastSave") if details else part("function openForm(", "  $('#lfPhoto').value")
        # Run the actual time field initializer, including any saved reference instant.
        line = next(line for line in init.splitlines() if "$('#lfTime').value =" in line)
        code = "\n".join([
            part("const TZ =", "const WEEKDAY"),
            part("const pad2 =", "function openForm("),
            part("function formWhen(", "const myMarkNear"),
            "const box = {}, $ = () => box, form = {}, f = form, hush = () => {}, quickOff = () => {};",
            f"const instant = {json.dumps(instant)}, entry = {str(edit).lower()} ? {{t: instant}} : null;",
            "Date.now = () => Date.parse(instant); f.entry = entry;",
            line.split("formUI();")[0],
            f"if ({json.dumps(typed)}) box.value = {json.dumps(typed)};",
            "const t = formWhen(f); console.log(JSON.stringify(Number.isFinite(t) ? new Date(t).toISOString() : null));"
        ])
        return run_js(code, zone)

    def test_repeated_hour(self):
        for hour in ("08", "09"):
            instant = f"2027-11-07T{hour}:30:00.000Z"
            for zone in ("America/Los_Angeles", "Asia/Tokyo"):
                for details in (False, True):
                    with self.subTest(instant=instant, zone=zone, details=details):
                        self.assertEqual(self.sample(instant, details=details, zone=zone), instant)

    def test_existing_precision(self):
        instant = "2027-11-07T09:30:27.854Z"
        self.assertEqual(self.sample(instant, edit=True), instant)

    def test_missing_hour(self):
        self.assertIsNone(self.sample("2027-03-14T10:30Z", "2027-03-14T02:30"))

    def test_explicit_changes(self):
        for hour, utc in [("01", "09"), ("03", "10")]:
            self.assertEqual(self.sample("2027-03-14T12:00Z", f"2027-03-14T{hour}:30"),
                             f"2027-03-14T{utc}:30:00.000Z")


if __name__ == "__main__":
    unittest.main()
