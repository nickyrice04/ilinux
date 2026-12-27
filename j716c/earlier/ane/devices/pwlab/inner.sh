#!/bin/bash
# SPDX-License-Identifier: MIT
# Runs inside the lab sandbox only (started by run_lab.sh). Starts a private
# session bus, xdg-permission-store, PipeWire and WirePlumber, records what the
# lab can see, runs the lab client as native and portal clients, then stops.
# Usage: inner.sh LABDIR CLIENT PWLABDIR
set -u
LAB=$1 CLIENT=$2 PWLAB=$3
OUT=$LAB/out
mkdir -p "$OUT" "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
PIDS=()

stop_all() {
	local p
	for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null; done
	wait 2>/dev/null
}
trap stop_all EXIT

wait_for() { # CONDITION [TENTHS]
	local i
	for ((i = 0; i < ${2:-100}; i++)); do
		eval "$1" && return 0
		sleep 0.1
	done
	echo "timeout: $1" >>"$OUT/errors.txt"
	return 1
}

# 1. What the sandbox exposes: no real video, sound or accelerator node, no
#    session sockets. /sys and /run/udev are the synthetic fixture.
{
	echo "dev: $(ls /dev | tr '\n' ' ')"
	for f in /dev/*; do [ -c "$f" ] && echo "chardev: $f"; done
	echo "run: $(ls -A /run | tr '\n' ' ')"
	echo "hostname: $(cat /proc/sys/kernel/hostname)"
	echo "video4linux: $(ls /sys/class/video4linux | tr '\n' ' ')"
} >"$OUT/isolation.txt"

# 2. Private bus and permission store (data under the lab's XDG_DATA_HOME).
sed "s|@BUS@|$XDG_RUNTIME_DIR/bus|" "$PWLAB/bus.conf.in" >"$LAB/bus.conf"
dbus-daemon --config-file="$LAB/bus.conf" --nofork --nopidfile --nosyslog >"$OUT/dbus.log" 2>&1 &
PIDS+=($!)
wait_for "[ -S '$XDG_RUNTIME_DIR/bus' ]" || exit 3
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"
/usr/lib/xdg-permission-store >"$OUT/permstore.log" 2>&1 &
PIDS+=($!)
has_owner() {
	gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
		--method org.freedesktop.DBus.NameHasOwner "$1" 2>/dev/null | grep -q true
}
wait_for "has_owner org.freedesktop.impl.portal.PermissionStore" || exit 3

# 3. PipeWire with the lab config only, then WirePlumber with the packaged
#    scripts plus the lab drop-ins in XDG_CONFIG_HOME.
PIPEWIRE_CONFIG_DIR="$PWLAB/pwconf" pipewire >"$OUT/pipewire.log" 2>&1 &
PIDS+=($!)
wait_for "[ -S '$XDG_RUNTIME_DIR/pipewire-0' ]" || exit 3
WIREPLUMBER_DEBUG=3 wireplumber >"$OUT/wireplumber.log" 2>&1 &
PIDS+=($!)
N=$(ls /sys/class/video4linux | wc -l)
outcomes() { grep -cE 'V4L2 device .* disabled|is no device' "$OUT/wireplumber.log"; }
stalled() { grep -q "assertion 'proxy' failed" "$OUT/wireplumber.log"; }
# Done when every node has an outcome, or when WirePlumber stalls on the first
# device it really tries to create (in the lab that open always fails).
wait_for "[ \$(outcomes) -ge $N ] || stalled" 150
sleep 1 # anything still queued would show up here

# 4. Client views. The camera permission lives in the lab permission store.
client() { "$CLIENT" "$@" --timeout-ms 4000; }
setperm() {
	gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore \
		--object-path /org/freedesktop/impl/portal/PermissionStore \
		--method org.freedesktop.impl.portal.PermissionStore.SetPermission \
		devices true camera "$1" "$2" >/dev/null
}
lookup() {
	gdbus call --session --dest org.freedesktop.impl.portal.PermissionStore \
		--object-path /org/freedesktop/impl/portal/PermissionStore \
		--method org.freedesktop.impl.portal.PermissionStore.Lookup devices camera 2>&1
}
client >"$OUT/native.json"
if stalled; then
	# WirePlumber is stuck on a device it could not create. Record whether a
	# portal-managed client still gets permissions, then stop.
	"$CLIENT" --portal org.example.Lab Camera --timeout-ms 3000 >"$OUT/portal-during-stall.json"
	exit 0
fi
client --portal org.example.Lab Camera >"$OUT/portal-unset.json"
setperm org.example.Lab "['yes']"
lookup >"$OUT/store-after-yes.txt"
sleep 0.5 # let WirePlumber receive the store's Changed signal
client --portal org.example.Lab Camera >"$OUT/portal-yes.json"
client --portal org.example.Other Camera >"$OUT/portal-other-app.json"
client --portal "" Camera >"$OUT/portal-host-app.json"
client --portal org.example.Lab "" >"$OUT/portal-no-camera-role.json"
setperm org.example.Lab "['no']"
lookup >"$OUT/store-after-no.txt"
sleep 0.5
client --portal org.example.Lab Camera >"$OUT/portal-no.json"
exit 0
