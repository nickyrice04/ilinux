#!/bin/sh
# SPDX-License-Identifier: MIT
# Per-user install of ane-devtools (offline Neural Engine diagnostics).
# Dry run unless --apply. Never needs root, never touches /dev, /sys or /etc.
#   ANE_DEVTOOLS_PREFIX  default ~/.local/lib/ane-devtools
#   ANE_DEVTOOLS_BINDIR  default ~/.local/bin (symlinks only)
set -eu
src=$(dirname "$(readlink -f "$0")")
dest=${ANE_DEVTOOLS_PREFIX:-$HOME/.local/lib/ane-devtools}
bindir=${ANE_DEVTOOLS_BINDIR:-$HOME/.local/bin}
apply=0
[ "${1:-}" = "--apply" ] && apply=1
run() { if [ "$apply" = 1 ]; then "$@"; else echo "would run: $*"; fi; }

[ "$(id -u)" != 0 ] || { echo "refusing to run as root: this is a per-user install" >&2; exit 1; }
case $dest in */ane-devtools) ;; *) echo "prefix must end in /ane-devtools: $dest" >&2; exit 1 ;; esac
(cd "$src" && sha256sum --quiet --strict -c MANIFEST.sha256) ||
	{ echo "bundle does not match its MANIFEST.sha256; not installing" >&2; exit 1; }
if [ -e "$dest" ] && [ ! -f "$dest/MANIFEST.sha256" ]; then
	echo "$dest exists and is not an ane-devtools install; not touching it" >&2
	exit 1
fi
[ "$src" != "$dest" ] || { echo "already installed at $dest" >&2; exit 1; }
run mkdir -p "$dest" "$bindir"
run rm -rf -- "$dest/bin" "$dest/libexec" "$dest/share"
run cp -R "$src/bin" "$src/libexec" "$src/share" "$src/MANIFEST.sha256" \
	"$src/install.sh" "$src/verify.sh" "$src/remove.sh" "$dest/"
for tool in "$src"/bin/*; do
	name=$(basename "$tool")
	if [ -e "$bindir/$name" ] && [ ! -L "$bindir/$name" ]; then
		echo "skipping $bindir/$name: exists and is not a symlink" >&2
		continue
	fi
	run ln -sfn "$dest/bin/$name" "$bindir/$name"
done
if [ "$apply" = 1 ]; then
	(cd "$dest" && sha256sum --quiet --strict -c MANIFEST.sha256) && echo "installed and verified: $dest"
else
	echo "dry run only; pass --apply to install"
fi
