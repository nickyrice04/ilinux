#!/bin/bash
# SPDX-License-Identifier: MIT
# Dedicated, offline Linux guest. Build the diagnostic Stage1 only.
set -euo pipefail
umask 077
J=/mnt/job
O=$J/out
W=/var/tmp/ilinux-j716c-ram1
if [[ -f "$J/usb1-quiet.sh" ]]; then
    W=/var/tmp/ilinux-j716c097
elif [[ -f "$J/usb1-v8.sh" ]]; then
    W=/var/tmp/ilinux-j716c-v8
elif [[ -f "$J/ssd-stage1.sh" ]]; then
    W=/var/tmp/ilinux-j716c-ssd-stage1
elif [[ -f "$J/v10-stage2.sh" ]]; then
    W=/var/tmp/ilinux-j716c-v10
fi
P=$J/tree/kernel/experiments/j716c-inline-candidate
mkdir -p "$O"
exec > "$O/run-detail.log" 2>&1
trap 'printf "%s\n" "$?" > "$O/guest-exit.txt"' EXIT
test "$(uname -sm)" = 'Linux aarch64'
test "$(ls /sys/class/net)" = lo
for share in inputs kernel-inputs cargo-crates fatfs-packs; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
    findmnt -n -o OPTIONS -M "/mnt/$share" | grep -Eq '(^|,)ro(,|$)'
done
mkdir -p "$W"
test -z "$(ls -A "$W")"
test ! -L "$W"
mount -t tmpfs -o size=9G,nodev,nosuid,mode=0700 ilinux-j716c-ram1 "$W"
finish() {
    code=$?
    umount "$W" || code=97
    printf '%s\n' "$code" > "$O/guest-exit.txt"
    exit "$code"
}
trap finish EXIT
mkdir "$W/tmp"
export TMPDIR=$W/tmp SOURCE_DATE_EPOCH=1794338095 CARGO_NET_OFFLINE=true RUSTC_BOOTSTRAP=1
python3 -I -B "$J/validate_sources.py" "$J/aura-source.json" /mnt/inputs \
    --extract "$W/source" > "$O/aura-source.json"
python3 -I -B "$J/kernel-prepare.py" /mnt/kernel-inputs "$W/prepared" "$O"
source "$W/prepared/environment.sh"
T=$W/prepared/toolchain
python3 -I -B - "$J" "$T" <<'PY'
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tomllib

j, toolchain = map(Path, sys.argv[1:])
pin = json.loads((j / 'cargo-inputs.json').read_text())['cargo_component']
manifest = tomllib.loads(Path('/mnt/kernel-inputs/channel-rust-1.96.1.toml').read_text())
entry = manifest['pkg']['cargo']['target']['aarch64-unknown-linux-gnu']
if entry['xz_url'] != pin['xz_url'] or entry['xz_hash'] != pin['xz_hash']:
    raise ValueError('Cargo does not match the verified Rust channel')
archive = Path('/mnt/inputs') / pin['filename']
if archive.stat().st_size != pin['bytes'] or hashlib.sha256(archive.read_bytes()).hexdigest() != pin['xz_hash']:
    raise ValueError('Cargo component hash mismatch')
