#!/bin/sh
# Run every test. The parts are independent and mostly wait, so they share one niced core at once.
cd "$(dirname "$0")" || exit 2
out=$(mktemp -d ./.out-XXXXXX) || exit 2
trap 'rm -r "$out"' EXIT
small='taskset -c 3 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 --'
$small python3 -IB build.py check || exit 1
parts=$($small python3 -IB - <<'PY'
import sys, unittest
sys.path.insert(0, '.')
import test_compose as t
for name in ('Killed', 'Cancelled', 'Exports', 'Suites'):
    for test in unittest.defaultTestLoader.getTestCaseNames(getattr(t, name)):
        print(name + '.' + test)
print('Helpers', 'Mutants', sep='\n')
PY
) || exit 2
mkdir "$out/trees" && $small python3 -IB test_compose.py prepare "$PWD/$out/trees" || exit 1
export TREES="$PWD/$out/trees"
jobs=
for part in $parts; do
  $small python3 -IB test_compose.py "$part" >"$out/$part" 2>&1 &
  jobs="$jobs $!:$part"
done
failed=0
for job in $jobs; do
  if wait "${job%%:*}"; then state=ok; else state=FAILED; failed=1; fi
  echo "$state  ${job#*:}  $(grep '^Ran' "$out/${job#*:}")"
  [ "$state" = ok ] || tail -n 40 "$out/${job#*:}"
done
exit $failed
