#!/bin/bash
# LIVE HARDWARE. Two tests of the video decoder. No window opens on the desktop. Needs the charger, sudo and a quiet machine. Run before apply.sh.
#   ./live-fault.sh --run --ordinary   about a minute, good clips only: every kind of video in mpv and Chromium with pausing and jumping. No more risk than live-decode.sh
#   ./live-fault.sh --run              damaged video and killed programs, about four minutes (the driver rests the decoder for a minute at a time). THIS CAN HANG THE MACHINE in the worst case:
#                                      making the decoder fail is the point. Save your work, and only with the owner's go-ahead.
#   ./live-fault.sh --rehearse [--ordinary]   the same without root and without the decoder. With --ordinary each repair is also tried on a stand-in decoder
# --player as the last word leaves Chromium out: decoder and mpv only (used on December 26, 2026, while the Chromium part waits for version 159).
# --ordinary must end with "Wrong: nothing". It stops at the first complaint of the decoder driver, because good clips must not cause any.
# --run alone: kernel lines starting "avd 2309080000.avd:" about timeouts, bad streams and resets that worked are expected.
# Both stop at once if the decoder gives up, a reset fails, or the memory guard (DART) or the kernel itself complains. Never repeated by itself.
# Puts back: the driver unbound, its two device names gone, the firmware search path empty.
set -u; cd "$(dirname "$0")"
case "${1:-}" in --run) case "$*" in --run | "--run --ordinary" | "--run --player" | "--run --ordinary --player") ;; *) exit 2 ;; esac; sudo -n true || { echo "needs sudo without a prompt"; exit 1; } ;; --rehearse) ;; *) sed -n 2,10p "$0"; exit 2 ;; esac
a="$*"; [ "$1" != --run ] || a="${*:2}"
exec 9>>../lab.lock; flock -w "${WAIT:-280}" 9 || { echo "the lab lock is busy"; exit 1; }
timeout -s INT -k 15 313 systemd-run --user --scope -q -p MemoryMax=5G -p MemorySwapMax=0 -p TasksMax=900 python3 -IB live_fault.py $a 9>&-
