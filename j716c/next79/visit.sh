#!/bin/bash
# What works on the kernel running now? Reads only, plays and records nothing, about 15 seconds. Same questions on 58, 79 and 79-clk1.
#   ./visit.sh           print the table and save it as visits/BOOT-KERNEL.txt
#   ./visit.sh compare A B
# "lost" is expected on 79 where the table in RUNBOOK.md says so. "BAD" is not.
set -u; cd "$(dirname "$(readlink -f "$0")")"; R=..; K=$(uname -r); mkdir -p visits; bad=0
if [ "${1:-}" = compare ]; then diff --width=170 -y --suppress-common-lines "$2" "$3"; exit 0; fi
case $K in 7.3.0-1-58-ARCH) N=58;; 7.3.0-1-79-ARCH) N=79;; 7.3.0-1-79-clk1-ARCH) N=clk1;; *) echo "unknown kernel $K"; exit 1;; esac
row() { printf '%-5s %-26s %s\n' "$1" "$2" "$3"; [ "$1" != BAD ] || bad=1; }
one() { local n=$1 out; shift; if out=$("$@" 2>&1); then row ok "$n" "$(tail -1 <<< "$out" | cut -c1-90)"; else row BAD "$n" "$(tail -2 <<< "$out" | tr '\n' ' ' | cut -c1-120)"; fi; }
has() { [ -n "$2" ] && row ok "$1" "$2" || row "${3:-BAD}" "$1" "${4:-missing}"; }
main() {
  echo "kernel $K, up $(cut -d. -f1 /proc/uptime) s, $(date '+%F %T')"
  one "clocks and heat" $R/clock/check.sh
  for x in "faster program starts:launch/check.sh" "crash protection:memory/check.sh" "apps rest, lid shut:rest/check.sh" "key repeat:input/check.sh" "builds give way:load/yield/check.sh" "text from the screen:neural/copy-text/check.sh" "everyday fixes:walls/check.sh"; do one "${x%%:*}" "$R/${x#*:}"; done
  one "keep working when closed" $R/lid/apply.py check; one "keyboard light" $R/idle/check.sh kbdlight
  # Camera and palm rejection: their own checks are tied to 58, so ask the devices.
  s=$(timeout 10 $R/camera/tools/camstat info /dev/video0 2>/dev/null | python3 -Ic 'import json,sys; print(len(json.load(sys.stdin)["sizes"]))' 2>/dev/null)
  case ${s:-0} in 0) row BAD camera "no camera";; 5) row ok camera "5 sizes";; *) row "$([ $N = 58 ] && echo BAD || echo lost)" camera "$s size until it was opened once";; esac
  a=$(for i in /sys/class/input/input*; do [ "$(cat "$i/name")" = "Apple MTP multi-touch" ] && cat "$i/capabilities/abs"; done | head -1 | awk '{print $1}'); if [ -n "$a" ] && (( 0x$a >> 55 & 1 )); then row ok "palm rejection" "the trackpad labels palms"; elif [ $N = 58 ] && $R/palm/check.sh | grep -q "^waiting for a restart"; then row wait "palm rejection" "installed, active after the next restart"; else row BAD "palm rejection" "not active (${a:-no trackpad})"; fi
  # Sound
  systemctl is-active -q speakerguardd-v2.service && row ok "speaker protection" "running" || row BAD "speaker protection" "$(systemctl is-active speakerguardd-v2.service)"
  has speakers "$(wpctl inspect @DEFAULT_AUDIO_SINK@ 2>/dev/null | sed -n 's/.*node.description = "\(.*\)"/\1/p')"
  m=$(wpctl status 2>/dev/null | sed -n '/Sources:/,/Filters:\|Streams:/p' | grep -iE 'mic' | head -1 | tr -d '│*' | xargs); has microphone "$m" "$([ $N = 58 ] && echo BAD || echo lost)" "not set up: the sound card has a new name on 79"
  # Touch ID
  if [ -e /sys/bus/platform/drivers/apple_sep/502600000.sep ]; then t=$(cat /run/ilinux-touchid/status 2>/dev/null | tr '\n' ' ' | cut -c1-80); has "Touch ID" "$t"; elif grep -q module_blacklist=apple_sep /proc/cmdline; then row lost "Touch ID" "kept off in this start on purpose"; else row BAD "Touch ID" "the driver is not running"; fi
  # Screen, radio, drive, power
  has graphics "$(ls /sys/bus/platform/drivers/*/2302600000.gpu -d 2>/dev/null | awk -F/ '{print $6}' | tail -1)"; has "screen brightness" "$(cat /sys/class/backlight/*/brightness 2>/dev/null | head -1)"
  has Wi-Fi "$([ "$(nmcli -t -f STATE general 2>/dev/null)" = connected ] && echo connected)"; has Bluetooth "$(bluetoothctl show 2>/dev/null | sed -n 's/.*Powered: //p')"
  has drive "$(findmnt -no OPTIONS / | cut -d, -f1 | grep rw)"; has battery "$(cat /sys/class/power_supply/macsmc-battery/capacity)%, charger $(cat /sys/class/power_supply/macsmc-ac/online)"
  has "power menu" "$(powerprofilesctl get 2>/dev/null)"; has "sleep the kernel offers" "$(cat /sys/power/mem_sleep)"
  f=$(systemctl --failed --no-legend --plain | awk '{print $1}'; systemctl --user --failed --no-legend --plain | awk '{print $1}'); [ -z "$f" ] && row ok services "none failed" || row BAD services "failed: $(xargs <<< "$f")"
  e=$(journalctl -k -b 0 -q --no-pager -o cat | grep -cE 'Kernel panic|SError|Oops|BUG:|WARNING: CPU|DART.*(fault|error)|nvme.*(timeout|error)|GPU (fault|timeout)|link .*(failed|down)'); [ "$e" = 0 ] && row ok "kernel log" "nothing serious" || row BAD "kernel log" "$e serious lines"
}
out=visits/$(cut -c1-8 /proc/sys/kernel/random/boot_id)-$N.txt; main | tee "$out"; grep -q '^BAD' "$out" && exit 1; exit 0
