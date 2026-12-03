#!/bin/bash
# SPDX-License-Identifier: MIT
# Assemble and check the v8 RAM root in the existing offline build VM: job 098's recipe with
# the Aurora testing-20261202.3 kernel modules and graphics, plus Omarchy's Bluetooth tool.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
G=/mnt/gfx
V=/mnt/v8
BASE=/mnt/old-root/ramroot.cpio.zst
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
for share in gfx v8 old-root; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
    findmnt -n -o OPTIONS -M "/mnt/$share" | grep -Eq '(^|,)ro(,|$)'
done

W=$(mktemp -d /run/j716c-v8-root.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R" "$W/kernel" "$W/cache" "$W/keys" "$W/hooks"
chmod 700 "$W/keys"
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"
release=7.3.0-1-51-ARCH
kernel_pkg=$V/alarm-aurora/linux-aurora-7.3.0.aurora1-51-aarch64.pkg.tar.xz

# Verify with a dedicated guest keyring. Trust anchors are pinned full public
# fingerprints, and the running guest's package keyring is left alone.
pacman-key --gpgdir "$W/keys" --init
pacman-key --gpgdir "$W/keys" --populate archlinuxarm
pacman-key --gpgdir "$W/keys" --add "$G/aurora-alarm.asc"
aurora_signer=A33623FB30665BEFAA0FFB6DE35EC749219B20F7
arch_signer=68B3537F39A313B3E574D06777193F152BDBE6A6
pacman-key --gpgdir "$W/keys" --lsign-key "$aurora_signer"
cat > "$W/pacman.conf" <<EOF
[options]
Architecture = aarch64
SigLevel = Required
LocalFileSigLevel = Required
EOF
verify_signature() {
    local pkg=$1 signer=$2
    gpg --homedir "$W/keys" --batch --no-auto-key-retrieve --status-fd 1 \
        --verify "$pkg.sig" "$pkg" > "$W/signature-status" 2>/dev/null
    grep "^\[GNUPG:\] VALIDSIG " "$W/signature-status" >> "$O/signatures.txt"
    grep -q "^\[GNUPG:\] VALIDSIG $signer " "$W/signature-status"
}

# The packages this root installs: Aurora's graphics, the loader and layers job 098 used, and
# Omarchy's Bluetooth tool. The kernel package is only unpacked (its modules), never installed.
packages=("$V"/alarm-aurora/mesa-aurora-*.pkg.tar.xz "$V"/alarm-aurora/vulkan-aurora-*.pkg.tar.xz
          "$G"/vulkan-icd-loader-1.4.363.0-1-aarch64.pkg.tar.xz
          "$G"/vulkan-mesa-implicit-layers-1:26.3.1-3-aarch64.pkg.tar.xz
          "$V"/alarm/bluetui-0.8.3-1-aarch64.pkg.tar.xz)
test "${#packages[@]}" = 5
for pkg in "${packages[@]}" "$kernel_pkg"; do
    case "${pkg##*/}" in
        mesa-aurora-*|vulkan-aurora-*|linux-aurora-*) verify_signature "$pkg" "$aurora_signer" ;;
        *) verify_signature "$pkg" "$arch_signer" ;;
    esac
done

printf '%s\n' EXTRACT_KNOWN_OMARCHY_ROOT
bsdtar -xf "$BASE" -C "$R" --no-xattrs --exclude='dev/*' \
    --exclude='etc/ssh/authorized_keys.d/*' --exclude='etc/ssh/ssh_host_*' \
    --exclude='etc/pacman.d/gnupg' --exclude='etc/pacman.d/gnupg/*' \
    --exclude='home/omarchy/.ssh/*' --exclude='root/.ssh/*'
test -d "$R/usr/lib" && test ! -L "$R/usr/lib"
test -d "$R/var/lib/pacman/local" && test ! -L "$R/var/lib/pacman/local"
P=(pacman --root "$R" --dbpath "$R/var/lib/pacman" --gpgdir "$W/keys"
   --config "$W/pacman.conf" --cachedir "$W/cache" --hookdir "$W/hooks" --logfile "$W/pacman.log")

# A real signed transaction, so ALPM checks file ownership, conflicts and dependencies. The root
# deliberately replaces stock Mesa; that must be the only package removed.
"${P[@]}" -Qq | sort > "$W/before-packages"
printf 'y\ny\n' | "${P[@]}" -U --noscriptlet "${packages[@]}" > "$O/package-transaction.log" 2>&1
"${P[@]}" -Qq | sort > "$W/after-packages"
test "$(comm -23 "$W/before-packages" "$W/after-packages")" = mesa
comm -13 "$W/before-packages" "$W/after-packages" > "$O/added-packages.txt"

# This image keeps the existing desktop ABI.
test "$("${P[@]}" -Q hyprland)" = 'hyprland 0.56.2-7'
printf '%s\n' RETAINED_OMARCHY_HYPRLAND_0_56_2 > "$O/compositor-status.txt"

