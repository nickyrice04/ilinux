#!/bin/bash
# Remove the faster encoder driver and return the module folder to exactly what it was. Needs sudo. Safe to repeat.
# RESTART: if the faster driver is running it stays until the next restart. This never loads or unloads a driver.
# If the camera driver in updates/ was added or removed since, only this driver's part is undone, and it says so.
set -eu; cd "$(dirname "$(readlink -f "$0")")"; . ./lib.sh
is "$OLD" $OLD_SHA || die "the original encoder driver is missing or changed, leaving everything as it is"
if [ -e "$NEW" ]; then is "$NEW" $NEW_SHA || die "$NEW is not our file"; fi
root rm -f "$NEW" "$NEW.part"
if [ -d "$M/updates" ] && [ "$(cat "$STATE/updates-existed" 2>/dev/null)" != yes ]; then root rmdir "$M/updates" 2>/dev/null || true; fi
index
[ "$(chosen)" = "$(readlink -f "$OLD")" ] || die "the index does not point at the original driver"
if [ -s "$STATE/SHA256SUMS" ]; then
  if [ "$(others)" = "$(cat "$STATE/others")" ]; then
    (cd "$M" && sha256sum --quiet -c "$STATE/SHA256SUMS") && echo "ok      module index identical to before" || die "the module index differs from the saved one in $STATE"
  else echo "note: other files in $M/updates changed since the install, so the index is new and cannot be compared"; fi
fi
echo "ok      the next start loads the original driver"
[ -z "$TREE" ] || exit 0
case "$(loaded)" in
  $OLD_ID) echo "ok      the original driver is running";;
  "") echo "no encoder driver is running: restart to get the original";;
  *) echo "waiting for a restart: the faster driver is still running";;
esac
