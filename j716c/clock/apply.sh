#!/bin/bash
# Install the controller and the power-menu fix. Safe to repeat. Needs sudo. No reboot.
set -eu; cd "$(dirname "$0")"
D=/etc/systemd/system/ilinux-thermald.service.d; P=/etc/systemd/system/power-profiles-daemon.service.d
tr '\0' '\n' </proc/device-tree/compatible | grep -qx apple,j716c || { echo "not a J716c"; exit 1; }
./build.sh; python3 -IB test_clockd.py 2>&1 | tail -1 | grep -qx OK || { echo "rule tests failed"; exit 1; }
if [ "$(sudo -n flock -n -E 9 /var/lib/eyelinux-cpu/inhibit true; echo $?)" = 9 ]; then echo "a CPU client is running, try again later"; exit 1; fi
for f in 70-eyelinux-response 80-eyelinux-thermal; do [ -f $D/$f.conf ] || { echo "unexpected installed setup: $f.conf missing"; exit 1; }; done
[ ! -e $D/90-clockd.conf ] || cmp -s 90-clockd.conf $D/90-clockd.conf || echo "updating an older 90-clockd.conf"
sudo -n rm -f /run/systemd/system/{ilinux-thermald.service.d/90-clockd.conf,power-profiles-daemon.service.d/50-apple-profile.conf}
sudo -n install -m755 clockd /usr/local/lib/eyelinux-clockd
sudo -n systemctl disable --now eyelinux-cpu.service 2>/dev/null
echo 2100000 | sudo -n tee /run/ilinux-cpu/request >/dev/null
sudo -n install -Dm644 90-clockd.conf $D/90-clockd.conf
sudo -n install -Dm644 ../profile/50-apple-profile.conf $P/50-apple-profile.conf
# Omarchy picks Performance on AC once it is offered and nothing is saved. Keep Balanced the default.
S=${XDG_STATE_HOME:-$HOME/.local/state}/omarchy/powerprofiles; mkdir -p "$S"; [ -e "$S/ac" ] || echo balanced >"$S/ac"
sudo -n systemctl daemon-reload
sudo -n systemctl restart ilinux-thermald.service power-profiles-daemon.service
python3 -IB statustool.py apply
sleep 3; ./check.sh
