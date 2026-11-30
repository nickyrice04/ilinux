#!/bin/bash
# SPDX-License-Identifier: MIT
# Assemble and check the private derivative in the existing offline build VM.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
I=/mnt/gfx
K=/mnt/matched-kernel
BASE=/mnt/old-root/ramroot.cpio.zst
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
for share in gfx matched-kernel old-root; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
    findmnt -n -o OPTIONS -M "/mnt/$share" | grep -Eq '(^|,)ro(,|$)'
done

W=$(mktemp -d /run/j716c-root.XXXXXX)
mount -t tmpfs -o size=28G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R" "$W/modules" "$W/cache" "$W/keys" "$W/hooks"
chmod 700 "$W/keys"
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"
release=7.3.0-j716c-bringup-unified

# Verify with a dedicated guest keyring. Trust anchors are pinned full public
# fingerprints, and the running guest's package keyring is left alone.
pacman-key --gpgdir "$W/keys" --init
pacman-key --gpgdir "$W/keys" --populate archlinuxarm
pacman-key --gpgdir "$W/keys" --add "$I/aurora-alarm.asc"
aurora_signer=A33623FB30665BEFAA0FFB6DE35EC749219B20F7
pacman-key --gpgdir "$W/keys" --lsign-key "$aurora_signer"
cat > "$W/pacman.conf" <<EOF
[options]
Architecture = aarch64
SigLevel = Required
LocalFileSigLevel = Required
EOF

printf '%s\n' EXTRACT_KNOWN_OMARCHY_ROOT
bsdtar -xf "$BASE" -C "$R" --no-xattrs --exclude='dev/*' \
    --exclude='etc/ssh/authorized_keys.d/*' --exclude='etc/ssh/ssh_host_*' \
    --exclude='etc/pacman.d/gnupg' --exclude='etc/pacman.d/gnupg/*' \
    --exclude='home/omarchy/.ssh/*' --exclude='root/.ssh/*'
test -d "$R/usr/lib" && test ! -L "$R/usr/lib"
test -d "$R/var/lib/pacman/local" && test ! -L "$R/var/lib/pacman/local"
P=(pacman --root "$R" --dbpath "$R/var/lib/pacman" --gpgdir "$W/keys"
   --config "$W/pacman.conf" --cachedir "$W/cache" --hookdir "$W/hooks" --logfile "$W/pacman.log")

# Perform a real signed package transaction so file ownership and package
# conflicts are checked by ALPM. All files are in the disposable VM root.
mapfile -t graphics < <(find "$I" -maxdepth 1 -type f \( \
    -name 'mesa-aurora-*.pkg.tar.xz' -o -name 'vulkan-aurora-*.pkg.tar.xz' -o \
    -name 'vulkan-icd-loader-*.pkg.tar.xz' -o -name 'vulkan-mesa-implicit-layers-*.pkg.tar.xz' \) | sort)
test "${#graphics[@]}" = 4
verify_signature() {
    local pkg=$1 signer=$2
    gpg --homedir "$W/keys" --batch --no-auto-key-retrieve --status-fd 1 \
        --verify "$pkg.sig" "$pkg" > "$W/signature-status" 2>/dev/null
    grep -q "^\[GNUPG:\] VALIDSIG $signer " "$W/signature-status"
}
arch_signer=68B3537F39A313B3E574D06777193F152BDBE6A6
for pkg in "${graphics[@]}"; do
    case "${pkg##*/}" in
        mesa-aurora-*|vulkan-aurora-*) verify_signature "$pkg" "$aurora_signer" ;;
        *) verify_signature "$pkg" "$arch_signer" ;;
    esac
done
# The root deliberately replaces stock Mesa. ALPM keeps dependency checks on.
"${P[@]}" -Qq | sort > "$W/before-packages"
printf 'y\ny\n' | "${P[@]}" -U --noscriptlet "${graphics[@]}" > "$O/graphics-transaction.log" 2>&1
"${P[@]}" -Qq | sort > "$W/after-packages"
test "$(comm -23 "$W/before-packages" "$W/after-packages")" = mesa

