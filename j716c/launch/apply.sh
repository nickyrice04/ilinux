#!/bin/bash
# Faster launches. No root, no logout. Safe to run again.
# usage: apply.sh [blender] [readahead] [pipes] [files-menu]     nothing named = blender readahead
# Each part saves what it replaces, and refuses if it finds something it does not expect.
# files-menu moves two right-click entries, and pipes helps only the background helpers, so both have to be asked for by name.
source "$(dirname "$(readlink -f "$0")")/common.sh"
put() {                                                  # put SOURCE TARGET MODE: install a new file, never over someone else's
  if [[ -e $2 || -L $2 ]]; then same "$1" "$2" || stop "$2 already exists and is not ours"; fi
  install -D -m "$3" "$1" "$2"
}
readahead() {
  if [[ -e $RL ]] && ! diff -rq "$HERE/readahead/lists" "$RL" >/dev/null && [[ ! -e $STATE/readahead ]]; then stop "$RL already exists and is not ours"; fi
  put "$HERE/readahead/launch-readahead" "$RA/launch-readahead" 755
  mkdir -p "$STATE"; touch "$STATE/readahead"
  for f in "$HERE"/readahead/lists/*.list; do [[ -e $RL/${f##*/} ]] || install -D -m 644 "$f" "$RL/${f##*/}"; done
  put "$HERE/readahead/launch-readahead.service" "$UNITS/launch-readahead.service" 644
  reload; systemctl --user enable --quiet launch-readahead.service
  say "installed. Works from the next login. To use it now: systemctl --user start launch-readahead"
}
blender() {
  [[ -d $BL ]] || { say "Blender 5.2.3 is not installed, nothing to do"; return; }
  sha256sum --quiet -c - <<<"$BT_SHA  $BT" >/dev/null 2>&1 || stop "$BT is not the reviewed tool"
  [[ -e ${BR%.json}-source.json ]] && { say "already done"; return; }
  ! pgrep -f "$BL/usr/bin/blender" >/dev/null || stop "close Blender first"
  python3 -IB "$BT" add "$BL" "$BR" >/dev/null || stop "the tool refused, nothing changed"
  say "compiled Python files added. Works from the next Blender start"
}
pipes() {
  grep -q 'sleep 1' /usr/bin/uwsm-app || { say "not needed, this uwsm no longer waits"; return; }
  put "$HERE/uwsm/dropin/10-pipes-first.conf" "$DROP" 644
  reload; say "installed. Works from the next login. The running launcher service was not restarted"
}
files-menu() {
  mkdir -p "$STATE/files-menu"
  for f in localsend.py transcode.py; do
    [[ -e $NP/$f ]] || continue
    grep -q "^$(sha256sum < "$NP/$f" | cut -d' ' -f1)  $f$" "$HERE/files-menu.sha256" || stop "$NP/$f was edited, left alone"
  done
  for f in "Send via LocalSend" Transcode; do put "$HERE/files-menu/$f" "$NS/$f" 755; done
  for f in localsend.py transcode.py; do [[ ! -e $NP/$f ]] || mv "$NP/$f" "$STATE/files-menu/$f"; done
  say "menu entries moved to Files > Scripts. Close all Files windows once"
}
for part in "${@:-blender readahead}"; do for part in $part; do
  case $part in readahead | blender | pipes | files-menu) "$part" ;; *) echo "unknown part: $part" >&2; exit 2 ;; esac
done; done
