#!/bin/bash
# Run a command with the changed copy of ktrial in the tool's place. Everything else is read-only, the real tool and its bundles are not touched.
here=$(dirname "$(readlink -f "$0")"); W=$here/../work/kt; K=$here/../../../kernel
W=$(readlink -f "$W"); K=$(readlink -f "$K")
exec systemd-run --user --scope --quiet -p MemoryMax=6G -p MemorySwapMax=0 -p TasksMax=512 -- nice -n 19 bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp \
  --bind "$W/ktrial" "$K/ktrial" --bind "$W/bundles" "$K/bundles" --bind "$W/plans" "$K/plans" --bind "$W/rehearsal" "$K/rehearsal" --bind "$W/evidence" "$K/evidence" --unshare-net --chdir "$K" "$@"
