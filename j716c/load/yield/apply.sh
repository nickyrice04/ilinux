#!/bin/bash
# Install the service that lets builds give way to the desktop, and start it. No root, no logout, no reboot. Safe to repeat.
. "$(dirname "$(realpath "$0")")/common.sh"
[ -w /proc/pressure/cpu ] && [ -f /sys/fs/cgroup/cgroup.controllers ] || { echo "this kernel cannot tell a user program about processor pressure"; exit 1; }
w=$(systemctl --user show -P CPUWeight background.slice); [ "$w" -lt 100 ] 2>/dev/null || { echo "background.slice has weight '$w', expected less than 100. Nothing installed"; exit 1; }
for f in "$LIB/yieldd" "$UNIT"; do [ ! -e "$f" ] || mine "$f" || { echo "$f exists and is not what this script installed. Nothing changed"; exit 1; }; done
[ ! -e "$LIB/programs.txt" ] || [ -e "$STATE/files" ] || { echo "$LIB/programs.txt exists and is not ours. Nothing changed"; exit 1; }
new=$(mktemp -p "$PWD" .build.XXXXXX); trap 'rm -f "$new"' EXIT; gcc -O2 -Wall -Wextra -Werror -o "$new" yieldd.c
mkdir -p "$STATE"; touch "$STATE/files"
put() { install -Dm"$3" "$1" "$2"; { grep -vF " $2" "$STATE/files" || true; echo "$(sum "$2") $2"; } > "$STATE/new"; mv "$STATE/new" "$STATE/files"; }
systemctl --user stop $S 2>/dev/null || true
put "$new" "$LIB/yieldd" 755; put eyelinux-yield.service "$UNIT" 644
if [ ! -e "$LIB/programs.txt" ] || mine "$LIB/programs.txt"; then put programs.txt "$LIB/programs.txt" 644; else echo "kept your edited $LIB/programs.txt"; fi
systemctl --user daemon-reload; systemctl --user enable --now --quiet $S; sleep 1; ./check.sh
