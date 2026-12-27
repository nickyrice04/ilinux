#!/bin/bash
# Private compile test of the AUSS backport (patches/0001-*.patch).
#
#  1. builds dtc from build 58's own scripts/dtc (host gcc; flex and bison
#     generate its lexer and parser here), into build/dtb/dtc/;
#  2. compiles t6050-j716c.dtb from build 58's unpatched sources (read-only)
#     and from the patched private copy in src58/, as the kernel build does
#     (cpp -D__DTS__, then dtc -b 0);
#  3. checks the unpatched result against the DTB this kernel package
#     installed, and lists every difference between the two compiled DTBs.
#
# Reads the 58 tree and the installed DTB, writes only build/dtb/.
#   nice -n 19 bash tools/dtbcheck.sh
set -euo pipefail
E=$(cd "$(dirname "$0")/.." && pwd)
S=$(cd "$E/../upstream/src58/linux" && pwd)
B=$E/build/dtb
INST=/usr/lib/modules/7.3.0-1-58-ARCH/dtbs/t6050-j716c.dtb
renice -n 19 -p $$ >/dev/null
rm -rf "$B"; mkdir -p "$B/dtc"
D=$S/scripts/dtc

echo "== dtc from $D"
( cd "$B/dtc"
  flex -o dtc-lexer.lex.c "$D/dtc-lexer.l"
  bison -d -o dtc-parser.tab.c "$D/dtc-parser.y"
  gcc -O1 -DNO_YAML -I"$D" -I"$D/libfdt" -I. -o dtc \
      "$D"/{dtc,flattree,fstree,data,livetree,treesource,srcpos,checks,util}.c \
      dtc-lexer.lex.c dtc-parser.tab.c )
"$B/dtc/dtc" --version

build() {   # $1: tree holding arch/arm64/boot/dts/apple, $2: output stem
	local A=$1/arch/arm64/boot/dts/apple
	cpp -nostdinc -I"$A" -I"$D/include-prefixes" -undef -D__DTS__ \
	    -x assembler-with-cpp -o "$2.pre.dts" "$A/t6050-j716c.dts"
	"$B/dtc/dtc" -q -O dtb -o "$2.dtb" -b 0 -i "$A" $3 "$2.pre.dts"
}

for flags in "" "-@"; do
	echo "== baseline, dtc flags '${flags}'"
	build "$S" "$B/base" "$flags"
	if cmp -s "$B/base.dtb" "$INST"; then
		echo "baseline: byte-identical to $INST"
		break
	fi
	echo "baseline: differs from $INST (flags '${flags}')"
done
cmp -s "$B/base.dtb" "$INST" || { echo "FAIL: no flag set reproduces the installed DTB"; \
	python3 -I -B "$E/tools/fdt.py" diff "$INST" "$B/base.dtb" | head -20; exit 1; }

echo "== patched (src58/)"
build "$E/src58" "$B/auss" "$flags"
sha256sum "$INST" "$B/base.dtb" "$B/auss.dtb"
echo "== differences, installed/baseline -> patched"
python3 -I -B "$E/tools/fdt.py" diff "$B/base.dtb" "$B/auss.dtb" | tee "$B/diff.txt"
python3 -I -B "$E/tools/fdt.py" expect-auss "$B/base.dtb" "$B/auss.dtb"
