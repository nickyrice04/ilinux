#!/bin/bash
# hint.sh PERCENT|0 : minimum-utilization hint for the desktop and its apps (not background.slice). Lost at logout.
set -eu; v=$1; U=/sys/fs/cgroup/user.slice; M=$U/user-1000.slice/user@1000.service
{ echo $U; echo $U/user-1000.slice; echo $M; for s in $M/app.slice $M/session.slice $M/orca_ptys*.slice; do find $s -type d; done; } |
 while read -r d; do [ -e $d/cpu.uclamp.min ] && echo "$d/cpu.uclamp.min"; done | sudo -n xargs -r -d '\n' sh -c 'v=$1; shift; for f; do echo $v >"$f" || true; done' _ "$v"
echo "hint $v on $(find $U -name cpu.uclamp.min -exec grep -L '^0.00' {} + | wc -l) groups"
