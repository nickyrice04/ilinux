#!/bin/bash
# SPDX-License-Identifier: MIT
# VM only. Rebuild the pinned J716c kernel with the T6050 Wi-Fi fixes, check that nothing
# but the Wi-Fi module changed, and keep only that module. Nothing built here is booted.
set -euo pipefail
O=/mnt/job/out
R=/mnt/recipe
S=/mnt/inputs
P=/mnt/fixes
B=/mnt/reference
# The same work path as job 096, so the build matches the pinned one byte for byte.
M=/mnt/community096
W=$M/work
mkdir -p "$O" "$R" "$S" "$P" "$B" "$M"
for share in recipe inputs fixes reference; do
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
done
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "{\"exit\":%s,\"native_ready\":false}\n" "$rc" > "$O/exit.json"' EXIT
test "$(ls /sys/class/net)" = lo
command -v git
mount -t tmpfs -o size=32G,mode=0700 tmpfs "$M"
export TMPDIR=$M/tmp
mkdir -p "$TMPDIR"
python3 -I "$R/prepare.py" "$S" "$W" "$O"
. "$W/environment.sh"
export ARCH=arm64 LLVM=1 LC_ALL=C
export SOURCE_DATE_EPOCH=1794338095
export KBUILD_BUILD_USER=j716c KBUILD_BUILD_HOST=bringup KBUILD_BUILD_VERSION=1
export KBUILD_BUILD_TIMESTAMP="$(date -u -d "@$SOURCE_DATE_EPOCH")"
export RUSTC="$W/toolchain/bin/rustc" BINDGEN="$W/toolchain/bin/bindgen"
K=$W/linux
cd "$K"
make LLVM=1 LOCALVERSION= rustavailable > "$O/rustavailable.log" 2>&1
make LLVM=1 LOCALVERSION= olddefconfig > "$O/olddefconfig.log" 2>&1
python3 -I "$R/check_config.py" "$S/kernel.config" .config > "$O/full-config-comparison.json"
python3 -I "$R/apply_fixes.py" "$R/fixes.json" "$P" "$K" > "$O/fixes-applied.json"
printf '%s\n' 'CENTAURI_WIFI_FIX_BUILD_START'
start=$(date +%s)
make -j6 LLVM=1 LOCALVERSION= Image modules > "$O/make.log" 2>&1
printf '{"build_seconds":%s}\n' "$(( $(date +%s)-start ))" > "$O/build-time.json"
make LLVM=1 LOCALVERSION= INSTALL_MOD_PATH="$W/modules" INSTALL_MOD_STRIP=1 modules_install > "$O/modules-install.log" 2>&1
python3 -I "$R/compare.py" "$R/fixes.json" "$B" "$K" "$W/modules" "$O" > "$O/comparison.json"
printf '%s\n' 'CENTAURI_WIFI_FIX_BUILD_PASS_OFFLINE_ONLY'
