#!/bin/bash
# Builds bin/glmatrix (needs only libEGL + libm at run time). Usage: src/glmatrix/build.sh
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
lab=$(cd "$here/../.." && pwd)
mkdir -p "$lab/bin"
nice -n 15 cc -std=c11 -O2 -g -Wall -Wextra -Wno-unused-function -Wno-missing-field-initializers \
  -o "$lab/bin/glmatrix.new" "$here/glmatrix.c" -lEGL -lm
mv -f "$lab/bin/glmatrix.new" "$lab/bin/glmatrix"
sha256sum "$lab/bin/glmatrix"
