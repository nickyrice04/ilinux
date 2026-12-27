#!/bin/bash
# Is the startup clock fix in place? Changes nothing.
cd "$(dirname "$(readlink -f "$0")")"; bad=0; no() { echo "NO   $*"; bad=1; }
cmp -s eyelinux-time /usr/local/lib/eyelinux-time || no "program missing or changed"
cmp -s eyelinux-time.service /etc/systemd/system/eyelinux-time.service || no "service missing or changed"
systemctl is-enabled --quiet eyelinux-time.service || no "not switched on"
systemctl is-active --quiet eyelinux-time.service || no "did not run: systemctl status eyelinux-time"
t=$(cat /sys/class/rtc/rtc1/since_epoch 2> /dev/null) || no "the Mac's clock cannot be read"
d=$(( $(date +%s) - ${t:-0} )); [ ${d#-} -lt 120 ] || no "the Mac's clock is $d s away from the time"
journalctl -b -u eyelinux-time -o cat --no-pager | grep -E '^(time|ignored|no usable)' | tail -1
[ $bad = 0 ] && echo OK; exit $bad
