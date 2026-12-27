#!/bin/sh
# SPDX-License-Identifier: MIT
# Exercise the ane-devtools bundle in a throwaway HOME. Run inside tools/sandbox.sh
# (no network, no /dev/accel, sysfs hidden). Prints PASS/FAIL per step.
set -u
A=$1
B=$A/dist/ane-devtools-0.1.0
T=$A/work/bundle-test
rm -rf -- "$T"; mkdir -p "$T/home"
export HOME=$T/home
fails=0
ok() { echo "PASS $1"; }
bad() { echo "FAIL $1"; fails=$((fails + 1)); }
D=$HOME/.local/lib/ane-devtools

sh "$B/install.sh" > "$T/dry.log" 2>&1 && [ ! -e "$D" ] && grep -q "dry run only" "$T/dry.log" && ok "install dry run writes nothing" || bad "install dry run"
sh "$B/install.sh" --apply > "$T/apply.log" 2>&1 && grep -q "installed and verified" "$T/apply.log" && ok "install --apply" || bad "install --apply"
sh "$D/verify.sh" > /dev/null 2>&1 && ok "verify installed copy" || bad "verify installed copy"
[ "$(readlink "$HOME/.local/bin/ane-preflight")" = "$D/bin/ane-preflight" ] && ok "symlink into prefix" || bad "symlink"
"$HOME/.local/bin/ane-abi-table" "$A/evidence/abi/uapi-58.json" "$A/evidence/abi/uapi-main.json" > "$T/abi.md" && cmp -s "$T/abi.md" "$A/docs/ABI.md" && ok "abi-table reproduces docs/ABI.md" || bad "abi-table"
"$HOME/.local/bin/ane-abi-dump" "$D/share/ane-devtools/uapi/ane_accel-58.h" "$T/uapi-58.json" > /dev/null 2>&1 &&
	python3 -I -c 'import json,sys; a=json.load(open(sys.argv[1])); b=json.load(open(sys.argv[2])); sys.exit(not all(a[k]==b[k] for k in ("structs","ioctls","macros")))' "$T/uapi-58.json" "$A/evidence/abi/uapi-58.json" &&
	ok "abi-dump of shipped header matches evidence" || bad "abi-dump"
"$HOME/.local/bin/ane-compat-scan" b71="$A/work/pkg71/usr/lib/modules/7.3.0-1-71-ARCH/kernel/drivers/accel/ane" > "$T/c71.json" &&
	grep -q "27.3 26C5035r" "$T/c71.json" && ok "compat-scan finds 27.3 pin in build 71" || bad "compat-scan"
"$HOME/.local/bin/ane-preflight" > "$T/pf.json" 2>&1; rc=$?
[ "$rc" = 2 ] && grep -q "device tree not readable" "$T/pf.json" && ok "preflight exits 2 cleanly without sysfs" || bad "preflight without sysfs (rc=$rc)"
echo tamper >> "$D/libexec/abi_table.py"
sh "$D/verify.sh" > /dev/null 2>&1 && bad "verify detects tamper" || ok "verify detects tamper"
cp -R "$B" "$T/bad-bundle" && echo x >> "$T/bad-bundle/libexec/preflight.py"
ANE_DEVTOOLS_PREFIX=$T/other/ane-devtools sh "$T/bad-bundle/install.sh" --apply > /dev/null 2>&1 && bad "install refuses tampered bundle" || ok "install refuses tampered bundle"
mkdir -p "$T/foreign/ane-devtools"
ANE_DEVTOOLS_PREFIX=$T/foreign/ane-devtools sh "$B/install.sh" --apply > /dev/null 2>&1 && bad "install refuses foreign dir" || ok "install refuses foreign dir"
ANE_DEVTOOLS_PREFIX=$HOME/x sh "$B/install.sh" --apply > /dev/null 2>&1 && bad "install refuses odd prefix" || ok "install refuses odd prefix"
sh "$D/remove.sh" > /dev/null 2>&1 && [ -d "$D" ] && ok "remove dry run keeps install" || bad "remove dry run"
sh "$D/remove.sh" --apply > /dev/null 2>&1; [ ! -e "$D" ] && [ ! -e "$HOME/.local/bin/ane-preflight" ] && ok "remove --apply" || bad "remove --apply"
echo "failures=$fails"
exit "$fails"
