#!/bin/bash
# For the coordinator. Changes only the project folder summit/kernel (the trial tool), nothing on the system and nothing in /boot.
#   apply.sh apply   save today's tool, add the two changes, move in the two finished bundles, make the plans
#   apply.sh undo    put the saved tool and bundle back
# The 79 files staged on December 21 belong to the old plan. Take them back with the root-owned old copy first (see RUNBOOK.md).
set -euo pipefail
here=$(dirname "$(readlink -f "$0")"); K=$(readlink -f "$here/../../../kernel"); W=$here/../work/kt; OLD=d6e7c4ad830dbdc7939eaec54feee7e560b4eba6b817e6b1028159def535dc9f; NEW=19581a7c6b572e0182626ad0ccb6ab9b05f210c70758a22a82386777774b008f; SAVED=$K/archive/ktrial-${OLD:0:12}
digest() { (cd "$K" && python3 -I -B -c "import sys; sys.path.insert(0, '.'); from ktrial.cli import tool_digest; print(tool_digest())"); }
case ${1:-} in
  apply) [ "$(digest)" = "$OLD" ] || { echo "the trial tool is not the one this was made for"; exit 1; }; [ ! -e "$SAVED" ] || { echo "$SAVED exists"; exit 1; }
    mkdir -p "$SAVED"; cp -a "$K/ktrial" "$K/ktrial.py" "$K/tests" "$SAVED/"; mv "$K/bundles/eye79" "$SAVED/eye79"
    patch -d "$K/../.." -p1 --no-backup-if-mismatch < "$here/ktrial-79.patch"; [ "$(digest)" = "$NEW" ] || { echo "unexpected result, run undo"; exit 1; }
    mv "$W/bundles/eye79" "$W/bundles/eye79c" "$K/bundles/"; cd "$K"
    for b in eye79 eye79c; do python3 -I -B ktrial.py verify-bundle bundles/$b; done
    python3 -I -B ktrial.py plan bundles/eye79 --policy guarded-sep; python3 -I -B ktrial.py plan bundles/eye79c --policy guarded-sep --allow-local
    echo "Now the tests: cd $K && python3 -I -B -m unittest discover -s tests -p 'test_*.py'  (two minutes, under the lab lock)";;
  undo) [ -d "$SAVED/eye79" ] || { echo "nothing to undo"; exit 1; }; mv "$K/bundles/eye79" "$K/bundles/eye79c" "$W/bundles/" 2>/dev/null || true
    rm -rf "$K/ktrial" "$K/tests"; cp -a "$SAVED/ktrial" "$SAVED/tests" "$K/"; mv "$SAVED/eye79" "$K/bundles/eye79"; rm -rf "$SAVED"; [ "$(digest)" = "$OLD" ] && echo "old tool back";;
  *) sed -n 2,5p "$0"; exit 2;;
esac
