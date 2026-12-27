#!/bin/bash
# Remove the trackpad driver with palm rejection. Needs sudo, works with the keyboard alone. Safe to repeat.
# RESTART: if the new driver is running it stays until the next restart. If no trackpad driver is running,
# this loads the original at once.
set -eu; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
[ ! -e "$RULE" ] || is "$RULE" $RULE_SHA || die "$RULE is not our file"
[ ! -e "$NEW" ] || is "$NEW" $NEW_SHA || die "$NEW is not our file"
# The rule first: from then on every start loads the original.
root rm -f "$RULE" "$RULE.part"; root rm -f "$NEW" "$NEW.part"
if [ -d "$DIR" ]; then root rmdir "$DIR/$REL" "$DIR" 2>/dev/null || echo "note: $DIR holds other files, kept"; fi
root sync
is "$OLD" $OLD_SHA || die "our files are gone, but the original trackpad driver is missing or changed"
plan_old || die "the next start would not load the original: $(plan)"
echo "ok      our files are gone, the next start loads the original driver"
[ -z "$TREE" ] || exit 0
case "$(loaded)" in
  $OLD_ID) echo "ok      the original driver is running";;
  "") root modprobe hid_magicmouse && echo "ok      original driver loaded";;
  *) echo "waiting for a restart: the new driver is still running";;
esac
