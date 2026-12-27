#!/bin/bash
# compare.sh ABBA rounds: A = installed services, B = new controller (current power profile). Holds the lab lock.
set -eu; cd "$(dirname "$0")"
[ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$0" "$@"
trap './trial.sh off >/dev/null' EXIT
for c in $(echo "$1" | grep -o .); do
  if [ $c = A ]; then ./trial.sh off >/dev/null; sleep 5; python3 -IB burst.py installed "$2"
  else ./trial.sh on >/dev/null; sleep 2; python3 -IB burst.py "${LABEL:-clockd}" "$2"; fi
done
