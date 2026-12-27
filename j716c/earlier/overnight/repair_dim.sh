#!/usr/bin/env bash
# Restore the previously enabled dimmer. No change to login, lock or brightness policy.
set -euo pipefail
cd "$(dirname "$0")/.."
original=overnight/before/eyelinux-dim.service
unit="$HOME/.config/systemd/user/eyelinux-dim.service"
before=$(cat /sys/class/backlight/apple-panel-bl/{brightness,actual_brightness})
test "$(cat /sys/class/power_supply/macsmc-ac/online)" = 1
test -f "$unit" && ! test -L "$unit" || exit 1
cmp "$unit" "$original"
cmp "$HOME/.local/bin/eyelinux-dim" dim/eyelinux-dim
systemctl --user is-enabled -q eyelinux-dim.service
systemctl --user show -p Wants wayland-session@hyprland.desktop.target |grep -q 'wayland-session-waitenv.service'
systemctl --user show-environment |grep -q '^WAYLAND_DISPLAY=wayland-'
systemd-analyze --user verify "$PWD/dim/eyelinux-dim.service"
rollback() {
  systemctl --user stop eyelinux-dim.service || true
  install -m644 "$original" "$unit"
  systemctl --user daemon-reload
}
trap rollback ERR
install -m644 dim/eyelinux-dim.service "$unit"
systemctl --user daemon-reload
systemctl --user start eyelinux-dim.service
systemctl --user show -p After eyelinux-dim.service |grep -q 'wayland-session-waitenv.service'
systemctl --user is-active eyelinux-dim.service
test "$(cat /sys/class/backlight/apple-panel-bl/{brightness,actual_brightness})" = "$before"
systemctl --user show -p SubState -p ConditionResult -p After -p Result eyelinux-dim.service
trap - ERR
