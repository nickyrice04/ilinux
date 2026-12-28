#!/bin/bash
# Daily sleep with the lid. Installing it changes nothing by itself: sleep stays off until a kernel is allowed, and never works on 58.
#   ./apply.sh install   the pieces (asks for sudo)
#   ./apply.sh allow     on the kernel running now, after its sleep tests passed: a closed lid on battery may really sleep
#   ./apply.sh deny      real sleep off again at once, closed lid pauses apps as before
#   ./apply.sh undo      deny, and remove the pieces
#   ./apply.sh check
set -euo pipefail; cd "$(dirname "$(readlink -f "$0")")"; L=/usr/local/lib/eyelinux; U=/etc/systemd/system; B=~/.local/bin; K=/etc/eyelinux/sleep-kernels; REST=../../rest
# the user's part, in this order: the light program must know the lid's signals before the lid handler sends them
mine=($REST/../idle/kbdlight/eyelinux-kbdlight $REST/eyelinux-quiet $REST/../lid/eyelinux-closed eyelinux-rest eyelinux-sleep $REST/eyelinux-lid)
new=(sleep-allow:$L/sleep-allow:755 sleep-radios:$L/sleep-radios:755 eyelinux-sleep-allow.service:$U/eyelinux-sleep-allow.service:644 sleep-radios.conf:$U/systemd-suspend.service.d/20-eyelinux-radios.conf:644)
deny() { [ ! -e $K ] || { sudo cp $K /tmp/sleep-kernels.old; sudo rm $K; }; sudo $L/sleep-allow; }
case ${1:-} in
  install) for x in "${new[@]}"; do IFS=: read -r a b m <<< "$x"; [ ! -e "$b" ] || cmp -s "$a" "$b" || grep -q -i eyelinux "$b" || { echo "STOP: $b exists and is not ours"; exit 1; }; sudo install -D -m "$m" -o root -g root "$a" "$b"; done
    mkdir -p saved; for f in "${mine[@]}"; do n=${f##*/}; [ -e "saved/$n" ] || [ ! -e "$B/$n" ] || cp "$B/$n" "saved/$n"; done
    for f in "${mine[@]}"; do n=${f##*/}; cmp -s "$f" "$B/$n" && continue; install -m 755 "$f" "$B/.$n.new"; mv "$B/.$n.new" "$B/$n"; [ $n != eyelinux-kbdlight ] || systemctl --user restart eyelinux-kbdlight; done; install -m 755 eyelinux-rest $REST/eyelinux-rest
    sudo systemctl daemon-reload; sudo systemctl enable -q eyelinux-sleep-allow.service; echo "installed. Real sleep allowed on: $([ -e $K ] && xargs < $K || echo no kernel)";;
  allow) r=$(uname -r); [ "$r" != 7.3.0-1-58-ARCH ] || { echo "STOP: never on 58"; exit 1; }
    f=$(ls ../sleep/results/"$(cut -c1-8 /proc/sys/kernel/random/boot_id)"/*-timed.json 2>/dev/null | head -1); [ -n "$f" ] && grep -q '"result": "PASS"' "$f" || { echo "STOP: no passed real sleep in this start"; exit 1; }
    sudo install -d /etc/eyelinux; { cat $K 2>/dev/null || true; echo "$r"; } | sort -u | sudo tee $K.new >/dev/null; sudo mv $K.new $K; sudo $L/sleep-allow;;
  deny) deny;;
  undo) deny; sudo systemctl disable -q eyelinux-sleep-allow.service; for x in "${new[@]}"; do IFS=: read -r a b m <<< "$x"; sudo rm -f "$b"; done; sudo systemctl daemon-reload; rm -f $B/eyelinux-sleep $B/eyelinux-quiet
    for n in eyelinux-lid eyelinux-rest eyelinux-closed eyelinux-kbdlight; do [ ! -e "saved/$n" ] || { install -m 755 "saved/$n" "$B/.$n.new"; mv "$B/.$n.new" "$B/$n"; }; done; systemctl --user restart eyelinux-kbdlight; echo "removed, the lid pauses apps on battery as before December 27";;
  check) bad=0; t() { if cmp -s "$1" "$2"; then echo "ok   $2"; else echo "BAD  $2"; bad=1; fi; }; for x in "${new[@]}"; do IFS=: read -r a b m <<< "$x"; t "$a" "$b"; done; for f in "${mine[@]}"; do t "$f" "$B/${f##*/}"; done
    systemctl is-enabled -q eyelinux-sleep-allow.service && echo "ok   starts with the Mac" || { echo "BAD  eyelinux-sleep-allow.service is off"; bad=1; }
    echo "allowed kernels: $([ -e $K ] && xargs < $K || echo none)"; echo "now: $($B/eyelinux-sleep can || true)"; exit $bad;;
  *) sed -n 2,7p "$0"; exit 2;;
esac
