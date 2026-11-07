#!/bin/bash
# generate_corpus.sh [ERR_PERCENT ...]
# Writes software-tests/test-error-percent-<ERR>/{txts,imgs}: versions 1..40 x levels L,M,Q,H x 4 messages.
# Default percentages: 0 0.5 1.5.  Set QR_SEED=<int> for a reproducible corpus (see GenerateQR.py).
# Needs: python3 -m pip install qrcode pillow
cd "$(dirname "$0")"
errs=("$@"); [ ${#errs[@]} -eq 0 ] && errs=(0 0.5 1.5)
data=("CADforVLSI" "CS6230" "This-is-a-QR-decoder-assignment" "One-more-random-string")
for err in "${errs[@]}"; do
  dir="software-tests/test-error-percent-$err"; mkdir -p "$dir"
  echo "error percentage $err%"
  for v in $(seq 1 40); do
    for ecl in L M Q H; do
      for msg in "${data[@]}"; do
        python3 GenerateQR.py "$v" "$ecl" "$msg" "$err" "$dir" || echo "ERROR: v$v $ecl $err% $msg"
      done
    done
  done
done
echo "corpus ready"
