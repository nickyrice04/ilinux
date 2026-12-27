#!/bin/sh
# SPDX-License-Identifier: MIT
# Remove a per-user device-readiness install. Dry run unless --apply.
# Deletes only the install prefix and the symlinks in BINDIR that point into it.
# Refuses while a Chromium opt-in recorded by chromium-pipewire-camera is still
# active, so the tool that undoes it is not removed first. Lab results under
# $XDG_STATE_HOME/device-readiness/lab are left in place.
set -eu
dest=${DEVICE_READINESS_PREFIX:-$HOME/.local/lib/device-readiness}
bindir=${DEVICE_READINESS_BINDIR:-$HOME/.local/bin}
state=${XDG_STATE_HOME:-$HOME/.local/state}/device-readiness/chromium-pipewire-camera
apply=0
[ "${1:-}" = "--apply" ] && apply=1
run() { if [ "$apply" = 1 ]; then "$@"; else echo "would run: $*"; fi; }

case $dest in */device-readiness) ;; *) echo "prefix must end in /device-readiness: $dest" >&2; exit 1 ;; esac
[ -f "$dest/MANIFEST.sha256" ] || { echo "no device-readiness install at $dest" >&2; exit 1; }
for f in "$state"/*/state.json; do
	[ -f "$f" ] || continue
	echo "a Chromium opt-in is still recorded ($f); run 'chromium-pipewire-camera disable --apply' first" >&2
	exit 1
done
for link in "$bindir"/*; do
	[ -L "$link" ] || continue
	case $(readlink "$link") in "$dest"/bin/*) run rm -f -- "$link" ;; esac
done
run rm -rf -- "$dest"
[ "$apply" = 1 ] && echo "removed $dest" || echo "dry run only; pass --apply to remove"
