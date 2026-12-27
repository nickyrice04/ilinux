#!/bin/bash
# Build the bench initramfs: static /init (bench/init.c), the modules under
# test and ramoops, packed with the kernel's own gen_init_cpio (no root needed
# for the /dev/console node).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
S=$(dirname "$here")
k=$S/build/kvirt
out=$S/build/bench
mkdir -p "$out"
nice -n 19 gcc -static -O2 -Wall -Wextra -o "$out/init" "$here/init.c"
gen=$k/usr/gen_init_cpio
[[ -x $gen ]] || nice -n 19 gcc -O2 -o "$out/gen_init_cpio" "$S/upstream/src58/linux/usr/gen_init_cpio.c"
[[ -x $gen ]] || gen=$out/gen_init_cpio
cat > "$out/initramfs.list" <<EOF
dir /dev 0755 0 0
nod /dev/console 0600 0 0 c 5 1
dir /proc 0755 0 0
dir /sys 0755 0 0
dir /lib 0755 0 0
dir /lib/modules 0755 0 0
file /init $out/init 0755 0 0
file /lib/modules/eyepmwd.ko $S/build/mod-kvirt/eyepmwd/eyepmwd.ko 0644 0 0
file /lib/modules/pmhang.ko $S/build/mod-kvirt/pmhang/pmhang.ko 0644 0 0
file /lib/modules/reed_solomon.ko $k/lib/reed_solomon/reed_solomon.ko 0644 0 0
file /lib/modules/ramoops.ko $k/fs/pstore/ramoops.ko 0644 0 0
EOF
# QEMU-only WD2 net bench module, when built (bench/build_wdnetsim.sh)
w=$S/build/mod-kvirt/wdnetsim/wdnetsim.ko
[[ -f $w ]] && echo "file /lib/modules/wdnetsim.ko $w 0644 0 0" >> "$out/initramfs.list"
"$gen" "$out/initramfs.list" | gzip -9 -n > "$out/initramfs.cpio.gz"
sha256sum "$out/init" "$out/initramfs.cpio.gz" "$k/arch/arm64/boot/Image" > "$out/SHA256SUMS"
ls -l "$out/initramfs.cpio.gz"
