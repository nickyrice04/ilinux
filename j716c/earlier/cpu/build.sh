#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
python3 -I -B generate.py
src="$HOME/eyelinux/benchmarks/src"
echo "51d499360fa5637becf70b39e41215f24df3b9ffb957e38370788cbf6f7bb86f  $src/cpubench.c" | sha256sum -c -
cc -O3 -mcpu=native -pthread -Wall -Wextra -Werror -I"$src" work.c -o work.new
./work.new --check
mv -T work.new work
sha256sum work.c rotate.h work
