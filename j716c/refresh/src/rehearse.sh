#!/bin/bash
# rehearse.sh: run the real apply.sh, check.sh and undo.sh against a private root holding copies of the installed graphics
# files and package database. Everything outside work/reh is mounted read-only and there is no network.
set -u; cd "$(dirname "$0")/.."; R=$PWD/work/reh; H=$PWD
[ -n "${INSIDE:-}" ] || { rm -rf work/reh; mkdir -p "$R" work/nosig; cp pkg/archives/{mesa,vulkan}-aurora-1_27*.xz work/nosig/; exec bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --bind "$R" "$R" --unshare-net --die-with-parent --setenv INSIDE 1 --setenv EYE_REHEARSE "$R" -- "$0"; }
fresh() { rm -rf "${R:?}"/*; mkdir -p $R/{db,cache,nohooks}; cp -r /var/lib/pacman/local $R/db/
  printf '[options]\nArchitecture = aarch64\nSigLevel = Required DatabaseOptional\nLocalFileSigLevel = Optional\n' > $R/pacman.conf
  pacman -Qlq mesa-aurora vulkan-aurora libdisplay-info vulkan-mesa-implicit-layers | grep -v '/$' | sort -u | tar -C / -cf - --no-recursion -T <(sed 's#^/##' <(pacman -Qlq mesa-aurora vulkan-aurora libdisplay-info vulkan-mesa-implicit-layers | grep -v '/$' | sort -u)) | tar -C $R -xf -; }
tree() { (cd $R; find usr etc -type f -exec sha256sum {} + 2>/dev/null; find usr etc -type l -printf '%l %p\n' 2>/dev/null) | sort -k2; }
q() { grep -vE '^$|^warning: warning given|^warning: directory perm|^(filesystem|underlying)|^\(' ; }
fresh; tree > /tmp/t0; pacman -Q > /tmp/p0; pacman -Qd > /tmp/d0; echo "files before: $(wc -l < /tmp/t0)"
echo '== apply'; ./apply.sh --graphics-anyway 2>&1 | q; echo "rc ${PIPESTATUS[0]}"
echo '== apply again'; ./apply.sh --graphics-anyway; echo "rc $?"
echo '== undo'; ./undo.sh 2>&1 | q; echo "rc ${PIPESTATUS[0]}"
echo '== undo again'; ./undo.sh; echo "rc $?"
tree > /tmp/t1; cmp /tmp/t0 /tmp/t1 && echo 'files after undo: identical'; fakeroot pacman --config $R/pacman.conf --root $R --dbpath $R/db -Q | cmp - /tmp/p0 && fakeroot pacman --config $R/pacman.conf --root $R --dbpath $R/db -Qd | cmp - /tmp/d0 && echo "package list and install reasons after undo: identical"
echo '== the trap: only the two Mesa packages'; fresh
fakeroot pacman --config $R/pacman.conf --root $R --dbpath $R/db --cachedir $R/cache --logfile $R/log --hookdir $R/nohooks -U --noconfirm --ask 4 $H/work/nosig/*.xz >/dev/null 2>&1; echo "pacman rc $?"
fakeroot pacman --config $R/pacman.conf --root $R --dbpath $R/db -Dk; ./check.sh; echo "check rc $?"
