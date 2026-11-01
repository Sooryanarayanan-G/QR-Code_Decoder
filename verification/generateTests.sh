#!/bin/bash

data=("CADforVLSI" "CS6230" "This-is-a-QR-decoder-assignment" "One-more-random-string")
error_percent=(0 10 20 30 40 50 60)
ecl_levels=(L M Q H)

python_script="./GenerateQR.py"
output_dir="./software-tests"

for err in "${error_percent[@]}"; do

    testcasedir="$output_dir/test-error-percent-$err"
    mkdir -p "$testcasedir"

    # echo "================================"
    echo "Error Percentage: $err%"
    # echo "--------------------------------"

    for v in {1..40}; do
        echo -e "\tversion: $v"
        for ecl in "${ecl_levels[@]}"; do
            for msg in "${data[@]}"; do

                # echo "Generating: Version $v | ECL $ecl | Error $err% | $msg"

                python3 "$python_script" "$v" "$ecl" "$msg" "$err" "$testcasedir"

                if [ $? -ne 0 ]; then
                    echo "ERROR: Version $v | ECL $ecl | Error $err% | $msg"
                fi

            done
        done
    done
done

echo "All testcases generated"