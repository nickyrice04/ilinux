#!/bin/bash
# Plant one fault at a time in a copy of tools/extaudit.py and check that
# tests/test_extaudit.py fails for each. Copies go to build/mutants/ (removed).
#   nice -n 19 bash tests/mutate.sh
set -u
T=$(cd "$(dirname "$0")/.." && pwd)
M="$T/build/mutants"
rm -rf "$M"; mkdir -p "$M"
caught=0; survived=0
mutant() {   # name, python expression that edits s (the source text)
	local name=$1 edit=$2 f="$M/$1.py"
	python3 -I -c "import sys
s = open(sys.argv[1]).read()
t = $edit
assert t != s, 'mutant $name did not apply'
open(sys.argv[2], 'w').write(t)" "$T/tools/extaudit.py" "$f" || { echo "mutant $name: NOT APPLIED"; survived=$((survived+1)); return; }
	if EXTAUDIT="$f" python3 -I -B "$T/tests/test_extaudit.py" >/dev/null 2>&1; then
		echo "mutant $name: SURVIVED"; survived=$((survived+1))
	else
		echo "mutant $name: caught"; caught=$((caught+1))
	fi
}
mutant always-on-counts   "s.replace(\"and not v.get('always_on')]\", ']')"
mutant darts-are-power    "s.replace(\"if mbox == 'suspended':\", \"if mbox == 'suspended' and not any(v == 'active' for v in (p.get('dart_rpm') or {}).values()):\")"
mutant failed-is-benign   "s.replace(\"r'deferring|\", \"r'failed|deferring|\")"
mutant warn-retry-fails   "s.replace(\"|; retrying\$')\", \"')\")"
mutant shared-attributed  "s.replace(\"(reasons if v.get('shared') else held)\", 'held')"
mutant genpd-index-off    "s.replace(\"'genpd:%d:%s' % (idx, dev)\", \"'genpd:%d:%s' % (idx + 1, dev)\")"
mutant no-piodma-darts    "s.replace(\"if (node / 'piodma').is_dir():\", 'if False:')"
mutant first-state-wins   "s.replace(\"if p:\n            rec['hard']\", \"if p and rec['hard'] is None:\n            rec['hard']\")"
mutant phandle-args-off   "s.replace(\"i += 1 + _ncells(target, cells_prop)\", 'i += 2')"
mutant hpd-ignored        "s.replace(\"rec['hpd'] = int(h.group(1))\", 'pass')"
mutant ctrl-not-held      "s.replace(\"if ctrl == 1:\", 'if False:')"
mutant hdmi-as-usbc       "s.replace(\"kind = 'internal' if not ext else ('hdmi' if hdmi else 'usb-c')\", \"kind = 'internal' if not ext else 'usb-c'\")"
rm -rf "$M"
echo "$caught caught, $survived survived"
[ "$survived" -eq 0 ]
