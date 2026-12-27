#!/bin/bash
cd "$(dirname "$0")"; trap './trial.sh off; echo "hint after switching back: $(cat /sys/fs/cgroup/user.slice/cpu.uclamp.min)"' EXIT
./trial.sh on && timeout 100 python3 -IB live.py; echo "live exit $?"
sudo -n journalctl -u ilinux-thermald.service --since -2min --no-pager -o cat | tail -40
