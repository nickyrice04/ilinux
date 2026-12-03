#!/bin/bash
# SPDX-License-Identifier: MIT
# Extend the kit v8 RAM root with the speaker protection stack for kit v9, in the existing offline
# build VM: Aurora's PipeWire build, speakerguardd 2, its tuning collector and audio profiles.
# Every unit those packages ship is then masked, so a boot never takes the kernel's speaker
# lease on its own; only the staged speaker test lifts the masks. No tuning is put in the root.
set -euo pipefail
export LC_ALL=C
umask 022
J=/mnt/job
G=/mnt/gfx
B=/mnt/v8root
S=/mnt/spk
A=/mnt/v9/alarm-aurora
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(ls /sys/class/net)" = lo
for share in gfx v8root spk v9; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
    findmnt -n -o OPTIONS -M "/mnt/$share" | grep -Eq '(^|,)ro(,|$)'
done

W=$(mktemp -d /run/j716c-v9-speaker-root.XXXXXX)
mount -t tmpfs -o size=30G,mode=0700 tmpfs "$W"
R=$W/root
mkdir -p "$R" "$W/cache" "$W/keys" "$W/hooks"
chmod 700 "$W/keys"
sha256sum -c "$J/artifacts.sha256" > "$O/verified-inputs.txt"

# Verify with a dedicated guest keyring, as job 103 does: pinned full fingerprints, and the
# running guest's own package keyring is left alone.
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
    grep "^\[GNUPG:\] VALIDSIG " "$W/signature-status" >> "$O/signatures.txt"
    grep -q "^\[GNUPG:\] VALIDSIG $signer " "$W/signature-status"
}

# Aurora ALARM testing-20261202.3 (aurora-audio and the UCM profiles: the same builds as listed
# in testing-20261203.1), and four packages from the Arch Linux ARM extra repository: the
# collector's three Python packages, and the spandsp that Aurora's pipewire-audio is built
# against (libspandsp.so=4-64; the v8 root has 0.0.6, which only the stock pipewire-audio used).
pipewire=(alsa-card-profiles gst-plugin-pipewire libpipewire pipewire pipewire-alsa pipewire-audio
          pipewire-jack pipewire-pulse)
packages=()
for name in "${pipewire[@]}"; do
    packages+=("$S/alarm-aurora-20261202.3-more/$name-1_1.6.11-2.3-aarch64.pkg.tar.xz")
done
packages+=("$S/alarm-aurora-20261202.3-more/lzfse-1.0-1-aarch64.pkg.tar.xz"
           "$S/alarm-aurora-20261202.3/alsa-utils-aurora-1.2.16-1-aarch64.pkg.tar.xz"
           "$S/alarm-aurora-20261202.3/aurora-speaker-upgrade-0.1-0.36-any.pkg.tar.xz"
           "$S/alarm-aurora-20261202.3/bankstown-1.1.0-1-aarch64.pkg.tar.xz"
           "$S/alarm-aurora-20261202.3/lsp-plugins-lv2-1.2.37-1.1-aarch64.pkg.tar.xz"
           "$S/alarm-aurora-20261202.3/speakerguardd-v2-1.0.0alpha.2-20-aarch64.pkg.tar.xz"
           "$S/alarm-aurora-20261202.3/triforce-lv2-0.3.2-1-aarch64.pkg.tar.xz"
           "$A/aurora-audio-4.1.aurora2-24-any.pkg.tar.xz"
           "$A/alsa-ucm-conf-aurora-10.aurora2-10-any.pkg.tar.xz"
           "$S/alarm-extra/python-cryptography-51.0.0-1-aarch64.pkg.tar.xz"
           "$S/alarm-extra/python-cffi-2.1.1-1-aarch64.pkg.tar.xz"
           "$S/alarm-extra/python-pycparser-3.12-1-any.pkg.tar.xz"
           "$S/alarm-extra-spandsp/spandsp-3.1.1-1-aarch64.pkg.tar.xz")
test "${#packages[@]}" = 21
for pkg in "${packages[@]}"; do
    test -f "$pkg"
    case "${pkg##*/}" in
        python-*|spandsp-*) verify_signature "$pkg" "$arch_signer" ;;
        *) verify_signature "$pkg" "$aurora_signer" ;;
    esac
done
test "$(wc -l < "$O/signatures.txt")" = 21

printf '%s\n' EXTRACT_V8_ROOT
bsdtar -xf "$B/omarchy-v8.cpio.zst" -C "$R" --no-xattrs --exclude='dev/*'
test -d "$R/usr/lib" && test ! -L "$R/usr/lib"
test -d "$R/var/lib/pacman/local" && test ! -L "$R/var/lib/pacman/local"
test ! -s "$R/etc/machine-id"
P=(pacman --root "$R" --dbpath "$R/var/lib/pacman" --gpgdir "$W/keys"
   --config "$W/pacman.conf" --cachedir "$W/cache" --hookdir "$W/hooks" --logfile "$W/pacman.log")

