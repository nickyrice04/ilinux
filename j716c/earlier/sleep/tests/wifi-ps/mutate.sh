#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Mutation check for eyelinux-wifi-ps: each mutant must fail the offline tests.
set -u
here=$(cd "$(dirname "$0")" && pwd)
src=$here/../../idle/wifi-ps/eyelinux-wifi-ps
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
declare -A M=(
  [battery-inverted]='s/return not external/return external/'
  [no-root-check]='s/and not is_root()/and False/'
  [ignore-driver-filter]='s/if driver not in allowed:/if False:/'
  [ignore-scope]="s/== 'Device':/== 'Nope':/"
  [no-battery-means-battery]='s/return not found_battery/return False/'
  [status-applies]="s/if cmd == 'status':/if False:/"
  [not-idempotent]='s/or cur == target:/or False:/'
)
fail=0
for name in "${!M[@]}"; do
  cp "$src" "$work/$name"; sed -i "${M[$name]}" "$work/$name"
  if cmp -s "$src" "$work/$name"; then echo "MUTANT $name: sed did not apply"; fail=1; continue; fi
  if WIFIPS_SCRIPT=$work/$name python3 -I -B "$here/test_wifi_ps.py" >/dev/null 2>&1; then
    echo "MUTANT $name: survived"; fail=1
  else
    echo "MUTANT $name: killed"
  fi
done
exit $fail
