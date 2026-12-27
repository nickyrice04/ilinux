#!/bin/bash
# steps.sh rounds MHz... : the everyday tasks under fixed ceilings, new controller, order as given.
set -eu; cd "$(dirname "$0")"
[ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$0" "$@"
trap './trial.sh off >/dev/null' EXIT; ./trial.sh on >/dev/null; n=$1; shift
for m in "$@"; do sudo -n ilinux-cpu $m >/dev/null; sleep 1; python3 -IB burst.py cap-$m $n; done
