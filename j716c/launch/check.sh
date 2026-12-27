#!/bin/bash
# Report the state of every part. Changes nothing. Exit 1 if an installed part is damaged.
source "$(dirname "$(readlink -f "$0")")/common.sh"; bad=0; fault() { say "PROBLEM: $*"; bad=1; }
part=readahead
if [[ -e $STATE/readahead ]]; then
  same "$HERE/readahead/launch-readahead" "$RA/launch-readahead" && same "$HERE/readahead/launch-readahead.service" "$UNITS/launch-readahead.service" && [[ -L $WANT ]] || fault "a file is missing or changed, run undo.sh and apply.sh"
  n=0 m=0; while IFS= read -r f; do n=$((n + 1)); [[ -r ${f/#\~/$HOME} ]] || m=$((m + 1)); done < <(grep -hv '^#' "$RL"/*.list 2>/dev/null)
  say "installed, $((n - m)) of $n listed files exist$( ((m * 5 > n)) && echo '. Many are gone, record new lists')"
  say "last run: $(journalctl --user -b -q -o cat -u launch-readahead.service 2>/dev/null | grep MiB | tail -n 1 | grep . || echo 'not yet this session')"
else say "not installed"; fi
part=blender
if [[ -e ${BR%.json}-source.json ]]; then python3 -IB "$BT" verify "$BL" "$BR" >/dev/null && say "installed, every compiled file matches its source" || fault "compiled files and sources differ, run undo.sh blender"; else say "not installed"; fi
part=pipes
if [[ -e $DROP ]]; then same "$HERE/uwsm/dropin/10-pipes-first.conf" "$DROP" || fault "$DROP was changed"
  s=$(journalctl --user -b -q -o short-unix -u wayland-wm-app-daemon.service 2>/dev/null | awk '/Started Fast/ && !a {a=$1} /received:/ && !b {b=$1} END {if (a && b) printf "%.0f ms", (b - a) * 1000}')
  say "installed. After this login the first helper waited ${s:-unknown}"
else say "not installed"; fi
part=files-menu
if [[ -e $STATE/files-menu/localsend.py ]]; then [[ -x "$NS/Transcode" && -x "$NS/Send via LocalSend" ]] || fault "a script is missing"; [[ ! -e $NP/localsend.py ]] || fault "the Python extension is back, so there is no gain"; say "installed"; else say "not installed"; fi
exit $bad
