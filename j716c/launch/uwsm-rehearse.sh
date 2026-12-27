#!/bin/bash
# Install, check, upgrade and roll back the uwsm packages with real pacman in a throwaway root. Needs no root. usage: uwsm-rehearse.sh
set -eu; D=$(dirname "$(readlink -f "$0")"); R=$D/scratch/root; B=$D/uwsm-package
rm -rf "$R"; mkdir -p "$R"/var/{lib/pacman/local,cache/pacman/pkg,log} "$R"/etc "$R"/tmp; printf '[options]\nArchitecture = auto\nLocalFileSigLevel = Optional\n' > "$R/etc/pacman.conf"
for p in uwsm bash python python-pyxdg python-dbus omarchy-dev; do cp -r /var/lib/pacman/local/$p-[0-9]* "$R/var/lib/pacman/local/"; done   # the real package records, so dependencies are checked
cp /var/lib/pacman/local/ALPM_DB_VERSION "$R/var/lib/pacman/local/"
P() { bwrap --unshare-user --uid 0 --gid 0 --dev-bind / / --unshare-net -- fakeroot -- pacman --root "$R" --dbpath "$R/var/lib/pacman" --config "$R/etc/pacman.conf" --cachedir "$R/var/cache/pacman/pkg" --logfile "$R/var/log/pacman.log" --hookdir "$R/etc" --noconfirm --disable-sandbox "$@" 2>&1 | grep -vE '^$|^loading|^checking|^resolving|^looking|warning: could not get file' ; }
list() { (cd "$R" && find usr -type f -exec sha256sum {} + | sort -k2); }
sums() { P -Qkk uwsm | tail -1; P -Q uwsm; }
bsdtar -xpf "$B/uwsm-0.27.1-1-any.pkg.tar.gz" -C "$R" --exclude .PKGINFO --exclude .MTREE; list > "$R/tmp/0"; echo "0 as installed today"; sums
echo "1 install proposed"; P -U "$B/uwsm-0.27.1-1.1-any.pkg.tar.gz" | tail -2; sums; list > "$R/tmp/1"; diff "$R/tmp/0" "$R/tmp/1" | grep -c '^[<>]' | sed 's/$/ lines differ/'
echo "2 roll back"; P -U "$B/uwsm-0.27.1-1-any.pkg.tar.gz" | tail -2; sums; list > "$R/tmp/2"; cmp "$R/tmp/0" "$R/tmp/2" && echo "   identical to the start"
echo "3 install proposed, then the update waiting on the mirror"; P -U "$B/uwsm-0.27.1-1.1-any.pkg.tar.gz" >/dev/null; P -U "$B"/next/uwsm-0.27.3-1-any.pkg.tar.xz | tail -2; sums
echo "   compiled files left: $(find "$R/usr/share/uwsm" -name '*.pyc' | wc -l), sleep 1 in client: $(grep -c 'sleep 1' "$R/usr/bin/uwsm-app")"
echo "4 rollback with stock while 0.27.3 is installed"; P -U "$B/uwsm-0.27.1-1-any.pkg.tar.gz" | tail -2; sums
echo "5 the scripts themselves, on the same throwaway root"
cat > "$R/tmp/act" <<X
#!/bin/bash
# run one command of apply.sh or undo.sh against the throwaway root
c=\$1; shift
case \$c in pacman) exec bwrap --unshare-user --uid 0 --gid 0 --dev-bind / / --unshare-net -- fakeroot -- pacman --root "$R" --dbpath "$R/var/lib/pacman" --config "$R/etc/pacman.conf" --cachedir "$R/var/cache/pacman/pkg" --logfile "$R/var/log/pacman.log" --hookdir "$R/etc" --disable-sandbox "\$@" ;;
*) a=(); for x in "\$@"; do [[ \$x == /var/lib/eyelinux-uwsm* ]] && x="$R\$x"; a+=("\$x"); done; exec "\$c" "\${a[@]}" ;; esac
X
chmod +x "$R/tmp/act"; export REHEARSE="$R/tmp/act"
"$B/apply.sh" 2>&1 | tail -1; "$B/apply.sh" | tail -1; "$B/check.sh" | head -2; ls "$R/var/lib/eyelinux-uwsm"; "$B/undo.sh" 2>&1 | tail -2; list > "$R/tmp/3"; cmp "$R/tmp/0" "$R/tmp/3" && echo "   identical to the start"
P -U "$B"/next/uwsm-0.27.3-1-any.pkg.tar.xz >/dev/null; "$B/apply.sh" 2>&1 | tail -1
rm -rf "$R"