# One signed transaction, so ALPM checks ownership, conflicts and dependencies. Install scripts
# stay off (--noscriptlet): they would apply the collector's preset and run aurora-audio's
# migration, both of which enable speaker units. alsa-utils-aurora replaces alsa-utils; that must
# be the only package removed.
"${P[@]}" -Qq | sort > "$W/before-packages"
"${P[@]}" -Dk > "$W/dependency-check-before" 2>&1 || true
"${P[@]}" -Q alsa-card-profiles gst-plugin-pipewire libpipewire pipewire pipewire-alsa pipewire-audio \
    pipewire-jack pipewire-pulse alsa-utils spandsp wireplumber python > "$O/packages-before.txt"
printf 'y\ny\ny\ny\n' | "${P[@]}" -U --noscriptlet "${packages[@]}" > "$O/package-transaction.log" 2>&1
"${P[@]}" -Qq | sort > "$W/after-packages"
test "$(comm -23 "$W/before-packages" "$W/after-packages")" = alsa-utils
comm -13 "$W/before-packages" "$W/after-packages" > "$O/added-packages.txt"
cat > "$W/expected-added" <<'LIST'
alsa-ucm-conf-aurora
alsa-utils-aurora
aurora-audio
aurora-speaker-upgrade
bankstown
lsp-plugins-lv2
lzfse
python-cffi
python-cryptography
python-pycparser
speakerguardd-v2
triforce-lv2
LIST
cmp "$W/expected-added" "$O/added-packages.txt"
"${P[@]}" -Q alsa-card-profiles gst-plugin-pipewire libpipewire pipewire pipewire-alsa pipewire-audio \
    pipewire-jack pipewire-pulse alsa-utils-aurora alsa-ucm-conf-aurora aurora-audio aurora-speaker-upgrade \
    speakerguardd-v2 bankstown triforce-lv2 lsp-plugins-lv2 lzfse python-cryptography python-cffi \
    python-pycparser spandsp wireplumber hyprland > "$O/installed-packages.txt"
cat > "$W/expected-packages" <<'LIST'
alsa-card-profiles 1:1.6.11-2.3
gst-plugin-pipewire 1:1.6.11-2.3
libpipewire 1:1.6.11-2.3
pipewire 1:1.6.11-2.3
pipewire-alsa 1:1.6.11-2.3
pipewire-audio 1:1.6.11-2.3
pipewire-jack 1:1.6.11-2.3
pipewire-pulse 1:1.6.11-2.3
alsa-utils-aurora 1.2.16-1
alsa-ucm-conf-aurora 10.aurora2-10
aurora-audio 4.1.aurora2-24
aurora-speaker-upgrade 0.1-0.36
speakerguardd-v2 1.0.0alpha.2-20
bankstown 1.1.0-1
triforce-lv2 0.3.2-1
lsp-plugins-lv2 1.2.37-1.1
lzfse 1.0-1
python-cryptography 51.0.0-1
python-cffi 2.1.1-1
python-pycparser 3.12-1
spandsp 3.1.1-1
wireplumber 0.5.18-1
hyprland 0.56.2-7
LIST
cmp "$W/expected-packages" "$O/installed-packages.txt"
# The transaction left no dependency unsatisfied that was satisfied before it.
"${P[@]}" -Dk > "$O/dependency-check.txt" 2>&1 || true
new_problems=$(comm -13 <(sort "$W/dependency-check-before") <(sort "$O/dependency-check.txt") |
    grep -v -i -E 'no database errors|missing dependenc(y|ies) *$|^[0-9]+ ' || true)
test -z "$new_problems" || { printf '%s\n' "$new_problems"; exit 1; }
find "$R/etc" \( -name '*.pacnew' -o -name '*.pacsave' \) | sed "s#^$R##" | sort > "$O/pacnew-files.txt"

# The Arch Linux ARM python-cryptography is built against OpenSSL 4 and this root has OpenSSL
# 3.6, which the package does not declare, so it cannot load here. Its files are replaced by the
# same version's official wheel from PyPI, which carries its own OpenSSL. The package stays
# installed, so the collector's dependency on it is met.
wheel=$S/pypi/cryptography-51.0.0-cp311-abi3-manylinux_2_34_aarch64.whl
site=$R/usr/lib/python3.14/site-packages
test -d "$site/cryptography" && test -d "$site/cryptography-51.0.0.dist-info"
rm -rf "$site/cryptography" "$site/cryptography-51.0.0.dist-info"
bsdtar -xf "$wheel" -C "$site" --no-same-owner
test -f "$site/cryptography/hazmat/bindings/_rust.abi3.so"
grep -q '^Version: 51\.0\.0$' "$site/cryptography-51.0.0.dist-info/METADATA"
test "$(find "$site/cryptography" "$site/cryptography-51.0.0.dist-info" ! -user root -print -quit | wc -l)" = 0
find "$site/cryptography" "$site/cryptography-51.0.0.dist-info" -type d -exec chmod 755 {} +
find "$site/cryptography" "$site/cryptography-51.0.0.dist-info" -type f -exec chmod 644 {} +
find "$site/cryptography" -name '*.so' -exec chmod 755 {} +
printf '%s\n' "cryptography 51.0.0 from the PyPI wheel ${wheel##*/}" > "$O/cryptography-source.txt"

