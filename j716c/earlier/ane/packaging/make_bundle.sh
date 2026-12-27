#!/bin/sh
# SPDX-License-Identifier: MIT
# Assemble the ane-devtools bundle and a reproducible tarball under dist/.
# Copies files only: no compilation, no network, no device access.
set -eu
A=$(dirname "$(dirname "$(readlink -f "$0")")")
V=0.1.0
N=ane-devtools-$V
out=$A/dist/$N
[ ! -e "$out" ] || rm -rf -- "$out"
mkdir -p "$out/libexec" "$out/share/doc/ane-devtools" "$out/share/ane-devtools/uapi"
cp -R "$A/packaging/bin" "$out/"
for t in preflight.py compat_scan.py abi_dump.py abi_table.py; do cp "$A/tools/$t" "$out/libexec/"; done
cp "$A/packaging/install.sh" "$A/packaging/verify.sh" "$A/packaging/remove.sh" "$out/"
cp "$A/README.md" "$A/docs/ABI.md" "$A/packaging/LICENSES.md" "$out/share/doc/ane-devtools/"
cp "$A/upstream/linux-58/include/uapi/drm/ane_accel.h" "$out/share/ane-devtools/uapi/ane_accel-58.h"
cp "$A/upstream/linux/include/uapi/drm/ane_accel.h" "$out/share/ane-devtools/uapi/ane_accel-main.h"
chmod 755 "$out"/bin/* "$out"/*.sh
chmod 644 "$out"/libexec/* "$out"/share/doc/ane-devtools/* "$out"/share/ane-devtools/uapi/*
(cd "$out" && find . -type f ! -name MANIFEST.sha256 | LC_ALL=C sort | sed 's|^\./||' |
	xargs sha256sum > MANIFEST.sha256)
tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner --format=gnu \
	-C "$A/dist" -cf - "$N" | gzip -n -9 > "$A/dist/$N.tar.gz"
(cd "$A/dist" && sha256sum "$N.tar.gz" > "$N.tar.gz.sha256")
cat "$A/dist/$N.tar.gz.sha256"
