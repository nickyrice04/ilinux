#!/bin/bash
# Writes a kernel 79 board file with the M5 Max's second video encoder switched on. INSTALLS NOTHING.
# Same properties as upstream #7966 (merged December 23 for the 14-inch M5 Max, tested there), applied to the 16-inch file.
#   ./make.sh BOARD.dtb OUT.dtb
set -euo pipefail; T=/home/omarchy/Projects/eyelinux/summit/toolchain/root/usr; export LD_LIBRARY_PATH=$T/lib
in=${1:?}; out=${2:?}; [ ! -e "$out" ] || { echo "$out exists"; exit 1; }
get() { $T/bin/fdtget "$@"; }; S=/soc@200000000; A=$S/video-encoder@2283100000; B=$S/video-encoder@23a3100000
get "$in" / compatible | tr ' ' '\n' | grep -qx apple,j716c || { echo "not a J716c board file"; exit 1; }
[ "$(get "$in" $B status)" = disabled ] || { echo "second encoder is not off in this file"; exit 1; }
[ "$(get "$in" $A power-domain-names)" = "dma pipe4 pipe5 me0 me1 perf" ] || { echo "no clock request on the first encoder: not a kernel 79 file"; exit 1; }
floor=$(get -t x "$in" $A power-domains | awk '{print $6}'); own=$(get -t x "$in" $B power-domains)
path_of() { python3 -I - "$in" "$1" "$T" <<'P'
import subprocess as sp,sys,re
t=sp.run([sys.argv[3]+'/bin/dtc','-q','-I','dtb','-O','dts',sys.argv[1]],capture_output=True,text=True,check=True).stdout
st=[]
for l in t.splitlines():
    l=l.strip()
    if l.endswith('{'):st.append(l[:-1].strip().split(':')[-1].strip())
    elif l=='};':st.pop()
    elif re.fullmatch(r'phandle = <0x0*%s>;'%sys.argv[2].lower().lstrip('0'),l):print('/'+'/'.join(x for x in st if x!='/'));break
P
}
cp "$in" "$out"; put() { $T/bin/fdtput "$@"; }
sys=$(get -t x "$in" $S/iommu@23a30a0000 power-domains)
for h in $own $sys; do p=$(path_of $h); l=$(get "$in" "$p" label); case $l in venc1-*) put -t s "$out" "$p" status okay; echo "on: $l";; *) echo "unexpected power switch $l"; rm "$out"; exit 1;; esac; done
for d in "23a30a0000 dapf" "23a3080000 auxiliary"; do set -- $d; put -t s "$out" $S/iommu@$1 reg-names dart $2; put -t s "$out" $S/iommu@$1 status okay; done
put -t x "$out" $B power-domains $own $floor; put -t s "$out" $B power-domain-names dma pipe4 pipe5 me0 me1 perf; put -t s "$out" $B status okay
diff <($T/bin/dtc -q -s -I dtb -O dts "$in") <($T/bin/dtc -q -s -I dtb -O dts "$out") || true; sha256sum "$in" "$out"
