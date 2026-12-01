#!/bin/bash
# SPDX-License-Identifier: MIT
# Isolated retained AArch64 Linux build VM only.
set -euo pipefail
umask 077
export LC_ALL=C
J=/mnt/job
O=$J/out
mkdir -p "$O"
exec > "$O/build.log" 2>&1
trap 'printf "%s\n" "$?" > "$O/exit.txt"' EXIT
test "$(uname -sm)" = 'Linux aarch64'
test "$(ls /sys/class/net)" = lo
(
    cd "$J"
    printf '%s  %s\n' \
        53b75d25c01b03a1c92832df91c51b875f03616847cbc674cce1c539cc729761 diag_init.c \
        47974da2dc09622b744802fccbf922f140660b025b06f70d215b1e34c8028101 make_initramfs.py \
        | sha256sum --check --strict
)
{
    gcc --version
    ld --version
    python3 --version
} > "$O/toolchain.txt"
grep -Fxq 'gcc (GCC) 16.1.1 20260430' "$O/toolchain.txt"
grep -Fxq 'GNU ld (GNU Binutils) 2.46.0' "$O/toolchain.txt"
python3 -I -B "$J/compose.py" "$J/diag_init.c" "$O/collector.c"
gcc -static -O2 -std=c11 -Wall -Wextra -Werror -Wformat=2 -pthread \
    -I "$J" "$O/collector.c" -o "$O/collector"
"$O/collector" --selftest > "$O/selftest-workers.jsonl"
"$O/collector" --selftest-timeout > "$O/selftest-timeout.jsonl"
"$O/collector" --selftest-evidence > "$O/selftest-evidence.json"
python3 -I -B "$J/make_initramfs.py" "$O/collector" "$O/initramfs.cpio.gz" > "$O/initramfs.json"
(
    cd "$O"
    sha256sum collector.c collector initramfs.cpio.gz > sha256sums.txt
)
