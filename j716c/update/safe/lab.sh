#!/bin/bash
# lab.sh make|del|sh "COMMANDS"|net "COMMANDS" : a private drive layout ($T/lab/@ and @home) to try updates and returns on. Never the real @ or @home.
set -euo pipefail; T=/run/eyelinux/top; X=$T/lab; D=$(dirname "$(readlink -f "$0")"); [ $EUID = 0 ] || exit 1
box() { local n; read -ra n <<< "$1"; shift; systemd-nspawn -q -D $X/@ -M eyelab --register=no --link-journal=no --timezone=off "${n[@]}" --bind=$X:/run/eyelinux/top --bind=$X/@home:/home --setenv=LANG=C.UTF-8 --pipe "$@" < /dev/null; }
case $1 in
  make) mkdir -p $X; btrfs -q subvolume snapshot $T/@ $X/@; btrfs -q subvolume snapshot $T/@home $X/@home; $D/fit.sh in $X/@; : > $X/@/etc/fstab; echo 'omarchy ALL=(ALL) NOPASSWD: ALL' > $X/@/etc/sudoers.d/99-lab; chmod 440 $X/@/etc/sudoers.d/99-lab ;;
  del) for s in $(btrfs subvolume list -o $T | awk '{print $NF}' | grep '^lab/' | sort -r); do btrfs -q subvolume delete $T/$s; done; for s in $X/@*; do [ -d "$s" ] && btrfs -q subvolume delete "$s"; done; rmdir $X ;;
  up) # full start with desktop on an invisible screen; "up net" shares the network, without any service that could configure it
    S=/run/user/1000/eyelab; C=/home/omarchy/Projects/eyelinux/summit/cutout/lab; E=$X/@/etc/systemd; systemctl stop eyelab-screen 2>/dev/null || true; rm -rf $S; install -d -o omarchy -g omarchy -m 700 $S
    sed -i 's/^vt = 1/vt = "none"/' $X/@/etc/greetd/config.toml; mkdir -p $E/user/omarchy-hyprland.service.d $E/system/greetd.service.d; printf '[Service]\nEnvironment=WAYLAND_DISPLAY=/dev/eyetest/outer\n' > $E/user/omarchy-hyprland.service.d/99-test-screen.conf; printf '[Service]\nExecStartPre=\n' > $E/system/greetd.service.d/99-test.conf
    for u in NetworkManager avahi-daemon ufw cups bluetooth systemd-resolved systemd-timesyncd NetworkManager-wait-online; do ln -sfn /dev/null $E/system/$u.service; done; for u in avahi-daemon cups docker; do ln -sfn /dev/null $E/system/$u.socket; done
    systemd-run -q --collect --unit=eyelab-screen --uid=omarchy -p MemoryMax=2G -E XDG_RUNTIME_DIR=$S -E LD_LIBRARY_PATH=$C/cage/usr/lib -E WLR_BACKENDS=headless -E WLR_LIBINPUT_NO_DEVICES=1 -E WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128 $C/cage-test -- sh -c 'ln -sf $WAYLAND_DISPLAY $XDG_RUNTIME_DIR/outer; exec sleep 3000'
    for i in $(seq 40); do [ -S $S/outer ] && break; sleep .1; done; n="--private-network --resolv-conf=off"; [ "${2:-}" = net ] && n="--resolv-conf=replace-static"
    systemd-run -q --collect --unit=eyelab -p MemoryMax=12G -p LimitMEMLOCK=infinity -p DeviceAllow='/dev/dri/renderD128 rw' systemd-nspawn -q -D $X/@ -M eyelab --boot --capability=CAP_IPC_LOCK $n --link-journal=no --timezone=off --bind=/dev/dri/renderD128 --bind=$X:/run/eyelinux/top --bind=$X/@home:/home --bind=$S:/dev/eyetest --bind-ro=/home/omarchy/Projects/eyelinux/summit:/dev/summit
    for i in $(seq 100); do $0 as 'pgrep -x quickshell' >/dev/null 2>&1 && break; sleep .3; done; echo "lab is up" ;;
  as) timeout "${3:-280}" systemd-run -q --collect -M eyelab --uid=omarchy --pipe --wait -E OMARCHY_PATH=/usr/share/omarchy -E TERM=xterm -E XDG_RUNTIME_DIR=/run/user/1000 -E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus bash -c 'cd; eval "$(systemctl --user show-environment | grep -E "^(WAYLAND_DISPLAY|HYPRLAND_INSTANCE_SIGNATURE|PATH|DISPLAY)=" | sed "s/^/export /")"; '"$2" < /dev/null ;;
  down) machinectl terminate eyelab 2>/dev/null || true; for i in $(seq 40); do machinectl show eyelab >/dev/null 2>&1 || break; sleep .25; done; systemctl stop eyelab-screen 2>/dev/null || true; rm -rf /run/user/1000/eyelab ;;
  sh) box "--private-network --resolv-conf=off" bash -c "$2" ;;
  net) box "--resolv-conf=replace-stub" bash -c "$2" ;;
esac
