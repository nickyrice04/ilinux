#!/usr/bin/env bash
# Compile locally without modifying the existing launcher or library.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$HOME/eyelinux"
. build/night/env
out="$PWD/build/night/greedy"
src="$PWD/benchmarks/match/prefix"
python3 -I -B "$here/prepare.py"
cxx=(g++ -std=c++17 -O2 -Wall -Wextra -fno-fast-math -I"$here")
"${cxx[@]}" -Werror "$here/test.cc" -o "$out/oracle"
"$out/oracle"
"${cxx[@]}" -Wpedantic -I"$src" -isystem "$LLAMA_ROOT/include" -isystem "$GGML_INCLUDE" \
    "$out/prefix.cpp" -o "$out/llama-prefix" -L"$LLAMA_LIB" -L"$GGML_LIB" "-Wl,-rpath,$LLAMA_LIB" "-Wl,-rpath,$GGML_LIB" \
    -lllama-common -lllama -lggml -lggml-base -lcrypto
"$out/llama-prefix" --check
"${cxx[@]}" -Werror -isystem "$LLAMA_ROOT/include" -isystem "$GGML_INCLUDE" -isystem "$LLAMA_ROOT/vendor" \
    "$out/complete.cpp" -o "$out/complete" -L"$LLAMA_LIB" "-Wl,-rpath,$LLAMA_LIB" -lllama -lggml -lggml-base
"$out/complete" --self-test
sha256sum "$out"/{complete,llama-prefix,oracle,prefix.cpp,complete.cpp} "$here/greedy.h" > "$out/fast.sha256"
