#!/bin/sh
# Offline. Runs only python3, one niced core. Starts no app, launcher or resolver.
cd "$(dirname "$0")" || exit 1
exec env -i HOME="$HOME" PATH=/usr/bin LANG=C.UTF-8 taskset -c 1 nice -n 19 \
    prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- python3 -IB tests/test_filebridge.py "$@"
