#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$HOME/eyelinux"
out=$PWD/build/night/pace
b=$PWD/benchmarks/match
v=$PWD/build/match/submit/vulkan
python3 -I -B "$here/prepare.py"
for type in group recorded; do
  mkdir -p "$out/$type"
  flag=0
  if [[ $type == recorded ]]; then flag=1; fi
  cc -std=c11 -O3 -Wall -Wextra -Werror -pthread -fno-loop-interchange -DCACHE_GROUP="$flag" \
      -I"$here" -I"$b" -I"$v" -I"$v/include" -I"$PWD/build/match/submit/include" \
      "$out/group.c" -lvulkan -o "$out/$type/pace"
done
sha256sum "$out"/{group,recorded,ordered}/pace "$here"/queue.h "$out/group.c" > "$out/groups.sha256"
