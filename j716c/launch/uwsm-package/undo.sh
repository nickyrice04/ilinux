#!/bin/bash
# NEEDS ROOT AND A LOGOUT. Reinstalls the packaged files of uwsm 0.27.1-1, byte for byte. Works from a text console too.
source "$(dirname "$(readlink -f "$0")")/common.sh"
[[ $(version) == 0.27.1-1.1 ]] || { echo "uwsm $(version) is installed, nothing to undo"; exit 0; }
sha256sum --quiet -c SHA256SUMS || stop "use the copy in $SAFE instead"
run pacman -U --noconfirm "$HERE/$OLD"; run rm -f "$SAFE/$OLD"; run rmdir "$SAFE" 2>/dev/null || true
query -Qkk uwsm 2>/dev/null | tail -n 1; echo "restored. Log out and in"
