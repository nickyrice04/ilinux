#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail
umask 077
J=/mnt/job
O=$J/out
mkdir -p "$O"
exec > "$O/test.log" 2>&1
trap 'printf "%s\n" "$?" > "$O/exit.txt"' EXIT
test "$(uname -sm)" = 'Linux aarch64'
test "$(ls /sys/class/net)" = lo
for share in inputs aura-build test-wheels; do
    mkdir -p "/mnt/$share"
    mount -t virtiofs "$share" "/mnt/$share" -o ro
done
sha256sum -c "$J/inputs.sha256" > "$O/inputs-verified.txt"
W=$(mktemp -d /run/usb1-review.XXXXXXXX)
mount -t tmpfs -o size=1G,nodev,nosuid tmpfs "$W"
tar -xzf /mnt/inputs/source.tar.gz --strip-components=1 -C "$W" --no-same-owner --no-same-permissions
gcc -static -O2 -std=c11 -Wall -Wextra -Werror -Wformat=2 -pthread -I "$J" "$J/collector.c" -o "$O/collector"
python3 -IB "$J/make_initramfs.py" "$O/collector" "$O/initramfs.cpio.gz" > "$O/root.json"
python3 -IB "$J/assemble_usb.py" "$J" "$O"
cd "$W"
python3 -IB "$J/rehearse_usb.py" "$W" "$O/diagnostic-stage2.bin" "$(sha256sum "$O/diagnostic-stage2.bin" | cut -d' ' -f1)" > "$O/replay.json"
python3 -IB - "$W" "$J" <<'PY' > "$O/pair.log"
from pathlib import Path
import sys
w,j=map(Path,sys.argv[1:])
sys.path[:0]=[*(str(x) for x in sorted(Path('/mnt/test-wheels').glob('*.whl'))),str(w),str(w/'tests/python')]
import pytest
names=['cdc_reconnect','cdc_state','cdc_proxy_wire','chainload_run_base','chainload_lifetime','stage1_proxy']
raise SystemExit(pytest.main(['-q','-p','no:cacheprovider','--junitxml=/mnt/job/out/pair.xml',
                              *(f'tests/python/test_{name}.py' for name in names),str(j/'test_retained_aura.py')]))
PY
cd /
umount "$W"
