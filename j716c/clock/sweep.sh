#!/bin/bash
# sweep.sh threads seconds MHz... : hold.py at each requested ceiling, then restore the daily profile
set -eu; cd "$(dirname "$0")"; t=$1; s=$2; shift 2
source <(sed -n '/^restore()/p' pair.sh); trap restore EXIT INT TERM
for m in "$@"; do
  sudo -n ilinux-cpu "$m" >/dev/null
  for _ in $(seq 40); do [ "$(python3 -c 'import json;d=json.load(open("/run/ilinux-cpu/thermal.json"));print(int(d["cap_khz"]>=min(d["requested_khz"],4608000)-60000*0-320000))')" = 1 ] && break; sleep .25; done; sleep .6
  python3 -IB -c "import sys;sys.path.insert(0,'.');import hold;hold.run('cap$m',$t,$s)"
done
