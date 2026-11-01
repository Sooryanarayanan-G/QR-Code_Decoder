
#!/bin/bash

decoder="./decoder"
test_dir="./software-tests/test-error-percent-10"

total=0
passed=0
failed=0

while IFS= read -r -d '' file; do

    total=$((total + 1))

    # Expected message: filename before the first underscore
    filename=$(basename "$file")
    expected="${filename%%_*}"

    # Run decoder and capture its output
    output=$("$decoder" < "$file" 2>&1)
    status=$?

    # Extract decoded message
    actual=$(printf '%s\n' "$output" |
             sed -n 's/^Decoded message: //p' |
             tail -n 1)

    if [ "$status" -eq 0 ] && [ "$actual" = "$expected" ]; then
        passed=$((passed + 1))
    else
        failed=$((failed + 1))

        echo "FAIL: $file"
        echo "      Expected: $expected"
        echo "      Actual:   ${actual:-<no decoded message>}"

        if [ "$status" -ne 0 ]; then
            echo "      Decoder exit status: $status"
        fi
        echo "----------------------------------------"
    fi

done < <(find "$test_dir" -type f -path "*/txts/*.txt" -print0)

echo
echo "========== TEST SUMMARY =========="
echo "Total  : $total"
echo "Passed : $passed"
echo "Failed : $failed"
echo "=================================="
