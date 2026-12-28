#!/bin/bash
# LIVE HARDWARE. Sleeps while the video decoder is at work: one hidden film plays (HEVC 4K60), one is paused (VP9). Needs ./apply.sh done, the charger, the lid open.
#   ./decoder-sleep.sh --rehearse         the same with software and without any sleep
#   ./decoder-sleep.sh video-devices      the devices go to sleep for five seconds, the Mac does not. Screen dark for about ten seconds
#   ./decoder-sleep.sh video              a real sleep of a minute, the way a closed lid does it
# Afterwards both films must go on in hardware and the decoder must give right pictures. At worst the Mac hangs; then its own timer restarts it after two minutes.
# If the sleep test says LOOK, read the lines, then: sudo ../sleepkernel/sleep/live-sleep.sh accept STEP
set -u; cd "$(dirname "$0")"
case "$*" in --rehearse) ;; video-devices | video) sudo -n true || { echo "needs sudo without a prompt"; exit 1; } ;; *) sed -n 2,8p "$0"; exit 2 ;; esac
exec 9>>../lab.lock; flock -w 60 9 || { echo "the lab lock is busy"; exit 1; }
exec python3 -IB decoder_sleep.py "$1" 9>&-
