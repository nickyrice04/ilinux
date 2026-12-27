#!/bin/bash
# Builds bin/pace: generates the xdg-shell and presentation-time client code with wayland-scanner
# from the installed wayland-protocols, then compiles with the system EGL/GL/Wayland libraries.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
lab=$(cd "$here/../.." && pwd)
gen="$here/gen"
mkdir -p "$gen" "$lab/bin/pace"
proto=/usr/share/wayland-protocols/stable
for p in xdg-shell/xdg-shell presentation-time/presentation-time; do
  n=$(basename "$p")
  wayland-scanner client-header "$proto/$p.xml" "$gen/$n-client-protocol.h"
  wayland-scanner private-code "$proto/$p.xml" "$gen/$n-protocol.c"
done
nice -n 15 cc -std=c11 -O2 -g -Wall -Wextra -I"$gen" -o "$lab/bin/pace/pace.new" "$here/pace.c" \
  "$gen/xdg-shell-protocol.c" "$gen/presentation-time-protocol.c" -lEGL -lOpenGL -lwayland-client -lwayland-egl -lm
mv -f "$lab/bin/pace/pace.new" "$lab/bin/pace/pace"
sha256sum "$lab/bin/pace/pace"
