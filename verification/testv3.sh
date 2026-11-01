#!/bin/bash

decoder="./decoder"
oracle="python3 ./verifier.py"
test_dir="${1:-./software-tests/}"

total=0
mine_match=0
oracle_match=0
both_match=0
both_fail=0
mine_only=0
oracle_only=0

while IFS= read -r -d '' file; do
    total=$((total + 1))

    filename=$(basename "$file")
    expected="${filename%%_*}"

    # Your decoder
    mine_out=$("$decoder" < "$file" 2>&1)
    mine_status=$?
    mine=$(printf '%s\n' "$mine_out" |
           sed -n 's/^Decoded message: //p' |
           tail -n 1)
    if [ "$mine_status" -eq 0 ] && [ "$mine" = "$expected" ]; then
        mine_ok=1
    else
        mine_ok=0
    fi

    # Independent oracle
    ref=$($oracle "$file" 2>/dev/null)
    if [ "$ref" = "$expected" ]; then
        ref_ok=1
    else
        ref_ok=0
    fi

    mine_match=$((mine_match + mine_ok))
    oracle_match=$((oracle_match + ref_ok))

    if [ $mine_ok -eq 1 ] && [ $ref_ok -eq 1 ]; then
        both_match=$((both_match + 1))
    elif [ $mine_ok -eq 0 ] && [ $ref_ok -eq 0 ]; then
        both_fail=$((both_fail + 1))   # silently ignored
    elif [ $mine_ok -eq 1 ]; then
        mine_only=$((mine_only + 1))
    else
        oracle_only=$((oracle_only + 1))
        echo "MINE FAILS, ORACLE PASSES: $file"
        echo "      Expected: $expected"
        echo "      Mine:     ${mine:-<no decoded message>} (exit $mine_status)"
        echo "----------------------------------------"
    fi
done < <(find "$test_dir" -type f -path "*/txts/*.txt" -print0)

mine_nomatch=$((total - mine_match))

echo
echo "========== SUMMARY =========="
echo "Total files            : $total"
echo "Your decoder matches   : $mine_match"
echo "Your decoder no match  : $mine_nomatch"
echo "Oracle matches         : $oracle_match"
echo "----------------------------------"
echo "Both match             : $both_match"
echo "Mine only matches      : $mine_only"
echo "Oracle only matches    : $oracle_only  (your bugs)"
echo "Both fail (ignored)    : $both_fail"
echo "=================================="