#!/bin/bash
# apply, check and undo against a fake root. systemctl, udevadm and sudo are stubs. Touches nothing live.
set -u; cd "$(dirname "$0")/.."; T=$PWD/tests/tmp/root; bad=0
ok() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1"; bad=1; fi; }
fresh() {
  rm -rf "$T"; mkdir -p "$T$HOME/.local/bin" "$T$HOME/.local/state" "$T$HOME/.config/systemd/user" "$T/sys/devices/system/cpu/cpuidle" \
    "$T/etc/NetworkManager/conf.d" "$T/etc/NetworkManager/dispatcher.d" "$T/etc/tmpfiles.d" "$T/etc/udev/rules.d" "$T/usr/local/lib" "$T/stub"
  echo menu > "$T/sys/devices/system/cpu/cpuidle/current_governor"
  cp /etc/NetworkManager/conf.d/omarchy-wifi-powersave.conf "$T/etc/NetworkManager/conf.d/"
  for s in systemctl udevadm; do printf '#!/bin/bash\necho "%s $*" >> "%s/calls"\n' "$s" "$T" > "$T/stub/$s"; done
  printf '#!/bin/bash\necho "sudo was called" >> "%s/calls"; exit 1\n' "$T" > "$T/stub/sudo"
  chmod +x "$T"/stub/*; : > "$T/calls"
}
snap() { (cd "$T" && find . -path ./stub -prune -o -path ./calls -prune -o -type f -print0 | sort -z | xargs -0 sha256sum; find . -path ./stub -prune -o -type d -print | sort) }
run() { IDLE_TEST_ROOT=$T PATH="$T/stub:$PATH" bash "$@" > "$T.out" 2>&1; }
for c in kbdlight cpuidle; do
  fresh; before=$(snap)
  run ./apply.sh $c; ok "$c: apply" "[ $? = 0 ]"
  one=$(snap); run ./apply.sh $c; ok "$c: apply twice changes nothing more" "[ $? = 0 ] && [ \"\$(snap)\" = \"\$one\" ]"
  run ./check.sh $c; ok "$c: check" "[ $? = 0 ]"
  [ $c = cpuidle ] && ok "cpuidle: governor set" "grep -qx ladder $T/sys/devices/system/cpu/cpuidle/current_governor"
  run ./undo.sh $c; ok "$c: undo" "[ $? = 0 ]"
  ok "$c: exact prior state" "[ \"\$(snap)\" = \"\$before\" ]"
  run ./undo.sh $c; ok "$c: undo twice is harmless" "[ $? = 0 ] && [ \"\$(snap)\" = \"\$before\" ]"
  ok "$c: never called sudo in the fake root" "! grep -q sudo $T/calls"
done
fresh; echo other > "$T$HOME/.local/bin/eyelinux-kbdlight"; before=$(snap); run ./apply.sh kbdlight; ok "refuses a foreign file" "[ $? = 1 ] && [ \"\$(snap)\" = \"\$before\" ]"
fresh; echo teo > "$T/sys/devices/system/cpu/cpuidle/current_governor"; before=$(snap); run ./apply.sh cpuidle; ok "refuses an unexpected governor" "[ $? = 1 ] && [ \"\$(snap)\" = \"\$before\" ]"
fresh; run ./apply.sh kbdlight; echo x >> "$T$HOME/.config/systemd/user/eyelinux-kbdlight.service"; run ./undo.sh kbdlight; ok "undo refuses an edited file" "[ $? = 1 ]"
fresh; sed -i 's/= 2/= 3/' "$T/etc/NetworkManager/conf.d/omarchy-wifi-powersave.conf"; before=$(snap); run ./apply.sh wifi-ps; ok "wifi-ps refuses if Omarchy's setting changed" "[ $? = 1 ] && [ \"\$(snap)\" = \"\$before\" ]"
fresh; for s in ./apply.sh ./undo.sh ./check.sh; do run $s nonsense; ok "$s rejects an unknown name" "[ $? = 2 ]"; done
rm -rf "$T" "$T.out"; exit $bad
