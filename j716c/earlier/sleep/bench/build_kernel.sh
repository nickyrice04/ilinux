#!/bin/bash
# Build the QEMU "virt" test kernel from the pinned build 58 source.
# Everything stays under summit/sleep: the source tree is only read (O= build).
# Low priority, at most 3 jobs, refuses to start on battery or when hot.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
sleep_dir=$(dirname "$here")
src=${SRC:-$sleep_dir/upstream/src58/linux}
out=${OUT:-$sleep_dir/build/kvirt}
frag=$here/kernel-virt.config
jobs=${JOBS:-3}
export PATH=$sleep_dir/build/tools/bin:$PATH
export ARCH=arm64 KBUILD_BUILD_USER=eyelinux KBUILD_BUILD_HOST=summit-sleep

"$here/guard.sh"
[[ -f $src/Makefile ]] || { echo "missing source tree $src" >&2; exit 1; }
(( jobs <= 3 )) || { echo "at most 3 jobs" >&2; exit 1; }
mkdir -p "$out"

nice -n 19 make -s -C "$src" O="$out" allnoconfig
nice -n 19 "$src/scripts/kconfig/merge_config.sh" -m -O "$out" "$out/.config" "$frag" >/dev/null
nice -n 19 make -s -C "$src" O="$out" olddefconfig

# Every line of the fragment must have survived olddefconfig.
missing=0
while IFS= read -r line; do
  case $line in
    CONFIG_*=*) grep -qxF "$line" "$out/.config" || { echo "not applied: $line" >&2; missing=1; } ;;
    "# CONFIG_"*" is not set")
      opt=${line#\# }; opt=${opt%% *}
      grep -q "^$opt=" "$out/.config" && { echo "unexpectedly set: $opt" >&2; missing=1; } ;;
  esac
done < "$frag"
(( missing == 0 )) || exit 1

nice -n 19 make -C "$src" O="$out" -j"$jobs" Image modules 2>&1 | tail -n 5
ls -l "$out/arch/arm64/boot/Image"
sha256sum "$out/arch/arm64/boot/Image" "$out/.config" > "$out/SHA256SUMS"
