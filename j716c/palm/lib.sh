# Shared by apply.sh, check.sh and undo.sh. Set TREE=/some/copy to rehearse on a copy without root.
REL=7.3.0-1-58-ARCH; TREE=${TREE:-}
OLD=$TREE/usr/lib/modules/$REL/kernel/drivers/hid/hid-magicmouse.ko
DIR=$TREE/usr/local/lib/eyelinux-palm; NEW=$DIR/$REL/hid-magicmouse.ko; RULE=$TREE/etc/modprobe.d/eyelinux-palm.conf
SRC=$PWD/kmod/result/hid-magicmouse-palm.ko; SRCRULE=$PWD/eyelinux-palm.conf
OLD_SHA=91898c372b45f298670d7a0cb5e93560b55bf4835aaa3750d43626ebcfd2296f
NEW_SHA=5c4e6d96dbc040322e7f653eb91a12a5fbf4f0329ec57a2f071c1c04f47d1bf2
RULE_SHA=7a941bb4e14159f4208c4122b0bd632f96966631aaf3c49bb52e73477550051a
OLD_ID=608b456a3d38963941a4030cad5e779a88c359d3; NEW_ID=d0a20c544edbeec81f00a875f3595f8a74420798
root() { if [ -n "$TREE" ]; then "$@"; elif [ -t 0 ]; then sudo "$@"; else sudo -n "$@"; fi; }
is() { [ -f "$1" ] && [ "$(sha256sum < "$1" | cut -d' ' -f1)" = "$2" ]; }
die() { echo "STOP: $*" >&2; exit 1; }
# What a start would run for the trackpad driver, without running it.
plan() { modprobe ${TREE:+-d "$TREE" -C "$TREE/etc/modprobe.d"} -S $REL --show-depends hid_magicmouse 2>&1; }
plan_new() { plan | grep -q "^install /usr/bin/insmod /usr/local/lib/eyelinux-palm/"; }
plan_old() { plan | tail -1 | grep -q "^insmod .*/kernel/drivers/hid/hid-magicmouse.ko"; }
loaded() { [ -z "$TREE" ] && [ -r /sys/module/hid_magicmouse/notes/.note.gnu.build-id ] && od -An -tx1 -j16 /sys/module/hid_magicmouse/notes/.note.gnu.build-id | tr -d ' \n'; }
