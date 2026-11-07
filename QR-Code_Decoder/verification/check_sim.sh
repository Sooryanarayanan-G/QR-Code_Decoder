#!/bin/bash
# check_sim.sh RUNDIR
# A Bluesim run in RUNDIR (sim.log, tests.log) passes only if the bench's SUMMARY line says every
# test passed AND the number of passed tests equals the number of tests that were generated.
# (Guards against a bench that crashed or stopped early and left no FAIL line behind.)
d=${1:?usage: check_sim.sh RUNDIR}
want=$(wc -l < "$d/tests.log")
sum=$(grep '^SUMMARY' "$d/sim.log" | tail -1)
if [ -z "$sum" ]; then
  echo "$d: FAIL  no SUMMARY line (bench did not finish); last lines:"; tail -5 "$d/sim.log"; exit 1
fi
pass=$(echo "$sum" | sed -n 's/.*: \([0-9]*\) passed, \([0-9]*\) failed.*/\1/p')
fail=$(echo "$sum" | sed -n 's/.*: \([0-9]*\) passed, \([0-9]*\) failed.*/\2/p')
if [ "$fail" != "0" ] || [ "$pass" != "$want" ]; then
  echo "$d: FAIL  passed=$pass failed=$fail expected=$want"
  grep -B1 -A3 -m5 'FAIL' "$d/sim.log"; exit 1
fi
echo "$d: PASS  $pass/$want tests  ($(echo "$sum" | sed 's/^SUMMARY: [0-9]* passed, [0-9]* failed, //'))"
