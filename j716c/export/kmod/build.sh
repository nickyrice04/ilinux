#!/bin/bash
# Build apple-ave.ko for the running 7.3.0-1-58-ARCH from the pinned source, in-tree, no network,
# nothing installed.   ./build.sh stock|floor     (same recipe as ../../camera/kmod/build.sh)
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
W=${1:?stock or floor}; HERE=$PWD
SDK=/home/omarchy/Projects/eyelinux/summit/toolchain/sdk58/usr/lib/modules/7.3.0-1-58-ARCH/build
TC=/home/omarchy/Projects/eyelinux/summit/toolchain
case $W in stock) SRC=$HERE/src;; floor) SRC=$HERE/src-floor;; *) exit 2;; esac
OUT=$HERE/out-$W
if [ "$W" = floor ]; then   # the tree must be exactly the pinned source plus the patch in patches/
  t=$(mktemp -d "$HERE/chk.XXXX"); mkdir -p "$t/drivers/media/platform/apple"
  cp -a src/drivers/media/platform/apple/ave "$t/drivers/media/platform/apple/"
  patch -s -d "$t" -p1 --fuzz=0 < patches/soc-floor.patch
  diff -r "$t/drivers/media/platform/apple/ave" src-floor/drivers/media/platform/apple/ave; rm -rf "$t"
fi
[ "$(sha256sum < "$TC/dist/linux-aurora-headers-7.3.0.aurora1-58-aarch64.pkg.tar.xz" | cut -c1-64)" = 0374d14467d22821aee594810f368417e4b78db2ed64eae1075a3fde57b68e2f ]
export PATH=$HERE/bin:/home/omarchy/Projects/eyelinux/summit/rollout/camera/dl/llvm-23.1.5/x/bin:$TC/rust/bin:$TC/root/usr/bin:/usr/bin
export LD_LIBRARY_PATH=$TC/root/usr/lib LIBCLANG_PATH=$TC/root/usr/lib LC_ALL=C TZ=UTC
export RUST_LIB_SRC=$TC/rust/lib/rustlib/src/rust/library RUSTFMT=$TC/rust/bin/rustfmt AURORA_BINDGEN_REAL=$TC/patched/rust-bindgen-0.73.2/target/release/bindgen
export ARCH=arm64 KBUILD_BUILD_HOST=archlinux KBUILD_BUILD_USER=linux-aurora KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu, 10 Dec 2026 06:36:39 +0000'
mk() { make -C "$SRC" O="$OUT" LLVM=1 LOCALVERSION= BINDGEN="$TC/pkg58/bindgen-kernel.py" MODPOST="$HERE/bin/modpost-58" -j6 "$@"; }
D=drivers/media/platform/apple/ave
if [ ! -e "$OUT/vmlinux" ]; then
  mkdir -p "$OUT"; cp "$SDK/.config" "$OUT/.config"
  echo "-1-58" > "$OUT/localversion.10-pkgrel"
  mk olddefconfig
  cmp "$OUT/.config" "$SDK/.config" || { diff "$SDK/.config" "$OUT/.config"; exit 1; }
  mk CONFIG_RUST= modules_prepare
  cp "$SDK/vmlinux" "$OUT/vmlinux"
fi
mk CONFIG_RUST= "$D/apple-ave.ko"
cp "$OUT/$D/apple-ave.ko" "$HERE/result/apple-ave-$W-debug.ko"
llvm-strip --strip-debug -o "$HERE/result/apple-ave-$W.ko" "$OUT/$D/apple-ave.ko"
sha256sum "$HERE/result/apple-ave-$W.ko"
