#!/bin/bash
# Build feed.ko for the test machine with the tree that ../../kmod/build.sh stock left behind.
set -euo pipefail
H=$(dirname "$(readlink -f "$0")"); K=$(readlink -f "$H/../../kmod"); CAM=$(readlink -f "$K/../../camera"); TC=/home/omarchy/Projects/eyelinux/summit/toolchain
export PATH=$CAM/kmod/bin:$CAM/dl/llvm-23.1.5/x/bin:$TC/rust/bin:$TC/root/usr/bin:/usr/bin LD_LIBRARY_PATH=$TC/root/usr/lib LC_ALL=C ARCH=arm64
export PALM_OUT=$K/out-stock
make -C "$K/out-stock" M="$H" LLVM=1 LOCALVERSION= CONFIG_RUST= MODPOST="$H/modpost" CONFIG_DEBUG_INFO_BTF_MODULES= -j2 modules
