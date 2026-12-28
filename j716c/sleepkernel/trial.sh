#!/bin/bash
# The one-time start of our own kernel eye1 (7.3.0-1-100-eye1-ARCH), step by step. For the coordinator; README.md says when. Every step stops at the first thing that is not right.
#   ./trial.sh check      project files, tests' results and the running system. No root, changes nothing.       (first)
#   ./trial.sh look       root copy of the tool in RAM, then reads the boot partition: is everything ready to stage?
#   ./trial.sh stage      WRITES TO THE BOOT PARTITION: puts eye1 beside 58. The next start is still 58
#   ./trial.sh arm        WRITES TO THE BOOT PARTITION: the next start, and only that one, is eye1
#   ./trial.sh disarm     WRITES TO THE BOOT PARTITION: changed our mind before the restart
#   ./trial.sh in         inside eye1: is this the planned start? No root
#   ./trial.sh keep       inside eye1: stay. Without it the Mac goes back to 58 by itself after about 15 minutes
#   ./trial.sh back       on 58 again: proof of the return. Reads only
#   ./trial.sh remove     WRITES TO THE BOOT PARTITION: takes all files of eye1 away again
set -euo pipefail; umask 022
here=$(dirname "$(readlink -f "$0")"); cd "$here"; ID=c0096a07b739; TOOL=ab721319c43c; P=$here/kt/plans/4f5632d51068-guarded-sep.json; R=/run/ktrial
on() { [ "$(uname -r)" = "7.3.0-1-$1-ARCH" ] || { echo "STOP: this step belongs to kernel $1, running is $(uname -r)"; exit 1; }; }
k() { sudo python3 -I -B $R/ktrial.py "$@"; }
yes() { read -rp "$1 Type yes: " a; [ "$a" = yes ] || { echo "nothing done"; exit 1; }; }
own() { [ "$(python3 -Ic 'import json,sys; d=json.load(open(sys.argv[1])); print(d["id"][:12], d["tool_sha256"][:12])' "$P")" = "$ID $TOOL" ] || { echo "STOP: the plan is not the reviewed one"; exit 1; }; }
copy() { own; sudo install -d -m 0755 -o root -g root $R $R/ktrial; sudo install -m 0644 -o root -g root kt/ktrial/*.py $R/ktrial/; sudo install -m 0644 -o root -g root kt/ktrial.py $R/; }
clear_rows() { ! grep -E '^ *BLOCK' <<< "$1" > /dev/null || { echo "STOP: see the BLOCK lines"; exit 1; }; }
case ${1:-} in
  check) on 58; own; python3 -I -B kt/ktrial.py verify-bundle kt/bundles/eye100e; python3 -IB tests/baseline.py | grep -v '^ok'
    v=0; o=$(./visit.sh) || v=$?; grep -v '^ok' <<< "$o" || true; [ $v = 0 ] || { echo "STOP: visit.sh found something BAD or did not finish"; exit 1; }
    [ "$(cat /sys/class/power_supply/macsmc-battery/capacity)" -ge 80 ] || { echo "STOP: charge to 80% first"; exit 1; }; echo "ready. Next: ./trial.sh look";;
  look) on 58; copy; k raw-esp "$P" --live --confirm $ID; o=$(k status "$P" --live --confirm $ID --gates install); echo "$o"; clear_rows "$o"; echo "read the WARN lines, if any. Next: ./trial.sh stage";;
  stage) on 58; copy; yes "Write eye1 beside 58 on the boot partition?"; k install "$P" --live --confirm $ID; k raw-esp "$P" --live --confirm $ID; o=$(k status "$P" --live --confirm $ID --gates arm); echo "$o"; clear_rows "$o"; echo "Next: ./trial.sh arm";;
  arm) on 58; copy; yes "Make the next start, once, eye1?"; k arm "$P" --live --confirm $ID; k raw-esp "$P" --live --confirm $ID;;
  disarm) copy; k disarm "$P" --live --confirm $ID;;
  in) on 100-eye1; own; python3 -I -B kt/ktrial.py verify-boot "$P" --save;;
  keep) on 100-eye1; own; o=$(python3 -I -B kt/ktrial.py verify-boot "$P" --save) || true; grep -q '^PLANNED' <<< "$o" || { grep -v '^ *OK' <<< "$o"; echo "STOP: not PLANNED, so the Mac may still go back by itself. Later than 200 s after the start?"; exit 1; }
    copy; k keep "$P" --live --confirm $ID;;
  back) on 58; copy; mkdir -p back; k status "$P" --live --confirm $ID > back/status.txt; k raw-esp "$P" --live --confirm $ID > back/raw.txt || true; python3 -IB back.py back/status.txt back/raw.txt;;
  remove) on 58; copy; yes "Remove eye1 from the boot partition and the module folder?"; k rollback "$P" --live --confirm $ID;;
  *) sed -n 2,11p "$0"; exit 2;;
esac
