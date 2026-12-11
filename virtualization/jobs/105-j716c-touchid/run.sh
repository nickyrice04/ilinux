#!/bin/bash
# SPDX-License-Identifier: MIT
# Install the Touch ID kit (v10: kernel 7.3.0-1-58-ARCH) into a copy of the kit v9 root with v10's
# kernel modules beside v9's, as the Mac has them, in the network-isolated ARM64 build VM, and check
# everything a VM can check: the packages' signatures, one real pacman transaction with its install
# scripts, every new program and module resolving against this root, the kit's files at their
# places, the units, the udev rule, modprobe's answer while Touch ID is off and once on, the PAM
# module, the host-state repair on synthetic stores, and the evidence tool. The Secure Enclave and
# the sensor exist only on the Mac, so no driver is loaded and nothing is enrolled here.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
G=/mnt/gfx
B=/mnt/v9root
T=/mnt/touchid
N=/mnt/kernel58
RELEASE=7.3.0-1-58-ARCH
K=$J/kit
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
for share in gfx v9root touchid kernel58; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
    findmnt -n -o OPTIONS -M "/mnt/$share" | grep -Eq '(^|,)ro(,|$)'
done

W=$(mktemp -d /run/j716c-touchid.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R" "$W/cache" "$W/keys" "$W/hooks"
chmod 700 "$W/keys"
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"

# A dedicated keyring with pinned signers, as jobs 103 and 104 do.
pacman-key --gpgdir "$W/keys" --init
pacman-key --gpgdir "$W/keys" --populate archlinuxarm
pacman-key --gpgdir "$W/keys" --add "$G/aurora-alarm.asc"
aurora_signer=A33623FB30665BEFAA0FFB6DE35EC749219B20F7
arch_signer=68B3537F39A313B3E574D06777193F152BDBE6A6
pacman-key --gpgdir "$W/keys" --lsign-key "$aurora_signer"
cat > "$W/pacman.conf" <<CONF
[options]
Architecture = aarch64
SigLevel = Required
LocalFileSigLevel = Required
CONF
verify_signature() {
    local pkg=$1 signer=$2
    gpg --homedir "$W/keys" --batch --no-auto-key-retrieve --status-fd 1 \
        --verify "$pkg.sig" "$pkg" > "$W/signature-status" 2>/dev/null
    grep "^\[GNUPG:\] VALIDSIG " "$W/signature-status" | sed "s#^#${pkg##*/}: #" >> "$O/signatures.txt"
    grep -q "^\[GNUPG:\] VALIDSIG $signer " "$W/signature-status"
}
A=$T/alarm-aurora-20261202.3
install_packages=("$T/alarm-extra/libgusb-0.4.9-2-aarch64.pkg.tar.xz"
                  "$A/libfprint-aurora-1.94.100-11-aarch64.pkg.tar.xz"
                  "$A/fprintd-aurora-1.94.5-6-aarch64.pkg.tar.xz"
                  "$A/aurora-touchid-rearm-1-8-aarch64.pkg.tar.xz"
                  "$T/alarm-aurora-20261210.1/aurora-sep-host-state-1-2-any.pkg.tar.xz")
openssl_package=$T/alarm-core/openssl-4.1.1-1-aarch64.pkg.tar.xz
for pkg in "${install_packages[@]}" "$openssl_package"; do
    case "${pkg##*/}" in
        libgusb-*|openssl-*) verify_signature "$pkg" "$arch_signer" ;;
        *) verify_signature "$pkg" "$aurora_signer" ;;
    esac
done
test "$(wc -l < "$O/signatures.txt")" = 6

# The kit's files, each against its pin in apply-touchid, as apply-touchid's install checks them.
grep -E '^    "/[^"|]+\|[0-7]{4}\|[^"|]+\|([0-9a-f]{64}|SELF)"$' "$K/tools/usb1-omarchy/ssd/touchid/apply-touchid" |
    tr -d '"' | sed 's/^ *//' > "$W/files"
test "$(wc -l < "$W/files")" = 10
while IFS='|' read -r target mode path sum; do
    [ "$sum" = SELF ] && continue
    test "$(sha256sum "$K/$path" | cut -d' ' -f1)" = "$sum"
