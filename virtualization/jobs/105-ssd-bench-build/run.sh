#!/bin/bash
# SPDX-License-Identifier: MIT
# VM only. Build the SSD benchmark (storbench) for the installed J716c system as a static aarch64
# Linux program, with the flags of the macOS reference build (-O2 -pthread).
set -euo pipefail
O=/mnt/job/out
R=/mnt/recipe
mkdir -p "$O" "$R"
mountpoint -q "$R" || mount -t virtiofs recipe "$R" -o ro
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "{\"exit\":%s}\n" "$rc" > "$O/exit.json"' EXIT
test "$(ls /sys/class/net)" = lo
command -v clang
clang --version | sed -n 1p > "$O/toolchain.txt"
W=$(mktemp -d)
cp "$R/storbench.c" "$W/"
cd "$W"
clang -O2 -pthread -static storbench.c -o storbench
# ldd exits 1 for a static program, so read its words rather than its status.
case "$(ldd storbench 2>&1 || true)" in *'not a dynamic executable'*) ;; *) exit 1 ;; esac
cp storbench "$O/"
# A short run in the VM shows each mode starts and prints its JSON line (cache bypassed).
D=$(mktemp -d /var/tmp/storbench.XXXXXX)
./storbench seqwrite "$D/f" -m 64 -b 1024 > "$O/smoke.jsonl"
./storbench seqread "$D/f" -b 1024 -t 2 >> "$O/smoke.jsonl"
./storbench randread "$D/f" -b 4 -t 2 -s 1 >> "$O/smoke.jsonl"
./storbench randwrite "$D/f" -b 4 -t 2 -s 1 >> "$O/smoke.jsonl"
./storbench syncwrite "$D/f" -b 4 -t 1 -s 1 >> "$O/smoke.jsonl"
rm -rf "$D"
test "$(grep -c '"bench":"storage"' "$O/smoke.jsonl")" = 5
sha256sum storbench > "$O/SHA256SUMS"
printf '%s\n' 'SSD_BENCH_BUILD_PASS'
