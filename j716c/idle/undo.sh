#!/bin/bash
# Removes one change and puts back what was there before.
. "$(dirname "$0")/common.sh"
while IFS='|' read -r src dst mode owner; do
  if [[ -e $dst ]]; then cmp -s "$src" "$dst" || die "$dst was edited after installing; move it away first"; fi
done < <(files "$change")

case $change in
  kbdlight) systemctl --user disable --now eyelinux-kbdlight.service 2>/dev/null || true ;;  # stopping turns the light back on
  wifi-ps) [[ -x $R/usr/local/lib/eyelinux/eyelinux-wifi-ps ]] && root "$R/usr/local/lib/eyelinux/eyelinux-wifi-ps" off ;;
esac
while IFS='|' read -r src dst mode owner; do
  [[ -e $dst ]] || continue
  if [[ $owner == root ]]; then root rm -- "$dst"; else rm -- "$dst"; fi
done < <(files "$change")
case $change in
  kbdlight) systemctl --user daemon-reload ;;
  cpuidle) if [[ -s $state/cpuidle.before ]]; then root tee "$gov" < "$state/cpuidle.before" > /dev/null; fi ;;
  wifi-ps)
    root udevadm control --reload
    root rmdir "$R/usr/local/lib/eyelinux" "$R/etc/eyelinux" 2>/dev/null || true ;;
esac
rm -f "$state/$change.applied" "$state/$change.before"
rmdir "$state" "$(dirname "$state")" 2>/dev/null || true
echo "undone: $change"
