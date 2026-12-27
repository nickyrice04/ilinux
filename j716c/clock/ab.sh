#!/bin/bash
# ab.sh ORDER PROFILE command... : run "command LABEL" under A (installed) or B (new controller). LABEL replaces @.
set -eu; cd "$(dirname "$0")"
[ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$0" "$@"
order=$1; prof=$2; shift 2; PP=/sys/class/platform-profile/platform-profile-0/profile
trap 'echo balanced | sudo -n tee $PP >/dev/null; ./trial.sh off >/dev/null' EXIT
now=
for c in $(echo "$order" | grep -o .); do
  if [ $c = A ]; then [ "$now" = A ] || { echo balanced | sudo -n tee $PP >/dev/null; ./trial.sh off >/dev/null; sleep 3; }; l=installed
  else [ "$now" = B ] || { ./trial.sh on >/dev/null; echo $prof | sudo -n tee $PP >/dev/null; sleep 2; }; l=new-$prof; fi
  now=$c; python3 -B quiet.py || echo "NOT QUIET: treat the next result as invalid"
  "${@//@/$l}"
done
