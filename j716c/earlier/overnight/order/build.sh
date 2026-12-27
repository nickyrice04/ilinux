#!/usr/bin/env bash
set -euo pipefail
umask 077
this=$(cd "$(dirname "$0")" && pwd)
base=$HOME/eyelinux/build
out=$base/night/order
mlx=$base/night/qvk/lib/python3.14/site-packages/mlx
nb=$base/night/q8/dep/nanobind
vk=$base/match/submit/vulkan/include
mkdir -p "$out"
cd "$out"
python3 -I -B "$this/compile.py"
g++ -std=c++20 -fPIC -O2 -DNDEBUG -ffunction-sections -fdata-sections -fvisibility=hidden -fno-strict-aliasing -fvisibility-inlines-hidden -I/usr/include/python3.14 -I"$nb/include" -DNB_DOMAIN=mlx -I"$mlx/include" -I"$vk" -I"$out" -c order.cpp -o order.o
g++ -shared -fPIC -Wl,--gc-sections -Wl,-z,relro,-z,now -Wl,-rpath,"$mlx/lib" -o candidate.so order.o ../q8/nb.o -L"$mlx/lib" -lmlx
mv candidate.so eye_order.so
sha256sum eye_order.so "$this/routes.comp" "$this/compile.py" > candidate.sha256
head -1 candidate.sha256
