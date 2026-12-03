#!/bin/bash
# SPDX-License-Identifier: MIT
# VM only. Build the parity set's CPU and memory benchmarks for the J716c session as static
# aarch64 Linux programs, with the same flags as the macOS side (-O3 -mcpu=apple-m4 -pthread).
set -euo pipefail
O=/mnt/job/out
R=/mnt/recipe
mkdir -p "$O" "$R"
mountpoint -q "$R" || mount -t virtiofs recipe "$R" -o ro
exec > "$O/build.log" 2>&1
trap 'rc=$?; printf "{\"exit\":%s}\n" "$rc" > "$O/exit.json"' EXIT
test "$(ls /sys/class/net)" = lo
command -v clang
# sed reads to the end, so pipefail does not see clang killed by a closed pipe.
clang --version | sed -n 1p > "$O/toolchain.txt"
W=$(mktemp -d)
cp "$R/cpubench.c" "$R/membench.c" "$W/"
cd "$W"
F="-O3 -mcpu=apple-m4 -pthread -static"
clang $F cpubench.c -o cpubench
clang $F membench.c -o membench
for p in cpubench membench; do
    # ldd exits 1 for a static program, so read its words rather than its status.
    case "$(ldd "$p" 2>&1 || true)" in *'not a dynamic executable'*) ;; *) exit 1 ;; esac
    cp "$p" "$O/"
done
# A short run in the VM shows each program starts and prints its JSON line.
./cpubench freq -t 1 -r 1 > "$O/smoke.jsonl"
# The per-second rate (-p) prints cpu-rate rows before the result.
./cpubench fma -t 2 -r 1 -s 2 -p 0.5 >> "$O/smoke.jsonl"
grep -q '"bench":"cpu-rate"' "$O/smoke.jsonl"
./membench stream -t 1 -m 64 -r 2 >> "$O/smoke.jsonl"
sha256sum cpubench membench > "$O/SHA256SUMS"
printf '%s\n' 'NATIVE_BENCH_BUILD_PASS'
