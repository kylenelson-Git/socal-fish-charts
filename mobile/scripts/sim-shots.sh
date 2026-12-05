#!/usr/bin/env bash
# Opens the simulator build on a simulated iPhone and saves screenshots and the app's console log.
#   bash mobile/scripts/sim-shots.sh <xcodebuild derivedDataPath> <output folder>
set -euo pipefail
DD=${1:-mobile/ios/App/build}; OUT=$(mkdir -p "${2:-shots}" && cd "${2:-shots}" && pwd)
APP=$(find "$DD" -type d -name App.app -path '*Debug-iphonesimulator*' | head -1)
[ -n "$APP" ] || { echo "No simulator build found under $DD"; exit 1; }
BUNDLE=$(plutil -extract CFBundleIdentifier raw "$APP/Info.plist")
[ -f "$APP/PrivacyInfo.xcprivacy" ] && echo "Privacy manifest: in the app" || { echo "Privacy manifest missing from the app bundle"; exit 1; }

# the newest iOS on a regular-size iPhone (makes one if the runner has none)
pick() { xcrun simctl list devices available -j | python3 -c '
import json, re, sys
best = None
for rt, devs in json.load(sys.stdin)["devices"].items():
    m = re.search(r"iOS-(\d+)-(\d+)", rt)
    if not m: continue
    for d in devs:
        n = d["name"]
        if not n.startswith("iPhone") or re.search(r"Max|Plus|SE|Air|\de\b", n): continue   # a regular 6.1-6.3 inch iPhone
        k = (int(m[1]), int(m[2]), "Pro" in n)
        if best is None or k > best[0]: best = (k, d["udid"], n)
print(best[1] if best else "")'; }
UDID=$(pick)
if [ -z "$UDID" ]; then
  RT=$(xcrun simctl list runtimes -j | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin)["runtimes"] if x["platform"]=="iOS" and x["isAvailable"]]; print(r[-1]["identifier"])')
  DT=$(xcrun simctl list devicetypes -j | python3 -c 'import json,sys; t=[x["identifier"] for x in json.load(sys.stdin)["devicetypes"] if "iPhone" in x["name"] and x["name"].endswith("Pro")]; print(t[-1])')
  UDID=$(xcrun simctl create "Test iPhone" "$DT" "$RT")
fi
echo "Simulator: $(xcrun simctl list devices | grep "$UDID" | sed 's/^ *//')"
xcrun simctl boot "$UDID" 2>/dev/null || true
xcrun simctl bootstatus "$UDID" -b >/dev/null
xcrun simctl status_bar "$UDID" override --time 9:41 --dataNetwork wifi --wifiMode active --wifiBars 3 --cellularMode active --cellularBars 4 --batteryState charged --batteryLevel 100 || true
xcrun simctl location "$UDID" set 32.7157,-117.1611 || true   # San Diego, if the app asks where it is
xcrun simctl install "$UDID" "$APP"
xcrun simctl privacy "$UDID" grant location "$BUNDLE" || true
# NSUnbufferedIO: the app's console (Capacitor prints the page's console.log and each native call) reaches the file as it happens
SIMCTL_CHILD_NSUnbufferedIO=YES xcrun simctl launch --terminate-running-process --stdout="$OUT/console.txt" --stderr="$OUT/console-err.txt" "$UDID" "$BUNDLE"
sleep 30; xcrun simctl io "$UDID" screenshot "$OUT/1-open.png"
sleep 8
# a second start (like opening it again the next day): it must come up on what it saved the first time
xcrun simctl terminate "$UDID" "$BUNDLE" || true; sleep 2
SIMCTL_CHILD_NSUnbufferedIO=YES xcrun simctl launch --stdout="$OUT/console-2.txt" --stderr="$OUT/console-2-err.txt" "$UDID" "$BUNDLE"
sleep 25; xcrun simctl io "$UDID" screenshot "$OUT/2-second-start.png"
xcrun simctl terminate "$UDID" "$BUNDLE" || true; sleep 2
# (no-signal behavior can't be tested here, since the simulator shares the Mac's network: tools/test_native_sim.py covers it)
xcrun simctl spawn "$UDID" log show --last 5m --style compact --predicate 'process == "App"' > "$OUT/system-log.txt" 2>/dev/null || true
# what the app wrote to its own files (the saved copy of spots and log) and how much web storage it holds (tile and data copies)
DATA=$(xcrun simctl get_app_container "$UDID" "$BUNDLE" data)
{ echo "Files inside the app (Documents):"; (cd "$DATA" && find Documents -type f -exec ls -l {} \; 2>/dev/null)
  echo; echo "Web storage (data and tile copies):"; (cd "$DATA" && find Library -type d \( -iname IndexedDB -o -iname LocalStorage \) -exec du -sh {} \; 2>/dev/null) || true; } > "$OUT/app-files.txt"
cp "$DATA/Documents/mine/backup.json" "$OUT/saved-copy.json" 2>/dev/null || true
cat "$OUT/app-files.txt"
echo "Saved to $OUT:"; ls -la "$OUT"
