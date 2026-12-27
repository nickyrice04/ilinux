#!/bin/sh
# Run independent parts at once, all on one niced core. Most of the time is spent waiting.
cd "$(dirname "$0")" || exit 2
out=$(mktemp -d ./.out-XXXXXX) || exit 2
trap 'rm -r "$out"' EXIT
jobs=
for part in Completed Helpers Mutants Existing \
  Interrupted.test_the_problem_is_real Interrupted.test_launcher_killed Interrupted.test_terminal_closed_and_terminated \
  Interrupted.test_on_top_of_pending_patch Interrupted.test_codec_that_ignores_requests \
  Interrupted.test_second_hangup_during_cleanup; do
  taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- \
    python3 -IB test_lifetime.py "$part" >"$out/$part" 2>&1 &
  jobs="$jobs $!:$part"
done
failed=0
for job in $jobs; do
  if wait "${job%%:*}"; then state=ok; else state=FAILED; failed=1; fi
  echo "${job#*:}  $state  $(grep '^Ran' "$out/${job#*:}")"
  [ "$state" = ok ] || cat "$out/${job#*:}"
done
exit $failed
