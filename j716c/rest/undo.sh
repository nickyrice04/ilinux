#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")"; B=~/.local/bin; [ -e saved/eyelinux-lid ] || { echo "nothing to undo"; exit 0; }
[ -x $B/eyelinux-rest ] && $B/eyelinux-rest thaw stop
cmp -s $B/eyelinux-lid eyelinux-lid || { echo "STOP: the lid handler was edited after installation"; exit 1; }
cp -p saved/eyelinux-lid $B/.eyelinux-lid.new && mv $B/.eyelinux-lid.new $B/eyelinux-lid && rm -f $B/eyelinux-rest saved/installed && echo "Undone."
