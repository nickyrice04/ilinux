#!/bin/sh
# SPDX-License-Identifier: MIT
# Assemble the device-readiness bundle and a reproducible tarball under dist/.
# Copies files only: no compilation, no network, no device access. Leaves the
# ane-devtools bundle in dist/ untouched.
set -eu
A=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
D=$A/devices
V=0.1.0
N=device-readiness-$V
out=$A/dist/$N
L=$out/libexec/device-readiness
# A published tarball is never rebuilt in place: the sources have moved on since
# 0.1.0 (exact-name rule lab, devices/m2m-rule). Bump V for a new bundle.
if [ -e "$A/dist/$N.tar.gz" ]; then
	echo "dist/$N.tar.gz is published; not rebuilding it (bump V for a new bundle)" >&2
	exit 3
fi
[ ! -e "$out" ] || rm -rf -- "$out"
mkdir -p "$out/bin" "$L/optin" "$L/fixes" "$L/pwlab/pwconf" "$L/pwlab/wpconf/wireplumber/wireplumber.conf.d" \
	"$out/share/doc/device-readiness"
cp "$D"/packaging/bin/* "$out/bin/"
cp "$D/readiness.py" "$D/test_readiness.py" "$D/test_drift.py" "$L/"
cp "$D/optin/chromium_pipewire_camera.py" "$D/optin/test_optin.py" "$L/optin/"
cp "$D/fixes/51-apple-m2m-not-cameras.conf" "$L/fixes/"
for f in run_lab.sh inner.sh lab_client.c mkroot.py evaluate.py bus.conf.in; do cp "$D/pwlab/$f" "$L/pwlab/"; done
cp "$D/pwlab/pwconf/pipewire.conf" "$L/pwlab/pwconf/"
cp "$D/pwlab/wpconf/92-lab-no-v4l2.conf" "$L/pwlab/wpconf/"
cp "$D/pwlab/wpconf/wireplumber/wireplumber.conf.d/90-lab.conf" "$L/pwlab/wpconf/wireplumber/wireplumber.conf.d/"
cp "$D/README.md" "$D/packaging/LICENSES.md" "$out/share/doc/device-readiness/"
cp "$D/packaging/install.sh" "$D/packaging/verify.sh" "$D/packaging/remove.sh" "$out/"
find "$out" -type d -exec chmod 755 {} +
find "$out" -type f -exec chmod 644 {} +
chmod 755 "$out"/bin/* "$out"/*.sh "$L/pwlab/run_lab.sh" "$L/pwlab/inner.sh"
(cd "$out" && find . -type f ! -name MANIFEST.sha256 | LC_ALL=C sort | sed 's|^\./||' |
	xargs sha256sum > MANIFEST.sha256)
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu \
	-C "$A/dist" -cf - "$N" | gzip -n -9 > "$A/dist/$N.tar.gz"
(cd "$A/dist" && sha256sum "$N.tar.gz" > "$N.tar.gz.sha256")
cat "$A/dist/$N.tar.gz.sha256"
