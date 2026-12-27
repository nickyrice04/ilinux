#!/bin/bash
# Build lastwait.ko. ./build.sh live   for the running 7.3.0-1-58-ARCH (recipe of ../camera/kmod, own output folder)
#                    ./build.sh guest  a small kernel from the same source with lock, RCU and sleep checking, for the virtual machine, and the module for it
# No network, nothing installed. Compiles in a scope with limits. Run under ../lab.lock.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"; HERE=$PWD; W=${1:?live or guest}
S=/home/omarchy/Projects/eyelinux/summit; TC=$S/toolchain; K=$S/rollout/camera/kmod; SRC=$K/src; OUT=$HERE/build/$W
SDK=$TC/sdk58/usr/lib/modules/7.3.0-1-58-ARCH/build
[ "${SCOPED:-}" ] || exec systemd-run --user --scope -q --slice=background.slice -p MemoryMax=24G -p MemorySwapMax=0 -p TasksMax=2000 -- env SCOPED=1 nice -n 10 "$HERE/build.sh" "$@"
export PATH=$K/bin:$S/rollout/camera/dl/llvm-23.1.5/x/bin:$TC/root/usr/bin:/usr/bin LD_LIBRARY_PATH=$TC/root/usr/lib LC_ALL=C TZ=UTC
export ARCH=arm64 KBUILD_BUILD_HOST=archlinux KBUILD_BUILD_USER=linux-aurora KBUILD_BUILD_VERSION=1 KBUILD_BUILD_TIMESTAMP='Thu, 10 Dec 2026 06:36:39 +0000'
mk() { make -C "$SRC" O="$OUT" LLVM=1 LOCALVERSION= -j12 "$@"; }
if [ "$W" = live ]; then
  export LIBCLANG_PATH=$TC/root/usr/lib RUST_LIB_SRC=$TC/rust/lib/rustlib/src/rust/library RUSTFMT=$TC/rust/bin/rustfmt AURORA_BINDGEN_REAL=$TC/patched/rust-bindgen-0.73.2/target/release/bindgen PATH=$TC/rust/bin:$PATH
  X=(BINDGEN="$TC/pkg58/bindgen-kernel.py" MODPOST="$K/bin/modpost-58" CONFIG_RUST=)
  if [ ! -e "$OUT/vmlinux" ]; then
    mkdir -p "$OUT"; cp "$SDK/.config" "$OUT/.config"; echo "-1-58" > "$OUT/localversion.10-pkgrel"
    mk "${X[@]:0:2}" olddefconfig; cmp "$OUT/.config" "$SDK/.config"
    mk "${X[@]}" modules_prepare; cp "$SDK/vmlinux" "$OUT/vmlinux"
  fi
  # For a module outside the tree, modpost reads this file for the versions and names of the running kernel's symbols.
  cp "$SDK/Module.symvers" "$OUT/Module.symvers"
  mk CONFIG_RUST= M="$HERE/module" MO="$HERE/build/mod-live" modules
else
  if [ ! -e "$OUT/arch/arm64/boot/Image" ]; then
    mkdir -p "$OUT"; mk allnoconfig KCONFIG_ALLCONFIG="$HERE/guest.config" > "$OUT.log"; mk Image >> "$OUT.log" 2>&1 || { tail -30 "$OUT.log"; exit 1; }
  fi
  mk modules_prepare >> "$OUT.log" 2>&1; mk M="$HERE/module" MO="$HERE/build/mod-guest" KBUILD_MODPOST_WARN=1 modules
fi
mkdir -p "$HERE/result"; cp "$HERE/build/mod-$W/lastwait.ko" "$HERE/result/lastwait-$W-debug.ko"; llvm-strip --strip-debug -o "$HERE/result/lastwait-$W.ko" "$HERE/build/mod-$W/lastwait.ko"
sha256sum "$HERE/result/lastwait-$W.ko"
