#!/bin/bash
# Pretend the charger was unplugged: does the controller change ceiling and hint, and change back? No real power change.
cd /home/omarchy/Projects/eyelinux/summit/rollout/clock; [ "${LAB:-}" ] || exec env LAB=1 flock ../lab.lock "$PWD/battery.sh"
trap './trial.sh off >/dev/null; sudo -n rm -f /run/ilinux-cpu/test-ac; echo "after: $(cat /sys/fs/cgroup/user.slice/cpu.uclamp.min)"' EXIT
echo 1 | sudo -n tee /run/ilinux-cpu/test-ac >/dev/null; CLOCKD=v2/battery/clockd ./trial.sh on >/dev/null; sleep 2
s(){ sleep 2.5; echo "$1: $(python3 -c "import json;x=json.load(open('/run/eyelinux-cpu/status'));print(x['policy'],'|',x['state'])") | caps $(cat /sys/devices/system/cpu/cpufreq/policy{0,12}/scaling_max_freq | tr '\n' ' ')| hint $(cat /sys/fs/cgroup/user.slice/cpu.uclamp.min)"; }
s plugged; echo 0 | sudo -n tee /run/ilinux-cpu/test-ac >/dev/null; s unplugged; echo 1 | sudo -n tee /run/ilinux-cpu/test-ac >/dev/null; s "plugged again"
