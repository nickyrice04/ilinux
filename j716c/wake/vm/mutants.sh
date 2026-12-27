#!/bin/bash
# Can these tests fail? Three deliberately broken builds of the module, each must be caught. The real source is not touched.
cd "$(dirname "$(readlink -f "$0")")/.."; mkdir -p build/mutant; M=module; keep=$(sha256sum < $M/lastwait.c); cp $M/lastwait.c build/lastwait.c.keep; trap 'cp build/lastwait.c.keep $M/lastwait.c; [ "$(sha256sum < $M/lastwait.c)" = "$keep" ] && echo "source restored"' EXIT
try() { local n=$1 want=$2; sed "$3" build/lastwait.c.keep > $M/lastwait.c; cmp -s build/lastwait.c.keep $M/lastwait.c && { echo "$n: the change did not apply"; return; }
  flock -w 1500 ../lab.lock ./build.sh guest > build/mutant/$n.log 2>&1 || { echo "$n: did not build"; tail -5 build/mutant/$n.log; return; }; cp result/lastwait-guest.ko build/mutant/$n.ko
  vm/one.sh mutant-$n guest ../build/mutant/$n.ko quick=1 > build/mutant/$n.out 2>&1; grep -qE "$want" build/mutant/$n.out && echo "$n: caught: $(grep -m1 -oE "$want.{0,90}" build/mutant/$n.out)" || { echo "$n: NOT CAUGHT"; tail -20 build/mutant/$n.out; }; }
try deaf 'FAIL scope' 's/if (read_sysreg(isr_el1) || tif_need_resched()) {/if (0) {/'
try blind 'FAIL load rc=-6' 's/^\t\tif (read_sysreg(isr_el1))$/\t\tif (0)/'
try sleepy 'BUG: sleeping|Invalid wait context|suspicious RCU|scheduling while' 's/^\tWRITE_ONCE(s->woken, 0);$/\tWRITE_ONCE(s->woken, 0); cpus_read_lock(); cpus_read_unlock();/'
