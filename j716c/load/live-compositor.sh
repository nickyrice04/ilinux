#!/bin/bash
# live-compositor.sh: does real-time priority for the compositor beat a short scheduler slice while a build runs?
#
# ROOT: one command, "sudo -n chrt", on the PRIVATE headless Hyprland this test starts itself. The owner's desktop, its Hyprland and
#       every setting stay as they are. The private compositor ends with the test, so nothing needs restoring.
# HANG RISK: none expected. A real-time thread that never sleeps could hold one CPU of 18 until the test's time limit.
# FILES:  its own folder (compositor-files), units, slices and runtime folder (comptest*). It never touches ./scratch or a group another test uses.
#         An older version emptied the shared ./scratch when it ended. Never run in either form.
# LIMITS: two holds of the lock, under 4 minutes each. An 18-job build runs meanwhile, so expect fan noise and up to 110 C.
# Results: runs/live-compositor.jsonl, printed at the end.
set -u; cd "$(dirname "$(realpath "$0")")"; sudo -n true || { echo "sudo -n is not available"; exit 3; }; export ALLOW_ROOT=1
export LAB_NAME=comptest LAB_FILES=$PWD/compositor-files
[ ! -e "$LAB_FILES" ] || { echo "$LAB_FILES already exists: another run, or one that was cut short. Look, then remove it."; exit 3; }
trap 'find "$LAB_FILES" -delete' EXIT; ./prepare.sh small || exit 3
M0=$(sudo -n dmesg | grep -vE 'UFW|audit|wlp1s0f0|Wi-Fi' | tail -1)
./series.sh live-compositor "compile --rounds 4 --warm 7 --order B" base,rt,short,rtshort rtshort,short,rt,base
M=$(sudo -n dmesg | grep -vE 'UFW|audit|wlp1s0f0|Wi-Fi' | tail -1); [ "$M" = "$M0" ] || echo "NOTE: new kernel message: $M"
python3 table.py runs/live-compositor.jsonl
