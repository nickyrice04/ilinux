#!/bin/bash
# Install the trackpad driver with palm rejection beside the original. Needs sudo. Safe to repeat.
# RESTART: takes effect at the next normal restart. Nothing is loaded or reloaded now.
set -eEu; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
if [ -z "$TREE" ]; then
  [ "$(uname -r)" = $REL ] || die "running $(uname -r), this file is only for $REL"
  tr '\0' '\n' </proc/device-tree/compatible | grep -qx apple,j716c || die "not a J716c"
fi
is "$SRC" $NEW_SHA || die "$SRC is not the tested file"
is "$SRCRULE" $RULE_SHA || die "$SRCRULE is not the tested file"
is "$OLD" $OLD_SHA || die "the original trackpad driver is not the one this was built from"
[ ! -e "$NEW" ] || is "$NEW" $NEW_SHA || die "$NEW exists and is not ours"
[ ! -e "$RULE" ] || is "$RULE" $RULE_SHA || die "$RULE exists and is not ours"
[ ! -e "$DIR" ] || [ -z "$(find "$DIR" -mindepth 1 ! -path "$DIR/$REL" ! -path "$NEW" ! -path "$NEW.part")" ] || die "unexpected files in $DIR"
[ -e "$RULE" ] || plan_old || die "something else already changes how the trackpad driver is loaded: $(plan)"
trap 'echo "putting everything back" >&2; ./undo.sh >&2 || echo "undo.sh failed, run it again" >&2' ERR
# The driver first, the rule that uses it last: at every moment in between, a start loads the original.
root mkdir -p "$DIR/$REL"
root install -m644 "$SRC" "$NEW.part"; root sync "$NEW.part"; root mv -f "$NEW.part" "$NEW"
root install -m644 "$SRCRULE" "$RULE.part"; root sync "$RULE.part"; root mv -f "$RULE.part" "$RULE"
plan_new; plan | grep -q "hid-apple-mtp-haptic.ko"
trap - ERR
echo "installed: $NEW"
exec ./check.sh
