#!/bin/bash
# ./apply.sh   No root. Adds eyelinux-rest and two calls to it in the lid handler. Live at once. Undo with ./undo.sh.
set -euo pipefail; cd "$(dirname "$(readlink -f "$0")")"; B=~/.local/bin; mkdir -p saved
sum() { sha256sum < "$1" | cut -c1-64; }
[ "$(sum $B/eyelinux-lid)" = "$(sum eyelinux-lid)" ] || { [ "$(sum $B/eyelinux-lid)" = aeb31d751bddd88a$(sum ../../../lid/eyelinux-lid | cut -c17-) ] && [ "$(sum $B/eyelinux-lid)" = "$(sum ../../../lid/eyelinux-lid)" ] || { echo "STOP: the lid handler is not the version this was written for"; exit 1; }; cp -p $B/eyelinux-lid saved/eyelinux-lid; }
[ ! -e $B/eyelinux-rest ] || [ "$(sum $B/eyelinux-rest)" = "$(sum eyelinux-rest)" ] || [ -e saved/installed ] || { echo "STOP: $B/eyelinux-rest exists already"; exit 1; }
install -m 755 eyelinux-rest $B/.eyelinux-rest.new; mv $B/.eyelinux-rest.new $B/eyelinux-rest; install -m 755 eyelinux-lid $B/.eyelinux-lid.new; mv $B/.eyelinux-lid.new $B/eyelinux-lid; date > saved/installed; ./check.sh
