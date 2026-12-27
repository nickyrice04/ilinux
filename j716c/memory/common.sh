# Shared by apply.sh, check.sh and undo.sh.
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
STATE=/var/lib/eyelinux-memory
LIB=/usr/local/lib/eyelinux/libhyprshm.so
PKG=$HERE/files/earlyoom-1.9.0-1-aarch64.pkg.tar.xz
PKGSUM=b93b05862246d56469b7e725514a07e748c8056f799a53c0979ca6e96b63de5d
STOP="system/earlyoom.service.d user.conf.d user/wayland-wm@hyprland.desktop.service.d/50-eyelinux-memory.conf"
GUARD="user/wayland-wm@hyprland.desktop.service.d/51-eyelinux-guard.conf"
SIZES="system/eyelinux-shm.service system/tmp.mount.d"
die() { echo "STOP: $*" >&2; exit 1; }
sizepct() { awk -v m="$1" '$5==m{s=$NF} END{if(match(s,/size=[0-9]+k/))print substr(s,RSTART+5,RLENGTH-6);else print 0}' /proc/self/mountinfo; }
memkb() { awk '/^MemTotal/{print $2}' /proc/meminfo; }
desktop_uid() { for d in /run/user/*/hypr; do [ -d "$d" ] && stat -c %u "$d" && return; done; echo "${SUDO_UID:-1000}"; }
as_user() { local u; u=$(desktop_uid); if [ "$(id -u)" = "$u" ]; then XDG_RUNTIME_DIR=/run/user/$u "$@"; else setpriv --reuid="$u" --regid="$(id -g "$u")" --init-groups env XDG_RUNTIME_DIR="/run/user/$u" "$@"; fi; }
guard_live() { local p; p=$(pgrep -xo Hyprland) && grep -q libhyprshm "/proc/$p/maps" 2>/dev/null; }
