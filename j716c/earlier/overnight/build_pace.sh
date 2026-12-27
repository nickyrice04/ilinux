#!/usr/bin/env bash
# Compare compiler decisions for the exact same verified native workload.
set -euo pipefail
umask 077
cd "$HOME/eyelinux"
. build/night/env
out="$PWD/build/night/pace"
d="$PWD/build/match/submit/vulkan"
mkdir -p "$out"
sha256sum benchmarks/match/pace.c build/match/bin/pace > "$out/baseline.sha256"
gcc --version > "$out/compiler.txt"
build_variant() {
  local variant=$1
  shift
  local bin="$out/$variant/pace"
  mkdir -p "$out/$variant"
  local cc=(cc -std=c11 -O3 -Wall -Wextra -Werror -pthread -I"$d" -I"$d/include" -I"$PWD/build/match/submit/include" "$@" "-fopt-info-vec-all=$bin.vec" "$PWD/benchmarks/match/pace.c" -lvulkan -o "$bin")
  printf '%q ' "${cc[@]}" > "$bin.options"
  "${cc[@]}"
  objdump -d "$bin" | sed -n '/^[[:xdigit:]]\+ <block[.>]/,/^$/p' > "$bin.loop"
  printf '%-20s  ' "$variant"
  awk '$3=="mul"{if ($4 ~ /^v/) vector++; else scalar++}END{print "mul v:"vector+0,"scalar:"scalar+0}' "$bin.loop"
}
build_variant reference
cmp "$out/reference/pace" build/match/bin/pace && echo 'original build reproduced'
build_variant ordered -fno-loop-interchange
build_variant unrolled -fno-loop-interchange -funroll-loops
build_variant local -mcpu=native
build_variant unlimited -fvect-cost-model=unlimited
build_variant localordered -mcpu=native -fno-loop-interchange
build_variant o2 -O2
sha256sum "$out"/*/pace > "$out/candidates.sha256"
