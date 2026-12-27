#!/bin/bash
# CPU-path validation of glmatrix and pace (no GPU device, no GPU lock): rebuild, glmatrix full run, glmatrix
# negative control (--corrupt), pace in Wayland and offscreen mode, pace overload control (1000 Hz target),
# and the guard module. Run only inside a coordinator CPU window; everything runs one job at a time at nice 15.
set -u
cd "$(dirname "$0")/../.."
t() { echo "=== $(date +%T) $*"; }
t build
nice -n 15 src/glmatrix/build.sh 2>&1 | grep -v "defined but not used\|^\s*[0-9]* |\|^\s*|" || exit 1
nice -n 15 src/pace/build.sh 2>&1 | grep -E "error|warning|pace$" || exit 1
t glmatrix soft
nice -n 15 python3 -I -B src/glmatrix/run.py soft | grep -E -A4 '"glmatrix": \{|^/|^  [a-z]'
t glmatrix soft --corrupt
nice -n 15 python3 -I -B src/glmatrix/run.py soft --corrupt | grep -E -A6 '"glmatrix": \{|^/'
t pace soft wayland
nice -n 15 python3 -I -B src/pace/run.py soft wayland
t pace soft none
nice -n 15 python3 -I -B src/pace/run.py soft none
t 'pace soft none, overload control: a 1000 Hz target must show nearly every frame as dropped'
nice -n 15 python3 -I -B src/pace/run.py soft none -- --hz 1000 --events none
t guard module
python3 -I -B -c "import sys; sys.path.insert(0, 'src/lab'); import guarded; s = guarded.Sampler75(lambda: None); print('sampler limit', s.limit_C, 'start below', guarded.START_C)"
t done