# This image uses the existing desktop ABI. Never try to update it and then
# continue assembly after an unsuccessful package transaction.
test "$("${P[@]}" -Q hyprland)" = 'hyprland 0.56.2-7'
printf '%s\n' RETAINED_OMARCHY_HYPRLAND_0_56_2 > "$O/compositor-status.txt"

tar -xzf "$K/modules.PRIVATE.tar.gz" -C "$W/modules"
test -d "$W/modules/lib/modules/$release"
test ! -L "$R/usr/lib/modules"
rm -rf "$R/usr/lib/modules"
mkdir -p "$R/usr/lib/modules"
cp -a "$W/modules/lib/modules/$release" "$R/usr/lib/modules/"
depmod -b "$R" "$release"
for module in aurora appledrm apple_centauri_t6050 apple-soc-cpufreq spi-hid-apple-of; do
    modinfo -b "$R" -k "$release" -F vermagic "$module" | grep -q "^$release "
    modprobe -d "$R" -S "$release" --show-depends "$module" >/dev/null
done
find "$R/usr/lib/modules/$release" -name '*.ko' | wc -l > "$O/module-count.txt"

# Drop entry points from the older boot042 campaign and clear machine identity
# in the RAM derivative. Input keys were excluded before extraction.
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

# The boot probe uses the target root's dynamic loader and libraries.
chroot "$R" /sbin/ldconfig
"${P[@]}" -Q hyprland mesa-aurora vulkan-aurora vulkan-icd-loader vulkan-mesa-implicit-layers > "$O/installed-packages.txt"
cat > "$W/expected-packages" <<'EOF'
hyprland 0.56.2-7
mesa-aurora 1:26.3.0_devel.202611101320.10161a78e60-1
vulkan-aurora 1:26.3.0_devel.202611101320.10161a78e60-1
vulkan-icd-loader 1.4.363.0-1
vulkan-mesa-implicit-layers 1:26.3.1-3
EOF
cmp "$W/expected-packages" "$O/installed-packages.txt"
for path in /usr/bin/Hyprland /usr/lib/libEGL_mesa.so.0 /usr/lib/libgbm.so.1 \
    /usr/lib/libvulkan_asahi.so /usr/lib/libvulkan.so.1; do
    chroot "$R" /usr/bin/ldd -r "$path" >> "$O/elf-resolution.log"
done
if grep -E 'not found|undefined symbol' "$O/elf-resolution.log"; then exit 1; fi
find "$R/usr/share/vulkan/icd.d" -maxdepth 1 -iname '*asahi*' | grep -q .

install -Dm755 "$J/package_guard.py" "$R/usr/local/lib/ilinux-j716c/package_guard.py"
install -Dm644 "$J/00-ilinux-j716c-packages.hook" "$R/etc/pacman.d/hooks/00-ilinux-j716c-packages.hook"
install -Dm644 "$J/01-ilinux-j716c-paths.hook" "$R/etc/pacman.d/hooks/01-ilinux-j716c-paths.hook"
before=$(sha256sum "$R/usr/lib/libvulkan.so.1")
if "${P[@]}" --hookdir "$R/etc/pacman.d/hooks" -U --noconfirm --noscriptlet \
        "$I"/vulkan-icd-loader-*.pkg.tar.xz > "$O/alpm-refusal.log" 2>&1; then
    echo 'Protected package unexpectedly accepted'
    exit 1
fi
grep -q 'EXACT_J716C_BOARD_NOT_QUALIFIED' "$O/alpm-refusal.log"
test "$before" = "$(sha256sum "$R/usr/lib/libvulkan.so.1")"

printf '%s\n' PACK_PRIVATE_RAM_ROOT
(cd "$R" && find . -mindepth 1 -print0 | sort -z | cpio --quiet --null -o -H newc --reproducible) |
    zstd -q -T6 -9 --long=27 > "$O/omarchy-31az.cpio.zst.partial"
zstd -qt "$O/omarchy-31az.cpio.zst.partial"
mv "$O/omarchy-31az.cpio.zst.partial" "$O/omarchy-31az.cpio.zst"
(cd "$O" && sha256sum omarchy-31az.cpio.zst > ram-root.sha256)
printf '%s\n' ROOT_ASSEMBLY_PASS
