#!/bin/bash
# Build apple-isp.ko for the running 7.3.0-1-58-ARCH from the pinned source, in-tree, no network,
# nothing installed.   ./build.sh stock|fixed
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
W=${1:?stock or fixed}; HERE=$PWD
SDK=/home/omarchy/Projects/eyelinux/summit/toolchain/sdk58/usr/lib/modules/7.3.0-1-58-ARCH/build
TC=/home/omarchy/Projects/eyelinux/summit/toolchain
SRC=$HERE/src; OUT=$HERE/out-$W
if [ "$W" = fixed ]; then
  SRC=$HERE/src-fixed
  if [ ! -d "$SRC" ]; then cp -a --reflink=auto src "$SRC"; patch -d "$SRC" -p1 --fuzz=0 < patches/first-use.patch; fi
fi
[ "$(sha256sum < "$TC/dist/linux-aurora-headers-7.3.0.aurora1-58-aarch64.pkg.tar.xz" | cut -c1-64)" = 0374d14467d22821aee594810f368417e4b78db2ed64eae1075a3fde57b68e2f ]
export PATH=$HERE/bin:/home/omarchy/Projects/eyelinux/summit/rollout/camera/dl/llvm-23.1.5/x/bin:$TC/rust/bin:$TC/root/usr/bin:/usr/bin
export LD_LIBRARY_PATH=$TC/root/usr/lib LIBCLANG_PATH=$TC/root/usr/lib LC_ALL=C TZ=UTC
export RUST_LIB_SRC=$TC/rust/lib/rustlib/src/rust/library RUSTFMT=$TC/rust/bin/rustfmt AURORA_BINDGEN_REAL=$TC/patched/rust-bindgen-0.73.2/target/release/bindgen
export ARCH=arm64 KBUILD_BUILD_HOST=archlinux KBUILD_BUILD_USER=linux-aurora KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu, 10 Dec 2026 06:36:39 +0000'
mk() { make -C "$SRC" O="$OUT" LLVM=1 LOCALVERSION= BINDGEN="$TC/pkg58/bindgen-kernel.py" MODPOST="$HERE/bin/modpost-58" -j6 "$@"; }
ISP=drivers/media/platform/apple/isp
if [ ! -e "$OUT/.config" ]; then
  mkdir "$OUT"; cp "$SDK/.config" "$OUT/.config"
  echo "-1-58" > "$OUT/localversion.10-pkgrel"
  mk olddefconfig
  cmp "$OUT/.config" "$SDK/.config" || { diff "$SDK/.config" "$OUT/.config"; exit 1; }
  # CONFIG_RUST= only keeps make from compiling the Rust runtime, which this C module does not use.
  # The C code still sees the full, unchanged configuration.
  mk CONFIG_RUST= modules_prepare
  cp "$SDK/vmlinux" "$OUT/vmlinux"
fi
mk CONFIG_RUST= "$ISP/apple-isp.ko"
mkdir -p "$HERE/result"
cp "$OUT/$ISP/apple-isp.ko" "$HERE/result/apple-isp-$W-debug.ko"
llvm-strip --strip-debug -o "$HERE/result/apple-isp-$W.ko" "$OUT/$ISP/apple-isp.ko"
sha256sum "$HERE/result/apple-isp-$W.ko"
