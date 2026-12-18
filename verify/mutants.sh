#!/usr/bin/env bash
# D6: mutation testing on COPIES of experiments/ under verify/out/scratch/mutants/.
# usage: verify/mutants.sh            (from the repository root)
# For each mutant in verify/mutate.py: copy experiments/ (sources only), apply the
# mutation to the copy's cache.hpp, then
#   1. `make check` in the copy (test binary + test_trace.py + study check)
#   2. review-page/difftest.mjs with a state_dump built against the copy's cache.hpp
#   3. (extra column) verify/props.cpp built against the copy's cache.hpp
# Writes verify/out/mutants.csv. experiments/ itself is never modified.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
SCR=verify/out/scratch/mutants
CXX=${CXX:-g++}
JOBS=${JOBS:-$(nproc)}
rm -rf "$SCR"
mkdir -p "$SCR"
before=$(sha256sum experiments/cache.hpp)

one() {
    local name=$1 dir="$SCR/$1" stage reason
    mkdir -p "$dir"
    tar -C "$ROOT" --exclude='experiments/rerun' --exclude='experiments/lab-check' \
        --exclude='__pycache__' --exclude='experiments/experiment' --exclude='experiments/study' \
        --exclude='experiments/test' --exclude='experiments/trace_replay' -cf - experiments |
        tar -C "$dir" -xf -
    if ! python3 -I verify/mutate.py apply "$name" "$dir/experiments/cache.hpp" 2>"$dir/apply.log"; then
        echo "$name,APPLY-ERROR,APPLY-ERROR,APPLY-ERROR,$(head -1 "$dir/apply.log" | tr ',' ';')" >"$dir/row"
        return
    fi
    # 1. make check (echoed commands identify the failing stage)
    local mk=survived mkwhy=""
    if ! (cd "$dir/experiments" && timeout 300 make --no-print-directory check CXX="$CXX") \
        >"$dir/check.log" 2>&1; then
        mk=killed
        stage=$(grep -E '^(\./test|python3 test_trace\.py|\./study|c\+\+|g\+\+|'"$CXX"')' "$dir/check.log" | tail -1 |
            awk '{print $1}')
        reason=$(grep -m1 -E 'what\(\)|Assertion|^(FAIL|ERROR|AssertionError)' "$dir/check.log" ||
            grep -m1 -E '^make: \*\*\*' "$dir/check.log" || true)
        reason=$(echo "$reason" | sed -E 's/^ *what\(\): *//; s/^make: \*\*\* \[[^]]*\] //; s/ \(core dumped\)//')
        mkwhy="make check: ${stage}: ${reason}"
    fi
    # 2. difftest against the JS model
    local dt=survived dtwhy=""
    if ! timeout 120 "$CXX" -std=c++17 -O1 -I"$dir/experiments" review-page/state_dump.cpp \
        -o "$dir/state_dump" >"$dir/difftest.log" 2>&1; then
        dt=killed
        dtwhy="difftest: state_dump does not compile"
    elif ! timeout 600 node review-page/difftest.mjs "$dir/state_dump" experiments/precision.lis \
        >>"$dir/difftest.log" 2>&1; then
        dt=killed
        dtwhy="difftest: $(grep -m1 -E '^MISMATCH|^Error' "$dir/difftest.log" | sed -E 's#: Command failed: .*/state_dump#: state_dump failed:#' || echo nonzero exit)"
    fi
    # 3. verify/props.cpp (informational)
    local pr=survived
    if ! timeout 120 "$CXX" -std=c++17 -O2 -I"$dir/experiments" verify/props.cpp -o "$dir/props" \
        >"$dir/props.log" 2>&1 || ! timeout 600 "$dir/props" 20261217 10000 >>"$dir/props.log" 2>&1; then
        pr=killed
    fi
    local why="$mkwhy${mkwhy:+ | }$dtwhy"
    echo "$name,$mk,$dt,$pr,$(echo "$why" | tr ',\n' '; ' | cut -c1-220)" >"$dir/row"
}
export -f one
export ROOT SCR CXX

python3 -I verify/mutate.py list | xargs -P "$JOBS" -I{} bash -c 'one {}'

after=$(sha256sum experiments/cache.hpp)
[ "$before" = "$after" ] || { echo "experiments/cache.hpp changed during mutation testing" >&2; exit 1; }

{
    echo "mutant,description,killed_by_make_check,killed_by_difftest,killed_by_verify_props,first_failure"
    for name in $(python3 -I verify/mutate.py list); do
        IFS=, read -r n mk dt pr why <"$SCR/$name/row"
        desc=$(python3 -I verify/mutate.py describe "$name" | tr ',' ';')
        echo "$n,$desc,$mk,$dt,$pr,$why"
    done
} >verify/out/mutants.csv
echo "wrote verify/out/mutants.csv"
