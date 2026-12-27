#!/bin/bash
# Install the encoder driver that keeps the chip's data paths at full clock while it encodes, beside the original.
# Needs sudo. Safe to repeat. Other replacement drivers in updates/ (the camera's) are left alone.
# RESTART: takes effect at the next normal restart. Do NOT reload apple_ave by hand: once the encoder has
# been used, a freshly loaded driver refuses it until a restart.
set -eEu; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
if [ -z "$TREE" ]; then
  [ "$(uname -r)" = $REL ] || die "running $(uname -r), this file is only for $REL"
  tr '\0' '\n' </proc/device-tree/compatible | grep -qx apple,j716c || die "not a J716c"
fi
is "$SRC" $NEW_SHA || die "$SRC is not the tested file"
is "$OLD" $OLD_SHA || die "the original encoder driver is not the one this was built from"
[ ! -e "$NEW" ] || is "$NEW" $NEW_SHA || die "$NEW exists and is not ours"
if is "$NEW" $NEW_SHA && [ "$(chosen)" = "$(readlink -f "$NEW")" ]; then echo "already installed"; exec ./check.sh; fi

# Keep the index files and a list of the other replacement drivers. undo.sh proves it got back to exactly these.
if [ ! -e "$NEW" ]; then
  rm -rf "$STATE"; mkdir -p "$STATE"; (cd "$M" && cp -p $INDEX "$STATE/" && sha256sum $INDEX) > "$STATE/SHA256SUMS"
  others > "$STATE/others"; [ -d "$M/updates" ] && echo yes > "$STATE/updates-existed" || echo no > "$STATE/updates-existed"
fi
[ -s "$STATE/SHA256SUMS" ] || die "half-finished install without saved index files: run ./undo.sh, then ./apply.sh"
back() { echo "putting the original back" >&2; ./undo.sh >&2 || echo "undo.sh failed, run it again" >&2; }
trap 'back' ERR
root mkdir -p "$M/updates"
root install -m644 "$SRC" "$NEW.part"; root sync "$NEW.part"; root mv -f "$NEW.part" "$NEW"
index
[ "$(chosen)" = "$(readlink -f "$NEW")" ]
# Every other module must be indexed exactly as before.
for f in modules.dep modules.alias modules.symbols modules.softdep modules.devname modules.weakdep; do
  cmp <(grep -v apple-ave.ko "$STATE/$f" | sort) <(grep -v apple-ave.ko "$M/$f" | sort)
done
needs() { grep "apple-ave.ko:" "$1/modules.dep" | cut -d: -f2 | tr ' ' '\n' | sort; }
cmp <(needs "$STATE") <(needs "$M")
trap - ERR
echo "installed: $NEW"
exec ./check.sh
