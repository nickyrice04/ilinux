#!/bin/bash
# Installs hardware video decoding. usage: ./apply.sh [decoder] [mpv] [chromium]     nothing named = decoder mpv
# Asks for root (sudo). No restart needed: "decoder" TURNS THE DECODER ON AT ONCE, the step that could hang the machine at worst.
# "chromium" is refused since December 26, 2026: README, "Chromium is out".
# Safe to run again. Refuses if it finds something at a target that is not ours.
source "$(dirname "$(readlink -f "$0")")/common.sh"; [ $# -gt 0 ] || set -- decoder mpv; parts "$@"
part=all; pinned || stop "a file here differs from the reviewed one (install/SHA256SUMS)"
[ -n "$TREE" ] || { sudo -n true 2>/dev/null || sudo true; [[ " $RELS " = *" $(uname -r) "* ]] || stop "checked only with the kernels $RELS"; }
put() {
  local s t m p
  while IFS=: read -r s t m p; do [ ! -e "$TREE$t" ] && [ ! -L "$TREE$t" ] || same "$s" "$t" || old "$t" || stop "$t already exists and is not ours"; done < <(mine)
  while IFS=: read -r s t m p; do same "$s" "$t" || root install -D -m "$m" "$s" "$TREE$t"; done < <(mine)
}
decoder() {
  put; root install -d -m 755 "$TREE$KEEP"; id -un | root tee "$TREE$KEEP/user" >/dev/null
  [ -n "$TREE" ] && { say "installed in $TREE"; return; }
  sudo -n udevadm control --reload; sudo -n systemctl daemon-reload; sudo -n systemctl enable --quiet eyelinux-video.service
  if bound && [ -e /dev/video-dec0 ]; then say "already on"; return; fi
  sudo -n systemctl restart eyelinux-video.service; for _ in $(seq 50); do [ -e /dev/video-dec0 ] && [ -e /dev/media-dec0 ] && break; sleep .1; done
  bound && [ -e /dev/video-dec0 ] || stop "the decoder did not come on: $(journalctl -q -b -o cat -u eyelinux-video | tail -n 1). Everything still plays in software. ./undo.sh removes it"
  say "on now, and at every start"
}
mpv() {
  [ "$(part=decoder; here)" = yes ] || stop "install the decoder part first"
  if [ -e "$MPVC" ] && ! cmp -s install/mpv.conf "$MPVC"; then stop "$MPVC already exists. Add the lines from $PWD/install/mpv.conf by hand"; fi
  put; [ -e "$MPVC" ] || install -D -m 644 install/mpv.conf "$MPVC"; say "installed, used from the next video"
}
chromium() {
  # Since version 159 Chromium would decode in its graphics process, which has no filter on this laptop. See README, "Chromium is out".
  stop "not offered: Chromium no longer decodes in a separate, locked-down process on Linux"
  [ "$(part=decoder; here)" = yes ] || stop "install the decoder part first"
  [ -d /var/lib/pacman/local/chromium-159.0.8154.112-1 ] || stop "checked only with Chromium 159.0.8154.112-1"
  put; say "$(install/chromium-flags on)"; say "Close every Chromium and web app window once to use it. Orca and other apps are not touched"
}
for part in "$@"; do "$part"; done
