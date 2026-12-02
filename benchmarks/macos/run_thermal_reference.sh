#!/bin/bash
# SPDX-License-Identifier: MIT
# macOS thermal reference for the J716c: how hot the SoC hotspot (SMC key TCMb) gets, when the
# fans start and what the clusters run at, under the loads the Linux qualification uses.
# Reads the SMC only (no root, nothing written). Phases, sampled once a second:
#   idle 120 s, 1-thread FMA 180 s, cool 120 s, 18-thread FMA 300 s, cool 180 s
#   benchmarks/macos/run_thermal_reference.sh OUT_DIR
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:?out dir}"; mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
if [ -z "${CAFFEINATED:-}" ]; then export CAFFEINATED=1; exec caffeinate -i "$0" "$@"; fi
BIN="$(mktemp -d "${TMPDIR:-/tmp}/thermal-ref.XXXXXX")"
trap 'rm -rf "$BIN"' EXIT
clang -O2 "$ROOT/benchmarks/src/smcread.c" -o "$BIN/smcread" -framework IOKit
clang -O3 -mcpu=apple-m4 -pthread "$ROOT/benchmarks/src/cpubench.c" -o "$BIN/cpubench"
clang -O2 "$ROOT/benchmarks/src/powermon.c" -o "$BIN/powermon" -framework CoreFoundation -ldl
KEYS="TCMb F0Ac F1Ac F0Tg F1Tg PSTR PDTR TH0x TB0T TCHP TW0P"
{
  echo "date=$(date -u +%FT%TZ)"
  sw_vers | tr '\n' ' '; echo
  echo "model=$(sysctl -n hw.model) chip=$(sysctl -n machdep.cpu.brand_string)"
  echo "loadavg=$(sysctl -n vm.loadavg)"
  pmset -g batt | sed -n '1,2p' | sed -E 's/\(id=[0-9]+\)//'
  pmset -g | grep -iE 'lowpowermode|powermode' || true
} > "$OUT/env.txt" 2>&1

phase() {  # label seconds command...: log the SMC once a second while the command runs
  local label=$1; shift
  "$BIN/smcread" -i 1000 -n 0 -l "$label" $KEYS >> "$OUT/smc.jsonl" &
  local sampler=$!
  "$@"
  kill "$sampler" 2>/dev/null; wait "$sampler" 2>/dev/null || true
}

phase idle-120s sleep 120
phase fma-1t-180s "$BIN/powermon" -i 1000 -- "$BIN/cpubench" fma -t 1 -s 180 -r 1 >> "$OUT/runs.jsonl"
phase cool-120s sleep 120
phase fma-18t-300s "$BIN/powermon" -i 1000 -- "$BIN/cpubench" fma -t 18 -s 300 -r 1 >> "$OUT/runs.jsonl"
phase cool-180s sleep 180
echo "loadavg_end=$(sysctl -n vm.loadavg)" >> "$OUT/env.txt"
echo "results in $OUT"
