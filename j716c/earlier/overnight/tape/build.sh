#!/usr/bin/env bash
set -euo pipefail
umask 077
this=$(cd "$(dirname "$0")" && pwd)
base=$HOME/eyelinux/build/night
mlx=$base/qvk/lib/python3.14/site-packages/mlx
nb=$base/q8/dep/nanobind
mkdir -p "$base/tape"
cd "$base/tape"
g++ -std=c++20 -fPIC -O2 -DNDEBUG -ffunction-sections -fdata-sections -fvisibility=hidden -fno-strict-aliasing -fvisibility-inlines-hidden -I/usr/include/python3.14 -I"$nb/include" -DNB_DOMAIN=mlx -I"$mlx/include" -c "$this/config.cpp" -o config.o
g++ -shared -fPIC -Wl,--gc-sections -Wl,-z,relro,-z,now -Wl,-rpath,"$mlx/lib" -o candidate.so config.o ../q8/nb.o -L"$mlx/lib" -lmlx
mv candidate.so eye_tape.so
sha256sum eye_tape.so "$this/config.cpp" > candidate.sha256
head -1 candidate.sha256
