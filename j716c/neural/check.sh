#!/bin/bash
# Is "neural" installed, whole and working? Reads only; it does not start the engine.
. "$(dirname "$(realpath "$0")")/install/lib.sh"
s=$(state); [ "$s" = none ] && { echo "Not installed."; exit 1; }
[ "$s" = current ] || die "Installed, but not this version. Run apply.sh."
bad=0
while read -r sum f; do
  case $f in tool/*) f=${f#tool/} ;; install/requirements.txt) continue ;; install/*) f=${f#install/} ;; esac
  [ "$(sha256sum "$data/$f" 2>/dev/null | cut -d' ' -f1)" = "$sum" ] || { echo "changed or missing: $data/$f"; bad=1; }
done < "$data/content"
[ "$(readlink -f "$command")" = "$(readlink -f "$data")/neural" ] || { echo "$command does not lead to it"; bad=1; }
"$data/venv/bin/python" -I -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from neural_engine import compiler; import numpy, onnx; compiler.onnxruntime()' "$data" \
  || { echo "its Python packages do not load; a Python update needs a new package"; bad=1; }
[ $bad = 0 ] || exit 1
"$command" status
echo "Installed and whole: $(du -sm "$data" | cut -f1) MB, plus $( [ -e "$cache" ] && du -sm "$cache" | cut -f1 || echo 0) MB of compiled models in $cache"