done < "$W/files"
grep -q '^RELEASE=7.3.0-1-58-ARCH$' "$K/tools/usb1-omarchy/ssd/touchid/apply-touchid"
! grep -q 'aurora-touchid-setup\|SETUP_SHA256' "$K/tools/usb1-omarchy/ssd/touchid/apply-touchid"
module_pin=$(sed -n 's/^MODULE_SHA256=\([0-9a-f]\{64\}\).*/\1/p' "$K/tools/usb1-omarchy/ssd/touchid/apply-touchid")
openssl_pin=$(sed -n 's/^OPENSSL4_SHA256=\([0-9a-f]\{64\}\).*/\1/p' "$K/tools/usb1-omarchy/ssd/touchid/apply-touchid")
bsdtar -xOf "$openssl_package" usr/lib/libcrypto.so.4 > "$W/libcrypto.so.4"
test "$(sha256sum "$W/libcrypto.so.4" | cut -d' ' -f1)" = "$openssl_pin"

printf '%s\n' EXTRACT_V9_ROOT
bsdtar -xf "$B/omarchy-v9.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
test -d "$R/usr/lib" && test ! -L "$R/usr/lib"
# v10's kernel modules beside v9's, unpacked from the package as v10's prepare step unpacks them.
bsdtar -xf "$N/linux-aurora-7.3.0.aurora1-58-aarch64.pkg.tar.xz" -C "$R" --no-xattrs "usr/lib/modules/$RELEASE"
test -d "$R/usr/lib/modules/7.3.0-1-51-ARCH"
test "$(sha256sum "$R/usr/lib/modules/$RELEASE/kernel/drivers/soc/apple/apple-sep.ko" | cut -d' ' -f1)" = "$module_pin"
# This driver reads the sensor's records from the iBoot System Container when no file is packaged.
strings "$R/usr/lib/modules/$RELEASE/kernel/drivers/soc/apple/apple-sep.ko" |
    grep -E "using this Mac's factory (calibration|root key) from its iBoot System Container|apfs-preboot-uuid|aurora-sep-host-state.bin" |
    sort -u > "$O/driver-factory-strings.txt"
test "$(wc -l < "$O/driver-factory-strings.txt")" -ge 4
grep -E '^LocalFileSigLevel' "$R/etc/pacman.conf" > "$O/root-local-file-siglevel.txt"
P=(pacman --root "$R" --dbpath "$R/var/lib/pacman" --gpgdir "$W/keys"
   --config "$W/pacman.conf" --cachedir "$W/cache" --hookdir "$W/hooks" --logfile "$W/pacman.log")

# One signed transaction with its install scripts, as "pacman -U" runs them on the Mac.
"${P[@]}" -Qq | sort > "$W/before-packages"
"${P[@]}" -Dk > "$W/dependency-check-before" 2>&1 || true
"${P[@]}" -U --noconfirm --needed "${install_packages[@]}" > "$O/package-transaction.log" 2>&1
"${P[@]}" -Qq | sort > "$W/after-packages"
test -z "$(comm -23 "$W/before-packages" "$W/after-packages")"  # nothing removed
comm -13 "$W/before-packages" "$W/after-packages" > "$O/added-packages.txt"
printf '%s\n' aurora-sep-host-state aurora-touchid-rearm fprintd-aurora libfprint-aurora libgusb > "$W/expected-added"
cmp "$W/expected-added" "$O/added-packages.txt"
"${P[@]}" -Q libgusb libfprint-aurora fprintd-aurora aurora-touchid-rearm aurora-sep-host-state > "$O/installed-packages.txt"
"${P[@]}" -Qk libgusb libfprint-aurora fprintd-aurora aurora-touchid-rearm aurora-sep-host-state > "$O/package-files-check.txt" 2>&1
"${P[@]}" -Dk > "$O/dependency-check.txt" 2>&1 || true
new_problems=$(comm -13 <(sort "$W/dependency-check-before") <(sort "$O/dependency-check.txt") |
    grep -v -i -E 'no database errors|missing dependenc(y|ies) *$|^[0-9]+ ' || true)
test -z "$new_problems" || { printf '%s\n' "$new_problems"; exit 1; }
# aurora-touchid-rearm's install script enables its socket and boot unit through presets.
find "$R/etc/systemd/system" -lname '*aurora-touchid*' -printf '%P -> %l\n' | sort > "$O/rearm-enabled-units.txt"

# The kit's files at their places, as apply-touchid's install puts them.
while IFS='|' read -r target mode path sum; do
    mkdir -p "$R${target%/*}"
    install -m "$mode" "$K/$path" "$R$target"
done < "$W/files"
mkdir -p "$R/usr/local/lib/ilinux/touchid/openssl4"
install -m 0755 "$W/libcrypto.so.4" "$R/usr/local/lib/ilinux/touchid/openssl4/libcrypto.so.4"
printf '%s\n' "# iLinux: Touch ID is off, so the Secure Enclave driver may not load. 'ilinux-touchid on' replaces this." \
    'install apple_sep /bin/false' > "$R/etc/modprobe.d/ilinux-touchid.conf"
