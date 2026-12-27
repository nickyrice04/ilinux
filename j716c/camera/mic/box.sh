#!/bin/bash
# Run a command with its own empty sound system: no sound card, camera, network, desktop or session bus, and the owner's PipeWire out of reach.
exec systemd-run --user --scope -q -p MemoryMax=6G -p MemorySwapMax=0 -p TasksMax=1200 -- bwrap --bind / / --dev /dev --dev-bind /dev/dri/renderD128 /dev/dri/renderD128 \
  --proc /proc --tmpfs /run/user/1000 --unshare-net --unshare-pid --unshare-ipc --die-with-parent --setenv XDG_RUNTIME_DIR /run/user/1000 --unsetenv DBUS_SESSION_BUS_ADDRESS \
  --unsetenv PIPEWIRE_REMOTE --unsetenv PULSE_SERVER --unsetenv WAYLAND_DISPLAY --unsetenv DISPLAY -- "$@"
