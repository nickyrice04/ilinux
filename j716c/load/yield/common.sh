# Shared by apply.sh, check.sh and undo.sh.
set -euo pipefail; cd "$(dirname "$(realpath "$0")")"
[ "$(id -u)" != 0 ] || { echo "run as the desktop user, not root"; exit 2; }
LIB=$HOME/.local/lib/eyelinux-yield; UNIT=$HOME/.config/systemd/user/eyelinux-yield.service; STATE=$HOME/.local/state/eyelinux-yield; S=eyelinux-yield.service
sum() { sha256sum < "$1" | cut -c1-64; }
mine() { grep -qxF "$(sum "$1") $1" "$STATE/files" 2>/dev/null; }      # installed by apply.sh and not edited since
