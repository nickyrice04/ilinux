#!/bin/bash
# ./check.sh   Read-only, no root. Prints what is in force now. Exit 1 if an applied stage is not working.
. "$(dirname "$0")/common.sh"
bad=0; pending=0
ok() { printf '  %-52s %s\n' "$1" "$2"; }
want() { if [ "$2" = 1 ]; then ok "$1" "ok   $3"; else ok "$1" "BAD  $3"; bad=1; fi; }
later() { ok "$1" "waiting: $2"; pending=1; }
has() { grep -qx "$1" $STATE/stages 2>/dev/null; }
t() { [ "$@" ] && echo 1 || echo 0; }
gib() { awk -v b="$1" 'BEGIN{printf "%.1f GiB",b/1073741824}'; }
echo "Memory safety on $(uname -r)"
p=$(pgrep -xo Hyprland)
if has stop; then echo "stop"
  want "earlyoom running" "$(t "$(systemctl is-active earlyoom.service)" = active)" "$(systemctl show earlyoom.service -p ExecStart --value | grep -o -- '-m [0-9.,]*' | head -1 | sed 's/-m \([0-9.]*\),\([0-9.]*\)/acts below \1% free, forces below \2%/')"
  want "starts at boot" "$(t "$(systemctl is-enabled earlyoom.service 2>/dev/null)" = enabled)" ""
  want "a stopped program does not take its parent along" "$(t "$(as_user systemctl --user show -p DefaultOOMPolicy --value)" = continue)" ""
  [ -z "$p" ] || { u=$(cut -d: -f3 "/proc/$p/cgroup"); want "nor does it end the session" "$(t "$(as_user systemctl --user show -p OOMPolicy --value "${u##*/}")" = continue)" ""; }
fi
if has guard; then echo "guard"
  want "library installed" "$(t -r $LIB)" ""
  if [ -z "$p" ]; then later "loaded in Hyprland" "Hyprland is not running"; elif guard_live; then want "loaded in Hyprland" 1 ""; want "Hyprland kill score" "$(t "$(cat "/proc/$p/oom_score_adj")" = 100)" "$(cat "/proc/$p/oom_score_adj"), other programs 200"; want "keymap files outside /dev/shm" "$(t "$(ls -l "/proc/$p/fd" 2>/dev/null | grep -c ' /dev/shm/')" = 0)" ""
  else later "loaded in Hyprland" "log out and in again"; fi
fi
if has sizes; then echo "sizes"
  k=$(sizepct /tmp); want "/tmp limit" "$(t "$k" -gt 0 -a "$k" -lt $(( $(memkb) * 26 / 100 )))" "$(gib $((k*1024)))"
  want "/dev/shm limit is set at boot" "$(t "$(systemctl is-enabled eyelinux-shm.service 2>/dev/null)" = enabled)" ""
  k=$(sizepct /dev/shm); if [ "$k" = 0 ] || [ "$k" -ge $(( $(memkb) * 13 / 100 )) ]; then later "/dev/shm limit" "lowered at the next boot, once Hyprland runs with the guard"
  elif pgrep -x Hyprland > /dev/null && ! guard_live; then want "/dev/shm limit" 0 "$(gib $((k*1024))), but the running Hyprland does not have the guard"; else want "/dev/shm limit" 1 "$(gib $((k*1024)))"; fi
fi
[ -s $STATE/stages ] || { echo "nothing applied"; exit 0; }
[ $bad = 0 ] && { [ $pending = 0 ] && echo "All in force." || echo "All correct, some parts waiting as shown."; }; exit $bad
