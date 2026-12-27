#!/bin/bash
# Install, repeat, damage and undo on a copy of the relevant folders. No root, nothing live is touched.
set -u; cd "$(dirname "$(readlink -f "$0")")"; T=$PWD/out/tree; R=7.3.0-1-58-ARCH; n=0; bad=0
fresh() { rm -rf "$T"; mkdir -p "$T/usr/lib/modules/$R/kernel/drivers/hid" "$T/usr/local/lib" "$T/etc"; cp -a /etc/modprobe.d "$T/etc/"; ln -s usr/lib "$T/lib"
  cp /usr/lib/modules/$R/modules.* "$T/usr/lib/modules/$R/"; cp /usr/lib/modules/$R/kernel/drivers/hid/hid-{magicmouse,apple-mtp-haptic}.ko "$T/usr/lib/modules/$R/kernel/drivers/hid/"; }
state() { (cd "$T" && find . -printf '%y %m %p\n' | sort; find . -type f -exec sha256sum {} + | sort) | sha256sum; }
t() { local want=$1 label=$2; shift 2; TREE=$T "$@" > out/rehearse.txt 2>&1; local rc=$?; n=$((n+1)); [ $rc = $want ] && { echo "ok      $label"; [ $want = 0 ] || sed -n "/STOP\\|CHECK\\|off\\|denied/s/^/          /p" out/rehearse.txt | cut -c1-170 | head -3; } || { echo "FAILED  $label (exit $rc)"; cat out/rehearse.txt; bad=1; }; }
same() { n=$((n+1)); [ "$(state)" = "$before" ] && echo "ok      $1" || { echo "FAILED  $1"; bad=1; }; }
N=$T/usr/local/lib/eyelinux-palm/$R/hid-magicmouse.ko; C=$T/etc/modprobe.d/eyelinux-palm.conf
fresh; before=$(state)
t 1 "check says off before install" ../check.sh
t 0 "undo with nothing installed" ../undo.sh;           same "tree unchanged"
t 0 "install" ../apply.sh; t 0 "install again" ../apply.sh; t 0 "check" ../check.sh
t 0 "undo" ../undo.sh;                                  same "tree exactly as before"
t 0 "undo again" ../undo.sh;                            same "tree exactly as before"
t 0 "install" ../apply.sh; rm "$N"; t 1 "check notices a missing driver file" ../check.sh; t 0 "install repairs it" ../apply.sh
rm "$C"; t 1 "check notices a missing rule" ../check.sh; t 0 "undo from half" ../undo.sh; same "tree exactly as before"
t 0 "install" ../apply.sh; echo x >> "$N"; t 1 "install refuses a changed file" ../apply.sh; t 1 "undo refuses a changed file" ../undo.sh
fresh; echo "blacklist x" > "$C"; t 1 "install refuses a foreign rule" ../apply.sh
fresh; echo "install hid_magicmouse /bin/true" > "$T/etc/modprobe.d/other.conf"; t 1 "install refuses when another rule exists" ../apply.sh
fresh; echo x >> "$T/usr/lib/modules/$R/kernel/drivers/hid/hid-magicmouse.ko"; t 1 "install refuses another original" ../apply.sh
fresh; before=$(state); chmod 555 "$T/etc/modprobe.d"; t 1 "install fails half way" ../apply.sh; chmod 755 "$T/etc/modprobe.d"; same "and puts everything back"
rm -rf "$T" out/rehearse.txt; echo "$n checks"; exit $bad
