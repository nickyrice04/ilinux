#!/bin/bash
# The downloads of build 100: signatures, and checksums against the release list and pacman's own signed database. Reads only.
cd "$(dirname "$(readlink -f "$0")")/../dl" || exit 1; bad=0; FP=A33623FB30665BEFAA0FFB6DE35EC749219B20F7
say() { printf '%-4s %s\n' "$1" "$2"; [ "$1" = ok ] || bad=1; }
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; K=$T/k; read -r key sum < <(cd ../kt && python3 -IBc "import sys; sys.path.insert(0,'.'); from ktrial import payload as p; print(p.KEY, p.KEY_SHA256)")
[ "$(sha256sum < "$key" | cut -c1-64)" = "$sum" ] && gpg --batch --no-options --homedir "$T" --dearmor --output "$K" "$key" 2>/dev/null || say BAD "the publisher's key"
for f in pkg/*.pkg.tar.xz headers/*.pkg.tar.xz; do gpgv --homedir "$T" --status-fd 1 --keyring "$K" "$f.sig" "$f" 2>/dev/null | grep -q "VALIDSIG.*$FP" && say ok "signed by the known key: ${f##*/}" || say BAD "$f"; done
h=$(sha256sum < pkg/linux-aurora-7*.pkg.tar.xz | cut -c1-64); python3 -I - "$h" <<'P' && say ok "kernel package equals the release list on GitHub (all tags) ${h:0:16}" || say BAD "release list"
import json, sys
n = [a["digest"] for r in json.load(open("github/releases-p1.json")) for a in r["assets"] if a["name"].startswith("linux-aurora-7.3.0.aurora1-100-") and a["name"].endswith(".xz")]
sys.exit(not (n and set(n) == {"sha256:" + sys.argv[1]}))
P
bsdtar -xOf /var/lib/pacman/sync/aurora.db 'linux-aurora-7.3.0.aurora1-100/desc' 2>/dev/null | grep -q "$h" && say ok "and pacman's own list" || say BAD "pacman's list"
[ "$(sha256sum < source/linux-100.tar.gz | cut -c1-8)" = 273f343d ] && say ok "source as named in the package recipe" || say BAD source
exit $bad