spec = importlib.util.spec_from_file_location('prepare', j / 'kernel-prepare.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
prepare.extract(archive, toolchain / 'rust', 'cargo')
wrapper = toolchain / 'bin/cargo'
wrapper.write_text('#!/bin/sh\nunset LD_LIBRARY_PATH\nexec ' + str(toolchain / 'rust/bin/cargo') + ' "$@"\n')
wrapper.chmod(0o700)
PY
python3 -I -B "$J/seed_cargo.py" "$J/cargo-inputs.json" /mnt/cargo-crates \
    /mnt/inputs/crates /mnt/fatfs-packs "$W/cargo" > "$O/cargo-vendor.json"
export CARGO_HOME=$W/cargo/cargo-home
export PATH="$T/bin:$T/usr/lib/llvm22/bin:$T/rust/bin:/usr/bin:/bin"
export LIBCLANG_PATH=$T/usr/lib/llvm22/lib
export LD_LIBRARY_PATH=$T/usr/lib/llvm22/lib:$T/usr/lib
test "$(cargo --version | cut -d' ' -f2)" = 1.96.1
if [[ -f "$J/usb1-v8.sh" ]]; then
    bash "$J/usb1-v8.sh" "$W/source/aura-b226aae125ac8ada2a227a786d1c57aeb9ac99f4" "$W" "$O" "$J"
    exit 0
fi
if [[ -f "$J/ssd-stage1.sh" ]]; then
    bash "$J/ssd-stage1.sh" "$W/source/aura-b226aae125ac8ada2a227a786d1c57aeb9ac99f4" "$W" "$O" "$J"
    exit 0
fi
if [[ -f "$J/v10-stage2.sh" ]]; then
    bash "$J/v10-stage2.sh" "$W/source/aura-faaeed17ca249a81b1a377b64afef770c19c7b6b" "$W" "$O" "$J"
    exit 0
fi
L=$W/source/aura-9da61857f9d9262bd64c023fbc1b18315b12d0af
if [[ -f "$J/usb1-quiet.sh" ]]; then
    bash "$J/usb1-quiet.sh" "$L" "$W" "$O" "$J"
    exit 0
fi
python3 -I -B "$P/prepare_aura.py" "$L" > "$O/aura-overlay.json"
export AURA_VERSION_TAG=1.0.0b10-g9da61857f9d9-J716C-26B131-RAM1
profile_args=()
if [[ -f "$P/prepare_ram2.py" ]]; then
    python3 -I -B "$P/prepare_ram2.py" "$L/src" "$W" > "$O/ram2-overlay.json"
    cc -std=c11 -D_GNU_SOURCE -O2 -Wall -Wextra -Werror -I "$W" -I "$P" \
        "$P/test_ram2_config.c" -o "$W/test-ram2-config"
    "$W/test-ram2-config" > "$O/ram2-config-test.log"
    export AURA_VERSION_TAG=1.0.0b10-g9da61857f9d9-J716C-26B131-RAM2
    profile_args=(--ram2)
fi
make -C "$L" -j6 USE_CLANG=1 BUILDSTD=1 CHAINLOADING=1 OBJCOPY=objcopy \
    'CARGO_FLAGS=-Z build-std=alloc,core --locked --offline --features chainload' \
    RELEASE=1 ESP_STAGE2=0 all > "$O/aura-build.log" 2>&1
cp "$L/build/aura.bin" "$L/build/aura-raw.elf" "$L/build/build_tag.h" "$O/"
llvm-readelf -h -s "$O/aura-raw.elf" > "$O/aura-elf.txt"

D=$L/src/libfdt
if [[ -f "$P/prepare_ram2.py" ]]; then
    mkdir "$W/replay-include"
    ln -s "$D" "$W/replay-include/libfdt"
    ln -s "$L/src/payload_profile.h" "$W/replay-include/payload_profile.h"
    ln -s "$L/src/tinf" "$W/replay-include/tinf"
    cc -std=c11 -D_GNU_SOURCE -O2 -Wall -Wextra -I "$W/replay-include" -I "$D" -I "$P" \
        "$P/replay_payload.c" "$L/src/tinf"/{tinfgzip,tinflate,crc32}.c \
        "$D"/{fdt,fdt_ro,fdt_check}.c -o "$W/ram2-replay"
fi
mkdir "$W/include"
cp "$L/src/ilinux_diag.h" "$W/include/"
cc -std=c11 -D_GNU_SOURCE -O2 -Wall -Wextra -Werror -I "$D" -I "$W/include" \
    "$P/test_aura_gate.c" "$D"/fdt.c "$D"/fdt_ro.c "$D"/fdt_rw.c "$D"/fdt_wip.c \
    "$D"/fdt_check.c "$D"/fdt_empty_tree.c "$D"/fdt_sw.c -o "$W/test-aura-gate"
"$W/test-aura-gate" /mnt/inputs/t6050-j716c-diagnostic.PRIVATE.dtb "$W/finalized.dt" \
    > "$O/fdt-gate.log"
python3 -I -B "$J/tree/tools/j716c-ram-diagnostic-offline/check_handoff_dt.py" \
    "$W/finalized.dt" > "$O/fdt-gate-report.json"

python3 -I -B "$P/assemble.py" "$L" /mnt/inputs "$O" "$W" "${profile_args[@]}"
