#!/bin/bash
# Read-only. Is the installed controller the one built here, running and in charge?
cd "$(dirname "$0")"; bad=0; t() { if eval "$2" >/dev/null 2>&1; then echo "ok   $1"; else echo "FAIL $1"; bad=1; fi; }
t "program matches this build" 'cmp clockd /usr/local/lib/eyelinux-clockd'
t "service runs it" '[ "$(readlink -f /proc/$(systemctl show -P MainPID ilinux-thermald.service)/exe)" = /usr/local/lib/eyelinux-clockd ] || systemctl show -P ExecStart ilinux-thermald.service | grep -q eyelinux-clockd'
t "service is active" 'systemctl is-active ilinux-thermald.service'
t "old CPU service is off" '! systemctl is-active eyelinux-cpu.service && ! systemctl is-enabled eyelinux-cpu.service'
t "state is fresh" '[ $(( $(date +%s) - $(stat -c %Y /run/ilinux-cpu/thermal.json) )) -lt 4 ]'
# The controller starts before the temperature sensor, so a few lost readings right after a start are normal. They must not grow, and the sensor must read now.
state() { python3 -Ic 'import json; d=json.load(open("/run/ilinux-cpu/thermal.json")); e=d["events"]; t=d["die_c"]; print(e.get("sensor-lost",0), e.get("hard",0), int(t is not None and 5<t<120))'; }
read -r lost hard reads < <(state); if [ "${lost:-0}" != 0 ]; then sleep 3; read -r lost2 _ reads < <(state); else lost2=0; fi
t "temperature sensor reads, none lost since the start" '[ "$reads" = 1 ] && [ "$lost" = "$lost2" ] && [ "$lost" -le 20 ]'
t "hard heat limit never needed" '[ "$hard" = 0 ]'
t "short-task hint matches the profile" 'case "$(cat /run/eyelinux-cpu/status)" in *\"ready\"*\"balanced\"*|*\"ready\"*\"performance*) [ "$(cat /sys/fs/cgroup/user.slice/cpu.uclamp.min)" = max ];; *) true;; esac'
t "power menu offers three profiles" '[ "$(powerprofilesctl list | grep -c platform_profile)" = 3 ]'
cat /run/eyelinux-cpu/status; exit $bad
