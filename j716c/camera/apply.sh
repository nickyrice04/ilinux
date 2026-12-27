#!/bin/bash
# Install the camera driver with the first-use fix, beside the original. Needs sudo. Safe to repeat.
# RESTART: takes effect at the next normal restart. Do NOT reload apple_isp by hand to skip it: once the
# camera has been used, a freshly loaded driver may refuse it until a restart.
set -eEu; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
if [ -z "$TREE" ]; then
  [ "$(uname -r)" = $REL ] || die "running $(uname -r), this file is only for $REL"
  tr '\0' '\n' </proc/device-tree/compatible | grep -qx apple,j716c || die "not a J716c"
fi
is "$SRC" $NEW_SHA || die "$SRC is not the tested file"
is "$OLD" $OLD_SHA || die "the original camera driver is not the one this was built from"
if [ -d "$M/updates" ]; then
  other=$(find "$M/updates" -mindepth 1 ! -path "$NEW" ! -path "$NEW.part" | head -1); [ -z "$other" ] || die "unexpected file $other"
  [ ! -e "$NEW" ] || is "$NEW" $NEW_SHA || die "$NEW exists and is not ours"
fi
if is "$NEW" $NEW_SHA && [ "$(chosen)" = "$(readlink -f "$NEW")" ]; then echo "already installed"; exec ./check.sh; fi

# Keep the index files as they were. undo.sh proves it got back to exactly these.
[ -e "$NEW" ] || { rm -rf "$STATE"; mkdir -p "$STATE"; (cd "$M" && cp -p $INDEX "$STATE/" && sha256sum $INDEX) > "$STATE/SHA256SUMS"; }
[ -s "$STATE/SHA256SUMS" ] || die "half-finished install without saved index files: run ./undo.sh, then ./apply.sh"
back() { echo "putting the original back" >&2; ./undo.sh >&2 || echo "undo.sh failed, run it again" >&2; }
trap 'back' ERR
root mkdir -p "$M/updates"
root install -m644 "$SRC" "$NEW.part"; root sync "$NEW.part"; root mv -f "$NEW.part" "$NEW"
index
[ "$(chosen)" = "$(readlink -f "$NEW")" ]
# Every other module must be indexed exactly as before.
for f in modules.dep modules.alias modules.symbols modules.softdep modules.devname modules.weakdep; do
  cmp <(grep -v apple-isp "$STATE/$f" | sort) <(grep -v apple-isp "$M/$f" | sort)
done
needs() { grep "apple-isp.ko:" "$1/modules.dep" | cut -d: -f2 | tr ' ' '\n' | sort; }
cmp <(needs "$STATE") <(needs "$M")
trap - ERR
echo "installed: $NEW"
exec ./check.sh
