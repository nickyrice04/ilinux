#!/bin/bash
set -eu
umask 077
cd "$(dirname "$0")"
gcc -O3 -Wall -Werror -fPIC -mcpu=native -c sme.c -o sme.o
gcc -O3 -Wall -Werror -D_GNU_SOURCE -mcpu=native -pthread check.c sme.o -o check.new
./check.new --check
mv -T check.new check
sha256sum sme.c check.c check
gcc -O3 -Wall -Wextra -Werror -mcpu=native -fvisibility=hidden -fPIC -pthread -shared \
   -Wl,-z,now,-z,relro -Wl,--no-undefined sme.c batch.c -o batch.so.new
mv -T batch.so.new batch.so
sha256sum batch.c batch.so