systemctl --root="$R" enable ilinux-touchid-load.service > "$O/enable.log" 2>&1
test -L "$R/etc/systemd/system/multi-user.target.wants/ilinux-touchid-load.service"

# The rest runs inside the root, with the kernel's file systems bound in.
for fs in proc sys dev; do mkdir -p "$R/$fs"; mount --rbind "/$fs" "$R/$fs"; done
cleanup_binds() { for fs in dev sys proc; do umount -R "$R/$fs" 2>/dev/null || true; done; }
trap 'rc=$?; cleanup_binds; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
chroot "$R" /sbin/ldconfig

# Every new program and module resolves against this root: libfprint and fprintd with the private
# OpenSSL 4 library fprintd's drop-in names, everything else as it is.
L=/usr/local/lib/ilinux/touchid/openssl4
: > "$O/elf-resolution.log"
for path in /usr/lib/libgusb.so.2 /usr/bin/gusbcmd /usr/bin/fprintd-enroll /usr/bin/fprintd-verify \
    /usr/bin/fprintd-list /usr/bin/fprintd-delete /usr/lib/security/pam_fprintd.so \
    /usr/lib/security/pam_aurora_touchid.so /usr/libexec/aurora-touchid-rearm; do
    test -e "$R$path"
    printf '== %s\n' "$path" >> "$O/elf-resolution.log"
    chroot "$R" /usr/bin/ldd -r "$path" >> "$O/elf-resolution.log" 2>&1
done
for path in $L/libcrypto.so.4 /usr/lib/libfprint-2.so.2 /usr/lib/fprintd; do
    printf '== %s (LD_LIBRARY_PATH=%s)\n' "$path" "$L" >> "$O/elf-resolution.log"
    chroot "$R" /usr/bin/env LD_LIBRARY_PATH="$L" /usr/bin/ldd -r "$path" >> "$O/elf-resolution.log" 2>&1
done
if grep -E 'not found|undefined symbol' "$O/elf-resolution.log"; then exit 1; fi
grep -A3 "== /usr/lib/fprintd (LD" "$O/elf-resolution.log" > /dev/null
grep -q "libcrypto.so.4 => $L/libcrypto.so.4" "$O/elf-resolution.log"
# Without that path fprintd cannot start, which is why the drop-in sets it.
chroot "$R" /usr/bin/ldd /usr/lib/fprintd 2>&1 | grep -q 'libcrypto.so.4 => not found'
# The system's own OpenSSL is unchanged.
"${P[@]}" -Q openssl > "$O/system-openssl.txt"
grep -qx 'openssl 3.6.5-1' "$O/system-openssl.txt"
# libfprint starts under that library and lists its readers: none in a VM.
timeout 120 chroot "$R" /usr/bin/env LD_LIBRARY_PATH="$L" python3 -I - > "$O/libfprint-smoke.txt" 2>&1 <<'PY'
import ctypes
fp = ctypes.CDLL("libfprint-2.so.2")
fp.fp_context_new.restype = ctypes.c_void_p
fp.fp_context_get_devices.restype = ctypes.c_void_p
fp.fp_context_get_devices.argtypes = [ctypes.c_void_p]
class GPtrArray(ctypes.Structure):
    _fields_ = [("pdata", ctypes.c_void_p), ("len", ctypes.c_uint)]
context = fp.fp_context_new()
assert context
devices = fp.fp_context_get_devices(context)
assert devices
print("libfprint readers:", ctypes.cast(devices, ctypes.POINTER(GPtrArray)).contents.len)
PY
grep -qx 'libfprint readers: 0' "$O/libfprint-smoke.txt"

# libfprint-aurora carries the SEP reader's driver and lets fprintd open /dev/sep-bio.
strings "$R/usr/lib/libfprint-2.so.2" | grep -E 'sep-bio|SEP_BIO|aurora' | sort -u | head -20 > "$O/libfprint-sep-strings.txt"
grep -q 'sep-bio' "$O/libfprint-sep-strings.txt"
grep -qx 'DeviceAllow=/dev/sep-bio rw' "$R/usr/lib/systemd/system/fprintd.service.d/50-libfprint-lid-switch.conf"

# Units and drop-ins, as systemd reads them.
chroot "$R" systemd-analyze verify --man=no /etc/systemd/system/ilinux-touchid-load.service \
    /etc/systemd/system/ilinux-touchid-activate.service > "$O/units-verify.txt" 2>&1 || {
    cat "$O/units-verify.txt"; exit 1; }
