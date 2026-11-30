#!/bin/bash
# SPDX-License-Identifier: MIT
# Run the pinned Aura transport tests only inside the offline Linux build VM.
set -euo pipefail
umask 077
J=/mnt/job
O=$J/out
mkdir -p "$O"
exec > "$O/run-detail.log" 2>&1
trap 'rc=$?; printf "%s\n" "$rc" > "$O/exit.txt"' EXIT
test "$(uname -sm)" = 'Linux aarch64'
test "$(ls /sys/class/net)" = lo

for share in aura-source aura-build test-wheels; do
    mkdir -p "/mnt/$share"
    mountpoint -q "/mnt/$share" || mount -t virtiofs "$share" "/mnt/$share" -o ro
    findmnt -n -o OPTIONS -M "/mnt/$share" | grep -Eq '(^|,)ro(,|$)'
done
sha256sum -c "$J/inputs.sha256" > "$O/verified-inputs.txt"
W=$(mktemp -d /run/aura-offline.XXXXXX)
mount -t tmpfs -o size=128M,nodev,nosuid,mode=0700 tmpfs "$W"
mkdir -p "$W/source" "$W/tmp"
export TMPDIR=$W/tmp PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
tar -xzf /mnt/aura-source/aura-9da61857f9d9262bd64c023fbc1b18315b12d0af.tar.gz \
    --no-same-owner --no-same-permissions --strip-components=1 -C "$W/source"
cd "$W/source"
python3 -I -B - "$J" <<'PY'
from pathlib import Path
import sys

job = Path(sys.argv[1])
source = Path.cwd()
wheels = []
for line in (job / 'inputs.sha256').read_text().splitlines():
    path = line.split('  ', 1)[1]
    if path.startswith('/mnt/test-wheels/'):
        wheels.append(path)
sys.path[:0] = [*wheels, str(source), str(source / 'tests/python')]
import pytest

files = (
    'test_cdc_proxy_wire.py', 'test_cdc_reconnect.py', 'test_cdc_state.py',
    'test_cdc_bulk.py', 'test_cdc_ss_desc.py', 'test_stage1_proxy.py',
    'test_chainload_lifetime.py', 'test_chainload_run_base.py',
    'test_start_run_base.py',
)
raise SystemExit(pytest.main(['-ra', '--junitxml=/mnt/job/out/pytest.xml',
    '-p', 'no:cacheprovider', *(f'tests/python/{file}' for file in files),
    str(job / 'test_retained_aura.py')]))
PY
