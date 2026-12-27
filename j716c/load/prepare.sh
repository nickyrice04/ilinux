#!/bin/bash
# prepare.sh: test files for the busy-machine tests, 7.3 GB in ./scratch (or in $LAB_FILES). A compile needs only the first: ./prepare.sh small makes 1 GB.
# ./prepare.sh clean removes only the files made here and the leftovers of busy.py, and waits for the lock so that no running test loses them.
set -eu; cd "$(dirname "$(realpath "$0")")"; S=${LAB_FILES:-scratch}; mkdir -p "$S"; S=$(realpath "$S")
[ "$S" != / ] && [ "$S" != "$HOME" ] || { echo "refusing to use $S"; exit 2; }
if [ "${1:-}" = clean ]; then [ "${LAB:-}" ] || exec flock -w 3000 ../lab.lock env LAB=1 "./$(basename "$0")" clean
  cd "$S"; find big.bin text.tar tree out load.err stack.out save.txt -delete 2>/dev/null || true; exit 0; fi
KT=/home/omarchy/Projects/eyelinux/summit/sleep/upstream/src58/linux-84734bd09c79f298a478c7483a1ba611621d6964
if [ "${1:-}" = small ]; then N=1073741824; REST=true; DONE=$S/big.bin; else N=4294967296; REST="cp -r $KT tree; tar -cf text.tar tree"; DONE=$S/text.tar; fi
[ -s "$DONE" ] || exec flock -w 3000 ../lab.lock systemd-run --user --scope -q -p MemoryMax=8G -p MemorySwapMax=0 -p TasksMax=64 -- timeout 200 bash -c "cd '$S'; head -c $N /dev/zero | openssl enc -aes-128-ctr -pass pass:x -nosalt -pbkdf2 2>/dev/null > big.bin; $REST"
