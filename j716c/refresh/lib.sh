# Shared by apply.sh, check.sh and undo.sh. Graphics packages only: no kernel, boot, firmware or audio file is touched.
export LC_ALL=C PATH=/usr/bin
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
T=${EYE_REHEARSE:-}                              # set only by src/rehearse.sh: a private root and package database
SAVE=$T/var/lib/eyelinux-refresh                 # root-owned copies of both package sets and the record of the old files
OLDV='1:26.3.0_devel.202612020256.d1c183b2c39-1'; NEWV='1:27.0.0_devel.202612231440.11abc4b3046-1'
PIN_NEW='bef0fecc1553fa7a9ecc55206ce0911063e5dad5a092aeb05f95535881d5c8a7 pkg/archives/mesa-aurora-1_27.0.0_devel.202612231440.11abc4b3046-1-aarch64.pkg.tar.xz
f38a4aa19502545ee1dae4b1c9e36484a301ee5657d0d1fa392788810d50367a pkg/archives/vulkan-aurora-1_27.0.0_devel.202612231440.11abc4b3046-1-aarch64.pkg.tar.xz
bd12e9a36ccab652e92a1d9b3f0a98e65e4805c68dd85916be95178f1c8a3e28 pkg/archives/libdisplay-info-0.4.0-1-aarch64.pkg.tar.xz
cc44da9572aded84931c9914b7ba37d6e6b570609dc328524cb86fd318d81346 pkg/archives/libdisplay-info0.3-0.3.0-1-aarch64.pkg.tar.xz'
PIN_OLD='0239b8066a259d95fef75a7e34f62abca4fdf20313148ac9b289d2df73f239c2 pkg/archives/mesa-aurora-1_26.3.0_devel.202612020256.d1c183b2c39-1-aarch64.pkg.tar.xz
c99f57e86f77e59aec1e00c228cd46d2f22f03ba1b5fda79baf8f02ab2851ac9 pkg/archives/vulkan-aurora-1_26.3.0_devel.202612020256.d1c183b2c39-1-aarch64.pkg.tar.xz
2bac4bbc6e2d4aaca5371e3f8371ccce5448a33fa939407f3faca03cc054a3b9 pkg/repacked/libdisplay-info-0.3.0-1-aarch64.pkg.tar.xz
60e60ffc6543fdc21930502095bea0f50d0cab2c1b71a07a19350242a9fff606 pkg/repacked/vulkan-mesa-implicit-layers-1_26.3.1-3-aarch64.pkg.tar.xz'
NAMES='mesa-aurora vulkan-aurora libdisplay-info libdisplay-info0.3 vulkan-mesa-implicit-layers'
OLD_SET="mesa-aurora=$OLDV vulkan-aurora=$OLDV libdisplay-info=0.3.0-1 vulkan-mesa-implicit-layers=1:26.3.1-3"
NEW_SET="mesa-aurora=$NEWV vulkan-aurora=$NEWV libdisplay-info=0.4.0-1 libdisplay-info0.3=0.3.0-1"
FREEZE="/etc/pacman.d/hooks/00-ilinux-j716c-packages.hook /etc/pacman.d/hooks/01-ilinux-j716c-paths.hook"

die() { echo "STOP: $*" >&2; exit 1; }
pac() { if [ -n "$T" ]; then fakeroot pacman --config "$T/pacman.conf" --root "$T" --dbpath "$T/db" --cachedir "$T/cache" --logfile "$T/log" --hookdir "$T/nohooks" "$@"; else pacman "$@"; fi; }
installed() { local n v out=''; for n in $NAMES; do v=$(pac -Q "$n" 2>/dev/null | awk -v n="$n" '$1==n{print $2}') || true; [ -n "$v" ] && out+="$n=$v "; done; echo "${out% }"; }
state() { case "$(installed)" in "$OLD_SET") echo old;; "$NEW_SET") echo new;; *) echo other;; esac; }
frozen() { local f; [ -n "$T" ] && return 1; for f in $FREEZE; do [ -e "$f" ] && return 0; done; return 1; }
pins() { local sum f; while read -r sum f; do [ "$(sha256sum "$HERE/$f" 2>/dev/null | cut -d' ' -f1)" = "$sum" ] || { echo "$f is missing or changed" >&2; return 1; }; done <<<"$1"; }
# Copy pinned packages to a root-owned directory and check the copies, so a later change here cannot reach pacman.
stage() { local sum f; install -d -m 0755 "$SAVE" "$SAVE/$2"; while read -r sum f; do install -m 0644 "$HERE/$f" "$SAVE/$2/"; echo "$sum  $SAVE/$2/${f##*/}" | sha256sum --quiet -c - || return 1; done <<<"$1"; }
files() { local n; for n in $NAMES; do pac -Qlq "$n" 2>/dev/null || true; done | grep -v '/$' | sort -u; }
record() { files | while read -r f; do if [ -L "$f" ]; then echo "link $(readlink "$f") $f"; else sha256sum "$f"; fi; done; }
asroot() { [ -n "$T" ] || [ "$(id -u)" = 0 ] || die "run with sudo"; }
freeze_stop() { die "the package freeze is on ($FREEZE). It exists so this driver set is replaced only after a decision by the owner. This script does not switch it off."; }
