#!/bin/sh
# usage: run_q.sh WORKDIR
# Extracts the code under test, builds and runs the query fixture in WORKDIR, at nice 19 on one CPU.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
nf=$(cd "$here/../.." && pwd)
out=${1:?usage: run_q.sh WORKDIR}
python3 -I "$here/extract_q.py" "$nf/orig-d1c/agx_query.c" "$nf/patched/agx_query.c" > "$out/gen_q.c"
nice -n 19 taskset -c 0 cc -std=c11 -O1 -g -Wall -Wextra -Wno-unused-function -I"$here" -I"$out" \
   -o "$out/test_q" "$here/test_q.c"
nice -n 19 taskset -c 0 "$out/test_q"
