#!/bin/bash
# Removes "neural", its library and everything it compiled. Your model files stay where they are.
. "$(dirname "$(realpath "$0")")/install/lib.sh"
s=$(state)
[ "$s" = foreign ] && die "$data or $command is not from this package. Nothing was removed."
[ "$s" = none ] && [ ! -e "$cache" ] && { echo "Not installed. Nothing to do."; exit 0; }
[ "$(readlink -f "$command")" = "$(readlink -f "$data")/neural" ] && rm -f "$command"
rm -rf "$data" "$data.new" "$data.old" "$cache"
echo "Removed."
