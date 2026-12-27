#!/bin/bash
# Put the December 2 graphics packages back.   sudo ./undo.sh      needs root, then a logout. No reboot.
set -euo pipefail; . "$(dirname "$0")/lib.sh"
s=$(state); [ "$s" = old ] && { echo "The original graphics packages are installed. Nothing to undo."; exit 0; }
asroot; frozen && freeze_stop
if [ -d "$SAVE/old" ]; then O=$SAVE/old; while read -r sum f; do echo "$sum  $O/${f##*/}" | sha256sum --quiet -c - || die "saved package changed: ${f##*/}"; done <<<"$PIN_OLD"
else pins "$PIN_OLD" || die "package files differ from the reviewed ones"; stage "$PIN_OLD" old; O=$SAVE/old; fi
# The compatibility package holds the same file names as the original library, so it has to go first. Between these two
# commands Hyprland could not start. If this is interrupted, log in on a text console (Ctrl+Alt+F3) and run undo.sh again.
if pac -Q libdisplay-info0.3 >/dev/null 2>&1; then pac -Rdd --noconfirm libdisplay-info0.3; fi
pac -U --noconfirm --ask 4 "$O"/*.pkg.tar.xz
[ "$(state)" = old ] || die "unexpected result: $(installed)"
if [ -e "$SAVE/files.before" ]; then
  record | diff - "$SAVE/files.before" >/dev/null || die "restored files differ from the record in $SAVE/files.before"
  pac -Q | diff - "$SAVE/packages.before" >/dev/null || echo "Note: other packages have changed since apply.sh ran."
fi
echo "Original driver restored, every file matches the record. LOG OUT and back in. The saved copies stay in $SAVE."
