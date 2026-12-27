#!/bin/bash
# Camera fix for kernel 79, beside the original and outside the module folder (which the trial tool compares byte by byte).
# Not needed for the one-time start: without it, open the camera once, close it, open it again.
#   setup.sh check          read only
#   setup.sh apply | undo   needs sudo; takes effect at the next start of 79; nothing changes on 58
set -eu; here=$(dirname "$(readlink -f "$0")"); T=${CAMERA_ROOT:-}; S=sudo; [ -z "$T" ] || S=
SHA=d84c86d6027319f07d3236af23bbc89a1d5aaed38f17bddfe1630d41a3cc7b01; F=$T/usr/local/lib/eyelinux-camera/7.3.0-1-79-ARCH/apple-isp.ko; C=$T/etc/modprobe.d/eyelinux-camera-79.conf
is() { [ -f "$1" ] && [ "$(sha256sum < "$1" | cut -d' ' -f1)" = "$2" ]; }
case ${1:-check} in
  apply) is "$here/apple-isp-79.ko" $SHA || { echo "the prepared file is not the tested one"; exit 1; }; [ ! -e "$C" ] || cmp -s "$C" "$here/eyelinux-camera-79.conf" || { echo "$C is not ours"; exit 1; }
    $S install -Dm644 "$here/apple-isp-79.ko" "$F.part"; $S mv "$F.part" "$F"; $S install -Dm644 "$here/eyelinux-camera-79.conf" "$C"; exec "$0" check;;
  undo) $S rm -f "$C" "$F"; [ ! -d "$T/usr/local/lib/eyelinux-camera" ] || $S rmdir -p --ignore-fail-on-non-empty "${F%/*}" 2>/dev/null || true; echo "removed";;
  check) if [ ! -e "$C" ]; then echo "off     not installed: on 79 the camera offers one size until it was opened once"; exit 0; fi
    is "$F" $SHA && cmp -s "$C" "$here/eyelinux-camera-79.conf" && echo "ok      kernel 79 will load the fixed camera driver" || { echo "CHECK   the files are not ours"; exit 1; };;
  *) sed -n 2,5p "$0"; exit 2;;
esac
