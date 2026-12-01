#!/bin/bash
# SPDX-License-Identifier: MIT
# VM only. Mount pinned build inputs read-only and keep raw parser fixtures in guest memory.
set -euo pipefail
umask 077
J=/mnt/job
mkdir -p "$J/out"
exec > "$J/out/run-detail.log" 2>&1
trap 'printf "%s\n" "$?" > "$J/out/exit.txt"' EXIT
test "$(uname -sm)" = 'Linux aarch64'
test "$(ls /sys/class/net)" = lo
mkdir -p /mnt/inputs
mountpoint -q /mnt/inputs || mount -t virtiofs inputs /mnt/inputs -o ro
findmnt -n -o OPTIONS -M /mnt/inputs | grep -Eq '(^|,)ro(,|$)'
python3 -I -B "$J/run.py" --guest