# The host-state repair runs before iLinux's loader, only while Touch ID is on.
chroot "$R" systemd-analyze verify --man=no aurora-sep-host-state-repair.service > "$O/repair-verify.txt" 2>&1 || {
    cat "$O/repair-verify.txt"; exit 1; }
grep -qx 'Before=ilinux-touchid-load.service' \
    "$R/etc/systemd/system/aurora-sep-host-state-repair.service.d/50-ilinux-touchid.conf"
grep -qx 'ExecStart=/usr/libexec/aurora-sep-host-state-repair' "$R/usr/lib/systemd/system/aurora-sep-host-state-repair.service"
chroot "$R" systemd-delta --type=extended > "$O/systemd-delta.txt" 2>&1 || true
grep -E 'fprintd.service|aurora-touchid-boot.service|aurora-sep-host-state-repair.service' "$O/systemd-delta.txt" > "$O/dropins.txt"
test "$(grep -c '50-ilinux-touchid.conf' "$O/dropins.txt")" = 3
# systemd-delta shows both drop-ins attached; their text, and fprintd parsed with them:
cat "$R/etc/systemd/system/fprintd.service.d/50-ilinux-touchid.conf" \
    "$R/etc/systemd/system/aurora-touchid-boot.service.d/50-ilinux-touchid.conf" > "$O/units-with-dropins.txt"
chroot "$R" systemd-analyze verify --man=no fprintd.service > "$O/fprintd-verify.txt" 2>&1 || {
    cat "$O/fprintd-verify.txt"; exit 1; }
chroot "$R" systemd-analyze verify --man=no aurora-touchid-boot.service > "$O/rearm-boot-verify.txt" 2>&1 || true
grep -q 'Wants=ilinux-touchid-activate.service' "$O/units-with-dropins.txt"
grep -q 'ConditionPathExists=/etc/ilinux/touchid-on' "$O/units-with-dropins.txt"
grep -qx 'Environment=LD_LIBRARY_PATH=/usr/local/lib/ilinux/touchid/openssl4' "$O/units-with-dropins.txt"
chroot "$R" udevadm verify /etc/udev/rules.d/94-ilinux-touchid.rules > "$O/udev-verify.txt" 2>&1 || {
    cat "$O/udev-verify.txt"; exit 1; }

# modprobe refuses the driver while Touch ID is off, and loads it with the guard once on.
chroot "$R" depmod "$RELEASE"
chroot "$R" modprobe -n -v -S "$RELEASE" apple_sep > "$O/modprobe-off.txt" 2>&1 || true
grep -Eqx 'install /bin/false *' "$O/modprobe-off.txt"
cp "$R/etc/modprobe.d/ilinux-touchid.conf" "$W/off.conf"
printf '%s\n' '# iLinux: the owner turned Touch ID on.' 'options apple_sep xart_guard=1 xarm_trace=1' > "$R/etc/modprobe.d/ilinux-touchid.conf"
chroot "$R" modprobe -n -v -S "$RELEASE" apple_sep > "$O/modprobe-on.txt" 2>&1
grep -Eq '^insmod (/usr)?/lib/modules/7\.3\.0-1-58-ARCH/kernel/drivers/soc/apple/apple-sep\.ko +xart_guard=1 xarm_trace=1 *$' "$O/modprobe-on.txt"
cp "$W/off.conf" "$R/etc/modprobe.d/ilinux-touchid.conf"
chroot "$R" modinfo -k "$RELEASE" -p apple_sep > "$O/apple-sep-parameters.txt"
grep -q '^xart_guard:' "$O/apple-sep-parameters.txt"
grep -q '^xarm_trace:' "$O/apple-sep-parameters.txt"
# Nothing else in this root loads the driver.
grep -rIl -E 'modprobe[^#]*apple[-_]sep|apple[-_]sep\.service' "$R/etc" "$R/usr/lib/systemd" "$R/usr/lib/udev" \
    "$R/usr/lib/modprobe.d" 2>/dev/null | sed "s#^$R##" | sort > "$O/driver-loaders.txt" || true
test "$(cat "$O/driver-loaders.txt")" = /etc/systemd/system/ilinux-touchid-load.service

