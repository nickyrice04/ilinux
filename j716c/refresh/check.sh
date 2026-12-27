#!/bin/bash
# Read-only, no root. 0 = the graphics packages are consistent, 1 = something needs attention.
set -uo pipefail; . "$(dirname "$0")/lib.sh"; bad=0
say() { printf '%-9s %s\n' "$1" "$2"; [ "$1" = PROBLEM ] && bad=1; return 0; }
s=$(state); case $s in old) say ok "original driver set (Mesa 26.3, December 2)";; new) say ok "Mesa 27 set (December 23)";; *) say PROBLEM "mixed or unknown set: $(installed)";; esac
for l in "$T"/usr/lib/libvulkan_asahi.so "$T"/usr/lib/libvulkan_aurora.so "$T"/usr/lib/libgallium-2[67]*.so; do
  [ -e "$l" ] || continue
  m=$(LD_LIBRARY_PATH=${T:+$T/usr/lib} ldd "$l" 2>/dev/null | awk '/not found/{print $1}' | sort -u | tr '\n' ' ')
  [ -z "$m" ] && say ok "${l##*/} finds its libraries" || say PROBLEM "${l##*/} cannot load, missing: $m"
done
[ -e "$T/usr/lib/libdisplay-info.so.3" ] && say ok "Hyprland's display library is present" || say PROBLEM "libdisplay-info.so.3 is missing; Hyprland would not start"
pins "$PIN_OLD" 2>/dev/null && say ok "rollback packages match their pins" || say PROBLEM "rollback packages missing or changed"
pins "$PIN_NEW" 2>/dev/null && say ok "Mesa 27 packages match their pins" || say note "Mesa 27 packages missing or changed; apply.sh would refuse"
frozen && say note "package freeze is on, so apply.sh and undo.sh would stop"
if [ -z "$T" ]; then
  say note "running kernel $(uname -r)"
  h=$(for p in $(pgrep -u "$(id -u)" 2>/dev/null); do grep -qE 'lib(gallium|vulkan_a).*\(deleted\)' /proc/$p/maps 2>/dev/null && cat /proc/$p/comm; done | sort -u | tr '\n' ' ')
  [ -n "$h" ] && say note "still using a replaced driver until logout: $h"
fi
exit $bad
