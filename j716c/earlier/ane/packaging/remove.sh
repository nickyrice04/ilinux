#!/bin/sh
# SPDX-License-Identifier: MIT
# Remove a per-user ane-devtools install. Dry run unless --apply.
# Deletes only the install prefix and the ane-* symlinks that point into it.
set -eu
dest=${ANE_DEVTOOLS_PREFIX:-$HOME/.local/lib/ane-devtools}
bindir=${ANE_DEVTOOLS_BINDIR:-$HOME/.local/bin}
apply=0
[ "${1:-}" = "--apply" ] && apply=1
run() { if [ "$apply" = 1 ]; then "$@"; else echo "would run: $*"; fi; }

case $dest in */ane-devtools) ;; *) echo "prefix must end in /ane-devtools: $dest" >&2; exit 1 ;; esac
[ -f "$dest/MANIFEST.sha256" ] || { echo "no ane-devtools install at $dest" >&2; exit 1; }
for link in "$bindir"/ane-*; do
	[ -L "$link" ] || continue
	case $(readlink "$link") in "$dest"/bin/*) run rm -f -- "$link" ;; esac
done
run rm -rf -- "$dest"
[ "$apply" = 1 ] && echo "removed $dest" || echo "dry run only; pass --apply to remove"
