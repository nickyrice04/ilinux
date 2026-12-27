#!/bin/bash
# Remove the fixed camera driver and return the module folder to exactly what it was. Needs sudo. Safe to repeat.
# RESTART: if the fixed driver is running it stays until the next restart. If no camera driver is running
# (the fixed one failed to load), this loads the original at once.
set -eu; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
is "$OLD" $OLD_SHA || die "the original camera driver is missing or changed, leaving everything as it is"
if [ -e "$NEW" ]; then is "$NEW" $NEW_SHA || die "$NEW is not our file"; fi
root rm -f "$NEW" "$NEW.part"
if [ -d "$M/updates" ]; then root rmdir "$M/updates" 2>/dev/null || echo "note: $M/updates holds other files, kept"; fi
index
[ "$(chosen)" = "$(readlink -f "$OLD")" ] || die "the index does not point at the original driver"
if [ -s "$STATE/SHA256SUMS" ]; then
  (cd "$M" && sha256sum --quiet -c "$STATE/SHA256SUMS") && echo "ok      module index identical to before" || die "the module index differs from the saved one in $STATE"
fi
echo "ok      the next start loads the original driver"
[ -z "$TREE" ] || exit 0
case "$(loaded)" in
  $OLD_ID) echo "ok      the original driver is running";;
  "") root modprobe apple_isp && echo "ok      original driver loaded";;
  *) echo "waiting for a restart: the fixed driver is still running";;
esac
