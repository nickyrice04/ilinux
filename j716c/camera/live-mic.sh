#!/bin/bash
# LIVE: RECORDS THE MICROPHONE FOR 24 SECONDS, in three parts of 8 s. Ask the owner first.
#
#   part 1  "quiet"    nobody talks                     how loud room and microphone noise are
#   part 2  "talk"     the owner talks as in a call      speech level, clipping, whether the three microphones match
#   part 3  "speaker"  nobody talks; a public recording of a voice plays through the default output at the PRESENT volume
#                      how loud the laptop hears itself, and how much of that an echo canceller could remove
#
# Question: is the real echo louder than the talker, and do noise and speech sit where the synthetic test assumed?
# Keeps:    nothing but numbers (results/mic-*.json). The sound stays in this program's memory, which cannot be swapped
#           out or dumped to disk, and is gone when it ends. No sound file is ever written, no words are recognised.
# Changes:  nothing. No volume, no setting. Part 3 is ordinary playback through the protected speakers; it is skipped
#           when the output is muted or is not the built-in speakers. The camera is never opened.
# Stops:    at the first new kernel error, on Ctrl-C, or after 75 s.
#
#   ./live-mic.sh --rehearse             made-up sound, no microphone, no speakers
#   ./live-mic.sh --go [--no-speaker]    the real run; counts down 5 s before it records
#   --notify                             also shows each part as a desktop notification, for an owner who cannot see this text
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
case "${1:-}" in --go|--rehearse) ;; *) sed -n '2,/^set -e/{/^set -e/!p}' "$0"; exit 2 ;; esac
mkdir -p results; ulimit -c 0
[ "$1" = --go ] && exec 9>>../lab.lock
[ "$1" = --rehearse ] || flock -w 200 9 || { echo "The lab lock was busy for 200 s. Nothing was run." >&2; exit 75; }
exec timeout --foreground -k 5 75 systemd-run --user --scope --quiet -p MemoryMax=1G -p MemorySwapMax=0 -p TasksMax=64 -- \
  mic/work/venv/bin/python -IB tools/mic.py "$@"