# The re-arm module and the stack apply-touchid edits.
test -f "$R/usr/lib/pam.d/aurora-touchid-rearm"
cp "$R/etc/pam.d/login" "$O/pam-login-before.txt"
grep -Ex 'auth +include +system-local-login' "$R/etc/pam.d/login"
test "$(grep -E '^[[:space:]]*-?auth[[:space:]]' "$R/etc/pam.d/login" | tail -1 | tr -s ' ')" = 'auth include system-local-login'
# The host-state repair under this root's Python, on synthetic stores: a whole store is left
# untouched, an empty one is left to the driver, and a short one without a valid superblock is
# copied aside and removed, so the driver starts a fresh store.
mkdir -p "$R/tmp/host-state"
repair() {  # repair FILE: run the repair on FILE, quarantine beside it
    chroot "$R" /usr/bin/env AURORA_SEP_HOST_STATE="/tmp/host-state/$1" AURORA_SEP_QUARANTINE=/tmp/host-state/quarantine \
        /usr/libexec/aurora-sep-host-state-repair >> "$O/host-state-repair.txt" 2>&1
}
head -c 2359296 /dev/zero > "$R/tmp/host-state/whole.bin"
whole_sum=$(sha256sum "$R/tmp/host-state/whole.bin" | cut -d' ' -f1)
repair whole.bin
test "$(sha256sum "$R/tmp/host-state/whole.bin" | cut -d' ' -f1)" = "$whole_sum"
: > "$R/tmp/host-state/empty.bin"
repair empty.bin
test -e "$R/tmp/host-state/empty.bin"
printf 'not a store' > "$R/tmp/host-state/short.bin"
repair short.bin || true
test ! -e "$R/tmp/host-state/short.bin"
test "$(find "$R/tmp/host-state/quarantine" -type f | wc -l)" = 1
rm -rf "$R/tmp/host-state"
chroot "$R" /bin/bash -n /usr/local/bin/ilinux-touchid
chroot "$R" /bin/bash -n /usr/local/lib/ilinux/touchid-activate
# The evidence tool under this root's Python, on a fake container and kernel log: two
# checkpoints, the second after a change inside the gigalocker, must both pass.
mkdir -p "$R/tmp/evidence-check"
head -c 1048576 /dev/zero > "$R/tmp/evidence-check/isc.img"
: > "$R/tmp/evidence-check/klog"
E=(/usr/bin/env ILINUX_TOUCHID_ISC=/tmp/evidence-check/isc.img ILINUX_TOUCHID_DRIVER=/tmp/evidence-check/drivers
   ILINUX_TOUCHID_STATE=/tmp/evidence-check/state ILINUX_TOUCHID_VARLIB=/tmp/evidence-check
   ILINUX_TOUCHID_EFI_LOGS=/tmp/evidence-check/efi ILINUX_TOUCHID_KLOG_FILE=/tmp/evidence-check/klog
   ILINUX_TOUCHID_BOOT_ID=vm python3 -I -B /usr/local/lib/ilinux/touchid-evidence)
chroot "$R" "${E[@]}" vm-before > "$O/evidence-check.txt" 2>&1
printf '%s\n' 'x: xART: APFS-resolved .gl extent (base 0x8000); 170 slots, 12 live records, max revision 7, 0 malformed' \
    'x: xarm: op 0x01 request_len 900 reply_status 0x00 reply_len 0' \
    "x: sensor: apple/mesacal-j716c.bin is not packaged; using this Mac's factory calibration from its iBoot System Container, rebuilt with its seal and trust bundle" \
    >> "$R/tmp/evidence-check/klog"
mkdir -p "$R/tmp/evidence-check/drivers/x.sep/diag"
for kv in xart_guard=1 touchid=ready restore=empty matching=unverified xart_guard_refusals=0 xarm_failures=0; do
    printf '%s\n' "${kv#*=}" > "$R/tmp/evidence-check/drivers/x.sep/diag/${kv%%=*}"
done
printf X | dd of="$R/tmp/evidence-check/isc.img" bs=1 seek=40000 conv=notrunc 2> /dev/null
chroot "$R" "${E[@]}" vm-after >> "$O/evidence-check.txt" 2>&1
grep -q "checkpoint 002 'vm-after' at .*: PASS" "$O/evidence-check.txt"
grep -q "shared root writes 1" "$O/evidence-check.txt"
grep -q "this Mac's factory records used 1 time(s), refused 0" "$O/evidence-check.txt"
rm -rf "$R/tmp/evidence-check"
grep -E '^#?require_password_after_boot' "$R/etc/aurora/touchid.conf" > "$O/rearm-setting.txt" || true
find "$R/etc" \( -name '*.pacnew' -o -name '*.pacsave' \) | sed "s#^$R##" | sort > "$O/pacnew-files.txt"
printf '%s\n' TOUCHID_KIT_CHECKS_PASSED
