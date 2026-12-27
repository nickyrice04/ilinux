#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
cd "$HOME/eyelinux"
. build/night/env
out="$PWD/build/night/batch"
python3 -I -B "$here/prepare.py"
g++ -std=c++17 -O2 -fno-fast-math -Wall -Wextra -Werror -isystem "$LLAMA_ROOT/include" \
    -isystem "$GGML_INCLUDE" -isystem "$LLAMA_ROOT/vendor" "$out/complete.cpp" -o "$out/complete" \
    -L"$LLAMA_LIB" "-Wl,-rpath,$LLAMA_LIB" -lllama -lggml -lggml-base
"$out/complete" --self-test
python3 -I -B "$out/local.py" --help >/dev/null
sha256sum "$out"/{complete,complete.cpp,greedy.h,four.h,local.py,session_lock.py} > "$out/manifest"
