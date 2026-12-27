#!/bin/bash
# NEEDS ROOT AND A LOGOUT. Replaces the program that starts your desktop session. Not recommended, see README.md in the folder above.
source "$(dirname "$(readlink -f "$0")")/common.sh"
sha256sum --quiet -c SHA256SUMS || stop "a package file is damaged"
v=$(version); [[ $v != 0.27.1-1.1 ]] || { echo "already installed"; exit 0; }
[[ $v == 0.27.1-1 ]] || stop "uwsm $v is installed. This package is only for 0.27.1-1 and would be a downgrade"
query -Qkk uwsm 2>/dev/null | grep -q ' 0 altered files' || stop "the installed uwsm was edited"
cat <<'T'
If the desktop does not come back after the next login:
  1. Press Ctrl+Option+F2 (with Fn if nothing happens). Log in as your user.
  2. sudo pacman -U /var/lib/eyelinux-uwsm/uwsm-0.27.1-1-any.pkg.tar.gz
  3. sudo systemctl restart sddm
Write these down before you log out.
T
run install -D -m 644 "$OLD" "$SAFE/$OLD"
run pacman -U --noconfirm "$HERE/$NEW"
[[ $(version) == 0.27.1-1.1 ]] || stop "pacman did not install it"
echo "installed. The running session is unchanged. Log out and in when you have saved your work"
