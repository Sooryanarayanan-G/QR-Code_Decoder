#!/bin/bash
# count_pass.sh DIR... : total number of tests the benches in these run directories reported as passed
t=0
for d in "$@"; do n=$(grep '^SUMMARY' "$d/sim.log" 2>/dev/null | tail -1 | sed -n 's/.*: \([0-9]*\) passed.*/\1/p'); t=$((t + ${n:-0})); done
echo $t
