# SPDX-License-Identifier: MIT
set -euo pipefail; umask 022
here=$(cd "$(dirname "$(realpath "${BASH_SOURCE[0]}")")/.." && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}/neural-engine
command=$HOME/.local/bin/neural
cache=${XDG_CACHE_HOME:-$HOME/.cache}/neural-engine
vane=67c6bc4b
die() { echo "$*" >&2; exit 1; }
[ "$(id -u)" != 0 ] || die "Run this as yourself, not as root."
# Every file this package is made of, with its checksum. The Python packages are covered by requirements.txt.
content() { (cd "$here" && sha256sum tool/neural_engine/*.py bin/vane install/requirements.txt install/neural install/licenses/*); }
state() {
  if [ -e "$data/content" ]; then content | cmp -s - "$data/content" && echo current || echo older
  elif [ -e "$data" ] || [ -e "$command" ]; then echo foreign
  else echo none; fi
}
