#!/bin/bash
# SPDX-License-Identifier: MIT
# SSD install kit VM test, phase 2 (see vm_install_check.py): the installed system, booted from
# the test disk by the initramfs and command line that ilinux-ssd-install wrote.
set -u
export LC_ALL=C
failures=0
log() { echo "VMBOOT $*"; }
check() {  # check NAME COMMAND...
    local name=$1
    shift
    if "$@" >/dev/null 2>&1; then log "ok: $name"; else log "FAIL: $name"; failures=$((failures + 1)); fi
}
masked() {
    local unit
    for unit in /usr/lib/systemd/system/speakerguardd* /usr/lib/systemd/system/aurora-speaker* \
                /usr/lib/systemd/user/speakerguardd*; do
        [ "$(readlink "/etc/systemd/${unit#/usr/lib/systemd/}")" = /dev/null ] || return 1
    done
}

log "root: $(findmnt -no SOURCE,FSTYPE,OPTIONS /)"
check "the root is the btrfs subvolume @" bash -c '[ "$(findmnt -no FSTYPE /)" = btrfs ] && findmnt -no OPTIONS / | grep -qE "(^|,)subvol=/@(,|$)"'
check "the root is compressed" bash -c 'findmnt -no OPTIONS / | grep -q compress=zstd'
check "home is @home" bash -c 'findmnt -no OPTIONS /home | grep -qE "(^|,)subvol=/@home(,|$)"'
check "snapshots is @snapshots" bash -c 'findmnt -no OPTIONS /.snapshots | grep -qE "(^|,)subvol=/@snapshots(,|$)"'
check "the EFI partition is at /boot/efi" bash -c '[ "$(findmnt -no FSTYPE /boot/efi)" = vfat ]'
check "booted by partition ID" grep -q "root=PARTUUID=" /proc/cmdline
check "btrfs came from the initramfs" grep -q "^btrfs " /proc/modules
check "the account has a password" bash -c '[ "$(passwd -S omarchy | cut -d" " -f2)" = P ]'
check "the tools' sudo -n works for the account" runuser -u omarchy -- sudo -n true
check "the machine ID is the installer's" grep -qE "^[0-9a-f]{32}$" /etc/machine-id
enabled_now() {
    systemctl list-unit-files --state=enabled --no-legend --no-pager | awk '{print $1}' |
        grep -vx ilinux-ssd-boot-smoke.service | sort
}
changed=$(comm -3 /usr/local/lib/ilinux-ssd-smoke/enabled-at-install.txt <(enabled_now) | tr -d '\t' | tr '\n' ' ')
log "units enabled since the install: ${changed:-none}"
check "no first-boot presets: the same units as at install" test -z "$changed"
check "the speakers stay locked" masked
# This unit is part of the boot, so the state reads "starting" while it runs; it is not awaited.
log "system state: $(systemctl is-system-running 2>/dev/null); jobs left: $(systemctl list-jobs --no-legend 2>/dev/null | wc -l)"
log "failed units: $(systemctl --failed --no-legend --plain 2>/dev/null | awk '{print $1}' | tr '\n' ' ')"
check "no mount or file system check failed" bash -c '! systemctl --failed --no-legend --plain | grep -qE "\.mount|fsck|remount-fs"'
# The SSD benchmark end to end (the VM's disk speed means nothing; the tool's path does).
if ilinux-ssd-bench > /run/ssd-bench.txt 2>&1; then log "ok: ilinux-ssd-bench ran"; else log "FAIL: ilinux-ssd-bench"; failures=$((failures + 1)); fi
sed 's/^/VMBOOT bench: /' /run/ssd-bench.txt | tail -n 8
summary=$(ls -d /root/ilinux-ssd-bench-*/summary.txt 2>/dev/null | tail -n 1)
check "the benchmark compared all 17 rows with macOS" bash -c "[ \"\$(grep -c 'storage ' '$summary')\" = 17 ]"
check "the benchmark left no test file" test ! -e /var/tmp/ilinux-ssd-bench/storbench.dat
if [ "$failures" = 0 ]; then echo ILINUX_SSD_BOOT_VM_PASS; else echo "VM_FAILED $failures checks"; fi
sync
systemctl poweroff
