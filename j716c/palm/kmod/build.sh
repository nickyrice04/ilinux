#!/bin/bash
# Build hid-magicmouse.ko for the installed 7.3.0-1-58-ARCH from the pinned source. No network, nothing installed.
#   ./build.sh stock|palm|upstream     (upstream = today's upstream driver, only a yardstick for the tests)
# Same tools and steps as ../../camera/kmod/build.sh, whose rebuilt original matched the installed one.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
W=${1:?stock, palm or upstream}; HERE=$PWD; CAM=$(readlink -f ../../camera)
TC=/home/omarchy/Projects/eyelinux/summit/toolchain
SDK=$TC/sdk58/usr/lib/modules/7.3.0-1-58-ARCH/build
OUT=$HERE/out-$W; SRC=$CAM/kmod/src
if [ "$W" != stock ]; then
  SRC=$HERE/src-$W
  if [ ! -d "$SRC" ]; then
    cp -a --reflink=auto "$CAM/kmod/src" "$SRC"
    if [ "$W" = palm ]; then patch -d "$SRC" -p1 --fuzz=0 < patches/palm.patch
    else cp upstream/hid-magicmouse*.[ch] "$SRC/drivers/hid/"; fi
  fi
fi
[ "$(sha256sum < "$TC/dist/linux-aurora-headers-7.3.0.aurora1-58-aarch64.pkg.tar.xz" | cut -c1-64)" = 0374d14467d22821aee594810f368417e4b78db2ed64eae1075a3fde57b68e2f ]
export PATH=$CAM/kmod/bin:$CAM/dl/llvm-23.1.5/x/bin:$TC/rust/bin:$TC/root/usr/bin:/usr/bin
export LD_LIBRARY_PATH=$TC/root/usr/lib LIBCLANG_PATH=$TC/root/usr/lib LC_ALL=C TZ=UTC
export RUST_LIB_SRC=$TC/rust/lib/rustlib/src/rust/library RUSTFMT=$TC/rust/bin/rustfmt AURORA_BINDGEN_REAL=$TC/patched/rust-bindgen-0.73.2/target/release/bindgen
export ARCH=arm64 KBUILD_BUILD_HOST=archlinux KBUILD_BUILD_USER=linux-aurora KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu, 10 Dec 2026 06:36:39 +0000'
mk() { make -C "$SRC" O="$OUT" LLVM=1 LOCALVERSION= BINDGEN="$TC/pkg58/bindgen-kernel.py" MODPOST="$CAM/kmod/bin/modpost-58" -j6 "$@"; }
if [ ! -e "$OUT/vmlinux" ]; then
  mkdir -p "$OUT"; cp "$SDK/.config" "$OUT/.config"; echo "-1-58" > "$OUT/localversion.10-pkgrel"
  mk olddefconfig
  cmp "$OUT/.config" "$SDK/.config"
  mk CONFIG_RUST= modules_prepare
  cp "$SDK/vmlinux" "$OUT/vmlinux"
fi
mk CONFIG_RUST= drivers/hid/hid-magicmouse.ko
mkdir -p result
llvm-strip --strip-debug -o "result/hid-magicmouse-$W.ko" "$OUT/drivers/hid/hid-magicmouse.ko"
sha256sum "result/hid-magicmouse-$W.ko"
