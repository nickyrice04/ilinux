#!/bin/bash
# Download the pinned Lean 4.35.0 and Go 1.27.5 linux/arm64 toolchains and verify SHA-256.
# Network-bound; runs under nice. Writes only below summit/ane/dl.
set -euo pipefail
A=$(cd "$(dirname "$0")/.." && pwd)
fetch() { # dir url sha256
  local d=$1 url=$2 sum=$3 f; f=$d/$(basename "$url")
  if [ ! -f "$f" ] || ! echo "$sum  $f" | sha256sum -c --quiet - 2>/dev/null; then
    curl -fsSL --retry 3 -m 3600 -o "$f.part" "$url"; mv "$f.part" "$f"
  fi
  echo "$sum  $f" | sha256sum -c -
}
fetch "$A/dl/go" https://go.dev/dl/go1.27.5.linux-arm64.tar.gz 6646f0fca41f88090aef3ebbfc2b93a80b33c329f16f8a140302809eea0ebbdb
fetch "$A/dl/lean" https://github.com/leanprover/lean4/releases/download/v4.35.0/lean-4.35.0-linux_aarch64.tar.zst c8f0f8a3920e839718b1343e6781fd80a3e9b1024fbcd7078eb30f54e806b028
echo DOWNLOADS-OK
