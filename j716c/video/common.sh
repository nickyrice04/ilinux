# Shared by apply.sh, check.sh and undo.sh. TREE=/some/folder rehearses the root part on a copy, with no root and no driver.
set -euo pipefail; export LC_ALL=C; cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")"
TREE=${TREE:-}; [ -z "$TREE" ] || export HOME=$TREE/home
[ "$(id -u)" != 0 ] || { echo "Run this as your normal user. It asks for root itself where needed." >&2; exit 1; }
OWN=/usr/local/lib/eyelinux-video; KEEP=/var/lib/eyelinux-video; DEV=/sys/bus/platform/devices/2309080000.avd; FW=/usr/lib/firmware/apple/avd-fw-v5-t2.bin
PKG=../refresh/lab/bin/sys; RELS='7.3.0-1-58-ARCH 7.3.0-1-100-eye1-ARCH'   # the kernels the decoder was checked with, as in install/decoder-start and fault_bind.py
OLD=b359ce68a3b3a4a8a90098914dc0b3c170ac2c0d038867e224704ff0a2b93097   # earlier versions of our own files (sha256), which apply.sh may replace
# source in this folder : target : mode : part
FILES="fw/avd-fw-v5-t2.bin:$FW:644:decoder
fw/LICENSE:$OWN/LICENSE.avd-fw:644:decoder
install/decoder-start:$OWN/decoder-start:755:decoder
install/modprobe.conf:/etc/modprobe.d/eyelinux-video.conf:644:decoder
install/udev.rules:/etc/udev/rules.d/71-eyelinux-video.rules:644:decoder
install/eyelinux-video.service:/etc/systemd/system/eyelinux-video.service:644:decoder
va/v4l2_request_drv_video.so:$OWN/dri/v4l2_request_drv_video.so:644:mpv
va/eyelinux_drv_video.so:$OWN/dri/eyelinux_drv_video.so:644:mpv
install/mpv-layer.c:$OWN/dri/mpv-layer.c:644:mpv
va/COPYING:$OWN/dri/COPYING:644:mpv
install/mpv:/usr/local/bin/mpv:755:mpv
install/chromium-video.so:$OWN/chromium-video.so:755:chromium
install/chromium-video.c:$OWN/chromium-video.c:644:chromium
install/chromium-zygote:$OWN/chromium-zygote:755:chromium
install/chromium-flags:$OWN/chromium-flags:755:chromium
install/chromium.hook:/etc/pacman.d/hooks/90-eyelinux-chromium-video.hook:644:chromium"
MPVC=$HOME/.config/mpv/mpv.conf
say() { printf '%-9s %s\n' "$part" "$*"; }
stop() { printf '%-9s NOT DONE: %s\n' "$part" "$*" >&2; exit 1; }
root() { if [ -n "$TREE" ]; then "$@"; else sudo -n "$@"; fi; }
mine() { grep ":$part\$" <<<"$FILES"; }
same() { root cmp -s "$1" "$TREE$2"; }
old() { local h; h=$(root sha256sum "$TREE$1" | cut -d' ' -f1); [[ " $OLD " = *" $h "* ]]; }
pinned() { sha256sum --quiet -c install/SHA256SUMS >/dev/null 2>&1; }
here() { local s t m p n=0 a=0; while IFS=: read -r s t m p; do a=$((a + 1)); [ -e "$TREE$t" ] && n=$((n + 1)); done < <(mine); [ $n = 0 ] && echo no || { [ $n = $a ] && echo yes || echo partly; }; }
bound() { [ -z "$TREE" ] && [ -L $DEV/driver ]; }
parts() { local p; for p in "$@"; do case $p in decoder | mpv | chromium) ;; *) echo "unknown part: $p (decoder, mpv, chromium)" >&2; exit 2 ;; esac; done; }
