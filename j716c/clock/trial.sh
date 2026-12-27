#!/bin/bash
# trial.sh on|off : run the new controller until the next reboot, or go back to the installed one.
set -eu; cd "$(dirname "$0")"
CONF=$(dirname "${CLOCKD:-clockd}")/90-clockd.conf
R=/run/systemd/system/ilinux-thermald.service.d
case ${1:-} in
on) [ "$(sudo -n flock -n -E 9 /var/lib/eyelinux-cpu/inhibit true; echo $?)" != 9 ] || { echo "a CPU client holds the lock"; exit 1; }
    sudo -n install -Dm755 "${CLOCKD:-clockd}" /run/eyelinux-clockd-trial/clockd
    sudo -n systemctl stop eyelinux-cpu.service
    echo 2100000 | sudo -n tee /run/ilinux-cpu/request >/dev/null
    sed 's#/usr/local/lib/eyelinux-clockd#/run/eyelinux-clockd-trial/clockd#' "$CONF" | sudo -n install -Dm644 /dev/stdin $R/90-clockd.conf
    sudo -n systemctl daemon-reload; sudo -n systemctl restart ilinux-thermald.service ;;
off) sudo -n rm -f $R/90-clockd.conf; sudo -n systemctl daemon-reload
    echo 2100000 | sudo -n tee /run/ilinux-cpu/request >/dev/null
    sudo -n systemctl restart ilinux-thermald.service; sudo -n systemctl start eyelinux-cpu.service ;;
*) echo "trial.sh on|off"; exit 2 ;;
esac
sleep 3; systemctl is-active ilinux-thermald.service eyelinux-cpu.service || true; cat /run/eyelinux-cpu/status
