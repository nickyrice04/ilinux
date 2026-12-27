#!/bin/bash
# Offline checks on made-up files and saved source. Nothing here opens a camera.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
run() { taskset -c 2 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- "$@"; }
run python3 -IB test_camera.py
for build in 58 79; do
  for name in a-list-sizes b-derive-early; do
    run patch --dry-run --batch --fuzz=0 -p1 -d "reference/linux-$build" < "candidate/$name-$build.patch"
  done
done
