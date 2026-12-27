#!/bin/bash
# Build modules for the signed 7.3.0-1-79-ARCH from its pinned source. No network, nothing installed. 6 jobs, lowest priority.
#   lib/build.sh OUTNAME PATCH|- TARGET.ko...      results in work/out-OUTNAME
# The first run prepares the tree (about 2 minutes). Holds the lab lock in pieces of under four minutes.
set -euo pipefail
N=$(dirname "$(dirname "$(readlink -f "$0")")"); W=$1 P=$2; shift 2
TC=/home/omarchy/Projects/eyelinux/summit/toolchain; SDK=$N/dl/headers/x/usr/lib/modules/7.3.0-1-79-ARCH/build
SRC=$N/dl/source/x; OUT=$N/work/out-$W
[ "$(sha256sum < "$N/dl/source/linux-79.tar.gz" | cut -c1-64)" = ed68174a79b93cbd464c6dedbf283dbf6b5a507c018777cf9f1f828de86fea3f ]
[ "$(sha256sum < "$N/dl/headers/linux-aurora-headers-7.3.0.aurora1-79-aarch64.pkg.tar.xz" | cut -c1-16)" = 651fb76c616c8216 ]
if [ "$P" != - ]; then
  SRC=$N/work/src-$W
  [ -d "$SRC" ] || { cp -a --reflink=auto "$N/dl/source/x" "$SRC"; patch -d "$SRC" -p1 --fuzz=0 < "$P"; }
fi
export PATH=$TC/rust/bin:$TC/root/usr/bin:/usr/bin LD_LIBRARY_PATH=$TC/root/usr/lib LIBCLANG_PATH=$TC/root/usr/lib LC_ALL=C TZ=UTC
export RUST_LIB_SRC=$TC/rust/lib/rustlib/src/rust/library RUSTFMT=$TC/rust/bin/rustfmt AURORA_BINDGEN_REAL=$TC/patched/rust-bindgen-0.73.2/target/release/bindgen
export ARCH=arm64 KBUILD_BUILD_HOST=archlinux KBUILD_BUILD_USER=linux-aurora KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Sat, 19 Dec 2026 17:10:09 +0000'
mk() { flock -w 3000 "$N/../lab.lock" timeout -k 5 235 systemd-run --user --scope -q -p MemoryMax=16G -p MemorySwapMax=0 -p TasksMax=512 \
  nice -n 19 ionice -c3 make -C "$SRC" O="$OUT" LLVM=1 LOCALVERSION= BINDGEN="$TC/pkg58/bindgen-kernel.py" MODPOST="$N/lib/modpost-79" -j6 "$@"; }
if [ ! -e "$OUT/vmlinux" ]; then
  mkdir -p "$OUT"; cp "$SDK/.config" "$OUT/.config"; echo "-1-79" > "$OUT/localversion.10-pkgrel"
  mk olddefconfig
  cmp "$OUT/.config" "$SDK/.config" || { diff "$SDK/.config" "$OUT/.config"; exit 1; }
  mk CONFIG_RUST= modules_prepare
  cp "$SDK/vmlinux" "$OUT/vmlinux"
fi
for t in "$@"; do mk CONFIG_RUST= "$t"; llvm-strip --strip-debug -o "$OUT/$(basename "$t")" "$OUT/$t"; sha256sum "$OUT/$(basename "$t")"; done
