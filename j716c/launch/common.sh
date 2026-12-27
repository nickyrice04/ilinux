# Shared by apply.sh, check.sh and undo.sh.
set -euo pipefail
HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")"); STATE=$HOME/.local/state/eyelinux-launch
UNITS=$HOME/.config/systemd/user; RA=$HOME/.local/share/launch-readahead; RL=$HOME/.config/launch-readahead
DROP=$UNITS/wayland-wm-app-daemon.service.d/10-pipes-first.conf; WANT=$UNITS/graphical-session.target.wants/launch-readahead.service
BL=$HOME/.local/share/eyelinux/parity-blender-5.2.3; BR=$HOME/Projects/eyelinux/parity/reports/blender-tree.json; BT=$HOME/Projects/eyelinux/summit/system/launchreview/release.py
BT_SHA=7200893fede528912c9944fd4ba81dc9f91a91e412140d31b8dc19fac69b9764
NP=$HOME/.local/share/nautilus-python/extensions; NS=$HOME/.local/share/nautilus/scripts
say() { printf '%-10s %s\n' "$part" "$*"; }
stop() { printf '%-10s NOT DONE: %s\n' "$part" "$*" >&2; exit 1; }
same() { [[ -f $2 && ! -L $2 ]] && cmp -s "$1" "$2"; }
[[ $EUID != 0 ]] || { echo "Run this as your normal user, not root" >&2; exit 1; }
reload() { systemctl --user daemon-reload; }
