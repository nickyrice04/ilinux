#!/bin/bash
# try.sh NAME [compile options]: compile work/try/NAME/model.onnx for H17 and report what happened.
# The first attempt is limited to five seconds; only a longer one waits for the lab lock.
cd "$(dirname "$(realpath "$0")")/.." || exit
d=work/try/$1; shift
go() {
  rm -rf "$d/out"; mkdir "$d/out"; cp "$d/model.onnx" "$d/out/model.onnx"
  s=$(date +%s%N)
  tools/vane.sh "$d/out" compile-onnx --target h17 --partition auto --model /out/model.onnx --out-dir /out --emit-sections "$@" > "$d/log" 2>&1; rc=$?
  ms=$(( ($(date +%s%N) - s) / 1000000 ))
}
VANE_SEC=5 go "$@"
if [ $ms -ge 4900 ]; then exec 9<../lab.lock; flock -w 900 9; VANE_SEC=${VANE_SEC:-220} go "$@"; exec 9<&-; fi
printf '%s  exit %s  %s ms\n   %s\n' "$d" $rc $ms "$(tail -c 600 "$d/log")"
rm -f "$d/out/model.onnx"
