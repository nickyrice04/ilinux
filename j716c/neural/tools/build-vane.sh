#!/bin/bash
# SPDX-License-Identifier: MIT
# Build Vane's compiler as a native program into bin/vane: offline, sandboxed, about two minutes on six CPUs.
# Needs upstream/vane-new (git checkout) and the retained Lean archive. Resumable; each run holds the lab lock
# for less than four minutes. env/lean and env/build (3.5 GB) can be deleted afterwards.
set -eu
cd "$(dirname "$(realpath "$0")")/.."
commit=3176eeb1f48345aa85e2194e72446bdb43e39c91
tar=../../ane/dl/lean/lean-4.35.0-linux_aarch64.tar.zst
echo "c8f0f8a3920e839718b1343e6781fd80a3e9b1024fbcd7078eb30f54e806b028  $tar" | sha256sum -c --quiet
T=$PWD/env/lean/lean-4.35.0-linux_aarch64
[ -x "$T/bin/lake" ] || { mkdir -p env/lean; tar --zstd -xf "$tar" --no-same-owner -C env/lean; }
[ -d env/build/vane ] || { mkdir -p env/build/vane; git -C upstream/vane-new archive "$commit" | tar -x -C env/build/vane; }
flock -w 1200 ../lab.lock timeout 225 systemd-run --user --quiet --scope --collect -p MemoryMax=20G -p MemorySwapMax=0 -p TasksMax=256 -- \
  nice -n 19 taskset -c 6-11 bwrap --unshare-all --die-with-parent --new-session --cap-drop ALL --proc /proc --dev /dev --tmpfs /tmp \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --symlink usr/bin /bin --ro-bind "$T" "$T" \
    --bind "$PWD/env/build/vane" /src --chdir /src --clearenv --setenv PATH "$T/bin:/usr/bin" --setenv HOME /tmp --setenv LC_ALL C \
    lake build vane 2>&1 | tail -n 4
mkdir -p bin; cp env/build/vane/.lake/build/bin/vane bin/vane; sha256sum bin/vane
