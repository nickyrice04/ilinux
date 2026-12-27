# Shared by apply.sh, check.sh and undo.sh. Sourced, not run.
# R is empty on the real machine. tests/scripts.sh points it at a fake root.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
R=${IDLE_TEST_ROOT:-}
wifi_src=$(cd "$here/../../sleep/idle/wifi-ps" && pwd)
state=$R$HOME/.local/state/eyelinux/idle
gov=$R/sys/devices/system/cpu/cpuidle/current_governor
root() { if [[ -n $R ]]; then "$@"; else sudo "$@"; fi; }
die() { echo "REFUSED: $*" >&2; exit 1; }

# files CHANGE: "source|destination|mode|owner" lines
files() {
  case $1 in
    kbdlight)
      echo "$here/kbdlight/eyelinux-kbdlight|$R$HOME/.local/bin/eyelinux-kbdlight|755|user"
      echo "$here/kbdlight/eyelinux-kbdlight.service|$R$HOME/.config/systemd/user/eyelinux-kbdlight.service|644|user" ;;
    cpuidle)
      echo "$here/etc/eyelinux-cpuidle.conf|$R/etc/tmpfiles.d/eyelinux-cpuidle.conf|644|root" ;;
    wifi-ps)
      echo "$wifi_src/eyelinux-wifi-ps|$R/usr/local/lib/eyelinux/eyelinux-wifi-ps|755|root"
      echo "$wifi_src/wifi-ps.conf|$R/etc/eyelinux/wifi-ps.conf|644|root"
      echo "$wifi_src/90-eyelinux-wifi-ps|$R/etc/NetworkManager/dispatcher.d/90-eyelinux-wifi-ps|755|root"
      echo "$wifi_src/60-eyelinux-wifi-ps.rules|$R/etc/udev/rules.d/60-eyelinux-wifi-ps.rules|644|root" ;;
    *) echo "Changes: kbdlight, cpuidle, wifi-ps (see README.md)" >&2; exit 2 ;;
  esac
}
[[ $# -eq 1 ]] || { echo "Usage: $(basename "$0") kbdlight | cpuidle | wifi-ps" >&2; exit 2; }
change=$1
files "$change" > /dev/null
