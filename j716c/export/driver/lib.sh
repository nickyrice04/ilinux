# Shared by apply.sh, check.sh and undo.sh. Set TREE=/some/copy to rehearse on a copy without root.
REL=7.3.0-1-58-ARCH; TREE=${TREE:-}; M=$TREE/usr/lib/modules/$REL
OLD=$M/kernel/drivers/media/platform/apple/ave/apple-ave.ko; NEW=$M/updates/apple-ave.ko
OLD_SHA=90bd81c955fa7e57a322880d8fa861b4d556b319931a0469e4cc9a969af0f6a8
NEW_SHA=9bc6d2ea2e118dd84e356d00a7ca8637f5aba530ab6cf5092743f04d28b4bbf3
OLD_ID=8de6d4f82efb795ce1acf10d3b15b2242dbeff00; NEW_ID=659b9ec039c8e6669af136e5402a558a20f7a31b
SRC=$PWD/apple-ave.ko; STATE=$PWD/state${TREE:+-rehearsal}
INDEX="modules.alias modules.alias.bin modules.builtin.alias.bin modules.builtin.bin modules.dep modules.dep.bin modules.devname modules.softdep modules.symbols modules.symbols.bin modules.weakdep"
root() { if [ -n "$TREE" ]; then "$@"; else sudo -n "$@"; fi; }
is() { [ -f "$1" ] && [ "$(sha256sum < "$1" | cut -d' ' -f1)" = "$2" ]; }
die() { echo "STOP: $*" >&2; exit 1; }
index() { if [ -n "$TREE" ]; then depmod -b "$TREE" $REL; else sudo -n depmod $REL; fi; }
chosen() { modinfo ${TREE:+-b "$TREE"} -k $REL -F filename apple_ave 2>/dev/null | xargs -r readlink -f; }
loaded() { [ -z "$TREE" ] && [ -r /sys/module/apple_ave/notes/.note.gnu.build-id ] && od -An -tx1 -j16 /sys/module/apple_ave/notes/.note.gnu.build-id | tr -d ' \n'; }
others() { [ ! -d "$M/updates" ] || (cd "$M/updates" && find . -type f ! -name apple-ave.ko ! -name apple-ave.ko.part -exec sha256sum {} + | sort -k2); }
