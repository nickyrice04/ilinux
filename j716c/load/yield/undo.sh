#!/bin/bash
# Stop and remove the service. A running build is put back where it was and keeps running. No root, no logout.
. "$(dirname "$(realpath "$0")")/common.sh"
[ -e "$STATE/files" ] || { echo "not installed, nothing to undo"; exit 0; }
systemctl --user disable --now --quiet $S 2>/dev/null || true; left=0
while read -r _ f; do [ -e "$f" ] || continue; if mine "$f"; then rm -f "$f"; else echo "kept, it was edited: $f"; left=1; fi; done < "$STATE/files"
systemctl --user daemon-reload; [ ! -d "$LIB" ] || rmdir --ignore-fail-on-non-empty "$LIB"
if [ $left = 0 ]; then rm "$STATE/files"; rmdir "$STATE"; echo "Undone."; else echo "Undone, except for the files above."; fi
