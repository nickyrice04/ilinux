#!/bin/bash
# The one-time start of kernel 100, step by step. For the coordinator; RUNBOOK.md says when. Every step stops at the first thing that is not right.
#   ./trial.sh check      project files, tests' results and the running system. No root, changes nothing.       (first)
#   ./trial.sh clean79    WRITES TO THE BOOT PARTITION: takes back the files of the used trial of December 21
#   ./trial.sh look       root copy of the tool in RAM, then reads the boot partition: is everything ready to stage?
#   ./trial.sh stage      WRITES TO THE BOOT PARTITION: puts kernel 100 beside 58. The next start is still 58
#   ./trial.sh arm        WRITES TO THE BOOT PARTITION: the next start, and only that one, is 100
#   ./trial.sh disarm     WRITES TO THE BOOT PARTITION: changed our mind before the restart
#   ./trial.sh in         inside 100: is this the planned start? No root
#   ./trial.sh keep       inside 100: stay. Without it the Mac goes back to 58 by itself after about 15 minutes
#   ./trial.sh back       on 58 again: proof of the return. Reads only
#   ./trial.sh remove     WRITES TO THE BOOT PARTITION: takes all files of 100 away again
set -euo pipefail; umask 022
here=$(dirname "$(readlink -f "$0")"); cd "$here"; ID=4dababa554f0; TOOL=389e60b7b8b2; P=$here/kt/plans/93d9f7d079a8-guarded-sep.json; R=/run/ktrial; OLD=/var/lib/eyelinux-trial79-recovery
on() { [ "$(uname -r)" = "7.3.0-1-$1-ARCH" ] || { echo "STOP: this step belongs to kernel $1, running is $(uname -r)"; exit 1; }; }
k() { sudo python3 -I -B $R/ktrial.py "$@"; }
yes() { read -rp "$1 Type yes: " a; [ "$a" = yes ] || { echo "nothing done"; exit 1; }; }
own() { [ "$(python3 -Ic 'import json,sys; d=json.load(open(sys.argv[1])); print(d["id"][:12], d["tool_sha256"][:12])' "$P")" = "$ID $TOOL" ] || { echo "STOP: the plan is not the reviewed one"; exit 1; }; }
copy() { own; sudo install -d -m 0755 -o root -g root $R $R/ktrial; sudo install -m 0644 -o root -g root kt/ktrial/*.py $R/ktrial/; sudo install -m 0644 -o root -g root kt/ktrial.py $R/; }
clear_rows() { ! grep -E '^ *BLOCK' <<< "$1" > /dev/null || { echo "STOP: see the BLOCK lines"; exit 1; }; }
case ${1:-} in
  check) on 58; own; python3 -I -B kt/ktrial.py verify-bundle kt/bundles/eye100; python3 -IB tests/baseline.py | grep -v '^ok'
    v=0; o=$(./visit.sh) || v=$?; grep -v '^ok' <<< "$o" || true; [ $v = 0 ] || { echo "STOP: visit.sh found something BAD or did not finish"; exit 1; }
    [ "$(cat /sys/class/power_supply/macsmc-battery/capacity)" -ge 80 ] || { echo "STOP: charge to 80% first"; exit 1; }; echo "ready. Next, with the owner's yes: ./trial.sh clean79";;
  clean79) on 58; o=$(sudo python3 -I -B $OLD/ktrial.py status $OLD/plan.json --live --confirm adcef525220a); echo "$o" | head -7; grep -qE '^state: (consumed|staged|partial|clean)$' <<< "$o" || { echo "STOP: unexpected state"; exit 1; }
    yes "Remove the files of the used trial of kernel 79 from the boot partition?"; sudo python3 -I -B $OLD/ktrial.py rollback $OLD/plan.json --live --confirm adcef525220a;;
  look) on 58; copy; k raw-esp "$P" --live --confirm $ID; o=$(k status "$P" --live --confirm $ID --gates install); echo "$o"; clear_rows "$o"; echo "read the WARN lines, if any. Next: ./trial.sh stage";;
  stage) on 58; copy; yes "Write kernel 100 beside 58 on the boot partition?"; k install "$P" --live --confirm $ID; k raw-esp "$P" --live --confirm $ID; o=$(k status "$P" --live --confirm $ID --gates arm); echo "$o"; clear_rows "$o"; echo "Next: ./trial.sh arm";;
  arm) on 58; copy; yes "Make the next start, once, kernel 100?"; k arm "$P" --live --confirm $ID; k raw-esp "$P" --live --confirm $ID;;
  disarm) copy; k disarm "$P" --live --confirm $ID;;
  in) on 100; own; python3 -I -B kt/ktrial.py verify-boot "$P" --save;;
  keep) on 100; own; o=$(python3 -I -B kt/ktrial.py verify-boot "$P" --save) || true; grep -q '^PLANNED' <<< "$o" || { grep -v '^ *OK' <<< "$o"; echo "STOP: not PLANNED, so the Mac may still go back by itself. Later than 200 s after the start?"; exit 1; }
    copy; k keep "$P" --live --confirm $ID;;
  back) on 58; copy; mkdir -p back; k status "$P" --live --confirm $ID > back/status.txt; k raw-esp "$P" --live --confirm $ID > back/raw.txt || true; python3 -IB back.py back/status.txt back/raw.txt;;
  remove) on 58; copy; yes "Remove kernel 100 from the boot partition and the module folder?"; k rollback "$P" --live --confirm $ID;;
  *) sed -n 2,12p "$0"; exit 2;;
esac
