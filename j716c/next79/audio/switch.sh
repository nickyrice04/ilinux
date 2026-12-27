#!/bin/bash
# The twelve audio packages that belong to kernel 79, in one step, and the way back. For the coordinator, needs sudo. NOT for the first start of 79:
# speakers work there with today's packages, only the built-in microphone is missing. Untested on this Mac: play sound and record on 58 first.
#   switch.sh check | new | old
set -euo pipefail; here=$(dirname "$(readlink -f "$0")"); D=$here/../dl; S=$here/state
files() { while read -r n; do ls "$D/$1/$n"-[0-9]*.tar.xz; done < "$here/list.txt"; }
have() { for f in $(files "$1"); do bsdtar -xOf "$f" .PKGINFO | awk '/^pkgname = /{n=$3} /^pkgver = /{v=$3} END{print n, v}'; done | sort; }
is() { [ "$(have "$1")" = "$(pacman -Q $(cat "$here/list.txt") | sort)" ]; }
case ${1:-check} in
  check) "$here/verify.sh"; if is audio58; then echo "installed: the set for 58"; elif is audio79; then echo "installed: the set for 79"; else echo "CHECK   a mixed set is installed"; exit 1; fi;;
  new) "$here/verify.sh"; is audio58 || { echo "the installed set is not the expected one"; exit 1; }
    mkdir -p "$S"; sudo tar -C / -czf "$S/speaker-files.tar.gz" etc/speakerguardd var/lib/speakerguardd; pacman -Q > "$S/packages-before.txt"
    sudo pacman -U --noconfirm $(files audio79); is audio79; echo "Restart, then test sound and microphone.";;
  old) "$here/verify.sh"; sudo pacman -U --noconfirm $(files audio58); is audio58; [ ! -e "$S/speaker-files.tar.gz" ] || sudo tar -C / -xzf "$S/speaker-files.tar.gz"; echo "Back. Restart.";;
  *) sed -n 2,5p "$0"; exit 2;;
esac
