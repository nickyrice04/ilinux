#!/bin/bash
# Back on Linux: ./install.sh          install the calibration macOS saved, then read the light sensor. No restart.
#                ./install.sh undo     remove it again
set -eu; cd "$(dirname "$(readlink -f "$0")")"; F=${FW:-/usr/lib/firmware/apple/aop-als-cal.bin}; R=${RES:-/boot/efi/eyelinux-mac/results}; S=${SUDO-sudo -n}
if [ "${1:-}" = undo ]; then [ -e saved/aop-als-cal.bin ] || { echo "nothing to undo"; exit 0; }; $S cmp -s "$F" saved/aop-als-cal.bin || { echo "STOP: $F is not the file installed here"; exit 1; }; $S rm "$F"; echo "Undone. The driver forgets it at the next restart."; exit 0; fi
$S test -e "$R/aop-als-cal.bin" || { echo "no calibration in $R. Run collect.sh on macOS first"; exit 1; }
mkdir -p saved; $S cat "$R/aop-als-cal.bin" > saved/.new; n=$(stat -c %s saved/.new)
case $n in 193|80) ;; *) rm saved/.new; echo "STOP: $n bytes, the driver takes 193 or 80"; exit 1 ;; esac
if $S test -e "$F" && ! $S cmp -s "$F" saved/.new; then rm saved/.new; echo "STOP: a different $F exists"; exit 1; fi
mv saved/.new saved/aop-als-cal.bin; $S install -m 644 saved/aop-als-cal.bin "$F"; echo "installed $n bytes"
for f in battery-idle.csv battery-idle.txt macos.txt; do $S test ! -e "$R/$f" || $S cat "$R/$f" > "saved/$f"; done; [ ! -e saved/battery-idle.txt ] || cat saved/battery-idle.txt
[ -z "${FW:-}" ] || exit 0
d=$(grep -lx aop-sensors-als /sys/bus/iio/devices/*/name | head -1); d=${d%/name}
for i in 1 2 3 4 5; do sleep 3; if x=$(cat "$d/in_illuminance_input" 2>&1); then echo "light: $x lux"; else echo "no reading yet: $x"; fi; done
