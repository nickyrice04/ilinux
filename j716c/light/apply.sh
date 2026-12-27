#!/bin/bash
# Install automatic brightness and start it. No root, no logout, no restart. Safe to repeat. Refuses while the light sensor gives no reading.
. "$(dirname "$(realpath "$0")")/common.sh"
f=$(sensor) || { echo "This Mac's light sensor is not there. Nothing installed."; exit 1; }
# The driver looks for a newly installed calibration at most every 5 s, so ask a few times.
lux=; for i in 1 2 3; do lux=$(cat "$f" 2>/dev/null) && [ -n "$lux" ] && break; lux=; [ $i = 3 ] || sleep "${LIGHT_WAIT:-5.5}"; done
[ -n "$lux" ] || { echo "Not yet: the light sensor gives no reading. It needs its calibration from macOS first, see ../mactrip/README.md (two minutes in macOS, then ../mactrip/install.sh). Nothing was installed or changed."; exit 1; }
for p in wluma clight; do ! pgrep -x "$p" >/dev/null || { echo "$p already sets the brightness by itself. Stop it first. Nothing installed."; exit 1; }; done
for x in "$BIN" "$UNIT" "$CONF"; do [ ! -e "$x" ] || mine "$x" || { [ "$x" = "$CONF" ] && [ -e "$STATE/files" ]; } || { echo "$x exists and is not what this script installed. Nothing changed."; exit 1; }; done
make -s eyelinux-light
mkdir -p "$STATE"; touch "$STATE/files"; held=$XDG_RUNTIME_DIR/eyelinux-kbdlight.level      # the keys are dark because nobody is typing: this is their real level
[ -e "$STATE/before" ] || echo "$(cat "$SCREEN") $(cat "$held" 2>/dev/null || cat "$KEYS")" > "$STATE/before"
put() { install -Dm"$3" "$1" "$2"; { grep -vF " $2" "$STATE/files" || true; echo "$(sum "$2") $2"; } > "$STATE/files.new"; mv "$STATE/files.new" "$STATE/files"; }
if ! cmp -s eyelinux-light "$BIN" || ! cmp -s eyelinux-light.service "$UNIT"; then systemctl --user stop $S 2>/dev/null || true; put eyelinux-light "$BIN" 755; put eyelinux-light.service "$UNIT" 644; systemctl --user daemon-reload; fi
if [ ! -e "$ENDS" ]; then echo "note: ./live-room.sh has not been run, so the built-in curve is used"
elif [ ! -e "$CONF" ] || mine "$CONF"; then cmp -s "$ENDS" "$CONF" || { put "$ENDS" "$CONF" 644; systemctl --user try-restart $S 2>/dev/null || true; }
else echo "kept your edited $CONF"; fi
systemctl --user enable --now --quiet $S; sleep "${LIGHT_WAIT:-2}"; exec ./check.sh
