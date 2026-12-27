#!/bin/bash
# Can build 58 still use the Touch ID state after build 100 wrote to it? Compares the driver's sources. Reads project files only, never the state files.
cd "$(dirname "$(readlink -f "$0")")/../.." || exit 1
A=camera/kmod/src; B=next100/dl/source/x; D=drivers/soc/apple; bad=0
say() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "LOOK $2"; bad=1; fi; }
same() { cmp -s "$A/$1" "$B/$1"; say $? "identical: $1"; }
part() { [ -n "$(sed -n "$2" "$A/$1")" ] && diff -q <(sed -n "$2" "$A/$1") <(sed -n "$2" "$B/$1") > /dev/null; say $? "same $3: $1"; }
same $D/keybag.rs; same $D/keybag_identity.rs; same tools/aurora-sep/HOST-STATE.md; same tools/aurora-sep/host-state-check.py
c() { grep -E '^ *(pub(\(crate\))? )?const ' "$1/$2" | sed 's/^ *//' | sort; }
for f in store.rs xart_store.rs xart_guard.rs catacomb.rs; do
  gone=$(comm -23 <(c $A $D/$f) <(c $B $D/$f)); new=$(comm -13 <(c $A $D/$f) <(c $B $D/$f)); [ -z "$gone" ]; say $? "every constant of 58 unchanged: $f ($(c $A $D/$f | wc -l) in 58)"; [ -z "$gone" ] || sed 's/^/       58:  /' <<< "$gone"; [ -z "$new" ] || sed 's/^/       only in 100: /' <<< "$new"; done
for p in xart_guard xarm_trace; do M58=/usr/lib/modules/7.3.0-1-58-ARCH/kernel/$D/apple-sep.ko; M=next100/dl/pkg/x/usr/lib/modules/7.3.0-1-100-ARCH/kernel/$D/apple-sep.ko
  a=$(modinfo -p $M58 | grep "^$p:"); b=$(modinfo -p $M | grep "^$p:"); [ -n "$a" ] && [ "$a" = "$b" ]; say $? "driver setting $p means the same: ${b:0:120}"; done
python3 -IB next100/tests/rustfn.py $A/$D $B/$D store.rs xart_store.rs xart_guard.rs catacomb.rs
echo "names of state files: 58 / 100"; for t in $A $B; do grep -hoE '(aurora-sep|apple-sep-catacomb)-[a-z{][a-zA-Z0-9{}_.-]*' $t/$D/*.rs | sort -u | xargs; done
exit $bad
