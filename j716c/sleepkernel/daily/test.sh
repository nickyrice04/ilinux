#!/bin/bash
# The daily sleep pieces on a pretend Mac: stub commands, a made-up /sys. Suspends nothing.
set -u; here=$(dirname "$(readlink -f "$0")"); W=$(mktemp -d "$here/work.XXXX"); trap 'rm -rf "$W"' EXIT
export SLEEP_ROOT=$W/root XDG_RUNTIME_DIR=$W/run SLEEP_AGAIN=1 PATH=$W/bin:/usr/bin; n=0; bad=0
mkdir -p "$W/bin" "$W/run"
stub() { printf '#!/bin/bash\n%s\n' "$2" > "$W/bin/$1"; chmod +x "$W/bin/$1"; }
fresh() { rm -rf "$W/root" "$W/run"/*; R=$W/root; mkdir -p "$R"/{proc/sys/kernel,etc/eyelinux,sys/power/suspend_stats,sys/class/power_supply/{ac,bat},sys/bus/usb/devices/usb1,run}
  echo 7.3.0-1-100-eye1-ARCH > "$R/proc/sys/kernel/osrelease"; echo 7.3.0-1-100-eye1-ARCH > "$R/etc/eyelinux/sleep-kernels"; echo "s2idle [deep]" > "$R/sys/power/mem_sleep"
  echo 0 > "$R/sys/power/suspend_stats/success"; echo 0 > "$R/sys/power/suspend_stats/fail"; echo Mains > "$R/sys/class/power_supply/ac/type"; echo 0 > "$R/sys/class/power_supply/ac/online"; echo Battery > "$R/sys/class/power_supply/bat/type"
  echo true > "$W/lid"; echo off > "$W/keep"; echo open > "$W/after"; : > "$W/count"; : > "$W/journal"
  stub busctl "echo b \$(cat $W/lid)"; stub eyelinux-closed "grep -q on $W/keep"; stub omarchy-hw-external-monitors "[ -e $W/screen ]"; stub omarchy-shell "echo '{\"secure\":true}'"
  stub lsblk "echo '{\"blockdevices\":[]}'"; stub eyelinux-quiet :; rm -f "$W/busy" "$W/mnt"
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
fresh; echo 1 > "$R/sys/class/power_supply/ac/online"; "$here/eyelinux-sleep" can; t "charger does not prevent it" $? 0
fresh; : > "$W/screen"; no "screen" "an external screen is connected"
fresh; mkdir "$R/sys/bus/usb/devices/1-2"; "$here/eyelinux-sleep" can; t "a USB device does not prevent it" $? 0
# Sound and disks
snd() { mkdir -p "$R/proc/asound/card1/pcm1p/sub0"; echo "state: RUNNING" > "$R/proc/asound/card1/pcm1p/sub0/status"; }
fresh; snd; SLEEP_SILENT=2 "$here/eyelinux-sleep" now >/dev/null; t "never sleeps with the sound card open" "$? $(wc -l < "$W/count")" "1 0"
fresh; snd; stub eyelinux-quiet "rm $R/proc/asound/card1/pcm1p/sub0/status"; "$here/eyelinux-sleep" now >/dev/null; t "sound that starts late is cut, then it sleeps" "$? $(wc -l < "$W/count")" "0 1"
disk() { fresh; mkdir -p "$R/dev/disk/by-uuid"; : > "$R/dev/disk/by-uuid/AB-CD"; echo /run/media/x > "$W/mnt"
  stub lsblk "echo '{\"blockdevices\":[{\"path\":\"/dev/nvme0n1\",\"tran\":\"nvme\",\"type\":\"disk\",\"uuid\":null,\"mountpoints\":[\"/\"]},{\"path\":\"/dev/sda\",\"tran\":\"usb\",\"type\":\"disk\",\"uuid\":null,\"mountpoints\":[null],\"children\":[{\"path\":\"/dev/sda1\",\"tran\":null,\"type\":\"part\",\"uuid\":\"AB-CD\",\"mountpoints\":['\$([ -s $W/mnt ] && echo '\"/run/media/x\"' || echo null)']}]}]}'"
  stub udisksctl "echo \$1 \$4 >> $W/disks; case \$1 in unmount) [ -e $W/busy ] && exit 1; : > $W/mnt;; mount) echo /run/media/x > $W/mnt;; esac"; stub findmnt "[ -s $W/mnt ]"; rm -f "$W/disks" "$W/busy"; }
disk; "$here/eyelinux-sleep" now >/dev/null; t "disk is ejected before the sleep" "$? $(wc -l < "$W/count") $(cat "$W/disks")" "0 1 unmount /dev/sda1"
"$here/eyelinux-sleep" remount; t "and mounted again after it" "$(tail -1 "$W/disks") $(ls "$W/run" | grep -c ejected)" "mount /dev/disk/by-uuid/AB-CD 0"; "$here/eyelinux-sleep" remount; t "only once" "$(wc -l < "$W/disks")" 2
disk; : > "$W/busy"; o=$("$here/eyelinux-sleep" now); t "disk in use: no sleep, and it stays" "$? $(wc -l < "$W/count") $o" "1 0 no real sleep: the disk /dev/sda1 is in use"
fresh; echo "me 1000 u 1 p sleep why block" > "$W/inhibit"; no "inhibitor" "a program asked to stay awake"
fresh; echo "me 1000 u 1 p sleep why delay" > "$W/inhibit"; "$here/eyelinux-sleep" can; t "delay is fine" $? 0
fresh; echo 1 > "$R/sys/power/suspend_stats/fail"; no "failed before" "a sleep failed since the last start"
fresh; stub omarchy-shell "echo '{\"secure\":false}'"; no "not locked" "the screen is not locked"
fresh; echo false > "$W/lid"; no "lid open" "the lid is open"
fresh; "$here/eyelinux-sleep" now >/dev/null; t "sleeps once, lid opened" "$? $(wc -l < "$W/count")" "0 1"
fresh; echo 2 > "$W/lidafter"; "$here/eyelinux-sleep" now >/dev/null; t "sleeps again when woken by something else" "$? $(wc -l < "$W/count")" "0 2"
fresh; echo 99 > "$W/lidafter"; "$here/eyelinux-sleep" now >/dev/null; t "gives up when something keeps waking it" "$? $(wc -l < "$W/count")" "1 3"; "$here/eyelinux-sleep" can; t "but may try again later" $? 0
fresh; echo "PM: suspend entry (s2idle)" > "$W/journal"; "$here/eyelinux-sleep" now >/dev/null; t "light sleep ends it" "$? $(wc -l < "$W/count")" "1 1"
fresh; stub systemctl "echo x >> $W/count; echo 1 > $R/sys/power/suspend_stats/fail"; "$here/eyelinux-sleep" now >/dev/null; t "failure ends it" "$? $(wc -l < "$W/count")" "1 1"
fresh; stub systemctl "exit 1"; "$here/eyelinux-sleep" now >/dev/null; t "refused by the system" $? 1
fresh; echo "panic=10 watchdog.open_timeout=900" > "$R/proc/cmdline"; stub systemctl "echo 0"; no "trial start not confirmed" "this one-time start has not been confirmed yet"
stub systemctl "echo 5min"; "$here/eyelinux-sleep" can; t "trial start confirmed" $? 0
# Radios. Pretend Bluetooth: a file. Pretend Wi-Fi: flags as the kernel shows them.
radio() { fresh; echo "$1" > "$W/bt"; mkdir -p "$R/sys/class/net/wlx"; echo "$2" > "$R/sys/class/net/wlx/flags"
  stub bluetoothctl "case \$1 in show) echo \"	Powered: \$(cat $W/bt)\";; power) [ \$2 = on ] && echo yes > $W/bt || echo no > $W/bt;; esac"
  stub systemd-run "while case \$1 in --*) true;; *) false;; esac; do shift; done; [ -e $W/slow ] || \"\$@\""; stub systemctl :; rm -f "$W/slow"
  stub ip "case \$4 in up) echo 0x1003;; down) echo 0x1002;; esac > $R/sys/class/net/\$3/flags"; }
now() { echo "$1 $(cat "$W/bt") $(cat "$R/sys/class/net/wlx/flags")"; }
radio yes 0x1002; "$here/sleep-radios" off; t "off, Wi-Fi already down" "$(now $?)" "0 no 0x1002"; "$here/sleep-radios" on; t "on: Wi-Fi is left to NetworkManager" "$(now $?)" "0 yes 0x1002"
radio yes 0x1003; "$here/sleep-radios" off; t "off, Wi-Fi was still up" "$(now $?)" "0 no 0x1002"; "$here/sleep-radios" on; t "on again" "$(now $?)" "0 yes 0x1003"; "$here/sleep-radios" on; t "on twice" "$(now $?)" "0 yes 0x1003"
radio no 0x1002; "$here/sleep-radios" off; "$here/sleep-radios" on; t "Bluetooth stays off when it was off" "$(now $?)" "0 no 0x1002"
radio yes 0x1003; stub ip :; "$here/sleep-radios" off >/dev/null; t "Wi-Fi does not go off: no sleep" $? 1; "$here/sleep-radios" on; t "and Bluetooth is back" "$(cat "$W/bt")" yes
radio yes 0x1002; "$here/sleep-radios" off; : > "$W/slow"; "$here/sleep-radios" on; "$here/sleep-radios" off; rm "$W/slow"; "$here/sleep-radios" on; t "asleep again before Bluetooth was back: still comes back" "$(now $?)" "0 yes 0x1002"
radio yes 0x1003; "$here/sleep-radios" off; rm -r "$R/sys/class/net/wlx"; "$here/sleep-radios" on; t "Wi-Fi device not there yet: no complaint" "$? $(cat "$W/bt")" "0 yes"
radio yes 0x1002; stub bluetoothctl "exit 1"; "$here/sleep-radios" off >/dev/null; t "Bluetooth unreadable: no sleep" $? 1
C=$W/root/run/systemd/sleep.conf.d/zz-eyelinux-sleep.conf
fresh; "$here/sleep-allow" >/dev/null; t "allow on eye1" "$(grep -c AllowSuspend=yes "$C")" 1
echo 7.3.0-1-58-ARCH > "$R/proc/sys/kernel/osrelease"; "$here/sleep-allow" >/dev/null; t "58 stays off, old file gone" "$([ -e "$C" ] && echo there || echo gone)" gone
[ $bad = 0 ] && echo "all $n checks pass"; exit $bad
