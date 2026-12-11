#!/bin/bash
# SPDX-License-Identifier: MIT
# Run the repair start's script (tools/usb1-omarchy/ssd/repair-modules/repair.sh) in the network-
# isolated ARM64 build VM against the kit v9 root, the way the repair initramfs runs it: sourced,
# with the root at repair_root, using the root's own mv, ln and rm through its own loader. Cases:
#   1. both kernels' modules in .old (the M5 now): both move back, the cleanup service is masked
#      and no longer pulled in by basic.target, and the log and the console line say so;
#   2. the same again: nothing moves, nothing fails;
#   3. no module folders anywhere: it says so and still returns, so systemd would start.
# It also checks the repair initramfs: v9's entries unchanged but init and repair.sh, init sourcing
# repair.sh right before switch_root, and init passing bash -n.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
B=/mnt/v9root
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
mkdir -p "$B"
mountpoint -q "$B" || mount -t virtiofs v9root "$B" -o ro
findmnt -n -o OPTIONS -M "$B" | grep -Eq '(^|,)ro(,|$)'
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"
W=$(mktemp -d /run/j716c-repair.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R"
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
status=0
check() { if eval "$2"; then echo "PASS $1" >> "$O/summary.txt"; else echo "FAIL $1" >> "$O/summary.txt"; status=1; fi; }
repair() { repair_root=$R bash -c 'say() { echo "SAY: $1"; }; . "$1"' _ "$J/repair.sh" > "$O/$1.txt" 2>&1; echo "exit $?" >> "$O/$1.txt"; }

check "the root has the service's enable link" '[ -L "$R/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service" ]'
# The M5's state: the cleanup service moved each kernel's folder into .old. The kit root has
# -51's real folder, so it moves (with a marker file added); -58 gets a stand-in.
mkdir -p "$R/usr/lib/modules/.old"
for k in 7.3.0-1-51-ARCH 7.3.0-1-58-ARCH; do
    [ -d "$R/usr/lib/modules/$k" ] || mkdir -p "$R/usr/lib/modules/$k/kernel/drivers"
    mkdir -p "$R/usr/lib/modules/$k/kernel/drivers"
    printf 'module %s\n' "$k" > "$R/usr/lib/modules/$k/kernel/drivers/test.ko"
    mv "$R/usr/lib/modules/$k" "$R/usr/lib/modules/.old/$k"
done
check "the stage is the M5's: no kernel folder in place" '[ ! -e "$R/usr/lib/modules/7.3.0-1-51-ARCH" ] && [ ! -e "$R/usr/lib/modules/7.3.0-1-58-ARCH" ]'
repair case1
check "case 1 returns 0" 'grep -qx "exit 0" "$O/case1.txt"'
for k in 7.3.0-1-51-ARCH 7.3.0-1-58-ARCH; do
    check "case 1 moves $k back" '[ -f "$R/usr/lib/modules/'"$k"'/kernel/drivers/test.ko" ] && [ ! -e "$R/usr/lib/modules/.old/'"$k"'" ]'
done
check "case 1 masks the service" '[ "$(readlink "$R/etc/systemd/system/linux-modules-cleanup.service")" = /dev/null ]'
check "case 1 drops the enable link" '[ ! -e "$R/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service" ] && [ ! -L "$R/etc/systemd/system/basic.target.wants/linux-modules-cleanup.service" ]'
check "case 1 logs both kernels" '[ "$(grep -c "moved back from .old" "$R/var/log/ilinux-repair.log")" = 2 ]'
check "case 1 prints one console line" 'grep -q "^SAY: repair: .*moved back from .old.*masked" "$O/case1.txt"'
repair case2
check "case 2 returns 0" 'grep -qx "exit 0" "$O/case2.txt"'
check "case 2 finds both in place" '[ "$(grep -o "in place" "$O/case2.txt" | wc -l)" = 2 ]'
rm -rf "$R/usr/lib/modules/7.3.0-1-51-ARCH" "$R/usr/lib/modules/7.3.0-1-58-ARCH" "$R/usr/lib/modules/.old/"*
repair case3
check "case 3 returns 0" 'grep -qx "exit 0" "$O/case3.txt"'
check "case 3 says nothing to move back" '[ "$(grep -o "missing, with no copy in .old" "$O/case3.txt" | wc -l)" = 2 ]'
cp "$R/var/log/ilinux-repair.log" "$O/ilinux-repair.log"

# The repair initramfs itself.
python3 -I -B - "$J/v9-initramfs.cpio.gz" "$J/repair-initramfs.cpio.gz" "$O" <<'PY' >> "$O/summary.txt"
import gzip, sys
from pathlib import Path
def parse(data):
    out, at = {}, 0
    while True:
        f = [int(data[at+6+8*i:at+14+8*i], 16) for i in range(13)]
        name = data[at+110:at+110+f[11]-1].decode(); at = (at+110+f[11]+3) & ~3
        if name == "TRAILER!!!": return out
        out[name] = (f[1], data[at:at+f[6]], f[9], f[10]); at = (at+f[6]+3) & ~3
v9 = parse(gzip.decompress(Path(sys.argv[1]).read_bytes()))
new = parse(gzip.decompress(Path(sys.argv[2]).read_bytes()))
changed = sorted(n for n in new if v9.get(n) != new[n])
print(("PASS" if changed == ["init", "repair.sh"] and set(v9) <= set(new) else "FAIL") + " only init and repair.sh differ from v9's: " + " ".join(changed))
init = new["init"][1].decode().splitlines()
i = init.index("exec switch_root /new_root /usr/lib/systemd/systemd")
print(("PASS" if init[i-1] == ". /repair.sh" and init[i-2].startswith("mount -t btrfs") else "FAIL") + " init sources repair.sh between the root mount and switch_root")
Path(sys.argv[3], "init").write_text("\n".join(init) + "\n")
Path(sys.argv[3], "repair.sh.from-image").write_bytes(new["repair.sh"][1])
PY
check "the image's init passes bash -n" 'bash -n "$O/init"'
check "the image carries this repair.sh" 'cmp -s "$O/repair.sh.from-image" "$J/repair.sh"'
grep -q '^FAIL' "$O/summary.txt" && status=1
exit "$status"