chroot "$R" /sbin/ldconfig
# Every new program and plugin resolves against this root.
: > "$O/elf-resolution.log"
for path in /usr/bin/pipewire /usr/bin/wireplumber /usr/bin/pw-cli /usr/bin/amixer /usr/bin/aplay \
    /usr/bin/alsactl /usr/bin/lzfse /usr/lib/liblzfse.so /usr/lib/libspandsp.so.4 /usr/bin/aurora-speaker-tuning \
    /usr/lib/speakerguardd-v2/speakerguardd /usr/lib/lv2/sgv2.lv2/libsgv2_lv2.so \
    /usr/lib/lv2/bankstown.lv2/bankstown.so /usr/lib/lv2/triforce.lv2/triforce.so \
    /usr/lib/spa-0.2/filter-graph/libspa-filter-graph-plugin-lv2.so \
    /usr/lib/pipewire-0.3/libpipewire-module-filter-chain.so; do
    test -e "$R$path"
    printf '== %s\n' "$path" >> "$O/elf-resolution.log"
    chroot "$R" /usr/bin/ldd -r "$path" >> "$O/elf-resolution.log" 2>&1
done
find "$R/usr/lib/python3.14/site-packages/cryptography" "$R/usr/lib/python3.14/site-packages" -maxdepth 4 \
    \( -name '_rust*.so' -o -name '_cffi_backend*.so' \) -print | sort -u > "$W/python-extensions"
test -s "$W/python-extensions"
# Python extension modules take their Python symbols from the interpreter, so only their
# libraries are checked here; the import below is the real test.
while read -r path; do
    printf '== %s\n' "${path#"$R"}" >> "$O/elf-resolution.log"
    chroot "$R" /usr/bin/ldd "${path#"$R"}" >> "$O/elf-resolution.log" 2>&1
done < "$W/python-extensions"
if grep -E 'not found|undefined symbol' "$O/elf-resolution.log"; then exit 1; fi
# The collector's libraries import under this root's Python, and the primitives it uses to read
# Apple's restore image work: AES-GCM, AES-CTR, P-256 key agreement, and LZFSE.
chroot "$R" /usr/bin/python3 -I -c '
import ctypes, cryptography, cffi, pycparser
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric import ec
key = bytes(32)
assert AESGCM(key).decrypt(bytes(12), AESGCM(key).encrypt(bytes(12), b"ilinux", None), None) == b"ilinux"
ctr = Cipher(algorithms.AES(key), modes.CTR(bytes(16)))
sealed = ctr.encryptor().update(b"ilinux")
assert ctr.decryptor().update(sealed) == b"ilinux" and sealed != b"ilinux"
a, b = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
assert a.exchange(ec.ECDH(), b.public_key()) == b.exchange(ec.ECDH(), a.public_key())
ctypes.CDLL("liblzfse.so").lzfse_decode_buffer
print("python", cryptography.__version__, cffi.__version__)' > "$O/python-libraries.txt"
grep -q '^python 51\.0\.0 ' "$O/python-libraries.txt"
# PipeWire's LV2 host can find and load the protection unit for six amplifiers with voltage and
# current sense: its manifest names the unit, and the plugin library loads in this root and has
# the LV2 entry point. (This root has liblilv but not the lv2ls tool.)
grep -q -F '<https://aurora-silicon.org/lv2/sgv2#6ch-vi>' "$R/usr/lib/lv2/sgv2.lv2/manifest.ttl"
chroot "$R" /usr/bin/python3 -I -c 'import ctypes
for path in ("/usr/lib/lv2/sgv2.lv2/libsgv2_lv2.so", "/usr/lib/lv2/bankstown.lv2/bankstown.so",
             "/usr/lib/lv2/triforce.lv2/triforce.so"):
    ctypes.CDLL(path).lv2_descriptor
    print("LV2 entry point present:", path)' > "$O/lv2-plugins.txt"
