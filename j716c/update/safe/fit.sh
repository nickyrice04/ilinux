#!/bin/bash
# fit.sh in|out FOLDER : put the update safety net into a system folder ("/" for the running one), or take it out. The copies on the drive stay.
set -euo pipefail; D=$(dirname "$(readlink -f "$0")")/files; R=${2%/}; S=$R/etc/systemd/system; P=$R/etc/pacman.d/hooks
case $1 in
  in) install -Dm755 $D/eyelinux-update $R/usr/local/bin/eyelinux-update; install -Dm644 $D/facts.py $R/usr/local/lib/eyelinux-update/facts.py; install -Dm644 -t $P $D/*.hook; install -Dm644 -t $S $D/*.service
    mkdir -p $S/sysinit.target.wants; for u in early watch; do ln -sf ../eyelinux-update-$u.service $S/sysinit.target.wants/; done; mkdir -p $S/multi-user.target.wants; ln -sf ../eyelinux-update-clean.service $S/multi-user.target.wants/; install -d -m 755 $R/var/lib/eyelinux-update ;;
  out) rm -f $R/usr/local/bin/eyelinux-update $R/usr/local/lib/eyelinux-update/facts.py $P/{zz-eyelinux-before,zz-eyelinux-done,00-eyelinux-startup}.hook $S/eyelinux-update-{early,watch,clean}.service $S/multi-user.target.wants/eyelinux-update-clean.service $S/sysinit.target.wants/eyelinux-update-*.service; rmdir $R/usr/local/lib/eyelinux-update 2>/dev/null || true ;;
esac
