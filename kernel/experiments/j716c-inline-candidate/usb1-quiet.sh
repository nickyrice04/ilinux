#!/bin/bash
# SPDX-License-Identifier: MIT
# This build has no device connection. Keep the enrolled USB1 and its Linux payload fixed.
set -euo pipefail
source_tree=$1 work=$2 out=$3 job=$4
mkdir -p "$work/aura-work"
tree="$work/aura-work/graphics-stage2"
cp -a "$source_tree" "$tree"
cd "$tree"
export AURA_VERSION_TAG=1.0.0b10-g9da61857f9d9-ilinux097-graphics-stage2
build_stage() {
    make -j6 USE_CLANG=1 BUILDSTD=1 CHAINLOADING=1 ESP_STAGE2=1 DEBUGUSB_PROXY=1 OBJCOPY=objcopy \
        'CARGO_FLAGS=-Z build-std=alloc,core --locked --offline --features chainload' all > "$out/$1.log" 2>&1
}
build_stage reference
reference=1d78b7a4679e72c427e5ea0b0b8f460884fe6f732d7afb80d25ce045b914a92b
printf '%s  %s\n' "$reference" build/aura.bin | sha256sum -c -
cp build/aura.bin "$work/reference.bin"
printf '%s  %s\n' 75d09cea3587aa18716ad9c2e452d25a46997420f8d59953031572dd09827c55 "$job/upstream.patch" | sha256sum -c -
git apply --no-index -C0 "$job/upstream.patch"
sha256sum -c <<'PINS'
41ca1119029e6d529f3fd38731aa062feea97e816fb4844e8b7c039f3105e88e  src/smp.c
b1be3290581713b050336479554709c6f40a6af272a871b60a9cf9d0f9f0fa63  src/startup.c
2365bd01596c75692cba8e5058bfcba0b70b8fce5a04359f6b1fb82dc2d6b37e  tests/python/test_secondary_reset_quiet.py
PINS
# Both upstream tests are source assertions without pytest fixtures.
python3 -IB - <<'PY'
import runpy
checks = runpy.run_path('tests/python/test_secondary_reset_quiet.py')
checks['test_reset_path_quiet_on_every_chip']()
checks['test_secondary_entry_does_not_print_by_chip']()
PY
build_stage quiet
variant=quiet
if [[ -f "$job/prepare_trace.py" ]]; then
    printf '%s  %s\n' 9c29c777dcd400e3f40b52e08059a74ea243d59c7698b1dfb319b29ff8f84c1d build/aura.bin | sha256sum -c -
    cc -Wall -Wextra -Werror -O2 -DILINUX_TRACE_FIXTURE "$job/test_trace_slots.c" "$job/trace_slots.S" -o "$work/test-trace"
    "$work/test-trace"
    python3 -IB "$job/prepare_trace.py" src
    build_stage trace
    python3 -IB "$job/check_trace_elf.py" build/aura-raw.elf build/aura.bin > "$out/trace-layout.json"
    variant=trace
fi
python3 -IB - "$work/reference.bin" "$out" "$variant" <<'PY'
import hashlib, json, struct, sys
from pathlib import Path

def digest(data):
    return hashlib.sha256(data).hexdigest()

baseline = Path('/mnt/inputs/usb1-reference.bin').read_bytes()
old = Path(sys.argv[1]).read_bytes()
new = Path('build/aura.bin').read_bytes()
out = Path(sys.argv[2])
assert digest(baseline) == '313cffae2b60a913c6468b722063c1880a233dcd344b78bc75568c733e528f72'
assert baseline.startswith(old) and new != old
for stage in old, new:
    assert struct.unpack_from('<8sIIQQ', stage, 0x808) == (b'AURALOAD', 1, 1, len(stage), 0)
assert b'Started, MPIDR' in new and b'Started, MPIDR' not in old
assert b'RVBAR entry on secondary CPU' in old and b'RVBAR entry on secondary CPU' not in new
tail = baseline[len(old):]
candidate = out/f'usb1-{sys.argv[3]}-stage2.bin'
candidate.write_bytes(new + tail)
assert candidate.read_bytes()[len(new):] == tail
(out/'composition.json').write_text(json.dumps(dict(
    reference_stage_bytes=len(old), reference_stage_sha256=digest(old),
    candidate_stage_bytes=len(new), candidate_stage_sha256=digest(new),
    linux_tail_bytes=len(tail), linux_tail_sha256=digest(tail),
    candidate_bytes=candidate.stat().st_size, candidate_sha256=digest(candidate.read_bytes()),
    upstream_console_tests=2, native_tested=False), indent=2)+'\n')
PY
candidate="$out/usb1-$variant-stage2.bin"
pin=$(sha256sum "$candidate" | cut -d' ' -f1)
python3 -IB "$job/rehearse_usb.py" "$tree" "$candidate" "$pin" > "$out/replay.json"
cp "$out/composition.json" "$out/candidate.json"