test "$(wc -l < "$O/lv2-plugins.txt")" = 3
chroot "$R" /usr/bin/pipewire --version > "$O/pipewire-version.txt"
grep -q '1\.6\.11' "$O/pipewire-version.txt"
# The profiles for this Mac's two sound cards came with their package this time.
test -s "$R/usr/share/alsa/ucm2/conf.d/macaudio/MacBook Pro J716.conf"
test -s "$R/usr/share/alsa/ucm2/conf.d/aop_audio/MacBook Pro J716 High-Power Audio Interface.conf"
test -s "$R/usr/share/speakerguardd/pipewire/sgv2-j716.conf"
test -s "$R/usr/share/speakerguardd/gate.json"

# Locked by default. The engine package enables itself through wants links inside
# /usr/lib/systemd, and the collector through a preset that systemd applies at every boot of
# this image (its /etc/machine-id is empty, so each boot is a first boot). A mask beats both.
printf '%s\n' MASK_SPEAKER_UNITS
"${P[@]}" -Qlq speakerguardd-v2 aurora-speaker-upgrade aurora-audio | sed "s#^$R##" |
    grep -E '^/usr/lib/systemd/(system|user)/[^/]+\.(service|path|timer|socket|target|mount)$' |
    sort -u > "$O/speaker-units.txt"
cat > "$W/expected-units" <<'LIST'
/usr/lib/systemd/system/aurora-speaker-upgrade.service
/usr/lib/systemd/system/speakerguardd-v2-provision.service
/usr/lib/systemd/system/speakerguardd-v2-seat.path
/usr/lib/systemd/system/speakerguardd-v2-seat.service
/usr/lib/systemd/system/speakerguardd-v2-selfcheck.service
/usr/lib/systemd/system/speakerguardd-v2-sleep.service
/usr/lib/systemd/system/speakerguardd-v2-switchtest.service
/usr/lib/systemd/system/speakerguardd-v2.service
/usr/lib/systemd/user/speakerguardd-v2-graph.service
/usr/lib/systemd/user/speakerguardd-v2-session.service
LIST
cmp "$W/expected-units" "$O/speaker-units.txt"
mkdir -p "$R/etc/systemd/system" "$R/etc/systemd/user"
: > "$O/unit-state-before-masks.txt"
while read -r path; do
    scope=$(basename "$(dirname "$path")")
    unit=$(basename "$path")
    flag=--system
    [ "$scope" = system ] || flag=--global
    printf '%s %s %s\n' "$scope" "$unit" "$(systemctl --root="$R" $flag is-enabled "$unit" 2>/dev/null || true)" \
        >> "$O/unit-state-before-masks.txt"
    test ! -e "$R/etc/systemd/$scope/$unit" && test ! -L "$R/etc/systemd/$scope/$unit"
    ln -s /dev/null "$R/etc/systemd/$scope/$unit"
done < "$O/speaker-units.txt"
# What a first boot does: apply the collector's preset. On a masked unit it must change nothing.
systemctl --root="$R" --preset-mode=enable-only preset aurora-speaker-upgrade.service \
    > "$O/preset-on-masked-unit.txt" 2>&1 || true
: > "$O/unit-state.txt"
while read -r path; do
    scope=$(basename "$(dirname "$path")")
    unit=$(basename "$path")
    flag=--system
    [ "$scope" = system ] || flag=--global
    state=$(systemctl --root="$R" $flag is-enabled "$unit" 2>/dev/null || true)
    printf '%s %s %s\n' "$scope" "$unit" "$state" >> "$O/unit-state.txt"
    test "$state" = masked
    test "$(readlink "$R/etc/systemd/$scope/$unit")" = /dev/null
done < "$O/speaker-units.txt"
test -z "$(find "$R/etc/systemd" -name 'aurora-speaker-upgrade.service' ! -lname /dev/null -print -quit)"
test -z "$(find "$R/etc/systemd" -path '*.wants/*' \( -name 'speakerguardd*' -o -name 'aurora-speaker*' \) -print -quit)"
# No tuning, no calibration, no provisioning record: the engine has nothing to run on.
for path in /var/lib/aurora-speaker-upgrade /var/lib/speakerguardd /etc/speakerguardd /etc/aurora \
    /usr/lib/firmware/vendor/apple/audio-tuning; do
    test ! -e "$R$path"
done
test ! -s "$R/etc/machine-id"

printf '%s\n' PACK_PRIVATE_RAM_ROOT
(cd "$R" && find . -mindepth 1 -print0 | sort -z | cpio --quiet --null -o -H newc --reproducible) |
    zstd -q -T6 -9 --long=27 > "$O/omarchy-v9.cpio.zst.partial"
zstd -qt "$O/omarchy-v9.cpio.zst.partial"
mv "$O/omarchy-v9.cpio.zst.partial" "$O/omarchy-v9.cpio.zst"
(cd "$O" && sha256sum omarchy-v9.cpio.zst > ram-root.sha256)
(cd "$R" && find . -mindepth 1 | sort) > "$O/root-listing.txt"
printf '%s\n' ROOT_ASSEMBLY_PASS
