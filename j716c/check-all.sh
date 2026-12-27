#!/bin/bash
# Is everything installed since December 23 still in place and working? Changes nothing. A few seconds.
cd "$(dirname "$(readlink -f "$0")")"; bad=0
one() { local n=$1 out rc; shift; out=$("$@" 2>&1); rc=$?; if [ $rc = 0 ]; then printf 'ok   %s\n' "$n"; else printf 'BAD  %s\n%s\n' "$n" "$(tail -6 <<< "$out" | sed 's/^/       /')"; bad=1; fi; }
one "clocks and heat"              clock/check.sh
one "faster program starts"        launch/check.sh
one "crash protection"             memory/check.sh
one "apps rest with the lid shut"  rest/check.sh
one "camera driver"                camera/check.sh
one "palm rejection"               palm/check.sh
one "video export"               export/check.sh
one "builds give way"              load/yield/check.sh
one "keyboard light"               idle/check.sh kbdlight
one "time at startup"              clocktime/check.sh
one "monthly file check"           systemctl is-enabled btrfs-scrub@-.timer
[ ! -e "$HOME/.local/state/eyelinux/light/files" ] || one "automatic brightness" light/check.sh
[ ! -e /usr/local/lib/eyelinux-video ] || one "video on the chip" video/check.sh
f=$(systemctl --failed --no-legend --plain; systemctl --user --failed --no-legend --plain); if [ -z "$f" ]; then echo "ok   no failed services"; else echo "BAD  failed services: $f"; bad=1; fi
[ $bad = 0 ] && echo "All good." || echo "Something needs a look, see BAD above."; exit $bad
