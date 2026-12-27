#!/bin/bash
# One counterbalanced pair. Usage: pair.sh AB|BA rounds. A = installed policy, B = full ceiling.
set -eu
cd "$(dirname "$0")"
restore() { sudo -n ilinux-cpu safe >/dev/null; eyelinux-cpu adaptive >/dev/null; for _ in $(seq 20); do sleep .25; grep -q 'external control' /run/eyelinux-cpu/status || return 0; done; echo "RESTORE FAILED" >&2; return 1; }
trap restore EXIT INT TERM
full() { sudo -n ilinux-cpu full >/dev/null; for _ in $(seq 60); do
  [ "$(cat /sys/devices/system/cpu/cpufreq/policy12/scaling_max_freq)" = 4608000 ] && [ "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq)" = 4380000 ] && return; sleep .25; done; echo "ceiling did not rise" >&2; exit 1; }
adaptive() { restore; sleep 1; }
for c in $(echo "$1" | grep -o .); do
  if [ $c = A ]; then adaptive; python3 -IB burst.py adaptive "$2"; else full; python3 -IB burst.py full "$2"; fi
done
