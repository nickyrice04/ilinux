#!/bin/bash
# SPDX-License-Identifier: MIT
# SSD install kit VM test, phase 1 (see vm_install_check.py). Runs in the install kit's RAM
# session, whose NVMe drive is a disk image laid out like the Mac's SSD.
set -u
export LC_ALL=C
disk=/dev/nvme0n1 esp=/dev/nvme0n1p3 root=/dev/nvme0n1p4
here=/usr/local/lib/ilinux-ssd-smoke
failures=0
log() { echo "VMINSTALL $*"; }
check() {  # check NAME COMMAND...
    local name=$1
    shift
    if "$@" >/dev/null 2>&1; then log "ok: $name"; else log "FAIL: $name"; failures=$((failures + 1)); fi
}
finish() {
    if [ "$failures" = 0 ]; then echo ILINUX_SSD_INSTALL_VM_PASS; else echo "VM_FAILED $failures checks"; fi
    sync
    systemctl poweroff
    exit 0
}
refused() {  # refused PATTERN [ARGS...]: the installer refuses, saying PATTERN
    local pattern=$1 out code
    shift
    out=$(ilinux-ssd-install "$@" 2>&1)
    code=$?
    log "  said: $(tail -n 1 <<<"$out")"
    [ "$code" = 1 ] && grep -qE "REFUSED: .*$pattern" <<<"$out"
}
masked_copy() {  # every speaker unit masked in the root at $1
    local unit
    for unit in "$1"/usr/lib/systemd/system/speakerguardd* "$1"/usr/lib/systemd/system/aurora-speaker* \
                "$1"/usr/lib/systemd/user/speakerguardd*; do
        [ "$(readlink "$1/etc/systemd/${unit#"$1"/usr/lib/systemd/}")" = /dev/null ] || return 1
    done
}

for _ in $(seq 60); do [ -b /dev/nvme0n1p5 ] && break; sleep 1; done
[ -b "$disk" ] || { log "FAIL: no NVMe drive ($(ls /sys/block | tr '\n' ' '))"; failures=1; finish; }
log "drive: $(cat /sys/block/nvme0n1/size) sectors of 512 B"
mkdir -p /mnt/probe /mnt/t /mnt/e /mnt/top

# The EFI partition as macOS left it: an empty FAT32 file system.
mkfs.vfat -F 32 "$esp" >/dev/null || { log "FAIL: mkfs.vfat"; failures=1; finish; }

# Refusals before anything is written.
mount "$esp" /mnt/probe && mkdir /mnt/probe/aurora && umount /mnt/probe
check "an EFI partition with files needs --reinstall" refused "holds files \(aurora\)"
mkfs.vfat -F 32 "$esp" >/dev/null
mv /etc/systemd/system/speakerguardd-v2.service /run/speaker-mask
check "an unmasked speaker unit is refused" refused "speakerguardd-v2.service is not masked"
mv /run/speaker-mask /etc/systemd/system/speakerguardd-v2.service
check "a short password is refused" bash -c 'printf "short\n" > /run/short; ! ilinux-ssd-install --write --yes --password-file /run/short'
check "the refusals wrote nothing" test -z "$(blkid -p -o value -s TYPE "$root")"

# The dry run, then the install.
if ilinux-ssd-install > /run/dry.txt 2>&1; then log "ok: dry run"; else log "FAIL: dry run"; failures=$((failures + 1)); fi
sed 's/^/VMINSTALL dry: /' /run/dry.txt
check "the dry run wrote nothing" test -z "$(blkid -p -o value -s TYPE "$root")"
printf 'vm-test-password\n' > /run/password
start=$(date +%s)
if ilinux-ssd-install --write --yes --password-file /run/password > /run/install.txt 2>&1; then
    log "ok: install"
else
    log "FAIL: install"
    failures=$((failures + 1))
fi
sed 's/^/VMINSTALL install: /' /run/install.txt
log "install took $(($(date +%s) - start)) s"
check "a second install needs --reinstall" refused "holds files \(aurora\)"
boot_copy=$(ls -d /home/omarchy/ilinux-ssd-*/ssd-boot-v9.PRIVATE.bin 2>/dev/null | tail -n 1)
check "a private boot copy for the M1" bash -c "[ -n '$boot_copy' ] && [ \"\$(stat -c '%a %U' '$boot_copy')\" = '600 omarchy' ]"

# The result, read-only.
esp_id=$(blkid -p -o value -s PART_ENTRY_UUID "$esp")
root_id=$(blkid -p -o value -s PART_ENTRY_UUID "$root")
mount -o ro,subvolid=5 "$root" /mnt/top
check "subvolumes @, @home, @snapshots" test -d /mnt/top/@/etc -a -d /mnt/top/@home -a -d /mnt/top/@snapshots
log "root usage: $(du -sh --apparent-size /mnt/top/@ 2>/dev/null | cut -f1) apparent; $(btrfs filesystem df /mnt/top 2>/dev/null | grep '^Data' | tr -s ' ')"
umount /mnt/top
mount -o ro,subvol=@ "$root" /mnt/t
mount -o ro "$esp" /mnt/e
check "fstab: root by partition ID" grep -q "^PARTUUID=$root_id / btrfs rw,noatime,compress=zstd,subvol=@ " /mnt/t/etc/fstab
check "fstab: home and snapshots" grep -q "^PARTUUID=$root_id /home btrfs .*subvol=@home " /mnt/t/etc/fstab
check "fstab: EFI partition, nofail" grep -q "^PARTUUID=$esp_id /boot/efi vfat .*nofail" /mnt/t/etc/fstab
check "a new machine ID" bash -c '[[ $(cat /mnt/t/etc/machine-id) =~ ^[0-9a-f]{32}$ ]] && ! cmp -s /mnt/t/etc/machine-id /etc/machine-id'
check "the account has the new password" bash -c 'grep -qE "^omarchy:\\\$[^:]{20,}:" /mnt/t/etc/shadow && ! cmp -s /mnt/t/etc/shadow /etc/shadow'
check "the throwaway password's seed is gone" test ! -e /mnt/t/usr/share/ilinux/session-account
check "the RAM session's sudo note is replaced" test ! -e /mnt/t/etc/sudoers.d/90-ilinux-ram-session
check "sudo stays password-free for the tools" grep -qx "omarchy ALL=(ALL:ALL) NOPASSWD: ALL" /mnt/t/etc/sudoers.d/90-ilinux-installed
check "the session unit only applies desktop defaults" bash -c '! grep -q session-setup /mnt/t/etc/systemd/system/ilinux-session.service'
check "the installer is not copied" test ! -e /mnt/t/usr/local/bin/ilinux-ssd-install -a ! -e /mnt/t/usr/local/lib/ilinux/ssd
check "the speakers stay locked in the copy" masked_copy /mnt/t
check "the SSD driver is allowed" bash -c '! grep -q nvme_apple /mnt/t/etc/modprobe.d/ilinux-j716c.conf'
check "macOS partitions hidden from the desktop" test -s /mnt/t/etc/udev/rules.d/90-ilinux-macos-partitions.rules
check "the pacman keyring is left to the installed system" test -z "$(ls -A /mnt/t/etc/pacman.d/gnupg 2>/dev/null)"
check "the install is recorded" grep -q '"kit": "v9"' /mnt/t/etc/ilinux/installed.json
check "EFI files" test -s /mnt/e/aurora/stage2.bin -a -s /mnt/e/aurora/v9/Image.gz -a -s /mnt/e/aurora/v9/t6050-j716c.dtb -a -s /mnt/e/aurora/v9/initramfs.cpio.gz
# Stage 2's binary ends without a newline, so boot= does not start a line for grep.
check "boot= names the EFI partition" grep -aq "boot=$esp_id;aurora/v9/Image.gz;aurora/v9/t6050-j716c.dtb;aurora/v9/initramfs.cpio.gz\$" /mnt/e/aurora/stage2.bin
check "the boot copy is the EFI partition's Stage 2" cmp -s "$boot_copy" /mnt/e/aurora/stage2.bin
check "root= names the Linux partition" grep -aq "^chosen.bootargs=.* root=PARTUUID=$root_id rootflags=subvol=@,noatime,compress=zstd\$" /mnt/e/aurora/stage2.bin
umount /mnt/e /mnt/t

# Phase 2's probe goes into the installed system (this test image only), with the units the
# install left enabled, so phase 2 can show that its first boot changed none (no presets ran).
mount -o subvol=@ "$root" /mnt/t
mkdir -p /mnt/t/usr/local/lib/ilinux-ssd-smoke
systemctl --root=/mnt/t list-unit-files --state=enabled --no-legend --no-pager | awk '{print $1}' | sort \
    > /mnt/t/usr/local/lib/ilinux-ssd-smoke/enabled-at-install.txt
log "units enabled at install: $(wc -l < /mnt/t/usr/local/lib/ilinux-ssd-smoke/enabled-at-install.txt)"
install -Dm755 "$here/vm-boot-smoke.sh" /mnt/t/usr/local/lib/ilinux-ssd-smoke/vm-boot-smoke.sh
install -Dm644 "$here/ilinux-ssd-boot-smoke.service" /mnt/t/etc/systemd/system/ilinux-ssd-boot-smoke.service
ln -sf /etc/systemd/system/ilinux-ssd-boot-smoke.service /mnt/t/etc/systemd/system/multi-user.target.wants/
umount /mnt/t
finish
