set -euo pipefail; HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")"); cd "$HERE"
NEW=uwsm-0.27.1-1.1-any.pkg.tar.gz OLD=uwsm-0.27.1-1-any.pkg.tar.gz SAFE=/var/lib/eyelinux-uwsm
# REHEARSE is a command prefix that acts on a throwaway root, used by uwsm-rehearse.sh
run() { if [[ -n ${REHEARSE:-} ]]; then $REHEARSE "$@"; else sudo "$@"; fi; }
query() { if [[ -n ${REHEARSE:-} ]]; then $REHEARSE pacman "$@"; else pacman "$@"; fi; }
version() { query -Q uwsm | awk '{print $2}'; }
stop() { echo "NOT DONE: $*" >&2; exit 1; }
