#!/bin/sh
# SPDX-License-Identifier: MIT
# Exercise the device-readiness bundle in a throwaway HOME. Run inside
# tools/sandbox.sh (no network, sysfs hidden, read-only root apart from work/ and
# evidence/). Prints PASS/FAIL per step. Usage: test_bundle.sh SUMMIT_ANE_DIR
set -u
A=$1
B=$A/dist/device-readiness-0.1.0
T=$A/work/device-bundle-test
rm -rf -- "$T"; mkdir -p "$T/home"
export HOME=$T/home XDG_CONFIG_HOME=$T/home/.config XDG_STATE_HOME=$T/home/.local/state \
	XDG_DATA_HOME=$T/home/.local/share XDG_CACHE_HOME=$T/home/.cache
unset DEVICE_READINESS_PREFIX DEVICE_READINESS_BINDIR
mkdir -p "$XDG_CONFIG_HOME"
case $HOME in "$T"/*) ;; *) echo "HOME is not the throwaway directory; stopping" >&2; exit 99 ;; esac
fails=0
ok() { echo "PASS $1"; }
bad() { echo "FAIL $1"; fails=$((fails + 1)); }
D=$HOME/.local/lib/device-readiness
BIN=$HOME/.local/bin

sh "$B/install.sh" > "$T/dry.log" 2>&1 && [ ! -e "$D" ] && grep -q "dry run only" "$T/dry.log" && ok "install dry run writes nothing" || bad "install dry run"
sh "$B/install.sh" --apply > "$T/apply.log" 2>&1 && grep -q "installed and verified" "$T/apply.log" && ok "install --apply" || bad "install --apply"
sh "$D/verify.sh" > /dev/null 2>&1 && ok "verify installed copy" || bad "verify installed copy"
n=0; for t in device-readiness device-readiness-lab device-readiness-selftest chromium-pipewire-camera; do
	[ "$(readlink "$BIN/$t")" = "$D/bin/$t" ] && n=$((n + 1)); done
[ "$n" = 4 ] && ok "4 symlinks into the prefix" || bad "symlinks ($n/4)"
[ "$("$BIN/device-readiness" --version)" = "readiness.py 0.1.0" ] && ok "device-readiness --version" || bad "--version"
"$BIN/device-readiness-selftest" "$T/selftest" > "$T/selftest.log" 2>&1 &&
	[ "$(grep -cE '^(13/13 passed|12/12 pass|13/13 pass)$' "$T/selftest.log")" = 3 ] &&
	ok "installed selftests: readiness 13/13, drift 12/12, opt-in 13/13" || bad "installed selftests"
"$BIN/device-readiness" > "$T/nosys.json" 2>&1; rc=$?
[ "$rc" = 2 ] && grep -q "not an Apple silicon device tree" "$T/nosys.json" && ok "check exits 2 cleanly without sysfs" || bad "check without sysfs (rc=$rc)"
"$BIN/device-readiness" check --root "$T/selftest/test_readiness/case00" > /dev/null 2>&1 && ok "check on a fixture root from the installed copy" || bad "check on fixture"
"$BIN/device-readiness" baseline --root "$T/selftest/test_readiness/case00" --out "$T/bl.json" > /dev/null 2>&1 &&
	"$BIN/device-readiness" drift --root "$T/selftest/test_readiness/case00" --baseline "$T/bl.json" > /dev/null 2>&1 &&
	ok "baseline then drift: no drift" || bad "baseline/drift"
"$BIN/chromium-pipewire-camera" status > "$T/status.log" 2>&1 && grep -q "off (Chromium default" "$T/status.log" && ok "opt-in status in throwaway HOME" || bad "opt-in status"
printf -- '--enable-features=OverlayScrollbar\n' > "$XDG_CONFIG_HOME/chromium-flags.conf"
"$BIN/chromium-pipewire-camera" enable --apply > /dev/null 2>&1 &&
	grep -qx -- '--enable-features=OverlayScrollbar,WebRtcPipeWireCamera' "$XDG_CONFIG_HOME/chromium-flags.conf" && ok "opt-in enable merges" || bad "opt-in enable"
sh "$D/remove.sh" --apply > "$T/rm-refused.log" 2>&1 && bad "remove refuses while an opt-in is active" ||
	{ grep -q "still recorded" "$T/rm-refused.log" && [ -d "$D" ] && ok "remove refuses while an opt-in is active" || bad "remove refusal message"; }
"$BIN/chromium-pipewire-camera" disable --apply > /dev/null 2>&1 &&
	[ "$(cat "$XDG_CONFIG_HOME/chromium-flags.conf")" = "--enable-features=OverlayScrollbar" ] && ok "opt-in disable restores the file" || bad "opt-in disable"
echo tamper >> "$D/libexec/device-readiness/readiness.py"
sh "$D/verify.sh" > /dev/null 2>&1 && bad "verify detects tamper" || ok "verify detects tamper"
cp -R "$B" "$T/bad-bundle" && echo x >> "$T/bad-bundle/libexec/device-readiness/readiness.py"
DEVICE_READINESS_PREFIX=$T/other/device-readiness sh "$T/bad-bundle/install.sh" --apply > /dev/null 2>&1 && bad "install refuses tampered bundle" || ok "install refuses tampered bundle"
mkdir -p "$T/foreign/device-readiness"
DEVICE_READINESS_PREFIX=$T/foreign/device-readiness sh "$B/install.sh" --apply > /dev/null 2>&1 && bad "install refuses foreign dir" || ok "install refuses foreign dir"
DEVICE_READINESS_PREFIX=$HOME/x sh "$B/install.sh" --apply > /dev/null 2>&1 && bad "install refuses odd prefix" || ok "install refuses odd prefix"
ln -s /usr/bin/true "$BIN/unrelated-tool"
sh "$D/remove.sh" > /dev/null 2>&1 && [ -d "$D" ] && ok "remove dry run keeps install" || bad "remove dry run"
sh "$D/remove.sh" --apply > /dev/null 2>&1
[ ! -e "$D" ] && [ ! -e "$BIN/device-readiness" ] && [ ! -e "$BIN/chromium-pipewire-camera" ] && [ -L "$BIN/unrelated-tool" ] &&
	ok "remove --apply deletes prefix and own links only" || bad "remove --apply"
echo "failures=$fails"
exit "$fails"
