#!/bin/bash
# Back to the two Python services and the plain power menu. Needs sudo. No reboot.
set -eu; cd "$(dirname "$0")"
sudo -n rm -f /{etc,run}/systemd/system/ilinux-thermald.service.d/90-clockd.conf /{etc,run}/systemd/system/power-profiles-daemon.service.d/50-apple-profile.conf
sudo -n rmdir --ignore-fail-on-non-empty /etc/systemd/system/power-profiles-daemon.service.d 2>/dev/null || true
sudo -n systemctl daemon-reload
echo 2100000 | sudo -n tee /run/ilinux-cpu/request >/dev/null
echo balanced | sudo -n tee /sys/class/platform-profile/platform-profile-0/profile >/dev/null
sudo -n systemctl restart ilinux-thermald.service power-profiles-daemon.service
sudo -n systemctl enable --now eyelinux-cpu.service 2>/dev/null
sudo -n rm -f /usr/local/lib/eyelinux-clockd
python3 -IB statustool.py undo
sleep 3; systemctl is-active ilinux-thermald.service eyelinux-cpu.service power-profiles-daemon.service; cat /run/eyelinux-cpu/status
