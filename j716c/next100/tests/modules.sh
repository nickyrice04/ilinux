#!/bin/bash
# Do all drivers of build 100 resolve, and does this Mac's own configuration (/etc/modprobe.d) work with them? Private view, nothing is loaded.
cd "$(dirname "$(readlink -f "$0")")/.." || exit 1
V=7.3.0-1-100-ARCH; M=$PWD/kt/bundles/eye100/root/usr/lib/modules/$V; H=$PWD/dl/headers/x/usr/lib/modules/$V/build; bad=0
say() { printf '%-5s %s\n' "$1" "$2"; [ "$1" = ok ] || bad=1; }
view() { bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /usr/lib/modules --ro-bind "$M" /usr/lib/modules/$V --ro-bind "$H" /tmp/h --unshare-net "$@"; }
n=$(find "$M" -name '*.ko*' | wc -l); say ok "$n drivers in the bundle"
out=$(view depmod -n -e -E /tmp/h/Module.symvers $V 2>&1 >/dev/null); [ -z "$out" ] && say ok "every symbol of every driver exists with the right version" || { say BAD "symbols:"; head -5 <<< "$out"; }
miss=0; while read -r m; do view modprobe -S $V --show-depends "$m" > /dev/null 2>&1 || { grep -q "/$(tr _ '[-_]' <<< "$m")\.ko" "$M/modules.builtin" || { echo "      not found: $m"; miss=1; }; }; done < <(awk '{print $1}' /proc/modules)
[ $miss = 0 ] && say ok "all $(wc -l < /proc/modules) drivers loaded now exist in build 100" || say LOOK "see above"
for a in "apple,j716c" ; do :; done
gpu=$(view modprobe -S $V -R "$(tr -d '\n' < /sys/bus/platform/devices/2302600000.gpu/modalias)" 2>&1); say "$(grep -q drm_aurora <<< "$gpu" && echo ok || echo BAD)" "drivers offered for the graphics chip: $(xargs <<< "$gpu")"
for m in apple_sep hid_magicmouse apple_isp apple_wdt apple_centauri_t6050 snd_soc_macaudio; do printf '      %-22s %s\n' "$m" "$(view modprobe -S $V --show-depends "$m" 2>&1 | tail -1 | sed "s#/usr/lib/modules/$V/##" | cut -c1-130)"; done
s=$(for i in /sys/bus/platform/devices/*/modalias /sys/bus/pci/devices/*/modalias /sys/bus/hid/devices/*/modalias; do [ -e "${i%/*}/driver" ] && cat "$i"; done | sort -u); miss=0
while read -r a; do view modprobe -S $V -R "$a" > /dev/null 2>&1 || { r=$(modprobe -R "$a" 2>/dev/null | head -1); [ -n "$r" ] && { grep -q "/$(tr _ '[-_]' <<< "$r")\.ko" "$M/modules.builtin" || { echo "      device without a driver in 100: ${a:0:80} (now: $r)"; miss=1; }; }; }; done <<< "$s"
[ $miss = 0 ] && say ok "every device that has a loadable driver today finds one in build 100 ($(wc -l <<< "$s") kinds)" || say LOOK "see above"
exit $bad
