#!/bin/bash
# HINT=512 gives the processes that speed hint (0 to 1024; only effective in the background group, the app group forces 1024).
# SLICE=background.slice runs it in the group that does not carry the fast-start hint.
# Run a command with no camera, no microphone and no network, limited in memory and tasks. The GPU stays usable.
exec systemd-run --user --scope -q ${SLICE:+--slice=$SLICE} -p MemoryMax=8G -p MemorySwapMax=0 -p TasksMax=1500 -- bwrap --bind / / --dev /dev --dev-bind /dev/dri/renderD128 /dev/dri/renderD128 \
  --proc /proc --unshare-net --unshare-pid --die-with-parent --setenv PIPEWIRE_REMOTE none --setenv PULSE_SERVER none --unsetenv WAYLAND_DISPLAY --unsetenv DISPLAY -- ${HINT:+uclampset -m $HINT} "$@"
