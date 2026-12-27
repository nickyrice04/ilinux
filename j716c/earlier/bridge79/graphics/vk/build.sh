#!/bin/sh
# Build vkqual (and drmparams) with the system gcc, nice 19, one job. Vulkan headers come read-only from the
# earlier lab's Mesa checkout (summit/graphics/dist/mesa at 6ef90e9, Khronos headers 1.4.x).
set -eu
echo "b1b8de0c4581f3cf7ded825ca4cd930cad702e566a3b763c64633fc2240ab251  uapi/asahi_drm.h" | (cd "$(dirname "$0")" && sha256sum -c --quiet) || { echo "uapi/asahi_drm.h is not the 79 header" >&2; exit 1; }
cd "$(dirname "$0")"
VKINC=../../../graphics/dist/mesa/include
mkdir -p gen ../bin
for f in shaders/*; do
  n=$(basename "$f" | tr . _)
  glslangValidator -V --target-env vulkan1.3 --vn "spv_$n" -o "gen/$n.h" "$f" >/dev/null 2>&1 || { echo "shader $f failed" >&2; exit 1; }
done
cat gen/*_comp.h gen/*_vert.h gen/*_frag.h > gen/shaders.h
nice -n 19 gcc -O2 -g -std=gnu11 -Wall -Wextra -Wno-missing-field-initializers -I "$VKINC" -I . \
  -o ../bin/vkqual vkqual.c -ldl -lm
nice -n 19 gcc -O2 -std=gnu11 -Wall -Wextra -I uapi -I /usr/include/drm \
  -o ../bin/drmparams drmparams.c || { echo "drmparams failed" >&2; exit 1; }
sha256sum ../bin/vkqual
