#!/usr/bin/env bash
# Mutation check for tools/wakeobs.py: every mutant must make tests/test_wakeobs.py
# fail. Mutants are written under build/mutants (scratch). Exit 0 only if all are caught.
set -u
cd "$(dirname "$0")/.."
src=tools/wakeobs.py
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
	if WAKEOBS=$out timeout 120 python3 -I -B tests/test_wakeobs.py >/dev/null 2>&1; then
		echo "SURVIVED $name"
		survived=$((survived + 1))
	else
		echo "caught   $name"
		caught=$((caught + 1))
	fi
}

mutant dcpext-as-dcp \
	"    (re.compile(r'^apple,(t[0-9]+-)?dcpext[0-9]*\$'), 'dcpext')," \
	"    (re.compile(r'^apple,(t[0-9]+-)?dcpext[0-9]*\$'), 'dcp'),"
mutant unanchored-dcp-first \
	"    (re.compile(r'^apple,(t[0-9]+-)?dcpext[0-9]*\$'), 'dcpext'),
    (re.compile(r'^apple,(t[0-9]+-)?dcp\$'), 'dcp')," \
	"    (re.compile(r'^apple,(t[0-9]+-)?dcp'), 'dcp'),
    (re.compile(r'^apple,(t[0-9]+-)?dcpext[0-9]*\$'), 'dcpext'),"
mutant args-read-as-phandles \
	"            i += 1 + (n[0] if n else 0)" \
	"            i += 1"
mutant only-first-mailbox \
	"            i += 1 + (n[0] if n else 0)" \
	"            i = len(cells)"
mutant send-counted \
	"MBOX_IRQ = re.compile(r'^([0-9a-f]+)\.([A-Za-z0-9_,+-]+?)-recv\$')" \
	"MBOX_IRQ = re.compile(r'^([0-9a-f]+)\.([A-Za-z0-9_,+-]+?)-(recv|send)\$')"
mutant first-cpu-only \
	"            total += int(tok)" \
	"            total = int(tok) if total == 0 else total"
mutant unmapped-dropped \
	"            role = 'other'
            unmapped += 1" \
	"            continue"
mutant no-backwards-check \
	"        if d < 0:
            raise ValueError('a mailbox counter went backwards: not the same boot')" \
	"        pass"
mutant wrong-denominator \
	"        rates[role] = d / secs" \
	"        rates[role] = d / a['uptime']"
mutant no-client-dedupe \
	"            if ident in clients:
                continue" \
	"            if False:
                continue"
mutant unitless-engine-values \
	"    if len(p) == 2 and p[1] == 'ns' and p[0].isdigit():" \
	"    if p and p[0].isdigit():"
mutant role-leaks-comm \
	"                role = COMM_ROLES.get(comm, 'other')" \
	"                role = COMM_ROLES.get(comm, comm)"
mutant new-clients-counted \
	"        for cid in sorted(set(before) & set(after)):" \
	"        for cid in sorted(set(after)):"
mutant sleeps-twice \
	"    time.sleep(args.seconds)" \
	"    time.sleep(args.seconds)
    time.sleep(args.seconds)"
mutant no-upper-bound \
	"MIN_SECONDS, MAX_SECONDS = 1.0, 3600.0" \
	"MIN_SECONDS, MAX_SECONDS = 1.0, 1e9"

echo "mutants caught $caught, survived $survived"
[ "$survived" -eq 0 ]
