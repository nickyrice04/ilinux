#!/usr/bin/env bash
# Mutation check for tools/gpuaudit.py: every mutant must make tests/test_gpuaudit.py
# fail. Mutants are written under build/mutants (scratch). Exit 0 only if all are caught.
set -u
cd "$(dirname "$0")/.."
src=tools/gpuaudit.py
work=build/mutants
rm -rf "$work"
mkdir -p "$work"
caught=0
survived=0

mutant() { # name old new
	local name=$1 out=$work/$1.py
	if ! python3 -I - "$src" "$out" "$2" "$3" <<'EOF'
import sys
src, out, old, new = sys.argv[1:5]
t = open(src).read()
if t.count(old) != 1:
    sys.exit('anchor not unique (%d): %r' % (t.count(old), old))
open(out, 'w').write(t.replace(old, new))
EOF
	then
		echo "BAD ANCHOR $name"
		survived=$((survived + 1))
		return
	fi
	if GPUAUDIT=$out timeout 120 python3 -I -B tests/test_gpuaudit.py >/dev/null 2>&1; then
		echo "SURVIVED $name"
		survived=$((survived + 1))
	else
		echo "caught   $name"
		caught=$((caught + 1))
	fi
}

mutant unsupported-is-idle \
	"        return True, 'runtime PM disabled, so genpd counts it in use'" \
	"        return False, 'runtime PM disabled, so genpd counts it in use'"
mutant parents-not-held \
	"                if par in doms and live[p] and not live[par]:" \
	"                if False:"
mutant missing-min-state-is-gated \
	"    if d['min_state'] == 0:" \
	"    if d['min_state'] in (0, None):"
mutant no-auto-pm-ignored \
	"    if d['no_auto_pm']:" \
	"    if False:"
mutant always-on-ignored \
	"        elif d['always_on']:" \
	"        elif False:"
mutant any-server-is-compositor \
	"    compositor = sorted({c for pid, c in servers.items() if pid in gpu_clients})" \
	"    compositor = sorted(set(servers.values()))"
mutant referrers-ignored \
	"        told = bool(r['referrers']) or f.get('gpu_report_entry_prop')" \
	"        told = False"
mutant unbound-holds \
	"        return False, 'unbound'" \
	"        return True, 'unbound'"
mutant suspended-holds \
	"        return False, 'runtime-suspended'" \
	"        return True, 'runtime-suspended'"
mutant idle-threshold-flipped \
	"            ms, ' (the firmware minimum)' if ms <= FIRMWARE_IDLE_OFF_MS" \
	"            ms, ' (the firmware minimum)' if ms >= FIRMWARE_IDLE_OFF_MS"
mutant off-at-boot-always-benign \
	"            if floor(d).startswith('power-gated'):" \
	"            if True:"
mutant first-parent-only \
	"                d['parents'].append(_rel(root, pp))
                add_domain(pp)" \
	"                d['parents'].append(_rel(root, pp))
                break"

echo "mutants: $caught caught, $survived survived"
[ "$survived" -eq 0 ]
