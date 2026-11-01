#!/bin/bash

decoderexe="./decoder"
verifierexe="python3 ./verifier.py"
test_dir="${1:-./software-tests/test-error-percent-0.5}"

total=0
decoder_match=0
verifier_match=0
both_match=0
both_fail=0
decoder_only=0
verifier_only=0

while IFS= read -r -d '' file; do
    total=$((total + 1))

    filename=$(basename "$file")
    expected="${filename%%_*}"

    #  decoder
    decoder_out=$("$decoderexe" < "$file" 2>&1)
    decoder_status=$?
    decoder=$(printf '%s\n' "$decoder_out" |
           sed -n 's/^Decoded message: //p' |
           tail -n 1)
    if [ "$decoder_status" -eq 0 ] && [ "$decoder" = "$expected" ]; then
        decoder_ok=1
    else
        decoder_ok=0
    fi

    # Independent verifier
    ref=$($verifierexe "$file" 2>/dev/null)
    if [ "$ref" = "$expected" ]; then
        ref_ok=1
    else
        ref_ok=0
    fi

    decoder_match=$((decoder_match + decoder_ok))
    verifier_match=$((verifier_match + ref_ok))

    if [ $decoder_ok -eq 1 ] && [ $ref_ok -eq 1 ]; then
        both_match=$((both_match + 1))
    elif [ $decoder_ok -eq 0 ] && [ $ref_ok -eq 0 ]; then
        both_fail=$((both_fail + 1))   # silently ignored
    elif [ $decoder_ok -eq 1 ]; then
        decoder_only=$((decoder_only + 1))
    else
        verifier_only=$((verifier_only + 1))
        echo "Decoder FAILS, Verifier PASSES: $file"
        echo "      Expected: $expected"
        echo "      Decoder:     ${decoder:-<no decoded message>} (exit $decoder_status)"
        echo "----------------------------------------"
    fi
done < <(find "$test_dir" -type f -path "*/txts/*.txt" -print0)

decoder_nomatch=$((total - decoder_match))

echo
echo "========== SUMMARY =========="
echo "Total files            : $total"
echo "Decoder matches        : $decoder_match"
echo "Decoder no match       : $decoder_nomatch"
echo "verifier matches       : $verifier_match"
echo "----------------------------------"
echo "Both match             : $both_match"
echo "Decoder only matches   : $decoder_only"
echo "verifier only matches  : $verifier_only  (potential bugs)"
echo "Both fail (ignored)    : $both_fail"
echo "=================================="