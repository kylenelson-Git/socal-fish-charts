#!/usr/bin/env bash
# Runs the automatic tests against a local copy of the site (v0.18.4).   usage: bash tools/run_tests.sh core|all
# core: no network and no dependence on the day's data. These gate a code deploy (daily.yml, on a push).
# all:  core plus the slower and data-dependent ones (tests.yml, on every push).
set -u
cd "$(dirname "$0")/.."
python3 -m http.server 8796 -d web > /dev/null 2>&1 & SRV=$!; trap 'kill $SRV 2>/dev/null' EXIT; sleep 2
CORE="test_now_clean.py test_check_gate.py test_heads.py smoke.py test_numbers.py test_temp_wide.py test_v184_weak_signal.py test_v184_part1.py test_v184_part2.py test_v184_part3.py test_v184_part4.py test_v184_part5.py test_v184_part6.py test_plan_biting.py test_grounds.py test_review_fixes.py test_v184_privacy.py test_accuracy_log.py test_wind_waves.py"
MORE="test_timezone.py test_privacy_audit.py test_sw_offline.py test_v184.py test_plan_backup.py test_backup_roundtrip.py test_native_sim.py test_v230_chat.py"
list="$CORE"; [ "${1:-core}" = all ] && list="$CORE $MORE"
fail=0
for t in $list; do
  echo "::group::$t"; rc=0
  case "$t" in
    smoke.py|test_v184_weak_signal.py) python3 "tools/$t" web > "/tmp/$t.log" 2>&1 || rc=$? ;;
    test_now_clean.py|test_check_gate.py|test_heads.py) python3 "tools/$t" > "/tmp/$t.log" 2>&1 || rc=$? ;;
    *) python3 "tools/$t" http://127.0.0.1:8796/ > "/tmp/$t.log" 2>&1 || rc=$? ;;
  esac
  tail -25 "/tmp/$t.log"; echo "::endgroup::"
  if [ $rc -ne 0 ] || grep -qE "^(FAIL |FAILED:)" "/tmp/$t.log"; then echo "::error::$t failed"; fail=1; fi
done
exit $fail
