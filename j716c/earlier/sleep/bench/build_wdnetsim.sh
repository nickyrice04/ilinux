#!/bin/bash
# Build kmod/wdnetsim for the QEMU test kernel (build/kvirt) from the patched apple-sleep
# sources, and add it to the bench initramfs. QEMU bench only; never for a real kernel.
#   bench/build_wdnetsim.sh [patched drivers/soc/apple]   (default build/wdnet/b/...)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
S=$(dirname "$here")
src=$(cd "${1:-$S/build/wdnet/b/drivers/soc/apple}" && pwd)
gen=$S/build/wdnet/gen-kvirt
out=$S/build/mod-kvirt/wdnetsim
export ARCH=arm64 PATH=$S/build/tools/bin:$PATH
"$here/guard.sh" >/dev/null
mkdir -p "$gen" "$out"
python3 -I -B "$S/tests/wdnet/extract.py" "$src/sleep.c" > "$gen/wdnet_extract.h"
nice -n 19 make -s -C "$S/build/kvirt" M="$S/kmod/wdnetsim" MO="$out" -j1 W=1 \
	WDNET_SRC="$src" WDNET_GEN="$gen" modules > "$out/build.log" 2>&1 ||
	{ echo "FAIL"; grep -E 'error|warning' "$out/build.log" | head -20; exit 1; }
if grep -E '(error|warning):' "$out/build.log" >/dev/null; then
	echo "WARN"; grep -E '(error|warning):' "$out/build.log" | head -10
fi
echo "ok kvirt/wdnetsim: $(stat -c %s "$out/wdnetsim.ko") bytes"
