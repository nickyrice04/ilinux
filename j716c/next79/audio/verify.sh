#!/bin/bash
# Digest list and publisher signature of every audio package, both ways. Reads only.
set -euo pipefail; here=$(dirname "$(readlink -f "$0")"); K=$(readlink -f "$here/../../../.."); KEY=$K/parity/dist/aurora/aurora.key
[ "$(sha256sum "$KEY" | cut -c1-8)" = 61958de6 ]; T=$(mktemp -d "$here/../work/gpg.XXXX"); trap 'rm -rf "$T"' EXIT; chmod 700 "$T"
gpg --batch --no-options --no-autostart --homedir "$T" --dearmor --output "$T/public.gpg" "$KEY"
cd "$here/.."; sha256sum -c --quiet audio/SHA256SUMS; n=0
for p in dl/audio79/*.tar.xz dl/audio58/*.tar.xz dl/headers/*.tar.xz; do gpgv --homedir "$T" --keyring "$T/public.gpg" --status-fd 1 "$p.sig" "$p" 2>/dev/null | grep -q 'VALIDSIG.*E35EC749219B20F7' || { echo "BAD SIGNATURE $p"; exit 1; }; n=$((n+1)); done; echo "$n packages: digests and signatures good"
