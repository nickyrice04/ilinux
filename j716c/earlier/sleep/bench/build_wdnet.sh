#!/bin/bash
# Compile-test the s2idle WD2 net patch for apple-sleep, offline, without touching any kept tree.
#
# Builds drivers/soc/apple/{sleep.c,sleep-perf-step.S} as an external module from the scratch
# copies build/wdnet/a (build 58 as shipped) and build/wdnet/b (patched), so the warnings of
# the two can be compared. The module is never loaded: apple-sleep is built in (bool Kconfig),
# so modpost's unresolved symbols are expected and only reported.
#
#   bench/build_wdnet.sh k58        gcc, against the gcc compile-test tree build/k58
#   bench/build_wdnet.sh k58-kunit  same, with the KUnit cases compiled in (not linked)
#   bench/build_wdnet.sh sdk58      the signed build's own clang and SDK (summit/toolchain)
#
# One job, nice 19, AC and SoC die below 75 C (bench/guard.sh).
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
proj=$(cd "$here/../.." && pwd)
mode=${1:-k58}
"$here/bench/guard.sh"

kbuild() {
	cat > "$1/Kbuild" <<-'EOF'
	# Scratch compile test only: the in-tree driver is built in.
	obj-m := apple-sleep.o
	apple-sleep-y := sleep.o sleep-perf-step.o
	EOF
}

run() {
	local v=$1 src=$here/build/wdnet/$1/drivers/soc/apple
	local out=$here/build/wdnet/out-$mode-$v log=$here/build/wdnet/build-$mode-$v.log
	local extra=()
	[[ $mode == k58-kunit ]] && extra=(KCFLAGS=-DCONFIG_APPLE_SOC_SLEEP_KUNIT_TEST=1)
	kbuild "$src"
	rm -rf "$out"
	mkdir -p "$out"
	set +e
	case $mode in
	k58|k58-kunit)
		nice -n 19 make -j1 -C "$here/build/k58" M="$src" MO="$out" \
			KBUILD_MODPOST_WARN=1 W=1 "${extra[@]}" modules > "$log" 2>&1
		;;
	sdk58)
		local KDIR=$proj/summit/toolchain/sdk58/usr/lib/modules/7.3.0-1-58-ARCH/build
		local P=$proj/summit/toolchain/root/usr
		PATH=$P/bin:/usr/bin LD_LIBRARY_PATH=$P/lib LIBCLANG_PATH=$P/lib ARCH=arm64 LLVM=1 \
			nice -n 19 make -j1 -C "$KDIR" M="$src" MO="$out" LLVM=1 \
			KBUILD_MODPOST_WARN=1 W=1 modules > "$log" 2>&1
		;;
	*) echo "unknown mode $mode" >&2; exit 2 ;;
	esac
	local rc=$?
	set -e
	rm -f "$src/Kbuild"
	# modpost fails on a built-in driver's missing MODULE_LICENSE() and its unexported
	# imports: expected. The compile is what counts.
	local objs=missing
	[[ -s $out/sleep.o && -s $out/sleep-perf-step.o ]] && objs=built
	printf '%s %s: objects %s, %d compiler warnings, %d compiler errors (make exit %d: modpost)\n' \
		"$mode" "$v" "$objs" "$(grep -c 'warning:' "$log")" "$(grep -c 'error:' "$log")" "$rc"
	[[ $objs == built ]]
}

for v in a b; do run "$v"; done
for v in a b; do
	grep -E 'warning:|error:' "$here/build/wdnet/build-$mode-$v.log" |
		sed -E 's#^.*/drivers/soc/apple/##; s/:[0-9]+:[0-9]+:/:/' | sort -u \
		> "$here/build/wdnet/diag-$mode-$v.txt" || true
done
echo "--- diagnostics only in the patched build:"
comm -13 "$here/build/wdnet/diag-$mode-a.txt" "$here/build/wdnet/diag-$mode-b.txt" || true
