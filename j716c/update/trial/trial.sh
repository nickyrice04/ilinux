#!/bin/bash
# The one-time start of the updated system. sudo ./trial.sh home | arm | disarm | status | clean
# home    fresh private snapshot of the home folder (@home-next) with the keep-list and the update's own steps applied
# arm     the next start, and only that one, goes into the updated copy   (asks nothing; run it only with the owner's yes)
# disarm  take that back.   clean  remove the trial files from today's system and delete the home snapshot
set -euo pipefail; D=$(dirname "$(readlink -f "$0")"); U=$(dirname "$D"); T=/run/eyelinux/top; N=$T/@next; HN=$T/${HOME_NAME:-@home-next}; S=/var/lib/eyelinux-trial; ME=omarchy
[ $EUID = 0 ] || { echo "needs sudo"; exit 1; }; die() { echo "STOP: $*" >&2; exit 1; }
[ "${1:-status}" = status ] || [ "$(findmnt -no FSROOT /)" = /@ ] || die "run this from today's system, not from the trial"
mountpoint -q $T || { mkdir -p $T; mount -o subvolid=5 "$(findmnt -no SOURCE / | sed 's/\[.*//')" $T; }
ready() { # everything the switch itself checks, and more, before arming
  [ -x $N/usr/lib/systemd/systemd ] || die "no updated copy"; [ -e $N/etc/eyelinux-trial ] || die "trial files are not in the copy"
  [ -z "$(ls $N/var/lib/aurora-sep-*.bin 2>/dev/null)" ] && [ ! -e $N/etc/ilinux/touchid-on ] || die "Touch ID must be off in the copy"
  grep -q 'subvol=@next ' $N/etc/fstab && grep -q "subvol=@home-next " $N/etc/fstab && ! grep -qE 'subvol=@home |subvol=@ |/boot' $N/etc/fstab || die "mount table of the copy"
  [ -d $T/@home-next/$ME/.config/hypr ] && [ -e $T/@home-next/$ME/.local/state/eyelinux-same/marked.json ] || die "home snapshot is missing: ./trial.sh home"
  [ "$(readlink $N/etc/systemd/system-generators/systemd-gpt-auto-generator)" = /dev/null ] || die "the copy would offer the startup partition"
  [ -d "$N/usr/lib/modules/$(uname -r)" ] || die "the copy has no drivers for this kernel"; diff -rq "/usr/lib/modules/$(uname -r)" "$N/usr/lib/modules/$(uname -r)" >/dev/null || die "drivers differ"
  cmp -s $D/today/start /usr/local/lib/eyelinux-trial/start && cmp -s $D/today/eyelinux-trial.service /etc/systemd/system/eyelinux-trial.service || die "trial files are not installed"
  systemd-analyze verify /etc/systemd/system/eyelinux-trial.service 2>&1 | grep -i trial && die "service file" || true; }
case ${1:-status} in
  home) rm -f $S/once   # never leave a start armed with a half-made home
    [ "$HN" != $T/@home ] || die "never the real home"; [ -d $HN ] && btrfs -q subvolume delete $HN; btrfs -q subvolume snapshot $T/@home $HN
    runuser -u $ME -- python3 -I $U/keep/apply.py $HN/$ME $N
    systemd-nspawn -q -D $N --private-network --register=no --link-journal=no --resolv-conf=off --timezone=off --pipe --user=$ME --bind-ro=$U/work/cache:/var/cache/pacman/pkg --bind=$HN/$ME:/home/$ME \
      --setenv=LANG=C.UTF-8 --setenv=OMARCHY_ALLOW_DIRECT_PACMAN=1 --setenv=OMARCHY_UPDATE_PACMAN=1 --setenv=OMARCHY_PATH=/usr/share/omarchy --setenv=HOME=/home/$ME --setenv=PATH=/usr/share/omarchy/bin:/usr/bin \
      bash -c 'cd; timeout 240 omarchy-migrate; e=$?; p=$(omarchy-migrate --pending | wc -l); echo "exit $e, still pending $p"; [ $e = 0 ] && [ $p = 0 ]' < /dev/null > $U/work/trial-home.log 2>&1 && tail -1 $U/work/trial-home.log || { tail -5 $U/work/trial-home.log; die "a step failed, see work/trial-home.log"; }
    runuser -u $ME -- python3 -I $U/keep/apply.py $HN/$ME $N --check ;;
  arm) $D/fit.sh next $N; $D/fit.sh today /; dev=$(sed -n 's/^\(PARTUUID=[^ ]*\) \/ .*/\1/p' /etc/fstab)
    printf '%s / btrfs rw,noatime,compress=zstd,subvol=@next 0 0\n%s /home btrfs rw,noatime,compress=zstd,subvol=@home-next 0 0\n' "$dev" "$dev" > $N/etc/fstab
    ready; systemctl daemon-reload; echo "subvol @next" > $S/source; rm -f $S/last; : > $S/once; sync; echo "ARMED: the next start opens the updated copy, once. ./trial.sh disarm takes it back." ;;
  disarm) rm -f $S/once; sync; echo "not armed: the next start is today's system" ;;
  status) [ -e $S/once ] && echo "ARMED for the next start" || echo "not armed"; [ ! -e $S/last ] || echo "last time: $(cat $S/last)"; echo "running now: $(findmnt -no FSROOT /)"; echo "trial result: $(cat $N/var/lib/eyelinux-trial-result 2>/dev/null || echo none)" ;;
  clean) $D/fit.sh out /; systemctl daemon-reload; [ -d $T/@home-next ] && btrfs -q subvolume delete $T/@home-next; echo "trial files removed from today's system, home snapshot deleted" ;;
  *) sed -n 2,5p "$0"; exit 2 ;;
esac
