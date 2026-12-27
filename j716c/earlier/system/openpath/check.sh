#!/bin/sh
# Offline. Synthetic files and mock programs only. The three parts share one niced core.
# Optional argument: a file for the comparison table as JSON.
cd "$(dirname "$0")" || exit 1
mkdir -p .work
out=$(mktemp -d -p .work) || exit 1
run() {
    env -i HOME="$HOME" PATH=/usr/bin LANG=C.UTF-8 taskset -c 3 nice -n 19 \
        prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IB "$@"
}
run tests/test_openpath.py > "$out/tests" 2>&1 & tests=$!
run tests/mutants.py > "$out/mutants" 2>&1 & mutants=$!
run matrix.py "$@" > "$out/matrix" 2>&1 & matrix=$!
status=0
wait $tests || status=1
wait $mutants || status=1
wait $matrix || status=1
cat "$out/tests" "$out/mutants" "$out/matrix"
rm -r "$out"
rmdir .work 2>/dev/null
exit $status
