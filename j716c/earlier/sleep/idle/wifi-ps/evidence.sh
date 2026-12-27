#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Read-only snapshot for the Wi-Fi power save A/B: power source, battery
# readings, Wi-Fi power save state, link and interrupt counts. Changes nothing.
#   evidence.sh [--seconds N] [IFACE]
# With --seconds N it also samples battery power once a second for N seconds
# and prints the median (needs the laptop unplugged to mean anything).
set -u
secs=0
if [ "${1:-}" = --seconds ]; then secs=${2:?}; shift 2; fi
ifc=${1:-$(iw dev 2>/dev/null | awk '/Interface/{print $2; exit}')}
bat=/sys/class/power_supply/macsmc-battery
rd() { cat "$1" 2>/dev/null || echo -; }

echo "time: $(date -Is)  kernel: $(uname -r)"
for s in /sys/class/power_supply/*; do
  printf 'supply %-28s type=%-8s online=%s\n' "${s##*/}" "$(rd "$s/type")" "$(rd "$s/online")"
done
echo "battery: status=$(rd $bat/status) capacity=$(rd $bat/capacity)% power_now_uW=$(rd $bat/power_now)" \
     "current_now_uA=$(rd $bat/current_now) voltage_now_uV=$(rd $bat/voltage_now) charge_counter=$(rd $bat/charge_counter)"
if [ -n "$ifc" ]; then
  echo "iface: $ifc driver=$(basename "$(readlink -f /sys/class/net/$ifc/device/driver)" 2>/dev/null)"
  echo "power_save: $(iw dev "$ifc" get power_save 2>&1)"
  iw dev "$ifc" link 2>/dev/null | grep -E 'Connected|freq|signal|tx bitrate|rx bitrate|beacon int|dtim' | sed 's/^/link: /' \
    | sed -E 's/(Connected to )[0-9a-f:]{17}/\1<bssid>/'
  pci=$(basename "$(readlink -f /sys/class/net/$ifc/device)")
  awk -v pat="$pci|centauri" 'NR==1 {n=NF; next} $0 ~ pat {s=0; for (i=2; i<=n+1; i++) s+=$i; print "irq " $1 " total=" s " " $NF}' /proc/interrupts 2>/dev/null
fi
for f in /etc/NetworkManager/conf.d/*.conf /usr/lib/NetworkManager/conf.d/*.conf; do
  [ -f "$f" ] && grep -H -i 'powersave' "$f" | sed 's/^/nm: /'
done
for f in /etc/eyelinux/wifi-ps.conf /usr/local/lib/eyelinux/eyelinux-wifi-ps \
         /etc/NetworkManager/dispatcher.d/90-eyelinux-wifi-ps /etc/udev/rules.d/60-eyelinux-wifi-ps.rules; do
  [ -e "$f" ] && echo "installed: $f $(sha256sum "$f" | cut -c1-16)"
done
if [ "$secs" -gt 0 ]; then
  vals=()
  for _ in $(seq "$secs"); do vals+=("$(rd $bat/power_now)"); sleep 1; done
  printf '%s\n' "${vals[@]}" | grep -E '^[0-9]+$' | sort -n | awk '{a[NR]=$1} END {if (NR) printf "power_now samples=%d median_mW=%.0f min_mW=%.0f max_mW=%.0f\n", NR, a[int((NR+1)/2)]/1000, a[1]/1000, a[NR]/1000}'
fi
