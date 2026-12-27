#!/bin/bash
# Vary only the permitted prompt microbatch in the same pinned cancellation-checked harness.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$HOME/eyelinux"
. build/night/env
out="$PWD/build/night/micro"
base="$PWD/benchmarks/match/prefix"
mkdir -p "$out"
for size in 512 1024 2048; do
  mkdir -p "$out/$size"
  test "$(grep -o '512' "$base/prefix.cpp" |wc -l)" -eq 3
  sed "s/512/$size/g" "$base/prefix.cpp" > "$out/$size/prefix.cpp"
  cp "$base/lanes.h" "$out/$size/lanes.h"
  # No fast math. All candidates validate the pinned CPU-independent output digest.
  c++ -std=c++17 -O2 -Wall -Wextra -Wpedantic -fno-fast-math \
    -isystem "$LLAMA_ROOT/include" -isystem "$GGML_INCLUDE" \
    "$out/$size/prefix.cpp" -o "$out/$size/llama-prefix" \
    -L"$LLAMA_LIB" -L"$GGML_LIB" "-Wl,-rpath,$LLAMA_LIB" "-Wl,-rpath,$GGML_LIB" \
    -lllama-common -lllama -lggml -lggml-base -lcrypto
  "$out/$size/llama-prefix" --check
done
sha256sum "$out"/*/{llama-prefix,prefix.cpp,lanes.h} > "$out/manifest"
