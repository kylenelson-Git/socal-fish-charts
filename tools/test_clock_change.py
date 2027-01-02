"""Local calendar checks using the app's own JavaScript and invented dates."""
import json
import os
import re
import sys
from urllib.parse import urlsplit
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


def bindings(start, end):
    # The release build combines adjacent declarations with commas.
    begin = re.search(r'\b' + start + r'\s*=', APP).start()
    stop = re.search(r'(?:,\s*|;\s*(?://[^\n]*\s*)*const\s+)' + end + r'\s*=', APP[begin:]).start()
    return "const " + APP[begin:begin + stop] + ";"


class CatchClock(unittest.TestCase):
    def sample(self, instant, typed="", edit=False, details=False, zone="Asia/Tokyo"):
        init = part("function details()", "async function fastSave") if details else part("function openForm(", "function formWhen(")
        # Run the initializer and the field assignment from this build, up
        # to the end of toLocalInput, with either statement separator.
        line = re.search(r"""(?:form|f)\.timeAt\s*=.*?\$\(["']#lfTime["']\)\.value\s*=\s*toLocalInput\((?:form|f)\.timeAt\)""", init, re.S)[0]
        code = "\n".join([
            bindings("TZ", "WEEKDAY"),
            part("const pad2", "function openForm("),
            part("function formWhen(", "const myMarkNear"),
            "const box = {}, $ = () => box, form = {}, f = form, hush = () => {}, quickOff = () => {};",
            f"const instant = {json.dumps(instant)}, entry = {str(edit).lower()} ? {{t: instant}} : null;",
            "Date.now = () => Date.parse(instant); f.entry = entry;",
            line + ";",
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


    def test_minute_edit_in_repeated_hour(self):
        for hh in ("08", "09"):
            time = f"2027-11-07T{hh}:30:27Z"
            self.assertEqual(self.sample(time, "2027-11-07T01:31", edit=True),
                             f"2027-11-07T{hh}:31:00.000Z")


class TideClock(unittest.TestCase):
    def displays(self, tide_hour, now_hour, mixed=False, reopen=False, later=False):
        # A high near the clock change and the following low, from a UTC table.
        home = (WEB / "home.js").read_text()
        code = "\n".join([
            "const " + part('TZ="America/Los_Angeles"', "function unpack(") if 'TZ="America/Los_Angeles"' in APP else part("const TZ =", "function unpack("),
            bindings("fmtWkd", "wkOld"),
            bindings("PAST_STEP", "hourOf"),
            part("function sunTimes(", "const tideStation"),
            part("const pad2", "function openForm("),
            part("function tideRun(", "function renderTides("),
            part("function renderTides(", "setInterval("),
            part("function upcomingTide(", "function nextMorning(", home),
            f"const now0 = Date.parse('2027-11-07T{now_hour}Z'), high = Date.parse('2027-11-07T{tide_hour}Z');",
            f"const mixed = {json.dumps(mixed)}, reopen = {json.dumps(reopen)}, later = {json.dumps(later)};",
            """
            const NativeDate = Date;
            global.Date = class extends NativeDate {
              constructor(...xs) { super(...(xs.length ? xs : [now0])); }
              static now() { return now0; }
            };
            const rows = Array.from({length: 16}, (_, i) => [high + (i-5)*6*3600000, i%2 ? 5 : 1, i%2]);
            const keys = later ? ['sfc.tide.mock.20271106'] : ['sfc.tg.mock.20271106'];
            if (mixed) keys.unshift('sfc.tide.mock.20271105');
            const harbor = [{t:'2027-11-07 01:30',v:5,h:true}, {t:'2027-11-07 06:30',v:1,h:false}];
            const localStorage = {length:keys.length, key:i=>keys[i]};
            const store = {get:k=>k.startsWith('tg.') ? rows : harbor};
            const homeHook = () => {}, renderBoat = () => {};
            const SP={ports:[{n:'Test harbor',lat:33,lon:-118}]}, S={port:0}, tideStation=()=>['mock','Test harbor'];
            const els={}, $=s=>els[s]??={dataset:{}}, esc=String;
            let A; (async () => {
            if (later) {
              await loadTides();
              keys.push('sfc.tg.mock.20271106');
              localStorage.length = keys.length;
              await loadTides();
            } else if (reopen) await loadTides();
            else tideData = tideRun('mock').data;
            A={tideData};
            renderTides();
            console.log(JSON.stringify([nextTide(), $('#tideList').innerHTML.split('</li>')[0]]));
            })();
            """
        ])
        return run_js(code, "Asia/Tokyo")

    def test_first_high_already_passed(self):
        word, item = self.displays("08:30", "09:15")
        self.assertEqual(word, "Low 1.0 ft 6:30 AM")
        self.assertIn('class="past"', item)

    def test_second_high_still_ahead(self):
        word, item = self.displays("09:30", "08:45")
        self.assertEqual(word, "High 5.0 ft 1:30 AM")
        self.assertNotIn('class="past"', item)

    def test_overlapping_tables(self):
        for reopen in (False, True):
            with self.subTest(reopen=reopen):
                name, row = self.displays("08:30", "09:15", mixed=True, reopen=reopen)
                self.assertEqual(name, "Low 1.0 ft 6:30 AM")
                self.assertIn('class="past"', row)
                name, row = self.displays("09:30", "08:45", mixed=True, reopen=reopen)
                self.assertEqual(name, "High 5.0 ft 1:30 AM")
                self.assertNotIn('class="past"', row)

    def test_utc_table_arrives_after_harbor_loaded(self):
        for high, now, past in [('08:30', '09:15', True), ('09:30', '08:45', False)]:
            with self.subTest(high=high):
                name, row = self.displays(high, now, later=True)
                self.assertEqual(name, 'Low 1.0 ft 6:30 AM' if past else 'High 5.0 ft 1:30 AM')
                self.assertEqual('class="past"' in row, past)

    def test_ordinary_order(self):
        self.assertEqual(self.displays("08:30", "08:15")[0], "High 5.0 ft 1:30 AM")
        self.assertEqual(self.displays("08:30", "09:35")[0], "Low 1.0 ft 6:30 AM")


HOME = (WEB / "home.js").read_text(encoding="utf-8")


class BookClock(unittest.TestCase):
    def displays(self, tide_hour, now_hour):
        code = "\n".join([
            "const " + part('TZ="America/Los_Angeles"', "function unpack(")
            if 'TZ="America/Los_Angeles"' in APP else part("const TZ =", "function unpack("),
            bindings("fmtWkd", "wkOld"),
            bindings("PAST_STEP", "hourOf"),
            part("function sunTimes(", "const tideStation"),
            part("const pad2", "function openForm("),
            part("function tideRun(", "function renderTides("),
            part("function renderTides(", "setInterval("),
            part("function upcomingTide(", "function nextMorning(", HOME),
            f"const now0 = Date.parse('2027-11-07T{now_hour}Z'), high = Date.parse('2027-11-07T{tide_hour}Z');",
            """
            const NativeDate = Date;
            global.Date = class extends NativeDate {
              constructor(...xs) { super(...(xs.length ? xs : [now0])); }
              static now() { return now0; }
            };
            let attempts = 0;
            global.fetch = () => { attempts++; throw Error('Unexpected fallback request'); };
            const rows = new Map();
            const localStorage = {get length(){return rows.size}, key:i=>[...rows.keys()][i]};
            const store = {get:(k,d)=>rows.get('sfc.'+k) ?? d, set:(k,v)=>rows.set('sfc.'+k,v)};
            const homeHook = () => {}, renderBoat = () => {};
            const SP={ports:[{n:'Test harbor',lat:33,lon:-118}]}, S={port:0}, tideStation=()=>['mock','Test harbor'];
            const els={}, $=s=>els[s]??={hidden:true,dataset:{}}, esc=String;
            let A;
            (async () => {
              // Minutes from the start, then six-hour deltas. Index 8 is the repeated-hour high.
              const start = high / 60000 - 8*360, d = [];
              for (let i=0; i<=48; i++) d.push(i ? 360 : 0, i%2 ? 1000 : 5000);
              tideBook = readBook({v:1, built:'2027-11-05T00:00:00Z',
                                   st:{mock:[start,start+48*360,1,d]}});
              const event = tideBook?.st.get('mock')?.ev[8];
              if (!event || event[0] !== high || event[1] !== 5 || !event[2])
                throw Error('Invalid synthetic tide book');
              // Skip acquisition only. Use the real decoder, bookDays, harbor load and renderers.
              bookReady = async () => {};
              await loadTides();
              if (attempts || rows.size !== 1 || !rows.has('sfc.tide.mock.20271106') ||
                  !tideData?.some(q=>q.t==='2027-11-07 01:30' && q.h && q.v===5))
                throw Error('Built-in table did not supply the harbor on a fresh start');
              A={tideData};
              console.log(JSON.stringify([nextTide(), $('#tideList').innerHTML.split('</li>')[0]]));
            })().catch(e=>{console.error(e); process.exitCode=1});
            """
        ])
        return json.loads(subprocess.check_output(
            ["node", "-"], input=code, encoding="utf-8", env=dict(os.environ, TZ="Asia/Tokyo"),
            timeout=10))

    def check_displays(self, high, now, expected, past):
        word, row = self.displays(high, now)
        with self.subTest(surface="Home"):
            self.assertEqual(word, expected)
        with self.subTest(surface="Plan"):
            self.assertIn("<b>High</b> 5.0 ft", row)
            self.assertIn("1:30 AM", row)
            self.assertIn('class="past"' if past else 'class=""', row)

    def test_first_high_already_passed(self):
        self.check_displays("08:30", "09:15", "Low 1.0 ft 6:30 AM", True)

    def test_second_high_still_ahead(self):
        self.check_displays("09:30", "08:45", "High 5.0 ft 1:30 AM", False)



class PacificRollover(unittest.TestCase):
    def test_open_plan_midnight(self):
        code = "\n".join([
            bindings("TZ", "WEEKDAY"),
            part("const pad2", "function openForm("),
            part("const dayAdd", "let pickedDeparture"),
            part("function planDaysUI(", "function pickPlanDay("),
            part("function hourTurn(", "let displayedRadar"),
            """
            let time, hourWas, hourDay, planDay, planDaysSig, lastPlan, planHeld, packed;
            const NativeDate=Date;
            global.Date=class extends NativeDate {
              constructor(...a){ super(...(a.length?a:[time])); }
              static now(){return time;}
            };
            const els={}, $=k=>els[k]??={hidden:true}, WEEKDAY=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'];
            const noop=()=>{}, wxTurn=noop, wxLiveOn=noop, tideDue=noop, renderNow=noop,
              planFcEnd=noop, fishingHelp=noop, syncAnchorPlan=noop, harborPoint=noop,
              S={}, LIVE=[], NOW=null, displayedRequest=0, liveAt=0, mfAsked=false,
              lab=String, planRevision=0, packingSync=()=>{packed=planDay};
            const results=[];
            for(const [midnight, prior] of [['2027-03-14T08:00Z','2027-03-13'],['2027-03-15T07:00Z','2027-03-14']]){
              for(const underway of [false,true]){
                time=Date.parse(midnight)-60000; hourDay=prior; hourWas=''; planDay=prior;
                lastPlan=underway?{dayStr:prior,travel:{back:time+6*3600000}}:null;
                planDaysUI(); time+=60000; hourTurn();
                results.push([$('#planDays').innerHTML.match(/data-day="([^"]+)"/)[1],planDay,packed]);
              }
            }
            console.log(JSON.stringify(results));
            """
        ])
        self.assertEqual(run_js(code, "Asia/Tokyo"), [
            ["2027-03-14","2027-03-15","2027-03-15"], ["2027-03-14","2027-03-13","2027-03-13"],
            ["2027-03-15","2027-03-16","2027-03-16"], ["2027-03-15","2027-03-14","2027-03-14"]])

    def test_local_tide_two_hour_cutoff(self):
        code = "\n".join([
            "const " + part('TZ="America/Los_Angeles"', "function unpack(") if 'TZ="America/Los_Angeles"' in APP else part("const TZ =", "function unpack("),
            part("const pad2", "function openForm("),
            bindings("fmtWkd", "wkOld"), bindings("PAST_STEP", "hourOf"),
            part("function sunTimes(", "const tideStation"),
            part("function renderTides(", "setInterval("),
            """
            let time;
            const NativeDate=Date;
            global.Date=class extends NativeDate {
              constructor(...a){super(...(a.length?a:[time]));}
              static now(){return time;}
            };
            const SP={ports:[{n:'Example',lat:33,lon:-118}]}, S={port:0}, tideStation=()=>['mock','Example'];
            const els={}, $=s=>els[s]??={dataset:{}}, esc=String, results=[];
            for (const [local,utc] of [['2027-03-14 01:30','2027-03-14T09:30Z'],['2027-11-07 00:30','2027-11-07T07:30Z']]){
              tideData=[{t:local,h:true,v:5},{t:local.slice(0,10)+' 06:30',h:false,v:1}];
              for (const elapsed of [90,120,121]){
                time=Date.parse(utc)+elapsed*60000;
                renderTides();
                results.push($('#tideList').innerHTML.includes('High'));
              }
            }
            console.log(JSON.stringify(results));
            """
        ])
        self.assertEqual(run_js(code, "UTC"), [True,True,False,True,True,False])


if __name__ == "__main__":
    if len(sys.argv) > 1 and urlsplit(sys.argv[1]).hostname in ("localhost", "127.0.0.1", "::1"):
        del sys.argv[1]
    unittest.main()

    # The local gate supplies its loopback URL before any unittest selectors.
    if len(sys.argv) > 1 and urlsplit(sys.argv[1]).hostname in ('localhost', '127.0.0.1', '::1'):
        del sys.argv[1]
    unittest.main()
