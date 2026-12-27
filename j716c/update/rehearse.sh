#!/bin/bash
# Update the private copy @next, never the running system: no network, no devices, no live home. Packages were fetched and checked beforehand into work/.
# sudo ./rehearse.sh prepare | update | ours | steps
set -euo pipefail
W=/home/omarchy/Projects/eyelinux/summit/rollout/update/work; R=/run/eyelinux/top/@next; FP=A33623FB30665BEFAA0FFB6DE35EC749219B20F7
[ $EUID = 0 ] || { echo "needs sudo"; exit 1; }
[ "$(btrfs subvolume show $R | head -1)" = @next ] && [ "$(stat -c %d:%i $R)" != "$(stat -c %d:%i /)" ] || { echo "the copy is not there"; exit 1; }
[ -z "$(find $R/home -mindepth 2 -print -quit)" ] || { echo "the copy's home is not empty"; exit 1; }
box() { systemd-nspawn -q -D $R --private-network --register=no --link-journal=no --resolv-conf=off --timezone=off --bind-ro=$W/cache:/mnt/cache --setenv=OMARCHY_ALLOW_DIRECT_PACMAN=1 --setenv=LANG=C.UTF-8 --pipe "$@" < /dev/null; }
case ${1:-} in
prepare)
  # Touch ID storage may only ever go forward: the copy gets no driver and no storage files (README).
  rm -f $R/etc/ilinux/touchid-on $R/var/lib/aurora-sep-*.bin
  mkdir -p $R/etc/pacman.d/hooks-off; for h in 00-ilinux-j716c-packages 01-ilinux-j716c-paths; do [ ! -e $R/etc/pacman.d/hooks/$h.hook ] || mv $R/etc/pacman.d/hooks/$h.hook $R/etc/pacman.d/hooks-off/; done
  [ -e $R/etc/pacman.conf.before ] || cp -p $R/etc/pacman.conf $R/etc/pacman.conf.before; install -m 644 $W/next.conf $R/etc/pacman.conf
  install -m 644 $W/dbn/sync/* $R/var/lib/pacman/sync/
  gpg --homedir $W/gpg --export $FP > $R/root/aurora.gpg
  box bash -c "pacman-key --add /root/aurora.gpg && pacman-key --lsign-key $FP && pacman-key --list-keys $FP"; rm $R/root/aurora.gpg;;
update)
  [ ! -e $R/etc/ilinux/touchid-on ] && [ ! -e $R/var/lib/aurora-sep-host-state.bin ] || { echo "run prepare first"; exit 1; }
  box bash -c "mkdir -p /run/lock; pacman -Su --noconfirm --disable-sandbox --cachedir /mnt/cache" 2>&1 | tee $W/rehearse.log | grep -aE "error|warning|fail|ERROR|Errno|removing|hooks" ; echo "pacman exit ${PIPESTATUS[0]}";;
ours)
  # The desktop's service has a new name. Our two protections (memory/) must follow it, or they silently stop.
  d=$R/etc/systemd/user; mkdir -p $d/omarchy-hyprland.service.d; cp -p $d/wayland-wm@hyprland.desktop.service.d/5[01]-eyelinux-*.conf $d/omarchy-hyprland.service.d/; ls $d/omarchy-hyprland.service.d
  # Off today: the saved tuning stays in use, nothing is fetched or switched at startup.
  systemctl --root=$R disable aurora-speaker-upgrade.service 2>&1 | tail -1
  # eyelinux-ffmpeg-apr was built against this library; the update brings a newer one that it cannot use.
  install -Dm755 $(readlink -f /usr/lib/libx265.so.217) $R/usr/local/lib/eyelinux/compat/libx265.so.217; echo /usr/local/lib/eyelinux/compat > $R/etc/ld.so.conf.d/eyelinux-compat.conf; ldconfig -r $R
  # This Mac starts through its own chain and has no boot image to rebuild; the login step asks for this marker instead.
  [ -e $R/usr/bin/mkinitcpio ] || install -Dm644 /dev/null $R/var/lib/omarchy/migrations/1795834060;;
steps)
  python3 -I $W/../keep/apply.py $W/home $R --check || { echo "apply the keep-list to the test home first"; exit 1; }
  box --bind-ro=$W/cache:/var/cache/pacman/pkg --bind=$W/home:/home/omarchy --user=omarchy --setenv=HOME=/home/omarchy --setenv=OMARCHY_PATH=/usr/share/omarchy --setenv=OMARCHY_UPDATE_PACMAN=1 --setenv=PATH=/usr/share/omarchy/bin:/usr/bin bash -c 'cd; echo "$(omarchy-migrate --pending | wc -l) pending"; timeout 240 omarchy-migrate; echo "exit $?"; echo "still pending: $(omarchy-migrate --pending | tr "\n" " ")"' 2>&1 | tee $W/steps.log;;
*) echo "prepare | update | ours | steps"; exit 1;; esac
