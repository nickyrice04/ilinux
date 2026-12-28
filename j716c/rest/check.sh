#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")"; b=0; t() { if cmp -s "$1" "$2"; then echo "ok   $3"; else echo "BAD  $3"; b=1; fi; }
t eyelinux-rest ~/.local/bin/eyelinux-rest "rest tool installed"; t eyelinux-lid ~/.local/bin/eyelinux-lid "lid handler calls it"; t eyelinux-quiet ~/.local/bin/eyelinux-quiet "silence tool installed"
echo "now: $(~/.local/bin/eyelinux-rest status 2>/dev/null | head -1)"; exit $b
