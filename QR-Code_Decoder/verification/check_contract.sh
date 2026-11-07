#!/bin/bash
# check_contract.sh QRDecoder.bsv mkQRDecoder.v
# Spec C5: start and getByte express their conditions as implicit conditions; no always_ready / always_enabled
# on them.  Checked on the source and on the Verilog that bsc generates from it (RDY_* must exist and must not be 1).
src=$1; v=$2; bad=0
if grep -nE '^[^/]*(always_ready|always_enabled)' "$src"; then
  echo "contract: FAIL - always_ready/always_enabled in $src (C5)"; bad=1
fi
flat=$(tr '\n' ' ' < "$v")
for p in RDY_start RDY_getByte RDY_mem_req; do
  expr=$(echo "$flat" | grep -oE "assign $p =[^;]*;" | head -1)
  if [ -z "$expr" ]; then echo "contract: FAIL - no $p in generated Verilog (method has no implicit condition / is always ready)"; bad=1
  elif echo "$expr" | grep -qE "= *1'(d1|b1) *;"; then echo "contract: FAIL - $p is constant 1: $expr"; bad=1
  else echo "contract: ok   $expr"; fi
done
for p in EN_start EN_getByte; do
  grep -qE "\b$p\b" "$v" || { echo "contract: FAIL - $p missing (method is always_enabled)"; bad=1; }
done
[ $bad = 0 ] && echo "contract: C5 ok (start, getByte and mem.req have implicit conditions)"
exit $bad
