#!/bin/bash
# Removes hardware video decoding again. usage: ./undo.sh [chromium] [mpv] [decoder]     nothing named = everything
# Asks for root (sudo). No restart needed. Files that were changed since are left alone and named.
source "$(dirname "$(readlink -f "$0")")/common.sh"; [ $# -gt 0 ] || set -- chromium mpv decoder; parts "$@"
[ -n "$TREE" ] || sudo -n true 2>/dev/null || sudo true
gone() {
  local s t m p left=0
  while IFS=: read -r s t m p; do
    [ -e "$TREE$t" ] || continue
    if same "$s" "$t"; then root rm -f "$TREE$t"; else say "$t was changed since, left alone"; left=1; fi
  done < <(mine)
  root rmdir "$TREE$OWN/dri" "$TREE$OWN" 2>/dev/null || true; return $left
}
chromium() { say "$(install/chromium-flags off)"; gone && say "removed. Running Chromium windows keep it until they are closed" || bad=1; }
mpv() {
  if [ -e "$MPVC" ]; then if cmp -s install/mpv.conf "$MPVC"; then rm -f "$MPVC"; else say "$MPVC was changed since, left alone"; bad=1; fi; fi
  gone && say "removed" || bad=1
}
decoder() {
  [ ! -e "$TREE$OWN/dri" ] || stop "remove mpv first"; [ ! -e "$TREE$OWN/chromium-zygote" ] || stop "remove chromium first"
  if [ -z "$TREE" ]; then
    sudo -n systemctl disable --quiet --now eyelinux-video.service 2>/dev/null || true
    if bound; then
      if [ "$(cat /sys/module/apple_avd/refcnt)" = 0 ]; then echo 2309080000.avd | sudo -n tee $DEV/driver/unbind >/dev/null; else say "a program is using the decoder, so it stays on until it is closed and the laptop restarts"; fi
    fi
  fi
  root rm -f "$TREE$KEEP/tries" "$TREE$KEEP/user"; root rmdir "$TREE$KEEP" 2>/dev/null || true; gone && say "removed" || bad=1
  [ -n "$TREE" ] || { sudo -n systemctl daemon-reload; sudo -n udevadm control --reload; }
}
bad=0; for part in "$@"; do "$part"; done; exit $bad
