#!/bin/bash
# Put back exactly what was there. No root. usage: undo.sh [part ...]     nothing named = every installed part
source "$(dirname "$(readlink -f "$0")")/common.sh"
gone() { [[ ! -e $2 ]] || { same "$1" "$2" || stop "$2 was changed since, left alone"; rm -f "$2"; }; }
tidy() { rmdir --ignore-fail-on-non-empty -p "$1" 2>/dev/null || true; }
readahead() {
  [[ -e $STATE/readahead ]] || { say "not installed"; return; }
  systemctl --user disable --quiet launch-readahead.service 2>/dev/null || true
  gone "$HERE/readahead/launch-readahead.service" "$UNITS/launch-readahead.service"; gone "$HERE/readahead/launch-readahead" "$RA/launch-readahead"
  for f in "$HERE"/readahead/lists/*.list; do rm -f "$RL/${f##*/}"; done
  if [[ -d $RL ]]; then rmdir "$RL" 2>/dev/null || say "your own lists are still in $RL"; fi
  [[ ! -d $RA ]] || rmdir "$RA"; rm -f "$STATE/readahead"; reload; say "removed"
}
blender() {
  [[ -e ${BR%.json}-source.json ]] || { say "not installed"; return; }
  ! pgrep -f "$BL/usr/bin/blender" >/dev/null || stop "close Blender first"
  python3 -IB "$BT" undo "$BL" "$BR" >/dev/null || stop "see: python3 -IB $BT undo $BL $BR"
  say "removed, the folder matches its original record"
}
pipes() { [[ -e $DROP ]] || { say "not installed"; return; }; gone "$HERE/uwsm/dropin/10-pipes-first.conf" "$DROP"; rmdir "${DROP%/*}" 2>/dev/null || true; reload; say "removed"; }
files-menu() {
  [[ -d $STATE/files-menu ]] || { say "not installed"; return; }
  for f in localsend.py transcode.py; do [[ ! -e $STATE/files-menu/$f ]] || { [[ ! -e $NP/$f ]] || stop "$NP/$f exists again, left alone"; mv "$STATE/files-menu/$f" "$NP/$f"; }; done
  for f in "Send via LocalSend" Transcode; do gone "$HERE/files-menu/$f" "$NS/$f"; done
  rmdir "$STATE/files-menu"; say "Python menu entries restored. Close all Files windows once"
}
for part in "${@:-readahead blender pipes files-menu}"; do for part in $part; do
  case $part in readahead | blender | pipes | files-menu) "$part" ;; *) echo "unknown part: $part" >&2; exit 2 ;; esac
done; done
rmdir "$STATE" 2>/dev/null || true
