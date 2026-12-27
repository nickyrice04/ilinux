#!/bin/bash
# Rehearse switch.sh on snapshots of today's @, the copy and the home folder, then start the result (lab.sh up).
set -euo pipefail; D=$(dirname "$(readlink -f "$0")"); T=/run/eyelinux/top; X=$T/lab; [ $EUID = 0 ] || exit 1; $D/lab.sh down; [ ! -d $X ] || $D/lab.sh del; mkdir $X
btrfs -q subvolume snapshot $T/@ $X/@; btrfs -q subvolume snapshot $T/@next $X/@next; btrfs -q subvolume snapshot $T/@home $X/@home; TOPDIR=$X $D/../switch.sh go
: > $X/@/etc/fstab; echo 'omarchy ALL=(ALL) NOPASSWD: ALL' > $X/@/etc/sudoers.d/99-lab; chmod 440 $X/@/etc/sudoers.d/99-lab
