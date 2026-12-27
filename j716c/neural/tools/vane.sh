#!/bin/bash
# SPDX-License-Identifier: MIT
# Run Vane's compiler or simulator offline in a small sandbox (Vane 3176eeb1, Lean 4.35.0, built by build-vane.sh).
# usage: vane.sh OUTDIR VANE-ARGS...   OUTDIR is the only writable place and appears as /out; put inputs there.
# No network, no /dev/accel, no home directory. Two CPUs, 8 GiB, under four minutes.
set -eu
here=$(dirname "$(realpath "$0")")
out=$(realpath "$1"); shift
[ -d "$out" ] && [ -O "$out" ] || { echo "no such output directory" >&2; exit 2; }
exec systemd-run --user --quiet --scope --collect -p MemoryMax="${VANE_MEM:-8G}" -p MemorySwapMax=0 -p TasksMax=64 \
  -p RuntimeMaxSec="${VANE_SEC:-220}" -- nice -n 19 taskset -c "${VANE_CPUS:-6-7}" \
  bwrap --unshare-all --die-with-parent --new-session --cap-drop ALL --proc /proc --dev /dev --tmpfs /tmp \
    --ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/lib /lib64 --ro-bind "$here/../bin/vane" /vane \
    --bind "$out" /out --chdir /out --clearenv --setenv LC_ALL C /vane "$@"
