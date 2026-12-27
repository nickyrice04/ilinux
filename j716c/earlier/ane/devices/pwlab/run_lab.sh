#!/bin/bash
# SPDX-License-Identifier: MIT
# Isolated PipeWire + WirePlumber camera lab. Synthetic sources and a synthetic
# sysfs/udev tree only: inside the sandbox there is no real /dev/video*, /dev/snd
# or /dev/accel node, no real /sys, no /run/user (so no session bus, PipeWire or
# portal socket), no /home except the lab paths, no network, a fake hostname
# and machine-id. Nothing is installed and the live session is not touched.
# SYSTEMD_DEVICE_VERIFY_SYSFS=0 (systemd's test knob) lets libudev accept the
# synthetic /sys, which is a plain directory rather than a sysfs mount.
#
#   run_lab.sh [OUTDIR]        build client and roots, run every scenario
#   ONLY=live-layout run_lab.sh   one scenario, no evaluation (debugging)
# Every scenario runs three times: no rule, the prefix rule
# (devices/fixes/51-apple-m2m-not-cameras.conf) and the exact-name rule
# (devices/m2m-rule/51-apple-m2m-exact.conf). match_rules.c then asks
# WirePlumber's own matcher about a list of names, and opens the merged
# WirePlumber configuration with and without the exact rule (system drop-ins
# plus the user's WirePlumber drop-ins, bound read-only) to show that every
# other section is unchanged. Only hashes of the merged sections are written.
# With OUTDIR, scratch goes to OUTDIR/work and parsed results to OUTDIR/pwlab-<UTC>/.
# Without it (inside the summit/ane tree) they go to work/pwlab and
# evidence/devices/pwlab-<UTC>/. Raw daemon logs stay in the scratch directory.
set -eu
PWLAB=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
RULE_prefix=$PWLAB/../fixes/51-apple-m2m-not-cameras.conf
RULE_exact=$PWLAB/../m2m-rule/51-apple-m2m-exact.conf
USER_WP=${XDG_CONFIG_HOME:-$HOME/.config}/wireplumber/wireplumber.conf.d
if [ $# -ge 1 ]; then
	mkdir -p "$1"
	OUT=$(cd "$1" && pwd)
	W=$OUT/work
	E=$OUT/pwlab-$(date -u +%Y%m%dT%H%M%SZ)
else
	A=$(cd "$PWLAB/../.." && pwd)
	W=$A/work/pwlab
	E=$A/evidence/devices/pwlab-$(date -u +%Y%m%dT%H%M%SZ)
fi
mkdir -p "$W" "$E"
CPU="nice -n 19"
[ "$(nproc)" -ge 12 ] && CPU="$CPU taskset -c 9-11"
for tool in bwrap gcc pkg-config pipewire wireplumber dbus-daemon gdbus spa-json-dump /usr/lib/xdg-permission-store; do
	command -v "$tool" >/dev/null || { echo "missing $tool" >&2; exit 2; }
done

$CPU gcc -O1 -Wall -Wextra -Wno-unused-parameter -o "$W/lab_client" "$PWLAB/lab_client.c" \
	$(pkg-config --cflags --libs libpipewire-0.3)
$CPU gcc -O1 -Wall -Wextra -Wno-unused-parameter -o "$W/match_rules" "$PWLAB/match_rules.c" \
	$(pkg-config --cflags --libs wireplumber-0.5)
$CPU python3 -I -B "$PWLAB/mkroot.py" "$W/roots" >/dev/null

sbx() { # ROOTDIR EXTRA-BWRAP-ARGS... -- COMMAND..., uses $LAB
	local R=$1 f devbinds=() extra=()
	shift
	while [ "$1" != -- ]; do extra+=("$1"); shift; done
	shift
	for f in "$R"/devfiles/*; do devbinds+=(--bind "$f" "/dev/$(basename "$f")"); done
	timeout 90 $CPU bwrap \
		--ro-bind /usr /usr --symlink usr/lib /lib --symlink usr/bin /bin --symlink usr/bin /sbin \
		--ro-bind /etc /etc --ro-bind "$LAB/machine-id" /etc/machine-id \
		--dev /dev "${devbinds[@]}" --proc /proc \
		--ro-bind "$R/root/sys" /sys \
		--tmpfs /run --perms 0700 --dir /run/lab --ro-bind "$R/root/run/udev" /run/udev \
		--tmpfs /tmp --tmpfs /var --tmpfs /home --tmpfs /mnt --tmpfs /srv --tmpfs /opt --tmpfs /root \
		--ro-bind "$PWLAB" "$PWLAB" --ro-bind "$W/lab_client" "$W/lab_client" \
		--ro-bind "$W/match_rules" "$W/match_rules" --bind "$LAB" "$LAB" "${extra[@]}" \
		--unshare-all --hostname lab --die-with-parent --new-session --clearenv \
		--setenv PATH /usr/bin --setenv LANG C.UTF-8 --setenv HOME "$LAB/home" \
		--setenv SYSTEMD_DEVICE_VERIFY_SYSFS 0 \
		--setenv XDG_RUNTIME_DIR /run/lab --setenv XDG_CONFIG_HOME "$LAB/config" \
		--setenv XDG_DATA_HOME "$LAB/data" --setenv XDG_STATE_HOME "$LAB/state" \
		"$@"
}

lab_run() { # ROOTDIR, uses $LAB
	set +e
	sbx "$1" -- /bin/bash "$PWLAB/inner.sh" "$LAB" "$W/lab_client" "$PWLAB"
	echo "$?" >"$LAB/out/exit"
	set -e
}

new_lab() { # NAME
	LAB=$W/$1
	rm -rf "$LAB"
	mkdir -p "$LAB"/{home,data,state,out} "$LAB/config/wireplumber/wireplumber.conf.d"
	echo 1ab0000000000000000000000000000f >"$LAB/machine-id"
}

for slug in $(python3 -I -c 'import json,sys; print(" ".join(m["slug"] for m in json.load(open(sys.argv[1]))))' \
	"$W/roots/scenarios.json"); do
	[ -n "${ONLY:-}" ] && [ "$slug" != "$ONLY" ] && continue
	for rule in off prefix exact; do
		new_lab "run-$slug-rule-$rule"
		cp "$PWLAB/wpconf/wireplumber/wireplumber.conf.d/90-lab.conf" "$LAB/config/wireplumber/wireplumber.conf.d/"
		case $rule in
		prefix) cp "$RULE_prefix" "$LAB/config/wireplumber/wireplumber.conf.d/" ;;
		exact) cp "$RULE_exact" "$LAB/config/wireplumber/wireplumber.conf.d/" ;;
		esac
		lab_run "$W/roots/$slug"
	done
done
if [ -n "${ONLY:-}" ]; then rmdir "$E"; exit 0; fi
# Client-permission run: same sandbox, v4l2 monitor off, so WirePlumber never
# meets a device it cannot create and the portal policy is tested on its own.
new_lab run-views
cp "$PWLAB/wpconf/wireplumber/wireplumber.conf.d/90-lab.conf" "$PWLAB/wpconf/92-lab-no-v4l2.conf" \
	"$RULE_exact" "$LAB/config/wireplumber/wireplumber.conf.d/"
lab_run "$W/roots/live-layout"

# WirePlumber's matcher on the probe names, once per rule file.
for rule in prefix exact; do
	new_lab "match-$rule"
	src=RULE_$rule
	cp "${!src}" "$LAB/rule.conf"
	cp "$W/roots/names.tsv" "$LAB/names.tsv"
	sbx "$W/roots/live-layout" -- /bin/sh -c '"$1" names "$2/rule.conf" <"$2/names.tsv" >"$2/out/names.tsv" 2>"$2/out/err.txt"; echo $? >"$2/out/exit"' \
		sh "$W/match_rules" "$LAB"
done

# Merged configuration: A = system drop-ins + the user's WirePlumber drop-ins,
# B = A + the exact rule, C = system drop-ins + the exact rule only. The user's
# files are bound read-only (links resolved), never copied; only per-section
# hashes leave the sandbox.
SECTIONS=$(for f in /usr/share/wireplumber/wireplumber.conf /usr/share/wireplumber/wireplumber.conf.d/*.conf \
	/etc/wireplumber/wireplumber.conf.d/*.conf "$USER_WP"/*.conf "$RULE_exact"; do
	[ -e "$f" ] && spa-json-dump "$f" 2>/dev/null
done | python3 -I -c 'import json, sys
keys = set()
dec, text, i = json.JSONDecoder(), sys.stdin.read(), 0
while i < len(text):
    while i < len(text) and text[i].isspace():
        i += 1
    if i >= len(text):
        break
    doc, i = dec.raw_decode(text, i)
    keys.update(doc)
print(" ".join(sorted(keys)))')
for cfg in A B C; do
	new_lab "config-$cfg"
	binds=()
	if [ "$cfg" != C ] && [ -d "$USER_WP" ]; then
		for f in "$USER_WP"/*.conf; do
			[ -e "$f" ] || continue
			binds+=(--ro-bind "$(readlink -f "$f")" "$LAB/config/wireplumber/wireplumber.conf.d/$(basename "$f")")
		done
	fi
	[ "$cfg" != A ] && cp "$RULE_exact" "$LAB/config/wireplumber/wireplumber.conf.d/"
	sbx "$W/roots/live-layout" "${binds[@]}" -- /bin/bash -c '
		"$1" sections $3 >"$2/out/sections.tsv" 2>"$2/out/err.txt"
		echo $? >"$2/out/exit"
		ls "$2/config/wireplumber/wireplumber.conf.d" >"$2/out/fragments.txt"' bash "$W/match_rules" "$LAB" "$SECTIONS"
done
python3 -I -B "$PWLAB/evaluate.py" "$W" "$E"
