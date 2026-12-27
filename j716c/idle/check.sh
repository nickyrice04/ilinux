#!/bin/bash
# Read-only. Exit 0 when the change is fully in place.
. "$(dirname "$0")/common.sh"
bad=0
say() { printf '%-8s %s\n' "$1" "$2"; [[ $1 == ok ]] || bad=1; }
while IFS='|' read -r src dst mode owner; do
  if cmp -s "$src" "$dst" 2>/dev/null; then say ok "$dst"; else say MISSING "$dst"; fi
done < <(files "$change")
case $change in
  kbdlight)
    if systemctl --user is-active -q eyelinux-kbdlight.service; then say ok "service running"; else say STOPPED "eyelinux-kbdlight.service"; fi
    if systemctl --user is-enabled -q eyelinux-kbdlight.service; then say ok "starts at login"; else say DISABLED "eyelinux-kbdlight.service"; fi ;;
  cpuidle)
    want=$(awk '$1=="w"{print $NF}' "$here/etc/eyelinux-cpuidle.conf"); now=$(cat "$gov")
    if [[ $now == "$want" ]]; then say ok "governor $now"; else say WRONG "governor $now, wanted $want"; fi ;;
  wifi-ps)
    "$R/usr/local/lib/eyelinux/eyelinux-wifi-ps" status 2>/dev/null || say MISSING "helper" ;;
esac
exit $bad
