#!/bin/bash
# SPDX-License-Identifier: MIT
# Run Omarchy's webcam guard (omarchy-hw-webcam, omacom/omarchy quattro, MIT,
# untrusted upstream copy) against the lab's synthetic J716c roots. Uses the
# script's own OMARCHY_* path overrides and a stub omarchy-capture-webcam-list
# that only records the call, so v4l2-ctl never runs. Run inside tools/sandbox.sh.
# Usage: test_omarchy_webcam.sh HW_WEBCAM_SCRIPT ROOTS_DIR WORKDIR
set -u
script=$1 roots=$2 work=$3
rm -rf -- "$work"; mkdir -p "$work/stub"
cat > "$work/stub/omarchy-capture-webcam-list" <<'STUB'
#!/bin/sh
echo called >> "$STUB_LOG"
STUB
chmod 755 "$work/stub/omarchy-capture-webcam-list"
cp -R "$roots/live-layout" "$work/no-udev-db" && rm -rf "$work/no-udev-db/root/run/udev/data"
fails=0
check() { # name rootdir want_exit want_fallback
	local name=$1 r=$2 want=$3 wantfb=$4 rc fb
	export STUB_LOG=$work/$name.calls
	OMARCHY_V4L_CLASS_PATH=$r/root/sys/class/video4linux OMARCHY_UDEV_DATA_PATH=$r/root/run/udev/data \
		OMARCHY_DEV_PATH=$r/devfiles PATH=$work/stub:/usr/bin bash "$script" >/dev/null 2>&1
	rc=$?
	[ -s "$STUB_LOG" ] && fb=yes || fb=no
	if [ "$rc" = "$want" ] && [ "$fb" = "$wantfb" ]; then echo "PASS $name: exit $rc, fallback (opens every node) $fb"
	else echo "FAIL $name: exit $rc (want $want), fallback $fb (want $wantfb)"; fails=$((fails + 1)); fi
}
check live-layout "$roots/live-layout" 0 no
check minors-renumbered "$roots/minors-renumbered" 0 no
check codecs-first "$roots/controller-order-swapped-codecs-first" 0 no
check codec-tagged-capture "$roots/codec-tagged-as-capture" 0 no
check usb-webcam "$roots/usb-webcam-takes-video0" 0 no
check isp-driver-missing "$roots/isp-driver-missing" 1 yes
check udev-db-missing "$work/no-udev-db" 1 yes
echo "failures=$fails"
exit "$fails"
