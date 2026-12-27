# Shared by apply.sh, check.sh and undo.sh. Set TREE=/some/copy to rehearse on a copy without root.
REL=7.3.0-1-58-ARCH; TREE=${TREE:-}; M=$TREE/usr/lib/modules/$REL
OLD=$M/kernel/drivers/media/platform/apple/isp/apple-isp.ko; NEW=$M/updates/apple-isp.ko
OLD_SHA=6d4442226ace4115e879f756175033f9f43835c81e44f94a1406642e9d2360c5
NEW_SHA=601d02925f1a5ec9414e32c2fa1ef8771ada3c99eaf48c35b55896da62b0ce28
OLD_ID=578874493d0e176094344f099ee0bbee5d581959; NEW_ID=2dfe6b2de5d410cde1005295f3e48b86f5929bc8
SRC=$PWD/kmod/result/apple-isp-fixed.ko; STATE=$PWD/state${TREE:+-rehearsal}
INDEX="modules.alias modules.alias.bin modules.builtin.alias.bin modules.builtin.bin modules.dep modules.dep.bin modules.devname modules.softdep modules.symbols modules.symbols.bin modules.weakdep"
root() { if [ -n "$TREE" ]; then "$@"; else sudo -n "$@"; fi; }
is() { [ -f "$1" ] && [ "$(sha256sum < "$1" | cut -d' ' -f1)" = "$2" ]; }
die() { echo "STOP: $*" >&2; exit 1; }
index() { if [ -n "$TREE" ]; then depmod -b "$TREE" $REL; else sudo -n depmod $REL; fi; }
chosen() { modinfo ${TREE:+-b "$TREE"} -k $REL -F filename apple_isp 2>/dev/null | xargs -r readlink -f; }
loaded() { [ -z "$TREE" ] && [ -r /sys/module/apple_isp/notes/.note.gnu.build-id ] && od -An -tx1 -j16 /sys/module/apple_isp/notes/.note.gnu.build-id | tr -d ' \n'; }
