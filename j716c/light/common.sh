# Shared by apply.sh, check.sh and undo.sh. No root.
# LIGHT_TEST is only set by tests/scripts.sh: a make-believe /sys below it, with stand-ins for the commands first in PATH.
set -euo pipefail; cd "$(dirname "$(realpath "${BASH_SOURCE[0]}")")"
[ "$(id -u)" != 0 ] || { echo "run as the desktop user, not root"; exit 2; }
T=${LIGHT_TEST:-}; BIN=$HOME/.local/bin/eyelinux-light; UNIT=$HOME/.config/systemd/user/eyelinux-light.service; CONF=$HOME/.config/eyelinux-light.conf; STATE=$HOME/.local/state/eyelinux/light; S=eyelinux-light.service; ENDS=${LIGHT_ENDS:-$PWD/saved/ends.conf}
SCREEN=$T/sys/class/backlight/apple-panel-bl/brightness; KEYS=$T/sys/class/leds/kbd_backlight/brightness
sum() { sha256sum < "$1" | cut -c1-64; }
mine() { grep -qxF "$(sum "$1") $1" "$STATE/files" 2>/dev/null; }      # put there by apply.sh and not edited since
sensor() { local n; for n in "$T"/sys/bus/iio/devices/*/name; do if grep -qx aop-sensors-als "$n" 2>/dev/null; then echo "${n%/name}/in_illuminance_input"; return 0; fi; done; return 1; }
