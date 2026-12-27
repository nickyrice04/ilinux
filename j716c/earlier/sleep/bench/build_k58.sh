#!/bin/bash
# Prepare an O= build tree from the running build 58 configuration so that
# out-of-tree modules (kmod/eyepmwd) and patched Apple driver objects can be
# compile-tested against the exact J716c configuration.
#
# The shipped kernel was built with clang/LLVM; this machine only has gcc, so
# olddefconfig drops clang-only options (and Rust, which needs rustc). The
# difference is written to $out/config-delta.txt. Objects built here are for
# compile testing only; a loadable module must come from the kernel build that
# produced the running image (see TRACE.md).
#
# Usage: bench/build_k58.sh [make targets...]   (default: modules_prepare)
# Env:   DEADLINE=<epoch seconds> stops the build at that time (coordination
#        windows), JOBS<=3, OUT, SRC.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
sleep_dir=$(dirname "$here")
src=${SRC:-$sleep_dir/upstream/src58/linux}
out=${OUT:-$sleep_dir/build/k58}
jobs=${JOBS:-3}
export PATH=$sleep_dir/build/tools/bin:$PATH
export ARCH=arm64 KBUILD_BUILD_USER=eyelinux KBUILD_BUILD_HOST=summit-sleep
(( jobs <= 3 )) || { echo "at most 3 jobs" >&2; exit 1; }
"$here/guard.sh"

limit=()
if [[ -n ${DEADLINE:-} ]]; then
  left=$(( DEADLINE - $(date +%s) ))
  (( left > 60 )) || { echo "less than a minute before the deadline" >&2; exit 5; }
  limit=(timeout --signal=INT --kill-after=20 "$left")
fi

mkdir -p "$out"
if [[ ! -f $out/.config ]]; then
  cp /usr/lib/modules/7.3.0-1-58-ARCH/config "$out/config-58"
  cp "$out/config-58" "$out/.config"
  nice -n 19 make -s -C "$src" O="$out" olddefconfig
  # What the gcc toolchain changed relative to the shipped configuration.
  diff <(grep -E '^(CONFIG_|# CONFIG_)' "$out/config-58" | sort) \
       <(grep -E '^(CONFIG_|# CONFIG_)' "$out/.config" | sort) > "$out/config-delta.txt" || true
fi
targets=("$@")
(( ${#targets[@]} )) || targets=(modules_prepare)
"${limit[@]}" nice -n 19 make -C "$src" O="$out" -j"$jobs" "${targets[@]}" 2>&1 | tail -n 15
