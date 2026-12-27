#!/bin/bash
# The daily sleep pieces on a pretend Mac: stub commands, a made-up /sys. Suspends nothing.
set -u; here=$(dirname "$(readlink -f "$0")"); W=$(mktemp -d "$here/../work/daily.XXXX"); trap 'rm -rf "$W"' EXIT
export SLEEP_ROOT=$W/root XDG_RUNTIME_DIR=$W/run SLEEP_AGAIN=1 PATH=$W/bin:/usr/bin; n=0; bad=0
mkdir -p "$W/bin" "$W/run"
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$W/bin/$1"; chmod +x "$W/bin/$1"; }
fresh() { rm -rf "$W/root" "$W/run"/*; R=$W/root; mkdir -p "$R"/{proc/sys/kernel,etc/eyelinux,sys/power/suspend_stats,sys/class/power_supply/{ac,bat},sys/bus/usb/devices/usb1,run}
  echo 7.3.0-1-79-ARCH > "$R/proc/sys/kernel/osrelease"; echo 7.3.0-1-79-ARCH > "$R/etc/eyelinux/sleep-kernels"; echo "s2idle [deep]" > "$R/sys/power/mem_sleep"
  echo 0 > "$R/sys/power/suspend_stats/success"; echo 0 > "$R/sys/power/suspend_stats/fail"; echo Mains > "$R/sys/class/power_supply/ac/type"; echo 0 > "$R/sys/class/power_supply/ac/online"; echo Battery > "$R/sys/class/power_supply/bat/type"
  echo true > "$W/lid"; echo off > "$W/keep"; echo open > "$W/after"; : > "$W/count"; : > "$W/journal"
  stub busctl "echo b \$(cat $W/lid)"; stub eyelinux-closed "grep -q on $W/keep"; stub omarchy-hw-external-monitors "[ -e $W/screen ]"; stub omarchy-shell "echo '{\"secure\":true}'"
  stub systemd-inhibit "cat $W/inhibit 2>/dev/null"; stub journalctl "cat $W/journal"
  stub systemctl "echo x >> $W/count; echo \$((\$(cat $R/sys/power/suspend_stats/success)+1)) > $R/sys/power/suspend_stats/success; [ \$(wc -l < $W/count) -ge \$(cat $W/lidafter 2>/dev/null || echo 1) ] && echo false > $W/lid; :"; rm -f "$W/screen" "$W/inhibit" "$W/lidafter"; }
t() { n=$((n+1)); if [ "$2" = "$3" ]; then :; else bad=$((bad+1)); echo "FAIL $1: got '$2', want '$3'"; fi; }
no() { t "$1" "$("$here/eyelinux-sleep" can)" "$2"; }
fresh; "$here/eyelinux-sleep" can; t "allowed" $? 0
fresh; echo 7.3.0-1-58-ARCH > "$R/proc/sys/kernel/osrelease"; no "58" "this kernel has not passed the sleep tests on this Mac"
fresh; rm "$R/etc/eyelinux/sleep-kernels"; no "no list" "this kernel has not passed the sleep tests on this Mac"
fresh; echo "[s2idle] deep" > "$R/sys/power/mem_sleep"; no "light" "deep sleep is not the default"
fresh; echo on > "$W/keep"; no "keep working" "keeps working with the lid closed"
fresh; echo on > "$W/keep"; echo x > "$W/run/eyelinux-rest.list.limit"; "$here/eyelinux-sleep" can; t "keep working, battery at its limit" $? 0
fresh; echo 1 > "$R/sys/class/power_supply/ac/online"; no "charger" "the charger is connected"
fresh; : > "$W/screen"; no "screen" "an external screen is connected"
fresh; mkdir "$R/sys/bus/usb/devices/1-2"; no "usb" "a USB device is connected"
fresh; echo "me 1000 u 1 p sleep why block" > "$W/inhibit"; no "inhibitor" "a program asked to stay awake"
fresh; echo "me 1000 u 1 p sleep why delay" > "$W/inhibit"; "$here/eyelinux-sleep" can; t "delay is fine" $? 0
fresh; echo 1 > "$R/sys/power/suspend_stats/fail"; no "failed before" "a sleep failed since the last start"
fresh; stub omarchy-shell "echo '{\"secure\":false}'"; no "not locked" "the screen is not locked"
fresh; echo false > "$W/lid"; no "lid open" "the lid is open"
fresh; "$here/eyelinux-sleep" now >/dev/null; t "sleeps once, lid opened" "$? $(wc -l < "$W/count")" "0 1"
fresh; echo 2 > "$W/lidafter"; "$here/eyelinux-sleep" now >/dev/null; t "sleeps again when woken by something else" "$? $(wc -l < "$W/count")" "0 2"
fresh; echo 99 > "$W/lidafter"; "$here/eyelinux-sleep" now >/dev/null; t "gives up when something keeps waking it" "$? $(wc -l < "$W/count")" "1 3"; no "stays off afterwards" "sleep went wrong earlier in this session: something keeps waking the Mac"
fresh; echo "PM: suspend entry (s2idle)" > "$W/journal"; "$here/eyelinux-sleep" now >/dev/null; t "light sleep ends it" "$? $(wc -l < "$W/count")" "1 1"
fresh; stub systemctl "echo x >> $W/count; echo 1 > $R/sys/power/suspend_stats/fail"; "$here/eyelinux-sleep" now >/dev/null; t "failure ends it" "$? $(wc -l < "$W/count")" "1 1"
fresh; stub systemctl "exit 1"; "$here/eyelinux-sleep" now >/dev/null; t "refused by the system" $? 1
C=$W/root/run/systemd/sleep.conf.d/zz-eyelinux-sleep.conf
fresh; "$here/sleep-allow" >/dev/null; t "allow on 79" "$(grep -c AllowSuspend=yes "$C")" 1
echo 7.3.0-1-58-ARCH > "$R/proc/sys/kernel/osrelease"; "$here/sleep-allow" >/dev/null; t "58 stays off, old file gone" "$([ -e "$C" ] && echo there || echo gone)" gone
[ $bad = 0 ] && echo "all $n checks pass"; exit $bad
