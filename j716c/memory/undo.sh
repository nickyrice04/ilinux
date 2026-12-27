#!/bin/bash
# sudo ./undo.sh   Return to the state before apply.sh. Live at once, except that a running Hyprland keeps the
# guard until the next login (harmless). Leaves any file that was edited after installation and says so.
set -uo pipefail
. "$(dirname "$0")/common.sh"
[ "$(id -u)" = 0 ] || die "run with sudo"
[ -d "$STATE" ] || { echo "nothing to undo"; exit 0; }
val() { sed -n "s/^$1=//p" "$STATE/before" | head -1; }
left=0
systemctl -q disable --now eyelinux-shm.service 2>/dev/null
for m in shm:/dev/shm tmp:/tmp; do v=$(val ${m%%:*}); [ -z "$v" ] || if [ "$v" = 0 ]; then mount -o remount,size=50% ${m#*:}; else mount -o "remount,size=${v}k" ${m#*:}; fi; done
if [ "$(val earlyoom)" = installed ]; then systemctl -q disable --now earlyoom.service; pacman -R --noconfirm earlyoom > /dev/null || left=1; elif grep -qx stop "$STATE/stages"; then systemctl -q disable --now earlyoom.service; fi
while read -r sum path; do [ "$sum" = dir ] && continue; [ -e "$path" ] || continue
  if [ "$(sha256sum < "$path" | cut -c1-64)" = "$sum" ]; then rm -f "$path"; else echo "kept, it was edited: $path"; left=1; fi; done < "$STATE/files"
tac "$STATE/files" | while read -r sum path; do [ "$sum" = dir ] && rmdir --ignore-fail-on-non-empty "$path" 2>/dev/null; done
systemctl daemon-reload; as_user systemctl --user daemon-reload
if [ $left = 0 ]; then rm -rf "$STATE"; echo "Undone. The previous state is back."; else echo "Undone, except for what is listed above. State kept in $STATE."; exit 1; fi