# Kernel modules from the signed package. The kernel image and device trees travel in the boot
# kit instead, so they are left out of the root.
bsdtar -xf "$kernel_pkg" -C "$W/kernel" "usr/lib/modules/$release"
test -d "$W/kernel/usr/lib/modules/$release/kernel"
rm -rf "$W/kernel/usr/lib/modules/$release/vmlinuz" "$W/kernel/usr/lib/modules/$release/dtbs"
test ! -L "$R/usr/lib/modules"
rm -rf "$R/usr/lib/modules"
mkdir -p "$R/usr/lib/modules"
cp -a "$W/kernel/usr/lib/modules/$release" "$R/usr/lib/modules/"
depmod -b "$R" "$release"
for module in aurora appledrm apple_centauri_t6050 btcentauri_t6050 apple-soc-cpufreq spi-hid-apple-of \
        apple-pmp snd-soc-macaudio apple_dwi_bl; do
    modinfo -b "$R" -k "$release" -F vermagic "$module" | grep -q "^$release "
    modprobe -d "$R" -S "$release" --show-depends "$module" >/dev/null
done
find "$R/usr/lib/modules/$release" -name '*.ko*' | wc -l > "$O/module-count.txt"
du -sm "$R/usr/lib/modules/$release" | cut -f1 > "$O/module-megabytes.txt"

# Drop entry points from the older boot042 campaign and clear machine identity in the RAM
# derivative, as job 098 does. Input keys were excluded before extraction.
rm -f "$R/etc/modprobe.d/ilinux-boot042.conf" \
    "$R/etc/systemd/system/multi-user.target.wants/ilinux-keyboard.service" \
    "$R/etc/systemd/system/multi-user.target.wants/ilinux-ssh-hostkey.service" \
    "$R/home/omarchy/.local/state/omarchy/toggles/hypr/ilinux-frame-callbacks.lua"
for name in ilinux-keyboard.service ilinux-sshd-tty@.service ilinux-usb-gadget@.service sshd.service; do
    ln -sfn /dev/null "$R/etc/systemd/system/$name"
done
test ! -L "$R/etc/machine-id"
: > "$R/etc/machine-id"
rm -f "$R/etc/sudoers.d/99-omarchy-permanent-nopasswd-1000"
test ! -d "$R/etc/pacman.d/gnupg"
test -z "$(find "$R/etc/ssh" -type f \( -name 'ssh_host_*' -o -name 'authorized_keys' \) -print -quit)"

chroot "$R" /sbin/ldconfig
"${P[@]}" -Q hyprland mesa-aurora vulkan-aurora vulkan-icd-loader vulkan-mesa-implicit-layers bluetui \
    > "$O/installed-packages.txt"
cat > "$W/expected-packages" <<'EOF'
hyprland 0.56.2-7
mesa-aurora 1:26.3.0_devel.202612020256.d1c183b2c39-1
vulkan-aurora 1:26.3.0_devel.202612020256.d1c183b2c39-1
vulkan-icd-loader 1.4.363.0-1
vulkan-mesa-implicit-layers 1:26.3.1-3
bluetui 0.8.3-1
EOF
cmp "$W/expected-packages" "$O/installed-packages.txt"
for path in /usr/bin/Hyprland /usr/lib/libEGL_mesa.so.0 /usr/lib/libgbm.so.1 \
    /usr/lib/libvulkan_asahi.so /usr/lib/libvulkan.so.1 /usr/bin/bluetui; do
    chroot "$R" /usr/bin/ldd -r "$path" >> "$O/elf-resolution.log"
done
if grep -E 'not found|undefined symbol' "$O/elf-resolution.log"; then exit 1; fi
find "$R/usr/share/vulkan/icd.d" -maxdepth 1 -iname '*asahi*' | grep -q .

install -Dm755 "$J/package_guard.py" "$R/usr/local/lib/ilinux-j716c/package_guard.py"
install -Dm644 "$J/00-ilinux-j716c-packages.hook" "$R/etc/pacman.d/hooks/00-ilinux-j716c-packages.hook"
install -Dm644 "$J/01-ilinux-j716c-paths.hook" "$R/etc/pacman.d/hooks/01-ilinux-j716c-paths.hook"
before=$(sha256sum "$R/usr/lib/libvulkan.so.1")
if "${P[@]}" --hookdir "$R/etc/pacman.d/hooks" -U --noconfirm --noscriptlet \
        "$G"/vulkan-icd-loader-1.4.363.0-1-aarch64.pkg.tar.xz > "$O/alpm-refusal.log" 2>&1; then
    echo 'Protected package unexpectedly accepted'
    exit 1
fi
grep -q 'EXACT_J716C_BOARD_NOT_QUALIFIED' "$O/alpm-refusal.log"
test "$before" = "$(sha256sum "$R/usr/lib/libvulkan.so.1")"

printf '%s\n' PACK_PRIVATE_RAM_ROOT
(cd "$R" && find . -mindepth 1 -print0 | sort -z | cpio --quiet --null -o -H newc --reproducible) |
    zstd -q -T6 -9 --long=27 > "$O/omarchy-v8.cpio.zst.partial"
zstd -qt "$O/omarchy-v8.cpio.zst.partial"
mv "$O/omarchy-v8.cpio.zst.partial" "$O/omarchy-v8.cpio.zst"
(cd "$O" && sha256sum omarchy-v8.cpio.zst > ram-root.sha256)
(cd "$R" && find . -mindepth 1 | sort) > "$O/root-listing.txt"
printf '%s\n' ROOT_ASSEMBLY_PASS
