#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
dir="$HOME/eyelinux/build/night/cadence"
b="$HOME/eyelinux/benchmarks/match"
v="$HOME/eyelinux/build/match/submit/vulkan"
mkdir -p "$dir"
test "$(git hash-object wlr-layer-shell-unstable-v1.xml)" = d62fd51e90d18247a5b8097395c3291b7099a380
make_protocol() {
    wayland-scanner client-header "$1" "$dir/$2.h"
    wayland-scanner private-code "$1" "$dir/$2.c"
}
stable=/usr/share/wayland-protocols/stable
make_protocol "$stable/xdg-shell/xdg-shell.xml" xdg
make_protocol wlr-layer-shell-unstable-v1.xml layer
make_protocol "$stable/presentation-time/presentation-time.xml" timing
if [[ "$*" == --protocols ]]; then exit 0; fi
cc -std=c11 -O3 -Wall -Wextra -Werror -pthread -I"$b" -I"$dir" -I"$v" -I"$v/include" \
     -I"$HOME/eyelinux/build/match/submit/include" probe.c "$dir"/{timing,layer,xdg}.c \
     -lwayland-client -lvulkan -o "$dir/client"
"$dir/client" --capabilities
