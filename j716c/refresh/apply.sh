#!/bin/bash
# GRAPHICS ONLY, AND NOT RECOMMENDED TODAY. Read README.md first.
#   sudo ./apply.sh --graphics-anyway      needs root, then a logout. No reboot.
# Moves four packages in one transaction. Mesa 27 alone would install cleanly and leave Vulkan unable to start.
set -euo pipefail; . "$(dirname "$0")/lib.sh"
[ "${1:-}" = --graphics-anyway ] || { echo "Recommendation: leave the graphics driver and the kernel alone for now (README.md). Nothing was changed."; exit 3; }
s=$(state); [ "$s" = new ] && { echo "Already applied. Nothing to do."; exit 0; }
[ "$s" = old ] || die "installed packages are not the expected set: $(installed)"
[ -n "$T" ] || [ "$(uname -r)" = 7.3.0-1-58-ARCH ] || die "tested only on kernel 58"
asroot; frozen && freeze_stop
[ -e /var/lib/pacman/db.lck ] && [ -z "$T" ] && die "another package operation is running"
pins "$PIN_NEW" && pins "$PIN_OLD" || die "package files differ from the reviewed ones"
stage "$PIN_OLD" old && stage "$PIN_NEW" new || die "could not stage the packages"
[ -e "$SAVE/files.before" ] || { record > "$SAVE/files.tmp"; mv "$SAVE/files.tmp" "$SAVE/files.before"; pac -Q > "$SAVE/packages.before"; }
pac -U --noconfirm --ask 4 "$SAVE"/new/*.pkg.tar.xz
[ "$(state)" = new ] || die "unexpected result: $(installed). Run undo.sh"
"$HERE/check.sh" || die "check failed. Run undo.sh before logging out"
echo "Done. LOG OUT and back in: running programs keep the old driver until then. Undo: sudo $HERE/undo.sh"
