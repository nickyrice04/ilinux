#!/bin/bash
# Rehearse apply/check/undo on a copy of the module folder. No root, nothing on the live system changes.
set -u; cd "$(dirname "$(readlink -f "$0")")/.."
export TREE=$PWD/kmod/t/tree; REL=7.3.0-1-58-ARCH; M=$TREE/usr/lib/modules/$REL; U=$M/updates; fails=0
fresh() { rm -rf "$TREE" "$PWD/state-rehearsal"; mkdir -p "$TREE/usr/lib/modules"; ln -s usr/lib "$TREE/lib"; cp -a --reflink=auto /usr/lib/modules/$REL "$TREE/usr/lib/modules/"; }
sum() { (cd "$M" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum; find . | sort | sha256sum); }
t() { local want=$1 name=$2; shift 2; "$@" > kmod/t/last.txt 2>&1; local rc=$?
      if { [ $want = ok ] && [ $rc = 0 ]; } || { [ $want = no ] && [ $rc != 0 ]; }; then echo "pass  $name"; else echo "FAIL  $name (rc $rc)"; sed 's/^/      /' kmod/t/last.txt; fails=$((fails+1)); fi; }
same() { [ "$(sum)" = "$base" ]; }
fresh; base=$(sum)
t no "check says off before"                    ./check.sh
t ok "apply"                                    ./apply.sh
t ok "check after apply"                        ./check.sh
t ok "original file untouched"                  cmp /usr/lib/modules/$REL/kernel/drivers/media/platform/apple/isp/apple-isp.ko $M/kernel/drivers/media/platform/apple/isp/apple-isp.ko
t ok "modprobe would pick updates/"             grep -q "updates/apple-isp.ko" <(modprobe -d $TREE -S $REL --show-depends apple_isp | tail -1)
cp state-rehearsal/SHA256SUMS kmod/t/s1
t ok "apply again"                              ./apply.sh
t ok "second apply kept the first saved state"  cmp kmod/t/s1 state-rehearsal/SHA256SUMS
t ok "undo"                                     ./undo.sh
t ok "undo is byte-exact, whole folder"         same
t ok "undo again"                               ./undo.sh
t ok "still byte-exact"                         same
mkdir $U; echo x > $U/other.ko
t no "refuses a foreign file in updates/"       ./apply.sh
t ok "and changed nothing"                      test ! -e $U/apple-isp.ko
rm -r $U; mkdir $U; echo x > $U/apple-isp.ko
t no "refuses someone else's apple-isp.ko"      ./apply.sh
t no "undo refuses it too"                      ./undo.sh
t ok "foreign file still there"                 grep -qx x $U/apple-isp.ko
rm -r $U
printf x >> $M/kernel/drivers/media/platform/apple/isp/apple-isp.ko
t no "refuses a changed original"               ./apply.sh
fresh; echo "alias junk:x junk" >> $M/modules.alias; damaged=$(sum)
t no "index not reproducible: apply stops"      ./apply.sh
t ok "and took its file away again"             test ! -e $U
fresh
# power cut between copying the file and indexing it
mkdir $U; cp kmod/result/apple-isp-fixed.ko $U/apple-isp.ko
t no "check notices a half-finished install"    ./check.sh
t no "apply says to undo first"                    ./apply.sh
t ok "with that message"                        bash -c "./apply.sh 2>&1 | grep -q \"run ./undo.sh\""
t ok "undo cleans a half-finished install"      ./undo.sh
t ok "byte-exact after that"                    same
fresh; mkdir $U; cp kmod/result/apple-isp-fixed.ko $U/apple-isp.ko.part
t ok "apply over a leftover temporary file"     ./apply.sh
t ok "no temporary file left"                   test ! -e $U/apple-isp.ko.part
t ok "undo"                                     ./undo.sh
t ok "byte-exact"                               same
rm -rf "$TREE" "$PWD/state-rehearsal" kmod/t/last.txt kmod/t/s1
[ $fails = 0 ] && echo "all passed" || echo "$fails failed"; exit $fails
