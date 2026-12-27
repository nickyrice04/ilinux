#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$HOME/eyelinux"
. build/night/env
g++ -std=c++17 -O2 -fno-fast-math -Wall -Wextra -Wpedantic -Werror -pthread \
    -I"$PWD/benchmarks/match/prefix" -isystem "$LLAMA_ROOT/include" -isystem "$GGML_INCLUDE" \
    "$here/short.cpp" -o build/night/pause -L"$LLAMA_LIB" -L"$GGML_LIB" "-Wl,-rpath,$LLAMA_LIB" "-Wl,-rpath,$GGML_LIB" \
    -lllama-common -lllama -lggml -lggml-base -lcrypto
