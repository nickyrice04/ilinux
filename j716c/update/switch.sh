#!/bin/bash
# switch.sh go : make the updated copy (@next) the system the Mac starts. Today's system stays complete as @before-<time>, "eyelinux-update back" returns to it.
# TOPDIR=folder rehearses it on another set of @, @next and @home (safe/switch-lab.sh). Only with the owner's yes.
set -euo pipefail; D=$(dirname "$(readlink -f "$0")"); T=${TOPDIR:-/run/eyelinux/top}; N=$T/@next; ME=omarchy; HM=$T/@home/$ME; s=$(date +%Y%m%d-%H%M%S); V=$N/var/lib/eyelinux-update
die() { echo "STOP: $*. The Mac still starts today's system. (Settings already prepared for the new version have no effect on it; run this again to go on.)" >&2; exit 1; }; set -E; trap 'die "unexpected problem in line $LINENO"' ERR; [ $EUID = 0 ] && [ "${1:-}" = go ] || { sed -n 2,3p "$0"; exit 2; }
if [ -z "${TOPDIR:-}" ]; then [ "$(findmnt -no FSROOT /)" = /@ ] || die "not running today's system"; mountpoint -q $T || { mkdir -p $T; mount -o subvolid=5 "$(findmnt -no SOURCE / | sed 's/\[.*//')" $T; }; fi
[ -x $N/usr/lib/systemd/systemd ] && [ -d $HM/.config/hypr ] || die "no updated copy"; [ ! -e $T/@/var/lib/pacman/db.lck ] && [ ! -e $N/var/lib/pacman/db.lck ] || die "a package change is running"
[ ! -e $T/@/var/lib/eyelinux-trial/once ] || die "a trial start is still armed"; diff -rq "$T/@/usr/lib/modules/$(uname -r)" "$N/usr/lib/modules/$(uname -r)" >/dev/null || die "the drivers differ"
[ -z "$(ls $N/var/lib/aurora-sep-*.bin 2>/dev/null)" ] && [ ! -e $N/etc/ilinux/touchid-on ] || die "Touch ID must be off in the copy"; systemd-nspawn -q -D $N --register=no --pipe /usr/bin/pacman -Dk </dev/null >/dev/null 2>&1 || die "the copy's packages do not fit together"
# 1 the copy becomes a normal system: no trial parts, today's mount table and radio pairings, the update safety net
$D/trial/fit.sh out $T/@; $D/trial/fit.sh out $N; rm -f $N/var/lib/eyelinux-trial-* $N/var/log/eyelinux-trial.log; $D/safe/fit.sh in $N
cp -a $T/@/etc/fstab $N/etc/fstab; for p in var/lib/bluetooth etc/NetworkManager/system-connections; do rsync -a --delete $T/@/$p/ $N/$p/; done
printf '%s\n' "# Touch ID stays off until its saved state is moved here from the old system, in one step at a start (eyelinux-update, fetch-touchid)." "blacklist apple_sep" "install apple_sep /usr/bin/false" > $N/etc/modprobe.d/00-eyelinux-touchid.conf
# 2 a copy of the home folder as it is now, then the owner's keep-list and the update's own steps
o=$(ls -d $T/@home-before-* 2>/dev/null | tail -1 || true); if [ -n "$o" ] && [ ! -e "$T/@before-${o##*@home-before-}" ]; then s=${o##*@home-before-}; echo "using the home copy of the last try"; else btrfs -q subvolume snapshot -r $T/@home $T/@home-before-$s; fi
runuser -u $ME -- python3 -I $D/keep/apply.py $HM $N; sed -i 's/^opencode = .*allow_builds.*/opencode = "latest"/' $HM/.config/mise/config.toml
systemd-nspawn -q -D $N --private-network --register=no --link-journal=no --resolv-conf=off --timezone=off --pipe --user=$ME --bind-ro=$D/work/cache:/var/cache/pacman/pkg --bind=$HM:/home/$ME --setenv=LANG=C.UTF-8 --setenv=OMARCHY_ALLOW_DIRECT_PACMAN=1 \
  --setenv=OMARCHY_UPDATE_PACMAN=1 --setenv=OMARCHY_PATH=/usr/share/omarchy --setenv=HOME=/home/$ME --setenv=PATH=/usr/share/omarchy/bin:/usr/bin bash -c 'cd; timeout 240 omarchy-migrate && ! omarchy-migrate --pending' < /dev/null > $D/work/switch-home.log 2>&1 || die "an update step failed, see work/switch-home.log"
runuser -u $ME -- python3 -I $D/keep/apply.py $HM $N --check || die "the keep-list is not complete"
# 3 what to return to, and the watch over the first starts
mkdir -p $V; rm -f $V/*; printf '@before-%s\n@home-before-%s\n' $s $s > $V/keep; echo "@before-$s" > $V/last; echo 1000 > $V/owner; echo done > $V/phase; echo 0 > $V/tries; cp $D/work/facts-today.json $V/facts-before.json; : > $V/watch; chmod 644 $V/*
echo "$(date '+%F %T') switched from Omarchy 4.0 to 4.6, the old system is @before-$s" > $V/log; grep -q 'subvol=@ ' $N/etc/fstab && grep -q 'subvol=@home ' $N/etc/fstab || die "mount table"
# 4 one atomic step
sync; mv --exchange --no-target-directory $T/@ $N || die "the drive refused the swap"; mv --no-target-directory $N $T/@before-$s; sync
echo "DONE: the next start opens $(grep -oP '^VERSION="?\K[^"]+' $T/@/etc/os-release 2>/dev/null || echo 'the updated system') ($(ls $T/@/var/lib/pacman/local | grep '^omarchy-dev')). Today's system is kept as @before-$s."
