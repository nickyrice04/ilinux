#!/bin/bash
# Stop and remove automatic brightness, forget what it learned, and put back the levels from before the installation. No root, no logout.
. "$(dirname "$(realpath "$0")")/common.sh"
[ -e "$STATE/files" ] || { echo "not installed, nothing to undo"; exit 0; }
systemctl --user disable --now --quiet $S 2>/dev/null || true; left=0
while read -r _ f; do [ -e "$f" ] || continue; if mine "$f"; then rm -f "$f"; else echo "kept, it was edited: $f"; left=1; fi; done < "$STATE/files"
systemctl --user daemon-reload
if read -r s k 2>/dev/null < "$STATE/before"; then
  [ "$s" -lt 6 ] || brightnessctl -q -d apple-panel-bl set "$s"
  # While eyelinux-kbdlight holds the keys dark it brings its own level back; a level set now would light them with nobody there.
  [ -e "$XDG_RUNTIME_DIR/eyelinux-kbdlight.level" ] || brightnessctl -q -d kbd_backlight set "$k"
fi
rm -f "$STATE/curve" "$STATE/curve.new" "$STATE/before" "$STATE/files.new" "$XDG_RUNTIME_DIR/eyelinux-light.lock"
if [ $left = 0 ]; then rm "$STATE/files"; rmdir "$STATE"; echo "Undone."; else echo "Undone, except for the files above."; fi
