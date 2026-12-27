#!/bin/bash
# sudo ./apply.sh [stop] [guard] [sizes]     no argument: all three, in this order
#   stop    live at once      a runaway program is stopped alone, before the Mac runs out of memory (installs earlyoom, 69 KB)
#   guard   at the next login Hyprland survives a full /dev/shm
#   sizes   /tmp at once, /dev/shm at the next boot: files in memory can fill less of it
# Adds files only; refuses if one exists with other content or if the system is not as expected.
set -euo pipefail
. "$(dirname "$0")/common.sh"
[ "$(id -u)" = 0 ] || die "run with sudo"
stages=${*:-stop guard sizes}
for s in $stages; do case $s in stop|guard|sizes) ;; *) die "unknown stage $s";; esac; done

same() { # source destination: true if we installed it already, false if it is free, stop if it is someone else's
  [ -e "$2" ] || [ -L "$2" ] || return 1
  [ "$(sha256sum < "$2" | cut -c1-64)" = "$(sha256sum < "$1" | cut -c1-64)" ] || die "$2 exists with other content"
  grep -qF " $2" "$STATE/files" 2>/dev/null || die "$2 is already there but was not installed by this script"
}
put() { # source destination mode
  if same "$1" "$2"; then return 0; fi
  local sum; sum=$(sha256sum < "$1" | cut -c1-64)
  local d; d=$(dirname "$2"); local made=""; while [ ! -d "$d" ]; do made="$d $made"; d=$(dirname "$d"); done
  for d in $made; do install -d -m 755 "$d"; echo "dir $d" >> "$STATE/files"; done
  echo "$sum $2" >> "$STATE/files"; install -m "$3" "$1" "$2"
}
each() { local p f; for p in $2; do for f in "$HERE/files/etc/systemd/$p" "$HERE/files/etc/systemd/$p"/*; do if [ -f "$f" ]; then $1 "$f" "/etc/systemd/$p${f#"$HERE/files/etc/systemd/$p"}" 644 || [ "$1" = same ]; fi; done; done; }
tree() { each put "$1"; }
note() { grep -q "^$1=" "$STATE/before" || echo "$1=$2" >> "$STATE/before"; }
staged() { grep -qx "$1" "$STATE/stages" 2>/dev/null; }

# Look before changing anything.
[ "$(wc -l < /proc/swaps)" = 1 ] || die "swap is in use. This was tested without swap, and makes less sense with it"
[ "$(systemctl show tmp.mount -p Options --value)" ] || die "/tmp is not the expected tmpfs mount"
asked() { case " $stages " in *" $1 "*) ! staged "$1" ;; *) false ;; esac; }
if asked stop; then
  [ "$(sha256sum < "$PKG" | cut -c1-64)" = $PKGSUM ] || die "the earlyoom package is not the one that was tested"
  ! systemctl -q is-active earlyoom.service && ! systemctl -q is-enabled earlyoom.service 2> /dev/null || die "earlyoom is already in use with other settings"
fi
if asked sizes; then
  case " $stages " in *" guard "*) ;; *) staged guard || die "sizes needs the guard stage first";; esac
  half=$(( $(memkb) / 2 )); for m in /dev/shm:12 /tmp:25; do k=$(sizepct "${m%:*}"); [ "$k" = 0 ] || [ $(( (k > half ? k - half : half - k) * 50 )) -lt "$half" ] || die "${m%:*} is not at its usual size of half of RAM"
    u=$(df --output=used -k "${m%:*}" | tail -1 | tr -dc 0-9); [ $((u * 200 / $(memkb))) -lt "${m#*:}" ] || die "${m%:*} holds $((u / 1048576)) GiB, too much to lower its limit. Empty it first"; done
fi
for s in $stages; do case $s in stop) each same "$STOP";; guard) each same "$GUARD"; [ ! -e $LIB ] || staged guard || die "$LIB already exists";; sizes) each same "$SIZES";; esac; done

install -d -m 755 "$STATE"; touch "$STATE/files" "$STATE/before" "$STATE/stages"
for s in $stages; do case $s in
stop)
  if ! pacman -Q earlyoom > /dev/null 2>&1; then pacman -U --noconfirm --needed "$PKG" > /dev/null; note earlyoom installed; fi
  tree "$STOP"; systemctl daemon-reload; as_user systemctl --user daemon-reload; systemctl -q enable earlyoom.service; systemctl restart earlyoom.service ;;
guard)
  so=$(mktemp); gcc -O2 -Wall -fPIC -shared -Wl,-z,relro,-z,now -Wl,--build-id=none -Wl,-soname,libhyprshm.so -o "$so" "$HERE/shim/hyprshm.c"
  # The session must start with it before it is made part of the session.
  # Asked as the desktop user: without that user's XDG_RUNTIME_DIR, Hyprland aborts even for --version.
  # sudo sets the core limit to 0, and only root can raise it to 1 (1 = no crash report), so set it before changing user.
  chmod 644 "$so"; ( prlimit --pid "$BASHPID" --core=1; as_user env LD_PRELOAD="$so" /usr/bin/Hyprland --version ) > /dev/null 2> "$so.err" && [ ! -s "$so.err" ] || die "the guard does not load: $(head -1 "$so.err")"
  if staged guard && [ -e "$LIB" ]; then :; else put "$so" "$LIB" 755; fi; rm -f "$so" "$so.err"
  tree "$GUARD"; as_user systemctl --user daemon-reload ;;
sizes)
  note shm "$(sizepct /dev/shm)"; note tmp "$(sizepct /tmp)"
  tree "$SIZES"; systemctl daemon-reload; mount -o remount,size=25% /tmp; systemctl -q enable eyelinux-shm.service
  # Lowering /dev/shm is only safe once the running Hyprland no longer depends on it.
  if guard_live || ! pgrep -x Hyprland > /dev/null; then systemctl restart eyelinux-shm.service; fi ;;
esac; staged "$s" || echo "$s" >> "$STATE/stages"; echo "applied: $s"; done
"$HERE/check.sh" || true
