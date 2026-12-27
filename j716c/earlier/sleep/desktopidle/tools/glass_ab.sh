#!/usr/bin/env bash
# glass_ab.sh: an opt-in, self-reverting A/B/A measurement of the one active
# non-default GPU cost found on this desktop: the glassy bar, which turns
# Hyprland blur on for every see-through surface (glass.lua via the
# bar-glassy toggle).  It uses only Omarchy's own reversible command:
#
#   A1  wakeobs run --seconds N          (bar glassy, as now)
#   B   omarchy bar background opaque    (bar opaque, blur off)
#       wakeobs run --seconds N
#   A2  omarchy bar background <before>  (restored)
#       wakeobs run --seconds N
#
# The bar visibly changes during B, and Hyprland reloads its config twice.
# Without --yes it only prints the plan.  The original background is restored
# on every exit path (trap), including a failed measurement or Ctrl-C.
# Run it only yourself, at a quiet moment, never as root.
#
# Usage: glass_ab.sh [--seconds N] [--out-dir DIR] [--yes]
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
OMARCHY=${OMARCHY:-omarchy}
WAKEOBS_CMD=${WAKEOBS_CMD:-"python3 -I $here/tools/wakeobs.py"}
SETTLE=${SETTLE:-5}
seconds=60
out_dir=
yes=0
while (($#)); do
	case $1 in
	--seconds) seconds=${2:-}; shift 2 ;;
	--out-dir) out_dir=${2:-}; shift 2 ;;
	--yes) yes=1; shift ;;
	*) echo "usage: glass_ab.sh [--seconds N] [--out-dir DIR] [--yes]" >&2; exit 2 ;;
	esac
done
[[ $seconds =~ ^[0-9]+$ ]] && ((seconds >= 10 && seconds <= 600)) ||
	{ echo "glass_ab: --seconds must be 10..600" >&2; exit 2; }
if [[ -z $out_dir ]]; then
	out_dir=$here/results/glass-ab-$(date +%Y%m%d-%H%M%S)
fi

if ((yes == 0)); then
	cat <<EOF
glass_ab dry run (nothing changed). With --yes it would:
  1. measure ${seconds} s with the bar as it is now
  2. run '$OMARCHY bar background opaque', wait ${SETTLE} s, measure ${seconds} s
  3. run '$OMARCHY bar background <current>', wait ${SETTLE} s, measure ${seconds} s
and write the three rate files to $out_dir.
The bar changes visibly during step 2 and is restored on any exit.
EOF
	exit 0
fi

if [[ $(id -u) == 0 ]]; then
	echo "glass_ab: refusing to run as root" >&2
	exit 2
fi
before=$($OMARCHY bar background) || { echo "glass_ab: cannot read the bar background" >&2; exit 2; }
if [[ $before != glassy ]]; then
	echo "glass_ab: the bar background is '$before', not glassy; there is nothing to compare" >&2
	exit 2
fi
mkdir -p "$out_dir" || exit 2

changed=0
restore() {
	if ((changed)); then
		if $OMARCHY bar background "$before" >/dev/null; then
			changed=0
			echo "glass_ab: bar background restored to $before"
		else
			echo "glass_ab: RESTORE FAILED; run: omarchy bar background $before" >&2
		fi
	fi
}
trap restore EXIT
trap 'exit 130' INT TERM

measure() { # label
	$WAKEOBS_CMD run --seconds "$seconds" --json >"$out_dir/$1.json" ||
		{ echo "glass_ab: measurement $1 failed" >&2; exit 1; }
}

measure A1-glassy
changed=1
$OMARCHY bar background opaque >/dev/null || { echo "glass_ab: could not set opaque" >&2; exit 1; }
sleep "$SETTLE"
measure B-opaque
restore
((changed == 0)) || exit 1
sleep "$SETTLE"
measure A2-glassy

python3 -I - "$out_dir" <<'EOF'
import json, os, sys
d = sys.argv[1]
rows = []
for name in ('A1-glassy', 'B-opaque', 'A2-glassy'):
    r = json.load(open(os.path.join(d, name + '.json')))
    m = r['mailbox_per_s']
    rows.append((name, m['gpu'], m['dcp'] + m['dcpext']))
    print('%-10s gpu %8.1f /s   display %7.1f /s' % rows[-1])
a = sorted((rows[0][1], rows[2][1]))
b = rows[1][1]
margin = max(a[1] - a[0], 0.05 * a[0])   # the A-A spread, at least 5 %
if b < a[0] - margin:
    print('B is below both A runs by more than their spread (or 5 %%): '
          'the glassy bar costs GPU wakes here (%.1f /s)' % ((a[0] + a[1]) / 2 - b))
else:
    print('B is within the A-A spread (or 5 %): no wake cost shown at this activity level')
EOF
