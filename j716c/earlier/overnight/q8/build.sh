#!/usr/bin/env bash
set -euo pipefail
umask 077
this=$(cd "$(dirname "$0")" && pwd)
base=$HOME/eyelinux/build
out=$base/night/q8
mlx=$base/night/qvk/lib/python3.14/site-packages/mlx
nb=$out/dep/nanobind
vk=$base/match/submit/vulkan/include
cd "$out"
echo "96984dbe8154ffb86e653b1b60aaeed6985c710c5e75ad0279eb87943c66292d  dep/nanobind-3.1.0-py3-none-any.whl" |sha256sum -c -
python3 -I -B "$this/compile.py"
flags=(-std=c++20 -fPIC -O2 -DNDEBUG -ffunction-sections -fdata-sections -fvisibility=hidden -fno-strict-aliasing -fvisibility-inlines-hidden)
includes=(-I/usr/include/python3.14 -I"$nb/include" -I"$nb/ext/robin_map/include")
if [[ ! -f nb.o ]]; then
  g++ "${flags[@]}" "${includes[@]}" -c "$nb/src/nb_combined.cpp" -o nb.tmp
  mv nb.tmp nb.o
fi
g++ "${flags[@]}" "${includes[@]}" -DNB_DOMAIN=mlx -I"$mlx/include" -I"$vk" -I"$out" -c "$this/q8.cpp" -o q8.o
g++ -shared -fPIC -Wl,--gc-sections -Wl,-z,relro,-z,now -Wl,-rpath,"$mlx/lib" -o candidate.so q8.o nb.o -L"$mlx/lib" -lmlx
mv candidate.so eye_q8.so
sha256sum eye_q8.so "$this/q8.cpp" "$this/experts.comp" "$this/compile.py" > candidate.sha256
head -1 candidate.sha256
