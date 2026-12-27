#!/bin/bash
# Installs one change. kbdlight needs no root. cpuidle and wifi-ps need root.
# None needs a logout or a reboot. Running it twice is harmless.
. "$(dirname "$0")/common.sh"

# Every destination must be absent, or already ours. Checked before anything is written.
while IFS='|' read -r src dst mode owner; do
  [[ -f $src ]] || die "$src is missing (kbdlight: run make in kbdlight/)"
  if [[ -e $dst || -L $dst ]]; then cmp -s "$src" "$dst" || die "$dst exists and is not this file"; fi
done < <(files "$change")

case $change in
  cpuidle)
    now=$(cat "$gov"); want=$(awk '$1=="w"{print $NF}' "$here/etc/eyelinux-cpuidle.conf")
    [[ $now == menu || $now == "$want" ]] || die "the cpuidle governor is $now, expected menu" ;;
  wifi-ps)
    f=$R/etc/NetworkManager/conf.d/omarchy-wifi-powersave.conf
    grep -q '^wifi.powersave = 2$' "$f" || die "$f no longer turns power save off; check what changed" ;;
esac

mkdir -p "$state"
# What was here before: nothing but the governor, since every file is new.
if [[ $change == cpuidle && ! -e $state/cpuidle.before ]]; then cat "$gov" > "$state/cpuidle.before"; fi
while IFS='|' read -r src dst mode owner; do
  cmp -s "$src" "$dst" 2>/dev/null && continue
  if [[ $owner == root ]]; then root install -D -m "$mode" "$src" "$dst"; else install -D -m "$mode" "$src" "$dst"; fi
done < <(files "$change")
touch "$state/$change.applied"

case $change in
  kbdlight) systemctl --user daemon-reload; systemctl --user enable --now eyelinux-kbdlight.service ;;
  cpuidle) echo "$want" | root tee "$gov" > /dev/null ;;
  wifi-ps) root udevadm control --reload; root "$R/usr/local/lib/eyelinux/eyelinux-wifi-ps" apply ;;
esac
exec "$here/check.sh" "$change"
