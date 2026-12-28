#!/bin/bash
# Makes our own kernel the usual one, with 58 as the way back that needs nobody (choice.py explains how).
#   ./apply.sh install   program, command and service. The next start stays what it is
#   ./apply.sh new       WRITES TO THE BOOT PARTITION (six bytes of the marker): our own kernel from the next start on, and at every start after a good one
#   ./apply.sh check     is everything as in this folder, and are both kernels complete?
#   ./apply.sh undo      58 from the next start on, then everything of "install" away again. Both kernels stay on the drive
set -euo pipefail; cd "$(dirname "$(readlink -f "$0")")"; D=/usr/local/lib/eyelinux/kernel; PLAN=../kt/plans/4f5632d51068-guarded-sep.json
files() { echo "choice.py $D/choice.py 755"; echo "$PLAN $D/plan.json 644"; echo "../kt/ktrial.py $D/ktrial.py 644"; for f in ../kt/ktrial/*.py; do echo "$f $D/ktrial/${f##*/} 644"; done
  echo "eyelinux-kernel /usr/local/bin/eyelinux-kernel 755"; echo "eyelinux-kernel.service /etc/systemd/system/eyelinux-kernel.service 644"; }
case ${1:-} in
  install) sudo install -d -m 755 $D $D/ktrial; files | while read -r s t m; do sudo install -m "$m" -o root -g root "$s" "$t" < /dev/null; done
    sudo systemctl daemon-reload; sudo systemctl enable --quiet eyelinux-kernel.service; ./apply.sh check;;
  new) sudo eyelinux-kernel new;;
  check) bad=0; while read -r s t m; do sudo cmp -s "$s" "$t" || { echo "CHANGED OR MISSING: $t"; bad=1; }; done < <(files); [ "$(sudo find $D -name '*.py' | wc -l)" = "$(files | grep -c '\.py ')" ] || { echo "extra files in $D"; bad=1; }
    systemctl is-enabled --quiet eyelinux-kernel.service || { echo "the service is not enabled"; bad=1; }; [ $bad = 1 ] || echo "installed as in this folder"; sudo eyelinux-kernel || bad=1; exit $bad;;
  undo) sudo eyelinux-kernel old; sudo systemctl disable --quiet eyelinux-kernel.service; files | while read -r s t m; do sudo rm -f "$t" < /dev/null; done; sudo rmdir $D/ktrial $D; sudo rm -f /var/lib/eyelinux-kernel/{want,fails}; sudo rmdir /var/lib/eyelinux-kernel; sudo systemctl daemon-reload; echo "gone. The next start is kernel 58";;
  *) sed -n 2,6p "$0"; exit 2;;
esac
