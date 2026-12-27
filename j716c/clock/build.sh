#!/bin/bash
set -eu; cd "$(dirname "$0")"
F="-std=gnu11 -O2 -Wall -Wextra -Werror -ffp-contract=off -fstack-protector-strong -D_FORTIFY_SOURCE=3"
cc $F -pie -fPIE -Wl,-z,relro,-z,now -o clockd clockd.c -lm
cc $F -DCLOCKD_LIB -shared -fPIC -o work/libclockd.so clockd.c -lm
