#!/bin/bash
# Same as ../../clock/build.sh, plus a less patient build for the fake machine test.
set -eu; cd "$(dirname "$0")"; mkdir -p work
F="-std=gnu11 -O2 -Wall -Wextra -Werror -ffp-contract=off -fstack-protector-strong -D_FORTIFY_SOURCE=3"
cc $F -pie -fPIE -Wl,-z,relro,-z,now -o clockd clockd.c -lm
cc $F -DCLOCKD_LIB -shared -fPIC -o work/libclockd.so clockd.c -lm
cc $F -DSETTLE_S=3 -o work/clockd-test clockd.c -lm
